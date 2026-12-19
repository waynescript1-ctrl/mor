"""Records: statement rows disclosed one by one, sealed submissions with a deadline, a seal shown with a zreceipt."""

import json
from pathlib import Path

import pytest

from mor import hashing, memo, records
from mor.cli import main

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
ENTRIES = json.loads((FIX / "sealer-listtransactions-4763167.json").read_text(encoding="utf-8"))


# --- statement and rows ---------------------------------------------------------------


def test_statement_of_the_real_sealer_wallet():
    rows = records.statement_from_entries(ENTRIES)
    by = {r["txid"][:8]: r for r in rows}
    assert [r["txid"][:8] for r in rows] == ["5569b29d", "dacf40f5", "975cd7e7", "9f76e7ed", "85baacf9",
                                            "664ba365", "f3fc8270"]
    assert (by["5569b29d"]["kind"], by["5569b29d"]["net_zec"]) == ("received", "0.01000000")
    assert (by["dacf40f5"]["kind"], by["dacf40f5"]["net_zec"], by["dacf40f5"]["fee_zec"]) == ("seal", "-0.00010000", "0.00010000")
    assert (by["9f76e7ed"]["kind"], by["9f76e7ed"]["to_others_zec"], by["9f76e7ed"]["net_zec"]) == ("sent", "0.00100000", "-0.00110000")
    assert by["dacf40f5"]["time_utc"] == "2026-12-19T10:34:10Z" and by["dacf40f5"]["block_height"] == "4762100"
    assert by["975cd7e7"]["memo"].startswith("MOR1|a18fde35") and by["975cd7e7"]["memo"].endswith("|B5")
    # the balance the statement adds up to is the wallet's: 0.01 in, five seals and one payment out
    total = sum(int(r["net_zec"].replace(".", "")) for r in rows)
    assert total == 1_000_000 - 5 * 10_000 - 110_000
    csv = records.statement_csv(rows).decode()
    assert csv.splitlines()[0] == ",".join(records.STATEMENT_HEADER) and "utest1" not in csv


def test_unmined_and_expired_rows_are_left_out():
    extra = [dict(ENTRIES[0], txid="ab" * 32, status="expired"), dict(ENTRIES[0], txid="cd" * 32, blockheight=None)]
    assert len(records.statement_from_entries(ENTRIES + extra)) == 7


def _statement(tmp_path) -> Path:
    p = tmp_path / "statement.csv"
    p.write_bytes(records.statement_csv(records.statement_from_entries(ENTRIES)))
    return p


def test_rows_keep_the_header_and_the_exact_row_bytes(tmp_path):
    src = _statement(tmp_path)
    paths = records.split_rows(src, tmp_path / "rows")
    lines = src.read_bytes().splitlines(keepends=True)
    assert len(paths) == len(lines) - 1 == 7
    for p, line in zip(paths, lines[1:]):
        assert p.read_bytes() == lines[0] + line
    assert paths[0].name == "statement-row-001.csv"


