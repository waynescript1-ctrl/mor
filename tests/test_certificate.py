"""Certificate mode (web/mor.js verifyCertificate, web/certificates.js): a diploma and the seal it names.

The five diplomas of examples/certificates were sealed in one salted batch, tx 66a988ce…, block 4763700, by the
published sealer wallet. Run under Node (18+) and compared with the Python code; the page itself is driven in
tests/test_browser.py.
"""

import base64
import json
import random
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from mor import hashing, site

ROOT = Path(__file__).resolve().parent.parent
CERTS = ROOT / "examples" / "certificates"
RECEIPTS = ROOT / "docs" / "receipts"
TX = "66a988ce0031327c012f41d2dcca18d65027e9dddd1c9f3a16e9d88081b0ac5a"
OTHER_BATCH_OF_FIVE = "975cd7e78cebe229555c619bd58ead0fc3c041286228846aee5b51a67562c080"
PAYMENT = "9f76e7ed02d46e7eb6901926d2b4aaf52960d4c2c45a2acec072cfa5bce23817"   # not a seal
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node not installed")


def _proof(name):
    return json.loads((CERTS / "proofs" / (name + ".mor-proof.json")).read_text(encoding="utf-8"))


def _zrcpt(tx8):
    return (RECEIPTS / f"{tx8}.zrcpt.txt").read_text(encoding="utf-8").strip()


