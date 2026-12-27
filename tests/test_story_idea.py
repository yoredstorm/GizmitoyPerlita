import os
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import app, episodes
from app import providers


class StoryIdeaTests(unittest.TestCase):
    def setUp(self):
        episodes.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, {"PODCAST_DATA_DIR": self.tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(app)

    def test_demo_idea_is_labeled_rehearsal(self):
        r = self.client.post("/api/ideas", json={"mode": "demo", "genre": "storytelling"})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertGreaterEqual(len(data["title"]), 1)
        self.assertGreaterEqual(len(data["premise"]), 10)
        self.assertEqual(data["provider"], "demo")
        self.assertEqual(data["review"], "demo")
        self.assertIn("ENSAYO", data["review_note"].upper())
        self.assertIn(data["genre"], {"casual", "horror", "comedy", "debate", "storytelling", "audience"})
        self.assertIn(data["source_kind"], {"story", "topic", "factual"})
        self.assertIn(data["source_mode"], {"guide", "story_read", "story_adapt", "podcast"})

    def test_demo_story_returns_usable_guide(self):
        r = self.client.post("/api/stories", json={
            "mode": "demo",
            "title": "El mapa que olía a lluvia",
            "premise": "Gizmito encuentra un mapa dibujado a mano y Perlita cree que es un tesoro.",
            "genre": "storytelling",
            "source_kind": "story",
            "source_mode": "podcast",
        })
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["provider"], "demo")
        self.assertGreaterEqual(len(data["guide"]), 80)
        self.assertIn("ENSAYO", data["review_note"].upper())

    def test_live_idea_requires_credentials(self):
        with patch.object(providers, "credentials_ready", return_value=(False, False)):
            r = self.client.post("/api/ideas", json={"mode": "live"})
        self.assertEqual(r.status_code, 503)

    def test_live_story_requires_credentials(self):
        with patch.object(providers, "credentials_ready", return_value=(False, False)):
            r = self.client.post("/api/stories", json={
                "mode": "live",
                "title": "El mapa que olía a lluvia",
                "premise": "Gizmito encuentra un mapa dibujado a mano y Perlita cree que es un tesoro.",
            })
        self.assertEqual(r.status_code, 503)

    def test_fiction_without_story_asks_to_generate_or_paste(self):
        r = self.client.post("/api/episodes", json={
            "title": "Sin relato",
            "source_mode": "podcast",
            "source_kind": "story",
            "guide": "",
        })
        self.assertEqual(r.status_code, 422)
        detail = r.json()["detail"]
        text = detail if isinstance(detail, str) else str(detail)
        self.assertIn("genera", text.lower())
        self.assertIn("pega", text.lower())

    def test_refine_updates_unapproved_plan_and_blocks_after_approval(self):
        created = self.client.post("/api/episodes", json={
            "title": "El Niño y el calor en Perú",
            "guide": "",
            "source_mode": "podcast",
            "source_kind": "factual",
        })
        self.assertEqual(created.status_code, 201, created.text)
        state = created.json()
        path = "/api/episodes/" + state["id"]
        refined = self.client.post(path + "/plan/refine", json={
            "expected_revision": 1,
            "instruction": "Haz el tono más breve y cercano.",
        })
        self.assertEqual(refined.status_code, 200, refined.text)
        plan = refined.json()["plan"]
        self.assertEqual(plan["revision"], 2)
        self.assertFalse(plan["approved"])
        approved = self.client.post(path + "/plan/approve", json={"expected_revision": 2})
        self.assertEqual(approved.status_code, 200, approved.text)
        blocked = self.client.post(path + "/plan/refine", json={
            "expected_revision": 2,
            "instruction": "Cambia el cierre.",
        })
        self.assertEqual(blocked.status_code, 409)

    def test_live_idea_uses_provider_json(self):
        payload = {
            "title": "La caja del desván",
            "premise": "Perlita encuentra una caja con dibujos y Gizmito teme abrirla de noche.",
            "genre": "horror",
            "source_kind": "story",
            "source_mode": "podcast",
        }
        novita = {"choices": [{"message": {"content": __import__("json").dumps(payload)}}], "usage": {}}
        jev = {"answers": {"safety": {"choice": "safe"}, "coherence": {"choice": "coherent"}}, "usage": {}}
        with patch.object(providers, "credentials_ready", return_value=(True, True)), \
             patch.object(providers, "post", new=AsyncMock(side_effect=[novita, jev])):
            r = self.client.post("/api/ideas", json={"mode": "live", "genre": "horror"})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["title"], "La caja del desván")
        self.assertEqual(data["provider"], "novita")
        self.assertEqual(data["genre"], "horror")

    def test_live_idea_normalizes_spanish_provider_labels(self):
        payload = {
            "title": "Lo que cruje arriba",
            "premise": "Gizmito oye un crujido suave en casa y Perlita quiere investigar sin alejarse de su hermano.",
            "genre": "terror",
            "source_kind": "original",
            "source_mode": "ficción",
        }
        novita = {"choices": [{"message": {"content": __import__("json").dumps(payload)}}], "usage": {}}
        jev = {"answers": {"safety": {"choice": "safe"}, "coherence": {"choice": "coherent"}}, "usage": {}}
        with patch.object(providers, "credentials_ready", return_value=(True, True)), \
             patch.object(providers, "post", new=AsyncMock(side_effect=[novita, jev])):
            r = self.client.post("/api/ideas", json={"mode": "live", "genre": "horror"})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["source_kind"], "story")
        self.assertEqual(data["source_mode"], "podcast")
        self.assertEqual(data["genre"], "horror")

    def test_live_idea_retries_when_reasoning_truncates_json(self):
        truncated = {"choices": [{"finish_reason": "length", "message": {"content": "{\"title\": \"El ruido"}}], "usage": {}}
        payload = {
            "title": "El ruido del copiloto",
            "premise": "Gizmito oye un ruido suave en la moto y Perlita propone mirar juntos sin bajarse.",
            "genre": "casual",
            "source_kind": "story",
            "source_mode": "podcast",
        }
        complete = {"choices": [{"finish_reason": "stop", "message": {"content": __import__("json").dumps(payload)}}], "usage": {}}
        jev = {"answers": {"safety": {"choice": "safe"}, "coherence": {"choice": "coherent"}}, "usage": {}}
        with patch.object(providers, "credentials_ready", return_value=(True, True)), \
             patch.object(providers, "post", new=AsyncMock(side_effect=[truncated, complete, jev])) as post:
            r = self.client.post("/api/ideas", json={"mode": "live", "genre": "casual"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["title"], "El ruido del copiloto")
        self.assertEqual(post.await_args_list[0].args[3]["max_tokens"], 8000)
        self.assertEqual(post.await_args_list[1].args[3]["max_tokens"], 12000)

    def test_live_idea_reports_token_limit_instead_of_generic_validation(self):
        truncated = {"choices": [{"finish_reason": "length", "message": {"content": "{\"title\": \"El ruido"}}], "usage": {}}
        with patch.object(providers, "credentials_ready", return_value=(True, True)), \
             patch.object(providers, "post", new=AsyncMock(return_value=truncated)):
            r = self.client.post("/api/ideas", json={"mode": "live", "genre": "casual"})
        self.assertEqual(r.status_code, 502)
        self.assertIn("límite de tokens", r.json()["detail"])
        self.assertNotIn("no pasó la validación", r.json()["detail"])

    def test_idea_hint_accepts_workshop_length(self):
        hint = "Perlita no quiere prestar sus juguetes. " * 20
        self.assertGreater(len(hint), 400)
        r = self.client.post("/api/ideas", json={"mode": "demo", "genre": "comedy", "hint": hint[:1600]})
        self.assertEqual(r.status_code, 200, r.text)
