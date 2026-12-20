"""``mor priority`` (who reported first) and ``mor rules-at`` (which rule version was in force), offline.

The explorer is the stub of tests/test_tender.py (CipherScan answer format, transactions placed at chosen
blocks); the viewing-key path gets the sealer's memos as a list, as the wallet would return them. The reports
and rule versions are real files with real receipts. The live run is docs/runs/priority-2026-12-20.txt.
"""

import json
from pathlib import Path

import pytest

from mor import explorer, memo, priority, rules, tender
from mor.chain import ChainMemo
from mor.cli import main
from test_tender import BASE, T1, T2, T3, _entry, _fake_chain

ROOT = Path(__file__).resolve().parent.parent
T4 = "d4" * 32


def _by_name(reports):
    return {r.name: r for r in reports}


def _receipt(folder: Path, name: str) -> dict:
    return json.loads((folder / (name + ".mor.json")).read_text())


def _cm(txid, text, height, tip=1100):
    return ChainMemo(txid, text, height, None if height is None else f"t{height}",
                     0 if height is None else tip - height + 1)


def _memos(folder: Path, placed: dict[str, int]) -> list[ChainMemo]:
    """What the sealer's wallet shows: each receipt's memo in its transaction, at the given block."""
    out = []
    for rp in sorted(folder.glob("*.mor.json")):
        r = json.loads(rp.read_text())
        if r["txid"] in placed:
            out.append(_cm(r["txid"], r["memo"], placed[r["txid"]]))
    return out


# --- priority ---------------------------------------------------------------------------------------


def test_first_second_third_by_block(tmp_path):
    _entry(tmp_path, "r-a.md", "the key leaks to a temp file", T2)
    _entry(tmp_path, "r-b.md", "temp file holds the key", T1)
    _entry(tmp_path, "r-c.md", "key in /tmp after failed import", T3)
    got = _by_name(priority.evaluate(tmp_path, _fake_chain({T1: 950, T2: 990, T3: 1000})))
    assert [got[n].verdict for n in ("r-b.md", "r-a.md", "r-c.md")] == ["FIRST", "SECOND", "THIRD"]
    assert "40 block(s) before the next report" in got["r-b.md"].detail
    assert "50 block(s) after the first report" in got["r-c.md"].detail


def test_same_block_is_a_tie_and_ranks_continue_after_it(tmp_path):
    _entry(tmp_path, "a.md", "a", T1)
    _entry(tmp_path, "b.md", "b", T2)
    _entry(tmp_path, "c.md", "c", T3)
    got = _by_name(priority.evaluate(tmp_path, _fake_chain({T1: 990, T2: 990, T3: 991})))
    assert got["a.md"].verdict == got["b.md"].verdict == "FIRST (TIE)"
    assert "the same block as b.md" in got["a.md"].detail
    assert got["c.md"].verdict == "THIRD" and got["c.md"].rank == 3


def test_changed_report_fails_offline_and_the_rest_still_rank(tmp_path):
    _entry(tmp_path, "early.md", "found it first", T1)
    _entry(tmp_path, "late.md", "found it later", T2)
    (tmp_path / "early.md").write_text("found it first, and more", encoding="utf-8")
    fetch = _fake_chain({T1: 950, T2: 990})
    got = _by_name(priority.evaluate(tmp_path, fetch))
    assert got["early.md"].verdict == "FAIL" and "not the one sealed" in got["early.md"].detail
    assert got["late.md"].verdict == "FIRST"
    assert all(T1 not in u for u in fetch.asked)                       # the changed one was never asked about


def test_someone_elses_receipt_fails_both(tmp_path):
    _entry(tmp_path, "mine.md", "my report", T1)
    rp = _entry(tmp_path, "copied.md", "a report that borrows an earlier txid", T2)
    r = json.loads(rp.read_text())
    r["txid"] = T1                                                      # someone else's transaction
    rp.write_text(json.dumps(r))
    got = _by_name(priority.evaluate(tmp_path, _fake_chain({T1: 950, T2: 990})))
    assert got["mine.md"].verdict == got["copied.md"].verdict == "FAIL"
    assert "someone else's receipt" in got["copied.md"].detail


