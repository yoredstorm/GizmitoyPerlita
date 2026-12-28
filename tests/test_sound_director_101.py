import asyncio
import array
import json
import math
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock,patch

from app import dialogue_wire,dynamics,exporter,providers,sound_prompt,soundstage
from app.director import Episode,demo_dialogue
from app.models import EpisodeRequest,SoundDirection,SoundReport
from app.storage import Store
from test_live_buffer import result

def proposal(cat,anchor,placement="after",intensity="normal"):
    return SoundDirection(category=cat,anchor=anchor,placement=placement,intensity=intensity,reason="Momento narrativo")

class SoundDirector(unittest.IsolatedAsyncioTestCase):
    def make(self,**kw):
        args=dict(title="Tres pares de patas",guide="En el silencio del dormitorio escuchamos unas uñas y golpes.",genre="horror",source_kind="story",mode="demo",sound_enabled=True)
        args.update(kw)
        return Episode(EpisodeRequest(**args))
    async def make_turn(self,text):
        t=(await self.make()._build()).turn
        t.action="narrate"
        t.sound_policy_version="scene_v1"  # contract of persisted 1.0–1.6 scenes
        t.genre="horror"
        t.dialogue.text=text
        t.sound_cues=[]
        t.sound_report=SoundReport(source="novita_dialogue",status="planned")
        return t

    def test_examples_no_hallucinations_or_ambiguous_anchors(self):
        text="Escuchamos un golpe. Luego toc toc."
        self.assertEqual(sound_prompt.decode([],text),[])
        self.assertIsNone(sound_prompt.decode([{"category":"explosion","anchor":"golpe"}],text))
        self.assertIsNone(sound_prompt.decode([{"category":"knock","anchor":"una puerta se abrió"}],text))
        self.assertIsNone(sound_prompt.decode([{"category":"knock","anchor":"toc"}],text))
        self.assertEqual(sound_prompt.decode([proposal("knock","Escuchamos un golpe.").model_dump()],text)[0].category,"knock")

    async def test_negative_examples_and_semantic_categories(self):
        t=await self.make_turn("No oímos ningún golpe ni pasos.")
        self.assertFalse(soundstage.choose(t,[],"episode",design=[proposal("footsteps",t.dialogue.text)],source_kind="story"))
        t=await self.make_turn("El próximo paso será analizar la lluvia de ideas.")
        self.assertFalse(soundstage.choose(t,[],"episode",design=[proposal("rain","lluvia de ideas","during")],source_kind="story"))
        t=await self.make_turn("De pronto, alguien llamó a nuestra puerta.")
        cues=soundstage.choose(t,[],"episode",design=[proposal("knock",t.dialogue.text)],source_kind="story")
        self.assertEqual(cues[0].category,"knock")
        self.assertGreater(cues[0].gain,0)

    async def test_wire_provider_includes_director_prompt_and_validates_json(self):
        text="Alguien llamó a la puerta."
        response={"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"text":text,"sound_design":[proposal("knock",text).model_dump()]})}}],"usage":{"prompt_tokens":30,"completion_tokens":20}}
        with patch.object(providers,"post",new=AsyncMock(return_value=response)) as provider:
            gen=await providers.generate("gizmito",{"genre":"horror","sound_enabled":True,"action":"narrate"})
            self.assertEqual(gen.dialogue.sound_design[0].category,"knock")
            payload=provider.call_args.args[3]
            self.assertIn("DIRECCIÓN SONORA",payload["messages"][0]["content"])
            self.assertIn("sound_design",payload["messages"][0]["content"])

    async def test_integrated_model_annotation_no_extra_call(self):
        ep=self.make(mode="live")
        d=demo_dialogue("gizmito",{"action":"intro","current_section":"Una historia","title":"Tres pares","audience_comment":None,"turns_in_section":0,"genre":"horror"}).dialogue
        d.text="Bienvenidos. Esta noche les contaré algo inquietante."
        d.sound_design=[proposal("chime","Bienvenidos.","before")]
        with patch.object(providers,"generate",new=AsyncMock(return_value=providers.Generation(d,"fixture"))),patch.object(providers,"direct_sound",new=AsyncMock()) as extra:
            t=(await ep._build()).turn
            self.assertEqual(t.sound_report.source,"novita_dialogue")
            self.assertEqual(t.sound_cues[0].category,"chime")
            extra.assert_not_awaited()

    async def test_explicit_silence_no_extra_call(self):
        ep=self.make(mode="live")
        d=demo_dialogue("gizmito",{"action":"intro","current_section":"Una historia","title":"Tres pares","audience_comment":None,"turns_in_section":0,"genre":"horror"}).dialogue
        d.sound_design=[]
        with patch.object(providers,"generate",new=AsyncMock(return_value=providers.Generation(d,"fixture"))),patch.object(providers,"direct_sound",new=AsyncMock()) as extra:
            t=(await ep._build()).turn
            self.assertEqual(t.sound_report.status,"silence")
            self.assertFalse(t.sound_cues)
            extra.assert_not_awaited()

    async def test_missing_annotation_bounded_director_or_low_reserve(self):
        ep=self.make(mode="live")
        d=demo_dialogue("gizmito",{"action":"intro","current_section":"Una historia","title":"Tres pares","audience_comment":None,"turns_in_section":0,"genre":"horror"}).dialogue
        d.text="Bienvenidos al programa."
        with patch.object(providers,"generate",new=AsyncMock(return_value=providers.Generation(d,"fixture"))),patch.object(providers,"direct_sound",new=AsyncMock(return_value=([proposal("chime",d.text,"before")],20,40,30))) as extra:
            t=(await ep._build()).turn
            self.assertEqual(t.sound_report.source,"novita_director")
            self.assertEqual(t.sound_report.input_tokens,40)
            self.assertEqual(t.sound_cues[0].category,"chime")
            extra.assert_awaited_once()
            t=(await ep._build(allow_sound_lookup=False)).turn
            self.assertEqual(t.sound_report.source,"local_fallback")
            self.assertEqual(extra.await_count,1)

    async def test_approved_script_proposals(self):
        from app.planner import dialog_from_line
        from app.editorial_wire import decode_line
        text="Se escucharon pasos. Nadie se movía."
        line=decode_line({"text":text,"sound_design":[proposal("footsteps","Se escucharon pasos.").model_dump()]},
                         "gizmito",1,"horror",True,True)
        self.assertEqual(dialog_from_line(line,"horror","none").sound_design[0].category,"footsteps")

    async def test_after_exact_phrase_inserts_reproducible_pause(self):
        text="Escuchamos unos pasos. Nadie se movió."
        t=await self.make_turn(text)
        t.sound_cues=soundstage.choose(t,[],"episode",design=[proposal("footsteps","Escuchamos unos pasos.","after","accent")],source_kind="story")
        main=result(text,6)
        dynamics.attach_scene("ep",t,dynamics.SceneAudio(main))
        cue=t.sound_cues[0]
        self.assertEqual(cue.timing,"exact")
        self.assertGreater(cue.start_ms,2000)
        self.assertGreater(cue.hold_ms,0)
        self.assertGreater(t.timeline_duration_ms,6000)
        self.assertTrue(any(e.kind=="pause" and e.start_ms==cue.start_ms for e in t.timeline))
        self.assertTrue(all(not(e.channel and e.start_ms<cue.start_ms+cue.hold_ms and e.end_ms>cue.start_ms) for e in t.timeline))
        self.assertEqual(t.sound_report.status,"ready")
        self.assertEqual(t.dialogue.text,text)

    async def test_missing_alignment_does_not_play_randomly_at_start(self):
        t=await self.make_turn("Primero silencio. Luego se oyó un crujido. Nos escondimos.")
        t.sound_cues=soundstage.choose(t,[],"ep",design=[proposal("creak","Luego se oyó un crujido.")],source_kind="story")
        main=result("different",6)
        dynamics.attach_scene("ep",t,dynamics.SceneAudio(main))
        self.assertFalse(t.sound_cues)
        self.assertEqual(t.sound_report.status,"omitted")
        self.assertTrue(t.sound_report.warnings)

    @unittest.skipUnless(exporter.available(),"FFmpeg requerido")
    async def test_real_audio_cue_in_correct_window_and_clean_excludes_it(self):
        t=await self.make_turn("Escuchamos unos pasos. Nadie se movió.")
        t.sound_cues=soundstage.choose(t,[],"ep",design=[proposal("footsteps","Escuchamos unos pasos.","after","accent")],source_kind="story")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);main=root/"voice.mp3";live=root/"live.pcm";clean=root/"clean.pcm"
            subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-f","lavfi","-i","anullsrc=r=44100:cl=mono","-t","6","-c:a","libmp3lame",str(main)],check=True)
            r=result(t.dialogue.text,6);r.mp3=main.read_bytes()
            dynamics.attach_scene("ep",t,dynamics.SceneAudio(r))
            cue=t.sound_cues[0]
            exporter._render_scene(t,main,None,live,"live");exporter._render_scene(t,main,None,clean,"clean")
            a=array.array("h");a.frombytes(live.read_bytes())
            b=array.array("h");b.frombytes(clean.read_bytes())
            start=round(cue.start_ms*44100/1000);end=round((cue.start_ms+cue.duration_ms)*44100/1000)
            self.assertLess(max(abs(x) for x in a[:start-441]),20)
            self.assertGreater(max(abs(x) for x in a[start:end]),300)
            self.assertLess(max(abs(x) for x in a[end+441:]),20)
            self.assertEqual(max(abs(x) for x in b),0)
            self.assertGreater(len(a),len(b))
            print("SFX real:",cue.category,"gain",cue.gain,"start",cue.start_ms,"duration",cue.duration_ms,"peak",max(abs(x) for x in a[start:end]))

    def test_all_assets_have_measurements_and_safe_calibrated_peaks(self):
        self.assertEqual(len(soundstage.catalog()),160)
        for a in soundstage.catalog().values():
            self.assertIn("loudness_lufs",a)
            self.assertIn("peak_dbfs",a)
            gain=soundstage.calibrated_gain(a,"normal",1)
            self.assertGreater(gain,0)
            self.assertLessEqual(a["peak_dbfs"]+20*math.log10(gain),-4.9)
        self.assertGreater(soundstage.calibrated_gain(soundstage.catalog()["footsteps_01"],"normal",1),1)

    async def test_feedback_remains_persistent_and_changes_gain(self):
        t=await self.make_turn("Alguien llamó a nuestra puerta.")
        ep=self.make()
        t.sound_cues=soundstage.choose(t,[],"ep",design=[proposal("knock",t.dialogue.text)],source_kind="story")
        c=t.sound_cues[0]
        t.sound_feedback={c.asset_id:"too_quiet"}
        ep.turns.append(t)
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));store.save_episode(ep)
            examples=store.sound_examples(ep.request.mode,ep.request.genre)
            self.assertEqual(examples[0]["rating"],"too_quiet")
            self.assertEqual(examples[0]["category"],"knock")
            self.assertEqual(Store(Path(tmp)).sound_examples(ep.request.mode,ep.request.genre),examples)
            self.assertFalse(store.sound_examples(ep.request.mode,"comedy"))

