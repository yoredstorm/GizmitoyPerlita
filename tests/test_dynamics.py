import asyncio
import json
import os
import tempfile
import unittest
from unittest.mock import AsyncMock,patch

import httpx
from app import dynamics,providers,speech
from app.director import Episode
from app.main import app,episodes
from app.models import CommentRequest,EpisodeRequest,Turn
from app.storage import Store
from app.profiles import default_profiles

def request(genre="horror",audio=True,mode="demo"):
    return EpisodeRequest(title="Historias de hermanos",guide="Una historia ficticia de suspenso en casa.\n\nLa aventura continúa.",mode=mode,
        genre=genre,dynamic_enabled=True,audio_enabled=audio,turns_per_beat=3)

def fixture(text,plan=None):
    duration=max(.5,len(text)*.025)
    n=len(text)
    alignment={"characters":list(text),"character_start_times_seconds":[i*duration/n for i in range(n)],
               "character_end_times_seconds":[(i+1)*duration/n for i in range(n)]}
    return speech.SpeechResult(b"ID3-fixture",{"alignment":alignment,"normalized_alignment":None},duration,n,12)

class DynamicsTests(unittest.IsolatedAsyncioTestCase):
    async def turn(self,genre="horror"):
        e=Episode(request(genre))
        await e.step()
        return await e.step()
    async def test_horror_interrupt_and_resume_preserves_all_source_audio(self):
        t=await self.turn()
        self.assertEqual(t.interaction.kind,"interrupt")
        self.assertEqual(t.interaction.character,t.listener_character)
        main=fixture(t.dialogue.text);reaction=fixture(t.interaction.text)
        timeline,total=dynamics.timeline(t,main,reaction)
        a,b,c=timeline
        self.assertEqual([a.kind,b.kind,c.kind],["speech","reaction","resume"])
        self.assertLess(a.end_ms,b.start_ms)
        self.assertLess(b.end_ms,c.start_ms)
        self.assertEqual(c.source_start_ms,a.end_ms)
        self.assertEqual(a.end_ms+c.end_ms-c.start_ms,round(main.duration*1000))
        self.assertEqual(total,c.end_ms)
    async def test_overlap_ducks_and_continues(self):
        t=await self.turn("comedy")
        self.assertEqual(t.interaction.kind,"overlap")
        main=fixture(t.dialogue.text);reaction=fixture(t.interaction.text)
        events,total=dynamics.timeline(t,main,reaction)
        speech_events=[x for x in events if x.channel=="main"]
        self.assertEqual(sum(x.end_ms-x.start_ms for x in speech_events),round(main.duration*1000))
        a=next(x for x in speech_events if x.gain<1)
        b=next(x for x in events if x.channel=="listener")
        self.assertEqual(a.start_ms,b.start_ms)
        self.assertGreaterEqual(total,round(main.duration*1000))
    async def test_suspense_pause_uses_same_source_without_voice(self):
        t=await self.turn()
        t.interaction.kind="suspense_pause";t.interaction.text="";t.interaction.voice_plan=None
        main=fixture(t.dialogue.text)
        events,total=dynamics.timeline(t,main)
        self.assertEqual([e.kind for e in events],["speech","pause","resume"])
        self.assertEqual(total-round(main.duration*1000),900)
    async def test_no_alignment_falls_back_without_cut(self):
        t=await self.turn()
        events,total=dynamics.timeline(t,fixture("mismatch"),fixture(t.interaction.text))
        self.assertEqual(len(events),1)
        self.assertEqual(t.interaction.status,"degraded")
    async def test_missing_reaction_does_not_interrupt(self):
        t=await self.turn()
        main=fixture(t.dialogue.text)
        events,total=dynamics.timeline(t,main,None)
        self.assertEqual(total,round(main.duration*1000))
        self.assertEqual(t.interaction.status,"degraded")
        self.assertFalse(any(e.channel=="listener" for e in events))
    async def test_profile_limits(self):
        p=default_profiles()["gizmito"]
        p.settings.interaction.impulsiveness=0;p.settings.interaction.patience=1;p.settings.interaction.interruptions=0
        self.assertNotIn("interrupt",dynamics.options(request(),[],p))
    async def test_genres_and_both_hosts_in_demo(self):
        for genre in dynamics.GENRES:
            e=Episode(request(genre,audio=False))
            while not e.complete:await e.step()
            self.assertEqual(e.turns[0].schema_version,"1.2")
            self.assertIsNone(e.turns[0].interaction)
            self.assertIsNone(e.turns[-1].interaction)
            self.assertTrue(all(x.genre==genre for x in e.turns))
            self.assertTrue(any(x.interaction for x in e.turns))
            self.assertTrue(all(not a.interaction or not b.interaction for a,b in zip(e.turns,e.turns[1:])))
    async def test_chat_priority_and_memory(self):
        with tempfile.TemporaryDirectory() as d:
            e=Episode(request(audio=False),store=Store(d));await e.step()
            c=e.add_comment(CommentRequest(name="Carlos",text="¡Hola!"))
            await e.prepare(2)
            self.assertEqual(e.store.list_viewers("demo"),[])
            for action in ["answer_comment","comment_followup","resume_guide"]:
                t=await e.step()
                self.assertEqual(t.action,action);self.assertIsNone(t.interaction)
            self.assertEqual(c.status,"answered")
            self.assertEqual(e.store.list_viewers("demo")[0]["comments"],1)
    async def test_jev_receives_real_choice_and_profile_context(self):
        data={"answers":{"style":{"choice":"narrate"},"interaction":{"choice":"interrupt"}},"usage":{"input_tokens":5,"output_tokens":2}}
        with patch.object(providers,"post",new=AsyncMock(return_value=data)) as p:
            d=await providers.decide({"genre":"horror","interaction_options":["none","interrupt"],"interaction_profiles":{"gizmito":{"interruptions":.7}}},None)
            self.assertEqual(d.interaction,"interrupt")
            payload=p.call_args.args[3]
            self.assertEqual(set(payload["questions"]["interaction"]["criteria"]),{"none","interrupt"})
            self.assertEqual(payload["state"]["genre"],"horror")
    async def test_old_profiles_migrate_preserving_voice(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(d)
            old=s.profiles()["gizmito"].settings.model_dump();old.pop("interaction");old["voice"]["speed"]=.91
            with s.connect() as conn:conn.execute("UPDATE profiles SET settings=? WHERE character='gizmito'",(json.dumps(old),))
            p=s.profiles()["gizmito"]
            self.assertEqual(p.settings.voice.speed,.91)
            self.assertEqual(p.settings.interaction.interruptions,.3)

class SceneApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        episodes.clear()
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        env=patch.dict(os.environ,{"PODCAST_DATA_DIR":self.temp.name,"ELEVENLABS_API_KEY":"test-placeholder"})
        env.start();self.addCleanup(env.stop)
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)
        self.eid=(await self.client.post("/api/episodes",json=request().model_dump())).json()["id"]
        self.base="/api/episodes/"+self.eid
        await self.client.post(self.base+"/step")
    async def test_scene_staged_then_atomic_promote_after_restart(self):
        with patch.object(speech,"synthesize",new=AsyncMock(side_effect=fixture)) as synth:
            r=await self.client.post(self.base+"/prepare",json={"expected_index":2})
            self.assertEqual(r.json()["status"],"ready")
            self.assertEqual(synth.await_count,2)
            self.assertEqual((await self.client.get(self.base+"/turns/2/reaction")).status_code,404)
            episodes.clear()
            t=(await self.client.post(self.base+"/step")).json()["turns"][-1]
            self.assertTrue(t["prefetched"])
            self.assertEqual(t["interaction"]["status"],"ready")
            self.assertEqual(len(t["timeline"]),3)
            self.assertEqual((await self.client.get(self.base+"/turns/2/reaction")).content,b"ID3-fixture")
            self.assertEqual((await self.client.get(self.base+"/turns/2/reaction/alignment")).status_code,200)
            self.assertEqual((await self.client.post(self.base+"/turns/2/audio")).status_code,200)
            self.assertEqual(synth.await_count,2)
    async def test_live_audio_endpoint_handles_failed_reaction(self):
        await self.client.post(self.base+"/step")
        async def synth(text,plan):
            if len(text)<40:raise speech.SpeechError("Voz no disponible")
            return fixture(text,plan)
        with patch.object(speech,"synthesize",side_effect=synth):
            r=await self.client.post(self.base+"/turns/2/audio")
            self.assertEqual(r.status_code,200)
            t=(await self.client.get(self.base+"/turns/2/scene")).json()
            self.assertEqual(t["interaction"]["status"],"degraded")
            self.assertIsNotNone(t["audio"])
            self.assertEqual((await self.client.get(self.base+"/turns/2/reaction")).status_code,404)

if __name__=="__main__":unittest.main()
