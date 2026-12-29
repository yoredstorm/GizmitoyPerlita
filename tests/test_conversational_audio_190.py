import asyncio
import base64
import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace

from app import dialogue_audio, dynamics, exporter, playback, planner, speech
from app.director import Episode
from app.live_buffer import ProgramBuffer
from app.models import EpisodeRequest, Interaction, Acting
from app.profiles import default_profiles
from app.storage import Store
from test_live_buffer import result, until

def act():
    return Acting(emotion="neutral",intensity=.4,gesture="nod",look_at="other_host",ears="neutral",tail="slow")

def wire(texts,plans):
    starts=[];ends=[];chars=[];segments=[]
    for i,(text,plan) in enumerate(zip(texts,plans)):
        a=len(chars);t=i*1.4+.1
        for j,c in enumerate(text):
            chars.append(c);starts.append(t+j*.8/len(text));ends.append(t+(j+1)*.8/len(text))
        segments.append({"dialogue_input_index":i,"voice_id":plan.voice_id,"character_start_index":a,"character_end_index":len(chars),
                         "start_time_seconds":t,"end_time_seconds":t+.8})
    audio=dialogue_audio._ffmpeg(["-f","lavfi","-i","anullsrc=r=44100:cl=mono","-t","3","-c:a","libmp3lame","-b:a","128k","-f","mp3","pipe:1"])
    return {"audio_base64":base64.b64encode(audio).decode(),"voice_segments":segments,
            "alignment":{"characters":chars,"character_start_times_seconds":starts,"character_end_times_seconds":ends}}

