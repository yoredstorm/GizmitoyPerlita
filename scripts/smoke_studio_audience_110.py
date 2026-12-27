"""Real browser/audio-clock smoke test. Uses local ElevenLabs SFX
assets and a synthetic test-tone voice fixture; never calls a provider.
Requires Chromium, Playwright and FFmpeg.
"""
import os,sys,time,tempfile,subprocess,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    voice=Path(tmp)/"fixture.mp3"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=frequency=440:sample_rate=44100","-t","4","-c:a","libmp3lame",str(voice)],check=True)
    env=dict(os.environ);env.pop("NOVITA_API_KEY",None);env.pop("JEV_API_KEY",None)
    env.update(PODCAST_DATA_DIR=tmp,ELEVENLABS_API_KEY="test-placeholder",GP_FIXTURE=str(voice))
    code="""
import os,asyncio,uvicorn
from pathlib import Path
from app.main import app
from app import speech
async def mock_speech(text,plan):
    await asyncio.sleep(.05)
    n=len(text);d=4;align={"characters":list(text),"character_start_times_seconds":[i*d/n for i in range(n)],"character_end_times_seconds":[(i+1)*d/n for i in range(n)]}
    return speech.SpeechResult(Path(os.environ["GP_FIXTURE"]).read_bytes(),{"alignment":align,"normalized_alignment":None},d,n,50)
speech.synthesize=mock_speech
uvicorn.run(app,host="127.0.0.1",port=8767,log_level="error")
"""
    proc=subprocess.Popen([sys.executable,"-c",code],env=env,cwd=ROOT)
    try:
        for _ in range(50):
            try:urllib.request.urlopen("http://127.0.0.1:8767/api/config",timeout=1).close();break
            except Exception:time.sleep(.2)
        else:raise RuntimeError("No arrancó el servidor")
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH","/usr/bin/chromium"),args=["--no-sandbox","--disable-dev-shm-usage","--no-zygote"])
            page=browser.new_page(viewport={"width":1400,"height":1000})
            errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
            page.goto("http://127.0.0.1:8767/")
            page.wait_for_function("!document.getElementById('create').disabled")
            assert page.locator("#audience-mode").input_value()=="auto"
            page.locator("#genre").select_option("horror")
            assert "Sin producción" in page.locator("#audience-production-hint").inner_text()
            page.locator("#genre").select_option("casual")
            assert "Público simulado" in page.locator("#audience-production-hint").inner_text()
            page.locator("#audience-mode").select_option("live")
            page.locator("#guide").fill("Una breve charla divertida sobre los juguetes de Gizmito y Perlita.")
            page.locator("#audio-create").check()
            page.locator("#dynamic-create").uncheck()
            page.locator("#create").click()
            page.wait_for_function("!document.getElementById('play').disabled")
            page.locator("#play").click()
            page.wait_for_function("document.getElementById('scene-now').textContent.includes('Bienvenida') && document.getElementById('sound-live').textContent.includes('SEÑAL MEDIDA')",timeout=30000)
            assert page.locator(".host.audio-playing").count()==0
            assert "Público · bienvenida" in page.locator("#sound-live").inner_text()
            assert "Aplausos de bienvenida" in page.locator("#current-line").inner_text()
            page.wait_for_function("document.querySelectorAll('.host.audio-playing').length===1",timeout=8000)
            assert "ducking al 28%" in page.locator("[data-monitor=cues]").inner_text()
            assert "Señal medida" in page.locator("[data-monitor=cues]").inner_text()
            eid=page.evaluate("sessionStorage.getItem('gp-episode')")
            data=page.request.get("http://127.0.0.1:8767/api/episodes/"+eid).json()
            assert data["config"]["audience_mode"]=="live"
            first=data["turns"][0]
            assert first["sound_cues"][0]["category"]=="audience_open"
            assert next(e for e in first["timeline"] if e["channel"]=="main")["start_ms"]==1100
            page.locator("#play").click()
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
            assert not errors,errors
            print("Chromium: real decoded applause, measured signal before voice, ducking, one speaking host, persisted format, mobile")
            browser.close()
    finally:
        proc.terminate()
        try:proc.wait(timeout=5)
        except subprocess.TimeoutExpired:proc.kill()
