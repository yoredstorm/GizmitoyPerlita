"""Ear-first direction, bounded generation, persisted timing and compatibility."""
import json
import unittest
from unittest.mock import patch

from app import dialogue_wire, oral, planner, providers, playback, soundstage
from app.director import Episode
from app.models import EpisodeRequest, ScriptLine, Turn
from app.profiles import default_profiles, voice_plan


def response(text, **metadata):
    return {"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"text":text,**metadata})}}],
            "usage":{"prompt_tokens":10,"completion_tokens":5}}


def profiles():
    p=default_profiles()
    p["gizmito"].settings.interaction.fear_sensitivity=.95
    p["gizmito"].settings.interaction.patience=.95
    p["gizmito"].settings.interaction.impulsiveness=.05
    p["perlita"].settings.interaction.fear_sensitivity=.05
    p["perlita"].settings.interaction.patience=.05
    p["perlita"].settings.interaction.impulsiveness=.95
    return p


class OralDirectionTests(unittest.IsolatedAsyncioTestCase):
    def context(self, speaker="gizmito", anchor="Se oyó un golpe detrás de la puerta.", intent="advance"):
        p=profiles();other="perlita" if speaker=="gizmito" else "gizmito"
        direction=oral.direction([],speaker,p[speaker],p[other],genre="horror",action="banter",intent=intent,anchor=anchor)
        return {"genre":"horror","action":"banter","oral_direction":direction,"autonomous_turn":True}

    def test_personality_fallback_and_explicit_metadata_priority(self):
        a=dialogue_wire.decode(response("Eso no me gusta."),"gizmito",self.context())
        b=dialogue_wire.decode(response("Eso no me gusta."),"perlita",self.context("perlita"))
        self.assertEqual(a.performance.emotion,"worried")
        self.assertEqual(b.performance.emotion,"neutral")
        self.assertGreater(b.voice.pace,a.voice.pace)
        self.assertEqual(a.listener.emotion,"neutral")
        explicit=dialogue_wire.decode(response("No es para tanto.",emotion="happy",tone="playful",pace=1.1),"gizmito",self.context())
        self.assertEqual(explicit.performance.emotion,"happy")
        self.assertEqual(explicit.voice.tone,"playful")
        self.assertEqual(explicit.voice.pace,1.1)

    def test_calm_horror_is_not_a_constant_whisper(self):
        ctx=self.context(anchor="La puerta era de madera.")
        d=dialogue_wire.decode(response("Era de madera."),"gizmito",ctx)
        self.assertEqual(d.voice.tone,"warm")
        self.assertEqual(d.performance.emotion,"neutral")
        p=profiles()["gizmito"]
        casual=voice_plan(p,d.voice,d.performance,"casual",True,natural=True)
        horror=voice_plan(p,d.voice,d.performance,"horror",True,natural=True)
        self.assertEqual(casual,horror)
        self.assertIsNone(horror.delivery_tag)

    def test_vocal_beats_without_fluid_toggle_and_no_forced_laugh(self):
        d=dialogue_wire.decode(response("Era una puerta. De pronto, alguien golpeó. Qué raro.",
              vocal_beats=[{"phrase_start":"De pronto","tone":"tense"},{"phrase_start":"Qué raro","tone":"playful"}]),"gizmito",self.context())
        self.assertEqual(len(d.vocal_beats),2)
        p=profiles()["gizmito"]
        self.assertEqual(voice_plan(p,d.voice,d.performance,"horror",True,natural=True,beats=d.vocal_beats).phrase_tags,
                         [{"start_char":d.text.index("De pronto"),"tag":"nervously"}])
        p.settings.voice.adapt_emotion=False
        self.assertFalse(voice_plan(p,d.voice,d.performance,"horror",True,natural=True,beats=d.vocal_beats).phrase_tags)

    def test_local_checks_are_conservative(self):
        self.assertTrue(oral.blocking_findings("Perlita: No sé."))
        self.assertTrue(oral.blocking_findings("No sé. [risas]"))
        self.assertTrue(oral.blocking_findings("Sigamos con los detalles que aporta el texto."))
        self.assertFalse(oral.blocking_findings("Perlita, ¿tú qué harías?"))
        self.assertFalse(oral.blocking_findings("Sí.",["Sí."]))
        self.assertTrue(oral.blocking_findings("Había una puerta cerrada al fondo de aquel pasillo.",["Había una puerta cerrada al fondo de aquel pasillo."]))
        self.assertTrue(oral.advisories("Yo sí creo eso.",["Yo sí creo otra cosa.","Yo sí creo que es posible."]))

    async def test_only_existing_two_attempts_repair_mechanical_output(self):
        context=self.context()
        with patch.object(providers,"post",side_effect=[response("Gizmito: [risas] No sé."),response("No me acerco.")]) as post:
            g=await providers.generate("gizmito",context)
        self.assertEqual(g.dialogue.text,"No me acerco.")
        self.assertEqual(g.attempts,2)
        self.assertEqual(g.input_tokens,20)
        self.assertEqual(post.await_count,2)
        self.assertIn("DIRECCIÓN ORAL 1.6",post.call_args_list[0].args[3]["messages"][0]["content"])
        self.assertIn("etiqueta de hablante",post.call_args_list[1].args[3]["messages"][-1]["content"])

    async def test_no_mechanical_output_on_second_failure(self):
        with patch.object(providers,"post",return_value=response("[risas] No sé.")) as post:
            with self.assertRaises(providers.DialogueFormatError):
                await providers.generate("gizmito",self.context())
        self.assertEqual(post.await_count,2)

    def test_pause_is_contextual_and_patience_changes_timing(self):
        p=profiles()
        d=dialogue_wire.decode(response("¿Y qué pasó?",pause_after_ms=220),"perlita",self.context("perlita"))
        fast=oral.delivery(d,p["perlita"],action="banter",genre="horror",intent="question")
        slow=oral.delivery(d,p["gizmito"],action="banter",genre="horror",intent="question")
        self.assertEqual(fast["kind"],"handoff")
        self.assertLess(fast["pause_ms"],slow["pause_ms"])
        self.assertLess(slow["pause_ms"],650)
        reveal=dialogue_wire.decode(response("Había alguien detrás.",tone="tense",emotion="afraid",intensity=.9),"gizmito",self.context())
        pause=oral.delivery(reveal,p["gizmito"],action="narrate",genre="horror")
        self.assertEqual(pause["kind"],"suspense")
        self.assertGreaterEqual(pause["pause_ms"],500)

    async def test_podcast_persists_one_pause_and_legacy_fallback(self):
        req=EpisodeRequest(title="La puerta",guide="Una puerta de madera.",source_mode="podcast",genre="horror",podcast_execution="autonomous")
        plan=await planner.create_plan(req,profiles());plan.approved=True
        ep=Episode(req,plan=plan)
        t=await ep.step()
        self.assertIsNotNone(t.oral_delivery)
        restored=Turn.model_validate(t.model_dump())
        self.assertEqual(playback.effective_turn_pause(restored),restored.oral_delivery.pause_ms)
        self.assertEqual(soundstage._pause(restored),restored.oral_delivery.pause_ms)
        old=t.model_dump();old.pop("oral_delivery")
        self.assertIsNone(Turn.model_validate(old).oral_delivery)
        self.assertGreaterEqual(playback.effective_turn_pause(Turn.model_validate(old)),650)
        self.assertIn("oral",plan.preflight)

    def test_preflight_signals_without_fake_naturalness_score(self):
        lines=[ScriptLine(speaker="gizmito",text=s,pause_after_ms=220+i*100) for i,s in enumerate(
             ["Yo sí creo que había alguien.","Yo sí creo que era madera.","Yo sí creo que estaba cerrada."])]
        report=oral.plan_signals(lines)
        self.assertEqual(report["short"],3)
        self.assertEqual(report["distinct_planned_pauses"],3)
        self.assertEqual(report["repeated_starts"][0]["count"],3)
        self.assertEqual(report["mechanical_findings"],0)
