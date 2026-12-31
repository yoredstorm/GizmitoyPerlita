import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from app import access,quality,moderation,stream_audio
from app.models import EpisodeRequest,CommentRequest
from app.director import Episode
from app.storage import Store
from datetime import datetime,timezone

class Quality1290(unittest.IsolatedAsyncioTestCase):
    async def test_moderation_persistence_and_distinguish_publication_from_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            st=Store(Path(tmp))
            ep=Episode(EpisodeRequest(title="Prueba",guide="Una historia preparada para el episodio.",continuous_show=True),store=st)
            st.save_episode(ep);c=ep.add_comment(CommentRequest(name="Ana",text="¿Qué pasó?"))
            moderation.kick(ep);await ep.moderation_task
            self.assertTrue(c.classified_at)
            restored=Episode.restore(st.get_episode(ep.id),st)
            self.assertEqual(restored.comments[0].classified_at,c.classified_at)
            while not restored.topic_done:await restored.step()
            await restored.step();await restored.step()
            r=quality.report(restored,[])
            self.assertEqual(r["audience"]["moderation"]["samples"],1)
            self.assertEqual(r["audience"]["first_publication"]["samples"],1)
            self.assertEqual(r["audience"]["first_airing"]["samples"],0)
            self.assertIsNone(r["audience"]["first_airing"]["p90_ms"])
            self.assertEqual(r["audience"]["states"]["answered"],1)
    async def test_percentiles_and_unknown(self):
        e=Episode(EpisodeRequest(title="Prueba",guide="Una historia preparada para el episodio."))
        rows=[{"kind":"provider","data":{"provider":"JEV","model":"jev-latest","ms":n,"status":"ok","attempts":1}} for n in (1,10,20,30,40,50,60,70,80,900)]
        rows.append({"kind":"provider","data":{"provider":"JEV","model":"jev-latest","ms":1500,"status":"error","attempts":3}})
        result=quality.report(e,rows)
        g=result["providers"][0]
        self.assertEqual(g["successful_latency"]["p90_ms"],80)
        self.assertEqual(g["errors"],1)
        self.assertEqual(g["attempts"],13)
        self.assertEqual(g["latency"]["max_ms"],1500)
        self.assertIsNone(quality.duration_ms("2027-01-01T00:00:02+00:00","2027-01-01T00:00:01+00:00"))
        self.assertEqual(quality.summary([None,-1])["samples"],0)
    async def test_listener_limit_and_release(self):
        from app.broadcast import Broadcast
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"PODCAST_MAX_LISTENERS":"1"}):
            ep=Episode(EpisodeRequest(title="Prueba",guide="Una historia preparada para el episodio."),store=Store(Path(tmp)))
            job=Broadcast(ep,datetime.now(timezone.utc));q=job.subscribe()
            self.assertIsNotNone(q);self.assertIsNone(job.subscribe())
            await job.unsubscribe(q);q2=job.subscribe();self.assertIsNotNone(q2)
            await job.unsubscribe(q2);self.assertEqual(job.status()["listeners"],0)

