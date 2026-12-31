"""Mobile studio comment form: directed solo answers, optional both, final close."""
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
    page.locator("#title").fill("Ronda selectiva")
    page.locator("#guide").fill("Una gotera cayó en un colador y luego dejó de llover.")
    page.locator("#create").click()
    page.wait_for_function("!document.getElementById('workspace-live').hidden")
    eid=page.evaluate("sessionStorage.getItem('gp-episode')")
    path=URL.rstrip("/")+"/api/episodes/"+eid
    if page.locator("#player-expand").is_visible():page.locator("#player-expand").click()
    page.locator("#speed").select_option("fast")
    if page.locator("#player-expand").is_visible():page.keyboard.press("Escape")
    page.locator("#play").click()
    page.wait_for_function("document.getElementById('show-phase').textContent.includes('cierre en')",timeout=70000)
    def ask(name,message,expected,count):
        page.locator("#comment-name").fill(name)
        page.locator("#comment-text").fill(message)
        page.locator("#send-comment").click()
        row=page.locator("#comments .comment").filter(has_text=name)
        row.get_by_text("Atendido",exact=True).wait_for(timeout=20000)
        row.get_by_text("Respondió:",exact=False).wait_for(timeout=10000)
        assert expected in row.inner_text(),row.inner_text()
        ep=page.request.get(path).json()
        c=next(x for x in ep["comments"] if x["name"]==name)
        replies=[t for t in ep["turns"] if t["comment_id"]==c["id"]]
        assert len(replies)==count,(c,replies)
        assert c["status"]=="answered"
        return [t["speaker"] for t in replies]
    assert ask("Ana","Quiero que Gizmo conteste: ¿qué pasó?","Respondió: Gizmito · 1 de 1",1)==["gizmito"]
    assert ask("Luis","Perlita, ¿qué opinas?","Respondió: Perlita · 1 de 1",1)==["perlita"]
    assert set(ask("Caro","Para ambos, ¿qué opinan?","2 de 2",2))=={"gizmito","perlita"}
    page.wait_for_function("document.getElementById('on-air-lamp').textContent==='FINALIZADO'",timeout=40000)
    final=page.request.get(path).json()
    assert final["turns"][-1]["action"]=="outro"
    assert not errors,errors
    browser.close()
    print("Cabina móvil: Gizmito solo, Perlita sola, ambas voces por petición expresa; cierre sin intervención.",flush=True)
