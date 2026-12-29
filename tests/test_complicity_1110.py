"""1.11 contracts and integration: real director/wire/reviewer payloads;
model replies are explicit fixtures, not a claim of human-sounding voices.
"""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

from app import dialogue_wire, organic, planner, providers, spark
from app.director import Episode
from app.live_buffer import ProgramBuffer
from app.models import CommentRequest, EpisodeRequest
from app.profiles import default_profiles
from app.storage import Store
from test_organic_180 import wire, spoken


def row(n, speaker, text, *, emotion="neutral", intent="interpret", offer=None,
        used=False, ref=None, aired=True, comment=None, action="banter"):
    return NS(index=n, speaker=speaker, dialogue=NS(text=text, performance=NS(emotion=emotion)),
              decision=NS(intent=intent), script=NS(revision=1, segment_index=(n-1)//4+1,
              line_index=(n-1)%4+1, spark=offer, spark_used=used, spark_ref=ref),
              airing_completed_at="ended" if aired else None, comment_id=comment, action=action)


def context(**kw):
    return dict(agenda_kind="exchange", phase="body", genre="casual", source_kind="topic",
                punto_aprobado="Comentar la estrategia de la mochila.", narrative_state={},
                behavior_contract={"opportunities": {}}, interaction_options=[], **kw)


def options(**kw):
    c=context()
    c.update(kw)
    return c


class SparkPolicy(unittest.TestCase):
    def setUp(self):
        self.g,self.p=(default_profiles()[who] for who in ("gizmito","perlita"))

    def history(self, *, aired=True):
        return [row(1,"gizmito","Mi estrategia es llevar una mochila gigante.",emotion="amused",intent="humor",aired=aired),
                row(2,"perlita","El desayuno estaba listo."),
                row(3,"gizmito","La ventana daba al jardín."),
                row(4,"perlita","Había flores de varios colores."),
                row(5,"gizmito","La caminata empezaba temprano."),
                row(6,"perlita","El camino tenía árboles."),
                row(7,"gizmito","Las piedras estaban mojadas."),
                row(8,"perlita","Cruzamos un puente de madera."),
                row(9,"gizmito","Metimos las botellas en la mochila antes de salir.")]

    def test_same_episode_callback_is_literal_and_relevant_beyond_window(self):
        history=self.history()
        found=spark.opportunity(history,history,self.p,self.g,context(),confirmed=True)
        self.assertEqual(found["kind"],"callback")
        self.assertEqual(found["detail"],{"ref":"1:1:1","turn":1,"speaker":"gizmito","text":history[0].dialogue.text})
        self.assertNotIn(history[0].dialogue.text,[t.dialogue.text for t in history[-6:]])
        self.assertIsNone(spark.callback(history,history,"El timbre tenía un cable azul", "perlita",set(),confirmed=True))
        self.assertIsNone(spark.callback(history,history,"mochila", "perlita",{"1:1:1"},confirmed=True))

    def test_unplayed_projected_and_chat_rows_never_supply_callback(self):
        history=self.history(aired=False)
        self.assertNotEqual((spark.opportunity(history,history,self.p,self.g,context(),confirmed=True) or {}).get("kind"),"callback")
        history[0].airing_completed_at="ended"
        self.assertNotEqual((spark.opportunity(history,history[1:],self.p,self.g,context(),confirmed=False) or {}).get("kind"),"callback")
        history[0].comment_id="chat"
        self.assertIsNone(spark.callback(history,history,"mochila", "perlita",set(),confirmed=False))

    def test_no_opportunity_on_pending_question_fact_tension_or_horror(self):
        history=self.history()
        for c in (options(agenda_kind="point"), options(phase="closing"), options(source_kind="factual"),
                  options(narrative_state={"pending_question":{"speaker":"gizmito"}}),
                  options(narrative_state={"returning_from_chat":True}),
                  options(relationship_state={"tension":.5}), options(genre="horror"),
                  options(behavior_contract={"opportunities":{"threat":True}}),
                  options(punto_aprobado="Hablemos de una tragedia.")):
            self.assertIsNone(spark.opportunity(history,history,self.p,self.g,c),c)
        relief=options(genre="horror", punto_aprobado="Fue una falsa alarma. La mochila estaba a salvo.")
        self.assertEqual(spark.opportunity(history,history,self.p,self.g,relief)["kind"],"callback")
        history[-1].dialogue.performance.emotion="afraid"
        self.assertIsNone(spark.opportunity(history,history,self.p,self.g,relief))

    def test_traits_not_character_name_or_turn_parity(self):
        active=[row(1,"gizmito","La mochila gigante parecía de otro planeta.")]
        fast=spark.opportunity(active,active,self.p,self.g,context())
        self.assertIn(fast["kind"],spark.PLAY)
        # Flip the profile values, not the names. Same context and same parity.
        quiet=self.p.model_copy(deep=True);quiet.settings.cognition.playfulness=0
        quiet.settings.interaction.curiosity=0;quiet.settings.cognition.initiative=0
        self.assertIsNone(spark.opportunity(active,active,quiet,self.g,context()))
        g=self.g.model_copy(update={"character":"perlita"})
        neutral=spark.opportunity(active,active,g,self.p,context())
        self.assertTrue(neutral is None or neutral["kind"] not in spark.PLAY)
        high=self.p.model_copy(update={"character":"gizmito"})
        other=[row(1,"perlita",active[0].dialogue.text)]
        self.assertEqual(spark.opportunity(other,other,high,self.g,context())["kind"],fast["kind"])

    def test_declined_opportunities_and_actual_humor_have_cooldown(self):
        history=self.history()
        history[-2].script.spark="literal"
        self.assertIsNone(spark.opportunity(history,history,self.p,self.g,context()))
        self.assertTrue(spark.resting(history))
        history[-2].script.spark=None
        history[-2].decision.intent="humor";history[-3].decision.intent="humor"
        self.assertNotIn((spark.opportunity(history,history,self.p,self.g,context()) or {}).get("kind"),spark.PLAY)
        self.assertTrue(spark.resting(history))

    def test_emotional_contagion_once_only_after_real_content(self):
        history=[row(1,"gizmito","La mochila necesita su propia matrícula.",emotion="amused",intent="humor",offer="imagine",used=True)]
        self.assertEqual(spark.opportunity(history,history,self.p,self.g,context())["kind"],"contagion")
        history.append(row(2,"perlita","Y su propio estacionamiento.",emotion="amused",offer="contagion",used=True))
        self.assertIsNone(spark.opportunity(history,history,self.g,self.p,context()))
        history[0].dialogue.performance.emotion="sad"
        self.assertIsNone(spark.opportunity(history[:1],history[:1],self.p,self.g,context()))

    def test_marks_are_optional_and_cannot_be_invented(self):
        payload=wire("La mochila necesita matrícula.",spark_used=True)
        self.assertFalse(dialogue_wire.decode(payload,"perlita",{}).spark_used)
        c=dict(organic_turn=True,spark={"kind":"imagine"})
        self.assertTrue(dialogue_wire.decode(payload,"perlita",c).spark_used)
        self.assertFalse(dialogue_wire.decode(wire("La mochila es grande.",spark_used="true"),"perlita",c).spark_used)


