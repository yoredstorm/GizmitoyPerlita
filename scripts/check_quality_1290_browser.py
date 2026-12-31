"""Verify actual private studio and operational-quality panel with synthetic telemetry."""
import asyncio,os,sys,tempfile,subprocess,time,urllib.request
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright
from app.director import Episode
from app.models import EpisodeRequest,CommentRequest
from app.storage import Store
from app import moderation

async def seed(tmp):
    st=Store(Path(tmp))
    ep=Episode(EpisodeRequest(title="Prueba calidad",guide="Tema preparado para el ensayo.",continuous_show=True),store=st)
    st.save_episode(ep)
    c=ep.add_comment(CommentRequest(name="Ana",text="¿Qué pasó?"))
    moderation.kick(ep)
    await ep.moderation_task
    for n in (120,180,240):
        st.record_trace(ep.id,"provider",{"provider":"JEV","model":"jev-latest","phase":"fixture","ms":n,
                         "status":"ok","attempts":1,"input_tokens":100,"output_tokens":5})
    await ep.step()
    return ep.id

URL="http://127.0.0.1:8767"
PASSWORD="test-only-quality-password"
with tempfile.TemporaryDirectory() as tmp:
    eid=asyncio.run(seed(tmp))
    env={**os.environ,"PODCAST_DATA_DIR":tmp,"NOVITA_API_KEY":"","JEV_API_KEY":"","ELEVENLABS_API_KEY":"",
         "PODCAST_REQUIRE_AUTH":"1","PODCAST_ADMIN_USER":"producer","PODCAST_ADMIN_PASSWORD":PASSWORD,
         "PODCAST_ALLOWED_ORIGIN":URL}
    server=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8767","--log-level","error"],env=env)
    try:
        for _ in range(100):
            try:urllib.request.urlopen(URL+"/healthz",timeout=1).close();break
            except OSError:time.sleep(.1)
        else:raise RuntimeError("Servidor no arrancó")
        with httpx.Client(base_url=URL,trust_env=False) as h:
            assert h.get("/api/episodes/"+eid+"/quality").status_code==401
            assert h.get("/").status_code==401
        with sync_playwright() as p:
            browser=p.chromium.launch(**({"executable_path":os.environ["CHROMIUM_EXECUTABLE"]} if os.getenv("CHROMIUM_EXECUTABLE") else {}),args=["--no-sandbox","--disable-dev-shm-usage"])
            for w,h in ((1440,900),(390,844)):
                ctx=browser.new_context(viewport={"width":w,"height":h},http_credentials={"username":"producer","password":PASSWORD})
                page=ctx.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                page.add_init_script(f"sessionStorage.setItem('gp-episode','{eid}');")
                page.goto(URL,wait_until="networkidle")
                page.wait_for_function("document.getElementById('metric-turns').textContent==='1'")
                if w<=760:
                    page.locator("#nav-more").click()
                    page.locator('button[data-view="engine"]').wait_for(state="visible")
                page.locator('button[data-view="engine"]').click()
                page.wait_for_function("document.getElementById('quality-status').textContent.includes('1 comentarios')")
                assert "Modo demo" in page.locator("#quality-status").inner_text()
                assert "Moderación desde recepción" in page.locator("#quality-audience").inner_text()
                page.get_by_text("Latencia por proveedor",exact=True).click()
                assert "240 ms" in page.locator("#quality-providers").inner_text()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                assert not errors,errors
                print(f"Calidad y autenticación en {w}x{h}: p90 JEV 240 ms sintéticos, sin desborde.",flush=True)
                ctx.close()
            browser.close()
    finally:server.terminate();server.wait(timeout=10)
