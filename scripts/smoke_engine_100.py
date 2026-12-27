"""Browser + station smoke with local MP3 and mocked TTS; no billable requests."""
import os,sys,time,tempfile,subprocess,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    env=os.environ.copy()
    env.pop("NOVITA_API_KEY",None);env.pop("JEV_API_KEY",None)
    env.update(PODCAST_DATA_DIR=tmp,ELEVENLABS_API_KEY="test-placeholder")
    server="""
from app.main import app
from app import speech,soundstage
import asyncio,uvicorn
raw=soundstage.asset_path("rain_01").read_bytes()
seconds=soundstage.catalog()["rain_01"]["duration_ms"]/1000
async def mock(text,plan):
    await asyncio.sleep(.02)
    n=len(text);a={"characters":list(text),"character_start_times_seconds":[i*seconds/n for i in range(n)],"character_end_times_seconds":[(i+1)*seconds/n for i in range(n)]}
    return speech.SpeechResult(raw,{"alignment":a,"normalized_alignment":None},seconds,n,20)
speech.synthesize=mock
uvicorn.run(app,host="127.0.0.1",port=8766,log_level="error")
"""
    proc=subprocess.Popen([sys.executable,"-c",server],env=env,cwd=ROOT)
    try:
        url="http://127.0.0.1:8766"
        for i in range(50):
            try:urllib.request.urlopen(url+"/api/config",timeout=1).close();break
            except OSError:time.sleep(.2)
        else:raise RuntimeError("Servidor no arrancó")
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or "/usr/bin/chromium",args=["--no-sandbox","--disable-dev-shm-usage"])
            page=browser.new_page(viewport={"width":1350,"height":950})
            errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(url)
            page.wait_for_function("document.querySelector('#sfx-count').textContent.includes('120')")
            page.locator("#audio-create").check()
            page.locator("#create").click()
            page.wait_for_function("!document.querySelector('#server-start').disabled")
            page.locator("details.audio-mixer").nth(0).locator("summary").click()
            page.locator("#sfx-category").select_option("applause")
            assert page.locator("#sfx-variant option").count()==4
            page.locator("details.audio-mixer").nth(1).locator("summary").click()
            page.locator("#server-start").click()
            page.wait_for_function("!document.querySelector('#server-pause').disabled")
            eid=page.evaluate("sessionStorage.getItem('gp-episode')")
            path=url+"/api/episodes/"+eid
            page.wait_for_function("document.querySelector('#server-state').textContent.includes('Al aire')",timeout=25000)
            assert page.locator("#play").is_disabled()
            page.locator("#server-listen").click()
            page.wait_for_function("!document.querySelector('#server-player').hidden")
            page.close()
            # The station belongs to the server, not the browser page.
            page=browser.new_page()
            page.goto(url)
            active=page.request.get(path+"/broadcast").json()
            assert active["state"] in {"on_air","warming","recovering"},active
            assert page.request.get(path+"/broadcast").json()["state"]!="idle"
            assert page.request.post(path+"/buffer/step",data={"expected_index":1}).status==409
            assert page.request.post(path+"/broadcast/pause").json()["state"]=="paused"
            assert not errors,errors
            browser.close()
        print("Browser: biblioteca 120, 4 variantes, estación autónoma, escucha y bloqueo del transporte validados.")
    finally:
        proc.terminate();proc.wait(timeout=5)
