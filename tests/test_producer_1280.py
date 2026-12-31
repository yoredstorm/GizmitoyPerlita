import tempfile
import unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from app import show,moderation,planner
from app.models import EpisodeRequest,ProducerPolicy,CommentRequest,PromotionalSpot
from app.director import Episode
from app.storage import Store
from app.profiles import default_profiles

def request(title="Primer tema",guide="La gotera cayó sobre el colador.",**kwargs):
    return EpisodeRequest(title=title,guide=guide,continuous_show=True,audience_intelligence=True,
                          audience_break_seconds=0,prefetch_enabled=False,**kwargs)

async def end_topic(ep):
    for _ in range(80):
        if ep.topic_done:return
        await ep.step()
    raise AssertionError("Tema no concluyó")

async def approved(ep,name,text):
    c=ep.add_comment(CommentRequest(name=name,text=text))
    moderation.kick(ep)
    if ep.moderation_task:await ep.moderation_task
    return c

class Producer1280(unittest.IsolatedAsyncioTestCase):
    async def test_policy_break_and_restart_preserve_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));ep=Episode(request(),store=store);store.save_episode(ep)
            a,b=show.enqueue_many(ep,[(request("Cocina","Una receta preparada para explicar."),None,0),
                                      (request("Astronomía","Planetas cometas estrellas galaxias."),None,3)],
                                      ProducerPolicy(round_limit=1,break_seconds=5,topic_order="audience"))
            await end_topic(ep)
            x=await approved(ep,"Ana","¿Qué pasó con la gotera?")
            y=await approved(ep,"Luis","Cuéntenos sobre los planetas cometas estrellas.")
            t=await ep.step();self.assertEqual(t.decision.studio_chat_depth,1)
            self.assertEqual(show.round_count(ep),1)
            self.assertEqual(sum(c.status=="pending" for c in ep.comments),1)
            self.assertIsNone(await ep.step());self.assertEqual(show.phase(ep),"break")
            ep=Episode.restore(store.get_episode(ep.id),store)
            self.assertEqual(ep.producer_policy.round_limit,1);self.assertTrue(show.in_break(ep))
            ep.intermission_until=(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()
            store.save_episode(ep)
            turn=await ep.step()
            self.assertEqual(turn.topic_title,"Astronomía");self.assertEqual(turn.topic_index,1)
            self.assertEqual([q["id"] for q in ep.topic_queue],[a])
            self.assertEqual(sum(c.status=="pending" for c in ep.comments),1)
            self.assertTrue(any(d["kind"]=="break" for d in ep.producer_decisions))
            self.assertTrue(any(d["kind"]=="switch" and d["title"]=="Astronomía" for d in ep.producer_decisions))

    async def test_autoclose_optional_after_grace(self):
        ep=Episode(request());await end_topic(ep)
        self.assertIsNone(await ep.step());self.assertFalse(ep.complete)
        ep.producer_policy=ProducerPolicy(close_when_empty=True,close_grace_seconds=5)
        self.assertIsNone(await ep.step())
        ep.turns[-1].created_at=(datetime.now(timezone.utc)-timedelta(seconds=6)).isoformat()
        end=await ep.step();self.assertEqual(end.action,"outro");self.assertTrue(ep.complete)
        self.assertTrue(any(d["kind"]=="auto_close" for d in ep.producer_decisions))

    async def test_audience_order_ignores_rejected_and_round_deadline(self):
        ep=Episode(request());await end_topic(ep)
        show.enqueue_many(ep,[(request("Cocina","Recetas del pastel y cocina"),None,0),
                              (request("Astros","Planetas cometas estrellas"),None,0)],ProducerPolicy(topic_order="audience",max_round_seconds=10))
        c=await approved(ep,"Ana","Quiero escuchar planetas cometas estrellas.")
        bad=await approved(ep,"Otro","Muérete odio a cocina recetas pastel cocina")
        self.assertEqual(bad.status,"rejected")
        self.assertFalse(show.round_closed(ep))
        ep.turns[ep.topic_end_turn-1].created_at=(datetime.now(timezone.utc)-timedelta(seconds=11)).isoformat()
        self.assertTrue(show.round_closed(ep));self.assertEqual(show.pick_topic(ep)[0],1)
        ep.active_comment_id=c.id
        self.assertFalse(show.can_switch(ep),"Never interrupt an active audience answer")

    async def test_batch_validation_and_manual_reorder_remove(self):
        from fastapi.testclient import TestClient
        from app import main
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp))
            req=request(source_mode="podcast",source_kind="story",podcast_execution="organic",autonomous_studio=True)
            with patch.object(main,"get_store",return_value=store):
                client=TestClient(main.app)
                res=client.post("/api/episodes",json=req.model_dump());self.assertEqual(res.status_code,201,res.text)
                eid=res.json()["id"];p="/api/episodes/"+eid+"/show"
                good={"title":"Tema A","guide":"El perro encontró una pelota roja.","source_kind":"story"}
                bad={"title":"Tema incorrecto","guide":"x","source_kind":"story"}
                invalid=client.post(p+"/program",json={"topics":[good,bad],"policy":{"break_seconds":7}})
                self.assertEqual(invalid.status_code,409,invalid.text)
                self.assertEqual(client.get(p).json()["show"]["queued"],[])
                self.assertEqual(client.get(p).json()["show"]["producer_policy"]["break_seconds"],0)
                promo={"product":"Producto autorizado","phrase":"FRASE EXACTA 1280","benefits":"Beneficios proporcionados","placement":"middle"}
                result=client.post(p+"/program",json={"topics":[good,{"title":"Tema B","guide":"Hay una mochila azul en el patio.","source_kind":"story","promotions":[promo]}],"policy":{"break_seconds":2,"round_limit":2}})
                self.assertEqual(result.status_code,201,result.text)
                ids=result.json()["ids"]
                ep=Episode.restore(store.get_episode(eid),store)
                self.assertEqual(len(ep.topic_queue),2)
                self.assertEqual(ep.producer_policy.round_limit,2)
                plan=ep.topic_queue[1]["plan"];self.assertTrue(plan["approved"])
                self.assertTrue(any(s["phase"]=="commercial" and "FRASE EXACTA 1280" in str(s) for s in plan["draft"]["segments"]))
                self.assertEqual(client.patch(p+"/program",json={"order":[ids[1],ids[0]]}).status_code,200)
                self.assertEqual([q["id"] for q in client.get(p).json()["show"]["queued"]],[ids[1],ids[0]])
                self.assertEqual(client.patch(p+"/program",json={"order":[ids[1]]}).status_code,409)
                self.assertEqual(client.delete(p+"/topics/"+ids[0]).status_code,200)
                self.assertEqual([q["id"] for q in client.get(p).json()["show"]["queued"]],[ids[1]])

    async def test_archived_material_does_not_repeat_unapproved_promotion(self):
        from fastapi.testclient import TestClient
        from app import main
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));base=request(source_mode="podcast",source_kind="story",podcast_execution="organic",autonomous_studio=True)
            old=base.model_copy(update={"promotions":[PromotionalSpot(product="Anterior",phrase="ANUNCIO ANTERIOR",benefits="Beneficio previo")]})
            with patch.object(main,"get_store",return_value=store):
                c=TestClient(main.app);a=c.post("/api/episodes",json=old.model_dump()).json()["id"]
                b=c.post("/api/episodes",json=base.model_dump()).json()["id"]
                result=c.post("/api/episodes/"+b+"/show/topics",json={"source_episode_id":a})
                self.assertEqual(result.status_code,201,result.text)
                item=Episode.restore(store.get_episode(b),store).topic_queue[0]
                self.assertEqual(item["config"]["promotions"],[])
                self.assertFalse(any(s["phase"]=="commercial" for s in item["plan"]["draft"]["segments"]))
