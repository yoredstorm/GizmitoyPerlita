import asyncio
import os
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from app.director import Episode, demo_dialogue
from app.main import app, episodes
from app.models import CommentRequest, Decision, EpisodeRequest
from app.storage import Store
from app import providers, speech

def req(audio=False, mode="demo"):
    return EpisodeRequest(title="Aventuras",guide="Gizmito conversa sobre un paseo.\n\nPerlita habla del descanso.",
                          mode=mode,turns_per_beat=3,audio_enabled=audio)

def audio_result():
    alignment={"characters":["a"],"character_start_times_seconds":[0],"character_end_times_seconds":[0.5]}
    return speech.SpeechResult(b"ID3-test",{"alignment":alignment,"normalized_alignment":None},.5,1,10)

class BufferTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store=Store(self.temp.name)

    async def test_prepared_turn_does_not_publish_or_remember_until_step(self):
        e=Episode(req(),store=self.store)
        await e.step()
        c=e.add_comment(CommentRequest(name="Carlos",text="¿Te gusta viajar?"))
        ready=await e.prepare(expected_index=2)
        self.assertEqual(ready["status"],"ready")
        self.assertEqual(len(e.turns),1)
        self.assertEqual(c.status,"pending")
        self.assertEqual(self.store.list_viewers("demo"),[])
        self.assertEqual(e.cursor,0)
        t=await e.step()
        self.assertTrue(t.prefetched)
        self.assertEqual(t.action,"answer_comment")
        self.assertEqual(t.comment_id,c.id)
        self.assertEqual(len(self.store.list_viewers("demo")),1)
        self.assertEqual(e.active_comment_id,c.id)
        self.assertIsNone(self.store.get_prepared(e.id))

    async def test_duplicate_prepare_and_replay_are_cached_after_restart(self):
        e=Episode(req(audio=True),store=self.store)
        await e.step()
        with patch.object(speech,"synthesize",new=AsyncMock(return_value=audio_result())) as synth:
            a,b=await asyncio.gather(e.prepare(2),e.prepare(2))
            self.assertEqual(a,b)
            self.assertEqual(a["status"],"ready")
            self.assertEqual(synth.await_count,1)
            self.assertEqual(len(e.turns),1)
            self.assertIsNone(self.store.get_audio(e.id,2))
            restored=Episode.restore(self.store.get_episode(e.id),Store(self.temp.name))
            self.assertEqual(restored.buffer_status()["status"],"ready")
            t=await restored.step()
            self.assertTrue(t.prefetched)
            self.assertEqual(t.audio.bytes,len(b"ID3-test"))
            self.assertEqual(self.store.get_audio(e.id,2)[0],b"ID3-test")
            self.assertEqual(synth.await_count,1)
            # A delayed duplicate request for the already consumed index
            # cannot trigger charges for a later turn.
            await restored.prepare(2)
            self.assertEqual(synth.await_count,1)

    async def test_late_comment_is_next_available_decision(self):
        e=Episode(req(),store=self.store)
        await e.step()
        await e.prepare(2)
        comment=e.add_comment(CommentRequest(name="Ana",text="¡Hola!"))
        t=await e.step()
        self.assertIn(t.action,{"narrate","banter"})
        self.assertEqual(comment.status,"pending")
        await e.prepare(3)
        r=await e.step()
        self.assertEqual(r.action,"answer_comment")
        self.assertEqual(r.comment_id,comment.id)
        self.assertEqual(e.cursor,0)
        await e.prepare(4)
        self.assertEqual((await e.step()).action,"comment_followup")
        self.assertEqual((await e.step()).action,"resume_guide")

    async def test_voice_error_preserves_draft_and_commits_text(self):
        e=Episode(req(audio=True),store=self.store)
        await e.step()
        with patch.object(speech,"synthesize",new=AsyncMock(side_effect=speech.SpeechError("Voz ocupada",429))) as synth:
            status=await e.prepare(2)
            self.assertEqual(status["status"],"text_ready")
            self.assertIn("Voz ocupada",status["audio_error"])
            self.assertEqual((await e.prepare(2))["status"],"text_ready")
            self.assertEqual(synth.await_count,1)
        turn=await e.step()
        self.assertTrue(turn.prefetched)
        self.assertIsNone(turn.audio)
        self.assertEqual(len(e.turns),2)

    async def test_disabled_mode_retains_existing_but_does_not_create_new(self):
        e=Episode(req(),store=self.store)
        await e.step()
        await e.prepare(2)
        e.request=e.request.model_copy(update={"prefetch_enabled":False})
        self.assertEqual((await e.prepare(2))["status"],"ready")
        self.assertTrue((await e.step()).prefetched)
        self.assertEqual((await e.prepare(3))["status"],"idle")
        self.assertFalse((await e.step()).prefetched)

    async def test_profile_update_discards_stale_preparation(self):
        e=Episode(req(),store=self.store)
        await e.step()
        await e.prepare(2)
        p=self.store.profiles()["perlita"]
        self.store.update_profile("perlita",p.version,p.settings.model_copy(update={"personality":"Muy reflexiva."}))
        t=await e.step()
        self.assertEqual(t.character_profile_version,2)
        self.assertFalse(t.prefetched)
        self.assertIsNone(self.store.get_prepared(e.id))

    async def test_full_episode_prefetch_matches_manual_state(self):
        a=Episode(req(),store=self.store);b=Episode(req())
        while not a.complete:
            await a.prepare()
            await a.step()
            await b.step()
        self.assertEqual([t.action for t in a.turns],[t.action for t in b.turns])
        self.assertEqual(a.cursor,b.cursor)
        self.assertEqual((await a.prepare())["status"],"finished")

class ConcurrentApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        episodes.clear()
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env=patch.dict(os.environ,{"PODCAST_DATA_DIR":self.temp.name,"ELEVENLABS_API_KEY":"test-placeholder"})
        env.start();self.addCleanup(env.stop)
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)
        r=await self.client.post("/api/episodes",json=req(audio=True).model_dump())
        self.eid=r.json()["id"]
        await self.client.post(f"/api/episodes/{self.eid}/step")

    async def test_audio_and_future_audio_overlap_without_publishing(self):
        started=set()
        both=asyncio.Event()
        release=asyncio.Event()
        async def delayed(text,plan):
            started.add(plan.voice_id)
            if len(started)==2:both.set()
            await release.wait()
            return audio_result()
        with patch.object(speech,"synthesize",side_effect=delayed) as synth:
            current=asyncio.create_task(self.client.post(f"/api/episodes/{self.eid}/turns/1/audio"))
            future=asyncio.create_task(self.client.post(f"/api/episodes/{self.eid}/prepare",json={"expected_index":2}))
            try:
                await asyncio.wait_for(both.wait(),2)
                snapshot=(await self.client.get(f"/api/episodes/{self.eid}")).json()
                self.assertEqual(len(snapshot["turns"]),1)
                self.assertEqual(snapshot["buffer"]["status"],"preparing")
                self.assertEqual((await self.client.get(f"/api/episodes/{self.eid}/turns/2/audio")).status_code,404)
            finally:
                release.set()
            a,b=await asyncio.gather(current,future)
            self.assertEqual(a.status_code,200)
            self.assertEqual(b.json()["status"],"ready")
            step=await self.client.post(f"/api/episodes/{self.eid}/step")
            self.assertEqual(step.json()["metrics"]["prefetched_turns"],1)
            self.assertEqual(step.json()["metrics"]["audio_turns"],2)
            replay=await self.client.post(f"/api/episodes/{self.eid}/turns/2/audio")
            self.assertEqual(replay.status_code,200)
            self.assertEqual(synth.await_count,2)

if __name__=="__main__":unittest.main()
