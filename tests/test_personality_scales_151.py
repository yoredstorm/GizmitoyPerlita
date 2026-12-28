"""Regression tests for the meaning, persistence and behavioral effects of sliders."""
import tempfile
import unittest
from fastapi.testclient import TestClient
from unittest.mock import patch

from app import conversation, dynamics, persona
from app.main import app
from app.models import EpisodeRequest
from app.profiles import default_profiles
from app.storage import Store
from test_program_memory_130 import emit


class PersonalityScales151(unittest.IsolatedAsyncioTestCase):
    def test_catalog_and_brief_use_identical_five_levels(self):
        catalog=persona.trait_catalog()
        self.assertEqual(catalog["limits"],(.2,.4,.6,.8))
        for group, traits in catalog["groups"].items():
            profile=default_profiles()["perlita"]
            self.assertEqual(set(traits),set(type(getattr(profile.settings,group)).model_fields))
            for key,scale in traits.items():
                with self.subTest(key=key):
                    directions=set()
                    for index,value in enumerate((.05,.3,.5,.7,.95)):
                        setattr(getattr(profile.settings,group),key,value)
                        level=scale["levels"][index]
                        directions.add(level["direction"])
                        self.assertEqual(persona.band(value),index)
                        expected=f"{round(value*100)}% · {level['label']}. {level['direction']}"
                        self.assertEqual(persona.brief(profile)["trait_direction"][key],expected)
                    self.assertEqual(len(directions),5)
        self.assertEqual([persona.band(v) for v in (0,.2,.4,.6,.8,1)],[0,1,2,3,4,4])

    def test_public_catalog_and_saved_profiles_preserve_exact_percentages(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(d)
            with patch("app.main.get_store",return_value=store),TestClient(app) as client:
                catalog=client.get("/api/characters/traits").json()
                self.assertEqual(catalog["groups"]["interaction"]["patience"]["levels"][0]["label"],"Muy impaciente")
                profile=client.get("/api/characters").json()["perlita"]
                settings=profile["settings"]
                settings["interaction"].update(patience=.05,fear_sensitivity=.10,interruptions=1)
                settings["cognition"]["playfulness"]=.38
                saved=client.put("/api/characters/perlita",json={"expected_version":profile["version"],"settings":settings})
                self.assertEqual(saved.status_code,200)
                current=client.get("/api/characters").json()["perlita"]
                self.assertEqual(current["settings"],settings)
                brief=persona.brief(store.profiles()["perlita"])
                self.assertIn("Muy impaciente",brief["trait_direction"]["patience"])
                self.assertIn("Difícil de asustar",brief["trait_direction"]["fear_sensitivity"])
                self.assertIn("Muy propenso a interrumpir",brief["trait_direction"]["interruptions"])

    async def test_patience_and_fear_change_direction_in_same_scene(self):
        with tempfile.TemporaryDirectory() as d:
            ep=await emit(Store(d))
            prior=next(t for t in ep.turns if t.action=="narrate").model_copy(deep=True)
            prior.speaker="gizmito"
            prior.dialogue.text="Una explicación bastante larga del mismo detalle que ya comentamos hace un rato y todavía no nos permite llegar a la conclusión que esperábamos."
            prior.decision.intent="advance"
            low=default_profiles()["perlita"]
            low.settings.interaction.patience=.05
            low.settings.interaction.fear_sensitivity=.1
            high=low.model_copy(deep=True)
            high.settings.interaction.patience=.95
            high.settings.interaction.fear_sensitivity=.95
            req=ep.request.model_copy(update={"genre":"horror"})
            directions=[conversation.scene_direction(req,[prior],p,"perlita") for p in (low,high)]
            self.assertIn("Paciencia muy baja",directions[0]["reason"])
            self.assertIn("conservar la calma",directions[0]["reason"])
            self.assertIn("Paciencia muy alta",directions[1]["reason"])
            self.assertIn("mostrar cautela",directions[1]["reason"])

    def test_impatience_does_not_override_interruption_limit(self):
        profile=default_profiles()["perlita"]
        traits=profile.settings.interaction
        traits.patience=.05
        traits.impulsiveness=1
        req=EpisodeRequest(title="Prueba",guide="Conversar sobre un tema",dynamic_enabled=True)
        traits.interruptions=0
        self.assertFalse(set(dynamics.options(req,[],profile))&dynamics.AUDIBLE)
        traits.interruptions=.05
        self.assertFalse(set(dynamics.options(req,[],profile))&{"interrupt","overlap"})
        traits.interruptions=1
        self.assertIn("interrupt",dynamics.options(req,[],profile))
