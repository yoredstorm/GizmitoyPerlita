"""Optional real Chromium responsive smoke test (demo only; no paid providers).

Run against a separate temporary demo instance, never a live show.
PODCAST_TEST_URL defaults to http://127.0.0.1:8765.
Set CHROMIUM_EXECUTABLE for a preinstalled browser, or install Playwright Chromium.
"""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
URL=os.environ.get("PODCAST_TEST_URL","http://127.0.0.1:8765/")
OUT=Path(os.environ.get("PODCAST_TEST_SCREENSHOTS","/tmp/gp-workspace-screenshots"))
OUT.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
  browser=p.chromium.launch(**({"executable_path":os.environ["CHROMIUM_EXECUTABLE"]} if os.environ.get("CHROMIUM_EXECUTABLE") else {}),args=["--no-sandbox","--disable-dev-shm-usage"])
  viewports=[(1440,900,"desktop"),(820,1180,"tablet"),(390,844,"mobile"),(360,800,"small"),(844,390,"phone-landscape"),(1024,768,"tablet-landscape")]
  only=set(os.environ.get("PODCAST_TEST_VIEWPORTS","").split(","))
  for w,h,label in viewports:
    if only!={""} and label not in only:continue
    ctx=browser.new_context(viewport={"width":w,"height":h},device_scale_factor=1,has_touch=w<=820)
    page=ctx.new_page(); errors=[]
    page.on("pageerror",lambda err:errors.append(str(err)))
    page.goto(URL,wait_until="networkidle")
    page.wait_for_function("!document.getElementById('create').disabled")
    page.locator("#mode").select_option("demo")
    def check(name):
      widths=page.evaluate("({doc:document.documentElement.scrollWidth,viewport:innerWidth})")
      print(label,name,widths,errors)
      assert widths["doc"]<=widths["viewport"]+1,(label,name,widths)
      assert not errors,errors
    check("prepare");page.screenshot(path=str(OUT/f"{label}-prepare.png"),full_page=False)
    # Verify real form flow, automatic tab transition, and both promotion + audience controls.
    page.locator('#promotion-panel > summary').click()
    page.locator('#add-promotion').click()
    for key,value in {'product':'Al Toque','phrase':'PRUEBA COMERCIAL EXACTA','benefits':'Beneficio autorizado para ensayo','call_to_action':'Conoce el producto'}.items():
      page.locator(f'#promotion-fields [data-field="{key}"]').fill(value)
    page.locator('#create').click()
    page.wait_for_function("document.getElementById('workspace-live').hidden===false",timeout=15000)
    page.wait_for_function("!document.getElementById('step').disabled")
    check("live-ready");page.locator('#step').click()
    page.wait_for_function("document.getElementById('metric-turns').textContent==='1'")
    check("live-step");page.evaluate("window.scrollTo(0,0)");page.wait_for_timeout(100);page.screenshot(path=str(OUT/f"{label}-live.png"),full_page=False)
    # Check tab navigation doesn't reset episode or audio controls.
    page.locator('#tab-audio').click()
    assert page.locator('#audio-monitor').is_visible()
    check("audio");page.screenshot(path=str(OUT/f"{label}-audio.png"),full_page=False)
    page.locator('#tab-review').click()
    assert "Bienvenida" in page.locator('#transcript').inner_text()
    assert page.locator('#turn-select').is_visible()
    check("review")
    page.locator('#tab-live').click()
    page.locator('#comment-name').fill('Ana')
    page.locator('#comment-text').fill('¿Y si fue una gotera?')
    page.locator('#send-comment').click()
    page.wait_for_function("document.getElementById('comments').textContent.includes('Ana')")
    # Global audience memory select must not overwrite production audience mode.
    page.locator('button[data-view="audience"]').click();page.wait_for_timeout(100)
    assert page.locator('#audience-memory-mode').input_value()=='demo'
    page.locator('#audience-memory-mode').select_option('live')
    assert page.locator('#audience-mode').input_value()=='auto'
    check("audience")
    page.locator('button[data-view="characters"]').click()
    page.wait_for_selector('#profile-gizmito')
    assert page.locator('#profile-gizmito').count()==1
    page.locator('button[data-profile-focus="perlita"]').click()
    assert page.locator('#profile-perlita').is_visible()
    assert not page.locator('#profile-gizmito').is_visible()
    check("profiles");page.screenshot(path=str(OUT/f"{label}-profiles.png"),full_page=False)
    # reopening current episode should fall back to live and preserve state
    page.locator('button[data-view="studio"]').click();page.locator('#tab-live').click()
    assert page.locator('#metric-turns').text_content()=="1"
    check("return")
    # Start automatic playback, then change workspace while it runs.
    page.locator("#speed").select_option("fast")
    page.locator("#play").click()
    page.locator("#tab-audio").click()
    page.wait_for_function("Number(document.getElementById('metric-turns').textContent)>1",timeout=18000)
    page.locator("#tab-live").click()
    # No resetting of the active episode, even when panels are hidden.
    assert int(page.locator("#metric-turns").text_content())>1
    if page.locator("#play").get_attribute("data-playing")=="true":page.locator("#play").click()
    check("playing-across-tabs")
    ctx.close()
  browser.close()
