"""Listening state, evidence boundary, integrated writer/reviewer and fallback.
Real provider intelligence and acoustic quality are deliberately not simulated as measured.
"""
import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch
from app import listening, organic, providers, program_memory
from app.profiles import default_profiles
from test_organic_180 import spoken, wire
import test_complicity_1110 as chemistry


def row(index, speaker, text, emotion="neutral", intent="interpret", *, done=True, cue=None, timeline=(), media=None, action="banter", comment=None):
    return NS(index=index,speaker=speaker,action=action,comment_id=comment,media_id=media,
              airing_completed_at="done" if done else None,
              dialogue=NS(text=text,performance=NS(emotion=emotion,intensity=.9)),
              decision=NS(intent=intent),interaction=cue,timeline=list(timeline))


def context(**updates):
    c=dict(phase="body",action="banter",agenda_kind="exchange",genre="casual",source_kind="story",
           narrative_state={},behavior_contract={"opportunities":{}},punto_aprobado="Conversar sobre el colador.")
    c.update(updates)
    return c


class ReactivePolicy(unittest.TestCase):
    def setUp(self): self.profiles=default_profiles()

    def test_opposite_sensitivities_and_decay(self):
        profiles=self.profiles
        profiles["gizmito"].settings.interaction.fear_sensitivity=0
        profiles["perlita"].settings.interaction.fear_sensitivity=1
        fear_g=row(1,"gizmito","Escuché un golpe.","afraid")
        fear_p=row(1,"perlita","Escuché un golpe.","afraid")
        ini=listening.reactive_state([],profiles)["hosts"]
        high=listening.reactive_state([fear_g],profiles)["hosts"]
        low=listening.reactive_state([fear_p],profiles)["hosts"]
        self.assertGreater(high["perlita"]["fear"],ini["perlita"]["fear"]+.15)
        self.assertEqual(low["gizmito"]["fear"],ini["gizmito"]["fear"])
        calm=row(2,"gizmito","Estamos a salvo.","relieved","reassure")
        after=listening.reactive_state([fear_g,calm],profiles)["hosts"]
        self.assertLess(after["perlita"]["fear"],high["perlita"]["fear"])
        self.assertGreater(after["perlita"]["warmth"],high["perlita"]["warmth"])
        neutral=[row(n,"gizmito","Un detalle tranquilo.") for n in range(2,20)]
        end=listening.reactive_state([fear_g,*neutral],profiles)["hosts"]
        self.assertLess(end["perlita"]["fear"],high["perlita"]["fear"])

    def test_projection_excluded_from_public_state_and_chat(self):
        ts=[row(1,"gizmito","Qué alegría.","happy"),row(2,"perlita","Me asusté.","afraid",done=False),
            row(3,"perlita","Un comentario.","annoyed",action="answer_comment",comment="chat")]
        state=listening.reactive_state(ts,self.profiles,tracked=True,committed_only=True)
        self.assertEqual(state["observed_turns"],1)
        self.assertEqual(state,listening.reactive_state(ts[:1],self.profiles,tracked=True,committed_only=True))
        forecast=listening.reactive_state(ts,self.profiles,tracked=True)
        self.assertEqual(forecast["observed_turns"],2)
        self.assertEqual(forecast["basis"],"forecast")

    def test_audio_cue_requires_real_completion_and_track(self):
        cue=NS(character="perlita",kind="interrupt",status="ready",text="¿Del techo?",audio=object(),performance=NS(emotion="curious"))
        a=row(1,"gizmito","Cayó agua. Aún no sabemos de dónde.",cue=cue,timeline=[NS(channel="listener")],done=False,media="original")
        b=listening.contract([a],[a],self.profiles,"perlita",context(),tracked=True)
        self.assertEqual(b["source"]["basis"],"provisional");self.assertNotIn("source_cue",b)
        a.airing_completed_at="done"
        b=listening.contract([a],[a],self.profiles,"perlita",context(),tracked=True)
        self.assertEqual(b["source_cue"]["text"],"¿Del techo?")
        a.timeline=[]
        self.assertNotIn("source_cue",listening.contract([a],[a],self.profiles,"perlita",context(),tracked=True))
        a.timeline=[NS(channel="listener")];cue.status="degraded"
        self.assertNotIn("source_cue",listening.contract([a],[a],self.profiles,"perlita",context(),tracked=True))
        # Same index and text do not certify replacement media.
        new=row(1,"gizmito",a.dialogue.text,media="replacement",done=False)
        self.assertEqual(listening.contract([new],[a],self.profiles,"perlita",context(),tracked=True)["source"]["basis"],"provisional")

    def test_question_wins_and_detour_only_in_free_exchange(self):
        a=row(1,"perlita","¿Sale del techo o del caño?",intent="question")
        c=context(narrative_state={"pending_question":{"speaker":"perlita","turn":1,"text":a.dialogue.text}})
        contract=listening.contract([a],[a],self.profiles,"gizmito",c,audio_enabled=False)
        self.assertEqual(contract["mode"],"answer");self.assertFalse(contract["allow_brief_detour"])
        self.assertIn("no consta",contract["guidance"])
        b=row(2,"perlita","El colador parece un paraguas.")
        for restriction in ({"agenda_kind":"point"},{"source_kind":"factual"},{"genre":"horror"},
                            {"behavior_contract":{"opportunities":{"sensitive":True}}}):
            self.assertFalse(listening.contract([b],[b],self.profiles,"gizmito",context(**restriction))["allow_brief_detour"])
        self.assertTrue(listening.contract([b],[b],self.profiles,"gizmito",context())["allow_brief_detour"])
        self.assertEqual(listening.contract([b],[b],self.profiles,"perlita",context())["mode"],"extend")
        chat=row(3,"gizmito","Saludo.",comment="chat",action="answer_comment")
        self.assertIsNone(listening.contract([b,chat],[b,chat],self.profiles,"gizmito",context()))
        back=listening.contract([b,chat],[b,chat],self.profiles,"gizmito",context(narrative_state={"returning_from_chat":True}))
        self.assertEqual((back["mode"],back["source"]["turn"]),("return",2))

    def test_acting_default_bounded_and_opt_out(self):
        profile=self.profiles["gizmito"]
        direction={"speaker_defaults":{"energy":.55,"pace":1,"pause_after_ms":200}}
        affect={"warmth":1,"curiosity":1,"fear":0,"friction":1}
        change=listening.adapt_defaults(direction,{"mode":"consider","affect":affect},profile)
        self.assertGreater(change["speaker_defaults"]["energy"],.55)
        self.assertLessEqual(change["speaker_defaults"]["energy"],.62)
        self.assertEqual(change["speaker_defaults"]["pause_after_ms"],300)
        self.assertEqual(direction["speaker_defaults"]["pause_after_ms"],200)
        profile.settings.voice.adapt_emotion=False
        self.assertEqual(listening.adapt_defaults(direction,{"mode":"consider","affect":affect},profile),direction)


