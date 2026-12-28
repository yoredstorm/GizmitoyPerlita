"""Actual clock, ambient continuity, manual cues, and real FFmpeg rendering."""
import array
import math
import subprocess
import tempfile
import unittest
from pathlib import Path

from app import dynamics,exporter,soundstage
from app.director import Episode
from app.models import EpisodeRequest,SoundDirection,SoundReport
from test_live_buffer import result

class SoundPolicy105(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.ep=Episode(EpisodeRequest(title="Tormenta",guide="Llovía, los hermanos escucharon un golpe.",mode="demo",
                    source_kind="story",genre="horror",sound_enabled=True))
    async def turn(self,text,seconds,design,previous=(),beat=0,action="narrate",final=True):
        t=(await self.ep._build()).turn
        t.index=len(previous)+1;t.action=action;t.beat_index=beat;t.dialogue.text=text
        t.sound_policy_version="scene_v1"  # original timing/cooldown contract
        t.sound_report=SoundReport(source="hybrid",status="planned")
        t.sound_cues=soundstage.choose(t,previous,self.ep.id,design=design,source_kind="story")
        r=result(text,seconds)
        dynamics.attach_scene("ep",t,dynamics.SceneAudio(r),previous if final else None)
        return t,r
    def direction(self,cat,anchor,placement="during",**kwargs):
        return SoundDirection(category=cat,anchor=anchor,placement=placement,**kwargs)

    async def test_two_layers_continuity_and_same_variant_cooldown(self):
        first="La lluvia caía. Toc toc."
        t,r=await self.turn(first,5,[self.direction("rain","La lluvia caía.",scope="scene"),
                  self.direction("knock","Toc toc.","after",asset_id="knock_01")])
        self.assertEqual(len(t.sound_cues),2)
        bed=next(c for c in t.sound_cues if c.bed);spot=next(c for c in t.sound_cues if not c.bed)
        self.assertGreaterEqual(bed.loop_length_ms,12000)
        self.assertGreater(bed.start_ms+bed.duration_ms,spot.start_ms)
        self.assertGreater(t.sound_tail_ms,0)
        second="Toc toc. Nos miramos."
        u,_=await self.turn(second,3,[self.direction("knock","Toc toc.","after",asset_id="knock_02")],[t])
        self.assertTrue(u.sound_report.ambient_continued)
        self.assertEqual(len(u.sound_cues),1)
        self.assertTrue(any("8 s" in n or "ocupa" in n for n in u.sound_report.policy_notes))
        carry=u.sound_cues[0]
        self.assertEqual(carry.asset_id,bed.asset_id)
        self.assertEqual(carry.loop_phase_ms,(bed.loop_phase_ms+bed.duration_ms)%bed.loop_length_ms)
        self.assertEqual(u.timeline_duration_ms,3000) # no ghost pause when sound rejected
        # Different asset after >8 sec can play, same asset after <30 sec cannot.
        v,_=await self.turn("Toc toc. ¡Otra vez!",12,[self.direction("knock","¡Otra vez!","after",asset_id="knock_01")],[t,u])
        self.assertTrue(any("30 s" in n for n in v.sound_report.policy_notes))
        w,_=await self.turn("Toc toc.",4,[self.direction("knock","Toc toc.","after",asset_id="knock_03")],[t,u,v])
        self.assertTrue(any(not c.bed for c in w.sound_cues))

    async def test_no_bed_across_chat_or_block_and_stop(self):
        t,r=await self.turn("Llovía sin parar.",7,[self.direction("rain","Llovía sin parar.",scope="scene")])
        self.assertTrue(t.sound_cues[0].loop_length_ms)
        u,_=await self.turn("Hola, gracias.",3,[],[t],action="answer_comment")
        self.assertFalse(u.sound_cues);self.assertEqual(u.sound_tail_ms,0)
        v,_=await self.turn("Otro tema.",3,[],[t],beat=1)
        self.assertFalse(v.sound_cues)
        text="Escucha. Dejó de llover. Todo quedó tranquilo."
        w,_=await self.turn(text,9,[self.direction("rain","Dejó de llover.","after",scope="stop")],[t])
        self.assertTrue(w.sound_report.ambient_continued)
        self.assertLess(w.sound_cues[0].duration_ms,w.timeline_duration_ms)
        self.assertEqual(w.sound_cues[0].fade_out_ms,1500)
        z,_=await self.turn("Seguimos...",3,[],[t,w])
        self.assertFalse(z.sound_cues)

    async def test_reconcile_prefetched_scene_with_actual_order(self):
        first,_=await self.turn("Toc toc.",4,[self.direction("knock","Toc toc.","after",asset_id="knock_01")])
        pending,r=await self.turn("Toc toc. ¿Quién será?",4,[self.direction("knock","Toc toc.","after",asset_id="knock_02")],final=False)
        self.assertTrue(pending.sound_cues);self.assertFalse(pending.sound_report.finalized)
        # Prior actual turn only known at consume; remove inserted hold along with cue.
        dynamics.finalize_cached_sound(pending,r.alignment,[first])
        self.assertFalse(pending.sound_cues)
        self.assertTrue(pending.sound_report.finalized)
        self.assertEqual(pending.timeline_duration_ms,4000)

    def test_manual_markers_are_not_spoken_and_validate_catalog(self):
        clean,d=soundstage.parse_script_markers("[amb:rain_05] Llueve afuera. Llamaron a la puerta. [sfx:knock_02]")
        self.assertNotIn("[",clean)
        self.assertEqual(len(d),2)
        self.assertEqual(d[0].scope,"scene");self.assertEqual(d[1].asset_id,"knock_02")
        for cue in d:self.assertEqual(clean.count(cue.anchor),1)
        clean,d=soundstage.parse_script_markers("Dejó de llover. [amb:silencio]")
        self.assertEqual(d[0].scope,"stop");self.assertEqual(clean,"Dejó de llover.")
        with self.assertRaises(ValueError):soundstage.parse_script_markers("Hola [sfx:inventado]")

    @unittest.skipUnless(exporter.available(),"FFmpeg requerido")
    async def test_real_loop_export_tail_and_clean(self):
        t,r=await self.turn("Afuera llovía.",18,[self.direction("rain","Afuera llovía.",scope="scene",asset_id="rain_05")])
        c=t.sound_cues[0]
        self.assertGreater(c.duration_ms,c.loop_length_ms)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);voice=root/"voice.mp3";pcm=root/"live.pcm";clean=root/"clean.pcm"
            subprocess.run(["ffmpeg","-loglevel","error","-f","lavfi","-i","anullsrc=r=44100:cl=mono","-t","18","-c:a","libmp3lame",str(voice)],check=True)
            exporter._render_scene(t,voice,None,pcm,"live")
            exporter._render_scene(t,voice,None,clean,"clean")
            a=array.array("h");a.frombytes(pcm.read_bytes())
            b=array.array("h");b.frombytes(clean.read_bytes())
            self.assertEqual(len(a),round(44100*(t.timeline_duration_ms+t.sound_tail_ms)/1000))
            self.assertEqual(len(b),18*44100)
            self.assertGreater(max(map(abs,a[13*44100:14*44100])),100)
            self.assertGreater(max(map(abs,a[18*44100:18*44100+10000])),100)
            self.assertEqual(max(map(abs,b)),0)

    def test_bed_sources_and_length(self):
        assets=soundstage.catalog()
        beds=[a for a in assets.values() if a.get("scene_loop") and a.get("model")=="local_crossfade"]
        self.assertEqual(len(beds),12)
        for item in beds:
            self.assertEqual(item["duration_ms"],12000)
            self.assertEqual(item["playback_start_ms"],0)
            self.assertEqual(len(item["derived_from"]),4)
            self.assertTrue(all(id in assets and not assets[id].get("scene_loop") for id in item["derived_from"]))
