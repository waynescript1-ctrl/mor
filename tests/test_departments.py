"""examples/departments: two departments, two wallets, two viewing keys, two live testnet seals.

Offline checks of what the run log and disclosure.json claim: each department's document gives the memo its
receipt holds, the published keys are viewing keys (never spending keys) of two different wallets, and the
recorded 2x2 matrix is "each key opens its own department's seal and nothing of the other's".
"""

from __future__ import annotations

import json
from pathlib import Path

from mor import hashing, memo
from mor.verify import key_fingerprint, read_viewing_key

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "examples" / "departments"
LOG = ROOT / "docs" / "runs" / "departments-2026-12-20.txt"


def disclosure() -> dict:
    return json.loads((D / "disclosure.json").read_text(encoding="utf-8"))


def test_each_document_gives_its_sealed_memo():
    for dep in disclosure()["departments"]:
        doc = ROOT / dep["doc"]
        receipt = json.loads(Path(str(doc) + ".mor.json").read_text(encoding="utf-8"))
        c = hashing.commit_file(doc, None)
        assert receipt["commitment"] == c and receipt["txid"] == dep["txid"]
        assert dep["memo"] == receipt["memo"] == memo.seal_memo(c, salted=False, prev=None)


def test_two_different_viewing_keys_and_no_spending_key_published():
    deps = disclosure()["departments"]
    fps = [key_fingerprint(read_viewing_key(ROOT / d["ufvk_file"])) for d in deps]
    assert fps == [d["key_fingerprint"] for d in deps]
    assert len(set(fps)) == 2 and len({d["txid"] for d in deps}) == 2
    for f in D.rglob("*"):
        if f.is_file():
            text = f.read_text(encoding="utf-8", errors="ignore")
            assert "secret-extended" not in text and "usecrettest" not in text and "uxsk" not in text
    for d in deps:
        assert (ROOT / d["ufvk_file"]).read_text(encoding="ascii").startswith("uviewtest1")


def test_matrix_each_key_opens_only_its_own_department():
    doc = disclosure()
    deps = {d["name"]: d for d in doc["departments"]}
    assert len(doc["matrix"]) == 4
    for row in doc["matrix"]:
        own = deps[row["key"]]["txid"] == row["txid"]
        if own:
            assert row["result"] == "VALID" and row["memo_seen"] == deps[row["key"]]["memo"] and row["exit"] == 0
        else:
            assert row["result"] == "NOT VALID" and row["memo_seen"] is None and row["exit"] == 1
            assert "opens none" in row["reason"]


def test_run_log_holds_the_same_transactions_and_verdicts():
    log = LOG.read_text(encoding="utf-8")
    doc = disclosure()
    for d in doc["departments"]:
        assert d["txid"] in log and d["memo"] in log and d["key_fingerprint"] in log
        assert f"mined in block {d['height']}" in log
    assert log.count("VALID  the Mör seal") == 2
    assert log.count("NOT VALID  this viewing key opens none") == 2
    assert doc["fees_zat_total"] <= 200_000          # at most 0.002 TAZ
