import asyncio
import hashlib
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
from app import soundstage,speech,exporter,conversation
from app.broadcast import Broadcast
from app.director import Episode
from app.live_buffer import ProgramBuffer
from app.models import EpisodeRequest,CommentRequest
from app.storage import Store
from test_live_buffer import until,result

class Engine100(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name))
        self.buffers=[]
    async def asyncTearDown(self):
        tasks=[]
        for b in self.buffers:
            tasks.extend(t for t in [b.producer,b.chat_task,*b.audio_jobs.values()] if t and not t.done())
            b.close()
        if tasks:await asyncio.gather(*tasks,return_exceptions=True)
    def episode(self,**kw):
        data=dict(title="El sonido del misterio",guide="La lluvia caía sobre la casa. Los pasos se acercan.",mode="demo",audio_enabled=True,track_playback=True,sound_enabled=True,fluid_dialogue=True)
        data.update(kw)
        ep=Episode(EpisodeRequest(**data),store=self.store)
        self.store.save_episode(ep)
        b=ProgramBuffer(ep);ep.program_buffer=b;self.buffers.append(b)
        return ep,b
    def test_catalog_160_distinct_files(self):
        assets=soundstage.catalog()
        self.assertEqual(len(assets),160)
        for cat in soundstage.LABELS:
            self.assertEqual(sum(a["category"]==cat for a in assets.values()),6 if cat in soundstage.LOOPABLE and cat!="audience_room" else 4)
        hashes=[]
        for a in assets.values():
            raw=soundstage.asset_path(a["id"]).read_bytes()
            digest=hashlib.sha256(raw).hexdigest()
            self.assertEqual(digest,a["sha256"]);hashes.append(digest)
            self.assertGreater(a["duration_ms"],0)
        self.assertEqual(len(set(hashes)),160)
    async def test_rotation_and_immutable_media(self):
        ep,b=self.episode()
        async def synth(text,plan):return result(text,15)
        with patch.object(speech,"synthesize",side_effect=synth):
            b.start();await until(lambda:b.status()["warmup_ready"])
            head=b.main[0][1];media=head.turn.media_id
            self.assertTrue(media);self.assertEqual(b.audio_by_id(media,"audio"),head.mp3)
            t=await b.consume();self.assertEqual(t.media_id,media)
            self.assertTrue(t.sound_cues)
            prior=[]
            for _ in range(4):
                cues=soundstage.choose(t,[],ep.id,prior_ids=prior)
                prior.append(cues[0].asset_id)
            self.assertEqual(len(set(prior)),4)
            self.assertFalse(soundstage.choose(t,[t],ep.id))
            with self.assertRaises(ValueError):ep.mark_playback(t.index,"ended","bad-media")
            ep.mark_playback(t.index,"started",media)
            self.assertFalse(t.airing_completed_at)
            ep.mark_playback(t.index,"ended",media)
            self.assertTrue(t.airing_completed_at)
            self.assertTrue(self.store.get_episode(ep.id)["turns"][0]["airing_completed_at"])
    async def test_chat_is_idempotent_and_replies_remembered_after_playback(self):
        ep,b=self.episode(sound_enabled=False)
        async def synth(text,plan):return result(text,12)
        with patch.object(speech,"synthesize",side_effect=synth):
            req=CommentRequest(platform="youtube",viewer_id="viewer-10",external_id="message-1",name="Carlos",text="¿Y el perrito?")
            c=ep.add_comment(req)
            self.assertEqual(c.id,ep.add_comment(req).id)
            other=ep.add_comment(req.model_copy(update={"platform":"twitch"}))
            self.assertNotEqual(c.id,other.id)
            b.start();await until(lambda:b.status()["warmup_ready"]);await b.consume();await b.consume()
            b.kick_chat();await until(lambda:b.chat_ready())
            t=await b.consume()
            self.assertEqual(t.action,"answer_comment")
            before=self.store.recall("demo","Carlos",t.speaker,"new-message","youtube","viewer-10")
            self.assertEqual(before[0].previous_replies,0)
            ep.mark_playback(t.index,"ended",t.media_id)
            after=self.store.recall("demo","Carlos",t.speaker,"new-message","youtube","viewer-10")
            self.assertEqual(after[0].previous_replies,1)
            isolated=self.store.recall("demo","Carlos",t.speaker,"new-message","twitch","viewer-10")
            self.assertEqual(isolated[0].previous_replies,0)
    async def test_server_schedule_pause_and_resume(self):
        ep,b=self.episode()
        at=datetime.now(timezone.utc)+timedelta(seconds=30)
        job=Broadcast(ep,at);job.start()
        self.assertEqual(self.store.broadcast_record(ep.id)["state"],"scheduled")
        self.assertEqual(len(self.store.pending_broadcasts()),1)
        await job.stop();self.assertEqual(job.state,"paused")
        self.assertFalse(self.store.pending_broadcasts())
        async def synth(text,plan):return result(text,15)
        with patch.object(speech,"synthesize",side_effect=synth),patch.object(exporter,"render_broadcast_segment",return_value=(__import__("app.stream_audio",fromlist=["quiet_packet"]).quiet_packet()[0][:417],.001)):
            job=Broadcast(ep,datetime.now(timezone.utc));job.start()
            await until(lambda:job.state=="finished",timeout=10)
            self.assertTrue(ep.turns)
            self.assertTrue(all(t.airing_completed_at for t in ep.turns))
            self.assertEqual(self.store.broadcast_record(ep.id)["state"],"finished")
    @unittest.skipUnless(exporter.available(),"FFmpeg requerido")
    async def test_real_mp3_effect_mix_and_loudness(self):
        ep,b=self.episode()
        raw=soundstage.asset_path("rain_01").read_bytes()
        sec=soundstage.catalog()["rain_01"]["duration_ms"]/1000
        async def synth(text,plan):
            r=result(text,sec);r.mp3=raw;return r
        with patch.object(speech,"synthesize",side_effect=synth):
            b.start();await until(lambda:b.status()["head_ready"])
            t=await b.consume()
            self.assertTrue(t.sound_cues)
            data,length=exporter.render_broadcast_segment(ep,t)
            self.assertGreater(len(data),1000);self.assertGreater(length,0)
            lufs,gain=speech.measure_loudness(data)
            self.assertIsNotNone(lufs);self.assertGreater(gain,0)
    async def test_accelerated_30_minute_reserve(self):
        guide="\n\n".join(f"Bloque {i}: Los hermanos conversan sobre juguetes y aventuras en casa." for i in range(24))
        ep,b=self.episode(guide=guide,turns_per_beat=6,sound_enabled=False)
        calls=0
        async def synth(text,plan):
            nonlocal calls
            calls+=1
            await asyncio.sleep(.002 if calls%7 else .02)
            return result(text,15)
        with patch.object(speech,"synthesize",side_effect=synth):
            b.start();await until(lambda:b.status()["warmup_ready"])
            seconds=0;indices=[]
            while not ep.complete:
                await until(lambda:b.status()["head_ready"],timeout=10)
                t=await b.consume()
                self.assertEqual(t.index,len(indices)+1)
                self.assertTrue(t.media_id)
                indices.append(t.index);seconds+=t.audio.duration_seconds
                ep.mark_playback(t.index,"ended",t.media_id)
                if t.index in {10,40,80}:
                    ep.add_comment(CommentRequest(name="Carlos",text=f"¿Qué opinan del bloque {t.index}?"));b.kick_chat()
            self.assertGreaterEqual(seconds,1800)
            self.assertEqual(len(indices),len(set(indices)))
            self.assertFalse(self.store.get_buffered(ep.id))