class FeedbackHTTP(unittest.TestCase):
    def test_operator_feedback_api_rejects_nonexistent_or_ambiguous_anchor(self):
        from fastapi.testclient import TestClient
        from app.main import app
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PODCAST_DATA_DIR":tmp}),TestClient(app) as client:
            r=client.post("/api/episodes",json={"title":"Terror","guide":"Una historia de miedo y misterio.","genre":"horror","sound_enabled":True})
            self.assertEqual(r.status_code,201,r.text)
            base="/api/episodes/"+r.json()["id"]
            step=client.post(base+"/step")
            self.assertEqual(step.status_code,200,step.text)
            snap=client.get(base).json();turn=snap["turns"][0];self.assertTrue(turn["sound_cues"])
            path=base+"/turns/1"
            asset=turn["sound_cues"][0]["asset_id"]
            self.assertEqual(client.post(path+"/sound-feedback",json={"asset_id":"no-existe","rating":"correct"}).status_code,404)
            self.assertEqual(client.post(path+"/sound-feedback",json={"asset_id":asset,"rating":"too_quiet"}).status_code,200)
            wrong={"category":"knock","anchor":"texto inexistente","placement":"after"}
            self.assertEqual(client.post(path+"/sound-missing",json=wrong).status_code,422)
            exact=turn["dialogue"]["text"][:30].strip()
            self.assertEqual(client.post(path+"/sound-missing",json={**wrong,"anchor":exact}).status_code,200)
            stored=client.get(base).json()["turns"][0]
            self.assertEqual(stored["sound_feedback"][asset],"too_quiet")
            self.assertEqual(stored["sound_missing_feedback"]["anchor"],exact)
            examples=Store(Path(tmp)).sound_examples("demo","horror")
            self.assertTrue(any(x["rating"]=="missing_effect" for x in examples))
            self.assertTrue(any(x["rating"]=="too_quiet" for x in examples))

if __name__=="__main__":unittest.main()
