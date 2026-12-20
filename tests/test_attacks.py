"""python -m mor attacks: every named attack is caught, every honest case passes, and the suite can fail."""

import pytest

from mor import attacks
from mor.cli import main


@pytest.mark.parametrize("trick", attacks.TRICKS, ids=[t.name for t in attacks.TRICKS])
def test_each_trick(trick):
    row = attacks.run_trick(trick)
    assert row.passed, row.detail
    assert row.verdict == ("OK" if trick.honest else "CAUGHT")


def test_the_list_covers_honest_cases_and_batch_tampering():
    names = " ".join(t.name for t in attacks.TRICKS)
    assert sum(t.honest for t in attacks.TRICKS) >= 4
    assert sum(not t.honest for t in attacks.TRICKS) >= 20
    for word in ("renamed", "another leaf", "reordered", "removed", "added", "department", "txid", "truncated",
                 "replayed", "backdated"):
        assert word in names, word
    assert len({t.name for t in attacks.TRICKS}) == len(attacks.TRICKS)


def test_random_run_is_reproducible_and_clean():
    a = attacks.run_random(6, seed=7)
    assert (a.honest_ok, a.edits_caught, a.failures) == (6, 6, [])


def test_cli_table_and_exit_code(capsys):
    assert main(["attacks", "--n", "4"]) == 0
    out = capsys.readouterr().out
    assert "CAUGHT" in out and " OK " in out
    assert "MISSED" not in out and "FALSE ALARM" not in out
    assert "4/4 honest files verify OK, 4/4 single-byte edits CAUGHT" in out
    assert out.rstrip().endswith("PASS")


def test_a_missed_attack_and_a_false_alarm_fail_the_run(monkeypatch, capsys):
    # an "attack" that is really the untouched file must be reported MISSED, and an honest case that the
    # verifier rejects must be reported FALSE ALARM: the suite is not allowed to pass by construction
    missed = attacks.Trick("untouched file passed off as an attack", False, "NOT FOUND", attacks.t_original,
                           attacks.rejected("NOT FOUND"))
    alarm = attacks.Trick("changed file passed off as honest", True, "SEALED", attacks.t_one_byte, attacks.accepted())
    assert attacks.run_trick(missed).verdict == "MISSED"
    assert attacks.run_trick(alarm).verdict == "FALSE ALARM"
    monkeypatch.setattr(attacks, "TRICKS", [missed, alarm])
    assert main(["attacks", "--n", "1"]) == 1
    assert capsys.readouterr().out.rstrip().endswith("FAIL")


def test_a_crash_is_a_failure():
    def boom(_):
        raise RuntimeError("boom")
    row = attacks.run_trick(attacks.Trick("crash", False, "NOT FOUND", boom, attacks.rejected()))
    assert not row.passed and "crashed" in row.detail
