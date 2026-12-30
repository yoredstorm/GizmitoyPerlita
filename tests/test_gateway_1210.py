import tempfile
import unittest
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from app import gateway,telemetry,providers
from app.storage import Store

class Gateway1210(unittest.IsolatedAsyncioTestCase):
    async def test_budget_without_network_and_cache_by_episode(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));calls=[]
            class E:
                id="ep"
                @telemetry.episode_phase("dialogue")
                async def run(self):
                    @telemetry.provider_call()
                    @gateway.llm_gate(providers.ProviderError)
                    async def call(label):calls.append(label);return {"usage":{"input_tokens":3,"output_tokens":1}}
                    await call("Novita")
                    with selfcase.assertRaises(providers.ProviderError):await call("JEV")
                @telemetry.episode_phase("audio")
                async def voice(self):
                    @gateway.cache_voice
                    async def synth(text,plan):
                        calls.append(text);return SimpleNamespace(mp3=b"abc")
                    p=SimpleNamespace(model_dump=lambda:{"voice":"voice-a"})
                    x=await synth("Una frase",p);y=await synth("Una frase",p)
                    selfcase.assertIsNot(x,y)
            selfcase=self;ep=E();ep.store=store
            with patch.dict(os.environ,{"PODCAST_MAX_LLM_CALLS_PER_EPISODE":"1"}):
                await ep.run()
            await ep.voice()
            self.assertEqual(calls,["Novita","Una frase"])
            self.assertEqual(telemetry.report(store.engine_trace(ep.id))["cache_hits"],1)
            await gateway.close()
