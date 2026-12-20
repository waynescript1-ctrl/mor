"""Revocation: the sealer withdraws a sealed commitment (MOR1|REVOKE|<hash>[|reason]); verify answers REVOKED."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from mor import hashing, memo
from mor.chain import ChainMemo
from mor.cli import main
from mor.verify import describe, find

A, B = "aa" * 32, "bb" * 32
T1, T2, T3 = "11" * 32, "22" * 32, "33" * 32
ROOT = Path(__file__).resolve().parents[1]


def cm(txid, text, height):
    return ChainMemo(txid, text, height, None if height is None else f"t{height}", 0 if height is None else 5)


def test_memo_roundtrip_and_strict_grammar():
    assert memo.revoke_memo(A) == "MOR1|REVOKE|" + A
    s = memo.parse(memo.revoke_memo(A, "issued-in-error"))
    assert (s.kind, s.digest, s.reason) == ("revoke", A, "issued-in-error")
    for bad in ("MOR1|REVOKE|" + A + "|Bad Reason", "MOR1|REVOKE|" + A + "|x|y", "MOR1|REVOKE|" + A.upper(),
                "MOR1|REVOKE|" + A + "|" + "a" * 33, "MOR1|REVOKE", "MOR1|REVOKE|" + A + "|-x", "MOR1|REVOKE|" + A + "|"):
        assert memo.parse(bad).kind == "foreign", bad
    for bad in ("Has Space", "a" * 33, "кириллица", "-lead"):
        with pytest.raises(memo.MemoError):
            memo.revoke_memo(A, bad)
    with pytest.raises(memo.MemoError):
        memo.revoke_memo("nothex")


def test_revoked_after_seal_is_marked_and_still_found():
    r = find(A, [cm(T1, memo.seal_memo(A), 10), cm(T2, memo.revoke_memo(A, "issued-in-error"), 20)])
    assert r.found and r.first.height == 10 and [h.txid for h in r.revoked_by] == [T2]
    text = "\n".join(describe(r))
    assert "REVOKED by the sealer at block 20" in text and "reason: issued-in-error" in text
    assert "do not accept it as valid" in text


def test_other_commitment_and_unmined_and_early_revokes_do_not_count():
    seals = [cm(T1, memo.seal_memo(A), 10), cm(T2, memo.revoke_memo(B), 20)]
    assert not find(A, seals).revoked_by
    r = find(A, [cm(T1, memo.seal_memo(A), 10), cm(T2, memo.revoke_memo(A), None)])
    assert not r.revoked_by and [h.txid for h in r.revoke_pending] == [T2]
    assert "REVOCATION PENDING" in "\n".join(describe(r))
    # a revocation mined before the seal named a hash that was not sealed yet
    assert not find(A, [cm(T2, memo.revoke_memo(A), 5), cm(T1, memo.seal_memo(A), 10)]).revoked_by
    # a revoke alone is not a seal
    assert not find(A, [cm(T2, memo.revoke_memo(A), 5)]).found


def test_batch_leaf_can_be_revoked_by_its_own_commitment():
    root = "cc" * 32
    r = find(A, [cm(T1, memo.batch_memo(root, 4), 10), cm(T2, memo.revoke_memo(A), 12)], batch_root=root, batch_size=4)
    assert r.found and [h.txid for h in r.revoked_by] == [T2]
    # revoking another leaf leaves this one valid
    r = find(A, [cm(T1, memo.batch_memo(root, 4), 10), cm(T2, memo.revoke_memo(B), 12)], batch_root=root, batch_size=4)
    assert r.found and not r.revoked_by


@pytest.fixture
def env(tmp_path):
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    doc = tmp_path / "diploma.txt"
    doc.write_bytes(b"Diploma No. 0042, issued 2026-06-30\n")
    return tmp_path, chain, doc, str(tmp_path / "chain" / "sealer.ufvk.txt")


def test_cli_seal_revoke_verify_who(env, capsys):
    tmp, chain, doc, key = env
    assert main(["seal", str(doc), *chain]) == 0
    assert main(["verify", str(doc), "--ufvk-file", key, *chain]) == 0
    c = hashing.commit_file(doc)
    capsys.readouterr()
    assert main(["revoke", c, "--reason", "issued-in-error", "--dry-run", *chain]) == 0
    assert f"MOR1|REVOKE|{c}|issued-in-error" in capsys.readouterr().out
    assert main(["verify", str(doc), "--ufvk-file", key, *chain]) == 0  # dry run sent nothing
    assert main(["revoke", c, "--reason", "issued-in-error", *chain]) == 0
    capsys.readouterr()
    assert main(["verify", str(doc), "--ufvk-file", key, *chain]) == 1
    out = capsys.readouterr().out
    assert "SEALED" in out and "REVOKED by the sealer" in out and "issued-in-error" in out
    assert main(["who", str(doc), "--ufvk-file", key, *chain]) == 1
    assert "REVOKED" in capsys.readouterr().out
    assert main(["verify", str(doc), "--ufvk-file", key, "--json", *chain]) == 1
    assert json.loads(capsys.readouterr().out)["revoked_by"][0]["kind"] == "revoke"
    assert main(["revoke", c, "--reason", "Bad Reason", *chain]) != 0


def test_revoke_rejects_bad_reason_before_sending(env, capsys):
    tmp, chain, doc, key = env
    assert main(["seal", str(doc), *chain]) == 0
    c = hashing.commit_file(doc)
    assert main(["revoke", c, "--reason", "has space", *chain]) != 0
    assert main(["verify", str(doc), "--ufvk-file", key, *chain]) == 0  # nothing was sent


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_web_checker_agrees(tmp_path):
    def s(txid, text, h):
        return {"txid": txid, "memo": text, "height": h, "time": None if h is None else "t", "confirmations": 1}
    finds = [
        {"commitment": A, "seals": [s(T1, memo.seal_memo(A), 10), s(T2, memo.revoke_memo(A, "expired"), 20)]},
        {"commitment": A, "seals": [s(T1, memo.seal_memo(A), 10), s(T2, memo.revoke_memo(A), None)]},
        {"commitment": A, "seals": [s(T2, memo.revoke_memo(A), 5), s(T1, memo.seal_memo(A), 10)]},
        {"commitment": A, "seals": [s(T1, memo.seal_memo(A), 10), s(T2, memo.revoke_memo(B), 20)]},
    ]
    job = {"commits": [], "paths": [], "memos": ["MOR1|REVOKE|" + A, "MOR1|REVOKE|" + A + "|Bad", memo.revoke_memo(A, "x-1")],
           "finds": finds}
    f = tmp_path / "job.json"
    f.write_text(json.dumps(job), encoding="utf-8")
    r = subprocess.run(["node", str(ROOT / "tests" / "web_check.js"), str(f)], capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["kinds"] == ["revoke", "foreign", "revoke"]
    got = [(x["found"], x["revoked"], x["pending"], x["reason"]) for x in out["finds"]]
    assert got == [(True, [T2], [], "expired"), (True, [], [T2], None), (True, [], [], None), (True, [], [], None)]
    # every python verdict matches
    for case, (found, revoked, pending, _) in zip(finds, got):
        py = find(A, [cm(x["txid"], x["memo"], x["height"]) for x in case["seals"]])
        assert (py.found, [h.txid for h in py.revoked_by], [h.txid for h in py.revoke_pending]) == (found, revoked, pending)


LIVE = ROOT / "examples" / "revocation"


def test_live_testnet_revocation_from_the_exported_list():
    """The seal list exported from the testnet wallet after the live seal (block 4766258) and revoke (4766267)."""
    doc = json.loads((LIVE / "seals-after-revoke.testnet.json").read_text(encoding="utf-8"))
    memos = [ChainMemo(s["txid"], s["memo"], s["height"], s["time"], s["confirmations"]) for s in doc["seals"]]
    c = hashing.commit_file(LIVE / "diploma-revoked.md")
    r = find(c, memos)
    assert r.found and r.first.height == 4766258
    assert [(h.txid[:8], h.height) for h in r.revoked_by] == [("cf5862c3", 4766267)]
    assert memo.parse(r.revoked_by[0].memo).reason == "issued-in-error"
    # every other seal of that wallet is untouched by the revocation
    others = [s for s in doc["seals"] if memo.parse(s["memo"]).kind in ("file", "salted")]
    assert others and all(not find(memo.parse(s["memo"]).digest, memos).revoked_by for s in others
                          if memo.parse(s["memo"]).digest != c)


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_web_checker_says_revoked_for_the_live_list(tmp_path):
    job = {"commits": [], "paths": [], "memos": [],
           "checks": [{"file": str(LIVE / "diploma-revoked.md"), "seals": str(LIVE / "seals-after-revoke.testnet.json")}]}
    f = tmp_path / "job.json"
    f.write_text(json.dumps(job), encoding="utf-8")
    r = subprocess.run(["node", str(ROOT / "tests" / "web_check.js"), str(f)], capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["checks"] == [{"found": True, "height": 4766258, "superseded": 0, "revoked": 1}]
