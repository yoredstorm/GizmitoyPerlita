"""Optional browser smoke test with mocked TTS. Needs Playwright, FFmpeg and Chromium.
Set CHROMIUM_PATH to use a system binary; no credentials or billable calls.
Run from any directory with python scripts/smoke_browser_scene.py.
"""
import os,sys,time,tempfile,subprocess,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]

with tempfile.TemporaryDirectory() as tmp:
    for name,seconds in (("main",3.5),("side",1.0)):
        subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-f","lavfi","-i","anullsrc=r=44100:cl=mono","-t",str(seconds),"-c:a","libmp3lame",str(Path(tmp)/f"{name}.mp3")],check=True)
    env=os.environ.copy()
    # Never issue paid model requests from the browser smoke test.
    env.pop("NOVITA_API_KEY",None);env.pop("JEV_API_KEY",None)
    env.update({"PODCAST_DATA_DIR":tmp,"ELEVENLABS_API_KEY":"test-placeholder","GP_FIXTURES":tmp})
    server="""
import os,asyncio
import uvicorn
from pathlib import Path
from app.main import app
from app import speech
async def mock_speech(text,plan):
    await asyncio.sleep(.15)
    name,duration=("side",1.0) if len(text)<40 else ("main",3.5)
    n=len(text);a={"characters":list(text),"character_start_times_seconds":[i*duration/n for i in range(n)],"character_end_times_seconds":[(i+1)*duration/n for i in range(n)]}
    return speech.SpeechResult((Path(os.environ["GP_FIXTURES"])/(name+".mp3")).read_bytes(),{"alignment":a,"normalized_alignment":None},duration,n,150)
speech.synthesize=mock_speech
uvicorn.run(app,host="127.0.0.1",port=8765,log_level="error")
"""
    proc=subprocess.Popen([sys.executable,"-c",server],env=env,cwd=ROOT)
    try:
        for i in range(40):
            try:urllib.request.urlopen("http://127.0.0.1:8765/api/config",timeout=1).close();break
            except Exception:time.sleep(.2)
        else:raise RuntimeError("startup failed")
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox","--disable-dev-shm-usage","--no-zygote"])
            for genre,kind in (("horror","Interrupción"),("comedy","Réplica")):
                page=browser.new_page(viewport={"width":1440,"height":1000},device_scale_factor=1)
                errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
                page.goto("http://127.0.0.1:8765/")
                page.wait_for_function("!document.getElementById('audio-create').disabled")
                page.locator("#genre").select_option(genre);page.locator("#audio-create").check()
                page.locator("#create").click();page.wait_for_function("!document.getElementById('play').disabled")
                page.locator("#play").click()
                page.wait_for_function("!document.getElementById('scene-controls').hidden && document.getElementById('scene-position').value>0",timeout=20000)
                assert page.locator("#timeline").is_visible()
                assert page.locator("#audio-monitor").is_visible()
                assert page.locator("#audio-monitor canvas").count()==5
                assert "Turno" in page.locator("[data-monitor=title]").inner_text()
                assert "Propuestos" in page.locator("[data-monitor=counts]").inner_text()
                assert kind in page.locator("#timeline").inner_text()
                page.wait_for_function(f"document.getElementById('scene-now').textContent==={kind!r}",timeout=10000)
                assert page.locator(".host.audio-playing").count()==1
                page.locator("#play").click()
                before=page.locator("#scene-position").evaluate("(e)=>e.value")
                time.sleep(.4)
                after=page.locator("#scene-position").evaluate("(e)=>e.value")
                assert abs(after-before)<.15,(before,after)
                page.locator("#play").click()
                page.wait_for_function("document.getElementById('scene-now').textContent==='Narración retomada'",timeout=10000)
                assert page.locator(".host.audio-playing").count()==1
                page.wait_for_function("document.querySelectorAll('.turn').length>=3",timeout=15000)
                page.locator("#play").click()
                page.wait_for_function("!document.getElementById('step').disabled",timeout=10000)
                page.locator(".turn").nth(1).click()
                assert kind in page.locator("#timeline").inner_text()
                page.set_viewport_size({"width":390,"height":844})
                assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth"),"mobile overflow"
                page.get_by_role("button",name="Personajes",exact=True).click()
                page.locator("#profile-perlita input[name=interruptions]").wait_for()
                page.locator("#profile-perlita input[name=interruptions]").fill("0.55")
                page.locator("#profile-perlita button[type=submit]").click()
                page.locator("#profile-perlita").get_by_text("Hermana menor · Ficha v2" if genre=="horror" else "Hermana menor · Ficha v3").wait_for()
                assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
                assert not errors,errors
                print("Browser passed:",genre,"scene, prefetch, audio channels, pause/resume, timeline, profile, mobile",flush=True)
                page.close()
            page=browser.new_page(viewport={"width":1440,"height":1000})
            errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
            source="La puerta del corredor estaba cerrada. La llave azul estaba sobre la mesa. "+"Cada vez que se acercaban, escuchaban un ruido diferente y se quedaban quietos. "*12+"El secreto estaba en la caja. Fin del relato."
            page.goto("http://127.0.0.1:8765/")
            page.locator("#guide").fill(source)
            assert page.locator("#source-advice").is_visible()
            page.locator("#source-mode").select_option("story_read")
            page.locator("#narrator").select_option("gizmito")
            page.locator("#genre").select_option("horror")
            assert not page.locator("#turns-option").is_visible()
            assert not page.locator("#source-advice").is_visible()
            page.locator("#create").click()
            page.wait_for_function("!document.getElementById('step').disabled")
            def next_turn():
                before=page.locator(".turn").count()
                page.locator("#step").click()
                page.wait_for_function(f"document.querySelectorAll('.turn').length==={before+1}")
            next_turn();next_turn()
            assert page.locator("#story-source").is_visible()
            assert "Fragmento original 1" in page.locator("#story-source").inner_text()
            before=page.locator("#progress-label").inner_text()
            page.locator("#comment-name").fill("Carlos")
            page.locator("#comment-text").fill("¡Qué misterio!")
            page.locator("#send-comment").click()
            page.get_by_text("Pendiente",exact=True).wait_for()
            next_turn();next_turn()
            assert page.locator("#progress-label").inner_text()==before
            for _ in range(20):
                if page.locator("#step").is_disabled():break
                next_turn()
            page.wait_for_function("document.getElementById('story-progress').textContent.includes('100%')")
            eid=page.evaluate("sessionStorage.getItem('gp-episode')")
            result=page.request.get("http://127.0.0.1:8765/api/episodes/"+eid).json()
            narration=[t for t in result["turns"] if t.get("story")]
            assert " ".join(" ".join(t["dialogue"]["text"] for t in narration).split())==" ".join(source.split())
            assert all(t["speaker"]=="gizmito" for t in narration)
            assert result["comments"][0]["status"]=="answered"
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
            assert not errors,errors
            print("Browser passed: story source selection, fixed narrator, original text, progress, chat and mobile",flush=True)
            page.close()
            page=browser.new_page(viewport={"width":1440,"height":1000})
            errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
            page.goto("http://127.0.0.1:8765/")
            page.locator("#source-mode").select_option("podcast")
            page.locator("#source-kind").select_option("factual")
            page.locator("#title").fill("El Niño y el calor en Perú")
            page.locator("#guide").fill("")
            page.locator("#create").click()
            page.locator("#plan-panel").wait_for()
            assert page.locator("#play").is_disabled()
            assert page.locator("#podcast-rhythm").input_value()=="dynamic"
            assert page.locator("#podcast-execution").input_value()=="scripted"
            assert page.locator(".script-line").count()==16
            page.locator(".script-line textarea").first.fill("Hoy conversaremos con calma sobre este tema.")
            assert page.locator("#plan-approve").is_disabled()
            page.locator("#plan-save").click()
            page.wait_for_function("!document.getElementById('plan-approve').disabled")
            page.locator("#plan-approve").click()
            page.wait_for_function("!document.getElementById('step').disabled")
            for i in range(16):
                page.locator("#step").click()
                page.wait_for_function(f"document.querySelectorAll('.turn').length==={i+1}")
            eid=page.evaluate("sessionStorage.getItem('gp-episode')")
            result=page.request.get("http://127.0.0.1:8765/api/episodes/"+eid).json()
            assert result["status"]=="finished"
            assert result["plan_progress"]["gizmito_lines"]==result["plan_progress"]["perlita_lines"]==8
            assert result["turns"][0]["dialogue"]["text"]=="Hoy conversaremos con calma sobre este tema."
            assert page.locator("#episode-delivery").is_visible()
            assert "Hoy conversaremos con calma sobre este tema." in page.locator("#final-transcript").input_value()
            assert not page.locator("#download-txt").is_disabled()
            assert page.locator("#download-mp3").is_disabled()
            assert page.locator("#download-live-mix").is_disabled()
            with page.expect_download() as saved:
                page.locator("#download-txt").click()
            assert "Hoy conversaremos con calma sobre este tema." in saved.value.path().read_text(encoding="utf-8-sig")
            page.on("dialog",lambda dialog:dialog.accept())
            page.locator("#complete-voices").click()
            page.wait_for_function("!document.getElementById('download-mp3').disabled",timeout=30000)
            for button,suffix in (("download-mp3","-limpio.mp3"),("download-live-mix","-en-vivo.mp3")):
                with page.expect_download(timeout=30000) as audio:
                    page.locator("#"+button).click()
                assert audio.value.suggested_filename.endswith(suffix)
                assert audio.value.path().stat().st_size>1000
                page.wait_for_function("!document.getElementById('download-mp3').disabled")
            print("Browser passed: cached voices and both MP3 downloads",flush=True)
            page.set_viewport_size({"width":390,"height":844})
            page.locator("#plan-panel summary").first.click()
            assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth"),"podcast mobile overflow"
            assert not errors,errors
            print("Browser passed: title-only editorial plan, edit, approval, exact delivery, balance and mobile",flush=True)
            page.close()
            # Simulate configured providers on the UI only. The episode created
            # below is deliberately demo; the reuse action must not call AI
            # until the operator clicks Preparar episodio.
            page=browser.new_page(viewport={"width":1280,"height":900})
            errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
            def available(route):
                response=route.fetch();config=response.json()
                config.update(live_available=True,novita_configured=True,jev_configured=True)
                route.fulfill(response=response,json=config)
            page.route("**/api/config",available)
            page.goto("http://127.0.0.1:8765/")
            page.wait_for_function("!document.getElementById('create').disabled")
            assert page.locator("#mode").input_value()=="live"
            page.locator("#mode").select_option("demo")
            assert "ENSAYO SIN IA" in page.locator("#mode-note").inner_text()
            page.locator("#source-mode").select_option("podcast")
            page.locator("#source-kind").select_option("story")
            page.locator("#genre").select_option("horror")
            page.locator("#title").fill("Tres pares de patas")
            page.locator("#guide").fill(source)
            page.locator("#podcast-execution").select_option("autonomous")
            assert "sin IA" in page.locator("#execution-hint").inner_text()
            page.locator("#create").click()
            page.locator("#plan-use-ai").wait_for()
            assert "conversación autónoma" in page.locator("#plan-heading").inner_text()
            assert "ENSAYO SIN IA" in page.locator(".plan-review").inner_text()
            old=page.evaluate("sessionStorage.getItem('gp-episode')")
            page.locator("#plan-use-ai").click()
            page.wait_for_function("document.getElementById('mode').value==='live' && !document.getElementById('create').disabled")
            assert page.locator("#title").input_value()=="Tres pares de patas"
            assert page.locator("#guide").input_value()==source
            assert page.locator("#source-kind").input_value()=="story"
            assert page.locator("#genre").input_value()=="horror"
            assert page.locator("#voice-direction").input_value()=="expressive"
            assert page.locator("#podcast-rhythm").input_value()=="dynamic"
            assert page.locator("#podcast-execution").input_value()=="autonomous"
            assert page.evaluate("sessionStorage.getItem('gp-episode')") is None
            assert page.request.get("http://127.0.0.1:8765/api/episodes/"+old).status==200
            assert not errors,errors
            print("Browser passed: real AI default, demo warning, reusing original story and settings without model calls",flush=True)
            page.close()
            # A provider format failure must stay visible and preserve all
            # editorial input; the operator can retry without typing it again.
            page=browser.new_page(viewport={"width":1280,"height":900})
            errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
            page.route("**/api/config",available)
            def invalid_plan(route):
                time.sleep(.25)
                route.fulfill(status=502,json={"detail":"Novita respondió, pero bloque 2, Perlita, intervención: falta texto"})
            page.route("**/api/episodes",invalid_plan)
            page.goto("http://127.0.0.1:8765/")
            page.wait_for_function("!document.getElementById('create').disabled")
            page.locator("#source-mode").select_option("podcast")
            page.locator("#source-kind").select_option("story")
            page.locator("#title").fill("Tres pares de patas")
            page.locator("#guide").fill(source)
            page.locator("#create").click()
            page.get_by_text("Novita respondió, pero bloque 2, Perlita, intervención: falta texto",exact=True).wait_for()
            assert page.locator("#guide").input_value()==source
            assert page.locator("#title").input_value()=="Tres pares de patas"
            assert page.locator("#mode").input_value()=="live"
            assert not page.locator("#create").is_disabled()
            assert page.evaluate("sessionStorage.getItem('gp-episode')") is None
            assert not errors,errors
            print("Browser passed: precise provider-format error, preserved inputs, retry enabled and no partial episode",flush=True)
            page.close()
            # Regression: the actual report was FREE GUIDE, not a podcast plan.
            page=browser.new_page(viewport={"width":1440,"height":900})
            requests=[];errors=[];warmups=[]
            page.on("request",lambda req:requests.append((req.method,req.url)))
            page.on("pageerror",lambda err:errors.append(str(err)))
            def record_buffer(res):
                if res.request.method=="GET" and res.url.endswith("/buffer") and res.ok:
                    warmups.append(res.json())
            page.on("response",record_buffer)
            page.goto("http://127.0.0.1:8765/")
            page.locator("#source-mode").select_option("guide")
            page.locator("#title").fill("Perlita la berrinchuda")
            page.locator("#guide").fill("Perlita tiene muchos juguetes y no quiere prestarle ninguno a Gizmito, pero en el fondo se quieren mucho.")
            page.locator("#audio-create").check()
            page.locator("#create").click()
            page.wait_for_function("!document.getElementById('play').disabled")
            page.locator("#play").click()
            page.wait_for_function("document.querySelectorAll('.turn').length>=1",timeout=30000)
            assert any(s["warmup_ready"] and s["ready_turns"]>=3 for s in warmups),warmups
            assert page.locator("#buffer-heading").inner_text()=="RESERVA DE EMISIÓN"
            page.wait_for_function("document.querySelectorAll('.turn').length>=2",timeout=30000)
            eid=page.evaluate("sessionStorage.getItem('gp-episode')")
            path="http://127.0.0.1:8765/api/episodes/"+eid
            cur=page.request.get(path).json()
            assert cur["config"]["source_mode"]=="guide"
            assert all(t["prefetched"] and t["audio"] for t in cur["turns"])
            assert not any(m=="POST" and (u==path+"/prepare" or u==path+"/step" or u.endswith("/audio")) for m,u in requests),requests
            assert not errors,errors
            print("Browser passed: free guide, strict pre-roll, no legacy prepare/step or on-demand audio",flush=True)
            page.close()
            # Podcast auto mode uses rolling reserve, not the legacy
            # one-turn prepare. The audio is mocked; browser uses real playback.
            page=browser.new_page(viewport={"width":1440,"height":900})
            errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
            page.goto("http://127.0.0.1:8765/")
            page.locator("#source-mode").select_option("podcast")
            page.locator("#source-kind").select_option("topic")
            page.locator("#title").fill("Programa con reserva")
            page.locator("#audio-create").check()
            page.locator("#create").click();page.locator("#plan-approve").wait_for()
            page.locator("#plan-approve").click()
            page.wait_for_function("!document.getElementById('play').disabled")
            page.locator("#play").click()
            page.wait_for_function("document.getElementById('buffer-heading').textContent==='RESERVA DE EMISIÓN' && document.querySelectorAll('.turn').length>=1",timeout=30000)
            eid=page.evaluate("sessionStorage.getItem('gp-episode')")
            path="http://127.0.0.1:8765/api/episodes/"+eid
            status=page.request.get(path+"/buffer").json()
            assert status["kind"]=="queue" and status["text_turns"]>=2,status
            # Comment may be posted while playback/production is active.
            page.locator("#comment-name").fill("Ana")
            page.locator("#comment-text").fill("¡Qué interesante!")
            page.locator("#send-comment").click()
            page.wait_for_function("document.querySelectorAll('.turn').length>=5",timeout=35000)
            cur=page.request.get(path).json()
            assert cur["plan_progress"]["lines_delivered"]>=2
            assert all(t.get("audio") for t in cur["turns"])
            page.locator("#play").click()
            page.wait_for_function("!document.getElementById('step').disabled",timeout=15000)
            paused=page.request.get(path+"/buffer").json()
            assert not paused["active"],paused
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
            assert not errors,errors
            print("Browser passed: rolling podcast pre-roll, ready audio, comments, pause, mobile",flush=True)
            page.close()
            browser.close()
    finally:
        proc.terminate();proc.wait(timeout=5)
