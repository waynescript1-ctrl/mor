"""Installable page (PWA): manifest, icons, and a service worker that keeps the static shell and nothing else.
The behaviour in a real browser (registers, reloads offline, a checked file never leaves) is in test_browser.py."""

import json
import re
import struct
from pathlib import Path

from mor import site

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"


def _png_size(path: Path) -> tuple[int, int]:
    b = path.read_bytes()
    assert b[:8] == b"\x89PNG\r\n\x1a\n", path
    return struct.unpack(">II", b[16:24])


def test_manifest_is_installable():
    m = json.loads((WEB / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert m["name"] and m["short_name"] == "mor"
    assert m["start_url"] == "./" and m["scope"] == "./" and m["display"] == "standalone"
    sizes = {(i["sizes"], i.get("purpose", "any")) for i in m["icons"]}
    assert {("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")} <= sizes
    for icon in m["icons"]:
        f = WEB / icon["src"]
        assert f.is_file(), icon["src"]
        if icon["type"] == "image/png":
            w, h = _png_size(f)
            assert f"{w}x{h}" == icon["sizes"], icon["src"]
    assert _png_size(WEB / "icons" / "apple-touch-icon.png") == (180, 180)


def test_page_links_manifest_icons_and_ios_tags():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for tag in ('<link rel="manifest" href="manifest.webmanifest">', '<link rel="apple-touch-icon" href="icons/apple-touch-icon.png">',
                '<meta name="apple-mobile-web-app-capable" content="yes">', '<meta name="theme-color"',
                '<script src="pwa.js"></script>', 'id="install"'):
        assert tag in html, tag
    csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', html).group(1)
    for d in ("default-src 'none'", "worker-src 'self'", "manifest-src 'self'", "script-src 'self'"):
        assert d in csp, d


def test_service_worker_is_generated_and_caches_only_the_shell():
    sw = (WEB / "sw.js").read_text(encoding="utf-8")
    assert sw == site.sw_js()                                   # up to date with `python -m mor site`
    shell = json.loads(sw.split("const SHELL = ", 1)[1].split(";", 1)[0])
    assert shell == ["./"] + list(site.SHELL)
    for f in site.SHELL:
        assert (WEB / f).is_file(), f
    # no document, proof, seal list or poster is kept; only the page's own code, data and icons
    assert not any(p.startswith("example/") or p.endswith((".md", ".json", ".csv")) for p in shell)
    assert "mor-poster.png" not in shell and "sw.js" not in shell
    # it stores only at install time (addAll of the shell); it never writes what it fetched later
    assert "cache.put" not in sw and ".put(" not in sw and sw.count("addAll(SHELL)") == 1
    assert 'if (req.method !== "GET") return;' in sw and "if (!SHELL_URLS.has(key)) return;" in sw
    # the version changes with the shell, so an installed copy updates
    assert re.search(r'const VERSION = "([0-9a-f]{16})"', sw).group(1) == site.shell_version()


def test_service_worker_registers_only_over_http_and_install_hint_covers_ios():
    pwa = (WEB / "pwa.js").read_text(encoding="utf-8")
    assert 'navigator.serviceWorker.register("sw.js")' in pwa and "servedOverHttp" in pwa
    assert "Add to Home Screen" in pwa and "beforeinstallprompt" in pwa


def test_dist_site_has_the_installable_files():
    dist = ROOT / "dist" / "site"
    for f in site.PAGE_FILES:
        assert (dist / f).read_bytes() == (WEB / f).read_bytes(), f
    for sub in ("documents", "proofs"):
        for src in (ROOT / "examples" / "certificates" / sub).iterdir():
            assert (dist / "example" / "certificates" / sub / src.name).read_bytes() == src.read_bytes()
