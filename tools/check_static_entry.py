"""Check keyboard entry at 320px. Pass live to check the public deployment."""

from playwright.sync_api import sync_playwright
from pathlib import Path
import sys

with sync_playwright() as pw:
    b = pw.chromium.launch()
    p = b.new_page(java_script_enabled=False, viewport=dict(width=320, height=480))
    if "live" in sys.argv:
        p.goto("https://sol.system42.one/", wait_until="domcontentloaded")
    else:
        p.route(
            "**/*",
            lambda route: (
                route.fulfill(
                    path=Path(__file__).resolve().parents[1] / "site/index.html",
                    content_type="text/html",
                )
                if route.request.url == "https://sol.system42.one/"
                else route.abort()
            ),
        )
        p.goto("https://sol.system42.one/", wait_until="domcontentloaded")
    print(p.locator("body").inner_text()[:160])
    assert p.locator(".static-intro").is_visible()
    assert not p.locator("#site-shell").is_visible()
    assert p.evaluate("document.documentElement.scrollWidth") == 320
    p.keyboard.press("Tab")
    print(p.evaluate("document.activeElement.href"))
    assert p.evaluate("document.activeElement.href").endswith("/documents/")
    b.close()