class EngineHTTP(unittest.TestCase):
    def test_catalog_schedule_and_ingress_contract(self):
        from fastapi.testclient import TestClient
        from app.main import app,episodes
        with tempfile.TemporaryDirectory() as tmp,patch.dict("os.environ",{"PODCAST_DATA_DIR":tmp,"PODCAST_CHAT_TOKEN":"test-ingress","ELEVENLABS_API_KEY":"test-voice"}),TestClient(app) as client:
            r=client.get("/api/sounds");self.assertEqual(r.status_code,200)
            self.assertEqual(sum(len(c["assets"]) for c in r.json()["categories"]),160)
            self.assertEqual(client.get("/assets/sfx/applause_01.mp3").status_code,200)
            page=client.get("/").text
            self.assertIn("server-start",page);self.assertIn(f"app.js?v={app.version}",page)
            r=client.post("/api/episodes",json={"title":"Podcast","guide":"Una pauta narrativa de prueba.","audio_enabled":True,"track_playback":True})
            self.assertEqual(r.status_code,201,r.text)
            base="/api/episodes/"+r.json()["id"]
            c={"name":"Ana","text":"Hola a los perros","platform":"youtube","viewer_id":"stable-viewer","external_id":"comment-123"}
            self.assertEqual(client.post(base+"/comments",json=c).status_code,422)
            self.assertEqual(client.post(base+"/chat-ingress",json=c).status_code,401)
            headers={"Authorization":"Bearer test-ingress"}
            first=client.post(base+"/chat-ingress",json=c,headers=headers)
            self.assertEqual(first.status_code,201,first.text)
            self.assertEqual(first.json()["id"],client.post(base+"/chat-ingress",json=c,headers=headers).json()["id"])
            date=(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat()
            job=client.post(base+"/broadcast/start",json={"scheduled_at":date})
            self.assertEqual(job.status_code,200,job.text)
            self.assertEqual(job.json()["state"],"scheduled")
            self.assertEqual(client.post(base+"/step").status_code,409)
            self.assertEqual(client.post(base+"/broadcast/pause").json()["state"],"paused")

if __name__=="__main__":unittest.main()
