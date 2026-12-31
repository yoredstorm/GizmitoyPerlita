"""Real Chromium over an isolated demo server. Fixture values, no billed API calls.
The companion fixture is created in a temporary SQLite directory by this script.
"""
import asyncio
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request
from playwright.sync_api import sync_playwright
from app import costs
from app.director import Episode
from app.models import EpisodeRequest, AudioMetadata
from app.storage import Store

async def fixture(directory):
    store=Store(Path(directory))
    ep=Episode(EpisodeRequest(title="Ensayo de costos",guide="Una gotera cae junto a la ventana.",mode="demo",prefetch_enabled=False),store=store)
    store.save_episode(ep)
    turn=await ep.step()
    turn.audio=AudioMetadata(audio_url="/fixture.mp3",alignment_url="/fake",voice_id="fixture",model_id="eleven_v4",
                             duration_seconds=180,character_count=10000,latency_ms=0,bytes=0,created_at=turn.created_at)
    turn.timeline_duration_ms=180000;turn.dialogue_join_next=True
    store.save_episode(ep)
    for data in (
        {"provider":"Novita","model":costs.NOVITA_MODEL,"input_tokens":1000000,"output_tokens":100000,"cached_input_tokens":200000},
        {"provider":"JEV","model":"jev-latest","input_tokens":1000000,"output_tokens":10},
        {"provider":"ElevenLabs","model":"eleven_v4","characters":20000,"character_cost":16000,"http_status":200},
    ):
        store.record_trace(ep.id,"provider",{"status":"ok","attempts":1,"ms":10,"phase":"fixture",**data})
    return ep.id

with tempfile.TemporaryDirectory() as tmp:
    eid=asyncio.run(fixture(tmp))
    env={**os.environ,"PODCAST_DATA_DIR":tmp,"NOVITA_API_KEY":"","JEV_API_KEY":"","ELEVENLABS_API_KEY":""}
    for k in list(env):
        if k.startswith("PODCAST_RATE_"):env.pop(k)
    server=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8765","--log-level","error"],env=env)
    try:
        for _ in range(100):
            try:urllib.request.urlopen("http://127.0.0.1:8765/api/config",timeout=1).close();break
            except OSError:time.sleep(.1)
        else:raise RuntimeError("Demo no disponible")
        with sync_playwright() as p:
            browser=p.chromium.launch(**({"executable_path":os.environ["CHROMIUM_EXECUTABLE"]} if os.getenv("CHROMIUM_EXECUTABLE") else {}),args=["--no-sandbox","--disable-dev-shm-usage"])
            for width,height in ((1440,900),(390,844),(320,700)):
                page=browser.new_page(viewport={"width":width,"height":height});errors=[]
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.add_init_script(f"sessionStorage.setItem('gp-episode','{eid}');")
                page.goto("http://127.0.0.1:8765/",wait_until="networkidle")
                page.wait_for_function("document.getElementById('metric-turns').textContent==='1'")
                if width<=760:
                    page.locator("#nav-more").click()
                    page.locator('button[data-view="engine"]').wait_for(state="visible")
                page.locator('button[data-view="engine"]').click()
                page.wait_for_function("document.getElementById('cost-total').textContent==='$2.0032'")
                assert page.locator("#cost-projected").text_content()=="$40.064"
                assert len(page.locator("#cost-providers .cost-provider").all())==3
                page.locator("#cost-minutes").fill("30")
                assert page.locator("#cost-projected").text_content()=="$20.032"
                assert "100" in page.locator("#cost-providers").text_content()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                page.locator("#cost-refresh").click()
                assert not errors,errors
                print(f"Costos {width}x{height}: USD 2.0032 acumulado, 40.064/h, 20.032/30min; sin desborde.")
                page.close()
            browser.close()
    finally:
        server.terminate();server.wait(timeout=10)
