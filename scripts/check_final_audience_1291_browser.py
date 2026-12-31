"""Default studio UI: finite audience wait and automatic closing, no policy save."""
import os
from playwright.sync_api import sync_playwright
URL=os.getenv("PODCAST_TEST_URL","http://127.0.0.1:8765/")
with sync_playwright() as p:
    browser=p.chromium.launch(**({"executable_path":os.environ["CHROMIUM_EXECUTABLE"]} if os.getenv("CHROMIUM_EXECUTABLE") else {}),args=["--no-sandbox","--disable-dev-shm-usage"])
    page=browser.new_page(viewport={"width":390,"height":844});errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(URL,wait_until="networkidle")
    page.wait_for_function("!document.getElementById('create').disabled")
    page.locator('button[data-view="studio"]').click()
    page.locator("#mode").select_option("demo")
    page.locator("#title").fill("Última ronda")
    page.locator("#guide").fill("Una gotera cayó en un colador y luego dejó de llover.")
    page.locator("#create").click()
    page.wait_for_function("!document.getElementById('workspace-live').hidden")
    eid=page.evaluate("sessionStorage.getItem('gp-episode')")
    path=URL.rstrip("/")+"/api/episodes/"+eid
    policy=page.request.get(path+"/show").json()["show"]["producer_policy"]
    assert policy["close_when_empty"] is True and policy["close_grace_seconds"]==15,policy
    assert page.locator("#producer-auto-close").is_checked()
    if page.locator("#player-expand").is_visible():page.locator("#player-expand").click()
    page.locator("#speed").select_option("fast")
    if page.locator("#player-expand").is_visible():page.keyboard.press("Escape")
    page.locator("#play").click()
    page.wait_for_function("document.getElementById('show-phase').textContent.includes('cierre en')",timeout=70000)
    first=page.request.get(path+"/show").json()["show"];assert 0<first["final_idle_remaining"]<=15,first
    page.wait_for_function("document.getElementById('show-phase').textContent.includes('cierre en') && !document.getElementById('show-phase').textContent.includes('15 s')",timeout=8000)
    print("Cuenta regresiva final visible sin guardar preferencias.",flush=True)
    page.wait_for_function("document.getElementById('on-air-lamp').textContent==='FINALIZADO'",timeout=40000)
    final=page.request.get(path).json()
    assert final["status"]=="finished" and final["turns"][-1]["action"]=="outro"
    assert sum(t["action"]=="outro" for t in final["turns"])==1
    assert any(d["kind"]=="auto_close" for d in final["show"]["producer_decisions"])
    assert not errors,errors
    browser.close()
    print("Cabina móvil: termina por sí sola con una única despedida, sin comentarios.",flush=True)
