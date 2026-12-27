"""Live editorial progress contract, including slow providers and retry isolation."""
import asyncio
import json
import os
import tempfile
import unittest
from uuid import uuid4
from unittest.mock import patch

import httpx
from app import progress, providers
from app.main import app, episodes


class ProgressTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        progress._operations.clear()
        episodes.clear()
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env=patch.dict(os.environ,{"PODCAST_DATA_DIR":self.tmp.name,"NOVITA_API_KEY":"test-only","JEV_API_KEY":"test-only"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def state(self,key):
        response=await self.client.get("/api/operations/"+key)
        self.assertEqual(response.status_code,200)
        self.assertIn("no-store",response.headers["cache-control"])
        return response.json()

    async def test_slow_story_retry_and_jev_are_observable_while_post_pending(self):
        key=str(uuid4())
        waits=[asyncio.Event() for _ in range(3)]
        entered=[asyncio.Event() for _ in range(3)]
        calls=[]
        truncated={"choices":[{"finish_reason":"length","message":{"content":"{\"guide\":"}}]}
        content={"title":"La caja","guide":"Perlita encontró una pequeña caja junto a la puerta. Gizmito decidió esperar y ambos descubrieron que contenía sus juguetes."}
        complete={"choices":[{"finish_reason":"stop","message":{"content":json.dumps(content)}}]}
        review={"answers":{"safety":{"choice":"safe"},"coherence":{"choice":"coherent"}}}
        class FakeExternal:
            def __init__(self,**kwargs):pass
            async def __aenter__(self):return self
            async def __aexit__(self,*args):pass
            async def post(self,url,**kwargs):
                idx=len(calls);calls.append(url);entered[idx].set()
                await waits[idx].wait()
                return httpx.Response(200,json=[truncated,complete,review][idx])
        with patch.object(providers.httpx,"AsyncClient",FakeExternal):
            task=asyncio.create_task(self.client.post("/api/stories",headers={"X-Operation-Id":key},json={
                "mode":"live","title":"La caja","premise":"Un secreto junto a la puerta de casa.",
                "genre":"storytelling","source_kind":"story","source_mode":"podcast"}))
            try:
                await asyncio.wait_for(entered[0].wait(),2)
                first=await self.state(key)
                self.assertEqual(first["stage"],"story")
                self.assertEqual(first["provider"],"Novita")
                self.assertFalse(task.done())
                await asyncio.sleep(.03)
                self.assertGreater((await self.state(key))["wait_elapsed_ms"],first["wait_elapsed_ms"])
                # A concurrent operation must not steal the first one's state.
                other=str(uuid4())
                demo=await self.client.post("/api/ideas",headers={"X-Operation-Id":other},json={"mode":"demo"})
                self.assertEqual(demo.status_code,200,demo.text)
                self.assertEqual((await self.state(other))["status"],"succeeded")
                self.assertEqual((await self.state(key))["status"],"running")
                duplicate=await self.client.post("/api/ideas",headers={"X-Operation-Id":key},json={"mode":"demo"})
                self.assertEqual(duplicate.status_code,409)
                waits[0].set()
                await asyncio.wait_for(entered[1].wait(),2)
                retry=await self.state(key)
                self.assertIn("Corrigiendo",retry["message"])
                self.assertIn("2 de 2",retry["detail"])
                waits[1].set()
                await asyncio.wait_for(entered[2].wait(),2)
                reviewing=await self.state(key)
                self.assertEqual(reviewing["stage"],"review")
                self.assertEqual(reviewing["provider"],"JEV")
                self.assertFalse(task.done())
                waits[2].set()
                response=await asyncio.wait_for(task,2)
                self.assertEqual(response.status_code,200,response.text)
                final=await self.state(key)
                self.assertEqual(final["status"],"succeeded")
                self.assertIsNone(final["provider"])
                self.assertEqual(final["http_status"],200)
                self.assertNotIn(content["guide"],json.dumps(final))
                self.assertNotIn("test-only",json.dumps(final))
            finally:
                for event in waits:event.set()
                if not task.done():await task

    async def test_failed_request_and_invalid_identifier(self):
        key=str(uuid4())
        response=await self.client.post("/api/stories",headers={"X-Operation-Id":key},json={})
        self.assertEqual(response.status_code,422)
        self.assertEqual((await self.state(key))["status"],"failed")
        self.assertEqual((await self.state(key))["http_status"],422)
        self.assertEqual((await self.client.post("/api/ideas",headers={"X-Operation-Id":"invalid"},json={"mode":"demo"})).status_code,422)
        self.assertEqual((await self.client.get("/api/operations/"+str(uuid4()))).status_code,404)
        response=await self.client.post("/api/ideas",json={"mode":"demo"})
        self.assertEqual(response.status_code,200)

    async def test_plan_create_refine_and_approve_report_actual_stages(self):
        key=str(uuid4())
        response=await self.client.post("/api/episodes",headers={"X-Operation-Id":key},json={
            "title":"Un relato de prueba","guide":"","mode":"demo","source_mode":"podcast","source_kind":"factual"})
        self.assertEqual(response.status_code,201,response.text)
        state=await self.state(key)
        self.assertEqual(state["status"],"succeeded")
        self.assertIn("demo",[event["stage"] for event in state["history"]])
        self.assertIn("save",[event["stage"] for event in state["history"]])
        base="/api/episodes/"+response.json()["id"]+"/plan/"
        for action,body in [("refine",{"expected_revision":1,"instruction":"Mejorar el ritmo y la claridad"}),("approve",{"expected_revision":2})]:
            key=str(uuid4())
            response=await self.client.post(base+action,headers={"X-Operation-Id":key},json=body)
            self.assertEqual(response.status_code,200,response.text)
            state=await self.state(key)
            self.assertEqual(state["status"],"succeeded")
            self.assertIn("save",[event["stage"] for event in state["history"]])
