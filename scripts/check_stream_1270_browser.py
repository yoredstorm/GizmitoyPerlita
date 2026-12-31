"""Two real Chromium listeners during a long wait; demo only, no billable providers.
Run with PYTHONPATH=. CHROMIUM_EXECUTABLE=... python scripts/check_stream_1270_browser.py
"""
import os,sys,time,tempfile,subprocess,urllib.request
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
URL="http://127.0.0.1:8766"
WAIT=int(os.getenv("PODCAST_TEST_WAIT_SECONDS","65"))
with tempfile.TemporaryDirectory() as tmp:
    env={**os.environ,"PODCAST_DATA_DIR":tmp,"NOVITA_API_KEY":"","JEV_API_KEY":"","ELEVENLABS_API_KEY":"offline-test"}
    server="""
from app.main import app,broadcasts
from app import speech,stream_audio
import uvicorn
raw,seconds=stream_audio.quiet_packet()
async def synth(text,plan):
    n=len(text);a={"characters":list(text),"character_start_times_seconds":[i*seconds/n for i in range(n)],"character_end_times_seconds":[(i+1)*seconds/n for i in range(n)]}
    return speech.SpeechResult(raw,{"alignment":a,"normalized_alignment":None},seconds,n,0)
speech.synthesize=synth
@app.post("/__test/drop/{eid}")
async def drop(eid:str):
    job=broadcasts[eid]
    count=len(job.subscribers)
    for q in list(job.subscribers):q.put_nowait(None)
    return {"listeners":count}
app.router.routes.insert(0,app.router.routes.pop())
uvicorn.run(app,host="127.0.0.1",port=8766,log_level="error")
"""
    proc=subprocess.Popen([sys.executable,"-c",server],env=env,cwd=ROOT)
    try:
        for _ in range(100):
            try:urllib.request.urlopen(URL+"/api/config",timeout=1).close();break
            except OSError:time.sleep(.1)
        else:raise RuntimeError("No arrancó el servidor")
        with httpx.Client(base_url=URL,timeout=20,trust_env=False) as api:
            def post(path,body=None):
                r=api.post(path,json=body);r.raise_for_status();return r.json()
            ep=post("/api/episodes",{"title":"Primer tema","guide":"La gotera cayó en el colador.","mode":"demo","source_mode":"story_read",
                      "audio_enabled":True,"prefetch_enabled":True,"continuous_show":True,"audience_intelligence":True,"audience_break_seconds":0})
            path="/api/episodes/"+ep["id"]
            api.patch(path+"/show/program",json={"policy":{"close_when_empty":False}}).raise_for_status()
            post(path+"/broadcast/start")
            def until(predicate,timeout=40):
                end=time.monotonic()+timeout
                while time.monotonic()<end:
                    state=api.get(path+"/broadcast").json()
                    show=api.get(path+"/show").json()
                    if predicate(state,show):return state
                    if state["state"]=="error":raise AssertionError(state)
                    time.sleep(.25)
                raise AssertionError((state,show))
            with sync_playwright() as p:
                browser=p.chromium.launch(**({"executable_path":os.environ["CHROMIUM_EXECUTABLE"]} if os.getenv("CHROMIUM_EXECUTABLE") else {}),args=["--no-sandbox","--disable-dev-shm-usage","--autoplay-policy=no-user-gesture-required"])
                errors=[];requests={}
                def listener():
                    page=browser.new_page(viewport={"width":1366,"height":900})
                    page.on("pageerror",lambda e:errors.append(str(e)))
                    requests[page]=0
                    def record(r):
                        if r.url.endswith("/broadcast/stream"):requests[page]+=1
                    page.on("request",record)
                    page.add_init_script(f"sessionStorage.setItem('gp-episode','{ep['id']}');")
                    page.goto(URL,wait_until="domcontentloaded")
                    page.wait_for_function("!document.getElementById('server-listen').disabled",timeout=20000)
                    page.locator("#live-tab-production").click()
                    page.locator("#server-listen").click()
                    try:page.wait_for_function("document.getElementById('server-player').currentTime>0.2",timeout=22000)
                    except Exception:
                        print("Browser media:",page.evaluate("""()=>{const a=document.getElementById('server-player');return {src:a.src,ready:a.readyState,network:a.networkState,paused:a.paused,time:a.currentTime,error:a.error&&[a.error.code,a.error.message],mp3:a.canPlayType('audio/mpeg'),status:document.getElementById('server-listener-status').textContent,stream:document.getElementById('server-state').textContent}}"""),"Server:",api.get(path+"/broadcast").json(),"errors",errors,flush=True)
                        raise
                    return page
                a=listener()
                initial=until(lambda s,h:h["show"]["waiting"] and s["state"]=="on_air" and s["current_turn"] is None)
                t0=a.locator("#server-player").evaluate("a=>a.currentTime")
                print("Primer oyente y ronda de audiencia activos.",flush=True)
                # Join during the long idle interval, not at a story boundary.
                time.sleep(max(1,WAIT-10))
                b=listener();before_b=b.locator("#server-player").evaluate("a=>a.currentTime")
                time.sleep(10)
                state=until(lambda s,h:s["wait_seconds"]>=initial["wait_seconds"]+WAIT-2 and s["listeners"]>=2)
                t1=a.locator("#server-player").evaluate("a=>a.currentTime")
                b1=b.locator("#server-player").evaluate("a=>a.currentTime")
                assert t1-t0>WAIT-8,(t0,t1,state)
                assert b1>before_b+5,(before_b,b1)
                assert state["underruns"]==initial["underruns"],state
                print(f"Espera real ~{WAIT}s: ambos reproductores avancen sin recargar; servidor {state['wait_seconds']}s.",flush=True)
                comment=post(path+"/comments",{"name":"Ana","text":"¿Qué pasó con el colador?"})
                until(lambda s,h:any(c["id"]==comment["id"] and c["status"]=="answered" for c in h["comments"]) and s["current_turn"] is None)
                post(path+"/show/topics",{"title":"Segundo tema","guide":"Una mochila azul quedó al lado del árbol.","source_kind":"story"})
                until(lambda s,h:h["show"]["topic_index"]==1 and h["show"]["waiting"] and s["current_turn"] is None)
                assert a.locator("#server-player").evaluate("a=>a.currentTime")>t1
                assert b.locator("#server-player").evaluate("a=>a.currentTime")>b1
                # Drop one listener's media request; the next stream is opened
                # at the current live clock, never restarting the episode.
                previous={page:requests[page] for page in (a,b)}
                drop=post("/__test/drop/"+ep["id"])
                assert drop["listeners"]>=2,drop
                for page in (a,b):
                    deadline=time.monotonic()+35
                    while requests[page]<=previous[page] and time.monotonic()<deadline:page.wait_for_timeout(250)
                    assert requests[page]>previous[page],"No se abrió una nueva conexión HTTP"
                    page.wait_for_function("document.getElementById('server-player').currentTime>0.2 && !document.getElementById('server-player').paused",timeout=20000)
                until(lambda s,h:s["listeners"]>=2)
                print("Corte HTTP real de los dos oyentes y conexión nueva verificados.",flush=True)
                post(path+"/show/finish")
                until(lambda s,h:s["state"]=="finished")
                final=api.get(path).json();indices=[t["index"] for t in final["turns"]]
                assert indices==list(range(1,len(indices)+1));assert all(t["airing_completed_at"] for t in final["turns"])
                assert not errors,errors
                browser.close()
                print("Continuidad de comentarios, tema 2, reconexión y cierre sin duplicar turnos.",flush=True)
    finally:proc.terminate();proc.wait(timeout=10)
