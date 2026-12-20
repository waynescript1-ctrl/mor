"""The page in a real headless Chromium (Playwright): installable, works offline, and a checked file never leaves it.

dist/site is served from a local HTTP server that logs every request it receives (method, path, body size).
Skipped when Playwright or its Chromium is not installed (`pip install playwright && python -m playwright
install chromium`). What this does and does not show about phones: docs/DEVICES.md.
"""

import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "dist" / "site"
CERTS = ROOT / "examples" / "certificates"
MARK = "UNIQUE-MARKER-7f3c9e"     # put into a checked file; must never reach the server, a URL or the cache

try:
    from playwright import sync_api
except ImportError:          # every test below is then skipped (not left uncollected), so the count stays exact
    sync_api = None


class _Logged(SimpleHTTPRequestHandler):
    log: list = []

    def log_message(self, *a):
        pass

    def _record(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        _Logged.log.append({"method": self.command, "path": self.path, "body": body.decode("latin-1")})

    def do_GET(self):
        self._record()
        super().do_GET()

    def do_HEAD(self):
        self._record()
        super().do_HEAD()

    def do_POST(self):
        self._record()
        self.send_error(405)

    do_PUT = do_POST


@pytest.fixture(scope="module")
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Logged, directory=str(SITE)))
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/", _Logged.log
    httpd.shutdown()


@pytest.fixture(scope="module")
def browser():
    if sync_api is None:
        pytest.skip("Playwright is not installed: python -m pip install playwright")
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:  # Chromium not downloaded
            pytest.skip(f"Chromium for Playwright is not installed: {e}")
        yield b
        b.close()


def _open(browser, url, **ctx):
    ctx.setdefault("locale", "en-US")
    context = browser.new_context(**ctx)
    page = context.new_page()
    problems, requests = [], []
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: problems.append(str(e)))
    context.on("request", lambda r: requests.append(r))
    page.goto(url)
    return context, page, problems, requests


def _wait_for_worker(page):
    page.evaluate("() => navigator.serviceWorker.ready.then(() => true)")
    page.wait_for_function("() => navigator.serviceWorker.controller !== null", timeout=10000)


def test_service_worker_registers_and_controls_the_page(server, browser):
    url, _ = server
    context, page, problems, _ = _open(browser, url)
    _wait_for_worker(page)
    scope = page.evaluate("() => navigator.serviceWorker.ready.then((r) => r.scope)")
    assert scope == url
    assert page.evaluate("() => document.querySelector('link[rel=manifest]').href") == url + "manifest.webmanifest"
    # the page itself cannot fetch even its own files: the CSP allows one host only (the explorer)
    assert page.evaluate("() => fetch('manifest.webmanifest').then(() => 'fetched', () => 'blocked')") == "blocked"
    problems[:] = [p for p in problems if "Content Security Policy" not in p]
    assert problems == []
    context.close()


def test_page_reloads_offline_and_still_checks_a_diploma(server, browser):
    url, _ = server
    context, page, problems, _ = _open(browser, url + "#certificate")
    _wait_for_worker(page)
    context.set_offline(True)
    page.reload()
    assert page.locator("#certTitle").inner_text() == "Check a diploma or certificate"
    assert page.locator("#tryTitle").inner_text()                     # the sealed-file mode loaded too
    page.click("#cLoadReal")
    page.wait_for_selector("#certResult[data-verdict=VALID]")
    page.click("#cLoadForged")
    page.wait_for_selector("#certResult[data-verdict=NOT_IN_BATCH]")
    assert problems == []
    context.close()