class Access1290(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        from app import main
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name))
        self.mock=patch.object(main,"get_store",return_value=self.store);self.mock.start()
        self.client=TestClient(main.app)
        self.request={"title":"Prueba","guide":"Una historia preparada para el episodio."}
        self.password="unit-test-long-password"
        import base64
        self.auth={"Authorization":"Basic "+base64.b64encode(("producer:"+self.password).encode()).decode()}
    def tearDown(self):
        self.client.close();self.mock.stop();self.tmp.cleanup()
    def test_private_studio_and_health(self):
        with patch.dict(os.environ,{"PODCAST_REQUIRE_AUTH":"1","PODCAST_ADMIN_PASSWORD":self.password,"PODCAST_ADMIN_USER":"producer"},clear=True):
            for path in ("/","/app.js","/api/config","/api/episodes","/openapi.json"):
                r=self.client.get(path);self.assertEqual(r.status_code,401,path)
                self.assertIn("Basic",r.headers["WWW-Authenticate"])
            self.assertEqual(self.client.get("/healthz").json(),{"status":"ok"})
            self.assertEqual(self.client.get("/",headers=self.auth).status_code,200)
            r=self.client.post("/api/episodes",json=self.request,headers=self.auth)
            self.assertEqual(r.status_code,201,r.text)
            self.assertEqual(r.headers["Cache-Control"],"no-store")
            eid=r.json()["id"];path="/api/episodes/"+eid+"/quality"
            self.assertEqual(self.client.get(path).status_code,401)
            self.assertEqual(self.client.get(path,headers=self.auth).status_code,200)
            self.assertEqual(self.client.post("/api/episodes",json=self.request,headers={"Authorization":"Basic invalid"}).status_code,401)
            self.assertEqual(self.client.get("/api/config",headers=self.auth).headers["X-Content-Type-Options"],"nosniff")
        with patch.dict(os.environ,{"PODCAST_REQUIRE_AUTH":"1"},clear=True):
            self.assertEqual(self.client.get("/api/config").status_code,503)
            self.assertEqual(self.client.get("/healthz").status_code,503)
    def test_chat_ingress_has_separate_token_and_public_audio_is_opt_in(self):
        with patch.dict(os.environ,{"PODCAST_REQUIRE_AUTH":"1","PODCAST_ADMIN_PASSWORD":self.password,"PODCAST_CHAT_TOKEN":"chat-token"},clear=True):
            eid=self.client.post("/api/episodes",json={**self.request,"audience_intelligence":True},headers=self.auth).json()["id"]
            path="/api/episodes/"+eid
            payload={"name":"Ana","text":"Hola","platform":"tiktok","viewer_id":"v1","external_id":"m1"}
            self.assertEqual(self.client.post(path+"/chat-ingress",json=payload).status_code,401)
            self.assertEqual(self.client.post(path+"/chat-ingress",json=payload,headers=self.auth).status_code,401)
            self.assertEqual(self.client.post(path+"/chat-ingress",json=payload,headers={"Authorization":"Bearer chat-token"}).status_code,201)
            self.assertEqual(self.client.get(path+"/broadcast/stream").status_code,401)
            self.assertEqual(self.client.get(path+"/show",headers={"Authorization":"Bearer chat-token"}).status_code,401)
            os.environ["PODCAST_PUBLIC_STREAM"]="1"
            # Authentic public stream but no active station -> 409, still no access to state or operator.
            self.assertEqual(self.client.get(path+"/broadcast/stream").status_code,409)
            self.assertEqual(self.client.get(path+"/broadcast").status_code,401)
    def test_station_cap_preserves_an_existing_station(self):
        from app import main
        with patch.dict(os.environ,{"PODCAST_MAX_ACTIVE_BROADCASTS":"1"},clear=True):
            eid=self.client.post("/api/episodes",json=self.request).json()["id"]
            running=NS(state="on_air")
            with patch.object(main,"broadcasts",{"other-episode":running}):
                r=self.client.post("/api/episodes/"+eid+"/broadcast/start")
                self.assertEqual(r.status_code,429,r.text)
                self.assertIs(main.broadcasts["other-episode"],running)
                self.assertEqual(running.state,"on_air")

    def test_cross_origin_and_body_size_protection(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(self.client.get("/api/config").status_code,200,"Local workflow preserved")
            self.assertEqual(self.client.post("/api/episodes",json=self.request,headers={"Origin":"https://different.example"}).status_code,403)
            self.assertEqual(self.client.post("/api/episodes",json=self.request,headers={"Origin":"http://testserver"}).status_code,201)
            self.assertEqual(self.client.post("/api/episodes",content=b"x"*(1024*1024+1),headers={"Content-Type":"application/json"}).status_code,413)
            self.assertEqual(self.client.post("/api/episodes",json=self.request,headers={"Sec-Fetch-Site":"cross-site"}).status_code,403)
        with patch.dict(os.environ,{"PODCAST_REQUIRE_AUTH":"1","PODCAST_ADMIN_PASSWORD":self.password,"PODCAST_ALLOWED_ORIGIN":"https://my.podcast.example"},clear=True):
            self.assertEqual(self.client.post("/api/episodes",json=self.request,headers={**self.auth,"Origin":"https://my.podcast.example"}).status_code,201)
            self.assertEqual(self.client.post("/api/episodes",json=self.request,headers={**self.auth,"Origin":"http://testserver"}).status_code,403)
            self.assertEqual(self.client.post("/api/episodes",json=self.request,headers={**self.auth,"Origin":"null"}).status_code,403)
