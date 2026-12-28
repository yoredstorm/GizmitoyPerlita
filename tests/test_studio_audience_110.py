"""Simulated studio audience: actual audio timing, reactive safety and cache."""
import array
import math
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock,patch
from app import dynamics,exporter,planner,providers,soundstage
from app.director import Episode,demo_dialogue
from app.models import EpisodeRequest,SoundDirection,SoundReport,Turn
from app.profiles import default_profiles
from test_live_buffer import result

class StudioAudience110(unittest.IsolatedAsyncioTestCase):
    def request(self,**updates):
        return EpisodeRequest(**(dict(title="En la cabina",guide="Una conversación sobre las travesuras de los hermanos.",mode="demo",genre="casual",source_kind="topic",sound_enabled=True,audience_mode="auto")|updates))

    async def make_turn(self,ep,text,action="banter",emotion="neutral",gesture="idle",seconds=6,previous=(),design=(),final=True,beat=0):
        t=(await ep._build()).turn
        t.index=len(previous)+1;t.action=action;t.beat_index=beat;t.dialogue.text=text
        t.sound_policy_version="scene_v1"  # original studio production timing
        t.dialogue.performance.emotion=emotion;t.dialogue.performance.gesture=gesture
        t.sound_report=SoundReport(source="demo",status="planned")
        t.sound_cues=soundstage.choose(t,previous,ep.id,ep.request.sound_level,design=list(design),source_kind=ep.request.source_kind)
        scene=dynamics.SceneAudio(result(text,seconds))
        dynamics.attach_scene(ep.id,t,scene,previous if final else None)
        return t,scene.main.alignment

    async def test_bookends_are_guaranteed_even_with_empty_model_annotation(self):
        ep=Episode(self.request())
        t,a=await self.make_turn(ep,"¡Bienvenidos a nuestro podcast! Hoy tenemos muchas historias.",action="intro",seconds=6,final=False)
        self.assertEqual(t.sound_cues[0].production,"opening")
        c=t.sound_cues[0]
        speech=next(x for x in t.timeline if x.channel=="main")
        self.assertEqual(c.start_ms,0)
        self.assertEqual(speech.start_ms,1100)
        self.assertEqual(c.duck_end_ms,speech.start_ms)
        self.assertEqual(c.duck_gain,.28)
        self.assertGreater(c.duration_ms,speech.start_ms)
        self.assertEqual(t.timeline_duration_ms,7100)
        self.assertEqual(t.sound_report.status,"ready")
        dynamics.finalize_cached_sound(t,a,[])
        self.assertEqual(t.timeline_duration_ms,7100) # cached pre-roll isn't duplicated
        self.assertEqual(Turn.model_validate(t.model_dump()).sound_cues[0].production,"opening")
        z,_=await self.make_turn(ep,"Gracias por acompañarnos. ¡Hasta pronto!",action="outro",seconds=4,previous=[t])
        c=z.sound_cues[0]
        self.assertEqual(c.production,"closing")
        self.assertLess(c.start_ms,4000)
        self.assertGreater(c.start_ms+c.duration_ms,4000)
        self.assertGreater(z.timeline_duration_ms,7000)
        self.assertEqual(z.sound_report.status,"ready")

    async def test_live_episode_uses_local_opening_for_both_hosts(self):
        for narrator in ("gizmito","perlita"):
            req=self.request(source_mode="podcast",narrator=narrator)
            plan=await planner.create_plan(req,default_profiles());plan.approved=True
            ep=Episode(req,plan=plan)
            t=(await ep._build()).turn
            self.assertEqual(t.speaker,narrator)
            self.assertEqual(t.sound_cues[0].category,"audience_open")
        ep=Episode(self.request(mode="live"))
        dialogue=demo_dialogue("gizmito",{"action":"intro","current_section":"La casa","title":"La casa","audience_comment":None,"turns_in_section":0,"genre":"casual"}).dialogue
        dialogue.sound_design=[]
        with patch.object(providers,"generate",new=AsyncMock(return_value=providers.Generation(dialogue,"fixture"))),patch.object(providers,"direct_sound",new=AsyncMock()) as extra:
            t=(await ep._build()).turn
            extra.assert_not_awaited()
            self.assertEqual(t.sound_cues[0].category,"audience_open")
            dialogue.sound_design=None
            t=(await ep._build()).turn
            extra.assert_not_awaited()
            self.assertEqual(t.sound_cues[0].category,"audience_open")

    async def test_room_and_positive_reactions_with_actual_cooldown(self):
        ep=Episode(self.request(genre="comedy"))
        first,_=await self.make_turn(ep,"¡Mi alquiler cuesta dos croquetas!",emotion="amused",gesture="laugh",seconds=5)
        self.assertEqual(len(first.sound_cues),2)
        self.assertEqual({c.category for c in first.sound_cues},{"audience_room","audience_laugh"})
        self.assertGreater(first.sound_cues[0].loop_length_ms,0)
        next_turn,_=await self.make_turn(ep,"¡No me digas!",emotion="surprised",seconds=4,previous=[first],beat=1)
        self.assertTrue(next_turn.sound_report.ambient_continued)
        self.assertEqual([c.category for c in next_turn.sound_cues],["audience_room"])
        self.assertTrue(any("8 s" in n or "18 s" in n for n in next_turn.sound_report.policy_notes))
        long,_=await self.make_turn(ep,"Continuemos con otro detalle del programa.",seconds=6,previous=[first,next_turn],beat=1)
        pending,a=await self.make_turn(ep,"¡Por fin lo logré!",emotion="happy",seconds=5,design=[SoundDirection(category="audience_cheer",anchor="¡Por fin lo logré!",placement="after")],previous=(),final=False)
        self.assertTrue(any(c.category=="audience_cheer" for c in pending.sound_cues))
        # Consume against actual order: the first laugh happened less than
        # 18 seconds before the new cue, even though speculative audio was ready.
        dynamics.finalize_cached_sound(pending,a,[first,next_turn,long])
        # The 18s boundary is clock-based; cover both sides using known duration.
        elapsed=sum(soundstage._length(t)+soundstage._pause(t) for t in [first,next_turn,long])
        first_spot=next(c for c in first.sound_cues if c.production=="reaction")
        at=elapsed-first_spot.start_ms+5000
        self.assertLess(at,18000)
        self.assertFalse(any(c.category=="audience_cheer" for c in pending.sound_cues))
        self.assertTrue(any("18 s" in n or "8 s" in n for n in pending.sound_report.policy_notes))
        later,_=await self.make_turn(ep,"Seguimos conversando con tranquilidad.",seconds=20,previous=[first,next_turn,long],beat=2)
        ready,_=await self.make_turn(ep,"¡Por fin lo logré!",emotion="happy",seconds=5,design=[SoundDirection(category="audience_cheer",anchor="¡Por fin lo logré!",placement="after")],previous=[first,next_turn,long,later],beat=2)
        self.assertTrue(any(c.category=="audience_cheer" for c in ready.sound_cues))

    async def test_no_fake_response_to_comment_or_serious_topic(self):
        ep=Episode(self.request())
        proposal=SoundDirection(category="audience_laugh",anchor="¡Qué risa!",placement="after")
        for action in ("answer_comment","comment_followup"):
            t,_=await self.make_turn(ep,"¡Qué risa!",action=action,emotion="amused",gesture="laugh",design=[proposal])
            self.assertFalse(any(c.category.startswith("audience_") for c in t.sound_cues))
        t,_=await self.make_turn(ep,"Estaba muy triste por la muerte de su amigo.",emotion="sad")
        self.assertFalse(any(c.production=="reaction" for c in t.sound_cues))
        for genre in ("horror","debate"):
            serious=Episode(self.request(genre=genre))
            self.assertEqual(soundstage.audience_mode(serious.request),"off")
            t,_=await self.make_turn(serious,"Este es el saludo.",action="intro")
            self.assertFalse(any(c.category.startswith("audience_") for c in t.sound_cues))
        self.assertEqual(soundstage.audience_mode(self.request(genre="horror",audience_mode="live")),"bookends")
        self.assertEqual(soundstage.audience_mode(self.request(source_kind="factual")),"off")
        self.assertEqual(soundstage.audience_mode(self.request(source_mode="story_read")),"bookends")
        off=Episode(self.request(audience_mode="off"))
        t,_=await self.make_turn(off,"Este es el saludo.",action="intro")
        self.assertFalse(any(c.production for c in t.sound_cues))
        silent=Episode(self.request(sound_level=0))
        t,_=await self.make_turn(silent,"Bienvenidos.",action="intro")
        self.assertFalse(t.sound_cues)
        self.assertEqual(t.timeline_duration_ms,6000)

    def test_all_new_assets_are_measured_rotating_local_files(self):
        assets=soundstage.catalog()
        for cat in soundstage.AUDIENCE_PRODUCTION|soundstage.AUDIENCE_REACTIONS:
            variants=[a for a in assets.values() if a["category"]==cat]
            self.assertEqual(len(variants),4)
            self.assertEqual(len({a["sha256"] for a in variants}),4)
            self.assertTrue(all(a["generation_id"] and a["source_sha256"] and a["clip_levels_dbfs"] for a in variants))
        self.assertEqual(len(assets),160)

    @unittest.skipUnless(exporter.available(),"FFmpeg requerido")
    async def test_real_ffmpeg_opening_ducking_and_clean_export(self):
        ep=Episode(self.request())
        intro,_=await self.make_turn(ep,"¡Bienvenidos a nuestro podcast!",action="intro",seconds=6)
        closing,_=await self.make_turn(ep,"Gracias por acompañarnos.",action="outro",seconds=6,previous=[intro])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);voice=p/"voice.mp3"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","anullsrc=r=44100:cl=mono","-t","6","-c:a","libmp3lame",str(voice)],check=True)
            def samples(path):
                a=array.array("h");a.frombytes(path.read_bytes());return a
            def rms(a,start,end):
                w=a[round(44100*start):round(44100*end)]
                return math.sqrt(sum(x*x for x in w)/max(1,len(w)))
            for t in [intro,closing]:
                live=p/(t.action+".pcm");clean=p/(t.action+"-clean.pcm")
                exporter._render_scene(t,voice,None,live,"live")
                exporter._render_scene(t,voice,None,clean,"clean")
                a,b=samples(live),samples(clean)
                self.assertEqual(len(a),round(t.timeline_duration_ms*44.1))
                self.assertEqual(len(b),264600)
                self.assertEqual(max(map(abs,b)),0)
                if t.action=="intro":
                    self.assertGreater(rms(a,.2,.75),500)
                    self.assertGreater(rms(a,1.3,2.0),50) # audible under greeting
                    self.assertLess(rms(a,1.3,2.0),rms(a,.2,.75)*.65)
                    self.assertLess(rms(a,4.4,5.0),10)
                else:
                    self.assertGreater(rms(a,6.1,7.0),300)
                    self.assertLess(rms(a,0,5.5),10)