class Integration1120(unittest.IsolatedAsyncioTestCase):
    async def test_writer_and_reviewer_same_two_calls_optional_observation(self):
        profiles=default_profiles();a=row(1,"perlita","¿Sale del techo o del caño?",intent="question")
        c=context(narrative_state={"pending_question":{"speaker":"perlita","turn":1,"text":a.dialogue.text}})
        c.update(organic_turn=True,autonomous_turn=True,speaker="gizmito",intention="answer",character_profiles={},previous_dialogue=[])
        c["listening_contract"]=listening.contract([a],[a],profiles,"gizmito",c,audio_enabled=False)
        response=wire("No lo hemos descubierto todavía. El colador sí recoge una gota.")
        with patch.object(providers,"post",new=AsyncMock(side_effect=[response,{"answers":{"adaptation":{"choice":"accepted"},"listening_quality":{"choice":"connected"}}}])) as post:
            g=await providers.generate("gizmito",c)
            r=await providers.review_autonomous(c["punto_aprobado"],g.dialogue,c)
        self.assertEqual(post.await_count,2)
        supplied=json.loads(post.call_args_list[0].args[3]["messages"][1]["content"])
        self.assertEqual(supplied["listening_contract"]["source"]["quote"],a.dialogue.text)
        self.assertEqual(r["listening_review"],"connected")
        request=post.call_args_list[1].args[3]
        self.assertIn("listening_quality",request["questions"])
        self.assertEqual(request["state"]["listening_contract"]["mode"],"answer")
        with patch.object(providers,"post",new=AsyncMock(return_value={"answers":{"adaptation":{"choice":"accepted"}}})):
            r=await providers.review_autonomous(c["punto_aprobado"],g.dialogue,c)
        self.assertEqual(r["adaptation_review"],"accepted");self.assertNotIn("listening_review",r)

    async def test_inline_interruption_review_same_call(self):
        c=context();c.update(organic_turn=True,autonomous_turn=True,natural_turntaking=True,
            speaker="gizmito",intention="interpret",character_profiles={},previous_dialogue=[],
            interaction_kind="interrupt",interaction_options=["interrupt"])
        response=wire("Cayó una gota. Todavía no sabemos si viene del techo.",
            listener_cue={"kind":"interrupt","after_text":"Cayó una gota.","text":"¿Del techo?"})
        with patch.object(providers,"post",new=AsyncMock(side_effect=[response,{
            "answers":{"adaptation":{"choice":"accepted"},"continuation_quality":{"choice":"responsive"}}}])) as post:
            g=await providers.generate("gizmito",c)
            r=await providers.review_autonomous(c["punto_aprobado"],g.dialogue,c)
        self.assertEqual(post.await_count,2)
        self.assertEqual(r["continuation_review"],"responsive")
        request=post.call_args_list[1].args[3]
        self.assertIn("continuation_quality",request["questions"])
        self.assertEqual(request["state"]["proposal"]["listener_cue"]["text"],"¿Del techo?")

    async def test_actual_director_context_and_fallback(self):
        ep=await chemistry.Engine1110.episode(self,paired=False)
        observed=[]
        async def generate(who,c):
            observed.append(c.get("listening_contract"))
            if c.get("phase")=="opening":return providers.Generation(spoken("Hay un colador en la cocina."),"fixture")
            if ep.turns_in_beat==0:return providers.Generation(spoken("¿De dónde cae el agua?"),"fixture")
            return providers.Generation(spoken("Todavía no lo sabemos; no voy a adivinar."),"fixture")
        with patch.object(providers,"generate",side_effect=generate),patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"accepted","listening_review":"connected"})):
            while ep.cursor==0:await ep.step()
            first=await ep.step();second=await ep.step()
        self.assertEqual(second.script.listening_mode,"answer")
        self.assertEqual(second.script.listening_ref,first.index)
        self.assertEqual(second.script.listening_review,"connected")
        self.assertEqual(observed[-1]["source"]["quote"],first.dialogue.text)
        self.assertEqual(ep.snapshot()["listening_state"]["basis"],"published")
        with patch.object(providers,"generate",new=AsyncMock(return_value=providers.Generation(spoken("Repito pero no aporta."),"fixture"))),patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"rejected","listening_review":"weak"})):
            rejected=await ep.step()
        self.assertEqual(rejected.script.delivery,"fallback")
        checkpoint=ep.checkpoint();checkpoint["status"]="finished"
        review=program_memory.evaluate(checkpoint)["listening_signals"]["review"]
        self.assertNotIn("weak",review)
        self.assertGreater(review.get("connected",0),0)
