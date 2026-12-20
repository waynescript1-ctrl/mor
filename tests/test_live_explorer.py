"""Live tests against the public testnet explorer (marker ``live``): our real seals, read-only, no wallet.

They ask https://api.testnet.cipherscan.app, nothing else, and are skipped when it cannot be reached (or with
``MOR_NO_NETWORK=1``, or ``-m "not live"``). Every other test in this repository runs offline.
"""

import json
import os
import urllib.request
from pathlib import Path

import pytest

from mor import explorer, priority, rules, tender
from mor.cli import main

ROOT = Path(__file__).resolve().parent.parent
BASE = explorer.EXPLORER_API["test"]
SEAL2 = ("975cd7e78cebe229555c619bd58ead0fc3c041286228846aee5b51a67562c080", 4762217,
         "00000d28838a79076d0e6438e7f4c9636dced53c871ecb1b7f4f7460ebaae025")


def _reachable() -> bool:
    if os.environ.get("MOR_NO_NETWORK"):
        return False
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{BASE}/api/blockchain-info",
                                                           headers={"User-Agent": "mor-check"}), timeout=8) as r:
            return r.status == 200
    except OSError:
        return False


pytestmark = [pytest.mark.live, pytest.mark.skipif(not _reachable(), reason="public testnet explorer not reachable")]


def test_live_seal_2_is_mined_at_its_block_with_the_recorded_hash():
    txid, height, block_hash = SEAL2
    r = explorer.apply_finality(explorer.check(txid, height), 10, block_hash)
    assert r.ok and r.status == "match" and r.block_time == "2026-12-19T11:24:25Z"
    assert next(s for s in r.steps if s["id"] == "block")["hash"] == block_hash


def test_live_every_published_seal_passes_in_one_table():
    jobs = explorer.seals_to_check(explorer.default_seal_files(ROOT))
    assert len(jobs) >= 14
    lines, passed, worst = explorer.table(jobs, explorer.http_fetch)
    assert (passed, worst) == (len(jobs), 0), "\n".join(lines)
    assert lines[-1] == f"{len(jobs)} of {len(jobs)} PASS"


def test_live_a_false_block_height_fails():
    txid, height, _ = SEAL2
    r = explorer.check(txid, height - 1)
    assert not r.ok and r.status == "fail"
    assert next(s for s in r.steps if s["id"] == "height") == {"id": "height", "status": "fail", "got": height,
                                                                 "expected": height - 1}


def test_live_an_invented_transaction_is_unknown():
    assert explorer.locate("0" * 63 + "1", explorer.http_fetch)[0] == "unknown"
    r = explorer.check("0" * 63 + "1", 4762217)
    assert not r.ok and [s["id"] + ":" + s["status"] for s in r.steps] == ["tx:fail"]


def test_live_tender_one_entry_on_time_one_late():
    d = ROOT / "examples" / "tender"
    call = tender.load_call(d)
    got = {e.name: e for e in tender.evaluate(d, call.deadline_height, explorer.http_fetch)}
    assert got["bid-a.md"].verdict == "ON TIME" and got["bid-a.md"].height <= call.deadline_height
    assert got["bid-b.md"].verdict == "LATE" and got["bid-b.md"].height > call.deadline_height


def test_live_tender_verdicts_follow_the_deadline_block():
    d = ROOT / "examples" / "tender"
    entries = tender.evaluate(d, 4765021, explorer.http_fetch)
    a, b = sorted(e.height for e in entries)
    assert [e.verdict for e in tender.evaluate(d, b, explorer.http_fetch)] == ["ON TIME", "ON TIME"]
    assert [e.verdict for e in tender.evaluate(d, a - 1, explorer.http_fetch)] == ["LATE", "LATE"]


def test_live_tender_a_changed_bid_fails(tmp_path):
    for f in (ROOT / "examples" / "tender").iterdir():
        (tmp_path / f.name).write_bytes(f.read_bytes())
    (tmp_path / "bid-a.md").write_text((tmp_path / "bid-a.md").read_text().replace("4 200 000", "3 900 000"))
    got = {e.name: e.verdict for e in tender.evaluate(tmp_path, 4765021, explorer.http_fetch)}
    assert got == {"bid-a.md": "FAIL", "bid-b.md": "LATE"}


def test_live_bug_bounty_first_report_and_the_rules_in_force():
    d = ROOT / "examples" / "bug-bounty"
    got = {r.name: r for r in priority.evaluate(d / "reports", explorer.http_fetch)}
    assert got["report-1.md"].verdict == "FIRST" and got["report-2.md"].verdict == "SECOND"
    assert got["report-1.md"].height < got["report-2.md"].height
    chain = rules.load(d / "rules", explorer.http_fetch)
    assert [v.state for v in chain] == ["final", "final"]
    assert chain[0].height <= got["report-1.md"].height < chain[1].height <= got["report-2.md"].height
    assert rules.at(chain, got["report-1.md"].height).name == "rules-v1.md"
    assert rules.at(chain, got["report-2.md"].height).name == "rules-v2.md"
    assert rules.at(chain, chain[0].height - 1) is None


def test_live_bug_bounty_a_changed_report_fails(tmp_path):
    for f in (ROOT / "examples" / "bug-bounty" / "reports").iterdir():
        (tmp_path / f.name).write_bytes(f.read_bytes())
    (tmp_path / "report-1.md").write_text((tmp_path / "report-1.md").read_text().replace("critical", "high"))
    got = {r.name: r.verdict for r in priority.evaluate(tmp_path, explorer.http_fetch)}
    assert got == {"report-1.md": "FAIL", "report-2.md": "FIRST"}


def test_live_cli_check_explorer_table(capsys):
    assert main(["check-explorer"]) == 0
    out = capsys.readouterr().out
    assert "no wallet, no key, no node" in out and " FAIL " not in out
    n = int(out.split(" of ", 1)[0].rsplit("\n", 1)[1])
    assert n >= 14 and f"{n} of {n} PASS" in out


def test_live_explorer_still_agrees_with_the_recorded_fixture():
    """The offline tests use a recorded answer; the live explorer must still give the same block facts."""
    fix = json.loads((ROOT / "tests" / "fixtures" / "explorer-975cd7e7.json").read_text(encoding="utf-8"))["urls"]
    for url, (_, old) in fix.items():
        st, now = explorer.http_fetch(url)
        assert st == 200
        for k in ("blockHeight", "blockHash", "blockTime", "height", "hash", "timestamp"):
            if k in old:
                assert str(now[k]) == str(old[k]), (url, k)