def test_a_checked_file_never_leaves_the_page(server, browser, tmp_path):
    url, log = server
    context, page, problems, requests = _open(browser, url + "#certificate")
    _wait_for_worker(page)
    page.wait_for_load_state("networkidle")
    log.clear()
    requests.clear()
    # a real diploma file and its proof from disk, then a forged copy carrying a marker
    page.set_input_files("#cFile", str(CERTS / "documents" / "diploma-03.md"))
    page.set_input_files("#cProof", str(CERTS / "proofs" / "diploma-03.md.mor-proof.json"))
    page.fill("#cRef", (ROOT / "docs" / "receipts" / "66a988ce.zrcpt.txt").read_text(encoding="utf-8").strip())
    page.click("#cCheck")
    page.wait_for_selector("#certResult[data-verdict=VALID]")
    assert "3 of 5" in page.locator("#certResult").inner_text()
    forged = tmp_path / "diploma-03.md"
    forged.write_bytes((CERTS / "documents" / "diploma-03.md").read_bytes().replace(b"Erlan Sample", MARK.encode()[:12]))
    page.set_input_files("#cFile", str(forged))
    page.wait_for_selector("#certResult[data-verdict=NOT_IN_BATCH]")
    page.fill("#cText", "Diploma " + MARK)
    page.wait_for_selector("#certResult[data-verdict=NOT_IN_BATCH]")
    page.wait_for_timeout(300)
    assert log == [], log                                              # the server saw nothing at all
    assert [r.url for r in requests] == []                             # nor did any other host
    cached = page.evaluate("""async () => {
      const out = [];
      for (const k of await caches.keys()) for (const r of await (await caches.open(k)).keys()) out.push(r.url);
      return out; }""")
    shell = json.loads((ROOT / "web" / "sw.js").read_text(encoding="utf-8").split("const SHELL = ", 1)[1].split(";", 1)[0])
    assert sorted(cached) == sorted(url + p.removeprefix("./") for p in shell)   # the static shell, nothing else
    assert not any(MARK[:12] in u or "diploma" in u for u in cached)
    assert problems == []
    context.close()


def test_story_plays_by_itself_and_its_verdicts_are_computed_in_the_page(server, browser):
    """The top of the page: the real batch seal, the one-character copy, VALID and REJECTED from Mor.verifyCertificate."""
    url, log = server
    context, page, problems, _ = _open(browser, url)
    page.wait_for_function("() => window.MorStory && window.MorStory.state().res")
    s = page.evaluate("() => window.MorStory.state()")
    assert s["playing"] and s["res"] == {"orig": True, "copy": False}
    assert page.locator("#story").get_attribute("data-orig") == "VALID"
    assert page.locator("#story").get_attribute("data-copy") == "REJECTED"
    assert "66a988ce" in page.locator("#sChain").inner_text() and "4763700" in page.locator("#sChain").inner_text()
    assert page.locator("#dCGpa ins").count() == 1 and len(page.locator("#dCGpa ins").inner_text()) == 1
    page.wait_for_function("() => window.MorStory.state().scene >= 1", timeout=8000)    # it advances by itself
    page.click("#sSkip")
    assert not page.evaluate("() => window.MorStory.state().playing")
    assert page.evaluate("() => document.activeElement.id") == "tabSeal"
    page.evaluate("() => window.MorStory.go(4)")
    href = page.locator("#sOwn a").first.get_attribute("href")
    assert href.startswith("https://mor-seal.pages.dev/api/check?txid=66a988ce") and "height=4763700" in href
    assert problems == []
    assert all(r["method"] == "GET" for r in log)
    context.close()


def test_story_with_reduced_motion_waits_and_steps_with_the_keyboard(server, browser):
    url, _ = server
    context, page, problems, _ = _open(browser, url, reduced_motion="reduce", locale="kk-KZ")
    page.wait_for_function("() => window.MorStory && window.MorStory.state().res")
    page.wait_for_timeout(4500)
    assert page.evaluate("() => window.MorStory.state()")["scene"] == 0     # no autoplay
    page.focus("#sNext")
    page.keyboard.press("Enter")
    page.keyboard.press("ArrowRight")
    assert page.evaluate("() => window.MorStory.state()")["scene"] == 2
    assert page.locator("#vO").inner_text() == "ЖАРАМДЫ" and page.locator("#vC").inner_text() == "ҚАБЫЛДАНБАДЫ"
    assert page.locator("#sCap").get_attribute("aria-live") == "polite"
    assert problems == []
    context.close()


@pytest.mark.parametrize("lang,valid,forged", [("en", "VALID", "NOT IN BATCH"), ("ru", "ДЕЙСТВИТЕЛЕН", "НЕТ В ПАКЕТЕ"),
                                               ("kk", "ЖАРАМДЫ", "ТОПТАМАДА ЖОҚ")])
