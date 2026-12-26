import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app, episodes
from app.models import EpisodeRequest, Voice, Acting
from app.profiles import default_profiles,voice_plan,VOICE_IDS,LEGACY_VOICE_IDS
from app.storage import Store
from app import planner

class PodcastTests(unittest.TestCase):
    def setUp(self):
        episodes.clear()
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        env=patch.dict(os.environ,{"PODCAST_DATA_DIR":self.tmp.name})
        env.start();self.addCleanup(env.stop)
        self.client=TestClient(app)
    def create(self,**kwargs):
        data={"title":"El Niño y el calor en Perú","guide":"","source_mode":"podcast","source_kind":"factual"}
        data.update(kwargs)
        r=self.client.post("/api/episodes",json=data);self.assertEqual(r.status_code,201,r.text)
        state=r.json()
        return "/api/episodes/"+state["id"],state
    def post(self,path,body=None,code=200):
        r=self.client.post(path,json=body)
        self.assertEqual(r.status_code,code,r.text)
        return r.json()
    def test_approval_edit_restart_prefetch_chat_and_exact_balance(self):
        path,s=self.create()
        self.assertEqual(len(s["plan"]["draft"]["segments"]),5)
        self.assertIn("titular",s["plan"]["draft"]["caveats"][0])
        self.post(path+"/step",code=409)
        self.post(path+"/prepare",{"expected_index":1},409)
        self.post(path+"/comments",{"name":"Ana","text":"Hola"},409)
        draft=s["plan"]["draft"];draft["summary"]="Resumen editado";draft["segments"][0]["lines"][0]["text"]="Bienvenidos a este episodio de preguntas."
        update={"expected_revision":1,"draft":draft}
        r=self.client.put(path+"/plan",json=update);self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["plan"]["revision"],2)
        self.assertEqual(self.client.put(path+"/plan",json=update).status_code,409)
        episodes.clear()
        s=self.post(path+"/plan/approve",{"expected_revision":2})
        self.assertTrue(s["plan"]["approved"])
        expected=[(l["speaker"],l["text"]) for seg in s["plan"]["draft"]["segments"] for l in seg["lines"]]
        self.post(path+"/prepare",{"expected_index":1})
        episodes.clear()
        s=self.post(path+"/step")
        self.assertEqual(s["plan_progress"]["lines_delivered"],1)
        self.post(path+"/comments",{"name":"Ana","text":"¿Qué opinan?"},201)
        s=self.post(path+"/step");self.assertEqual(s["plan_progress"]["lines_delivered"],1)
        s=self.post(path+"/step");self.assertEqual(s["plan_progress"]["lines_delivered"],1)
        self.assertEqual(s["comments"][0]["status"],"answered")
        for _ in range(len(expected)-1):
            s=self.post(path+"/step")
        actual=[(t["speaker"],t["dialogue"]["text"]) for t in s["turns"] if t["script"]]
        self.assertEqual(actual,expected)
        self.assertEqual(s["plan_progress"]["gizmito_lines"],5)
        self.assertEqual(s["plan_progress"]["perlita_lines"],5)
        self.assertEqual(s["plan_progress"]["lines_delivered"],10)
        self.assertEqual(s["status"],"finished")
        self.assertEqual(self.client.put(path+"/plan",json=update).status_code,409)
    def test_story_order_and_invalid_host(self):
        source="La puerta se abrió. Una sombra cruzó el corredor. "*35+"Al final encontraron la llave."
        path,s=self.create(title="La sombra",guide=source,source_kind="story",genre="horror",narrator="perlita")
        p=s["plan"]
        self.assertTrue(p["source_blocks"])
        self.assertEqual(" ".join(" ".join(p["source_blocks"]).split())," ".join(source.split()))
        draft=p["draft"];draft["segments"][1]["lines"][1]["speaker"]="perlita"
        self.assertEqual(self.client.put(path+"/plan",json={"expected_revision":1,"draft":draft}).status_code,422)
        s=self.post(path+"/plan/regenerate",{"expected_revision":1})
        self.assertEqual(s["plan"]["revision"],2)
        s=self.post(path+"/plan/approve",{"expected_revision":2})
        self.assertEqual(self.post(path+"/step")["turns"][0]["speaker"],"perlita")
    def test_warning_needs_acknowledgement(self):
        path,s=self.create()
        ep=episodes[s["id"]];ep.plan.review="needs_revision";ep.store.save_episode(ep)
        self.post(path+"/plan/approve",{"expected_revision":1},409)
        self.assertTrue(self.post(path+"/plan/approve",{"expected_revision":1,"acknowledge_warning":True})["plan"]["approved_with_warning"])
    def test_invalid_missing_source(self):
        for mode,kind in [("guide","topic"),("podcast","story"),("story_read","story")]:
            r=self.client.post("/api/episodes",json={"title":"Test","source_mode":mode,"source_kind":kind,"guide":""})
            self.assertEqual(r.status_code,422)

class VoiceDirectionTests(unittest.TestCase):
    def test_horror_uses_expressive_tag_and_classic_does_not(self):
        p=default_profiles()["gizmito"]
        v=Voice(tone="whisper",pace=.95,pitch="low",energy=.4,pause_after_ms=600)
        acting=Acting(emotion="afraid",intensity=.85,gesture="look_around",look_at="other_host",ears="back",tail="still")
        expressive=voice_plan(p,v,acting,"horror",True)
        self.assertEqual(expressive.model_id,"eleven_v4")
        self.assertEqual(expressive.delivery_tag,"whispers")
        self.assertLess(expressive.output_gain,1)
        self.assertNotIn("style",expressive.provider_settings())
        self.assertNotIn("delivery_tag",expressive.provider_settings())
        classic=voice_plan(p,v,acting,"horror",False)
        self.assertIsNone(classic.delivery_tag)
        self.assertGreater(classic.speed,expressive.speed)
    def test_migration_preserves_custom_profile(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(d)
            g,p=[store.profiles()[h] for h in ("gizmito","perlita")]
            store.update_profile("gizmito",g.version,g.settings.model_copy(update={"voice_id":LEGACY_VOICE_IDS["gizmito"],"personality":"Personalidad editada"}))
            store.update_profile("perlita",p.version,p.settings.model_copy(update={"voice_id":"customVoice12345"}))
            migrated=Store(d).profiles()
            self.assertEqual(migrated["gizmito"].settings.voice_id,VOICE_IDS["gizmito"])
            self.assertEqual(migrated["gizmito"].settings.personality,"Personalidad editada")
            self.assertEqual(migrated["perlita"].settings.voice_id,"customVoice12345")
            self.assertEqual(Store(d).profiles()["gizmito"].version,migrated["gizmito"].version)
