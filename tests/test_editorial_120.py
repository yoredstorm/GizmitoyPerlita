"""Editorial checks, local repair and exact re-review; external providers mocked."""
import os
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from app import planner, providers
from app.main import app, episodes
from app.models import EpisodeRequest, EditorialPlan
from app.profiles import default_profiles


def request():
    return EpisodeRequest(title="Los juguetes de Perlita",mode="live",source_mode="podcast",
                          source_kind="topic",genre="casual")


def draft_for(req):
    draft=planner.demo_draft(req,planner.source_blocks(req))
    text=[
        ("¿Por qué el osito es tan importante para ti?","Me gusta ordenarlo en mi rincón, no es que no quiera jugar contigo."),
        ("Podríamos elegir juntos uno que no sea especial.","Me parece justo: compartimos ese y guardamos el osito."),
        ("Si te parece, empezamos con una pelota.","Una pelota sí, pero tú eliges el juego esta vez."),
        ("Entonces hacemos turnos para que ninguno se quede mirando.","Eso me gusta porque los dos podemos participar."),
        ("Hoy aprendimos que compartir no significa perder lo que queremos.","¡Hasta la próxima, y que nadie se olvide de guardar los juguetes!"),
    ]
    for seg,pair in zip(draft.segments,text):
        for line,spoken in zip(seg.lines,pair):line.text=spoken
    return draft


def jev(grounding="grounded",naturalness="natural",block=None,in_tokens=11,out_tokens=3):
    answers={k:{"choice":v} for k,v in (("grounding",grounding),("naturalness",naturalness)) if v is not None}
    if block is not None:
        answers["grounding_block"]={"choice":f"block_{block}"}
        answers["naturalness_block"]={"choice":f"block_{block}"}
    return {"answers":answers,"usage":{"input_tokens":in_tokens,"output_tokens":out_tokens}}


def novita(draft,index=None):
    import json
    segments=draft.segments if index is None else [draft.segments[index]]
    payload={"segments":[{"title":s.title,"objective":s.objective,
        "exchanges":[{"lead":s.lines[0].model_dump(exclude={"speaker"}),
                      "cohost":s.lines[1].model_dump(exclude={"speaker"})}]} for s in segments]}
    if index is None:payload["summary"]=draft.summary
    return {"choices":[{"message":{"content":json.dumps(payload,ensure_ascii=False)},"finish_reason":"stop"}],
            "usage":{"prompt_tokens":100,"completion_tokens":40}}


