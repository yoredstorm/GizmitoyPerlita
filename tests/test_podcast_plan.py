import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app, episodes
from app.models import EpisodeRequest, Voice, Acting
from app.profiles import default_profiles,voice_plan,VOICE_IDS,LEGACY_VOICE_IDS
from app.storage import Store
from app import planner

class PodcastTests(unittest.TestCase):
    def setUp(self):
        episodes.clear()
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        env=patch.dict(os.environ,{"PODCAST_DATA_DIR":self.tmp.name})
        env.start();self.addCleanup(env.stop)
        self.client=TestClient(app)
    def create(self,**kwargs):
        data={"title":"El Niño y el calor en Perú","guide":"","source_mode":"podcast","source_kind":"factual"}
        data.update(kwargs)
        r=self.client.post("/api/episodes",json=data);self.assertEqual(r.status_code,201,r.text)
        state=r.json()
        return "/api/episodes/"+state["id"],state
    def post(self,path,body=None,code=200):
        r=self.client.post(path,json=body)
        self.assertEqual(r.status_code,code,r.text)
        return r.json()
    def test_approval_edit_restart_prefetch_chat_and_exact_balance(self):
        path,s=self.create()
        self.assertEqual(len(s["plan"]["draft"]["segments"]),5)
        self.assertIn("titular",s["plan"]["draft"]["caveats"][0])
        self.post(path+"/step",code=409)
        self.post(path+"/prepare",{"expected_index":1},409)
        self.post(path+"/comments",{"name":"Ana","text":"Hola"},409)
        draft=s["plan"]["draft"];draft["summary"]="Resumen editado";draft["segments"][0]["lines"][0]["text"]="Bienvenidos a este episodio de preguntas."
        update={"expected_revision":1,"draft":draft}
        r=self.client.put(path+"/plan",json=update);self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["plan"]["revision"],2)
        self.assertEqual(self.client.put(path+"/plan",json=update).status_code,409)
        episodes.clear()
        s=self.post(path+"/plan/approve",{"expected_revision":2})
        self.assertTrue(s["plan"]["approved"])
        expected=[(l["speaker"],l["text"]) for seg in s["plan"]["draft"]["segments"] for l in seg["lines"]]
        self.post(path+"/prepare",{"expected_index":1})
        episodes.clear()
        s=self.post(path+"/step")
        self.assertEqual(s["plan_progress"]["lines_delivered"],1)
        self.post(path+"/comments",{"name":"Ana","text":"¿Qué opinan?"},201)
        s=self.post(path+"/step");self.assertEqual(s["plan_progress"]["lines_delivered"],1)
        s=self.post(path+"/step");self.assertEqual(s["plan_progress"]["lines_delivered"],1)
        self.assertEqual(s["comments"][0]["status"],"answered")
        for _ in range(len(expected)-1):
            s=self.post(path+"/step")
        actual=[(t["speaker"],t["dialogue"]["text"]) for t in s["turns"] if t["script"]]
        self.assertEqual(actual,expected)
        self.assertEqual(s["plan_progress"]["gizmito_lines"],5)
        self.assertEqual(s["plan_progress"]["perlita_lines"],5)
        self.assertEqual(s["plan_progress"]["lines_delivered"],10)
        self.assertEqual(s["status"],"finished")
        self.assertEqual(self.client.put(path+"/plan",json=update).status_code,409)
    def test_story_order_and_invalid_host(self):
        source="La puerta se abrió. Una sombra cruzó el corredor. "*35+"Al final encontraron la llave."
        path,s=self.create(title="La sombra",guide=source,source_kind="story",genre="horror",narrator="perlita")
        p=s["plan"]
        self.assertTrue(p["source_blocks"])
        self.assertEqual(" ".join(" ".join(p["source_blocks"]).split())," ".join(source.split()))
        draft=p["draft"];draft["segments"][1]["lines"][1]["speaker"]="perlita"
        self.assertEqual(self.client.put(path+"/plan",json={"expected_revision":1,"draft":draft}).status_code,422)
        s=self.post(path+"/plan/regenerate",{"expected_revision":1})
        self.assertEqual(s["plan"]["revision"],2)
        s=self.post(path+"/plan/approve",{"expected_revision":2})
        self.assertEqual(self.post(path+"/step")["turns"][0]["speaker"],"perlita")
    def test_warning_needs_acknowledgement(self):
        path,s=self.create()
        ep=episodes[s["id"]];ep.plan.review="needs_revision";ep.store.save_episode(ep)
        self.post(path+"/plan/approve",{"expected_revision":1},409)
        self.assertTrue(self.post(path+"/plan/approve",{"expected_revision":1,"acknowledge_warning":True})["plan"]["approved_with_warning"])
    def test_invalid_missing_source(self):
        for mode,kind in [("guide","topic"),("podcast","story"),("story_read","story")]:
            r=self.client.post("/api/episodes",json={"title":"Test","source_mode":mode,"source_kind":kind,"guide":""})
            self.assertEqual(r.status_code,422)

