"""1.7 voice-first sound, continuous finite tails, safe audience, latency."""
import asyncio
import array
import json
import math
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app import dynamics, exporter, planner, providers, soundmix, soundstage, speech, sound_prompt
from app.director import Episode, demo_dialogue
from app.live_buffer import ProgramBuffer
from app.models import EpisodeRequest, SoundDirection, SoundReport, Turn, TimelineEvent
from app.profiles import default_profiles
from test_live_buffer import result, until


def direction(cat,anchor,placement="after",**kw):
    return SoundDirection(category=cat,anchor=anchor,placement=placement,**kw)


class NaturalSound170(unittest.IsolatedAsyncioTestCase):
    def make(self,**kw):
        opts=dict(title="El pasillo",guide="Llovía y escuchamos pasos en el pasillo.",genre="horror",
                  source_kind="story",sound_enabled=True,mode="demo")
        return Episode(EpisodeRequest(**(opts|kw)))

    async def voiced(self,ep,text,directions=(),previous=(),seconds=3,action="narrate",beat=0,emotion="neutral",gesture="idle",final=True):
        t=(await ep._build()).turn
        t.index=len(previous)+1;t.action=action;t.beat_index=beat
        t.dialogue.text=text;t.dialogue.performance.emotion=emotion;t.dialogue.performance.gesture=gesture
        t.sound_report=SoundReport(source="novita_dialogue",status="planned")
        t.sound_cues=soundstage.choose(t,previous,ep.id,design=list(directions),source_kind=ep.request.source_kind,level=ep.request.sound_level)
        a=result(text,seconds)
        dynamics.attach_scene(ep.id,t,dynamics.SceneAudio(a),previous if final else None)
        return t,a

    async def test_long_effect_over_voice_and_across_turns(self):
        ep=self.make()
        text="Sentí que mi corazón se aceleraba. No sabía qué hacer."
        p=direction("heartbeat","mi corazón se aceleraba.",mix="overlap",asset_id="heartbeat_04")
        t,_=await self.voiced(ep,text,[p],seconds=4)
        c=t.sound_cues[0]
        self.assertEqual(t.sound_policy_version,"scene_v2")
        self.assertEqual(c.mix_mode,"overlay")
        self.assertEqual(c.hold_ms,0)
        self.assertEqual(t.timeline_duration_ms,4000)
        self.assertGreater(c.remaining_ms,4000)
        self.assertGreater(t.sound_tail_ms,0)
        self.assertLessEqual(t.sound_tail_ms,soundstage._pause(t))
        u,_=await self.voiced(ep,"Perlita respiró hondo. Todo estaba quieto.",previous=[t],seconds=4)
        carry=u.sound_cues[0]
        self.assertEqual(carry.asset_id,c.asset_id)
        self.assertTrue(carry.continuation)
        self.assertEqual(carry.source_start_ms,c.source_start_ms+c.duration_ms)
        self.assertEqual(u.timeline_duration_ms,4000)
        self.assertGreater(carry.duration_ms,2800)
        self.assertTrue(carry.gain_envelope)
        self.assertEqual(u.sound_report.carried_count,1)
        restored=Turn.model_validate(u.model_dump())
        self.assertEqual(restored.sound_cues[0].gain_envelope,carry.gain_envelope)

    async def test_silence_new_scene_and_chat_stop_finite_carry(self):
        ep=self.make();p=direction("heartbeat","Mi corazón se aceleraba.",mix="overlap",asset_id="heartbeat_04")
        t,_=await self.voiced(ep,p.anchor,[p],seconds=2)
        self.assertGreater(t.sound_cues[0].remaining_ms,1000)
        for text,action,beat in [("Hola, Ana.", "answer_comment",0),
                                  ("Al día siguiente, salimos.", "narrate",0),
                                  ("Otro lugar.", "narrate",1),
                                  ("Todo quedó en silencio.", "narrate",0)]:
            u,_=await self.voiced(ep,text,previous=[t],action=action,beat=beat)
            self.assertFalse(u.sound_cues,text)
            self.assertEqual(u.sound_tail_ms,0)

    async def test_only_explicit_reveal_gets_short_silence(self):
        ep=self.make()
        text="Alguien llamó a nuestra puerta. Perlita siguió hablando."
        t,_=await self.voiced(ep,text,[direction("knock","Alguien llamó a nuestra puerta.",mix="beat",intensity="accent")],seconds=7)
        cue=t.sound_cues[0]
        self.assertEqual(cue.mix_mode,"beat")
        self.assertGreater(cue.hold_ms,0)
        self.assertLessEqual(cue.hold_ms,450)
        self.assertEqual(t.timeline_duration_ms,7000+cue.hold_ms)
        self.assertEqual(t.sound_report.inserted_silence_ms,cue.hold_ms)
        normal,_=await self.voiced(ep,text,[direction("knock","Alguien llamó a nuestra puerta.",mix="overlap")],seconds=7)
        self.assertEqual(normal.timeline_duration_ms,7000)
        self.assertEqual(normal.sound_cues[0].hold_ms,0)

    async def test_room_and_crowd_laugh_continue_not_restart(self):
        ep=self.make(genre="comedy",source_kind="topic",audience_mode="live")
        text="¡El alquiler cuesta dos croquetas!"
        t,_=await self.voiced(ep,text,[direction("audience_laugh",text,mix="overlap")],emotion="amused",gesture="laugh",seconds=3)
        room=next(c for c in t.sound_cues if c.production=="room")
        laugh=next(c for c in t.sound_cues if c.production=="reaction")
        self.assertEqual(t.timeline_duration_ms,3000)
        self.assertEqual(laugh.hold_ms,0)
        self.assertGreater(laugh.remaining_ms,1000)
        u,_=await self.voiced(ep,"¡No puede ser!",previous=[t],seconds=1.4,emotion="surprised",beat=1)
        self.assertEqual({c.asset_id for c in u.sound_cues},{room.asset_id,laugh.asset_id})
        self.assertTrue(all(c.continuation for c in u.sound_cues))
        self.assertEqual(u.timeline_duration_ms,1400)
        serious,_=await self.voiced(ep,"Fue muy triste la muerte de su amigo.",previous=[t,u],emotion="sad",seconds=4)
        self.assertFalse(serious.sound_cues)
        self.assertEqual(serious.timeline_duration_ms,4000)

    async def test_second_ambient_mention_does_not_restart_finite_tail(self):
        ep=self.make()
        p=direction("heartbeat","Mi corazón se aceleraba.",mix="overlap",asset_id="heartbeat_04")
        t,_=await self.voiced(ep,p.anchor,[p],seconds=3)
        u,_=await self.voiced(ep,"Seguías con el corazón acelerado.",[direction("heartbeat","el corazón acelerado.",mix="overlap")],previous=[t],seconds=2)
        self.assertEqual(len(u.sound_cues),1)
        self.assertTrue(u.sound_cues[0].continuation)
        self.assertEqual(u.sound_cues[0].asset_id,p.asset_id)

    async def test_studio_room_continues_past_legacy_30s_and_implicit_stop(self):
        ep=self.make(genre="casual",source_kind="topic",audience_mode="live")
        turns=[]
        for i in range(6):
            t,_=await self.voiced(ep,"Seguimos conversando con calma.",previous=turns,seconds=8,beat=i)
            turns.append(t)
        self.assertTrue(turns[-1].sound_cues[0].continuation)
        self.assertEqual(turns[0].sound_cues[0].asset_id,turns[-1].sound_cues[0].asset_id)
        self.assertGreater(turns[-1].sound_cues[0].elapsed_bed_ms,30000)
        story=self.make();text="La lluvia caía."
        a,_=await self.voiced(story,text,[direction("rain",text,"during",scope="scene")],seconds=4)
        b,_=await self.voiced(story,"Esperamos. Dejó de llover. Abrimos la ventana.",previous=[a],seconds=9)
        self.assertTrue(b.ambient_stop)
        self.assertTrue(b.sound_cues[0].continuation)
        self.assertLess(b.sound_cues[0].duration_ms,b.timeline_duration_ms)

    async def test_semantics_explicit_silence_and_no_future_or_factual_foley(self):
        ep=self.make()
        for text,cat in [("Mañana abrirá la puerta.","door_open"),("¿Sonaron pasos?","footsteps"),("La palabra lluvia es hermosa.","rain")]:
            t,_=await self.voiced(ep,text,[direction(cat,text,mix="beat")])
            self.assertFalse(t.sound_cues,text)
        factual=self.make(source_kind="factual")
        t,_=await self.voiced(factual,"Alguien llamó a nuestra puerta.",[direction("knock","Alguien llamó a nuestra puerta.")])
        self.assertFalse(t.sound_cues)
        # An explicit empty proposal remains silent even with concrete action.
        t,_=await self.voiced(ep,"Escuchamos unos pasos.",[])
        self.assertFalse(t.sound_cues)
        self.assertEqual(sound_prompt.decode([],t.dialogue.text),[])

    async def test_prefetched_cues_reconcile_actual_order_without_new_audio(self):
        ep=self.make()
        text="Toc toc."
        first,_=await self.voiced(ep,text,[direction("knock",text,mix="overlap",asset_id="knock_01")],seconds=2)
        pending,a=await self.voiced(ep,text,[direction("knock",text,mix="overlap",asset_id="knock_02")],seconds=2,final=False)
        self.assertFalse(pending.sound_report.finalized)
        media=pending.media_id
        dynamics.finalize_cached_sound(pending,a.alignment,[first])
        self.assertTrue(pending.sound_report.finalized)
        self.assertEqual(pending.media_id,media)
        self.assertTrue(pending.sound_cues[0].continuation)
        self.assertEqual(pending.sound_cues[0].asset_id,"knock_01")
        self.assertEqual(pending.timeline_duration_ms,2000)
        snapshot=pending.model_dump()
        dynamics.finalize_cached_sound(pending,a.alignment,[first])
        self.assertEqual(pending.model_dump(),snapshot)

    async def test_adaptive_cooldown_allows_distinct_short_real_actions(self):
        ep=self.make()
        a,_=await self.voiced(ep,"Toc toc.",[direction("knock","Toc toc.",asset_id="knock_02",mix="overlap")],seconds=4)
        b,_=await self.voiced(ep,"La puerta se abrió lentamente.",[direction("door_open","La puerta se abrió lentamente.",asset_id="door_open_02",mix="overlap")],previous=[a],seconds=4)
        self.assertTrue(any(c.category=="door_open" for c in b.sound_cues))
        # Same variant cooldown remains, even if a new anchor is generated.
        c,_=await self.voiced(ep,"Toc toc.",[direction("knock","Toc toc.",asset_id="knock_02",mix="overlap")],previous=[a,b],seconds=5)
        self.assertFalse(any(x.category=="knock" and not x.continuation for x in c.sound_cues))
        self.assertTrue(any("30 s" in n for n in c.sound_report.policy_notes))

    async def test_roll_buffer_never_waits_for_missing_sound_annotation(self):
        # Scripted legacy lines lack design: the real rolling buffer must
        # prepare speech without starting a second semantic provider call.
        ep=self.make(mode="demo",source_mode="podcast",audio_enabled=True)
        plan=await planner.create_plan(ep.request,default_profiles())
        plan.approved=True
        for segment in plan.draft.segments:
            for line in segment.lines:line.sound_design=None
        live=Episode(ep.request.model_copy(update={"mode":"live"}),plan=plan)
        b=ProgramBuffer(live);live.program_buffer=b
        async def synth(text,plan):return result(text,6)
        try:
            # Fixed approved podcast: intro policy, deterministic dynamic
            # exchanges; no live JEV requests for preproduced lines.
            with patch.object(providers,"direct_sound",new=AsyncMock(side_effect=AssertionError("secondary director in rolling reserve"))) as extra,patch.object(speech,"synthesize",side_effect=synth),patch.object(providers,"decide",new=AsyncMock(return_value=live.policy("narrate","cached"))):
                b.start()
                await until(lambda:b.status()["head_ready"],timeout=2)
                self.assertEqual(extra.await_count,0)
                self.assertEqual(b.main[0][1].turn.sound_report.latency_ms,0)
        finally:
            jobs=[t for t in [b.producer,b.chat_task,*b.audio_jobs.values()] if t and not t.done()]
            b.close()
            if jobs:await asyncio.gather(*jobs,return_exceptions=True)

    def test_envelope_both_voices_and_release(self):
        from app.models import SoundCue
        cue=SoundCue(asset_id="rain_01",category="rain",gain=1,duration_ms=6000,start_ms=0,bed=True,mix_mode="overlay",fade_in_ms=50,fade_out_ms=100)
        lanes=[TimelineEvent(kind="speech",channel="main",character="gizmito",start_ms=1000,end_ms=2000),
               TimelineEvent(kind="reaction",channel="listener",character="perlita",start_ms=3000,end_ms=4000)]
        points=soundmix.envelope(cue,lanes)
        for t in (1500,3500):self.assertAlmostEqual(soundmix.value_at(points,t),.67,places=2)
        self.assertAlmostEqual(soundmix.value_at(points,2600),1,places=2)
        self.assertEqual(points[0],(0,0));self.assertEqual(points[-1],(6000,0))

    @unittest.skipUnless(exporter.available(),"FFmpeg requerido")
    async def test_real_ffmpeg_mix_overlay_has_sound_and_no_added_turn_time(self):
        ep=self.make()
        text="Sentí que mi corazón se aceleraba. No sabía qué hacer."
        t,a=await self.voiced(ep,text,[direction("heartbeat","mi corazón se aceleraba.",mix="overlap",asset_id="heartbeat_04")],seconds=5)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);voice=root/"voice.mp3";live=root/"live.pcm";clean=root/"clean.pcm"
            subprocess.run(["ffmpeg","-loglevel","error","-f","lavfi","-i","anullsrc=r=44100:cl=mono","-t","5","-c:a","libmp3lame",str(voice)],check=True)
            exporter._render_scene(t,voice,None,live,"live")
            exporter._render_scene(t,voice,None,clean,"clean")
            raw=array.array("h");raw.frombytes(live.read_bytes())
            pure=array.array("h");pure.frombytes(clean.read_bytes())
            self.assertEqual(len(raw),round(44100*(5+t.sound_tail_ms/1000)))
            c=t.sound_cues[0];begin=round(c.start_ms*44.1)
            self.assertLess(max(map(abs,raw[:begin])),20)
            self.assertGreater(max(map(abs,raw[begin:5*44100])),100)
            self.assertEqual(max(map(abs,pure)),0)
            self.assertEqual(len(pure),5*44100)
