"""Use a clean browser and reject non-mirror traffic, including the primary host."""

import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


fallback = os.environ.get("CONTINUUM_FALLBACK") == "true"
root = Path(__file__).resolve().parents[1]
server = ThreadingHTTPServer(
    ("127.0.0.1", 0), partial(Quiet, directory=str(root / "_site"))
)
Thread(target=server.serve_forever, daemon=True).start()
base = os.environ.get("PAGES_TEST_ORIGIN", f"http://127.0.0.1:{server.server_port}")
out = root / "output"
out.mkdir(exist_ok=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        channel=os.environ.get("CONTINUUM_BROWSER"),
        args=[
            "--disable-background-networking",
            "--host-resolver-rules=MAP sol.system42.one ~NOTFOUND",
        ]
    )
    ctx = browser.new_context()
    blocked, missing, errors = set(), set(), []

    def network(route):
        url = route.request.url
        if url.startswith(base + "/") and route.request.method == "GET":
            route.continue_()
        else:
            blocked.add(urlsplit(url).path)
            route.abort()

    ctx.route("**/*", network)
    page = ctx.new_page()
    page.set_default_timeout(12000)
    page.on("pageerror", lambda e: errors.append(str(e)[:160]))
    page.on(
        "response",
        lambda r: missing.add(urlsplit(r.url).path) if r.status >= 400 else None,
    )

    def visit(path):
        page.goto(base + path, wait_until="domcontentloaded")
        page.wait_for_timeout(450)

    def shot(name):
        page.screenshot(path=str(out / (name + ".png")), animations="disabled")

    def preview():
        page.frame_locator("#continuum iframe").first.locator("header").wait_for()

    try:
        for w, h in [(1280, 800), (390, 844)]:
            page.set_viewport_size(dict(width=w, height=h))
            visit("/")
            shot("desktop" + str(w))
            assert page.locator(".desktop .icon").count() >= 30
            assert page.locator("#clock").is_visible()
            assert (
                page.locator(".desktop").evaluate("el=>el.getBoundingClientRect().top")
                >= 40
            )
            if w > 500:
                page.locator(".desktop [data-open=terminal]").dblclick()
                page.locator(".win95-window:visible").first.wait_for()
            if fallback:
                assert page.locator("#continuum").count()==0
            if not fallback:
                page.locator("#clock").focus()
                page.keyboard.press("Enter")
                preview()
                page.locator("#prev").click()
                page.locator("#play").click()
                assert page.locator("#play").inner_text() == "Pause"
                page.locator("#play").click()
                page.locator("#present").click()
                if w > 500:
                    assert page.locator(".win95-window:visible").count()
                visit("/?compare=2026-10-04,2026-12-18")
                preview()
                page.frame_locator("#continuum iframe").last.locator("header").wait_for()
                shot("compare" + str(w))
                assert page.locator("#continuum").evaluate(
                    "el=>el.scrollWidth<=el.clientWidth+1"
                )
                assert page.locator('#continuum iframe[sandbox=""]').count() == 2
            visit("/david-gpt2-gemma.html")
            shot("article" + str(w))
            text = page.locator("body").inner_text()
            print("Research", w, len(text), page.evaluate("document.body.scrollWidth"))
            assert len(text) > 20000 and page.locator("#ensemble-motion-toggle").count()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        if not fallback:
            for key in [
                "time=2026-10-04",
                "revision=f954a6a",
                "deployment=8656296767",
                "mode=timeline",
            ]:
                visit("/?" + key)
                preview()
                assert "Recorded" in page.locator("#period").inner_text()
            visit("/?time=2026-02-13&document=article")
            preview()
            assert (
                "No retained source"
                in page.frame_locator("#continuum iframe")
                .first.locator("body")
                .inner_text()
            )
            visit("/?time=2020-01-01")
            assert "No retained" in page.locator("#period").inner_text()
        visit("/sitemap.html?drive=screenplays&q=lineage")
        page.locator(".row").filter(has_text="The lineage enters the orb").first.wait_for()
        visit("/screenplay-logs/")
        page.locator('a[href="/documents/generation-001-lineage.html"]').click()
        assert "CAST AND AUTHORITY" in page.locator("article").inner_text()
        visit("/programs/hold-narration-timeline.html")
        page.locator("#track-select").select_option("1")
        assert page.locator("#track-audio").evaluate("el=>el.src").startswith("https://sol.system42.one/audio/")
        visit("/programs/stardate.html")
        page.locator("#unix-input").fill("0")
        page.locator("#from-unix").click()
        assert "1970" in page.locator("#utc-line").inner_text()
        visit("/documents/api-reference.html")
        assert len(page.locator("article").inner_text()) > 1000
        visit("/programs/star-map.html")
        page.locator("canvas").first.wait_for()
        page.locator(".loading-overlay").wait_for(state="hidden")
        print("Map", page.locator("body").inner_text()[:100])
        shot("stars")
        assert page.locator("canvas").first.evaluate(
            "el=>el.width>100 && el.height>100"
        )
        visit("/gui/")
        page.locator('#static-archive-navigation a[href="/pages/eclipse.html"]').click()
        page.wait_for_url("**/pages/eclipse.html")
        page.locator("#depth").press("Home")
        page.wait_for_function("document.getElementById('meter').textContent.includes('1.000')")
        for mode in ("quartz", "hue", "v42", "eclipse"):
            page.locator("#mode").select_option(mode)
            assert page.locator("#classic").evaluate(
                "c => c.getContext('2d').getImageData(c.width/2,c.height/2,1,1).data[3] > 0"
            )
        for mode in ("mono", "resonant", "lab", "binary"):
            page.locator("#mode").select_option(mode)
            page.wait_for_function("/WebGL2|Canvas fallback/.test(document.querySelector('#meter').textContent)")
        shot("eclipse")
        assert not missing, missing
        assert not errors, errors[:5]
    finally:
        print(
            "Blocked external paths",
            len(blocked),
            "missing",
            sorted(missing)[:25],
            "errors",
            errors[:5],
        )
        browser.close()
        server.shutdown()
