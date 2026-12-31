"""1.30.1: real Chromium regression for broadcast framing, compact steps and moderation.

Run against an isolated demo server. No paid model or speech requests.
"""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

URL = os.getenv("PODCAST_TEST_URL", "http://127.0.0.1:8765/")
OUT = Path(os.getenv("PODCAST_TEST_SCREENSHOTS", "/tmp/gp-1301-shots"))
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(**({"executable_path": os.environ["CHROMIUM_EXECUTABLE"]} if os.getenv("CHROMIUM_EXECUTABLE") else {}), args=["--no-sandbox", "--disable-dev-shm-usage"])
    for w,h in [(320,720),(360,800),(390,844),(820,1180),(844,390),(1440,900),(1920,1080)]:
        ctx=browser.new_context(viewport={"width":w,"height":h},device_scale_factor=1,has_touch=w<=844)
        page=ctx.new_page();errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(URL,wait_until="networkidle")
        page.wait_for_function("!document.getElementById('create').disabled")
        page.locator("#archive-tab-library").focus()
        page.keyboard.press("ArrowRight")
        assert page.locator("#archive-memory").is_visible()
        page.keyboard.press("ArrowLeft")
        assert page.locator("#archive-library").is_visible()
        page.locator('button[data-view="studio"]').click()
        page.locator("#mode").select_option("demo")
        page.locator("#title").fill("La aventura nocturna de Gizmito y Perlita en una noche inesperada")
        page.locator("#create").click()
        page.wait_for_function("!document.getElementById('workspace-live').hidden")
        page.locator("#step").click()
        page.wait_for_function("document.getElementById('metric-turns').textContent==='1'")
        page.wait_for_timeout(450)
        # Observe real normal layout, not just scrollWidth. No overlap of stage steps and New.
        if w<=760:
            steps=page.locator(".studio-steps").bounding_box()
            new=page.locator("#new").bounding_box()
            assert steps["x"]+steps["width"]<=new["x"]+1,(w,steps,new)
            assert abs(steps["y"]-new["y"])<12,(w,steps,new)
            assert page.locator("#tab-prepare").bounding_box()["height"]>=44
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        normal_cover=page.locator("#cover").bounding_box()
        for host in ["gizmito","perlita"]:
            normal_label=page.locator(f"#host-{host} .host-label").bounding_box()
            assert normal_label["y"]+normal_label["height"]<=normal_cover["y"]+normal_cover["height"]+2,(w,host,normal_label,normal_cover)
        page.screenshot(path=str(OUT/f"{w}-normal.png"))
        episode_id=page.evaluate("sessionStorage.getItem('gp-episode')")
        api=URL.rstrip("/")+"/api/episodes/"+episode_id

        # External arrival while on another tab is classified by the actual demo backend.
        page.locator("#live-tab-production").click()
        for name,text in [("Apto","¿Cómo fue la historia?"),("Revisión","Mensaje ambiguo, revisión manual"),("Rechazado","Muérete, odio a los perros")]:
            r=page.request.post(api+"/comments",data={"name":name,"text":text})
            assert r.status==201,r.text()
        page.wait_for_function("document.getElementById('nav-review-count').textContent==='1'&&!document.getElementById('nav-review-count').hidden")
        assert page.locator("#chat-review-count").inner_text()=="1"
        assert page.locator("#nav-review-count").is_visible()
        assert not page.locator("#live-chat").is_visible()
        # Global count survives switching out of studio.
        page.locator('button[data-view="archive"]').click()
        assert page.locator("#nav-review-count").is_visible()
        page.locator('button[data-view="studio"]').click()
        assert page.locator("#live-production").is_visible()

        # Presentation chat from BOTH non-chat tabs, safely restored afterwards.
        for previous in ["production","rundown","chat"]:
            page.locator("#live-tab-"+previous).click()
            if previous=="chat":page.locator('[data-mod-filter="review"]').click()
            page.locator("#presentation-enter").click()
            page.locator("#presentation-chat").click()
            assert page.locator("#live-chat").is_visible(),(w,previous)
            assert page.locator("#comments").is_visible(),(w,previous)
            assert "Apto" in page.locator("#comments").inner_text()
            assert not page.locator("#moderation-controls").is_visible()
            assert not page.locator("#comment-form").is_visible()
            assert "Mensaje ambiguo" not in page.locator("#live-chat").inner_text()
            assert "Muérete" not in page.locator("#live-chat").inner_text()
            page.locator("#presentation-exit").click()
            assert page.locator("#live-tab-"+previous).get_attribute("aria-selected")=="true"
            if previous=="chat":
                assert page.locator("#review-comments").is_visible()
                assert not page.locator("#comments").is_visible()
        page.locator("#review-comments button",has_text="Aprobar").click()
        page.wait_for_function("document.getElementById('nav-review-count').hidden")

        # One-column clean OBS capture with no phantom chat width or overlapped faces.
        page.locator("#presentation-enter").click()
        page.locator("#presentation-clean").click()
        page.wait_for_timeout(400)
        cover=page.locator("#cover").bounding_box()
        assert cover["width"]>=w*.89,(w,cover)
        assert cover["height"]>=h*.65,(w,h,cover)
        assert cover["x"]>=0 and cover["x"]+cover["width"]<=w+1,(w,cover)
        assert not page.locator("#player").is_visible()
        assert not page.locator("#live-panel").is_visible()
        for host in ["gizmito","perlita"]:
            label=page.locator(f"#host-{host} .host-label").bounding_box()
            portrait=page.locator(f"#host-{host} .portrait").bounding_box()
            assert portrait["y"]+portrait["height"]<=label["y"]+2,(w,host,portrait,label)
            assert label["y"]+label["height"]<=cover["y"]+cover["height"]+2,(w,host,label,cover)
        page.screenshot(path=str(OUT/f"{w}-clean.png"))
        page.locator("#presentation-reveal").click()
        page.locator("#presentation-subtitles").click()
        page.locator("#presentation-clean").click()
        page.wait_for_timeout(400)
        cover=page.locator("#cover").bounding_box()
        assert cover["height"]>=h*.9,(w,h,cover)
        assert cover["y"]+cover["height"]<=h+2,(w,h,cover)
        assert not page.locator("#lyric").is_visible()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.locator("#presentation-reveal").click()
        page.keyboard.press("Escape")
        assert page.locator("#player").is_visible()
        assert page.locator("#metric-turns").inner_text()=="1"
        assert not errors,errors
        print(f"{w}x{h}: captura {cover['width']:.0f}×{cover['height']:.0f}, chat y moderación correctos",flush=True)
        ctx.close()
    browser.close()
