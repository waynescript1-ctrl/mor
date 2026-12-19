"""Screenshots of the Certificate mode and the install hint for the README (needs Playwright + Chromium).

    python -m mor site && python tools/shoot_screens.py

Serves dist/site on 127.0.0.1, opens it in headless Chromium at a desktop size (1366x900) and a phone size
(390x844, iPhone user agent, touch), and writes PNGs to docs/screens/. The phone shots are Chromium emulating a
phone, not a real device (docs/DEVICES.md).
"""

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "dist" / "site"
OUT = ROOT / "docs" / "screens"
IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
          "Version/18.1 Mobile/15E148 Safari/604.1")


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main() -> None:
    from playwright.sync_api import sync_playwright
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Quiet, directory=str(SITE)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    sizes = {"desktop": dict(viewport={"width": 1366, "height": 900}),
             "mobile": dict(viewport={"width": 390, "height": 844}, user_agent=IPHONE, is_mobile=True,
                            has_touch=True, device_scale_factor=2)}
    with sync_playwright() as p:
        b = p.chromium.launch()
        for kind, opts in sizes.items():
            ctx = b.new_context(locale="en-US", **opts)
            page = ctx.new_page()
            page.goto(url + "#certificate")
            if kind == "mobile":
                page.screenshot(path=str(OUT / "mobile-5-install-hint-iphone.png"))
                page.click("#installClose")
            page.select_option("#cSample", "1")
            page.click("#cLoadReal")
            page.wait_for_selector("#certResult[data-verdict=VALID]")
            page.locator("#certResult").scroll_into_view_if_needed()
            page.evaluate("() => document.getElementById('certResult').scrollIntoView({block: 'center'})")
            page.screenshot(path=str(OUT / f"{kind}-6-certificate-valid.png"))
            page.click("#cLoadForged")
            page.wait_for_selector("#certResult[data-verdict=NOT_IN_BATCH]")
            page.evaluate("() => document.getElementById('certResult').scrollIntoView({block: 'center'})")
            page.screenshot(path=str(OUT / f"{kind}-7-certificate-forged.png"))
            ctx.close()
        b.close()
    httpd.shutdown()
    for f in sorted(OUT.glob("*-[567]-*.png")):
        print(f.relative_to(ROOT))


if __name__ == "__main__":
    main()