def test_rows_refuse_a_quoted_line_break(tmp_path):
    p = tmp_path / "s.csv"
    p.write_text('a,b\n1,"two\nlines"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="spans lines"):
        records.split_rows(p, tmp_path / "out")


def test_disclose_two_rows_to_an_auditor(tmp_path, capsys):
    """The whole statement is sealed as a salted batch; the auditor gets two rows and their proofs only."""
    src = _statement(tmp_path)
    assert main(["rows", str(src), "--out", str(tmp_path / "rows")]) == 0
    assert main(["batch", str(tmp_path / "rows"), "--salt", "--proofs", str(tmp_path / "proofs"),
                 "--mock-dir", str(tmp_path / "chain")]) == 0
    key = tmp_path / "chain" / "sealer.ufvk.txt"
    given = ["statement-row-004.csv", "statement-row-001.csv"]  # the payment and the funding
    for name in given:
        proof = tmp_path / "proofs" / (name + ".mor-proof.json")
        assert main(["verify", str(tmp_path / "rows" / name), "--proof", str(proof), "--ufvk-file", str(key),
                     "--mock-dir", str(tmp_path / "chain"), "--min-conf", "1"]) == 0
        doc = json.loads(proof.read_text(encoding="utf-8"))
        others = [p.read_bytes().splitlines()[1].decode() for p in (tmp_path / "rows").iterdir() if p.name != name]
        text = json.dumps(doc)
        assert not any(o.split(",")[2] in text for o in others)  # no other row's txid is in the proof
    # one changed amount in a disclosed row fails
    row = tmp_path / "rows" / "statement-row-004.csv"
    row.write_bytes(row.read_bytes().replace(b"0.00100000", b"0.00010000"))
    assert main(["verify", str(row), "--proof", str(tmp_path / "proofs" / "statement-row-004.csv.mor-proof.json")]) == 1
    assert "NOT FOUND" in capsys.readouterr().out


# --- sealed submissions -------------------------------------------------------------


def test_deadline_verdicts():
    assert records.deadline_verdict(100, None, by_height=100).on_time
    assert not records.deadline_verdict(101, None, by_height=100).on_time
    assert records.deadline_verdict(5, "2026-12-20T18:58:59+00:00", by_time="2026-12-20T23:59:00+05:00").on_time
    assert not records.deadline_verdict(5, "2026-12-20T19:00:00+00:00", by_time="2026-12-20T18:59:00Z").on_time
    assert not records.deadline_verdict(None, None, by_height=100).on_time
    assert "claims" in records.deadline_verdict(1, None, by_height=2, claimed=True).line
    with pytest.raises(ValueError):
        records.deadline_verdict(1, None)
    with pytest.raises(ValueError, match="time zone"):
        records.deadline_verdict(1, "2026-12-20T00:00:00+00:00", by_time="2026-12-20T00:00:00")


def test_commit_before_the_deadline_then_reveal(tmp_path, capsys):
    entry = tmp_path / "entry.zip"
    entry.write_bytes(b"competition entry bytes")
    chain = ["--mock-dir", str(tmp_path / "chain")]
    assert main(["seal", str(entry), "--salt"] + chain) == 0
    receipt = json.loads((tmp_path / "entry.zip.mor.json").read_text(encoding="utf-8"))
    assert receipt["memo"].endswith("|S") and hashing.commit_bytes(b"competition entry bytes") not in receipt["memo"]
    key = str(tmp_path / "chain" / "sealer.ufvk.txt")
    reveal = ["verify", str(entry), "--receipt", str(tmp_path / "entry.zip.mor.json"), "--ufvk-file", key,
              "--min-conf", "1"] + chain
    capsys.readouterr()
    assert main(reveal + ["--deadline-height", "1001"]) == 0  # the mock chain mines the first seal at 1001
    assert "ON TIME  sealed at block 1001, deadline block 1001" in capsys.readouterr().out
    assert main(reveal + ["--deadline-height", "1000"]) == 1
    assert "LATE" in capsys.readouterr().out
    # without the salt the organizer cannot even check it: the entry stays sealed until revealed
    assert main(["verify", str(entry), "--ufvk-file", key, "--deadline-height", "2000"] + chain) == 1
    assert "NOT FOUND" in capsys.readouterr().out


# --- a seal disclosed with zreceipt (no viewing key) ---------------------------------------

SEALED = ROOT / "proof" / "sealed-on-testnet.txt"


def test_zreceipt_disclosure_of_the_first_live_seal(capsys):
    """zreceipt recovered output 0 of dacf40f5... from the raw testnet transaction with a one-output receipt;
    its memo is the seal of proof/sealed-on-testnet.txt."""
    out = FIX / "zreceipt" / "dacf40f5.verified.json"
    assert main(["verify", str(SEALED), "--zreceipt", str(out)]) == 0
    text = capsys.readouterr().out
    assert "DISCLOSED  commitment 1ae63081" in text and "dacf40f5e30d0ce0" in text and "not who sent it" in text
    changed = SEALED.read_bytes().replace(b"a", b"b", 1)
    d = records.load_disclosed(out)
    assert records.check_disclosed(hashing.commit_bytes(changed), d) == (False, f"commitment {hashing.commit_bytes(changed)}")


def test_zreceipt_of_a_payment_is_not_a_seal(tmp_path, capsys):
    assert main(["verify", str(SEALED), "--zreceipt", str(FIX / "zreceipt" / "9f76e7ed.verified.json")]) == 1
    assert "is not a seal of it" in capsys.readouterr().out
    bad = tmp_path / "bad.json"
    bad.write_text('{"memo": "MOR1|x"}', encoding="utf-8")
    with pytest.raises(ValueError):
        records.load_disclosed(bad)


def test_disclosed_batch_root_needs_the_matching_size():
    root = "ab" * 32
    d = {"txid": "00" * 32, "memo": memo.batch_memo(root, 5)}
    assert records.check_disclosed("cd" * 32, d, {"root": root, "size": 5})[0]
    assert not records.check_disclosed("cd" * 32, d, {"root": root, "size": 4})[0]
    assert not records.check_disclosed(root, d)[0]  # a batch memo is not a single-file seal
