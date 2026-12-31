"""Selective audience routing and contradictory listening review regressions."""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
from unittest.mock import AsyncMock,patch
from app import chat_director, moderation, planner, providers, studio, show, dialogue_wire
from app.director import Episode
from app.live_buffer import ProgramBuffer
from app.models import EpisodeRequest, CommentRequest, Decision
from app.profiles import default_profiles
from app.storage import Store
from test_organic_180 import wire
from test_producer_1280 import end_topic
from test_live_buffer import until

def request(**kw):
    base=dict(title="El paraguas",guide="El colador no es un paraguas y nadie conoce la causa de la gotera.",source_mode="podcast",
              source_kind="topic",podcast_execution="organic",podcast_rhythm="dynamic",autonomous_studio=True,
              audience_intelligence=True,continuous_show=True,audience_break_seconds=0,natural_turntaking=True)
    return EpisodeRequest(**{**base,**kw})

async def planned(r,store=None):
    plan=await planner.create_plan(r.model_copy(update={"mode":"demo"}),default_profiles());plan.approved=True
    e=Episode(r,store=store,plan=plan)
    if store:store.save_episode(e)
    return e

def comment(ep,text,name="Ana",cat="question"):
    c=ep.add_comment(CommentRequest(name=name,text=text))
    moderation.apply(c,"approve",cat,.99,"jev" if ep.request.mode=="live" else "demo")
    if ep.store:ep.store.save_episode(ep)
    return c

