"""Default finite audience round, no API credits."""
import asyncio
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from app import moderation, show, planner, speech, exporter, stream_audio
from app.broadcast import Broadcast
from app.director import Episode
from app.live_buffer import ProgramBuffer
from app.models import EpisodeRequest, ProducerPolicy, CommentRequest
from app.storage import Store
from app.profiles import default_profiles
from test_producer_1280 import end_topic, approved
from test_live_buffer import result, until

def req(**kw):
    return EpisodeRequest(title="El colador",guide="Una gotera cayó en el colador.",continuous_show=True,**kw)

def age(turn, seconds, tracked=False):
    stamp=(datetime.now(timezone.utc)-timedelta(seconds=seconds)).isoformat()
    if tracked:turn.airing_completed_at=stamp
    else:turn.created_at=stamp

class FinalAudience1291(unittest.IsolatedAsyncioTestCase):
    async def test_default_empty_round_ends_without_saving_policy(self):
        ep=Episode(req(prefetch_enabled=False))
        await end_topic(ep)
        self.assertTrue(ep.producer_policy.close_when_empty)
        self.assertEqual(ep.producer_policy.close_grace_seconds,15)
        self.assertGreater(show.state(ep)["final_idle_remaining"],0)
        self.assertIsNone(await ep.step())
        age(ep.turns[-1],16)
        self.assertEqual(show.state(ep)["final_idle_remaining"],0)
        outro=await ep.step()
        self.assertEqual(outro.action,"outro")
        self.assertIn("Gracias por acompañarnos",outro.dialogue.text)
        self.assertTrue(ep.complete)
        self.assertEqual(sum(t.action=="outro" for t in ep.turns),1)
        with self.assertRaises(ValueError):await ep.step()

    async def test_late_approved_comment_resets_window_not_review_or_hate(self):
        ep=Episode(req(prefetch_enabled=False));await end_topic(ep)
        close=ep.turns[-1];age(close,14)
        c=ep.add_comment(CommentRequest(name="Ana",text="¿Qué pasó?"))
        age(close,16)
        self.assertFalse(show.auto_close_due(ep),"No close during classification")
        moderation.kick(ep);await ep.moderation_task
        self.assertFalse(show.auto_close_due(ep))
        t=await ep.step();self.assertEqual(t.decision.studio_chat_depth,1)
        self.assertEqual(c.status,"answered")
        self.assertGreaterEqual(show.final_idle_remaining(ep),14)
        self.assertIsNone(await ep.step())
        bad=await approved(ep,"Beto","Muérete odio a los perros")
        doubtful=await approved(ep,"Caro","Mensaje ambiguo, revisión manual")
        self.assertEqual((bad.status,doubtful.status),("rejected","review"))
        age(ep.turns[-1],16)
        out=await ep.step()
        self.assertEqual(out.action,"outro")
        self.assertFalse(any(t.comment_id in {bad.id,doubtful.id} for t in ep.turns))
        self.assertEqual(doubtful.status,"review")

    async def test_track_playback_and_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));ep=Episode(req(prefetch_enabled=False),store=store);store.save_episode(ep)
            await end_topic(ep)
            ep.request=ep.request.model_copy(update={"audio_enabled":True,"track_playback":True})
            age(ep.turns[-1],100)
            self.assertIsNone(show.final_idle_remaining(ep))
            self.assertFalse(show.auto_close_due(ep))
            age(ep.turns[-1],16,tracked=True);store.save_episode(ep)
            ep=Episode.restore(store.get_episode(ep.id),store)
            self.assertTrue(show.auto_close_due(ep))

    async def test_legacy_default_migrates_manual_choice_stays(self):
        ep=Episode(req());data=ep.checkpoint()
        saved=data["show_checkpoint"];saved.pop("policy_revision")
        saved["producer_policy"]=ProducerPolicy(close_when_empty=False,close_grace_seconds=30).model_dump()
        self.assertTrue(Episode.restore(data).producer_policy.close_when_empty)
        saved["producer_decisions"]=[{"kind":"policy"}]
        self.assertFalse(Episode.restore(data).producer_policy.close_when_empty)
        saved["producer_decisions"]=[];saved["policy_revision"]=1
        self.assertFalse(Episode.restore(data).producer_policy.close_when_empty)

    async def test_topics_precede_final_and_explicit_manual_stays_open(self):
        ep=Episode(req(prefetch_enabled=False));await end_topic(ep);age(ep.turns[-1],60)
        show.enqueue(ep,req().model_copy(update={"title":"Tema dos"}),None)
        self.assertFalse(show.auto_close_due(ep))
        self.assertEqual((await ep.step()).topic_index,1)
        await end_topic(ep);age(ep.turns[-1],60)
        ep.producer_policy=ProducerPolicy(close_when_empty=False)
        self.assertIsNone(await ep.step());self.assertFalse(ep.complete)
        ep.finish_requested=True
        self.assertEqual((await ep.step()).action,"outro")

    async def test_buffered_close_after_last_answer(self):
        ep=Episode(req(source_mode="podcast",podcast_execution="organic",autonomous_studio=True))
        ep.set_plan(await planner.create_plan(ep.request,default_profiles()));ep.plan.approved=True
        b=ProgramBuffer(ep);ep.program_buffer=b;b.start()
        async def step():
            await until(lambda:(b.kick() or b.status()["head_ready"]),timeout=10)
            return await b.consume()
        try:
            for _ in range(80):
                if ep.topic_done:break
                await step()
            self.assertTrue(ep.topic_done)
            c=await approved(ep,"Ana","¿Qué pasó?")
            age(ep.turns[-1],25)
            t=await step();self.assertEqual(t.decision.studio_chat_depth,1)
            self.assertEqual(c.status,"answered")
            self.assertFalse(show.auto_close_due(ep))
            age(ep.turns[-1],16)
            self.assertEqual((await step()).action,"outro")
            self.assertTrue(ep.complete)
        finally:b.close()

    async def test_station_finishes_after_audible_grace(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));ep=Episode(req(audio_enabled=True,track_playback=True,audience_break_seconds=0),store=store)
            ep.producer_policy=ProducerPolicy(close_grace_seconds=5)
            store.save_episode(ep)
            job=Broadcast(ep,datetime.now(timezone.utc))
            async def synth(text,plan):return result(text,0.02)
            with patch.object(speech,"synthesize",side_effect=synth),patch.object(exporter,"render_broadcast_segment",return_value=(stream_audio.quiet_packet()[0][:417],.001)):
                job.start()
                try:
                    await until(lambda:ep.topic_done and show.final_idle_remaining(ep) is not None and job.state=="on_air",timeout=15)
                    self.assertFalse(ep.complete)
                    await until(lambda:job.state=="finished",timeout=15)
                    self.assertTrue(all(t.airing_completed_at for t in ep.turns))
                    self.assertEqual(ep.turns[-1].action,"outro")
                    self.assertGreaterEqual(job.wait_seconds,4)
                finally:
                    if not job.task.done():await job.stop()
                    if ep.program_buffer:ep.program_buffer.close()
