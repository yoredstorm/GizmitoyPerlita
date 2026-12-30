import unittest
from unittest.mock import AsyncMock,patch
from app import agenda,planner,providers,narrative,studio
from app.models import EpisodeRequest,PromotionalSpot
from app.director import Episode
from app.profiles import default_profiles
from app.live_buffer import ProgramBuffer

class Agenda1190(unittest.IsolatedAsyncioTestCase):
    async def episode(self,live=False):
        req=EpisodeRequest(title="La aventura",guide="Un cuento sobre una gotera. Nadie sabe su causa.",source_mode="podcast",source_kind="story",podcast_execution="organic",autonomous_studio=True,podcast_rhythm="dynamic",extra_exchanges=2,promotions=[PromotionalSpot(product="Producto de prueba",phrase="FRASE EXACTA 1190",benefits="Beneficio facilitado por el operador.",call_to_action="Conoce el producto.")])
        plan=await planner.create_plan(req,default_profiles());plan.approved=True
        return Episode(req.model_copy(update={"mode":"live" if live else "demo"}),plan=plan)
    async def test_commercial_exact_disclosed_and_no_provider_calls(self):
        ep=await self.episode(True)
        self.assertEqual(sum(s.phase=="commercial" for s in ep.plan.draft.segments),1)
        self.assertEqual(sum(s.phase=="explore" for s in ep.plan.draft.segments),2)
        with patch.object(providers,"generate",new=AsyncMock(side_effect=providers.ProviderError("simulated"))):
            while not ep.complete:
                if ep.plan.draft.segments[ep.cursor].phase=="commercial":
                    with patch.object(providers,"generate",new=AsyncMock(side_effect=AssertionError("Ad must never improvise"))) as gen:
                        await ep.step()
                        self.assertFalse(gen.called)
                else:await ep.step()
        ads=[t for t in ep.turns if t.action=="commercial"]
        self.assertEqual(len(ads),2)
        self.assertIn("Pausa comercial",ads[0].dialogue.text)
        self.assertIn("FRASE EXACTA 1190",ads[0].dialogue.text)
        self.assertIn("Beneficio facilitado",ads[1].dialogue.text)
        self.assertNotIn("FRASE EXACTA 1190",str(ep.context(reveal_story=False)["previous_dialogue"]))
        self.assertTrue(all(t not in narrative.program_turns(ep.turns) for t in ads))
        self.assertEqual(ep.snapshot()["narrative_progress"]["delivered"],len(ep.turns))
    async def test_buffer_commercial_does_not_accept_chat_mid_break(self):
        ep=await self.episode()
        while ep.plan.draft.segments[ep.cursor].phase!="commercial":await ep.step()
        b=ProgramBuffer(ep)
        self.assertFalse(b.chat_window());self.assertFalse(b.boundary())
        before=ep.cursor
        await ep.step();self.assertEqual(ep.cursor,before)
        await ep.step();self.assertGreater(ep.cursor,before);self.assertTrue(ep.resume_required)
    async def test_plan_validation_and_source_order(self):
        ep=await self.episode()
        planner.validate_draft(ep.plan.draft,ep.request,ep.plan.source_blocks)
        original=agenda.base_draft(ep.plan.draft)
        self.assertEqual([s.source_index for s in original.segments if s.phase=="body"],list(range(1,len(ep.plan.source_blocks)+1)))
        modified=ep.plan.draft.model_copy(deep=True)
        next(s for s in modified.segments if s.phase=="commercial").lines[0].text="Una oferta inventada."
        with self.assertRaises(ValueError):planner.validate_draft(modified,ep.request,ep.plan.source_blocks)