def test_same_receipt_twice_fails(tmp_path):
    _entry(tmp_path, "a.md", "same text", T1)
    (tmp_path / "b.md").write_text("same text", encoding="utf-8")
    (tmp_path / "b.md.mor.json").write_text(json.dumps({**_receipt(tmp_path, "a.md"), "file": "b.md"}))
    got = _by_name(priority.evaluate(tmp_path, _fake_chain({T1: 950})))
    assert got["a.md"].verdict == got["b.md"].verdict == "FAIL"


def test_pending_and_unknown_get_no_rank(tmp_path):
    _entry(tmp_path, "final.md", "a", T1)
    _entry(tmp_path, "young.md", "b", T2)
    _entry(tmp_path, "ghost.md", "c", T3)
    got = _by_name(priority.evaluate(tmp_path, _fake_chain({T1: 1000, T2: 1098}, tip=1100)))
    assert got["final.md"].verdict == "FIRST"
    assert got["young.md"].verdict == "PENDING" and got["young.md"].rank is None and "3 of 10" in got["young.md"].detail
    assert got["ghost.md"].verdict == "FAIL" and "does not know" in got["ghost.md"].detail


def test_explorer_down_is_an_error(tmp_path):
    _entry(tmp_path, "a.md", "a", T1)
    [r] = priority.evaluate(tmp_path, _fake_chain({}, throws=True))
    assert r.verdict == "ERROR"


def test_viewing_key_reads_the_memo_of_the_named_transaction(tmp_path):
    _entry(tmp_path, "honest.md", "first", T1)
    _entry(tmp_path, "liar.md", "second", T2)
    memos = _memos(tmp_path, {T1: 950})
    liar = _receipt(tmp_path, "liar.md")
    memos += [_cm(T2, liar["memo"], 990), _cm(T3, memo.seal_memo("ee" * 32, salted=True), 900)]
    got = _by_name(priority.evaluate(tmp_path, memos=memos))
    assert got["honest.md"].verdict == "FIRST" and got["liar.md"].verdict == "SECOND"
    # the liar points the receipt at an older transaction of the same wallet that seals something else
    rp = tmp_path / "liar.md.mor.json"
    rp.write_text(json.dumps({**liar, "txid": T3}))
    got = _by_name(priority.evaluate(tmp_path, memos=memos))
    assert got["liar.md"].verdict == "FAIL" and "not this report's seal" in got["liar.md"].detail
    assert got["honest.md"].verdict == "FIRST"
    # ... the explorer alone cannot see that (it only sees T3 at block 900): the documented limit
    got = _by_name(priority.evaluate(tmp_path, _fake_chain({T1: 950, T3: 900})))
    assert got["liar.md"].verdict == "FIRST"


def test_viewing_key_earliest_seal_of_the_same_report_counts(tmp_path):
    _entry(tmp_path, "a.md", "a", T2)
    r = _receipt(tmp_path, "a.md")
    memos = [_cm(T2, r["memo"], 990), _cm(T1, r["memo"], 960)]           # sealed twice; receipt names the later
    [got] = priority.evaluate(tmp_path, memos=memos)
    assert got.verdict == "FIRST" and got.height == 960 and got.txid == T1


def test_viewing_key_unknown_transaction_fails(tmp_path):
    _entry(tmp_path, "a.md", "a", T1)
    [got] = priority.evaluate(tmp_path, memos=[])
    assert got.verdict == "FAIL" and "not among" in got.detail