class Review120(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.req=request();self.draft=draft_for(self.req)
    async def test_polish_is_not_rejection_and_payload_is_compact(self):
        self.draft.segments[0].lines[0].reaction_text="¿En serio?"
        self.draft.segments[0].lines[0].reaction_anchor="¿Por qué"
        with patch.object(providers,"post",new=AsyncMock(return_value=jev(naturalness="polish"))) as post:
            result=await providers.review_editorial(self.req,[],self.draft)
        self.assertEqual(result.verdict,"grounded")
        self.assertEqual([c.status for c in result.checks],["passed","polish"])
        payload=post.await_args.args[3]
        line=payload["state"]["script"]["segments"][0]["lines"][0]
        self.assertEqual(set(line),{"speaker","text","reaction","after"})
        self.assertIn("summary_private",payload["state"]["script"])
        self.assertEqual(post.await_args.args[4],providers.jev_editorial_timeout())
    async def test_timeout_is_not_rejection_and_no_blind_retry(self):
        with patch.object(providers,"post",new=AsyncMock(side_effect=providers.ProviderError("JEV: superó 75 s de espera de respuesta."))) as post:
            result=await providers.review_editorial(self.req,[],self.draft)
        self.assertEqual(post.await_count,1)
        self.assertEqual(result.verdict,"unavailable")
        self.assertTrue(all(c.status=="unavailable" for c in result.checks))
        self.assertIn("75 s",result.note)
    async def test_retries_only_missing_criterion_and_tracks_usage(self):
        with patch.object(providers,"post",new=AsyncMock(side_effect=[jev("grounded",None),jev(None,"natural",in_tokens=7,out_tokens=2)])) as post:
            result=await providers.review_editorial(self.req,[],self.draft)
        self.assertEqual(result.verdict,"grounded")
        self.assertEqual((result.input_tokens,result.output_tokens),(18,5))
        self.assertEqual(set(post.await_args.args[3]["questions"]),{"naturalness","naturalness_block"})
    async def test_explicit_rejection_retained_if_other_criterion_missing(self):
        with patch.object(providers,"post",new=AsyncMock(return_value=jev("unsupported_claim",None,2))) as post:
            result=await providers.review_editorial(self.req,[],self.draft)
        self.assertEqual(post.await_count,2)
        self.assertEqual(result.verdict,"needs_revision")
        self.assertEqual(result.checks[0].block,2)
        self.assertEqual(result.checks[1].status,"unavailable")
    async def test_automatic_local_repair_keeps_other_blocks_and_tokens(self):
        candidate=self.draft.model_copy(deep=True)
        candidate.segments[1].lines[1].text="De acuerdo: si el osito es especial, elegimos un juguete que ambos podamos usar."
        with patch.object(providers,"post",new=AsyncMock(side_effect=[novita(self.draft),jev(naturalness="passive_host",block=2),novita(candidate,1),jev()])) as post:
            plan=await planner.create_plan(self.req,default_profiles())
        self.assertEqual(post.await_count,4)
        self.assertTrue(plan.repair_attempted and plan.repair_applied)
        self.assertEqual(plan.review,"grounded")
        self.assertEqual(plan.draft.summary,self.draft.summary)
        self.assertEqual([[l.text for l in s.lines] for s in plan.draft.segments],[[l.text for l in s.lines] for s in candidate.segments])
        self.assertEqual((plan.planning_input_tokens,plan.review_input_tokens),(200,22))
        import json
        repair=json.loads(post.await_args_list[2].args[3]["messages"][1]["content"])
        self.assertEqual([s["slot"] for s in repair["requested_slots"]],[2])
        self.assertEqual(repair["repair_context"]["next_dialogue"][0]["lines"][0]["text"],self.draft.segments[2].lines[0].text)
    async def test_unvalidated_repair_keeps_original(self):
        candidate=self.draft.model_copy(deep=True)
        candidate.segments[1].lines[1].text="Un cambio que no ha sido validado."
        with patch.object(providers,"post",new=AsyncMock(side_effect=[novita(self.draft),jev(naturalness="disconnected",block=2),novita(candidate,1),providers.ProviderError("JEV: conexión no disponible.")])):
            plan=await planner.create_plan(self.req,default_profiles())
        self.assertTrue(plan.repair_attempted)
        self.assertFalse(plan.repair_applied)
        self.assertEqual(plan.review,"needs_revision")
        self.assertEqual(plan.draft.segments[1].lines[1].text,self.draft.segments[1].lines[1].text)
    async def test_no_repair_for_global_or_missing_verdict(self):
        for response in [jev("missing_core","natural"),jev("unsupported_claim",None,2)]:
            with self.subTest(response=response):
                with patch.object(providers,"post",new=AsyncMock(side_effect=[novita(self.draft),response,response])) as post:
                    plan=await planner.create_plan(self.req,default_profiles())
                self.assertFalse(plan.repair_attempted)
                self.assertEqual(plan.review,"needs_revision")


class ReviewApi120(unittest.TestCase):
    def test_recheck_saved_script_without_novita_or_audio(self):
        with tempfile.TemporaryDirectory() as temp,patch.dict(os.environ,{"PODCAST_DATA_DIR":temp,"NOVITA_API_KEY":"mock","JEV_API_KEY":"mock"}):
            episodes.clear()
            self.addCleanup(episodes.clear)
            client=TestClient(app)
            req=request();draft=draft_for(req)
            with patch.object(providers,"post",new=AsyncMock(side_effect=[novita(draft),providers.ProviderError("JEV: superó 75 s de espera de respuesta.")])):
                created=client.post("/api/episodes",json=req.model_dump())
            self.assertEqual(created.status_code,201,created.text)
            p=created.json()["plan"];path="/api/episodes/"+created.json()["id"]+"/plan"
            self.assertEqual(p["review"],"unavailable")
            self.assertEqual(client.post(path+"/approve",json={"expected_revision":1}).status_code,409)
            episodes.clear()
            with patch.object(providers,"post",new=AsyncMock(return_value=jev())) as post:
                response=client.post(path+"/review",json={"expected_revision":1})
            self.assertEqual(response.status_code,200,response.text)
            new=response.json()["plan"]
            self.assertEqual(post.await_count,1)
            self.assertEqual(post.await_args.args[0],"JEV")
            self.assertEqual(new["draft"],p["draft"])
            self.assertEqual(new["planning_input_tokens"],p["planning_input_tokens"])
            self.assertEqual(new["revision"],2)
            self.assertEqual(new["review"],"grounded")
            self.assertEqual(client.post(path+"/approve",json={"expected_revision":2}).status_code,200)
            self.assertEqual(client.post(path+"/review",json={"expected_revision":2}).status_code,409)
