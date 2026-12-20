"""``mor tender``: sealed entries against a deadline block, through a stubbed explorer (no network here).

A fake explorer in the CipherScan answer format places each transaction at a chosen block; the entries are
real files with real salted receipts. The live versions are in tests/test_live_explorer.py.
"""

import json
from pathlib import Path

import pytest

from mor import explorer, hashing, memo, tender
from mor.cli import main

ROOT = Path(__file__).resolve().parent.parent
BASE = explorer.EXPLORER_API["test"]
DEADLINE = 1000


def _fake_chain(placed: dict[str, int], tip: int = 1100, throws: bool = False):
    """fetch() for an explorer that knows the transactions in ``placed`` (txid -> block height)."""
    blocks: dict[int, list[str]] = {}
    for t, h in placed.items():
        blocks.setdefault(h, []).append(t)
    asked = []

    def fetch(url):
        asked.append(url)
        if throws:
            raise OSError("network unreachable")
        if url.startswith(f"{BASE}/api/tx/"):
            t = url.rsplit("/", 1)[1]
            if t not in placed:
                return 404, {"error": "Transaction not found"}
            h = placed[t]
            return 200, {"txid": t, "blockHeight": str(h), "blockHash": f"{h:064x}", "blockTime": "1797679465",
                         "confirmations": tip - h + 1, "isCanonical": True, "status": "confirmed"}
        if url.startswith(f"{BASE}/api/block/"):
            h = int(url.rsplit("/", 1)[1])
            txs = blocks.get(h, [])
            return 200, {"height": str(h), "hash": f"{h:064x}", "transaction_count": len(txs),
                         "transactions": [{"txid": t} for t in txs]}
        return 404, None
    fetch.asked = asked
    return fetch


def _entry(folder: Path, name: str, text: str, txid: str) -> Path:
    f = folder / name
    f.write_text(text, encoding="utf-8")
    salt = hashing.new_salt()
    c = hashing.commit_file(f, salt)
    r = {"format": "mor-receipt/1", "file": name, "size": f.stat().st_size, "commitment": c, "salted": True,
         "salt": salt, "memo": memo.seal_memo(c, salted=True), "txid": txid, "replaces": None, "chain": "zecd",
         "network": "test", "sent_at": "2026-12-20T00:00:00+00:00"}
    rp = folder / (name + ".mor.json")
    rp.write_text(json.dumps(r), encoding="utf-8")
    return rp


def _call(folder: Path, h: int = DEADLINE):
    (folder / "call.json").write_text(json.dumps({"format": "mor-call/1", "title": "test call", "network": "test",
                                                  "deadline_height": h}), encoding="utf-8")


T1, T2, T3 = "a1" * 32, "b2" * 32, "c3" * 32


def _by_name(entries):
    return {e.name: e for e in entries}


def test_before_at_and_after_the_deadline_block(tmp_path):
    _entry(tmp_path, "early.md", "early bid", T1)
    _entry(tmp_path, "edge.md", "bid in the deadline block", T2)
    _entry(tmp_path, "late.md", "late bid", T3)
    got = _by_name(tender.evaluate(tmp_path, DEADLINE, _fake_chain({T1: 990, T2: DEADLINE, T3: DEADLINE + 1})))
    assert got["early.md"].verdict == "ON TIME" and "10 before" in got["early.md"].detail
    assert got["edge.md"].verdict == "ON TIME" and "the deadline block itself" in got["edge.md"].detail
    assert got["late.md"].verdict == "LATE" and "1 after the deadline block 1000" in got["late.md"].detail


def test_changed_file_fails_before_any_network_request(tmp_path):
    _entry(tmp_path, "bid.md", "price 100", T1)
    (tmp_path / "bid.md").write_text("price 90", encoding="utf-8")       # changed after sealing
    fetch = _fake_chain({T1: 990})
    [e] = tender.evaluate(tmp_path, DEADLINE, fetch)
    assert e.verdict == "FAIL" and "not the one sealed" in e.detail
    assert fetch.asked == []


def test_unknown_unmined_and_pending(tmp_path):
    _entry(tmp_path, "ghost.md", "a", T1)
    _entry(tmp_path, "young.md", "b", T2)
    got = _by_name(tender.evaluate(tmp_path, DEADLINE, _fake_chain({T2: 999}, tip=1003)))
    assert got["ghost.md"].verdict == "FAIL" and "does not know" in got["ghost.md"].detail
    assert got["young.md"].verdict == "PENDING" and "5 of 10" in got["young.md"].detail
    assert _by_name(tender.evaluate(tmp_path, DEADLINE, _fake_chain({T2: 999}, tip=1003), min_conf=5))[
        "young.md"].verdict == "ON TIME"


