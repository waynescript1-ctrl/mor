"""The optional "Check on the chain" step: web/mor.js chainCheck and mor/explorer.py, with a stubbed fetch.

The answers come from tests/fixtures/explorer-975cd7e7.json, recorded from the public CipherScan testnet API
for the Ashyq Qor batch seal; no test touches the network. Both implementations get the same cases and must
give the same verdicts, and neither may ask anything but the one explorer, or anything at all for bad input.
"""

import copy
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from mor import explorer
from mor.cli import main

ROOT = Path(__file__).resolve().parent.parent
FIX = json.loads((ROOT / "tests" / "fixtures" / "explorer-975cd7e7.json").read_text(encoding="utf-8"))["urls"]
BASE = explorer.EXPLORER_API["test"]
TX = "975cd7e78cebe229555c619bd58ead0fc3c041286228846aee5b51a67562c080"
TX_URL, BLOCK_URL = f"{BASE}/api/tx/{TX}", f"{BASE}/api/block/4762217"


def _case(height=4762217, txid=TX, network="test", throws=False, edit=None):
    urls = copy.deepcopy(FIX)
    if edit:
        edit(urls)
    return {"txid": txid, "height": height, "network": network, "throws": throws, "urls": urls}


def _unmined(u):
    u[TX_URL][1].update(blockHeight=None, blockHash=None, status="pending", confirmations=0)


def _other_block_hash(u):
    u[BLOCK_URL][1]["hash"] = "00" * 32


def _not_listed(u):
    u[BLOCK_URL][1]["transactions"] = [t for t in u[BLOCK_URL][1]["transactions"] if t["txid"] != TX]
    u[BLOCK_URL][1]["transaction_count"] = len(u[BLOCK_URL][1]["transactions"])


def _forget_tx(u):
    del u[TX_URL]


CASES = {
    "real": (_case(), True, "match", ["tx:pass", "mined:pass", "height:pass", "block:pass"], [TX_URL, BLOCK_URL]),
    "wrongHeight": (_case(height=4762216), False, "fail", ["tx:pass", "mined:pass", "height:fail"], [TX_URL]),
    "unknownTx": (_case(edit=_forget_tx), False, "fail", ["tx:fail"], [TX_URL]),
    "unmined": (_case(edit=_unmined), False, "fail", ["tx:pass", "mined:fail"], [TX_URL]),
    "otherBlock": (_case(edit=_other_block_hash), False, "fail",
                   ["tx:pass", "mined:pass", "height:pass", "block:fail"], [TX_URL, BLOCK_URL]),
    "notListed": (_case(edit=_not_listed), False, "fail",
                  ["tx:pass", "mined:pass", "height:pass", "block:fail"], [TX_URL, BLOCK_URL]),
    "offline": (_case(throws=True), False, "error", [], [TX_URL]),
    "badTxid": (_case(txid="../../admin"), False, "badInput", [], []),
    "mainnet": (_case(network="main"), False, "unsupported", [], []),
}


def _py(c):
    asked = []

    def fetch(url):
        asked.append(url)
        if c["throws"]:
            raise OSError("network unreachable")
        if url not in c["urls"]:
            return 404, {"error": "Transaction not found"}
        return tuple(c["urls"][url])
    r = explorer.check(c["txid"], c["height"], c["network"], fetch)
    return r, asked


@pytest.mark.parametrize("name", list(CASES))
def test_python_explorer_check(name):
    c, ok, status, steps, asked_want = CASES[name]
    r, asked = _py(c)
    assert (r.ok, r.status, [f"{s['id']}:{s['status']}" for s in r.steps], asked) == (ok, status, steps, asked_want)
    if name == "real":
        assert r.block_time == "2026-12-19T11:24:25Z" and r.confirmations > 0


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_browser_chain_check_same_verdicts(tmp_path):
    f = tmp_path / "job.json"
    f.write_text(json.dumps({"cases": [v[0] for v in CASES.values()]}))
    r = subprocess.run(["node", str(ROOT / "tests" / "chain_check.js"), str(f)], capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    for (name, (c, ok, status, steps, asked)), got in zip(CASES.items(), out):
        assert (got["ok"], got["status"], got["steps"], got["asked"]) == (ok, status, steps, asked), name
        py, _ = _py(c)
        assert got["blockTime"] == py.block_time, name
    assert out[0]["blockTime"] == "2026-12-19T11:24:25Z"


def test_page_may_contact_only_the_explorer_and_only_on_a_click():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', html).group(1)
    assert f"connect-src {BASE};" in csp                       # one host, nothing else
    assert "default-src 'none'" in csp or "img-src 'none'" in csp
    mor_js = (ROOT / "web" / "mor.js").read_text(encoding="utf-8")
    assert f'test: "{BASE}"' in mor_js and "fetch(" not in mor_js.replace("fetchFn(", "")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert app.count("fetch") == 1 and "XMLHttpRequest" not in app and "sendBeacon" not in app
    i = app.index("fetch")
    handler = app.rfind('addEventListener("click"', 0, i)
    assert handler != -1 and i - handler < 400                 # the request is made inside a click handler


def test_cli_check_explorer_with_stubbed_network(monkeypatch, capsys):
    calls = []

    def fake(url, timeout=20.0):
        calls.append(url)
        return tuple(FIX[url]) if url in FIX else (404, {"error": "Transaction not found"})
    monkeypatch.setattr(explorer, "http_fetch", fake)
    assert main(["check-explorer", TX, "--height", "4762217"]) == 0
    out = capsys.readouterr().out
    assert "MATCH" in out and "cannot prove" in out and "IP address" in out
    assert main(["check-explorer", TX, "--height", "4762216"]) == 1
    assert main(["check-explorer", TX]) == 0                   # height learned from the explorer, then checked
    assert "block height taken from the explorer: 4762217" in capsys.readouterr().out
    assert main(["check-explorer", "ab" * 32]) == 1            # unknown transaction
    assert main(["check-explorer", "not-a-txid"]) == 2
    assert all(u.startswith(BASE + "/api/") for u in calls)
