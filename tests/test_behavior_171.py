"""Personality extremes must be observable, rather than merely prompt labels."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app import behavior, conversation, dialogue_wire, dynamics, main, planner, providers
from app.director import Episode
from app.models import Decision, EpisodeRequest
from app.profiles import default_profiles, voice_plan
from app.storage import Store

POINT="Se oyó un golpe detrás de la puerta. No sabemos qué lo causó y nadie alcanzó a ver nada."
PRIOR="Escuché un golpe y después no vi nada, aunque esperé un momento largo para tratar de entender qué había pasado al otro lado de la puerta."

def extreme_profiles():
    profiles=default_profiles()
    t=profiles["perlita"].settings.interaction
    t.impulsiveness=t.curiosity=t.patience=t.interruptions=1
    t.fear_sensitivity=0
    return profiles

def wire(text=POINT,**fields):
    return {"model":"mock","choices":[{"finish_reason":"stop","message":{"content":json.dumps({"text":text,**fields},ensure_ascii=False)}}]}

def dialogue(**fields):
    return dialogue_wire.decode(wire(**fields),"perlita",{"genre":"casual"})

class Behavior171(unittest.IsolatedAsyncioTestCase):
    def test_same_neutral_metadata_cannot_erase_extremes(self):
        p=extreme_profiles()
        scene=behavior.scene("horror","banter",POINT,PRIOR,"worried","story")
        self.assertTrue(scene["threat"]);self.assertTrue(scene["long_explanation"])
        g=behavior.contract(p["gizmito"],scene,intent="interpret")
        per=behavior.contract(p["perlita"],scene,intent="question")
        self.assertIn("paciencia",[x["trait"] for x in per["requirements"]])
        self.assertIn("curiosidad",[x["trait"] for x in per["requirements"]])
        neutral=dialogue(tone="warm",emotion="neutral",pace=1,energy=.5)
        a,b=neutral.model_copy(deep=True),neutral.model_copy(deep=True)
        behavior.apply_dialogue(a,g,per);behavior.apply_dialogue(b,per,g)
        self.assertEqual(a.performance.emotion,"worried")
        self.assertEqual(b.performance.emotion,"curious")
        self.assertEqual(a.voice.tone,"tense")
        self.assertEqual(b.voice.tone,"curious")
        self.assertEqual(a.text,b.text)  # server does not rewrite story facts
        vg=voice_plan(p["gizmito"],a.voice,a.performance,"horror",True,True)
        vp=voice_plan(p["perlita"],b.voice,b.performance,"horror",True,True)
        self.assertGreater(vp.speed-vg.speed,.15)
        self.assertGreater(b.voice.energy,a.voice.energy)
        self.assertEqual(b.listener.emotion,"worried")
        # Patience changes the listening direction, never pace.
        p["perlita"].settings.interaction.patience=0
        impatient=behavior.contract(p["perlita"],scene,intent="question")
        self.assertEqual(impatient["pace_target"],per["pace_target"])
        self.assertNotEqual(impatient["requirements"],per["requirements"])

    def test_context_gate_and_fixed_words(self):
        p=extreme_profiles()
        for genre,anchor,kind in [("casual","Fuimos de paseo.","topic"),("horror","No hay peligro.","story"),("horror",POINT,"factual")]:
            s=behavior.scene(genre,"banter",anchor,PRIOR,"worried",kind)
            self.assertFalse(s["threat"])
            d=dialogue(emotion="neutral")
            behavior.apply_dialogue(d,behavior.contract(p["gizmito"],s),behavior.contract(p["perlita"],s))
            self.assertEqual(d.performance.emotion,"neutral")
        s=behavior.scene("horror","banter",POINT,PRIOR,"worried","story")
        d=dialogue(tone="tense",emotion="afraid")
        behavior.apply_dialogue(d,behavior.contract(p["perlita"],s),behavior.contract(p["gizmito"],s),emotion_allowed=False)
        self.assertEqual(d.performance.emotion,"afraid")
        self.assertEqual(d.text,POINT)

    def test_intent_and_safe_listener_opportunity(self):
        p=extreme_profiles()
        req=EpisodeRequest(title="Ensayo",guide=POINT,genre="horror",source_kind="story",dynamic_enabled=True)
        a=conversation.scene_direction(req,[],p["gizmito"],"gizmito",anchor=POINT)
        b=conversation.scene_direction(req,[],p["perlita"],"perlita",anchor=POINT)
        self.assertEqual(a["recommended_intent"],"interpret")
        self.assertEqual(b["recommended_intent"],"question")
        s=behavior.scene("horror","banter",POINT,PRIOR,"worried","story")
        allowed=dynamics.options(req,[],p["perlita"])
        self.assertIn("interrupt",allowed)
        self.assertTrue(behavior.listener_opportunity(p["perlita"],POINT,allowed,[],s)["strong"])
        self.assertFalse(behavior.listener_opportunity(p["perlita"],POINT,allowed,[],s,pending=True)["strong"])
        self.assertFalse(behavior.listener_opportunity(p["perlita"],POINT,["none"],[],s)["strong"])
        self.assertFalse(behavior.listener_opportunity(p["gizmito"],POINT,allowed,[],s)["strong"])
        self.assertFalse(behavior.listener_opportunity(p["perlita"],"Un golpe.",allowed,[],s)["strong"])

    async def test_provider_corrects_clear_contradiction_in_existing_retry_budget(self):
        p=extreme_profiles()
        s=behavior.scene("horror","banter",POINT,PRIOR,"worried","story")
        ctx={"genre":"horror","action":"banter","current_section":POINT,"behavior_contract":behavior.contract(p["perlita"],s)}
        with patch.object(providers,"post",new=AsyncMock(side_effect=[wire("Me muero de miedo."),wire("¿De dónde vino ese golpe? Podemos comprobarlo.")])) as post:
            g=await providers.generate("perlita",ctx)
        self.assertEqual(post.await_count,2)
        self.assertEqual(g.attempts,2)
        self.assertIn("comprobarlo",g.dialogue.text)
        self.assertIn("contraste",post.call_args_list[1].args[3]["messages"][-1]["content"])
        self.assertFalse(behavior.local_findings('El personaje dijo "me muero de miedo".',ctx))

    async def test_live_approved_point_has_effective_profile_and_fallback_trace(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/"db")
            for name,profile in extreme_profiles().items():
                store.update_profile(name,store.profiles()[name].version,profile.settings)
            req=EpisodeRequest(title="La puerta",guide=POINT,source_mode="podcast",source_kind="story",
                               podcast_execution="autonomous",genre="horror",dynamic_enabled=True)
            plan=await planner.create_plan(req,store.profiles());plan.approved=True
            for i,line in enumerate(plan.draft.segments[1].lines):
                line.text=POINT if i==0 else "El golpe se escuchó muy cerca. Todavía no sabemos de dónde vino."
            ep=Episode(req.model_copy(update={"mode":"live"}),store=store,plan=plan)
            async def decide(ctx,candidate):
                return Decision(provider="jev",action="banter",intent="advance",reason="Genérico")
            async def generate(who,ctx):
                d=dialogue(text=ctx["punto_aprobado"],tone="warm",emotion="neutral",pace=1,energy=.5)
                return providers.Generation(d,"mock")
            async def review(anchor,dialog,ctx):
                if ctx["behavior_contract"]["opportunities"]["threat"]:
                    self.assertNotEqual(dialog.performance.emotion,"neutral")
                return {"adaptation_review":"accepted","character_fit":"fit"}
            with patch.object(providers,"decide",side_effect=decide),patch.object(providers,"generate",side_effect=generate),patch.object(providers,"review_autonomous",side_effect=review):
                while ep.cursor==0:await ep.step()
                a=await ep.step()
                b=await ep.step()
            turns={x.speaker:x for x in [a,b]}
            self.assertEqual(turns["gizmito"].dialogue.performance.emotion,"worried")
            self.assertEqual(turns["perlita"].dialogue.performance.emotion,"curious")
            for t in turns.values():
                self.assertEqual(t.behavior_report["word_source"],"autonomous")
                self.assertEqual(t.behavior_report["profile_version"],2)
                self.assertEqual(t.behavior_report["character_fit"],"fit")
            self.assertGreater(turns["perlita"].voice_plan.speed,turns["gizmito"].voice_plan.speed)
            # Ensure a previously prepared script keeps its literal words in a low-reserve fallback.
            if not ep.complete:
                approved=ep.script_line().text
                fallback=(await ep._build(force_script=True)).turn
                self.assertEqual(fallback.dialogue.text,approved)
                self.assertEqual(fallback.behavior_report["word_source"],"fallback")

    async def test_audition_uses_draft_without_saving_and_real_generator_interface(self):
        p=extreme_profiles();original=default_profiles()
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/"db")
            gen=providers.Generation(dialogue(tone="tense",emotion="afraid",pace=1),"mock")
            with patch.object(main,"get_store",return_value=store),patch.object(providers,"generate",new=AsyncMock(return_value=gen)) as generate,patch.object(main.speech,"synthesize",new=AsyncMock(return_value=SimpleNamespace(mp3=b"test-audio"))):
                result=await main.behavior_preview("perlita",p["perlita"].settings,"threat",True)
            payload=json.loads(result.body)
            self.assertEqual(payload["performance"]["effective"]["emotion"],"curious")
            self.assertEqual(payload["audio_base64"],"dGVzdC1hdWRpbw==")
            self.assertEqual(generate.call_args.args[1]["behavior_contract"]["fear_sensitivity"],0)
            self.assertEqual(store.profiles()["perlita"].settings.interaction.fear_sensitivity,original["perlita"].settings.interaction.fear_sensitivity)
