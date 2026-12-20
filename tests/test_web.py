"""The browser checker (web/mor.js) must give the same answers as the Python code. Needs Node 18+."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from mor import hashing, memo
from mor.cli import main

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node not installed")

MEMOS = [memo.seal_memo("aa" * 32), memo.seal_memo("aa" * 32, True), memo.batch_memo("bb" * 32, 9),
         memo.supersede_memo("aa" * 32, "cc" * 32), "MOR1|" + "AA" * 32, "hello", "MOR1|" + "aa" * 32 + "|B0",
         "MOR1|SUPERSEDE|" + "aa" * 32 + "|" + "aa" * 32, ""]


def run_node(job, tmp_path):
    f = tmp_path / "job.json"
    f.write_text(json.dumps(job))
    r = subprocess.run(["node", str(ROOT / "tests" / "web_check.js"), str(f)], capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_same_answers_as_python(tmp_path):
    demo = tmp_path / "demo"
    assert main(["demo", "--out", str(demo)]) == 0
    seals = str(demo / "seals.json")
    contract_salt = json.loads((demo / "contract_rent.txt.mor.json").read_text())["salt"]
    files = [demo / "contract_rent.txt", demo / "thesis_draft_v1.txt", demo / "lab_notebook" / "page_02.txt"]
    cs = [hashing.merkle_root([hashing.commit_bytes(bytes([i]))]) for i in range(11)]
    paths = [{"commitment": cs[i], "index": i, "size": 11, "path": hashing.merkle_path(cs, i)} for i in range(11)]
    job = {
        "commits": [{"file": str(f), "salt": s} for f in files for s in (None, contract_salt)],
        "paths": paths,
        "memos": MEMOS,
        "checks": [
            {"file": str(demo / "contract_rent.txt"), "seals": seals, "salt": contract_salt},
            {"file": str(demo / "contract_rent.txt"), "seals": seals},
            {"file": str(demo / "thesis_draft_v1.txt"), "seals": seals},  # edited after sealing
            {"file": str(demo / "lab_notebook" / "page_04.txt"), "seals": seals,
             "proof": str(demo / "lab_notebook" / "page_04.txt.mor-proof.json")},
            {"file": str(demo / "receipt_0001.txt"), "seals": seals},
        ],
    }
    out = run_node(job, tmp_path)
    assert out["commits"] == [hashing.commit_file(f, s) for f in files for s in (None, contract_salt)]
    assert out["roots"] == [hashing.merkle_root(cs)] * 11
    assert out["kinds"] == [memo.parse(m).kind for m in MEMOS]
    assert [c["found"] for c in out["checks"]] == [True, False, False, True, True]


def test_version_chain_same_as_python(tmp_path):
    from mor.chain import ChainMemo
    from mor.verify import find
    T = ["11" * 32, "22" * 32, "33" * 32, "44" * 32]
    texts = [memo.seal_memo("aa" * 32), memo.seal_memo("bb" * 32, prev=T[0]), memo.seal_memo("cc" * 32, prev=T[1]),
             memo.supersede_memo("cc" * 32, "dd" * 32)]
    heights = [10, 20, 30, None]
    cms = [ChainMemo(t, m, h, None, 1) for t, m, h in zip(T, texts, heights)]
    seals = [{"txid": t, "memo": m, "height": h} for t, m, h in zip(T, texts, heights)]
    targets = ["aa" * 32, "bb" * 32, "cc" * 32, "dd" * 32, "ee" * 32]
    out = run_node({"commits": [], "paths": [], "memos": [], "versions": [{"seals": seals, "commitment": c} for c in targets]},
                   tmp_path)
    for c, got in zip(targets, out["versions"]):
        want = find(c, cms).version
        if want is None:
            assert got is None
            continue
        assert got["number"] == want["number"] and got["superseded"] == want["superseded"]
        assert [x["txid"] for x in got["replaces"]] == [x["txid"] for x in want["replaces"]]
        assert [x["txid"] for x in got["replaced_by"]] == [x["txid"] for x in want["replaced_by"]]


def test_viewing_key_rules_same_as_python(tmp_path):
    from mor.verify import key_fingerprint, parse_viewing_key
    keys = ["uviewtest1" + "q" * 40, "uviewmock1" + "ab" * 24, "secret-extended-key-main1qqqq", "hello",
            "abandon ability able about above absent absorb abstract absurd abuse access accident"]
    out = run_node({"commits": [], "paths": [], "memos": [], "keys": keys}, tmp_path)["keys"]
    for k, got in zip(keys, out):
        try:
            parse_viewing_key(k)
            assert got["problem"] is None and got["fp"] == key_fingerprint(k)
        except ValueError:
            assert got["problem"] in ("spending", "format")
    assert [g["problem"] for g in out] == [None, None, "spending", "format", "spending"]


def test_org_key_field_never_echoes_the_key():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    body = app[app.index("async function orgNotes"):app.index("async function setFile")]
    assert 'orgkey").value' in body and "fp" in body
    assert "textContent = text" not in body and "el(\"p\", text" not in body
    assert "orgkey" in (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def test_page_is_offline_and_trilingual():
    """Offline unless "Check on the chain" is pressed (tests/test_explorer.py pins that one host and the click)."""
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert "connect-src https://api.testnet.cipherscan.app;" in html
    assert not re.search(r"<script[^>]+src=\"https?:", html)
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    keys = [set(re.findall(r"^\s{6}(\w+):", block.split("\n    },")[0], re.M)) for block in re.split(r"\n    (?:en|ru|kk): \{", app)[1:]]
    assert len(keys) == 3 and keys[0] == keys[1] == keys[2]
    assert app.count("fetch(") == 1 and "XMLHttpRequest" not in app


def test_live_testnet_seal_list(tmp_path):
    """proof/seals.testnet.json was exported from a watch-only zecd wallet built from proof/sealer.ufvk.txt."""
    job = {"commits": [], "paths": [], "memos": [], "checks": [
        {"file": str(ROOT / "proof" / "sealed-on-testnet.txt"), "seals": str(ROOT / "proof" / "seals.testnet.json")}]}
    out = run_node(job, tmp_path)
    assert out["checks"] == [{"found": True, "height": 4762100, "superseded": 0, "revoked": 0}]


def test_live_testnet_batch_of_fund_documents(tmp_path):
    """examples/ashyq-qor-q4: each document with its own proof, against the exported seal list and alone."""
    ex = ROOT / "examples" / "ashyq-qor-q4"
    docs = sorted((ex / "documents").iterdir())
    pairs = [{"file": str(d), "proof": str(ex / "proofs" / (d.name + ".mor-proof.json"))} for d in docs]
    job = {"commits": [], "paths": [], "memos": [], "proofOnly": pairs,
           "checks": [{**p, "seals": str(ex / "seals.testnet.json")} for p in pairs]}
    out = run_node(job, tmp_path)
    assert out["checks"] == [{"found": True, "height": 4762217, "superseded": 0, "revoked": 0}] * len(docs)
    assert out["proofOnly"] == [{"inBatch": True, "height": 4762217}] * len(docs)


def test_bundled_example_original_changed_and_cheats(tmp_path):
    """web/example.js: the page's buttons and every "try to cheat" case, through the same verifyExample."""
    import base64
    from mor.site import DOCS
    out = run_node({"commits": [], "paths": [], "memos": [], "example": str(ROOT / "web" / "example.js")},
                   tmp_path)["example"]
    assert [e["name"] for e in out] == [d[0] for d in DOCS]
    ex = ROOT / "examples" / "ashyq-qor-q4"
    for e, (name, find, replace, _) in zip(out, DOCS):
        raw = (ex / "documents" / name).read_bytes()
        assert base64.b64decode(e["b64"]) == raw                       # bundled bytes are the sealed bytes
        assert e["orig"]["ok"] and e["orig"]["failed"] is None
        assert e["orig"]["height"] == 4762217
        assert e["orig"]["txid"].startswith("975cd7e7")
        assert e["orig"]["steps"] == ["leaf:pass", "root:pass", "sealed:pass", "claim:pass", "who:pass"]
        proof = json.loads((ex / "proofs" / (name + ".mor-proof.json")).read_text(encoding="utf-8"))
        changed = base64.b64decode(e["changedB64"])
        assert changed == raw.replace(find.encode(), replace.encode(), 1) and changed != raw
        # the Python code agrees: the changed copy's leaf is not the sealed one and its root is not the sealed root
        leaf = hashing.commit_bytes(changed, proof["salt"])
        assert e["changed"]["leaf"] == leaf != proof["commitment"]
        assert e["changed"]["root"] == hashing.root_from_path(leaf, proof["index"], proof["size"], proof["path"])
        assert e["changed"]["root"] != proof["root"]
        assert not e["changed"]["ok"] and e["changed"]["failed"] == "leaf"
        assert e["changed"]["steps"][:3] == ["leaf:fail", "root:fail", "sealed:skip"]
        n = raw[:raw.index(find.encode())].count(b"\n") + 1
        assert e["line"]["line"] == n and replace in e["line"]["after"] and find in e["line"]["before"]
        assert [(c["id"], c["ok"], c["failed"]) for c in e["cheats"]] == [
            ("changed", False, "leaf"), ("foreignRoot", False, "sealed"), ("wrongClaim", False, "claim"),
            ("indexSwap", False, "root"), ("otherWallet", False, "who")]


