import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock

from app import costs, gateway, moderation, providers, telemetry
from app.director import Episode
from app.models import EpisodeRequest, CommentRequest
from app.storage import Store

def row(provider,model,**data):
    return {"kind":"provider","created_at":"2026-12-31T12:00:00+00:00",
            "data":{"provider":provider,"model":model,"status":"ok","attempts":1,**data}}

class Costs1261(unittest.IsolatedAsyncioTestCase):
    def test_catalog_calculation_and_projection(self):
        rows=[row("Novita",costs.NOVITA_MODEL,input_tokens=1_000_000,output_tokens=100_000,cached_input_tokens=200_000),
              row("JEV","jev-latest",input_tokens=1_000_000),
              row("ElevenLabs","eleven_v4",characters=10_000,character_cost=8000,http_status=200),
              row("ElevenLabsJoint","eleven_v4",characters=10_000,character_cost=8000,http_status=200),
              {"kind":"cache_hit","data":{}}]
        turn=SimpleNamespace(audio=SimpleNamespace(duration_seconds=180),timeline_duration_ms=180000,sound_tail_ms=0,
                             dialogue_join_next=True,airing_completed_at="today")
        with patch.dict(os.environ,{},clear=True):
            report=costs.report(rows,[turn])
        # .24+.0012+.12 + .042 + 1.6 = 2.0032
        self.assertAlmostEqual(report["known_cost_usd"],2.0032)
        self.assertAlmostEqual(report["projected_hour_usd"],40.064)
        self.assertFalse(report["partial"]);self.assertEqual(report["voice_cache_hits"],1)
        voice=next(x for x in report["provider_totals"] if x["provider"]=="ElevenLabs")
        self.assertEqual(voice["characters"],20000);self.assertEqual(voice["character_cost"],16000)
        self.assertEqual(voice["estimated_usd"],1.6)

    def test_plan_proration_separate_and_partial(self):
        rows=[row("ElevenLabs","eleven_v4",characters=1000,character_cost=500,http_status=200),
              row("ElevenLabs","eleven_v4",characters=500,http_status=200)]
        with patch.dict(os.environ,{"PODCAST_ELEVENLABS_PLAN_MONTHLY_USD":"22","PODCAST_ELEVENLABS_PLAN_CREDITS":"100000"},clear=True):
            result=costs.report(rows)
        self.assertAlmostEqual(result["known_cost_usd"],.12)
        self.assertAlmostEqual(result["voice_plan_allocation"]["allocated_usd"],.11)
        self.assertTrue(result["voice_plan_allocation"]["partial"])
        self.assertEqual(result["provider_totals"][0]["character_cost_samples"],1)

    def test_missing_usage_and_custom_model_are_not_free(self):
        rows=[row("Novita","other",input_tokens=200,output_tokens=100),
              row("JEV","jev-latest",status="cancelled"),
              row("ElevenLabs","eleven_v4",characters=500,http_status=500,status="error")]
        with patch.dict(os.environ,{},clear=True):
            result=costs.report(rows)
            self.assertIsNone(result["known_cost_usd"]);self.assertTrue(result["partial"])
            self.assertEqual(result["unrated_calls"],3)
            self.assertIsNone(costs.report([],mode="demo")["known_cost_usd"])
        with patch.dict(os.environ,{"PODCAST_RATE_NOVITA_INPUT_PER_M":"1","PODCAST_RATE_NOVITA_OUTPUT_PER_M":"2"},clear=True):
            result=costs.report(rows[:1]);self.assertAlmostEqual(result["known_cost_usd"],.0004)
        self.assertIsNone(result["projected_hour_usd"])

    def test_discount_exact_version_at_event_time(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(costs.price("JEV","jev-1.16.0","2026-12-31T23:59:59+00:00")["input_per_m"],.021)
            self.assertEqual(costs.price("JEV","jev-1.16.0","2027-01-01T00:00:00+00:00")["input_per_m"],.042)
            self.assertEqual(costs.price("JEV","jev-latest","2026-12-31T12:00:00+00:00")["input_per_m"],.042)

    async def test_meters_before_audio_validation_and_durable_cache_details(self):
        with tempfile.TemporaryDirectory() as tmp:
            ep=Episode(EpisodeRequest(title="Costo",guide="Fuente de prueba para el episodio"),store=Store(Path(tmp)))
            @telemetry.provider_call("ElevenLabs")
            async def voice():
                telemetry.voice_usage("eleven_v4",123,SimpleNamespace(status_code=200,headers={"character-cost":"107"}))
                raise ValueError("contenido privado")
            @telemetry.provider_call()
            async def llm(label,url,secret,payload,timeout):
                return {"usage":{"prompt_tokens":10,"completion_tokens":2,"prompt_tokens_details":{"cached_tokens":4}}}
            with telemetry.episode_scope(ep,"audio_manual"):
                with self.assertRaises(ValueError):await voice()
                await llm("Novita","url","SECRET",{"model":costs.NOVITA_MODEL,"messages":["PRIVATE"]},15)
            trace=ep.store.engine_trace(ep.id)
            self.assertNotIn("PRIVATE",str(trace));self.assertNotIn("SECRET",str(trace))
            self.assertEqual(trace[0]["data"]["character_cost"],107)
            self.assertEqual(trace[0]["data"]["characters"],123)
            self.assertEqual(trace[0]["data"]["http_status"],200)
            self.assertEqual(trace[1]["data"]["cached_input_tokens"],4)
            self.assertEqual(trace[1]["data"]["model"],costs.NOVITA_MODEL)
            self.assertGreater(costs.report(trace)["known_cost_usd"],0)

    async def test_moderation_lane_independent_and_attributed(self):
        with tempfile.TemporaryDirectory() as tmp:
            ep=Episode(EpisodeRequest(title="Costo",guide="Fuente de prueba para el episodio",mode="live",automatic_moderation=True),store=Store(Path(tmp)))
            c=ep.add_comment(CommentRequest(name="Ana",text="¿Qué pasó?"))
            gate=gateway.state()["gates"].setdefault("JEV",asyncio.Semaphore(0))
            called=[]
            @telemetry.provider_call()
            @gateway.llm_gate(providers.ProviderError)
            async def post(label,url,secret,payload,timeout,*,lane=None):
                called.append(lane)
                return {"usage":{"input_tokens":100,"output_tokens":4},"answers":{"verdict":{"choice":"approve","confidence":.99},"category":{"choice":"question"}}}
            with patch.object(providers,"post",post):
                await asyncio.wait_for(moderation.classify(ep,c),timeout=1)
            self.assertEqual(c.status,"pending");self.assertEqual(called,["moderation"])
            self.assertEqual(gate._value,0)
            rows=ep.store.engine_trace(ep.id);self.assertEqual(rows[0]["data"]["phase"],"moderation")
            self.assertEqual(rows[0]["data"]["input_tokens"],100)
