"""Exercise the production source locally, without contacting desktop services."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import io
import os
import wave
from playwright.sync_api import sync_playwright


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


root = Path(__file__).resolve().parents[1] / "site"
server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(root)))
Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        channel=os.environ.get("CONTINUUM_BROWSER"),
        args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
              "--enable-unsafe-swiftshader"],
    )
    page = browser.new_page(viewport={"width": 1440, "height": 960})
    page.set_default_timeout(9000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("**/*", lambda route: route.continue_() if
               route.request.url.startswith(base + "/") and route.request.method == "GET"
               else route.abort())
    page.goto(base + "/programs/eclipse.html")
    for mode in ["eclipse", "quartz", "hue", "v42", "binary", "mono", "resonant", "lab"]:
        page.select_option("#mode", mode)
        print(mode, page.inner_text("#meter"), flush=True)
        assert page.evaluate("""() => {
          const c = document.querySelector('section canvas:not([hidden])');
          const a = document.createElement('canvas').getContext('2d');
          a.drawImage(c,0,0,80,80);
          return new Set(a.getImageData(0,0,80,80).data).size > 20;
        }""")
    page.select_option("#mode", "eclipse")
    page.click("#mic")
    page.wait_for_function("document.querySelector('#status').textContent.includes('active')")
    page.evaluate("window.testTrack=stream.getTracks()[0]")
    page.click("#demo")
    assert page.evaluate("testTrack.readyState==='ended'")
    data = io.BytesIO()
    with wave.open(data, "wb") as f:
        f.setparams((1, 2, 8000, 0, "NONE", "NONE"))
        f.writeframes(b'\x00\x20\x00\xe0' * 16000)
    page.set_input_files("#file", {"name":"test.wav","mimeType":"audio/wav","buffer":data.getvalue()})
    page.wait_for_function("audio.currentTime>0 && level>0")
    page.click("#demo")
    page.click("#full")
    page.wait_for_selector("body.theater")
    page.click("section")
    page.wait_for_selector("body.theater", state="detached")
    for w,h in [(320,568),(390,844),(844,390)]:
        page.set_viewport_size({"width":w,"height":h})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), w
    page.set_viewport_size({"width":1440,"height":960})
    page.goto(base + "/programs/media-player.html")
    page.click("#eclipse-btn")
    child = page.frame_locator("#eclipse-panel iframe")
    child.locator("#status", has_text="Host playback").wait_for()
    # Inject a test signal into the existing analysis branch only.
    page.evaluate("""() => {
      const oscillator = solEclipseBus.context.createOscillator();
      oscillator.connect(solEclipseBus);
      oscillator.start();
      window.testOscillator = oscillator;
    }""")
    frame = next(f for f in page.frames if "eclipse.html" in f.url)
    frame.wait_for_function("source === 'host' && signal.l.rms > .1")
    page.evaluate("testOscillator.stop()")
    page.click("#eclipse-panel button")
    page.goto(base + "/programs/orb-assistant.html")
    for mode in ["v42","eclipse","default"]:
        page.select_option("#orb-render",mode)
        page.wait_for_timeout(100)
    page.click("#about-button")
    page.wait_for_selector("#dialog-title")
    page.goto(base + "/")
    page.locator(".win95-window.maximized:visible [data-action=close]").first.click()
    page.click("#start-btn")
    page.click(".start-card[data-program=eclipse]")
    page.frame_locator("#prog-eclipse iframe").locator("#mode").wait_for()
    page.click('#prog-eclipse [data-action=maximize]')
    page.wait_for_selector("#prog-eclipse.maximized")
    page.click('#prog-eclipse [data-action=close]')
    page.click(".icon[data-program=eclipse]")
    page.wait_for_selector("#prog-eclipse")
    page.click('#prog-eclipse [data-action=close]')
    page.locator("#orb-tools-toggle").evaluate("el=>el.click()")
    page.select_option("#orb-mode","voice",force=True)
    for mode in ["v42","eclipse","default"]:
        page.select_option("#orb-render",mode,force=True)
        page.wait_for_timeout(120)
    page.set_viewport_size({"width":390,"height":844})
    page.click("#start-btn")
    page.click(".start-card[data-program=eclipse]")
    page.wait_for_selector("#prog-eclipse.maximized")
    page.frame_locator("#prog-eclipse iframe").locator("#mode").wait_for()
    assert errors == [], errors[:3]
    browser.close()
server.shutdown()
print("PASS native Eclipse, local sources, host playback, window controls and orb modes")
