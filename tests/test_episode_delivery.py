"""Regression tests for variable-length approved scripts and final exports."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient
from app.main import app,episodes
from app.models import EpisodeRequest
from app import planner,editorial_wire,providers,exporter,speech,dynamics
from app.profiles import default_profiles
from app.director import Episode


class RhythmTests(unittest.TestCase):
    def setUp(self):
        episodes.clear()
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        env=patch.dict(os.environ,{"PODCAST_DATA_DIR":self.tmp.name});env.start();self.addCleanup(env.stop)
        self.client=TestClient(app)

    def test_variable_rhythm_restart_chat_and_final_transcript(self):
        for rhythm,body_count in (("dynamic",4),("extended",6)):
            r=self.client.post("/api/episodes",json={"title":"Tema de prueba","source_mode":"podcast","source_kind":"topic","guide":"","podcast_rhythm":rhythm})
            self.assertEqual(r.status_code,201,r.text)
            state=r.json();eid=state["id"];path="/api/episodes/"+eid
            self.assertEqual([len(s["lines"]) for s in state["plan"]["draft"]["segments"]],[2,body_count,body_count,body_count,2])
            self.assertEqual(self.client.get(path+"/transcript").status_code,409)
            state=self.client.post(path+"/plan/approve",json={"expected_revision":1}).json()
            expected=[(l["speaker"],l["text"]) for s in state["plan"]["draft"]["segments"] for l in s["lines"]]
            for _ in range(4):state=self.client.post(path+"/step").json()
            self.assertEqual(state["turns_in_beat"],2)
            self.assertEqual(state["plan_progress"]["lines_delivered"],4)
            self.assertEqual(self.client.post(path+"/comments",json={"name":"Ana","text":"¿Y qué opinan?"}).status_code,201)
            for _ in range(2):state=self.client.post(path+"/step").json()
            self.assertEqual(state["plan_progress"]["lines_delivered"],4)
            episodes.clear()
            while state["status"]!="finished":
                response=self.client.post(path+"/step");self.assertEqual(response.status_code,200,response.text);state=response.json()
            self.assertEqual([(t["speaker"],t["dialogue"]["text"]) for t in state["turns"] if t["script"]],expected)
            self.assertEqual(state["plan_progress"]["lines_delivered"],len(expected))
            self.assertEqual(state["plan_progress"]["gizmito_lines"],len(expected)//2)
            self.assertEqual(state["plan_progress"]["perlita_lines"],len(expected)//2)
            text=self.client.get(path+"/transcript").text
            self.assertIn("Gizmito:",text);self.assertIn("Perlita:",text)
            self.assertTrue(all(t["dialogue"]["text"] in text for t in state["turns"]))
            self.assertNotIn("Gizmito:",self.client.get(path+"/transcript?style=plain").text)
            self.assertEqual(self.client.get(path+"/audio-completo").status_code,409)

    def test_budget_preemptive_batches_and_wire(self):
        req=EpisodeRequest(title="Relato",guide="Una historia larga con detalles diferentes. "*120,
                           source_mode="podcast",source_kind="story",mode="live",podcast_rhythm="extended")
        blocks=planner.source_blocks(req);slots=editorial_wire.slots_for(blocks,req)
        groups=providers.editorial_batches(req,slots)
        self.assertGreater(len(groups),1)
        self.assertEqual([slot for group in groups for slot in group],slots)
        self.assertTrue(all(sum(s["line_count"] for s in group)<=10 for group in groups))
        self.assertTrue(all(16000<=providers.editorial_budget(req,g)<=24000 for g in groups))
        seg=next(s for s in slots if s["phase"]=="body")
        raw={"segments":[{"title":"Pistas","exchanges":[{"lead":{"text":f"Pista concreta {i}."},"cohost":{"text":f"Réplica específica {i}."}} for i in range(3)]}]}
        _,_,decoded=editorial_wire.decode_batch(raw,req,[seg],False)
        self.assertEqual([l.speaker for l in decoded[0].lines],["gizmito","perlita"]*3)
        raw["segments"][0]["exchanges"].pop()
        with self.assertRaises(editorial_wire.EditorialResponseError):editorial_wire.decode_batch(raw,req,[seg],False)


class CueTests(unittest.IsolatedAsyncioTestCase):
    async def test_approved_reaction_in_dynamic_mode_no_extra_llm_call(self):
        req=EpisodeRequest(title="La puerta",guide="El pasillo estaba oscuro. La puerta se abrió lentamente.",source_mode="podcast",
                           source_kind="story",mode="demo",genre="horror",podcast_rhythm="dynamic",dynamic_enabled=True)
        ep=Episode(req)
        plan=await planner.create_plan(req,default_profiles())
        line=plan.draft.segments[1].lines[0]
        line.text="La puerta se abrió lentamente. Entonces apareció una sombra al final del pasillo."
        line.reaction_anchor="La puerta se abrió lentamente."
        line.reaction_text="¿Sola?"
        plan.approved=True;ep.set_plan(plan)
        await ep.step();await ep.step()
        with patch.object(providers,"decide",new=AsyncMock()) as decide:
            turn=await ep.step()
            self.assertEqual(turn.interaction.kind,"interrupt")
            self.assertEqual(turn.interaction.text,"¿Sola?")
            self.assertEqual(turn.interaction.after_char,len(line.reaction_anchor))
            self.assertEqual(turn.dialogue.text,line.text)
            self.assertEqual(decide.await_count,0)
        next_turn=await ep.step()
        self.assertEqual(next_turn.speaker,"perlita")
        self.assertIsNone(next_turn.interaction)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
class MixTests(unittest.TestCase):
    def test_real_audio_mix_from_cache_and_transcript(self):
        from app.storage import Store
        # Use silence, no billable synthesis; verify timing and downloadable MP3.
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);main=folder/"fixture-main.mp3";side=folder/"fixture-side.mp3"
            for p,duration in ((main,2.0),(side,.6)):
                subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","anullsrc=r=44100:cl=mono","-t",str(duration),"-c:a","libmp3lame",str(p)],check=True)
            import asyncio
            async def setup():
                req=EpisodeRequest(title="Terror",guide="Una historia de prueba. El pasillo estaba oscuro.",mode="demo",genre="horror",dynamic_enabled=True)
                e=Episode(req,store=Store(folder/"db"))
                await e.step();await e.step()
                for t in e.turns:
                    text=t.dialogue.text;n=len(text)
                    a={"characters":list(text),"character_start_times_seconds":[i*2/n for i in range(n)],"character_end_times_seconds":[(i+1)*2/n for i in range(n)]}
                    m=speech.SpeechResult(main.read_bytes(),{"alignment":a,"normalized_alignment":None},2,n,1)
                    r=None
                    if t.interaction and t.interaction.text:
                        r=speech.SpeechResult(side.read_bytes(),{"alignment":None,"normalized_alignment":None},.6,len(t.interaction.text),1)
                    dynamics.attach_scene(e.id,t,dynamics.SceneAudio(m,r))
                    e.store.save_audio(e,t,m.mp3,m.alignment,r)
                return e
            e=asyncio.run(setup())
            self.assertTrue(any(t.interaction and t.interaction.audio for t in e.turns))
            expected=sum(t.timeline_duration_ms or 2000 for t in e.turns)/1000+e.turns[0].dialogue.voice.pause_after_ms/1000
            path=exporter.render_mp3(e,folder)
            seconds=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(path)]))
            self.assertAlmostEqual(seconds,expected,delta=.15)
            t=e.turns[1]
            txt=exporter.transcript(e.turns)
            self.assertIn(t.interaction.text,txt)
            self.assertIn(t.dialogue.text[:t.interaction.after_char].strip(),txt)
            self.assertIn(t.dialogue.text[t.interaction.after_char:].strip(),txt)
