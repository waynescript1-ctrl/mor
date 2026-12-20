"""The online checker (functions/, Cloudflare Pages Functions on mor-seal.pages.dev) under Node, with a stubbed
explorer: tests/live_api_check.mjs. Plus: the seals it knows are the published ones, and the page links to it
without contacting anything new by itself."""

import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _live_seals():
    spec = importlib.util.spec_from_file_location("live_seals", ROOT / "tools" / "live_seals.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_function_logic_under_node():
    r = subprocess.run(["node", "--test", "tests/live_api_check.mjs"], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-2000:]
    assert re.search(r"^# fail 0$", r.stdout, re.M), r.stdout[-2000:]


def test_bundled_seals_are_the_published_ones():
    text = (ROOT / "functions" / "_lib" / "seals.js").read_text(encoding="utf-8")
    bundled = json.loads(text[text.index("{"):text.rindex("}") + 1])
    fresh = {s["txid"]: s for s in _live_seals().registry()["seals"]}
    assert len(bundled["seals"]) >= 12
    for s in bundled["seals"]:                     # nothing in it that the published files do not say
        assert fresh.get(s["txid"]) == s, s["txid"]
    known = {s["txid"][:8] for s in bundled["seals"]}
    assert {"975cd7e7", "e587969e", "be4a972d", "66a988ce"} <= known


def test_page_links_to_the_checker_and_still_contacts_only_the_explorer():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "/api/check?txid=" in app and 'rel = "noopener noreferrer"' in app
    for key in ("liveBtn", "liveHint"):
        assert app.count(f"{key}:") == 3           # en, ru, kk
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert "connect-src https://api.testnet.cipherscan.app;" in html
    check = (ROOT / "functions" / "_lib" / "check.js").read_text(encoding="utf-8")
    assert 'EXPLORER = "https://api.testnet.cipherscan.app"' in check
    assert not re.search(r"(?i)api[_-]?key|secret|token", check)
