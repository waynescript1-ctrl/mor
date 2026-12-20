"""``python -m mor scenarios``: the fifteen trap questions of docs/SCENARIOS.md, one test each.

Each scenario runs its attack offline (mock chain, recorded explorer answers; scenario 15 needs Node and is
skipped without it). The three live checks ask the public explorer and the online checker (marker ``live``).
"""

import os
import re
from pathlib import Path

import pytest

from mor import scenarios
from mor.cli import main

ROOT = Path(__file__).resolve().parent.parent
DOC = (ROOT / "docs" / "SCENARIOS.md").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("s", scenarios.SCENARIOS, ids=lambda s: f"S{s.n:02}")
def test_scenario(s):
    o = scenarios.run_one(s)
    if o.status == "SKIP":
        pytest.skip(o.reason)
    failed = [t for t, ok in o.checks if not ok]
    assert o.status == "PASS", "\n".join(failed)


def test_fifteen_numbered_and_each_in_the_doc():
    assert [s.n for s in scenarios.SCENARIOS] == list(range(1, 16))
    rows = [ln for ln in DOC.splitlines() if re.match(r"^\| \d+ \|", ln)]
    assert len(rows) == 15
    for s, row in zip(scenarios.SCENARIOS, rows):
        assert row.startswith(f"| {s.n} | {s.question} |"), row[:120]
        assert f"| {s.expect} |" in row, row[:200]
    for s in scenarios.LIVE:
        assert s.question in DOC


def test_one_command_reports_n_of_n(capsys):
    code = main(["scenarios", "--only", "1", "13"])
    out = capsys.readouterr().out
    assert code == 0
    assert "S01  PASS" in out and "S13  PASS" in out
    assert "2/2 PASS (offline); live: 3 not run (add --live; skipped without network)" in out


def test_a_failing_check_fails_the_command(monkeypatch, capsys):
    def broken(work):
        return [("a check that does not hold", False)]
    monkeypatch.setattr(scenarios, "SCENARIOS", [scenarios.Scenario(1, "q", "e", [], broken)])
    assert scenarios.main() == 1
    out = capsys.readouterr().out
    assert "S01  FAIL" in out and "0/1 PASS, 1 FAIL" in out


def test_live_checks_are_skipped_not_passed_without_network(monkeypatch, capsys):
    monkeypatch.setenv("MOR_NO_NETWORK", "1")
    assert main(["scenarios", "--live", "--only", "6"]) == 0
    out = capsys.readouterr().out
    assert "L06  SKIP" in out and "MOR_NO_NETWORK is set" in out and "live: 0 PASS, 1 SKIP" in out


def test_readme_names_the_command():
    part = README.split("### Check it yourself: 15 trap questions", 1)[1].split("\n## ", 1)[0]
    assert "python -m mor scenarios" in part and "15/15 PASS" in part and "docs/SCENARIOS.md" in part


@pytest.mark.live
def test_live_checks():
    why = scenarios._network()
    if why:
        pytest.skip(why)
    for s in scenarios.LIVE:
        o = scenarios.run_one(s)
        if o.status == "SKIP":
            pytest.skip(o.reason)
        assert o.status == "PASS", [t for t, ok in o.checks if not ok]
