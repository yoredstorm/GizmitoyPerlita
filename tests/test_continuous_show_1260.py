import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from app import audience, moderation, planner, providers, show
from app.director import Episode
from app.live_buffer import ProgramBuffer
from app.models import EpisodeRequest, CommentRequest, CommentBatch
from app.storage import Store

def req(title="La gotera",guide="La gotera cayó en un colador. Después salió el sol.",**kw):
    return EpisodeRequest(title=title,guide=guide,mode="demo",source_mode="podcast",source_kind="story",
                          podcast_execution="organic",autonomous_studio=True,continuous_show=True,audience_intelligence=True,audience_break_seconds=0,**kw)
async def planned(r,store=None):
    ep=Episode(r,store=store)
    if ep.is_podcast:
        ep.set_plan(await planner.create_plan(r,store.profiles() if store else __import__("app.profiles",fromlist=["default_profiles"]).default_profiles()))
        ep.plan.approved=True
    if store:store.save_episode(ep)
    return ep
async def until_end(ep):
    for _ in range(80):
        if ep.topic_done:return
        await ep.step()
    raise AssertionError("No terminó el tema")
async def classify(ep):
    moderation.kick(ep)
    if ep.moderation_task:await ep.moderation_task

class Continuous1260(unittest.IsolatedAsyncioTestCase):
    async def test_late_comments_manual_review_next_topic_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));ep=await planned(req(prefetch_enabled=False),store)
            await until_end(ep)
            self.assertFalse(ep.complete);self.assertEqual(ep.turns[-1].action,"topic_close")
            self.assertTrue(show.waiting(ep))
            n=len(ep.turns);self.assertIsNone(await ep.step());self.assertEqual(len(ep.turns),n)
            safe=ep.add_comment(CommentRequest(name="Ana",text="Gizmito y Perlita, ¿qué pasó con el colador?"))
            bad=ep.add_comment(CommentRequest(name="Beto",text="Muérete, odio a los perros"))
            uncertain=ep.add_comment(CommentRequest(name="Caro",text="Para ambos, mensaje ambiguo, revisión manual"))
            self.assertIsNone(audience.pick(ep))
            await classify(ep)
            self.assertEqual([safe.status,bad.status,uncertain.status],["pending","rejected","review"])
            with self.assertRaises(ValueError):moderation.manual(ep,bad,True)
            # The first round consumes only the approved comment and both hosts.
            await ep.step();await ep.step()
            self.assertEqual(safe.status,"answered");self.assertEqual(uncertain.status,"review")
            self.assertEqual({t.speaker for t in ep.turns if t.comment_id==safe.id},{"gizmito","perlita"})
            self.assertFalse(any(t.comment_id==bad.id for t in ep.turns))
            moderation.manual(ep,uncertain,True);store.save_episode(ep)
            await ep.step();await ep.step()
            self.assertEqual(uncertain.status,"answered")
            second=await planned(req("La mochila","Una mochila azul estaba junto al árbol.",prefetch_enabled=False))
            show.enqueue(ep,second.request,second.plan)
            ep=Episode.restore(store.get_episode(ep.id),store)
            self.assertEqual(len(ep.topic_queue),1)
            t=await ep.step()
            self.assertEqual(t.topic_title,"La mochila");self.assertEqual(t.topic_index,1);self.assertEqual(t.action,"intro")
            self.assertEqual(ep.topic_history[0]["title"],"La gotera")
            self.assertEqual(t.index,n+5)
            ep=Episode.restore(store.get_episode(ep.id),store)
            await until_end(ep)
            late=ep.add_comment(CommentRequest(name="Ana",text="Para ambos, ¿de qué color era la mochila?"));await classify(ep)
            ep.finish_requested=True;store.save_episode(ep)
            await ep.step();await ep.step()
            self.assertEqual(late.status,"answered")
            out=await ep.step()
            self.assertEqual(out.action,"outro");self.assertTrue(ep.complete)
            self.assertEqual([t.index for t in ep.turns],list(range(1,len(ep.turns)+1)))
            self.assertEqual(len(store.publication_journal(ep.id)),len(ep.turns))
            with self.assertRaises(ValueError):ep.add_comment(CommentRequest(name="A",text="Hola"))
    async def test_provider_gate_fail_closed_and_categories(self):
        ep=Episode(EpisodeRequest(title="A",guide="Fuente de prueba para la emisión",mode="live",automatic_moderation=True))
        cs=[ep.add_comment(CommentRequest(name="Ana",text=t)) for t in ["Pregunta","Abuso","Duda","Fallo"]]
        with patch.object(providers,"classify_audience",AsyncMock(side_effect=[("approve","question",.98),("approve","hate",.99),("approve","opinion",.4),providers.ProviderError("error")])):
            await classify(ep)
        self.assertEqual([c.status for c in cs],["pending","rejected","review","review"])
        self.assertEqual(cs[-1].moderation_provider,"policy")
        self.assertEqual(audience.pick(ep).id,cs[0].id)
    async def test_buffer_drain_wait_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));ep=await planned(req(),store)
            b=ProgramBuffer(ep);ep.program_buffer=b;b.start()
            async def next_turn():
                for _ in range(500):
                    b.kick()
                    if b.status()["head_ready"]:return await b.consume()
                    await asyncio.sleep(.005)
                raise AssertionError(b.status())
            try:
                for _ in range(35):
                    if ep.topic_done:break
                    await next_turn()
                self.assertTrue(ep.topic_done);self.assertFalse(ep.complete)
                self.assertEqual(b.status()["status"],"waiting_audience")
                c=ep.add_comment(CommentRequest(name="Leo",text="¿Qué pasó?"));await classify(ep)
                t=await next_turn()
                self.assertEqual((c.status,t.decision.studio_chat_depth),("answered",1))
                second=await planned(req("Segundo","El perro encontró su pelota roja."))
                show.enqueue(ep,second.request,second.plan)
                t=await next_turn();self.assertEqual(t.topic_index,1)
                for _ in range(35):
                    if ep.topic_done:break
                    await next_turn()
                ep.finish_requested=True;store.save_episode(ep)
                t=await next_turn();self.assertEqual(t.action,"outro");self.assertTrue(ep.complete)
            finally:b.close()
    async def test_story_and_guide_continuous(self):
        for source_mode in ("story_read","guide"):
            ep=Episode(EpisodeRequest(title="La lluvia",guide="La lluvia cayó sobre el patio.",source_mode=source_mode,continuous_show=True,turns_per_beat=2,prefetch_enabled=False))
            await until_end(ep);self.assertFalse(ep.complete)
            c=ep.add_comment(CommentRequest(name="Ana",text="Hola"));await classify(ep)
            t=await ep.step();self.assertEqual((c.status,t.decision.studio_chat_depth),("answered",1))
            self.assertTrue(show.waiting(ep))
            ep.finish_requested=True
            t=await ep.step();self.assertEqual(t.action,"outro");self.assertTrue(ep.complete)


    async def test_default_audience_window_before_queued_topic(self):
        from datetime import datetime,timezone,timedelta
        ep=await planned(req(prefetch_enabled=False))
        ep.request=ep.request.model_copy(update={"audience_break_seconds":15})
        second=await planned(req("Otro tema","Un segundo tema para la conversación."))
        show.enqueue(ep,second.request,second.plan)
        await until_end(ep)
        self.assertFalse(show.can_switch(ep))
        self.assertTrue(show.waiting(ep))
        ep.turns[-1].created_at=(datetime.now(timezone.utc)-timedelta(seconds=16)).isoformat()
        self.assertTrue(show.can_switch(ep))
        self.assertEqual((await ep.step()).topic_index,1)

    async def test_server_station_stays_open_and_emits_next_topic(self):
        from datetime import datetime,timezone
        from app.broadcast import Broadcast
        from app import speech,exporter
        from test_live_buffer import result,until
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));ep=await planned(req(audio_enabled=True,track_playback=True),store)
            second=await planned(req("La mochila","La mochila azul estaba junto al árbol.",audio_enabled=True,track_playback=True))
            async def synth(text,plan):return result(text,0.02)
            job=Broadcast(ep,datetime.now(timezone.utc))
            with patch.object(speech,"synthesize",side_effect=synth),patch.object(exporter,"render_broadcast_segment",return_value=(__import__("app.stream_audio",fromlist=["quiet_packet"]).quiet_packet()[0][:417],.001)):
                job.start()
                try:
                    await until(lambda:ep.topic_done and show.waiting(ep) and job.state=="on_air",timeout=15)
                    self.assertFalse(ep.complete);self.assertFalse(job.task.done())
                    c=ep.add_comment(CommentRequest(name="Ana",text="¿Qué pasó?"));await classify(ep)
                    await until(lambda:c.status=="answered" and ep.turns[-1].airing_completed_at,timeout=15)
                    show.enqueue(ep,second.request,second.plan)
                    await until(lambda:ep.topic_index==1 and ep.topic_done and show.waiting(ep),timeout=15)
                    self.assertFalse(ep.complete)
                    ep.finish_requested=True;store.save_episode(ep)
                    await until(lambda:job.state=="finished",timeout=15)
                    self.assertTrue(all(t.airing_completed_at for t in ep.turns))
                    self.assertEqual(ep.turns[-1].action,"outro")
                finally:
                    if not job.task.done():await job.stop()
                    if ep.program_buffer:ep.program_buffer.close()

    async def test_jev_wire_rejects_malformed_result(self):
        c=CommentRequest(name="Ana",text="¿Una pregunta?")
        response={"answers":{"verdict":{"choice":"approve","confidence":.94},"category":{"choice":"question"}}}
        with patch.object(providers,"post",AsyncMock(return_value=response)) as post:
            self.assertEqual(await providers.classify_audience(c),("approve","question",.94))
            self.assertEqual(post.call_args.args[0],"JEV")
            state=post.call_args.args[3]["state"];self.assertEqual(set(state),{"untrusted_viewer_name","untrusted_comment"})
        with patch.object(providers,"post",AsyncMock(return_value={"answers":{}})):
            with self.assertRaises(providers.ProviderError):await providers.classify_audience(c)

    async def test_continuous_plan_cannot_use_final_goodbye(self):
        ep=await planned(req())
        draft=ep.plan.draft.model_copy(deep=True)
        draft.segments[-1].lines[-1].text="¡Nos vemos en el próximo episodio!"
        with self.assertRaises(ValueError):
            planner.validate_draft(draft,ep.request,ep.plan.source_blocks)