def run_node(job, tmp_path):
    f = tmp_path / "job.json"
    f.write_text(json.dumps(job))
    r = subprocess.run(["node", str(ROOT / "tests" / "cert_check.js"), str(f)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_bundled_certificates_are_up_to_date_and_hold_no_extra_salt():
    """web/certificates.js is what `python -m mor site` writes; it holds commitments, never the batch's salts
    beyond those already inside each diploma's own proof, and never a viewing key."""
    js = (ROOT / "web" / "certificates.js").read_text(encoding="utf-8")
    assert js == site.certificates_js()
    data = site.certificates_data()
    manifest = json.loads((CERTS / "documents.mor-batch.json").read_text(encoding="utf-8"))
    assert data["txid"] == TX and data["height"] == 4763700 and data["size"] == 5
    assert data["batches"][TX]["leaves"] == [f["commitment"] for f in manifest["files"]]
    assert hashing.merkle_root(data["batches"][TX]["leaves"]) == manifest["root"]
    salts = set(re.findall(r'"salt": "([0-9a-f]{64})"', js))
    assert salts == {_proof(d["name"])["salt"] for d in data["docs"]}
    assert "uview" not in js
    for d in data["docs"]:
        assert base64.b64decode(d["b64"]) == (CERTS / "documents" / d["name"]).read_bytes()
    # only receipts of this wallet's seals, each the same text as in docs/receipts
    assert set(data["receipts"]) == {"66a988ce0031327c012f41d2dcca18d65027e9dddd1c9f3a16e9d88081b0ac5a",
                                     "2d0509e8bbf9470ed7c0f009786f5aa4895f6f23a6b98e0d2d8e00bfef89eae0",
                                     "975cd7e78cebe229555c619bd58ead0fc3c041286228846aee5b51a67562c080",
                                     "dacf40f5e30d0ce08d5f9e69baa09e75bdd70ccfcfd6cdc9946b7ba0bf2773b4",
                                     "dbec1b5f04443ec97402605a9b2f5e967a3ff1f8d393351ec2ee52c7a8cde41f"}
    assert PAYMENT not in data["receipts"]
    for tx, r in data["receipts"].items():
        assert r["zrcpt"] == _zrcpt(tx[:8])


@needs_node
def test_seal_references_parse_like_the_receipts_say(tmp_path):
    refs = [TX, TX.upper(), TX[:8], TX[:8] + "…", TX[:12] + "...", _zrcpt("66a988ce"), _zrcpt("2d0509e8"),
            json.dumps({"txid": TX}), "zz", "66a9", "ffffffff", "zrcpt1!!notbase64", ""]
    out = run_node({"refs": refs, "trees": [], "cases": []}, tmp_path)["refs"]
    for r in out[:6]:
        assert r["txid"] == TX
    assert [r.get("via") for r in out[:8]] == ["txid", "txid", "prefix", "prefix", "prefix", "receipt", "receipt", "json"]
    payload = json.loads(base64.b64decode(_zrcpt("2d0509e8")[6:] + "=="))
    assert out[6]["txid"] == payload["txid"] and out[6]["network"] == payload["net"] == "test"
    assert [r.get("error") for r in out[8:]] == ["format", "format", "unknownPrefix", "receipt", "empty"]


@needs_node
def test_merkle_root_same_as_python(tmp_path):
    rnd = random.Random(7)
    trees = [[f"{rnd.getrandbits(256):064x}" for _ in range(n)] for n in list(range(1, 18)) + [33, 100]]
    out = run_node({"refs": [], "trees": trees + [[], ["xyz"]], "cases": []}, tmp_path)["roots"]
    assert out[:-2] == [hashing.merkle_root(t) for t in trees]
    assert out[-2:] == [None, None]


@needs_node
def test_every_diploma_valid_and_every_cheat_not_in_batch(tmp_path):
    docs = sorted((CERTS / "documents").iterdir())
    cases = []
    for i, d in enumerate(docs):
        p = _proof(d.name)
        cases += [
            {"id": f"proof{i}", "file": str(d), "proof": str(CERTS / "proofs" / (d.name + ".mor-proof.json")), "ref": TX},
            {"id": f"salt{i}", "file": str(d), "salt": p["salt"], "ref": _zrcpt("66a988ce")},
            {"id": f"prefix{i}", "file": str(d), "salt": p["salt"], "ref": TX[:8] + "…"},
            {"id": f"nothing{i}", "file": str(d), "ref": TX},
        ]
    raw2 = (CERTS / "documents" / "diploma-02.md").read_bytes()
    forged = raw2.replace(b"3.88", b"3.98").decode()
    p2 = _proof("diploma-02.md")
    moved = dict(p2, index=3)
    bigger = dict(p2, size=6)
    cases += [
        {"id": "forged", "text": forged, "proof": p2, "ref": TX},
        {"id": "forgedSalt", "text": forged, "salt": p2["salt"], "ref": TX},
        {"id": "otherProof", "file": str(docs[0]), "proof": p2, "ref": TX},
        {"id": "wrongSalt", "file": str(docs[1]), "salt": _proof("diploma-01.md")["salt"], "ref": TX},
        {"id": "otherSeal", "file": str(docs[1]), "proof": p2, "ref": OTHER_BATCH_OF_FIVE},
        {"id": "payment", "file": str(docs[1]), "proof": p2, "ref": PAYMENT},
        {"id": "moved", "file": str(docs[1]), "proof": moved, "ref": TX},
        {"id": "bigger", "file": str(docs[1]), "proof": bigger, "ref": TX},
        {"id": "notProof", "file": str(docs[1]), "proof": {"format": "something"}, "ref": TX},
        {"id": "badRef", "file": str(docs[1]), "proof": p2, "ref": "hello"},
        {"id": "badSalt", "file": str(docs[1]), "salt": "12", "ref": TX},
    ]
    out = {c["id"]: c for c in run_node({"refs": [], "trees": [], "cases": cases}, tmp_path)["cases"]}
    for i, d in enumerate(docs):
        p = _proof(d.name)
        for kind in ("proof", "salt", "prefix"):
            r = out[f"{kind}{i}"]
            assert (r["valid"], r["index"], r["size"], r["height"]) == (True, i, 5, 4763700), (kind, i, r)
            assert r["commitment"] == hashing.commit_bytes(d.read_bytes(), p["salt"]) == p["commitment"]
        assert (out[f"nothing{i}"]["valid"], out[f"nothing{i}"]["reason"]) == (False, "needSalt")
    expect = {"forged": "leaf", "forgedSalt": "leaf", "otherProof": "leaf", "wrongSalt": "leaf",
              "otherSeal": "otherBatch", "payment": "unknownSeal", "moved": "otherBatch", "bigger": "otherBatch",
              "notProof": "badProof", "badRef": "ref:format", "badSalt": "badSalt"}
    for cid, reason in expect.items():
        assert (out[cid]["valid"], out[cid]["reason"]) == (False, reason), cid
    # the Python code agrees that the forged copy is no leaf of the sealed root
    leaf = hashing.commit_bytes(forged.encode(), p2["salt"])
    assert hashing.root_from_path(leaf, p2["index"], p2["size"], p2["path"]) != p2["root"]


def test_page_has_the_certificate_mode_and_makes_no_request():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    for needed in ('id="tabCert"', 'id="panelCert"', '<script src="certificates.js"></script>',
                   '<script src="cert.js"></script>', 'id="cFile"', 'id="cText"', 'id="cRef"', 'id="cProof"', 'id="cSalt"'):
        assert needed in html, needed
    for f in ("cert.js", "pwa.js"):
        src = (ROOT / "web" / f).read_text(encoding="utf-8")
        for bad in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "EventSource", "innerHTML", "outerHTML",
                    "insertAdjacentHTML", "document.write", "eval(", "new Function", "caches."):
            assert bad not in src, (f, bad)


@pytest.mark.parametrize("f", ["cert.js", "pwa.js"])
def test_certificate_and_install_texts_are_trilingual(f):
    src = (ROOT / "web" / f).read_text(encoding="utf-8")
    blocks = re.split(r"\n    (?:en|ru|kk): \{", src)[1:]
    keys = [set(re.findall(r"(?:^ {6}|, |\{ )([A-Za-z]\w*): ", b.split("\n    },")[0], re.M)) for b in blocks]
    assert len(keys) == 3 and keys[0] == keys[1] == keys[2] and len(keys[0]) > 3
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    if f == "cert.js":
        for k in re.findall(r'data-c18n="(\w+)"', html):
            assert k in keys[0], k