class Engine1110(unittest.IsolatedAsyncioTestCase):
    async def episode(self, *, store=None, paired=True, guide=""):
        req=EpisodeRequest(title="La mochila", guide=guide, source_mode="podcast", source_kind="topic",
                           podcast_rhythm="dynamic", podcast_execution="organic", genre="casual",
                           natural_turntaking=True, conversational_audio=True, dynamic_enabled=True)
        plan=await planner.create_plan(req,default_profiles())
        for si,segment in enumerate(plan.draft.segments):
            for li,line in enumerate(segment.lines):
                line.agenda=f"Desarrollar el detalle vigente {si+1}.{li+1}."
                line.agenda_kind="point"
                line.text=f"Respaldo aprobado {si+1}.{li+1} para la voz {line.speaker}."
                line.intent="interpret"
            if segment.phase=="body":
                segment.lines[1].agenda_kind="exchange"
                if paired:segment.lines[2].agenda_kind="exchange"
                segment.lines[1].agenda="Intercambiar impresiones sobre la mochila."
                segment.lines[2].agenda="Recoger la idea sin agregar datos." if paired else "Punto obligatorio e independiente."
        plan.approved=True
        ep=Episode(req.model_copy(update={"mode":"live"}),plan=plan,store=store)
        if store:store.save_episode(ep)
        return ep

    async def prefix(self, ep):
        async def generate(who,c):
            n=len(ep.turns)
            d=spoken(("Presentamos el viaje." if n==0 else "Tenemos una mochila." if n==1 else "El tamaño de la mochila llama la atención."))
            d.floor_after="hold" if c.get("floor_offer") else None
            return providers.Generation(d,"fixture")
        with patch.object(providers,"generate",side_effect=generate),patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"accepted"})):
            while ep.cursor==0:await ep.step()
            return await ep.step()

    async def test_four_slot_exchange_restores_floor_and_point_no_third_turn(self):
        ep=await self.episode()
        a=await self.prefix(ep)
        seen=[]
        async def generate(who,c):
            seen.append((who,c.get("floor_continues"),c.get("floor_returns")))
            return providers.Generation(spoken({"gizmito":"Podría llevarla al hombro.","perlita":"Prefiero que siga en el suelo."}[who]),"fixture")
        with patch.object(providers,"generate",side_effect=generate),patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"accepted"})):
            b=await ep.step();c=await ep.step()
        self.assertEqual([t.speaker for t in [a,b,c]],["gizmito","gizmito","perlita"])
        self.assertEqual([t.script.line_index for t in [a,b,c]],[1,2,3])
        self.assertEqual([t.script.floor_role for t in [a,b,c]],[None,"hold","return"])
        self.assertEqual(seen,[("gizmito",True,False),("perlita",False,True)])
        self.assertNotEqual(b.voice_plan.voice_id,c.voice_plan.voice_id)
        self.assertEqual(ep.script_line().agenda_kind,"point")
        self.assertEqual(ep.snapshot()["plan_progress"]["floor_returns"],1)

    async def test_return_survives_restart_rejection_low_reserve_and_chat(self):
        for force in (False,True):
            with tempfile.TemporaryDirectory() as tmp:
                store=Store(Path(tmp));ep=await self.episode(store=store);a=await self.prefix(ep)
                with patch.object(providers,"generate",new=AsyncMock(return_value=providers.Generation(spoken("La mochila no entra debajo de la silla."),"fixture"))),patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"accepted"})):
                    b=await ep.step()
                restored=Episode.restore(ep.checkpoint(),store=store)
                self.assertTrue(restored.floor_return_due())
                comment=restored.add_comment(CommentRequest(name="Amigo",text="Una pregunta del chat"))
                expected=restored.plan.draft.segments[1].lines[1]
                with patch.object(providers,"generate",new=AsyncMock(return_value=providers.Generation(spoken("Una réplica no aceptada."),"fixture"))) as gen,patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"rejected"})):
                    d=await restored._build(force_script=force)
                self.assertEqual(gen.await_count,0 if force else 1)
                self.assertEqual(d.turn.speaker,expected.speaker)
                self.assertEqual(d.turn.dialogue.text,expected.text)
                self.assertEqual(d.turn.script.fallback_line_index,2)
                self.assertEqual(d.turn.script.floor_role,"return")
                restored._publish(d,False)
                self.assertFalse(restored.floor_return_due())
                self.assertEqual(comment.status,"pending")
                self.assertEqual(restored.turns_in_beat,3)

    async def test_buffer_projection_pair_survives_chat_boundary_and_reindex(self):
        ep=await self.episode();await self.prefix(ep)
        queue=ProgramBuffer(ep)
        with patch.object(providers,"generate",new=AsyncMock(return_value=providers.Generation(spoken("Otra observación propia."),"fixture"))),patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"accepted"})):
            d=await queue.project(forecast=True)._build()
            queue.main.append((queue.keys_remaining()[0],d))
            p=queue.project(forecast=True)
            self.assertTrue(p.floor_return_due())
            self.assertEqual(len(p.published_history),len(ep.turns))
            rebound=await p._build(force_script=True)
            queue.main.append((queue.keys_remaining()[1],rebound))
        b=await queue.consume()
        self.assertEqual(b.script.floor_role,"hold")
        self.assertFalse(queue.boundary())
        c=await queue.consume()
        self.assertEqual(c.script.floor_role,"return")
        self.assertEqual(c.speaker,"perlita")
        self.assertFalse(ep.floor_return_due())
        queue.close()

    async def test_single_exchange_next_to_point_never_offers_hold(self):
        ep=await self.episode(paired=False)
        a=await self.prefix(ep)
        self.assertIsNone(a.dialogue.floor_after)
        a.dialogue.floor_after="hold"  # stale/manual flag cannot bypass slot guard
        with patch.object(providers,"generate",new=AsyncMock(return_value=providers.Generation(spoken("Otra voz escucha la historia."),"fixture"))),patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"accepted"})):
            b=await ep.step()
        self.assertNotEqual(a.speaker,b.speaker)
        self.assertFalse(b.script.floor_reassigned)

    async def test_raw_wire_full_episode_callbacks_no_additional_provider_requests(self):
        ep=await self.episode(paired=False)
        # 3 planned body blocks. Author an early joke at turn 1, then very
        # different subjects until a relevant exchange in body 3.
        texts=[
            "La mochila gigante necesita matrícula propia.","Prometo no llenarla demasiado.",
            "El desayuno estaba listo.","El jardín tenía flores azules.",
            "La ventana daba a un patio.","El paseo empieza temprano.",
            "Las piedras estaban mojadas.","El sendero pasa junto al río.",
            "Encontramos un puente de madera.","Nos sentamos en una banca.",
            "Había un cuaderno sobre la mesa.","El agua estaba fría.",
            "La mochila gigante pesa más de lo esperado.","¿También toca pagarle estacionamiento?",
            "Esta vez dejamos el cuaderno en casa.","Nos llevamos solamente las botellas.",
            "Recordaremos el paseo.","Gracias por acompañarnos."
        ]
        # Only the final exchange should be a callback opportunity. Keep
        # earlier exchange agendas on unrelated topics.
        ep.plan.draft.segments[1].lines[1].agenda="Comentar las flores del jardín."
        ep.plan.draft.segments[2].lines[1].agenda="Comentar las piedras del paseo."
        ep.plan.draft.segments[3].lines[1].agenda="Comentar el tamaño de la mochila."
        payloads=[];reviews=[]
        async def post(service,url,key,body,timeout):
            if service=="Novita":
                c=json.loads(body["messages"][1]["content"]);payloads.append(c)
                i=len(ep.turns);fields={}
                if i==0:fields={"emotion":"amused","tone":"playful"}
                if c.get("spark",{}).get("kind")=="callback":
                    fields.update(spark_used=True,emotion="amused",actual_intent="humor")
                return wire(texts[i],**fields)
            self.assertEqual(service,"JEV")
            reviews.append(body)
            answers={"adaptation":{"choice":"accepted"}}
            if "spark_usage" in body["questions"]:
                answers["spark_usage"]={"choice":"used" if body["state"]["proposal"]["spark_used"] else "not_used"}
            return {"answers":answers}
        with patch.object(providers,"post",side_effect=post) as mocked:
            while not ep.complete:await ep.step()
        self.assertEqual(len(ep.turns),16)
        self.assertEqual(mocked.await_count,2*len(ep.turns))
        hits=[(i,c) for i,c in enumerate(payloads) if c.get("spark",{}).get("kind")=="callback"]
        self.assertEqual(len(hits),1)
        i,c=hits[0]
        self.assertEqual(c["spark"]["detail"]["text"],texts[0])
        self.assertEqual(len(c["previous_dialogue"]),6)
        self.assertNotIn(texts[0],[t["text"] for t in c["previous_dialogue"]])
        self.assertEqual(reviews[i]["state"]["spark"],c["spark"])
        self.assertEqual(ep.turns[i].script.spark_review,"used")
        self.assertEqual(ep.snapshot()["plan_progress"]["spark_callbacks"],1)
        self.assertEqual(ep.snapshot()["plan_progress"]["fallback_lines"],0)
        self.assertEqual(ep.snapshot()["plan_progress"]["spark_confirmed"],1)
        self.assertEqual(len([t for t in ep.turns if t.script.agenda_kind=="point"]),13)

    async def test_optional_decline_reviewer_not_used_is_not_fallback(self):
        c=dict(organic_turn=True, agenda_kind="exchange",source_kind="topic",genre="casual",phase="body",
               speaker="perlita",intention="interpret",previous_dialogue=[],character_profiles={},
               spark={"kind":"imagine","direction":"Opcional"})
        with patch.object(providers,"post",new=AsyncMock(return_value={"answers":{"adaptation":{"choice":"accepted"},"spark_usage":{"choice":"not_used"}}})) as post:
            r=await providers.review_autonomous("Comentar la mochila.",spoken("Es bastante pesada."),c)
        self.assertEqual(r["adaptation_review"],"accepted");self.assertEqual(r["spark_review"],"not_used")
        self.assertEqual(post.await_count,1)