def test_example_and_site_are_up_to_date(tmp_path):
    """web/example.js and dist/site are what `python -m mor site` writes from examples/ashyq-qor-q4."""
    from mor import site
    from mor.verify import key_fingerprint, read_viewing_key
    assert (ROOT / "web" / "example.js").read_text(encoding="utf-8") == site.example_js()
    data = site.example_data()
    assert data["orgKeyFingerprint"] == key_fingerprint(read_viewing_key(ROOT / "proof" / "sealer.ufvk.txt"))
    assert data["orgKeyFingerprint"] == data["seals"]["viewing_key_sha256"]
    assert "uview" not in site.example_js()                             # only the fingerprint, never the key
    dist = ROOT / "dist" / "site"
    for f in site.PAGE_FILES:
        assert (dist / f).read_bytes() == (ROOT / "web" / f).read_bytes(), f
    for name, *_ in site.DOCS:
        assert (dist / "example" / "documents" / name).read_bytes() == \
            (ROOT / "examples" / "ashyq-qor-q4" / "documents" / name).read_bytes()
        assert (dist / "example" / "proofs" / (name + ".mor-proof.json")).is_file()


def test_page_builds_text_safely():
    """Everything shown comes from textContent / createElement; no HTML strings are ever parsed."""
    for f in ("app.js", "mor.js"):
        src = (ROOT / "web" / f).read_text(encoding="utf-8")
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
            assert bad not in src, (f, bad)
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert '<script src="example.js"></script>' in html and "connect-src https://api.testnet.cipherscan.app;" in html


def test_open_graph_tags_and_poster():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    for prop in ("og:title", "og:description", "og:image"):
        assert f'property="{prop}"' in html
    assert 'content="https://mor-seal.pages.dev/mor-poster.png"' in html  # crawlers need an absolute address
    png = (ROOT / "web" / "mor-poster.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
