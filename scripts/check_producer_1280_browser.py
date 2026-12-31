"""Demo browser: prepare three topics, exact promotion, automatic transitions and close."""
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
    page.locator("#audience-break-seconds").evaluate("n=>n.value='0'")
    page.locator("#title").fill("Primer cuento")
    page.locator("#guide").fill("Una gotera cayó en un colador y luego dejó de llover.")
    page.locator("#create").click()
    page.wait_for_function("!document.getElementById('workspace-live').hidden")
    page.locator("#live-tab-production").click()
    page.locator("#producer-batch-open").click()
    page.locator("#producer-batch[open]").wait_for()
    page.locator("#producer-round-limit").fill("1")
    page.locator("#producer-break").fill("2")
    page.locator("#producer-round-max").fill("10")
    page.locator("#producer-auto-close").check()
    page.locator("#producer-close-grace").fill("5")
    page.locator("#producer-add-topic").click();page.locator("#producer-add-topic").click()
    rows=page.locator(".program-topic-draft")
    for index,(title,material) in enumerate([("Segundo cuento","Una mochila roja estaba junto a la puerta."),("Tercer cuento","Un perro encontró su pelota azul al salir al patio.")]):
        r=rows.nth(index)
        r.locator('[data-field="title"]').fill(title);r.locator('[data-field="guide"]').fill(material)
        r.locator('[data-field="source_kind"]').select_option("story")
    rows.nth(0).locator(".program-promo summary").click()
    for key,value in {"product":"Al Toque","phrase":"DESCARGA FAVORITOS AL TOQUE","benefits":"Beneficio autorizado de prueba"}.items():
        rows.nth(0).locator(f'[data-field="{key}"]').fill(value)
    page.locator("#producer-prepare-program").click()
    page.wait_for_function("document.getElementById('producer-program-status').textContent.includes('incorporada')",timeout=20000)
    page.locator("#producer-batch button[value=close]").click()
    page.locator("#producer-batch").wait_for(state="hidden")
    assert page.locator(".producer-queue-row").count()==2
    assert "comercial" in page.locator(".producer-queue-row").first.inner_text()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.locator(".producer-queue-row").nth(1).get_by_role("button",name="Subir").click()
    page.wait_for_function("document.querySelector('.producer-queue-row').textContent.includes('Tercer cuento')")
    eid=page.evaluate("sessionStorage.getItem('gp-episode')")
    path=URL.rstrip("/")+"/api/episodes/"+eid
    if page.locator("#player-expand").is_visible():page.locator("#player-expand").click()
    page.locator("#speed").select_option("fast")
    if page.locator("#player-expand").is_visible():page.keyboard.press("Escape")
    page.locator("#play").click()
    page.wait_for_function("document.getElementById('episode-title').textContent==='Tercer cuento'",timeout=60000)
    page.wait_for_function("document.getElementById('episode-title').textContent==='Segundo cuento'",timeout=60000)
    page.wait_for_function("document.getElementById('on-air-lamp').textContent==='FINALIZADO'",timeout=80000)
    episode=page.request.get(path).json();data=page.request.get(path+"/show").json()["show"]
    assert [x["title"] for x in data["history"]]==["Primer cuento","Tercer cuento"]
    assert any(t["action"]=="commercial" and "DESCARGA FAVORITOS AL TOQUE" in t["dialogue"]["text"] for t in episode["turns"])
    assert any(d["kind"]=="auto_close" for d in data["producer_decisions"])
    assert [t["index"] for t in episode["turns"]]==list(range(1,len(episode["turns"])+1))
    assert not errors,errors
    browser.close()
    print("Productor UI: tres temas, orden editado, anuncio exacto, descansos y cierre autónomo; móvil 390px.",flush=True)
