import tempfile
import unittest
from pathlib import Path
from app import orchestrator
from app.director import Episode
from app.models import EpisodeRequest, CommentRequest
from app.storage import Store

class Orchestrator1180(unittest.IsolatedAsyncioTestCase):
    async def test_reducer_is_pure_and_receipt_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));ep=Episode(EpisodeRequest(title="Prueba de estado",guide="Narrar una escena tranquila."),store=store)
            store.save_episode(ep);draft=await ep._build()
            before=ep.checkpoint()
            tr=orchestrator.reduce(ep,draft.turn)
            self.assertEqual(ep.checkpoint(),before)
            t=ep._publish(draft,False)
            self.assertEqual(ep.cursor,tr.cursor)
            store.save_episode(ep,t)
            rows=store.publication_journal(ep.id)
            self.assertEqual(len(rows),1);self.assertEqual(rows[0]["receipt"]["action"],"intro")
            with self.assertRaises(ValueError):ep._publish(draft,False)
            self.assertEqual(len(store.publication_journal(ep.id)),1)
            restored=Episode.restore(store.get_episode(ep.id),store)
            self.assertEqual(len(restored.turns),1)

    async def test_comment_cannot_commit_out_of_order(self):
        ep=Episode(EpisodeRequest(title="Prueba de estado",guide="Narrar una escena tranquila."))
        d=await ep._build();d.turn.action="comment_followup"
        c=ep.add_comment(CommentRequest(name="Ana",text="Hola"))
        with self.assertRaises(ValueError):orchestrator.reduce(ep,d.turn,comment=c)
        self.assertEqual(c.status,"pending")
