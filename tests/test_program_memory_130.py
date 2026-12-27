"""Cross-episode RAG, published-only eligibility, continuity and feedback."""
import copy
import json
import os
import tempfile
import unittest
from unittest.mock import AsyncMock,patch

from app import planner, providers, conversation, program_memory
from app.director import Episode
from app.models import EpisodeRequest, EditorialPlan
from app.profiles import default_profiles, LEGACY_PERSONALITIES
from app.storage import Store,dumps
from test_editorial_120 import draft_for,novita,jev
from fastapi.testclient import TestClient
from app.main import app,episodes


def request(title="Paseo en moto",mode="live",**kwargs):
    return EpisodeRequest(title=title,mode=mode,source_kind="topic",source_mode="podcast",podcast_rhythm="dynamic",
                          cross_episode_memory=True,**kwargs)


async def emit(store,title="Paseo en moto",mode="live",topic="paseo"):
    req=request(title,mode)
    draft=planner.demo_draft(req,[])
    for i,seg in enumerate(draft.segments):
        for j,line in enumerate(seg.lines):
            if seg.phase=="body":
                line.text=f"En el {topic} hablamos del detalle {i}-{j}; {line.speaker} tiene una perspectiva diferente."
            else:line.text=f"Presentación o despedida {i}-{j} de {title}."
    draft.segments[1].lines[0].text=f"En el {topic} vimos muchos detalles curiosos, y me gustó acompañarte."
    draft.segments[1].lines[1].text=f"Prefiero decidir yo qué hacemos durante el {topic}, hermano."
    plan=EditorialPlan(draft=draft,review="grounded" if mode=="live" else "demo",provider="novita" if mode=="live" else "demo",approved=True)
    ep=Episode(req,store=store,plan=plan)
    store.save_episode(ep)
    # No providers: fixed dynamic script publishes exactly the approved text.
    while not ep.complete:await ep.step()
    return ep


