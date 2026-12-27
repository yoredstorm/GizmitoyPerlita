"""Cognitive direction, relationship, rehearsal and durable operator feedback."""
import os
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from app import conversation, planner, providers, showrunner
from app.director import Episode
from app.main import app, episodes
from app.profiles import default_profiles
from app.storage import Store
from test_program_memory_130 import emit, request
from test_editorial_120 import draft_for, novita, jev


class Showrunner140(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(self.tmp.name)

    async def test_relationship_state_conflict_reconciliation_and_unheard(self):
        ep=await emit(self.store)
        a=next(t for t in ep.turns if t.action=="narrate").model_copy(deep=True)
        a.decision.intent="challenge";a.dialogue.performance.emotion="annoyed";a.dialogue.performance.intensity=.9
        turns=[]
        for i in range(12):
            t=a.model_copy(deep=True);t.speaker=("gizmito","perlita")[i%2];turns.append(t)
        strained=showrunner.relationship_state(turns)
        self.assertGreater(strained["tension"],showrunner.BASE["tension"])
        self.assertLessEqual(strained["tension"],.72)
        self.assertEqual(showrunner.relationship_state(turns,confirmed=True)["observed_turns"],0)
        apology=turns[-2].model_copy(deep=True);apology.decision.intent="reconcile"
        apology.dialogue.performance.emotion="tender"
        self.assertLess(showrunner.relationship_state([*turns,apology])["tension"],strained["tension"])
        a.dialogue.performance.emotion="afraid";a.decision.intent=None
        self.assertEqual(showrunner.relationship_state([a])["tension"],showrunner.BASE["tension"])
        a.dialogue.text="¿Y tú qué piensas?"
        self.assertEqual(showrunner.cognitive_state([a])["pending_question"]["text"],a.dialogue.text)
        other=a.model_copy(update={"comment_id":"chat","action":"answer_comment"})
        self.assertIsNone(showrunner.cognitive_state([a,other])["pending_question"])
        self.assertGreater(ep.snapshot()["relationship_state"]["observed_turns"],0)

    async def test_profiles_narrative_preflight_and_review(self):
        req=request(genre="horror").model_copy(update={"podcast_rhythm":"classic"})
        profiles=default_profiles()
        self.assertGreater(profiles["perlita"].settings.cognition.assertiveness,profiles["gizmito"].settings.cognition.assertiveness)
        draft=draft_for(req)
        draft.segments[1].lines[0].intent="question"
        draft.segments[1].lines[1].intent="answer"
        with patch.object(providers,"post",new=AsyncMock(side_effect=[novita(draft),jev()])) as post:
            plan=await planner.create_plan(req,profiles,store=self.store)
        self.assertEqual(post.await_count,2)
        self.assertEqual(len(plan.narrative_map),len(plan.draft.segments))
        self.assertEqual(plan.narrative_map[0]["moment"],"Gancho")
        self.assertEqual(plan.narrative_map[-1]["moment"],"Cierre")
        self.assertGreater(plan.narrative_map[-2]["intensity"],plan.narrative_map[0]["intensity"])
        self.assertIn("cognition",post.await_args_list[1].args[3]["state"]["character_profiles"]["perlita"])
        self.assertEqual(plan.preflight["body_turns"],sum(len(s.lines) for s in plan.draft.segments if s.phase=="body"))
        # Archived profiles are reviewed again without using a later edited profile.
        with patch.object(providers,"post",new=AsyncMock(return_value=jev())) as post:
            await planner.recheck_plan(req,plan)
        self.assertEqual(post.await_args.args[3]["state"]["character_profiles"],plan.character_bible)
        plan.approved=True
        ep=Episode(req.model_copy(update={"mode":"demo"}),store=self.store,plan=plan)
        while not ep.complete:await ep.step()
        actual=next(t for t in ep.turns if t.script and t.script.segment_index==2 and t.script.line_index==1)
        self.assertEqual(plan.draft.segments[1].lines[0].intent,"question")
        self.assertEqual(actual.decision.intent,"question")

    async def test_feedback_replaces_and_is_isolated(self):
        ep=await emit(self.store)
        turn=next(t for t in ep.turns if t.action in {"narrate","banter"})
        with patch.dict(os.environ,{"PODCAST_DATA_DIR":self.tmp.name}):
            episodes.clear();self.addCleanup(episodes.clear)
            client=TestClient(app)
            url=f"/api/episodes/{ep.id}/turns/{turn.index}/editorial-feedback"
            for rating in ("mechanical","good_contrast","good_contrast"):
                resp=client.post(url,json={"rating":rating});self.assertEqual(resp.status_code,200,resp.text)
            self.assertEqual(client.post(url,json={"rating":"unknown"}).status_code,422)
            responses=self.store.program_learning("live","casual")["operator_feedback"]
            self.assertEqual([(r["rating"],r["count"]) for r in responses],[("good_contrast",1)])
            self.assertEqual(self.store.editorial_learning("demo","casual"),[])
            self.assertEqual(self.store.editorial_learning("live","horror"),[])
            self.assertEqual(self.store.editorial_learning("live","casual",ep.id),[])
            episodes.clear()
            self.assertEqual(client.get(f"/api/episodes/{ep.id}").json()["turns"][turn.index-1]["editorial_feedback"],"good_contrast")
            self.assertEqual(client.post(url,json={"rating":None}).status_code,200)
            self.assertEqual(self.store.editorial_learning("live","casual"),[])
