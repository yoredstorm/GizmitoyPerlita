"""End-to-end contract tests for editable profiles and narrative continuity."""
import json
import tempfile
import unittest
from unittest.mock import AsyncMock,patch

from app import conversation, dynamics, narrative, persona, planner, providers
from app.director import Episode
from app.models import CommentRequest, Decision, EpisodeRequest
from app.profiles import default_profiles, voice_plan
from app.storage import Store
from test_editorial_120 import draft_for,novita,jev
from test_program_memory_130 import emit


class Narrative150(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(self.tmp.name)

    def test_each_behavior_control_has_distinct_semantic_anchors(self):
        settings=default_profiles()["perlita"].settings
        self.assertEqual(set(persona.TRAITS["cognition"]),set(type(settings.cognition).model_fields))
        self.assertEqual(set(persona.TRAITS["interaction"]),set(type(settings.interaction).model_fields))
        for group,traits in persona.TRAITS.items():
            for key in traits:
                with self.subTest(group=group,key=key):
                    cues=[]
                    for value in (0,.5,1):
                        profile=default_profiles()["perlita"]
                        setattr(getattr(profile.settings,group),key,value)
                        payload=persona.brief(profile)
                        self.assertEqual(payload[group][key],value)
                        cues.append(payload["trait_direction"][key])
                    self.assertEqual(len(set(cues)),3)

    async def test_persistent_edits_reach_both_providers_and_draft_revision(self):
        p=self.store.profiles()["perlita"]
        p.settings.cognition.initiative=0
        p.settings.interaction.interruptions=0
        p.settings.interaction.patience=.05
        p.settings.interaction.fear_sensitivity=.10
        p.settings.personality="Muy paciente y muy temerosa."
        p.settings.preferences="Prefiere paseos silenciosos."
        p.settings.positions="Valora turnarse para jugar."
        p.settings.speaking_style="Frases breves, sin muletillas."
        p.settings.voice.speed=.81
        p.settings.voice.adapt_emotion=False
        saved=self.store.update_profile("perlita",p.version,p.settings)
        persisted=Store(self.tmp.name).profiles()
        req=EpisodeRequest(title="Los juguetes",mode="live",source_mode="podcast",dynamic_enabled=True)
        draft=draft_for(req)
        with patch.object(providers,"post",new=AsyncMock(side_effect=[novita(draft),jev()])) as post:
            plan=await planner.create_plan(req,persisted)
        self.assertEqual(post.await_count,2)
        user=json.loads(post.await_args_list[0].args[3]["messages"][1]["content"])
        brief=user["profiles"]["perlita"]
        self.assertEqual(brief,persona.brief(saved))
        self.assertEqual(brief["profile_version"],saved.version)
        self.assertIn("5% · Muy impaciente",brief["trait_direction"]["patience"])
        self.assertIn("10% · Difícil de asustar",brief["trait_direction"]["fear_sensitivity"])
        self.assertEqual(brief["delivery_direction"]["base_speed"],.81)
        self.assertFalse(brief["delivery_direction"]["adapt_emotion"])
        self.assertNotIn("voice_id",brief)
        self.assertEqual(brief,post.await_args_list[1].args[3]["state"]["character_profiles"]["perlita"])
        self.assertEqual(brief,plan.character_bible["perlita"])
        self.assertEqual(plan.narrative_map[1]["objective"],plan.draft.segments[1].objective)
        self.assertIn("trait_direction",post.await_args_list[0].args[3]["messages"][0]["content"])
        self.assertIn("autoridad para la CONDUCTA",post.await_args_list[0].args[3]["messages"][0]["content"])
        saved.settings.cognition.initiative=1
        saved=self.store.update_profile("perlita",saved.version,saved.settings)
        with patch.object(providers,"post",new=AsyncMock(return_value=jev())) as post:
            await planner.recheck_plan(req,plan)
        self.assertEqual(post.await_args.args[3]["state"]["character_profiles"]["perlita"]["cognition"]["initiative"],0)
        # Actual turn generation and JEV decision use the current profile,
        # not the historical archived one. No unapproved future objective.
        plan.approved=True;plan.draft.segments[1].objective="PRIVATE_FUTURE_OBJECTIVE"
        plan.narrative_map[1]["objective"]="PRIVATE_FUTURE_OBJECTIVE"
        ep=Episode(req.model_copy(update={"podcast_execution":"autonomous"}),store=self.store,plan=plan)
        ep.cursor=1
        # Existing test fixture supplies an actual prior published turn.
        prior=await emit(self.store)
        ep.turns=prior.turns[:2]
        seen=[]
        async def decide(ctx,comment):
            seen.append(ctx)
            return Decision(provider="jev",action="narrate",intent="advance",reason="Test")
        async def generate(who,ctx):
            seen.append(ctx)
            return providers.Generation(planner.dialog_from_line(ep.script_line(),req.genre,"none"),"test")
        async def review(anchor,dialog,ctx):
            seen.append(ctx)
            return {"adaptation_review":"accepted"}
        with patch.object(providers,"decide",side_effect=decide),patch.object(providers,"generate",side_effect=generate),patch.object(providers,"review_autonomous",side_effect=review):
            await ep.step()
        self.assertEqual(len(seen),3)
        for ctx in seen:
            self.assertEqual(ctx["character_profiles"]["perlita"]["cognition"]["initiative"],1)
            self.assertIn("5% · Muy impaciente",ctx["character_profiles"]["perlita"]["trait_direction"]["patience"])
            self.assertNotIn("PRIVATE_FUTURE_OBJECTIVE",json.dumps(ctx))
        self.assertEqual(ep.turns[-1].character_profile_version,self.store.profiles()[ep.turns[-1].speaker].version)

    async def test_zero_interruption_and_real_voice_plan(self):
        p=default_profiles()["perlita"]
        p.settings.interaction.interruptions=0
        req=EpisodeRequest(title="Relato",guide="Un momento de suspenso",genre="horror",dynamic_enabled=True)
        self.assertFalse(set(dynamics.options(req,[],p)) & dynamics.AUDIBLE)
        p.settings.interaction.interruptions=1
        self.assertTrue(set(dynamics.options(req,[],p)) & dynamics.AUDIBLE)
        ep=await emit(self.store)
        turn=next(t for t in ep.turns if t.action=="narrate")
        p.settings.voice.adapt_emotion=False
        p.settings.voice.stability=.23;p.settings.voice.style=.79
        p.settings.voice.similarity_boost=.33;p.settings.voice.use_speaker_boost=False
        p.settings.voice.speed=.8;p.settings.voice_id="voice_test_123456"
        base=voice_plan(p,turn.dialogue.voice,turn.dialogue.performance,"horror",False)
        self.assertEqual(base.voice_id,p.settings.voice_id)
        self.assertEqual(base.stability,.23);self.assertEqual(base.style,.79)
        self.assertEqual(base.similarity_boost,.33);self.assertFalse(base.use_speaker_boost)
        self.assertAlmostEqual(base.speed,max(.7,min(1.2,p.settings.voice.speed*turn.dialogue.voice.pace)),places=3)
        p.settings.voice.adapt_emotion=True;p.settings.voice.dramatic_intensity=1
        expressive=voice_plan(p,turn.dialogue.voice.model_copy(update={"tone":"whisper"}),turn.dialogue.performance,"horror",True)
        self.assertEqual(expressive.delivery_tag,"whispers")
        p.settings.voice.dramatic_intensity=0
        self.assertIsNone(voice_plan(p,turn.dialogue.voice,turn.dialogue.performance,"horror",True).delivery_tag)

    async def test_question_preserved_over_chat_then_cleared_and_payoff_anchor(self):
        ep=await emit(self.store)
        intro=ep.turns[0].model_copy(deep=True)
        a=next(t for t in ep.turns if t.action=="narrate").model_copy(deep=True)
        a.dialogue.text="¿Por qué guardaste el osito?"
        a.speaker="gizmito";a.decision.intent="question"
        chat=a.model_copy(deep=True,update={"index":a.index+1,"comment_id":"private","action":"answer_comment"})
        chat.dialogue.text="¿Pregunta privada del espectador?"
        follow=chat.model_copy(deep=True,update={"index":a.index+2,"action":"comment_followup"})
        state=narrative.live_state([intro,a,chat,follow],1,1,5,phase="body",line_total=4)
        self.assertEqual(state["objective"],"return")
        self.assertEqual(state["pending_question"]["text"],a.dialogue.text)
        self.assertNotIn("privada",json.dumps(state))
        d=conversation.scene_direction(ep.request,[intro,a,chat,follow],default_profiles()["perlita"],"perlita",thread=state)
        self.assertEqual(d["recommended_intent"],"answer")
        self.assertNotIn("question",d["intent_options"])
        answer=a.model_copy(deep=True,update={"index":a.index+3,"speaker":"perlita"})
        answer.dialogue.text="Porque es mi juguete favorito."
        state=narrative.live_state([intro,a,chat,follow,answer],1,2,5,phase="body",line_total=4)
        self.assertNotIn("pending_question",state)
        state=narrative.live_state([intro,a,chat,follow,answer],4,0,5,phase="closing",line_total=2)
        self.assertEqual(state["objective"],"payoff")
        self.assertEqual(state["opening_anchor"]["text"],intro.dialogue.text)

    async def test_narrative_monitor_only_confirmed_and_edit_updates_objective(self):
        ep=await emit(self.store)
        published=narrative.progress(ep.plan,ep.turns)
        self.assertEqual(published["delivered"],published["planned"])
        confirmed=narrative.progress(ep.plan,ep.turns,True)
        self.assertEqual(confirmed["delivered"],0)
        self.assertEqual(confirmed["current_block"],1)
        ep.turns[0].airing_completed_at="2026-12-27T12:00:00+00:00"
        confirmed=narrative.progress(ep.plan,ep.turns,True)
        self.assertEqual(confirmed["delivered"],1)
        req=ep.request.model_copy(update={"mode":"demo"})
        draft=ep.plan.draft.model_copy(deep=True)
        draft.segments[1].objective="Un objetivo revisado"
        updated=await planner.update_plan(req,ep.plan,draft)
        self.assertEqual(updated.narrative_map[1]["objective"],"Un objetivo revisado")
