"""The page's Grants and funds mode (web/records.js, web/grants.js): seals 9 to 12 re-checked in the browser code
must give what mor grant-check and mor funds-check give on the same files. Needs Node 18+; the page itself is
driven in tests/test_browser.py."""

import base64
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from mor import funds, grants, records, site
from mor.cli import _seal_list

ROOT = Path(__file__).resolve().parent.parent
GRANT = ROOT / "examples" / "grant-milestone"
POF = ROOT / "examples" / "proof-of-funds"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
SEAL_TXIDS = {"e587969ee0537ffc4925dfe61823675632afaf5eb1e6a81d7bff287664c337d6": 4764896,
              "cf6e4d3af01789d2ba90ec31aad6b9f35a882c03e11e0f7808933c0b163a1741": 4764901,
              "8d4465169109be9df3c81a0ea77069def601e8ae2bd37f0e421ecdefc769e4d3": 4764905}
FUNDS_TX = "be4a972dbb3514dfa45a6c46364ff69c80d3b09e3551bff5ac66173284858e47"


@pytest.fixture(scope="module")
def node_out(tmp_path_factory):
    if not shutil.which("node"):
        pytest.skip("node not installed")
    r = subprocess.run(["node", str(ROOT / "tests" / "grants_check.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_bundled_records_are_up_to_date_and_link_the_real_seals():
    assert (ROOT / "web" / "records.js").read_text(encoding="utf-8") == site.records_js()
    d = site.records_data()
    for s in d["grant"]["spends"]:
        assert SEAL_TXIDS[s["txid"]] == s["height"]
        assert s["explorerTx"] == "https://testnet.cipherscan.app/tx/" + s["txid"]
        assert base64.b64decode(s["recordB64"]) == (GRANT / s["record"]).read_bytes()
        assert base64.b64decode(s["receiptB64"]) == (GRANT / "spends" / s["receiptFile"]).read_bytes()
    f = d["funds"]
    assert f["zreceipt"]["txid"] == FUNDS_TX and f["explorerTx"].endswith(FUNDS_TX) and f["height"] == 4764913
    assert base64.b64decode(f["claimB64"]) == (POF / "funds-claim.json").read_bytes()
    assert "uview" not in site.records_js()                              # no viewing key, only what examples/ holds
    assert (ROOT / "dist" / "site" / "records.js").read_bytes() == (ROOT / "web" / "records.js").read_bytes()
    assert (ROOT / "dist" / "site" / "grants.js").read_bytes() == (ROOT / "web" / "grants.js").read_bytes()


@needs_node
def test_report_matched_like_grant_check(node_out, capsys):
    py = grants.check_report(GRANT / "report.json", _seal_list([str(GRANT / "spend-seals.testnet.json")]), "list")
    js = node_out["report"]
    assert py.ok and js["ok"]
    assert [(s["record"], s["ok"], s["seal"]["txid"], s["seal"]["height"]) for s in js["spends"]] == \
        [(s.record, s.ok, s.seal["txid"], s.seal["height"]) for s in py.spends]
    assert [(x["line"], x["spent"], x["cap"]) for x in js["lines"]] == \
        [("hardware_software", "120.00", "300.00"), ("services", "900.00", "1500.00"), ("compensation", "2000.00", "4000.00")]
    assert js["total"] == js["reported"] == "3020.00"


@needs_node
def test_edited_invoice_and_raised_total_mismatch_like_the_run_log(node_out, tmp_path):
    js = node_out["editedInvoice"]
    assert not js["ok"] and [s["problems"] for s in js["spends"]] == [[], ["receipt"], []]
    assert js["total"] == "2120.00" and not js["totalOk"]
    # the same edit through the Python code
    copy = tmp_path / "g"
    shutil.copytree(GRANT, copy)
    inv = copy / "spends" / "review-invoice-2026-11.txt"
    inv.write_bytes(inv.read_bytes().replace(b"900.00 USD", b"1900.00 USD"))
    py = grants.check_report(copy / "report.json", _seal_list([str(copy / "spend-seals.testnet.json")]), "list")
    assert not py.ok and [s.ok for s in py.spends] == [s["ok"] for s in js["spends"]]
    raised = node_out["raisedTotal"]
    assert not raised["ok"] and all(s["ok"] for s in raised["spends"]) and raised["reported"] == "3500.00"
    log = (ROOT / "docs" / "runs" / "grants-and-funds-2026-12-20.txt").read_text(encoding="utf-8")
    assert "add up to 2120.00 USD (DIFFERENT)" in log and "reported total 3500.00 USD" in log


@needs_node
def test_funds_shown_and_refused_like_funds_check(node_out):
    salt = json.loads((POF / "funds-claim.json.mor.json").read_text(encoding="utf-8"))["salt"]
    z = records.load_disclosed(POF / "zreceipt.verified.json")
    py = funds.check_disclosed(POF / "funds-claim.json", salt, z, "nonce-48d5f049c99f719c")
    js = node_out["funds"]
    assert py.ok and js["ok"] and js["txid"] == FUNDS_TX and js["value"] == 500000 == js["threshold"]
    assert [c["ok"] for c in js["checks"]] == [ok for ok, _ in py.checks]
    other = node_out["otherChallenge"]
    assert not other["ok"] and [c["ok"] for c in other["checks"]] == [True, True, False]
    raised = node_out["raisedThreshold"]
    assert not raised["ok"] and [c["ok"] for c in raised["checks"]] == [False, False, True]


def test_grants_mode_is_on_the_page_trilingual_and_makes_no_request():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    for needed in ('id="tabGrants"', 'id="panelGrants"', '<script src="records.js"></script>',
                   '<script src="grants.js"></script>', 'id="gCheck"', 'id="fCheck"', 'id="gResult"', 'id="fResult"'):
        assert needed in html, needed
    src = (ROOT / "web" / "grants.js").read_text(encoding="utf-8")
    for bad in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "innerHTML", "outerHTML", "insertAdjacentHTML",
                "document.write", "eval(", "new Function"):
        assert bad not in src, bad
    blocks = re.split(r"\n    (?:en|ru|kk): \{", src)[1:]
    keys = [set(re.findall(r"(?:^ {6}|, |\{ )([A-Za-z]\w*): ", b.split("\n    },")[0], re.M)) for b in blocks]
    assert len(keys) == 3 and keys[0] == keys[1] == keys[2] and len(keys[0]) > 20
    for k in re.findall(r'data-g18n="(\w+)"', html):
        assert k in keys[0], k