def test_late_is_late_even_before_it_is_final(tmp_path):
    _entry(tmp_path, "late.md", "x", T1)
    [e] = tender.evaluate(tmp_path, DEADLINE, _fake_chain({T1: 1050}, tip=1051))
    assert e.verdict == "LATE"


def test_one_seal_cannot_be_two_entries(tmp_path):
    _entry(tmp_path, "mine.md", "one", T1)
    _entry(tmp_path, "copy.md", "two", T1)                                   # someone else's txid
    got = _by_name(tender.evaluate(tmp_path, DEADLINE, _fake_chain({T1: 990})))
    assert got["mine.md"].verdict == got["copy.md"].verdict == "FAIL"
    assert "the same seal" in got["copy.md"].detail


def test_receipt_memo_must_be_the_seal_of_the_commitment(tmp_path):
    rp = _entry(tmp_path, "bid.md", "x", T1)
    r = json.loads(rp.read_text())
    r["memo"] = memo.seal_memo("00" * 32, salted=True)
    rp.write_text(json.dumps(r))
    [e] = tender.evaluate(tmp_path, DEADLINE, _fake_chain({T1: 990}))
    assert e.verdict == "FAIL" and "memo" in e.detail


def test_explorer_unreachable_is_an_error_not_a_verdict(tmp_path):
    _entry(tmp_path, "bid.md", "x", T1)
    [e] = tender.evaluate(tmp_path, DEADLINE, _fake_chain({}, throws=True))
    assert e.verdict == "ERROR"


def test_cli_exit_codes_and_deadline_override(tmp_path, monkeypatch, capsys):
    _call(tmp_path)
    _entry(tmp_path, "a.md", "a", T1)
    _entry(tmp_path, "b.md", "b", T2)
    fake = _fake_chain({T1: 990, T2: 1005})
    monkeypatch.setattr(explorer, "http_fetch", lambda url, timeout=20.0: fake(url))
    assert main(["tender", str(tmp_path)]) == 0                             # one ON TIME, one LATE: all decided
    out = capsys.readouterr().out
    assert "deadline: block 1000" in out and "ON TIME 1, LATE 1" in out and "no wallet, no key" in out
    assert main(["tender", str(tmp_path), "--deadline-height", "1010"]) == 0
    assert "ON TIME 2, LATE 0" in capsys.readouterr().out
    (tmp_path / "a.md").write_text("changed", encoding="utf-8")
    assert main(["tender", str(tmp_path)]) == 1
    assert all(u.startswith(BASE + "/api/") for u in fake.asked)


def test_call_needs_a_deadline(tmp_path):
    with pytest.raises(ValueError):
        tender.load_call(tmp_path)
    assert tender.load_call(tmp_path, 5).deadline_height == 5


def test_published_tender_example_is_consistent():
    """examples/tender: the call, two real salted receipts, and the files they commit to (offline part)."""
    d = ROOT / "examples" / "tender"
    call = tender.load_call(d)
    assert call.deadline_height == 4765021
    rs = tender.receipts(d)
    assert [p.name for p in rs] == ["bid-a.md.mor.json", "bid-b.md.mor.json"]
    for rp in rs:
        r, problem = tender.check_file(rp)
        assert problem is None, (rp.name, problem)
        assert r["memo"] == memo.seal_memo(r["commitment"], salted=True)


def test_explorer_table_rows_pass_and_fail(tmp_path):
    seals = {"format": "mor-seals/1", "network": "test", "seals": [
        {"txid": T1, "height": 990}, {"txid": T2, "height": 995}, {"txid": T3, "height": 997}]}
    f = tmp_path / "seals.testnet.json"
    f.write_text(json.dumps(seals))
    jobs = explorer.seals_to_check([f])
    lines, passed, worst = explorer.table(jobs, _fake_chain({T1: 990, T2: 996}))
    assert passed == 1 and worst == 1
    assert " PASS " in lines[2] and " FAIL " in lines[3] and "not 995 as stated" in lines[3]
    assert "does not know" in lines[4] and lines[-1] == "1 of 3 PASS, 2 FAIL"


def test_default_seal_lists_cover_every_published_seal():
    files = explorer.default_seal_files(ROOT)
    names = {p.relative_to(ROOT).as_posix() for p in files}
    assert {"proof/seals.testnet.json", "proof/seals-all.testnet.json",
            "examples/grant-milestone/spend-seals.testnet.json"} <= names
    jobs = explorer.seals_to_check(files)
    assert len(jobs) >= 14 and len({j[0] for j in jobs}) == len(jobs)
    assert [j[1] for j in jobs] == sorted(j[1] for j in jobs)