class Chat1292(unittest.IsolatedAsyncioTestCase):
    def test_explicit_address_and_mentions(self):
        pairs={"Quiero que Gizmo conteste esta pregunta":"gizmito","Perla, ¿qué opinas?":"perlita",
               "Gizmito, quiero que Perlita responda":"perlita","Gizmo por favor responde":"gizmito",
               "Gizmito y Perlita, ¿qué opinan?":"both","Quiero que ambos contesten":"both",
               "¿Qué juguete sería bueno para Gizmito?":None,"Me gusta cómo Perlita cuenta historias":None}
        for text,host in pairs.items():self.assertEqual(chat_director.addressed_to(text),host,text)

    async def test_real_jev_adapter_selects_one_host_and_respects_explicit(self):
        e=await planned(request(mode="live"));e.topic_done=True;e.cursor=len(e.beats)
        c=comment(e,"¿Qué pasó con el agua?")
        raw={"model":"jev-fixture","answers":{"reply_route":{"choice":"perlita_1","confidence":.93}}}
        with patch.object(providers,"post",AsyncMock(return_value=raw)) as call:
            d=await e.approved_chat(c,default_profiles())
        self.assertEqual((d.provider,d.chat_speaker,d.studio_chat_depth),("jev","perlita",1))
        self.assertEqual(call.await_count,1)
        state=call.await_args.args[3]["state"];self.assertEqual(state["approved_comment"]["text"],c.text)
        self.assertIn("hosts",state)
        directed=comment(e,"Quiero que Gizmo conteste")
        with patch.object(providers,"post",AsyncMock(return_value=raw)) as call:
            d=await e.approved_chat(directed,default_profiles())
        self.assertEqual((d.chat_speaker,d.studio_chat_depth,d.provider),("gizmito",1,"policy"))
        self.assertEqual(set(call.await_args.args[3]["questions"]["reply_route"]["criteria"]),{"gizmito_1","defer"})

    async def test_factual_long_question_does_not_force_branch_and_failure_falls_back(self):
        e=await planned(request(mode="live",source_kind="factual"));e.topic_done=True;e.cursor=len(e.beats)
        c=comment(e,"¿Podrías explicar esto con cifras, y qué resultados concretos podemos confirmar sin extrapolar conclusiones fuera de los datos disponibles?")
        with patch.object(providers,"post",AsyncMock(return_value={"answers":{"reply_route":{"choice":"perlita_4","confidence":.99}}})) as call:
            d=await e.approved_chat(c,default_profiles())
        choices=call.await_args.args[3]["questions"]["reply_route"]["criteria"]
        self.assertEqual(set(choices),{"gizmito_1","perlita_1"})
        self.assertEqual((d.provider,d.studio_chat_depth),("policy",1))
        with patch.object(providers,"route_audience",AsyncMock(side_effect=providers.ProviderError("offline"))):
            d=await e.approved_chat(c,default_profiles())
        self.assertEqual(d.studio_chat_depth,1)

    async def test_single_answer_completes_cursor_and_epoch_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            st=Store(Path(tmp));e=await planned(request(prefetch_enabled=False),st)
            await e.step();await e.step()
            c=comment(e,"Perlita, ¿qué opinas?")
            cursor=(e.cursor,e.turns_in_beat)
            t=await e.step()
            self.assertEqual((t.action,t.speaker,t.decision.studio_chat_depth),("answer_comment","perlita",1))
            self.assertEqual(c.status,"answered");self.assertIsNone(e.active_comment_id)
            self.assertEqual((e.cursor,e.turns_in_beat),cursor)
            self.assertNotIn("le doy el turno",t.dialogue.text)
            e=Episode.restore(st.get_episode(e.id),st)
            self.assertEqual(studio.epoch(e.turns),c.id)
            packet=studio.snapshot(e,{"phase":"body","agenda_kind":"exchange","punto_aprobado":"colador"},default_profiles())
            self.assertEqual(len(packet["audience_exchange"]),1)
            self.assertIn("explore_audience",packet["route_options"])
            nxt=await e.step();self.assertNotEqual(nxt.comment_id,c.id)
            self.assertEqual(len(st.publication_journal(e.id)),len(e.turns))

    async def test_optional_both_and_cooldown(self):
        e=await planned(request(prefetch_enabled=False));await end_topic(e)
        c=comment(e,"Para ambos, ¿qué opinan?")
        first=await e.step();self.assertEqual(first.decision.studio_chat_depth,2)
        self.assertEqual(c.status,"pending");self.assertEqual(e.active_comment_id,c.id)
        second=await e.step();self.assertNotEqual(first.speaker,second.speaker);self.assertEqual(c.status,"answered")
        c2=comment(e,"Otra pregunta para conversar con ustedes")
        self.assertEqual(set(chat_director.options(e,c2,None)),{"gizmito_1","perlita_1"})
        third=await e.step();self.assertEqual(third.decision.studio_chat_depth,1)
        self.assertEqual(c2.status,"answered")

    async def test_jev_short_single_or_complex_four_not_length_rule(self):
        e=await planned(request(mode="live"));e.topic_done=True;e.cursor=len(e.beats)
        c=comment(e,"¿Y si el colador sirviera de paraguas?")
        self.assertIn("perlita_4",chat_director.options(e,c,None))
        with patch.object(providers,"route_audience",AsyncMock(return_value=("perlita_4","jev",.97))):
            d=await e.approved_chat(c,default_profiles())
        self.assertEqual((d.chat_speaker,d.studio_chat_depth),("perlita",4))
        # Same comment, different editorial decision, no coercion by length.
        with patch.object(providers,"route_audience",AsyncMock(return_value=("gizmito_1","jev",.97))):
            d=await e.approved_chat(c,default_profiles())
        self.assertEqual(d.studio_chat_depth,1)
        bad=comment(e,"Muérete","Beto",cat="hate")
        with patch.object(providers,"route_audience",AsyncMock()) as router:
            with self.assertRaises(ValueError):await e.approved_chat(bad,default_profiles())
            router.assert_not_called()

    async def test_buffered_live_route_once_both_and_single_replan(self):
        with tempfile.TemporaryDirectory() as tmp:
            st=Store(Path(tmp));e=await planned(request(mode="live"),st)
            # Keep these opening positions reviewed and deterministic; no network.
            while e.cursor==0:e._publish(await e._build(force_script=True),False)
            b=ProgramBuffer(e);e.program_buffer=b
            try:
                for _ in range(6):
                    p=b.project(forecast=True);keys=b.keys_remaining(p)
                    if not keys:break
                    d=await p._build(force_script=True);b.main.append((keys[0],d));b.save([(keys[0],d)])
                c=comment(e,"¿Y si lo usamos para recoger el agua?")
                cursor=(e.cursor,e.turns_in_beat)
                async def speak(who,ctx):
                    self.assertEqual((who,ctx["studio_chat"]["total"]),("perlita",1))
                    return providers.Generation(dialogue_wire.decode(wire("Podemos probar con una bandeja, sin adivinar de dónde viene el agua."),who,ctx),"mock")
                with patch.object(providers,"route_audience",AsyncMock(return_value=("perlita_1","jev",.96))) as route,patch.object(providers,"generate",side_effect=speak),patch.object(providers,"review_studio_chat",AsyncMock(return_value=True)):
                    await b._prepare_chat()
                    self.assertEqual(len(b.chat),1)
                    e=Episode.restore(st.get_episode(e.id),st);b.close();b=e.program_buffer
                    t=await b.consume()
                self.assertEqual(route.await_count,1)
                self.assertEqual((t.speaker,t.decision.studio_chat_depth),("perlita",1))
                self.assertIsNone(e.active_comment_id)
                self.assertEqual(next(x for x in e.comments if x.id==c.id).status,"answered")
                self.assertEqual((e.cursor,e.turns_in_beat),cursor)
                self.assertLessEqual(len(b.main),2)
                self.assertEqual(studio.epoch(e.turns),c.id)
            finally:b.close()

    async def test_selected_four_turn_branch_restores_selected_first_voice(self):
        with tempfile.TemporaryDirectory() as tmp:
            st=Store(Path(tmp));e=await planned(request(mode="live"),st)
            while not e.topic_done:e._publish(await e._build(force_script=True),False)
            b=ProgramBuffer(e);e.program_buffer=b
            c=comment(e,"¿Y si el colador sirviera de paraguas?")
            cursor=(e.cursor,e.turns_in_beat)
            responses=["La idea podría funcionar como comparación, no como paraguas real.","Yo prefiero una bandeja porque el colador tiene agujeros.","Es cierto, aunque podemos conservar la ocurrencia para otro chiste.","Nos quedamos con ambas perspectivas y sin inventar la causa."]
            async def speak(who,ctx):
                pos=ctx["studio_chat"]["position"]
                self.assertEqual(who,("perlita","gizmito")[int(pos)%2==0])
                return providers.Generation(dialogue_wire.decode(wire(responses[pos-1]),who,ctx),"mock")
            try:
                with patch.object(providers,"route_audience",AsyncMock(return_value=("perlita_4","jev",.96))) as route,patch.object(providers,"generate",side_effect=speak),patch.object(providers,"review_studio_chat",AsyncMock(return_value=True)):
                    await b._prepare_chat()
                    self.assertEqual(len(b.chat),4);a=await b.consume();self.assertEqual(a.speaker,"perlita")
                    e=Episode.restore(st.get_episode(e.id),st);b.close();b=e.program_buffer
                    self.assertEqual(len(b.chat),3)
                    voices=[a.speaker]+[(await b.consume()).speaker for _ in range(3)]
                self.assertEqual(route.await_count,1)
                self.assertEqual(voices,["perlita","gizmito","perlita","gizmito"])
                self.assertEqual(next(x for x in e.comments if x.id==c.id).status,"answered")
                self.assertEqual((e.cursor,e.turns_in_beat),cursor)
                self.assertEqual(studio.epoch(e.turns),c.id)
                self.assertGreater(show.final_idle_remaining(e),0)
            finally:b.close()

    async def test_contradictory_continuation_and_required_listening_rejected(self):
        c=dict(organic_turn=True,autonomous_turn=True,source_kind="topic",genre="casual",phase="body",action="banter",speaker="gizmito",
            intention="interpret",agenda_kind="exchange",previous_dialogue=[],character_profiles={},natural_turntaking=True,
            interaction_kind="interrupt",interaction_options=["interrupt"],listening_contract={"mode":"answer"})
        d=dialogue_wire.decode(wire("Hay una gotera. Necesitamos una bandeja.",listener_cue={"kind":"interrupt","after_text":"Hay una gotera.","text":"¿De dónde?"}),"gizmito",c)
        self.assertIsNotNone(d.listener_cue)
        for continuation,listen,expected in [("ignored","connected","rejected"),("responsive","weak","rejected"),("responsive","connected","accepted"),("uncertain","uncertain","accepted")]:
            with patch.object(providers,"post",AsyncMock(return_value={"answers":{"adaptation":{"choice":"accepted"},"listening_quality":{"choice":listen},"continuation_quality":{"choice":continuation}}})):
                r=await providers.review_autonomous("Explicar la gotera.",d,c)
                self.assertEqual(r["adaptation_review"],expected)
        # Weak optional connection on a point is still a measurement, not a
        # reason to delete an obligatory fact.
        with patch.object(providers,"post",AsyncMock(return_value={"answers":{"adaptation":{"choice":"accepted"},"listening_quality":{"choice":"weak"}}})):
            r=await providers.review_autonomous("Punto obligatorio",d,{**c,"agenda_kind":"point"})
            self.assertEqual(r["adaptation_review"],"accepted")