class ConversationAudio190(unittest.IsolatedAsyncioTestCase):
    async def setup_episode(self):
        req=EpisodeRequest(title="Prueba de conversación",source_mode="podcast",source_kind="topic",podcast_execution="organic",
                           podcast_rhythm="dynamic",mode="demo",audio_enabled=True,voice_direction="expressive",conversational_audio=True)
        plan=await planner.create_plan(req,default_profiles());plan.approved=True
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        store=Store(Path(tmp.name));ep=Episode(req,store=store,plan=plan);store.save_episode(ep)
        b=ProgramBuffer(ep);ep.program_buffer=b
        self.addCleanup(b.close)
        return ep,b

    async def prepared_pair(self):
        ep,b=await self.setup_episode()
        for _ in range(2):
            projected=b.project(forecast=True)
            d=await projected._build()
            d.turn.interaction=None
            d.turn.voice_plan=d.turn.voice_plan.model_copy(update={"model_id":"eleven_v4","delivery_tag":None,"phrase_tags":[]})
            d.turn.oral_delivery=d.turn.oral_delivery.model_copy(update={"kind":"develop"})
            k=b.keys_remaining(projected)[0]
            b.main.append((k,d))
        return ep,b

    async def test_group_committed_together_and_no_added_pause(self):
        ep,b=await self.prepared_pair()
        entries=list(b.main)
        async def joint(items):
            return dialogue_audio.Take(b"take",[result(text,2) for text,_ in items])
        # Do not produce other slots; exercise real dispatch, persistence and consumption.
        with patch.object(dialogue_audio,"synthesize",side_effect=joint) as request,patch.object(b,"needs_main",return_value=False):
            b.active=True;b.kick();await until(lambda:b.reserve()[0]==2)
            self.assertEqual(request.call_count,1)
            a,c=[d.turn for _,d in entries]
            self.assertEqual(a.audio_render,"dialogue");self.assertEqual(c.audio_render,"dialogue")
            self.assertEqual(a.dialogue_group,c.dialogue_group)
            self.assertEqual(playback.effective_turn_pause(a),0)
            self.assertFalse(c.dialogue_join_next)
            self.assertEqual(len(ep.store.get_buffered(ep.id)),2)
            self.assertEqual(len(ep.turns),0)
            self.assertEqual((await b.consume()).audio_render,"dialogue")
            self.assertEqual((await b.consume()).audio_render,"dialogue")

    async def test_failed_group_disables_and_falls_back_once(self):
        ep,b=await self.prepared_pair()
        with patch.object(dialogue_audio,"synthesize",new=AsyncMock(side_effect=speech.SpeechError("mock"))) as joint,patch.object(speech,"synthesize",side_effect=async_result),patch.object(b,"needs_main",return_value=False):
            b.active=True;b.kick();await until(lambda:b.reserve()[0]==2)
            self.assertEqual(joint.call_count,1)
            self.assertEqual(b.dialogue_failures,1)
            self.assertTrue(all(d.turn.audio_render=="dialogue_fallback" and not d.turn.dialogue_join_next for _,d in b.main))

    async def test_short_backchannel_keeps_main_and_both_exports(self):
        ep,b=await self.prepared_pair()
        turn=b.main[0][1].turn
        turn.dialogue.text="Mira, luego escuchamos un ruido bastante extraño."
        turn.interaction=Interaction(kind="reaction",character=turn.listener_character,after_char=5,text="Ajá.",performance=act(),voice_plan=turn.voice_plan)
        main=result(turn.dialogue.text,3);cue=result("Ajá.",.4)
        turn.timeline,turn.timeline_duration_ms=dynamics.timeline(turn,main,cue)
        self.assertEqual([x.kind for x in turn.timeline],["speech","backchannel"])
        self.assertEqual(turn.timeline_duration_ms,3000)
        self.assertLessEqual(turn.timeline[1].gain,.4)
        self.assertEqual(exporter.clean_timeline(turn),(turn.timeline,3000))
        turn.interaction.text="No estaba de acuerdo."
        events,total=dynamics.timeline(turn,main,cue)
        self.assertEqual([x.kind for x in events],["speech","reaction","resume"])
        self.assertGreater(total,3000)
        turn.interaction.text="Ajá."
        events,total=dynamics.timeline(turn,main,result("Ajá.",1.2))
        self.assertEqual(len(events),1)
        self.assertEqual(total,3000)

    async def test_joint_splits_real_mp3_and_rejects_wrong_voice_or_overlap(self):
        if not exporter.available():self.skipTest("FFmpeg")
        ep,b=await self.prepared_pair()
        plans=[d.turn.voice_plan for _,d in b.main]
        texts=["¿Y eso?","No sé."]
        data=wire(texts,plans)
        items=list(zip(texts,plans));rendered=[speech.render_text(t,p)[:2] for t,p in items]
        take=await asyncio.to_thread(dialogue_audio._split,data,items,rendered,100)
        self.assertEqual(len(take.clips),2)
        self.assertAlmostEqual(sum(c.duration for c in take.clips),3,delta=.1)
        for text,c in zip(texts,take.clips):
            self.assertEqual("".join(c.alignment["alignment"]["characters"]),text)
            self.assertGreater(len(c.mp3),100)
            self.assertLessEqual(max(c.alignment["alignment"]["character_end_times_seconds"]),c.duration)
        bad=copy.deepcopy(data);bad["voice_segments"][0]["voice_id"]="wrong"
        with self.assertRaises(ValueError):await asyncio.to_thread(dialogue_audio._split,bad,items,rendered,100)
        bad=copy.deepcopy(data);bad["voice_segments"][1]["start_time_seconds"]=.5
        with self.assertRaises(ValueError):await asyncio.to_thread(dialogue_audio._split,bad,items,rendered,100)

    async def test_short_cache_reuses_exact_voice_plan(self):
        ep,b=await self.prepared_pair()
        plan=b.main[0][1].turn.voice_plan
        dynamics._cache.clear()
        with patch.object(speech,"synthesize",new=AsyncMock(return_value=result("Ajá.",.4))) as call:
            await asyncio.gather(*(dynamics.cached_reaction("Ajá.",plan,ep.audio_slots) for _ in range(3)))
            await dynamics.cached_reaction("Ajá.",plan,ep.audio_slots)
            self.assertEqual(call.call_count,1)
            await dynamics.cached_reaction("Ajá.",plan.model_copy(update={"voice_id":"different"}),ep.audio_slots)
            self.assertEqual(call.call_count,2)
        dynamics._cache.clear()

async def async_result(text,plan):
    return result(text,2)
