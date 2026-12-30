"""Integrated autonomous studio regression. Provider responses are fixtures."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from app import planner, providers, studio, organic
from app.director import Episode
from app.live_buffer import ProgramBuffer
from app.models import EpisodeRequest, CommentRequest, Decision
from app.profiles import default_profiles
from app.storage import Store
from test_organic_180 import spoken, wire

class Studio1160(unittest.IsolatedAsyncioTestCase):
    async def episode(self,store=None,tracked=False):
        req=EpisodeRequest(title="La gotera y el colador",guide="La gotera cayó desde un lugar desconocido. Nadie descubrió la causa.",source_mode="podcast",source_kind="story",podcast_execution="organic",podcast_rhythm="extended",autonomous_studio=True,track_playback=tracked,audio_enabled=tracked)
        plan=await planner.create_plan(req,default_profiles())
        plan.approved=True
        body=plan.draft.segments[1]
        for i,line in enumerate(body.lines):
            line.agenda_kind="exchange" if i%2 else "point"
            line.agenda="Explorar el significado del colador." if i%2 else "Todavía no se conoce la causa de la gotera."
        plan.draft.segments[-1].lines[-1].agenda="FUTURO_PRIVADO_1160"
        ep=Episode(req.model_copy(update={"mode":"live"}),store=store,plan=plan)
        if store:store.save_episode(ep)
        return ep

    async def open(self,ep):
        while ep.cursor==0:
            ep._publish(await ep._build(force_script=True),False)

    async def test_shared_packet_writer_reviewer_and_sound_is_identical(self):
        ep=await self.episode()
        await self.open(ep)
        state=studio.snapshot(ep,{"phase":"body","agenda_kind":"exchange","punto_aprobado":"El colador","character_profiles":{}},default_profiles())
        ctx={"studio_context":state,"organic_turn":True,"autonomous_turn":True,"phase":"body","agenda_kind":"exchange","speaker":"perlita","listener":"gizmito","punto_aprobado":"El colador","intention":"interpret","intent_options":["interpret"],"source_kind":"story","genre":"casual","action":"banter","previous_dialogue":[],"character_profiles":{},"sound_enabled":True}
        data=wire("Un colador sería un paraguas bastante absurdo.",actual_intent="interpret",studio_route="follow_thread",sound_design=[])
        jev={"answers":{"adaptation":{"choice":"accepted"},"studio_route":{"choice":"fit"}}}
        with patch.object(providers,"post",new=AsyncMock(side_effect=[data,jev,wire("no importa",sound_design=[])])) as post:
            gen=await providers.generate("perlita",ctx)
            self.assertEqual(gen.studio_route,"follow_thread")
            await providers.review_autonomous("El colador",gen.dialogue,{**ctx,"studio_route":gen.studio_route})
            await providers.direct_sound(gen.dialogue.text,ctx)
        writer=json.loads(post.await_args_list[0].args[3]["messages"][1]["content"])["studio_context"]
        reviewer=post.await_args_list[1].args[3]["state"]["studio_context"]
        sound=json.loads(post.await_args_list[2].args[3]["messages"][1]["content"])["studio_context"]
        self.assertEqual(writer,reviewer);self.assertEqual(writer,sound)
        self.assertNotIn("FUTURO_PRIVADO_1160",json.dumps(writer))
        self.assertIn("follow_thread",writer["route_options"])

    async def test_projection_is_not_confirmed_and_older_quote_is_retrievable(self):
        ep=await self.episode(tracked=True)
        await self.open(ep)
        repeated=ep.turns[0].model_copy(deep=True)
        repeated.dialogue.text="El colador era un paraguas absurdo."
        repeated.index=1;repeated.airing_completed_at="ended";repeated.media_id="real-1"
        ep.turns=[repeated]
        for i in range(2,13):
            t=repeated.model_copy(deep=True);t.index=i;t.dialogue.text=f"Detalle secundario {i}.";t.media_id=f"real-{i}";ep.turns.append(t)
        ep.published_history=ep.turns[:10]
        ep.turns[11].dialogue.text="SECRETO_PREVISTO"
        packet=studio.snapshot(ep,{"phase":"body","agenda_kind":"exchange","punto_aprobado":"colador paraguas"},default_profiles())
        self.assertTrue(any(x["turn"]==1 and x["basis"]=="confirmed" for x in packet["retrieved"]))
        self.assertEqual(packet["recent"][-1]["basis"],"forecast")
        self.assertNotIn("SECRETO_PREVISTO",json.dumps(packet["retrieved"]))
        self.assertNotIn("FUTURO_PRIVADO_1160",json.dumps(packet))

    async def test_jev_only_expands_moderated_comment(self):
        ctx={"studio_expand_allowed":True,"interaction_options":["none"]}
        comment=object()
        for verdict,expected in [("respond",4),("reject",2),("skip",2)]:
            raw={"answers":{"style":{"choice":"banter"},"comment":{"choice":verdict},"studio_chat_depth":{"choice":"explore"}}}
            with patch.object(providers,"post",new=AsyncMock(return_value=raw)):
                dec=await providers.decide(ctx,comment)
            self.assertEqual(dec.studio_chat_depth,expected)

    async def test_buffer_four_turn_branch_restart_and_replan(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp))
            ep=await self.episode(store);await self.open(ep)
            # Reserve six untouched editorial positions before the audience arrives.
            b=ProgramBuffer(ep);ep.program_buffer=b
            for _ in range(6):
                p=b.project(forecast=True);d=await p._build(force_script=True)
                key=b.keys_remaining(p)[0];b.main.append((key,d));b.save([(key,d)])
            cursor=(ep.cursor,ep.turns_in_beat)
            c=ep.add_comment(CommentRequest(name="Ana",text="¿Y si el colador fuese un paraguas para esa gotera?"))
            async def decide(ctx,comment):
                self.assertTrue(ctx["studio_context"])
                return Decision(provider="jev",action="banter",reason="teoría pertinente",comment_verdict="respond",studio_chat_depth=4)
            responses=["Podría servir si el agua cae muy despacio.","Solo que el colador tiene agujeros: yo preferiría un balde.","¿Y si lo cubrimos? Como hipótesis, no sabemos qué pasó.","La teoría es divertida, pero por ahora la causa sigue sin conocerse."]
            async def gen(who,ctx):
                self.assertEqual(ctx["studio_chat"]["total"],4)
                return providers.Generation(spoken(responses[ctx["studio_chat"]["position"]-1]),"mock")
            with patch.object(providers,"decide",side_effect=decide),patch.object(providers,"generate",side_effect=gen),patch.object(providers,"review_studio_chat",new=AsyncMock(return_value=True)):
                await b._prepare_chat()
            self.assertEqual(len(b.chat),4);self.assertEqual(len(ep.turns),2)
            self.assertEqual(ep.comments[0].status,"pending")
            self.assertEqual((await b.consume()).action,"answer_comment")
            self.assertEqual((await b.consume()).action,"comment_followup")
            self.assertEqual(ep.active_comment_id,c.id)
            self.assertEqual(ep.comments[0].status,"pending")
            checkpoint=ep.checkpoint()
            restored=Episode.restore(checkpoint,store)
            rb=restored.program_buffer
            self.assertEqual(len(rb.chat),2)
            third=await rb.consume();fourth=await rb.consume()
            self.assertEqual(third.dialogue.text,responses[2]);self.assertEqual(fourth.dialogue.text,responses[3])
            self.assertEqual(restored.comments[0].status,"answered")
            self.assertEqual((restored.cursor,restored.turns_in_beat),cursor)
            self.assertEqual(studio.epoch(restored.turns),c.id)
            rb.prune()
            self.assertLessEqual(len(rb.main),2)
            packet=studio.snapshot(restored,{"phase":"body","agenda_kind":"exchange","punto_aprobado":"colador"},default_profiles())
            self.assertIn("explore_audience",packet["route_options"])
            self.assertEqual(len(packet["audience_exchange"]),4)
            self.assertNotIn(c.text,json.dumps(packet))
            self.assertEqual(restored.snapshot()["studio_progress"]["branches"],1)

    async def test_route_and_sound_veto_do_not_claim_unreviewed_success(self):
        ep=await self.episode();await self.open(ep)
        seen=[]
        async def gen(who,ctx):
            seen.append(ctx)
            return providers.Generation(spoken("La gotera sigue siendo un misterio."),"mock",studio_route="follow_thread")
        async def review(anchor,dialogue,ctx):
            self.assertEqual(seen[-1]["studio_context"],ctx["studio_context"])
            return {"adaptation_review":"accepted","studio_route_review":"weak","studio_sound_review":"omit"}
        with patch.object(providers,"generate",side_effect=gen),patch.object(providers,"review_autonomous",side_effect=review):
            t=await ep.step()
        self.assertIsNone(t.script.studio_route)
        self.assertEqual(t.script.studio_sound_review,"omit")
        self.assertEqual(t.dialogue.sound_design,[])
        self.assertTrue(t.studio_context_id)

    async def test_complete_automatic_review_fail_closed(self):
        from app import main
        from fastapi.testclient import TestClient
        ep=await self.episode();req=ep.request.model_copy(update={"mode":"demo"})
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp))
            plan=ep.plan.model_copy(update={"approved":False,"review":"demo"})
            with patch.object(main,"get_store",return_value=store),patch.object(planner,"create_plan",new=AsyncMock(return_value=plan)):
                res=TestClient(main.app).post("/api/episodes",json=req.model_dump())
            self.assertEqual(res.status_code,201,res.text)
            self.assertTrue(res.json()["plan"]["approved_by_studio"])
            for bad in ("needs_revision","unavailable"):
                plan=ep.plan.model_copy(update={"approved":False,"review":bad})
                with patch.object(main,"get_store",return_value=store),patch.object(planner,"create_plan",new=AsyncMock(return_value=plan)):
                    res=TestClient(main.app).post("/api/episodes",json=req.model_dump())
                self.assertFalse(res.json()["plan"]["approved"])

    async def test_rejected_chat_retries_bounded_and_never_publishes_raw(self):
        ep=await self.episode();await self.open(ep)
        b=ProgramBuffer(ep)
        c=ep.add_comment(CommentRequest(name="Ana",text="Una teoría que requiere revisar la fuente."))
        async def decide(ctx,comment):
            return Decision(provider="jev",action="banter",reason="mock",comment_verdict="respond",studio_chat_depth=4)
        with patch.object(providers,"decide",side_effect=decide),patch.object(providers,"generate",new=AsyncMock(return_value=providers.Generation(spoken("Respuesta no validada."),"mock"))),patch.object(providers,"review_studio_chat",new=AsyncMock(return_value=False)):
            await b._prepare_chat();self.assertEqual(c.studio_attempts,1)
            await b._prepare_chat();self.assertEqual(c.studio_attempts,2)
        self.assertEqual(c.status,"skipped");self.assertFalse(b.chat)
        self.assertEqual(len(ep.turns),2)

    async def test_approved_point_cannot_take_a_detour_and_pending_question_blocks_route(self):
        ep=await self.episode();await self.open(ep)
        for fields in [{"agenda_kind":"point"},{"agenda_kind":"exchange","narrative_state":{"pending_question":{"text":"¿Qué pasó?"}}},{"agenda_kind":"exchange","behavior_contract":{"opportunities":{"sensitive":True}}}]:
            ctx={"phase":"body","punto_aprobado":"colador",**fields}
            state=studio.snapshot(ep,ctx,default_profiles())
            self.assertEqual(state["route_options"],["advance"])
            self.assertEqual(studio.route("explore_audience",state),"advance")

    async def test_all_mandatory_points_finish_during_provider_outage(self):
        ep=await self.episode()
        with patch.object(providers,"generate",new=AsyncMock(side_effect=providers.ProviderError("simulated outage"))):
            while not ep.complete:
                await ep.step()
        self.assertEqual(len(ep.turns),sum(len(x.lines) for x in ep.plan.draft.segments))
        self.assertTrue(all(t.script.delivery=="fallback" for t in ep.turns))
        self.assertTrue(ep.snapshot()["post_evaluation"] is not None)

    async def test_preproduction_global_repair_and_shared_brief(self):
        from test_editorial_120 import draft_for, novita, jev
        req=EpisodeRequest(title="Los juguetes de Perlita",mode="live",source_mode="podcast",source_kind="topic",podcast_execution="organic",autonomous_studio=True,genre="casual")
        draft=draft_for(req)
        for s in draft.segments:
            for line in s.lines:
                line.agenda="Explorar el valor de compartir juguetes con una perspectiva propia."
                line.agenda_kind="point"
        candidate=draft.model_copy(deep=True)
        candidate.segments[1].lines[1].text="Si lo guardas en tu caja, podemos jugar juntos con otra cosa."
        with patch.object(providers,"post",new=AsyncMock(side_effect=[novita(draft),jev(naturalness="disconnected"),novita(candidate),jev()])) as post:
            plan=await planner.create_plan(req,default_profiles())
        self.assertEqual(plan.review,"grounded")
        self.assertTrue(plan.repair_attempted and plan.repair_applied)
        self.assertEqual(post.await_count,4)
        for ni,ji in [(0,1),(2,3)]:
            writer=json.loads(post.await_args_list[ni].args[3]["messages"][1]["content"])["studio_preproduction"]
            reviewer=post.await_args_list[ji].args[3]["state"]["studio_preproduction"]
            self.assertEqual(writer,reviewer)
        self.assertEqual(plan.studio_preproduction,reviewer)