def test_certificate_mode_in_three_languages_without_console_errors(server, browser, lang, valid, forged):
    url, _ = server
    context, page, problems, _ = _open(browser, url, locale={"en": "en-US", "ru": "ru-RU", "kk": "kk-KZ"}[lang])
    page.click("#tabCert")
    assert page.evaluate("() => location.hash") == "#certificate"
    page.select_option("#cSample", "1")
    page.click("#cLoadReal")
    page.wait_for_selector("#certResult[data-verdict=VALID]")
    assert page.locator("#certResult h3").inner_text() == valid
    page.click("#cLoadForged")
    page.wait_for_selector("#certResult[data-verdict=NOT_IN_BATCH]")
    assert page.locator("#certResult h3").inner_text() == forged
    assert page.locator("#panelSeal").is_hidden()
    assert problems == []
    context.close()


@pytest.mark.parametrize("lang,matched,mismatch,shown,not_shown", [
    ("en", "MATCHED", "MISMATCH", "FUNDS SHOWN", "NOT SHOWN"),
    ("ru", "СОВПАДАЕТ", "НЕ СОВПАДАЕТ", "СРЕДСТВА ПОКАЗАНЫ", "НЕ ПОКАЗАНО"),
    ("kk", "СӘЙКЕС", "СӘЙКЕС ЕМЕС", "ҚАРАЖАТ КӨРСЕТІЛДІ", "КӨРСЕТІЛМЕДІ")])
def test_grants_and_funds_mode_in_three_languages(server, browser, lang, matched, mismatch, shown, not_shown):
    url, log = server
    context, page, problems, requests = _open(browser, url + "#grants",
                                              locale={"en": "en-US", "ru": "ru-RU", "kk": "kk-KZ"}[lang])
    assert page.locator("#panelGrants").is_visible() and page.locator("#panelSeal").is_hidden()
    links = page.eval_on_selector_all("#gSealsV a, #fTxV a", "els => els.map(e => e.href)")
    assert len(links) == 4 and all(h.startswith("https://testnet.cipherscan.app/tx/") for h in links)
    assert links[-1].endswith("be4a972dbb3514dfa45a6c46364ff69c80d3b09e3551bff5ac66173284858e47")
    before = len(requests)
    for button, verdict, title in (("#gCheck", "OK", matched), ("#gEdit", "FAIL", mismatch), ("#gRaise", "FAIL", mismatch)):
        page.click(button)
        page.wait_for_selector(f"#gResult[data-verdict={verdict}]")
        assert page.locator("#gResult h3").inner_text() == title
    for button, verdict, title in (("#fCheck", "OK", shown), ("#fOther", "FAIL", not_shown), ("#fRaise", "FAIL", not_shown)):
        page.click(button)
        page.wait_for_selector(f"#fResult[data-verdict={verdict}]")
        assert page.locator("#fResult h3").inner_text() == title
    assert "4764913" in page.locator("#fTxV").inner_text()
    page.click("#tabCert")
    assert page.evaluate("() => location.hash") == "#certificate" and page.locator("#panelGrants").is_hidden()
    assert len(requests) == before                        # checking made no request at all
    assert problems == []
    context.close()


def test_install_hint_for_iphone_says_share_then_add_to_home_screen(server, browser):
    url, _ = server
    iphone = browser.new_context(locale="en-US", user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 "
                                            "(KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1",
                                 viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    page = iphone.new_page()
    page.goto(url)
    hint = page.locator("#install")
    assert hint.is_visible()
    assert "Share" in hint.inner_text() and "Add to Home Screen" in hint.inner_text()
    page.click("#installClose")
    assert hint.is_hidden()
    iphone.close()


def test_page_opened_from_disk_has_no_errors_and_no_worker(browser):
    page = browser.new_page(locale="en-US")
    problems = []
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.goto((SITE / "index.html").as_uri() + "#certificate")
    page.click("#cLoadReal")
    page.wait_for_selector("#certResult[data-verdict=VALID]")
    assert page.evaluate("() => navigator.serviceWorker ? navigator.serviceWorker.controller : null") is None
    assert page.locator("#install").is_hidden()
    assert problems == []
    page.close()
