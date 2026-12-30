import tempfile
import unittest
from pathlib import Path
from app import telemetry
from app.storage import Store

class Telemetry1170(unittest.IsolatedAsyncioTestCase):
    async def test_durable_calls_discard_and_error_no_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp))
            class E:
                id="episode"
                @telemetry.episode_phase("dialogue")
                async def run(self):
                    @telemetry.provider_call("Mock")
                    async def good(secret):
                        telemetry.attempt();telemetry.attempt()
                        return {"usage":{"prompt_tokens":10,"completion_tokens":3},"secret":secret}
                    @telemetry.provider_call("Mock")
                    async def bad():raise ValueError("private")
                    await good("secret-content")
                    with selfcase.assertRaises(ValueError):await bad()
            selfcase=self;ep=E();ep.store=store
            await ep.run()
            telemetry.event(store,ep.id,"discard",count=2)
            rows=Store(Path(tmp)).engine_trace(ep.id)
            self.assertNotIn("secret-content",str(rows));self.assertNotIn("private",str(rows))
            r=telemetry.report(rows);m=r["providers"]["Mock"]
            self.assertEqual((m["calls"],m["attempts"],m["errors"],m["input_tokens"],m["output_tokens"]),(2,3,1,10,3))
            self.assertEqual(r["discarded_drafts"],2);self.assertIsNone(r["cost_usd"])
            store.delete_episode(ep.id);self.assertEqual(store.engine_trace(ep.id),[])
