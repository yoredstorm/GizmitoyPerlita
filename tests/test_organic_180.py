"""A live agenda keeps facts but does not prescribe each spoken sentence."""
import json
import unittest
from unittest.mock import AsyncMock, patch

from app import dialogue_wire, editorial_wire, organic, oral, planner, providers
from app.director import Episode
from app.models import EpisodeRequest
from app.profiles import default_profiles, voice_plan

POINT="El personaje oyó un golpe detrás de la puerta; la causa todavía se desconoce."
BACKUP="Me preocupa ese golpe que se escuchó detrás de la puerta, no sabemos qué lo causó."
REPLY="Escuchar la reacción al golpe; ninguna pista nueva."
REPLY_BACKUP="Sí, creo que todavía no hay forma de saberlo."
FUTURE="PISTA_FUTURA_180"


def wire(text,**kwargs):
    return {"model":"mock","choices":[{"finish_reason":"stop","message":{"content":json.dumps({"text":text,**kwargs},ensure_ascii=False)}}]}

def spoken(text,**fields):
    return dialogue_wire.decode(wire(text,**fields),"gizmito",{"genre":"casual"})


class Organic180(unittest.IsolatedAsyncioTestCase):
    async def episode(self):
        req=EpisodeRequest(title="La puerta",guide="Un golpe detrás de una puerta. Nadie identificó su causa.",source_mode="podcast",
                           source_kind="story",podcast_execution="organic",podcast_rhythm="dynamic",genre="horror",dynamic_enabled=True)
        plan=await planner.create_plan(req,default_profiles())
        for seg in plan.draft.segments:
            for line in seg.lines:line.agenda="Presentar o terminar el tema sin revelar acontecimientos."
        body=plan.draft.segments[1]
        body.lines[0].agenda=POINT;body.lines[0].text=BACKUP
        body.lines[1].agenda_kind="exchange";body.lines[1].agenda=REPLY;body.lines[1].text=REPLY_BACKUP
        body.lines[2].agenda=FUTURE;body.lines[2].text=FUTURE+" respaldo"
        body.lines[3].agenda="Cerrar el punto sin inventar acontecimientos."
        plan.approved=True
        return Episode(req.model_copy(update={"mode":"live"}),plan=plan)

    async def test_free_turn_has_agenda_not_backup_and_reviewed_microreply(self):
        ep=await self.episode()
        contexts=[];reviewed=[]
        async def generate(who,c):
            contexts.append(c)
            if c["phase"]=="opening":
                text="Veníamos hablando de una puerta." if who=="gizmito" else "A ver qué pasó."
                return providers.Generation(spoken(text),"mock")
            self.assertTrue(c["organic_turn"])
            if c["agenda_kind"]=="point":
                self.assertEqual(c["punto_aprobado"],POINT)
                return providers.Generation(spoken("Oyeron un golpe detrás de la puerta. Y no vieron de dónde vino.",tone="tense",emotion="worried"),"mock",actual_intent="interpret")
            return providers.Generation(spoken("¿Y si fue el viento?",tone="curious",emotion="curious",pause_after_ms=1000),"mock",actual_intent="question")
        async def review(anchor,dialogue,c):
            reviewed.append((anchor,c["intention"],dialogue.text))
            return {"adaptation_review":"accepted","character_fit":"fit"}
        with patch.object(providers,"generate",side_effect=generate),patch.object(providers,"review_autonomous",side_effect=review),patch.object(providers,"decide",new=AsyncMock(side_effect=AssertionError("No additional JEV decision"))):
            while ep.cursor==0:await ep.step()
            a=await ep.step();b=await ep.step()
        self.assertEqual(a.script.delivery,"autonomous");self.assertEqual(a.script.agenda_kind,"point")
        self.assertEqual(b.script.agenda_kind,"exchange")
        self.assertEqual(b.dialogue.text,"¿Y si fue el viento?")
        self.assertEqual(b.decision.intent,"question")
        self.assertLessEqual(b.oral_delivery.pause_ms,300)
        self.assertEqual(a.dialogue_provider,"novita");self.assertEqual(b.dialogue_provider,"novita")
        self.assertEqual(ep.turns_in_beat,2)
        self.assertEqual(reviewed[-2][0],POINT);self.assertEqual(reviewed[-1][0],REPLY)
        self.assertEqual(reviewed[-1][1],"question")
        self.assertNotIn(BACKUP,str(contexts[-2]))
        self.assertNotIn(REPLY_BACKUP,str(contexts[-1]))
        self.assertTrue(all(FUTURE not in str(c) for c in contexts))
        self.assertIsNone(a.interaction) # optional listening opportunity was declined

    async def test_rejected_and_low_reserve_turns_preserve_approved_words(self):
        ep=await self.episode()
        with patch.object(providers,"generate",new=AsyncMock(return_value=providers.Generation(spoken("Un hecho inventado."),"mock"))),patch.object(providers,"review_autonomous",new=AsyncMock(return_value={"adaptation_review":"rejected"})):
            while ep.cursor==0:await ep.step()
            t=await ep.step()
        self.assertEqual(t.dialogue.text,BACKUP)
        self.assertEqual(t.script.delivery,"fallback")
        self.assertEqual(t.behavior_report["word_source"],"fallback")
        with patch.object(providers,"generate",new=AsyncMock(side_effect=AssertionError("No call during low reserve"))):
            d=await ep._build(force_script=True)
        self.assertEqual(d.turn.dialogue.text,REPLY_BACKUP)
        self.assertEqual(d.turn.script.delivery,"fallback")
        self.assertEqual(ep.turns_in_beat,1)

    async def test_writer_allows_short_reply_and_does_not_require_a_cue(self):
        ctx={"organic_turn":True,"autonomous_turn":True,"source_kind":"story","genre":"horror","action":"banter",
             "phase":"body","speaker":"perlita","listener":"gizmito","punto_aprobado":REPLY,"agenda_kind":"exchange",
             "guide":FUTURE,"current_section":FUTURE,"intention":"interpret","intent_options":["interpret","acknowledge"],
             "previous_dialogue":[{"speaker":"gizmito","action":"narrate","text":"Oyeron un golpe."}],
             "oral_direction":{"kind":"exchange"},"listener_opportunity":{"strong":True},"interaction_kind":"reaction"}
        with patch.object(providers,"post",new=AsyncMock(return_value=wire("¿En serio?",actual_intent="acknowledge"))) as post:
            generated=await providers.generate("perlita",ctx)
        self.assertEqual(post.await_count,1)
        self.assertEqual(generated.dialogue.text,"¿En serio?")
        self.assertEqual(generated.actual_intent,"acknowledge")
        messages=post.call_args.args[3]["messages"]
        self.assertNotIn(FUTURE,messages[1]["content"])
        self.assertIn("agenda_kind",messages[1]["content"])
        self.assertIn("puedes",messages[0]["content"])

    async def test_generated_intention_must_be_available(self):
        ctx={"organic_turn":True,"genre":"casual","intent_options":["interpret"],"intention":"interpret"}
        with patch.object(providers,"post",new=AsyncMock(return_value=wire("Me inclino por la segunda opción.",actual_intent="conclude"))):
            g=await providers.generate("perlita",ctx)
        self.assertIsNone(g.actual_intent)

    async def test_mechanical_reaction_uses_existing_repair_budget(self):
        ctx={"organic_turn":True,"genre":"casual","intent_options":["interpret"],"intention":"interpret","oral_direction":{"kind":"exchange"}}
        with patch.object(providers,"post",new=AsyncMock(side_effect=[wire("Qué interesante."),wire("No me convence esa parte.")])) as post:
            g=await providers.generate("perlita",ctx)
        self.assertEqual(g.attempts,2);self.assertEqual(post.await_count,2)
        self.assertEqual(g.dialogue.text,"No me convence esa parte.")

    async def test_organic_review_checks_agenda_not_prose_in_one_request(self):
        c={"organic_turn":True,"agenda_kind":"exchange","speaker":"perlita","intention":"acknowledge",
           "intent_options":["interpret","acknowledge"],"source_kind":"story","genre":"horror","phase":"body",
           "previous_dialogue":[{"speaker":"gizmito","text":"Oyeron un golpe."}],"character_profiles":{}}
        with patch.object(providers,"post",new=AsyncMock(return_value={"answers":{"adaptation":{"choice":"accepted"}}})) as post:
            r=await providers.review_autonomous(REPLY,spoken("¿Tan cerca?"),c)
        self.assertEqual(r["adaptation_review"],"accepted");self.assertEqual(post.await_count,1)
        payload=post.call_args.args[3]
        self.assertEqual(payload["state"]["approved_point"],REPLY)
        self.assertEqual(payload["state"]["agenda_kind"],"exchange")
        self.assertIn("una a cinco palabras",payload["questions"]["adaptation"]["instructions"])

    async def test_planner_requires_agenda_for_new_live_mode(self):
        ep=await self.episode();plan=ep.plan
        line=plan.draft.segments[1].lines[0]
        line.agenda=""
        with self.assertRaises(planner.DraftQualityError):planner.validate_draft(plan.draft,ep.request,plan.source_blocks)
        line.agenda=POINT
        decoded=editorial_wire.decode_line({"text":BACKUP,"agenda":POINT,"agenda_kind":"point"},"gizmito",2,"horror")
        self.assertEqual(decoded.agenda,POINT)
        # Old data keeps the strict conservative point behavior.
        old=editorial_wire.decode_line(BACKUP,"gizmito",2,"horror")
        self.assertEqual(organic.point(old),BACKUP);self.assertEqual(organic.kind(old),"point")

    async def test_planning_wire_supplies_agenda_and_retries_missing_data(self):
        req=EpisodeRequest(title="La puerta",guide="Un golpe detrás de la puerta.",source_kind="story",
                           source_mode="podcast",podcast_execution="organic",mode="live")
        lines=[
            [("Hoy les traemos una historia de una puerta.", "Presentar el tema de la puerta."),
             ("A ver si esta vez termino de escucharla.", "Mostrar disposición a escuchar.")],
            [(BACKUP,POINT),("¿Y de dónde habrá venido?",REPLY)],
            [("Nos quedamos con esa duda.", "Cerrar sin inventar una respuesta."),
             ("Gracias por quedarse a escuchar.", "Despedir al público.")],
        ]
        segments=[{"title":"Prueba","objective":"Conversación","exchanges":[{"lead":{"text":a[0],"agenda":a[1],"agenda_kind":"point"},"cohost":{"text":b[0],"agenda":b[1],"agenda_kind":"exchange" if i==1 else "point"}}]} for i,(a,b) in enumerate(lines)]
        payload={"summary":"Historia sobre la puerta.","segments":segments}
        invalid=json.loads(json.dumps(payload));del invalid["segments"][1]["exchanges"][0]["lead"]["agenda"]
        def response(p):return {"model":"mock","choices":[{"finish_reason":"stop","message":{"content":json.dumps(p,ensure_ascii=False)}}]}
        with patch.object(providers,"post",new=AsyncMock(side_effect=[response(invalid),response(payload)])) as post:
            draft,_,_,_=await providers.generate_podcast_plan(req,planner.source_blocks(req),default_profiles())
        self.assertEqual(post.await_count,2)
        self.assertIn("ESTUDIO LIBRE",post.call_args_list[0].args[3]["messages"][0]["content"])
        self.assertEqual(draft.segments[1].lines[0].agenda,POINT)
        self.assertEqual(draft.segments[1].lines[1].agenda_kind,"exchange")
        with patch.object(providers,"post",new=AsyncMock(return_value={"answers":{"grounding":{"choice":"grounded"},"naturalness":{"choice":"natural"}}})) as review:
            result=await providers.review_editorial(req,planner.source_blocks(req),draft)
        verdict,*_=result;self.assertEqual(verdict,"grounded")
        self.assertEqual(review.call_args.args[3]["state"]["script"]["segments"][1]["lines"][0]["agenda"],POINT)

    def test_voice_model_continuity_and_cadence(self):
        profile=default_profiles()["perlita"]
        a=spoken("Sí.",tone="warm",emotion="neutral",pause_after_ms=1000)
        b=spoken("Ahora que lo dices, no sé si deberíamos seguir por el camino desconocido.",tone="curious",emotion="curious")
        with patch("app.profiles.ELEVENLABS_EXPRESSIVE_MODEL","eleven_v3"):
            v1=voice_plan(profile,a.voice,a.performance,"casual",True,True,continuous=True)
            v2=voice_plan(profile,b.voice,b.performance,"casual",True,True,continuous=True)
        self.assertEqual(v1.model_id,v2.model_id);self.assertEqual(v1.model_id,"eleven_v3")
        self.assertIsNone(v1.delivery_tag);self.assertIsNone(v2.delivery_tag)
        short=oral.delivery(a,profile,action="banter",genre="casual",intent="acknowledge",organic_mode=True)
        self.assertLessEqual(short["pause_ms"],230)
        self.assertIn("realmente pronunciada",short["reason"])
        self.assertFalse(organic.mechanical_findings("Sí.",["Sí.","Sí."]))
