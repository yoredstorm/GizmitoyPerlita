"""Browser regression for 1.25.1. Run against an isolated demo instance."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

URL = os.getenv("PODCAST_TEST_URL", "http://127.0.0.1:8765/")
OUT = Path(os.getenv("PODCAST_TEST_SCREENSHOTS", "/tmp/gp-presentation-shots"))
OUT.mkdir(parents=True, exist_ok=True)
TITLE = "El misterio de la casa abandonada y las aventuras inesperadas de Gizmito y Perlita durante una noche de tormenta"
CHECK = """()=>[...document.querySelectorAll('.player button,.player label,.sidebar button,[role=tab],.presentation-tools button')].filter(n=>n.checkVisibility()&&!n.matches('[data-live-tab]')).map(n=>[n.id||n.textContent.trim(),n.getBoundingClientRect()]).filter(([,r])=>r.width&&(r.right>innerWidth+1||r.left<-1||r.bottom>innerHeight+1)).map(([n])=>n)"""

with sync_playwright() as p:
    browser = p.chromium.launch(**({"executable_path": os.environ["CHROMIUM_EXECUTABLE"]} if os.getenv("CHROMIUM_EXECUTABLE") else {}), args=["--no-sandbox","--disable-dev-shm-usage"])
    for w,h in [(320,720),(360,800),(390,844),(768,1024),(820,1180),(844,390),(1024,768),(1101,768),(1280,800),(1440,900),(1920,1080)]:
        ctx=browser.new_context(viewport={"width":w,"height":h},device_scale_factor=1,has_touch=w<=844)
        page=ctx.new_page()
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.on("console",lambda m:errors.append(m.text) if m.type=="error" else None)
        page.goto(URL,wait_until="networkidle")
        page.wait_for_function("!document.getElementById('create').disabled")
        page.locator('button[data-view="studio"]').click()
        page.locator("#mode").select_option("demo")
        page.locator("#continuous-show").evaluate("n=>n.checked=false")
        page.locator("#automatic-moderation").evaluate("n=>n.checked=false")
        assert not page.locator("#player").is_visible()
        assert page.locator("#player").count()==1
        assert page.locator("#create").evaluate("n=>getComputedStyle(n.parentElement).position")=="sticky"
        page.evaluate("window.__testAudio=document.getElementById('audio-player')")
        if w in (390,1440):page.screenshot(path=str(OUT/f"{w}-prepare.png"))
        page.locator("#title").fill(TITLE)
        page.locator("#create").click()
        page.wait_for_function("!document.getElementById('workspace-live').hidden",timeout=15000)
        page.wait_for_function("!document.getElementById('step').disabled")
        page.locator("#step").click()
        page.wait_for_function("document.getElementById('metric-turns').textContent==='1'")
        page.evaluate("window.scrollTo(0,0)")
        page.wait_for_timeout(400)
        assert page.locator("#episode-title").get_attribute("title")==TITLE
        bounds=page.evaluate("""()=>{const t=document.querySelector('#episode-title').getBoundingClientRect(),h=document.querySelector('.hosts').getBoundingClientRect();return {titleBottom:t.bottom,hostTop:h.top,titleRight:t.right,hostLeft:h.left}}""")
        assert bounds["titleBottom"]<=bounds["hostTop"]+1 or bounds["titleRight"]<=bounds["hostLeft"]+1,(w,h,bounds)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not page.evaluate(CHECK),(w,h,page.evaluate(CHECK))
        if w in (390,1101,1440,844):page.screenshot(path=str(OUT/f"{w}-live.png"))
        page.locator("#presentation-enter").click()
        assert page.locator("body").get_attribute("data-presentation")=="true"
        assert not page.locator(".sidebar").is_visible()
        assert not page.locator(".chapters").is_visible()
        assert not page.locator("#live-chat").is_visible()
        page.locator("#presentation-chat").click()
        assert page.locator("#live-chat").is_visible()
        assert not page.locator("#comment-form").is_visible()
        page.locator("#presentation-chat").click()
        page.locator("#presentation-subtitles").click()
        assert not page.locator("#lyric").is_visible()
        page.locator("#presentation-subtitles").click()
        assert page.locator("#lyric").is_visible()
        page.wait_for_timeout(450)
        if w in (390,1440,844):page.screenshot(path=str(OUT/f"{w}-presentation.png"))
        if w==1440 and page.locator("#presentation-fullscreen").is_visible():
            page.locator("#presentation-fullscreen").click()
            page.wait_for_function("!!document.fullscreenElement")
            page.locator("#presentation-fullscreen").click()
            page.wait_for_function("!document.fullscreenElement")
        page.locator("#presentation-clean").click()
        assert not page.locator("#player").is_visible()
        assert not page.locator("#presentation-tools").is_visible()
        assert page.locator("#presentation-reveal").is_visible()
        assert page.evaluate("window.__testAudio===document.getElementById('audio-player')")
        if w in (390,1440):page.screenshot(path=str(OUT/f"{w}-clean.png"))
        page.locator("#presentation-reveal").click()
        assert page.locator("#player").is_visible()
        page.keyboard.press("Escape")
        assert page.locator("body").get_attribute("data-presentation") is None
        assert page.locator(".sidebar").is_visible()
        assert page.locator("#metric-turns").text_content()=="1"
        page.locator("#tab-audio").click()
        assert page.locator(".channel-strip").count()==4
        assert page.locator("#mixer-status").inner_text()=="Sin señal local"
        page.locator("#mix-gizmito").fill("72")
        assert page.locator("#mix-value-gizmito").inner_text()=="72%"
        # Inject only an instrument reading in the demo DOM, not audio or API data.
        if w==1440:
            page.evaluate("""()=>{document.querySelector('[data-monitor="listener"]').textContent="Intervención · Perlita";document.querySelector('[data-meter="listener"]').textContent="-20.0 dBFS";document.querySelector('[data-meter="effects"]').textContent="-30.0 dBFS";}""")
            page.wait_for_function("document.querySelector('[data-console-reading=perlita]').textContent==='-20.0 dBFS'")
            assert page.locator("[data-console-meter=effects]").get_attribute("data-signal")=="true"
        page.evaluate("window.scrollTo(0,0)")
        page.wait_for_timeout(450)
        if w in (390,1440):page.screenshot(path=str(OUT/f"{w}-mix.png"))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not page.evaluate(CHECK),(w,h,page.evaluate(CHECK))
        if w==1440:
            page.locator("#tab-live").click()
            page.locator("#speed").select_option("fast")
            page.locator("#presentation-enter").click()
            page.locator("#play").click()
            page.wait_for_function("Number(document.getElementById('metric-turns').textContent)>1",timeout=18000)
            page.locator("#presentation-clean").click()
            assert page.evaluate("window.__testAudio===document.getElementById('audio-player')")
            page.locator("#presentation-reveal").click()
            if page.locator("#play").get_attribute("data-playing")=="true":page.locator("#play").click()
            page.locator("#presentation-exit").click()
        assert not errors,errors
        print(f"{w}x{h}: prepare, long title, presentation, chat, subtitles, clean capture, mixer, DOM continuity OK")
        ctx.close()
    browser.close()