class Memory130(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(self.tmp.name)

    async def test_real_emission_restart_relevance_mode_and_delete(self):
        old=await emit(self.store)
        other=await emit(self.store,"Los juguetes de Perlita",topic="juguete")
        demo=await emit(self.store,"Paseo de ensayo",mode="demo")
        store=Store(self.tmp.name)
        refs=store.retrieve_program("live","caminata")
        self.assertTrue(refs)
        self.assertEqual({r["episode_id"] for r in refs},{old.id})
        self.assertIn("emotion",refs[0]["lines"][0])
        self.assertEqual(store.retrieve_program("live","caminata",old.id),[])
        self.assertEqual({r["episode_id"] for r in store.retrieve_program("demo","paseo")},{demo.id})
        self.assertEqual(store.retrieve_program("live","astronauta"),[])
        self.assertEqual(store.program_library("live")["episodes"],2)
        self.assertTrue(old.snapshot()["post_evaluation"]["hosts"]["perlita"]["turns"])
        self.assertEqual(store.program_learning("live","casual")["episodes"],2)
        store.delete_episode(old.id)
        self.assertEqual(store.retrieve_program("live","caminata"),[])
        self.assertEqual(store.program_library("live")["episodes"],1)

    async def test_backfill_excludes_unheard_and_chat_then_idempotent(self):
        ep=await emit(self.store)
        cp=ep.checkpoint();cp["id"]="legacy-episode"
        cp["config"]["track_playback"]=True;cp["config"]["audio_enabled"]=True
        # Deliberately store an old checkpoint without indexed data.
        for t in cp["turns"]:t["airing_started_at"]=None;t["airing_completed_at"]=None
        cp["turns"][2]["comment_id"]="viewer-private";cp["turns"][2]["action"]="answer_comment"
        cp["turns"][2]["dialogue"]["text"]="Confidencial secretoespectador"
        cp["turns"][3]["dialogue"]["text"]="Puente inmediato secretoespectador"
        with self.store.connect() as conn:
            conn.execute("INSERT INTO episodes VALUES(?,?,?,?,?,?)",(cp["id"],"Paseo","live","finished","2026-01-01",dumps(cp)))
        self.assertNotIn(cp["id"],{r["episode_id"] for r in self.store.retrieve_program("live","paseo",ep.id)})
        for i,t in enumerate(cp["turns"]):
            t["airing_started_at"]=f"2026-01-01T00:00:{i*3:02d}+00:00"
            t["airing_completed_at"]=f"2026-01-01T00:00:{i*3+2:02d}+00:00"
        with self.store.connect() as conn:conn.execute("UPDATE episodes SET checkpoint=? WHERE id=?",(dumps(cp),cp["id"]))
        refs=self.store.retrieve_program("live","paseo",ep.id)
        self.assertIn(cp["id"],{r["episode_id"] for r in refs})
        self.assertEqual(self.store.retrieve_program("live","secretoespectador"),[])
        n=self.store.program_library("live")["count"]
        self.assertEqual(n,self.store.program_library("live")["count"])
        e=program_memory.evaluate(cp)
        self.assertEqual(e["observed_gap_ms"],1000)
        self.assertGreater(e["observed_gap_samples"],0)
        self.assertNotEqual(e["planned_pause_ms"],e["observed_gap_ms"])

    async def test_editorial_rag_review_and_recheck_same_provenance(self):
        prior=await emit(self.store)
        req=EpisodeRequest(title="Una caminata con Perlita",source_mode="podcast",source_kind="topic",mode="live",cross_episode_memory=True)
        draft=draft_for(req)
        ref=self.store.retrieve_program("live","caminata")[0]
        draft.segments[1].lines[0].text=f"En el episodio «{ref['title']}» ya comentamos lo entretenido que puede ser salir."
        draft.segments[1].lines[0].memory_ref=ref["reference_id"]
        # Invalid metadata must not manufacture provenance; spoken text still goes to JEV.
        draft.segments[2].lines[0].memory_ref="invented"
        with patch.object(providers,"post",new=AsyncMock(side_effect=[novita(draft),jev()])) as post:
            plan=await planner.create_plan(req,default_profiles(),store=self.store,episode_id="new")
        self.assertTrue(plan.memory_context)
        self.assertEqual(plan.memory_context[0]["episode_id"],prior.id)
        self.assertEqual(plan.learning_context["episodes"],1)
        self.assertEqual(plan.draft.segments[1].lines[0].memory_ref,ref["reference_id"])
        self.assertIsNone(plan.draft.segments[2].lines[0].memory_ref)
        payload=json.loads(post.await_args_list[0].args[3]["messages"][1]["content"])
        self.assertEqual(payload["program_memories"],plan.memory_context)
        self.assertIn("program_learning",payload)
        self.assertEqual(post.await_args_list[1].args[3]["state"]["program_memories"],plan.memory_context)
        self.assertEqual(post.await_args_list[1].args[3]["state"]["script"]["segments"][1]["lines"][0]["memory_ref"],ref["reference_id"])
        with patch.object(providers,"post",new=AsyncMock(return_value=jev())) as post:
            checked=await planner.recheck_plan(req,plan)
        self.assertEqual(checked.memory_context,plan.memory_context)
        self.assertEqual(post.await_args.args[3]["state"]["program_memories"],plan.memory_context)
        # A live autonomous turn gets only the reference tied to its approved
        # line, not all other memories retrieved at preproduction.
        ep=Episode(req.model_copy(update={"podcast_execution":"autonomous"}),store=self.store,plan=checked)
        ep.cursor=1;ep.turns_in_beat=0
        self.assertEqual([r["reference_id"] for r in ep.context()["program_memories"]],[ref["reference_id"]])
        ep.turns_in_beat=1
        self.assertNotIn("program_memories",ep.context())

    async def test_factual_no_memory_and_optout(self):
        await emit(self.store)
        for kind,enabled in [("factual",True),("topic",False)]:
            req=EpisodeRequest(title="Paseos",source_mode="podcast",source_kind=kind,mode="live",cross_episode_memory=enabled)
            with patch.object(providers,"post",new=AsyncMock(side_effect=[novita(draft_for(req)),jev()])) as post:
                plan=await planner.create_plan(req,default_profiles(),store=self.store)
            self.assertFalse(plan.memory_context)
            self.assertNotIn("program_memories",json.loads(post.await_args_list[0].args[3]["messages"][1]["content"]))
            self.assertEqual(bool(plan.learning_context),enabled)

    async def test_subdirector_contrast_quiet_question_and_profile_migration(self):
        ep=await emit(self.store)
        profiles=default_profiles()
        last=ep.turns[1].model_copy(deep=True)
        last.dialogue.text="No me parece justo que siempre tengas ese juguete."
        last.dialogue.performance.emotion="neutral"
        last.speaker="gizmito";last.listener_character="perlita"
        opts=conversation.scene_direction(ep.request,[last],profiles["perlita"],"perlita")
        self.assertEqual(opts["recommended_intent"],"challenge")
        last.dialogue.performance.emotion="afraid"
        opts=conversation.scene_direction(ep.request,[last],profiles["gizmito"],"gizmito")
        self.assertEqual(opts["moment"],"quiet")
        self.assertNotIn("humor",opts["intent_options"])
        last.dialogue.text="¿Qué piensas?"
        self.assertEqual(conversation.scene_direction(ep.request,[last],profiles["perlita"],"perlita")["recommended_intent"],"interpret")
        stored=self.store.profiles()
        self.store.update_profile("gizmito",stored["gizmito"].version,stored["gizmito"].settings.model_copy(update={"personality":"Personalidad personalizada"}))
        self.store.update_profile("perlita",stored["perlita"].version,stored["perlita"].settings.model_copy(update={"personality":LEGACY_PERSONALITIES["perlita"]}))
        migrated=Store(self.tmp.name).profiles()
        self.assertEqual(migrated["gizmito"].settings.personality,"Personalidad personalizada")
        self.assertEqual(migrated["perlita"].settings.personality,profiles["perlita"].settings.personality)

    async def test_api_index_and_evaluation(self):
        ep=await emit(self.store)
        with patch.dict(os.environ,{"PODCAST_DATA_DIR":self.tmp.name}):
            episodes.clear();self.addCleanup(episodes.clear)
            client=TestClient(app)
            response=client.get("/api/program-memory?mode=live&q=caminata")
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()["references"][0]["episode_id"],ep.id)
            response=client.get(f"/api/episodes/{ep.id}/evaluation")
            self.assertEqual(response.status_code,200,response.text)
            self.assertGreater(response.json()["evaluation"]["program_turns"],0)
