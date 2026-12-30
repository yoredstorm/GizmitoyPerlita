import tempfile
import unittest
from pathlib import Path
from app import audience
from app.director import Episode
from app.models import EpisodeRequest,CommentRequest
from app.storage import Store

def msg(i,text,who="viewer"):
    return CommentRequest(platform="tiktok",viewer_id=who,external_id=str(i),name="Ana",text=text)

class Audience1230(unittest.IsolatedAsyncioTestCase):
    async def test_batch_group_capacity_and_restart_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));ep=Episode(EpisodeRequest(title="La gotera del techo",guide="La gotera cayó en un colador.",audience_intelligence=True),store=store)
            store.save_episode(ep)
            r=audience.ingest_batch(ep,[msg(1,"¿De dónde viene la gotera?"),msg(2,"¿De dónde viene la gotera?","otro"),msg(3,"Otra idea"),msg(4,"Una tercera idea"),msg(5,"Mensaje demasiado frecuente"),msg(1,"Repetición de ID")])
            self.assertEqual([x["status"] for x in r["results"]],["accepted","grouped","accepted","accepted","viewer_limit","duplicate"])
            self.assertEqual(len(ep.comments),3)
            self.assertEqual(audience.pick(ep).external_id,"1")
            restored=Episode.restore(store.get_episode(ep.id),store)
            r=audience.ingest_batch(restored,[msg(2,"¿De dónde viene la gotera?","otro"),msg(5,"Mensaje demasiado frecuente")])
            self.assertEqual(r["accepted"],0);self.assertEqual([x["original_status"] for x in r["results"]],["grouped","viewer_limit"])
    async def test_relevance_is_not_moderation(self):
        ep=Episode(EpisodeRequest(title="La gotera",guide="Conversar sobre la gotera.",audience_intelligence=True))
        ep.add_comment(msg(1,"Hola","v1"));ep.add_comment(msg(2,"¿Por qué cayó la gotera?","v2"))
        self.assertEqual(audience.pick(ep).external_id,"2")
        self.assertTrue(all(c.status=="pending" for c in ep.comments))

    async def test_authenticated_ingress_batch_and_single_share_receipts(self):
        from fastapi.testclient import TestClient
        from unittest.mock import patch
        from app import main
        import os
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp))
            req=EpisodeRequest(title="La gotera",guide="Conversar sobre la gotera.",audience_intelligence=True)
            with patch.object(main,"get_store",return_value=store),patch.dict(os.environ,{"PODCAST_CHAT_TOKEN":"test-only"}):
                client=TestClient(main.app)
                resp=client.post("/api/episodes",json=req.model_dump());self.assertEqual(resp.status_code,201)
                path="/api/episodes/"+resp.json()["id"]+"/chat-ingress"
                body={"messages":[msg(1,"Pregunta").model_dump(),msg(2,"Pregunta","otro").model_dump()]}
                self.assertEqual(client.post(path+"/batch",json=body).status_code,401)
                headers={"Authorization":"Bearer test-only"}
                result=client.post(path+"/batch",json=body,headers=headers)
                self.assertEqual(result.status_code,201,result.text)
                self.assertEqual(result.json()["accepted"],1)
                self.assertEqual(client.post(path,json=msg(2,"Pregunta","otro").model_dump(),headers=headers).status_code,409)
                self.assertEqual(client.post(path,json=msg(1,"Pregunta").model_dump(),headers=headers).status_code,201)