class VoiceDirectionTests(unittest.TestCase):
    def test_horror_uses_expressive_tag_and_classic_does_not(self):
        p=default_profiles()["gizmito"]
        v=Voice(tone="whisper",pace=.95,pitch="low",energy=.4,pause_after_ms=600)
        acting=Acting(emotion="afraid",intensity=.85,gesture="look_around",look_at="other_host",ears="back",tail="still")
        expressive=voice_plan(p,v,acting,"horror",True)
        self.assertEqual(expressive.model_id,"eleven_v4")
        self.assertEqual(expressive.delivery_tag,"whispers")
        self.assertLess(expressive.output_gain,1)
        self.assertNotIn("style",expressive.provider_settings())
        self.assertNotIn("delivery_tag",expressive.provider_settings())
        classic=voice_plan(p,v,acting,"horror",False)
        self.assertIsNone(classic.delivery_tag)
        self.assertGreater(classic.speed,expressive.speed)
    def test_migration_preserves_custom_profile(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(d)
            g,p=[store.profiles()[h] for h in ("gizmito","perlita")]
            store.update_profile("gizmito",g.version,g.settings.model_copy(update={"voice_id":LEGACY_VOICE_IDS["gizmito"],"personality":"Personalidad editada"}))
            store.update_profile("perlita",p.version,p.settings.model_copy(update={"voice_id":"customVoice12345"}))
            migrated=Store(d).profiles()
            self.assertEqual(migrated["gizmito"].settings.voice_id,VOICE_IDS["gizmito"])
            self.assertEqual(migrated["gizmito"].settings.personality,"Personalidad editada")
            self.assertEqual(migrated["perlita"].settings.voice_id,"customVoice12345")
            self.assertEqual(Store(d).profiles()["gizmito"].version,migrated["gizmito"].version)

class ScriptNaturalnessTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.source=("Gizmito vio una puerta entreabierta. Al fondo brillaba una luz azul. "*10+
                     "Perlita escuchó unas uñas contra el piso. En la cama estaban los dos. "*10+
                     "Al final la luz reveló una caja. Dentro estaba la llave perdida. "*10)
        self.req=EpisodeRequest(title="Tres pares de patas",guide=self.source,source_mode="podcast",
                                source_kind="story",genre="horror",mode="live")
        self.blocks=planner.source_blocks(self.req)
        self.good=planner.demo_draft(self.req,self.blocks)
        # Fixtures are manually unique rather than subjecting an extractive
        # demo (which may intentionally quote repeated source) to a live check.
        for i,seg in enumerate(self.good.segments):
            for j,line in enumerate(seg.lines):
                line.text=([
                    "El silencio de la casa nos avisa de que algo extraño sucede.",
                    "Quiero saber por qué ninguno de los dos ladra esta noche.",
                    "La luz azul dibuja una rendija al final del corredor oscuro.",
                    "Esas patas no pueden ser las nuestras; estamos aquí en la cama.",
                    "Una voz conocida intenta que los chihuahuas salten al suelo.",
                    "Se escuchan unos golpes, pero tienen una cadencia diferente.",
                    "La linterna no muestra a nadie y la puerta sigue cerrada.",
                    "Tal vez el sonido venía de otro lugar, más cerca de ellos.",
                    "La historia nos lleva hasta el instante en que la mano cae.",
                    "Me inquieta que la mirada esté dirigida hacia abajo.",
                    "Ya comprendemos por qué la llave no solucionaba el misterio.",
                    "Espero que la próxima historia nos deje dormir tranquilos.",
                    "Gracias por compartir esta noche de cuentos con nosotros.",
                    "Mañana traeremos otra historia de misterio a la cabina.",
                ])[i*2+j]

    def test_demo_has_distinct_cohost_extracts(self):
        r=self.req.model_copy(update={"mode":"demo"})
        draft=planner.demo_draft(r,self.blocks)
        body=[s.lines[1] for s in draft.segments if s.phase=="body"]
        self.assertGreater(len(body),1)
        self.assertEqual(len(set(l.text for l in body)),len(body))
        self.assertTrue(all("«" in l.text for l in body))
        self.assertNotIn("Eso nos deja algo en qué pensar"," ".join(l.text for l in body))
        self.assertGreater(len(set(l.emotion for l in body)),1)

    async def test_repeated_and_near_duplicate_lines_fail_live(self):
        draft=self.good.model_copy(deep=True)
        draft.segments[1].lines[1].text="Eso nos deja algo en qué pensar. Sigamos con los detalles que aporta el texto."
        draft.segments[2].lines[1].text="ESO NOS DEJA ALGO EN QUE PENSAR, sigamos con los detalles que aporta el texto!"
        issues=planner.quality_issues(draft)
        self.assertTrue(any("relleno" in i for i in issues))
        self.assertTrue(any("repetida" in i for i in issues))
        with self.assertRaises(planner.DraftQualityError):
            planner.validate_draft(draft,self.req,self.blocks)
        draft=self.good.model_copy(deep=True)
        draft.segments[1].lines[1].text="Yo creo que ese sonido del corredor no significa nada y deberíamos seguir escuchando."
        draft.segments[2].lines[1].text="Yo pienso que ese sonido del corredor no significa nada y deberíamos seguir escuchando."
        self.assertTrue(any("casi idéntica" in i for i in planner.quality_issues(draft)))

    async def test_novita_retries_with_specific_quality_feedback(self):
        from app import providers
        from unittest.mock import AsyncMock
        bad=self.good.model_copy(deep=True)
        bad.segments[2].lines[1].text=bad.segments[1].lines[1].text
        def response(draft):
            return {"choices":[{"message":{"content":draft.model_dump_json()}}],
                    "usage":{"prompt_tokens":100,"completion_tokens":200}}
        with patch.object(providers,"post",new=AsyncMock(side_effect=[response(bad),response(self.good)])) as post:
            result,_,i,o=await providers.generate_podcast_plan(self.req,self.blocks,default_profiles())
            self.assertFalse(planner.quality_issues(result))
            self.assertEqual(post.await_count,2)
            self.assertEqual((i,o),(200,400))
            self.assertIn("REVISIÓN DE NATURALIDAD",post.await_args.args[3]["messages"][-1]["content"])
            self.assertIn("Perlita",post.await_args.args[3]["messages"][-1]["content"])

    async def test_jev_flags_naturalness_even_when_grounded(self):
        from app import providers
        from unittest.mock import AsyncMock
        result={"answers":{"grounding":{"choice":"grounded"},"naturalness":{"choice":"needs_revision"}}}
        with patch.object(providers,"post",new=AsyncMock(return_value=result)) as post:
            verdict,note,*_=await providers.review_editorial(self.req,self.blocks,self.good)
            self.assertEqual(verdict,"needs_revision")
            self.assertIn("naturalidad",note)
            self.assertIn("naturalness",post.await_args.args[3]["questions"])

    async def test_jev_missing_naturalness_does_not_claim_approval(self):
        from app import providers
        from unittest.mock import AsyncMock
        with patch.object(providers,"post",new=AsyncMock(return_value={"answers":{"grounding":{"choice":"grounded"}}})):
            verdict,*_=await providers.review_editorial(self.req,self.blocks,self.good)
            self.assertEqual(verdict,"unavailable")

    def compact(self,segments,include_summary=True):
        def line(l):
            return l.model_dump(exclude={"speaker"})
        result={"segments":[{"title":s.title,"objective":s.objective,
                            "lead":line(s.lines[0]),"cohost":line(s.lines[1])} for s in segments]}
        if include_summary:result["summary"]=self.good.summary
        return result

    @staticmethod
    def response(payload,finish_reason="stop",tokens=200):
        import json
        return {"choices":[{"finish_reason":finish_reason,
                            "message":{"content":json.dumps(payload,ensure_ascii=False)}}],
                "usage":{"prompt_tokens":100,"completion_tokens":tokens}}

    async def test_backend_owns_structure_and_repairs_optional_direction(self):
        from app import editorial_wire,providers
        from unittest.mock import AsyncMock
        raw=self.compact(self.good.segments)
        raw["segments"][1].update(phase="closing",source_index=99)
        raw["segments"][1]["cohost"].update(emotion="nervous",tone="whispering",
            gesture="unrecognized gesture",pace=2.7,pause_after_ms=-1,
            reaction_text="Una réplica",reaction_anchor="not in the text",speaker="bad")
        exact=raw["segments"][1]["cohost"]["text"]
        with patch.object(providers,"post",new=AsyncMock(return_value=self.response(raw))) as provider:
            draft,*_=await providers.generate_podcast_plan(self.req,self.blocks,default_profiles())
            self.assertEqual(provider.await_count,1)
            block=draft.segments[1];line=block.lines[1]
            self.assertEqual((block.phase,block.source_index),("body",1))
            self.assertEqual((line.speaker,line.text),("perlita",exact))
            self.assertEqual((line.emotion,line.tone,line.gesture),("worried","whisper","look_around"))
            self.assertEqual((line.pace,line.pause_after_ms),(1.25,100))
            self.assertEqual((line.reaction_text,line.reaction_anchor),("",""))
            self.assertEqual(len(draft.segments),len(editorial_wire.slots_for(self.blocks)))

    async def test_truncated_response_recovers_all_segments_by_batches(self):
        import json
        from app import providers
        from unittest.mock import AsyncMock
        truncated={"choices":[{"finish_reason":"length","message":{"content":'{"summary":"partial'}}],
                   "usage":{"prompt_tokens":100,"completion_tokens":12000}}
        good=self.good.segments
        parts=[self.response(self.compact(good[i:i+3],i==0)) for i in range(0,len(good),3)]
        # The first incomplete response is not parsed, truncated, or emitted.
        from app import progress
        operation=progress.Operation()
        token=progress._current.set(operation)
        try:
            with patch.object(providers,"post",new=AsyncMock(side_effect=[truncated,*parts])) as post:
                draft,_,i,o=await providers.generate_podcast_plan(self.req,self.blocks,default_profiles())
        finally:
            progress._current.reset(token)
        snapshot=operation.snapshot()
        self.assertEqual(snapshot["blocks"],{"ready":len(good),"total":len(good)})
        stages=[event["stage"] for event in snapshot["history"]]
        self.assertIn("recovery",stages)
        self.assertIn("batching",stages)
        self.assertIn("batch_ready",stages)
        self.assertIn("validated",stages)
        with self.subTest("provider requests and full result"):
            self.assertEqual(post.await_count,1+len(parts))
            self.assertEqual(i,100*(1+len(parts)))
            self.assertEqual(o,12000+200*len(parts))
            self.assertEqual([s.model_dump() for s in draft.segments],[s.model_dump() for s in good])
            for call in post.await_args_list[1:]:
                payload=json.loads(call.args[3]["messages"][1]["content"])
                self.assertLessEqual(len(payload["requested_slots"]),3)
            self.assertIn("previous_dialogue",json.loads(post.await_args_list[-1].args[3]["messages"][1]["content"]))

    async def test_wrong_count_retry_and_exact_diagnostics(self):
        from app import providers
        from unittest.mock import AsyncMock
        invalid=self.compact(self.good.segments[:-1])
        with patch.object(providers,"post",new=AsyncMock(side_effect=[
                self.response(invalid),self.response(self.compact(self.good.segments))])) as post:
            draft,*_=await providers.generate_podcast_plan(self.req,self.blocks,default_profiles())
            self.assertEqual(post.await_count,2)
            self.assertEqual(len(draft.segments),len(self.good.segments))
            self.assertIn("se esperaban",post.await_args.args[3]["messages"][-1]["content"])

    async def test_missing_line_is_never_filled_or_truncated(self):
        from app import providers
        from unittest.mock import AsyncMock
        invalid=self.compact(self.good.segments)
        invalid["segments"][1]["cohost"]["text"]="X"*601
        broken_part=self.compact(self.good.segments[:3])
        broken_part["segments"][1]["cohost"]["text"]="X"*601
        with patch.object(providers,"post",new=AsyncMock(side_effect=[
                self.response(invalid),self.response(invalid),self.response(broken_part)])):
            with self.assertRaisesRegex(providers.ProviderError,r"Perlita, intervención: 601 caracteres, máximo 600") as error:
                await providers.generate_podcast_plan(self.req,self.blocks,default_profiles())
            self.assertNotIn("X"*20,str(error.exception))

    async def test_http_provider_error_does_not_trigger_format_recovery(self):
        from app import providers
        from unittest.mock import AsyncMock
        with patch.object(providers,"post",new=AsyncMock(side_effect=providers.ProviderError("Novita: HTTP 429."))) as post:
            with self.assertRaisesRegex(providers.ProviderError,"HTTP 429"):
                await providers.generate_podcast_plan(self.req,self.blocks,default_profiles())
            self.assertEqual(post.await_count,1)

    def test_response_parser_distinguishes_empty_output_and_truncation(self):
        from app import editorial_wire
        with self.assertRaises(editorial_wire.EditorialResponseError) as e:
            editorial_wire.parse_response({"choices":[{"finish_reason":"length","message":{"content":""}}]})
        self.assertTrue(e.exception.truncated)
        with self.assertRaisesRegex(editorial_wire.EditorialResponseError,"JSON mal formado"):
            editorial_wire.parse_response({"choices":[{"finish_reason":"stop","message":{"content":"{not valid"}}]})
        with self.assertRaisesRegex(editorial_wire.EditorialResponseError,"no contiene una opción"):
            editorial_wire.parse_response({"choices":[]})