def test_output_never_shows_report_text_salt_or_id(tmp_path, monkeypatch, capsys):
    secret = "GHSA-demo-abcd-1234 key leak in import"
    _entry(tmp_path, "r1.md", secret, T1)
    _entry(tmp_path, "r2.md", "another " + secret, T2)
    fake = _fake_chain({T1: 950, T2: 990})
    monkeypatch.setattr(explorer, "http_fetch", lambda url, timeout=20.0: fake(url))
    assert main(["priority", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "FIRST" in out and "SECOND" in out and "2 reports: 2 ranked" in out
    assert "GHSA" not in out and "key leak" not in out
    for n in ("r1.md", "r2.md"):
        rec = _receipt(tmp_path, n)
        assert rec["salt"] not in out and rec["commitment"] not in out   # only an 8-character prefix
    (tmp_path / "r2.md").write_text("edited", encoding="utf-8")
    assert main(["priority", str(tmp_path)]) == 1
    assert all(u.startswith(BASE + "/api/") for u in fake.asked)


def test_empty_folder_is_exit_2(tmp_path, capsys):
    assert main(["priority", str(tmp_path)]) == 2


# --- rules-at ----------------------------------------------------------------------------------------


def _version(folder: Path, name: str, text: str, txid: str, replaces: str | None) -> Path:
    from mor import hashing
    f = folder / name
    f.write_text(text, encoding="utf-8")
    c = hashing.commit_file(f)
    r = {"format": "mor-receipt/1", "file": name, "size": f.stat().st_size, "commitment": c, "salted": False,
         "salt": None, "memo": memo.seal_memo(c, prev=replaces), "txid": txid, "replaces": replaces,
         "chain": "zecd", "network": "test", "sent_at": "2026-12-20T00:00:00+00:00"}
    rp = folder / (name + ".mor.json")
    rp.write_text(json.dumps(r), encoding="utf-8")
    return rp


def _three(folder: Path):
    _version(folder, "v1.md", "reward 2000", T1, None)
    _version(folder, "v2.md", "reward 3000", T2, T1)
    _version(folder, "v3.md", "reward 3500", T3, T2)


def test_version_in_force_at_each_block(tmp_path):
    _three(tmp_path)
    chain = rules.load(tmp_path, _fake_chain({T1: 900, T2: 950, T3: 1000}))
    assert [v.number for v in chain] == [1, 2, 3] and all(v.state == "final" for v in chain)
    assert rules.at(chain, 899) is None
    assert rules.at(chain, 900).name == "v1.md" and rules.at(chain, 949).name == "v1.md"
    assert rules.at(chain, 950).name == "v2.md" and rules.at(chain, 999).name == "v2.md"
    assert rules.at(chain, 1000).name == "v3.md" and rules.at(chain, 10 ** 7).name == "v3.md"


def test_rules_at_cli_output_and_exit_codes(tmp_path, monkeypatch, capsys):
    _three(tmp_path)
    fake = _fake_chain({T1: 900, T2: 950, T3: 1000})
    monkeypatch.setattr(explorer, "http_fetch", lambda url, timeout=20.0: fake(url))
    assert main(["rules-at", str(tmp_path), "--block", "960"]) == 0
    out = capsys.readouterr().out
    v2 = _receipt(tmp_path, "v2.md")
    assert "at block 960: VERSION 2 (v2.md)" in out and v2["commitment"] in out and T2 in out
    assert "in force from block 900 to block 949" in out and "in force from block 1000 on" in out
    assert main(["rules-at", str(tmp_path), "--block", "10"]) == 1
    assert "NO VERSION YET" in capsys.readouterr().out


def test_pending_later_version_is_not_used(tmp_path):
    _three(tmp_path)
    chain = rules.load(tmp_path, _fake_chain({T1: 900, T2: 950, T3: 1095}, tip=1100))
    assert chain[2].state == "pending"
    assert rules.at(chain, 1099).name == "v2.md"


def test_changed_version_fork_gap_and_memo_mismatch_fail(tmp_path):
    d = tmp_path / "changed"
    d.mkdir()
    _three(d)
    (d / "v2.md").write_text("reward 30000", encoding="utf-8")
    with pytest.raises(rules.RulesError, match="not the one sealed"):
        rules.load(d, _fake_chain({}))
    d = tmp_path / "fork"
    d.mkdir()
    _three(d)
    _version(d, "v2b.md", "reward 9999", T4, T1)
    with pytest.raises(rules.RulesError, match="a fork"):
        rules.load(d, _fake_chain({}))
    d = tmp_path / "gap"
    d.mkdir()
    _version(d, "v1.md", "a", T1, None)
    _version(d, "v3.md", "c", T3, T2)                                      # replaces a version not handed in
    with pytest.raises(rules.RulesError, match="not in the chain"):
        rules.load(d, _fake_chain({}))
    d = tmp_path / "liar"
    d.mkdir()
    _version(d, "v1.md", "a", T1, None)
    _version(d, "v2.md", "b", T2, T1)
    r = json.loads((d / "v2.md.mor.json").read_text())
    r["replaces"] = None                                                    # receipt and memo disagree
    (d / "v2.md.mor.json").write_text(json.dumps(r))
    with pytest.raises(rules.RulesError, match="its memo says"):
        rules.load(d, _fake_chain({}))


def test_later_version_sealed_before_the_one_it_replaces_fails(tmp_path, capsys):
    _three(tmp_path)
    chain = rules.load(tmp_path, _fake_chain({T1: 900, T2: 850, T3: 1000}))
    lines, code = rules.report(tmp_path, chain, 960, "stub")
    assert code == 1 and "before the version it replaces" in "\n".join(lines)


def test_rules_viewing_key_reads_each_memo(tmp_path):
    _three(tmp_path)
    memos = _memos(tmp_path, {T1: 900, T2: 950, T3: 1000})
    chain = rules.load(tmp_path, memos=memos)
    assert rules.at(chain, 960).number == 2
    memos[1] = _cm(T2, memo.seal_memo("ab" * 32, prev=T1), 950)            # T2 seals something else
    chain = rules.load(tmp_path, memos=memos)
    assert chain[1].state == "fail" and "not this version's seal" in chain[1].detail


def test_cli_rules_at_reports_a_broken_chain_as_fail(tmp_path, capsys):
    _version(tmp_path, "v1.md", "a", T1, None)
    _version(tmp_path, "v1b.md", "b", T2, None)
    assert main(["rules-at", str(tmp_path), "--block", "5"]) == 1
    assert "FAIL" in capsys.readouterr().out


def test_priority_shows_the_rules_in_force(tmp_path, monkeypatch, capsys):
    r, v = tmp_path / "reports", tmp_path / "rules"
    r.mkdir()
    v.mkdir()
    _version(v, "v1.md", "reward 2000", T1, None)
    _version(v, "v2.md", "reward 3000", T2, T1)
    _entry(r, "first.md", "a", T3)
    _entry(r, "second.md", "b", T4)
    fake = _fake_chain({T1: 900, T3: 920, T2: 950, T4: 960})
    monkeypatch.setattr(explorer, "http_fetch", lambda url, timeout=20.0: fake(url))
    assert main(["priority", str(r), "--rules", str(v)]) == 0
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ".md" in ln and ("FIRST" in ln or "SECOND" in ln)]
    assert "first.md" in lines[0] and "rules in force: version 1 (v1.md)" in lines[0]
    assert "second.md" in lines[1] and "rules in force: version 2 (v2.md)" in lines[1]


# --- the published example ---------------------------------------------------------------------------


def test_published_bug_bounty_example_is_consistent():
    d = ROOT / "examples" / "bug-bounty"
    chain = rules._chain(d / "rules")
    assert [v.name for v in chain] == ["rules-v1.md", "rules-v2.md"] and chain[1].replaces == chain[0].txid
    reps = tender.receipts(d / "reports")
    assert [p.name for p in reps] == ["report-1.md.mor.json", "report-2.md.mor.json"]
    for rp in reps:
        rec, problem = tender.check_file(rp)
        assert problem is None, (rp.name, problem)
        assert rec["salt"] and memo.parse(rec["memo"]).kind == "salted"
    seals = json.loads((ROOT / "proof" / "seals-all.testnet.json").read_text(encoding="utf-8"))
    listed = {s["txid"]: s for s in seals["seals"]}
    for rp in [*reps, *tender.receipts(d / "rules")]:
        rec = json.loads(rp.read_text(encoding="utf-8"))
        assert rec["txid"] in listed and listed[rec["txid"]]["memo"] == rec["memo"], rp.name

