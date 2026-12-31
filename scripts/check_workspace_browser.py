"""Optional real Chromium responsive smoke test (demo only; no paid providers).

Run against a separate temporary demo instance, never a live show.
PODCAST_TEST_URL defaults to http://127.0.0.1:8765.
Set CHROMIUM_EXECUTABLE for a preinstalled browser, or install Playwright Chromium.
"""
import os
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
URL=os.environ.get("PODCAST_TEST_URL","http://127.0.0.1:8765/")
OUT=Path(os.environ.get("PODCAST_TEST_SCREENSHOTS",str(Path(tempfile.gettempdir())/"gp-workspace-screenshots")))
OUT.mkdir(parents=True,exist_ok=True)
# Visible controls below 44 px (inline text links and native audio excluded).
SMALL_TARGETS="""()=>[...document.querySelectorAll('button,select,summary,input:not([type=range]):not([type=checkbox]),label.switch-line')]
  .filter(n=>n.checkVisibility({visibilityProperty:true})&&!n.closest('.sr-only')).map(n=>[n.id||n.className||n.textContent.trim().slice(0,30),Math.round(n.getBoundingClientRect().width),Math.round(n.getBoundingClientRect().height)])
  .filter(([,w,h])=>h<44||w<44)"""
with sync_playwright() as p:
  browser=p.chromium.launch(**({"executable_path":os.environ["CHROMIUM_EXECUTABLE"]} if os.environ.get("CHROMIUM_EXECUTABLE") else {}),args=["--no-sandbox","--disable-dev-shm-usage"])
  viewports=[(1440,900,"desktop"),(820,1180,"tablet"),(390,844,"mobile"),(360,800,"small"),(844,390,"phone-landscape"),(1024,768,"tablet-landscape")]
  only=set(os.environ.get("PODCAST_TEST_VIEWPORTS","").split(","))
  for w,h,label in viewports:
    if only!={""} and label not in only:continue
    ctx=browser.new_context(viewport={"width":w,"height":h},device_scale_factor=1,has_touch=w<=844)
    page=ctx.new_page(); errors=[]
    page.on("pageerror",lambda err:errors.append(str(err)))
    page.on("console",lambda m:errors.append(m.text) if m.type=="error" else None)
    page.goto(URL,wait_until="networkidle")
    page.wait_for_function("!document.getElementById('create').disabled")
    page.locator('button[data-view="studio"]').click()
    page.locator("#mode").select_option("demo")
    page.locator("#continuous-show").evaluate("n=>n.checked=false")
    page.locator("#automatic-moderation").evaluate("n=>n.checked=false")
    def check(name):
      widths=page.evaluate("({doc:document.documentElement.scrollWidth,viewport:innerWidth})")
      small=page.evaluate(SMALL_TARGETS)
      print(label,name,widths,errors,small or "")
      assert widths["viewport"]==w and widths["doc"]<=w,(label,name,widths)
      assert not small,(label,name,small)
      # Fixed bars never widen the document, so look for cut controls directly.
      cut=page.evaluate("""()=>[...document.querySelectorAll('.player *,.sidebar *,.toast')].filter(n=>n.checkVisibility()&&!n.closest('.player-faces,.sr-only')).map(n=>[n.id||n.className,n.getBoundingClientRect()]).filter(([,r])=>r.width&&(r.right>innerWidth+1||r.left<-1||r.bottom>innerHeight+1)).map(([n])=>String(n))""")
      assert not cut,(label,name,cut)
      assert not errors,errors
    def shot(name,full=False):
      page.wait_for_timeout(650);page.screenshot(path=str(OUT/f"{label}-{name}.png"),full_page=full)
    def tab(name):
      page.locator(f"#tab-{name}").click();assert page.locator(f"#workspace-{name}").is_visible()
    check("prepare");shot("prepare")
    # Verify real form flow, automatic tab transition, and both promotion + audience controls.
    page.locator('#setup-advanced > summary').click()
    page.locator('#promotion-panel > summary').click()
    page.locator('#add-promotion').click()
    for key,value in {'product':'Al Toque','phrase':'PRUEBA COMERCIAL EXACTA','benefits':'Beneficio autorizado para ensayo','call_to_action':'Conoce el producto'}.items():
      page.locator(f'#promotion-fields [data-field="{key}"]').fill(value)
    page.locator('#create').click()
    page.wait_for_function("document.getElementById('workspace-live').hidden===false",timeout=15000)
    page.wait_for_function("!document.getElementById('step').disabled")
    check("live-ready");page.locator('#step').click()
    page.wait_for_function("document.getElementById('metric-turns').textContent==='1'")
    assert page.locator("#cover").get_attribute("data-speaker")=="gizmito"
    # Without voices the cover shows who spoke but must not pretend to measure volume.
    assert page.locator("#cover").get_attribute("data-live")=="false"
    check("live-step");page.evaluate("window.scrollTo(0,0)");shot("live")
    tab("audio");assert page.locator('#audio-monitor').is_visible()
    check("audio");shot("audio")
    page.locator("#audio-drawer-close").click()
    tab("review")
    assert "Bienvenida" in page.locator('#transcript').inner_text()
    if w<=760:
      page.locator("#nav-more").click()
      page.locator('button[data-view="engine"]').wait_for(state="visible")
    page.locator('button[data-view="engine"]').click()
    assert page.locator('#turn-select').is_visible()
    page.locator('button[data-view="studio"]').click()
    check("review");shot("review")
    tab("live")
    page.locator('#comment-name').fill('Ana')
    page.locator('#comment-text').fill('¿Y si fue una gotera?')
    page.locator('#send-comment').click()
    page.wait_for_function("document.getElementById('comments').textContent.includes('Ana')")
    page.locator(".toast",has_text="Comentario de Ana recibido").wait_for()
    # Global audience memory select must not overwrite production audience mode.
    aud=page.locator('button[data-view="audience"]')
    if not aud.is_visible():
      page.locator("#nav-more").click();aud.wait_for(state="visible")
    aud.click();page.locator("#viewers .skeleton").wait_for(state="detached")
    assert page.locator('#audience-memory-mode').input_value()=='demo'
    page.locator('#audience-memory-mode').select_option('live')
    assert page.locator('#audience-mode').input_value()=='auto'
    check("audience")
    page.locator('button[data-view="characters"]').click()
    page.wait_for_selector('#profile-gizmito',state="attached")
    page.locator('button[data-profile-focus="perlita"]').click()
    assert page.locator('#profile-perlita').is_visible()
    assert not page.locator('#profile-gizmito').is_visible()
    check("profiles");shot("profiles")
    page.locator('button[data-view="archive"]').click();page.locator(".archive-row").first.wait_for()
    check("archive");shot("archive")
    # Returning to the studio preserves the episode.
    page.locator('button[data-view="studio"]').click();tab("live")
    assert page.locator('#metric-turns').text_content()=="1"
    check("return")
    # The player keeps working from any section.
    expand=page.locator("#player-expand")
    if expand.is_visible():
      expand.click();check("player-open");shot("player")
    page.locator("#speed").select_option("fast")
    if expand.is_visible():
      page.keyboard.press("Escape");assert expand.get_attribute("aria-expanded")=="false"
    page.locator("#play").click()
    page.locator(".toast",has_text="Al aire").wait_for()
    tab("audio")
    page.locator("#audio-drawer-close").click()
    page.locator('button[data-view="archive"]').click()
    page.wait_for_function("Number(document.getElementById('metric-turns').textContent)>1",timeout=18000)
    assert page.locator("#play").is_visible()
    page.locator('button[data-view="studio"]').click();tab("live")
    assert int(page.locator("#metric-turns").text_content())>1
    # Let the whole episode finish on its own.
    page.wait_for_function("document.getElementById('on-air-lamp').textContent==='FINALIZADO'",timeout=60000)
    page.locator(".toast",has_text="Episodio terminado").wait_for()
    tab("review");assert page.locator("#episode-delivery").is_visible()
    assert "PRUEBA COMERCIAL EXACTA" in page.locator("#final-transcript").input_value()
    page.locator(".turn").first.click()
    page.evaluate("document.querySelectorAll('#workspace-review details').forEach(d=>d.open=true)")
    check("finished");page.evaluate("window.scrollTo(0,0)");shot("finished",full=True)
    # The audience now remembers Ana.
    aud=page.locator('button[data-view="audience"]')
    if not aud.is_visible():
      page.locator("#nav-more").click();aud.wait_for(state="visible")
    aud.click();page.locator(".viewer-item",has_text="Ana").click()
    page.locator(".history-entry").first.wait_for();check("thread");shot("audience")
    ctx.close()
  browser.close()
print("Capturas:",OUT)
