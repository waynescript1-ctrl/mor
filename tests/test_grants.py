"""Grant expenditure verification: sealed spends vs. the approved budget and the reported total."""

import json
import shutil
from pathlib import Path

import pytest

from mor import grants
from mor.cli import main

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "grant-milestone"
RECEIPTS = ["vps-invoice-2026-11.txt", "review-invoice-2026-11.txt", "timesheet-2026-11.txt"]
SPENDS = [("vps-invoice-2026-11.txt", "hardware_software", "120.00"),
          ("review-invoice-2026-11.txt", "services", "900.00"),
          ("timesheet-2026-11.txt", "compensation", "2000.00")]


def _report(tmp: Path, total: str = "3020.00", records=None) -> Path:
    doc = json.loads((EXAMPLE / "report.json").read_text(encoding="utf-8"))
    doc["reported_total"] = total
    if records is not None:
        doc["spends"] = [{"record": r} for r in records]
    p = tmp / "report.json"
    p.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return p


@pytest.fixture
def sealed(tmp_path):
    """The three demo receipts sealed as spends on the mock chain, and a report naming them."""
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    (tmp_path / "spends").mkdir()
    for name in RECEIPTS:
        shutil.copy(EXAMPLE / "spends" / name, tmp_path / "spends" / name)
    for name, line, amount in SPENDS:
        assert main(["grant-spend", str(tmp_path / "spends" / name), "--grant", "DEMO-GRANT-001",
                     "--milestone", "Milestone 1", "--line", line, "--amount", amount, *chain]) == 0
    key = str(tmp_path / "chain" / "sealer.ufvk.txt")
    return tmp_path, chain, key, _report(tmp_path)


def _check(sealed, report=None):
    tmp, chain, key, rep = sealed
    return main(["grant-check", str(report or rep), "--ufvk-file", key, *chain])


def test_sealed_spends_match_the_report(sealed, capsys):
    assert _check(sealed) == 0
    out = capsys.readouterr().out
    assert out.count("OK  ") == 3 + 3 + 1 and "MATCHED" in out
    assert "reported total 3020.00 USD; sealed and matching spends add up to 3020.00 USD" in out
    rec = json.loads((sealed[0] / "spends" / "vps-invoice-2026-11.txt.spend.json").read_text(encoding="utf-8"))
    assert rec["receipt_sha256"] == grants.sha256_file(EXAMPLE / "spends" / "vps-invoice-2026-11.txt")
    assert json.loads((sealed[0] / "spends" / "vps-invoice-2026-11.txt.spend.json.mor.json").read_text())["salted"]


def test_an_edited_invoice_fails(sealed, capsys):
    f = sealed[0] / "spends" / "review-invoice-2026-11.txt"
    f.write_bytes(f.read_bytes().replace(b"900.00", b"1900.00"))
    assert _check(sealed) == 1
    out = capsys.readouterr().out
    assert "not the one the sealed record names" in out and "MISMATCH" in out
    assert "add up to 2120.00 USD (DIFFERENT)" in out


def test_a_record_changed_after_sealing_fails(sealed, capsys):
    f = sealed[0] / "spends" / "timesheet-2026-11.txt.spend.json"
    f.write_text(f.read_text(encoding="utf-8").replace('"2000.00"', '"2500.00"'), encoding="utf-8")
    assert _check(sealed, _report(sealed[0], "3520.00")) == 1
    assert "the record is not sealed by the grantee's wallet" in capsys.readouterr().out


def test_reported_total_must_equal_the_sealed_sum(sealed, capsys):
    assert _check(sealed, _report(sealed[0], "3500.00")) == 1
    assert "reported total 3500.00 USD; sealed and matching spends add up to 3020.00 USD (DIFFERENT)" in \
        capsys.readouterr().out


def test_unapproved_line_and_over_budget_fail(sealed, capsys):
    tmp, chain, key, _ = sealed
    extra = tmp / "spends" / "party.txt"
    extra.write_text("DEMO: team dinner 300.00 USD\n")
    assert main(["grant-spend", str(extra), "--grant", "DEMO-GRANT-001", "--line", "entertainment",
                 "--amount", "300.00", *chain]) == 0
    recs = [f"spends/{n}.spend.json" for n in RECEIPTS] + ["spends/party.txt.spend.json"]
    assert _check(sealed, _report(tmp, "3320.00", recs)) == 1
    assert "line 'entertainment' is not an approved expense line" in capsys.readouterr().out
    big = tmp / "spends" / "laptop.txt"
    big.write_text("DEMO: laptop 400.00 USD\n")
    assert main(["grant-spend", str(big), "--grant", "DEMO-GRANT-001", "--line", "hardware_software",
                 "--amount", "400.00", *chain]) == 0
    recs = [f"spends/{n}.spend.json" for n in RECEIPTS] + ["spends/laptop.txt.spend.json"]
    assert _check(sealed, _report(tmp, "3420.00", recs)) == 1
    assert "line 'hardware_software': 520.00 of 300.00 USD approved (OVER BUDGET)" in capsys.readouterr().out


def test_one_receipt_claimed_twice_fails(sealed, capsys):
    tmp, chain, key, _ = sealed
    again = tmp / "spends" / "again"
    again.mkdir()
    shutil.copy(EXAMPLE / "spends" / "vps-invoice-2026-11.txt", again / "vps-invoice-2026-11.txt")
    assert main(["grant-spend", str(again / "vps-invoice-2026-11.txt"), "--grant", "DEMO-GRANT-001",
                 "--line", "hardware_software", "--amount", "120.00", *chain]) == 0
    recs = [f"spends/{n}.spend.json" for n in RECEIPTS] + ["spends/again/vps-invoice-2026-11.txt.spend.json"]
    assert _check(sealed, _report(tmp, "3140.00", recs)) == 1
    assert "the same receipt file was already claimed by spends/vps-invoice-2026-11.txt.spend.json" in \
        capsys.readouterr().out


def test_a_spend_of_another_grant_fails(sealed, capsys):
    tmp, chain, key, _ = sealed
    other = tmp / "spends" / "other.txt"
    other.write_text("DEMO: invoice of another grant\n")
    assert main(["grant-spend", str(other), "--grant", "OTHER-GRANT", "--line", "services",
                 "--amount", "100.00", *chain]) == 0
    recs = [f"spends/{n}.spend.json" for n in RECEIPTS] + ["spends/other.txt.spend.json"]
    assert _check(sealed, _report(tmp, "3120.00", recs)) == 1
    assert "record is for grant 'OTHER-GRANT', not 'DEMO-GRANT-001'" in capsys.readouterr().out


def test_spends_sealed_by_another_wallet_do_not_count(sealed, tmp_path, capsys):
    other = tmp_path / "other.ufvk.txt"
    other.write_text("uviewmock1" + "11" * 24)
    tmp, chain, key, rep = sealed
    assert main(["grant-check", str(rep), "--ufvk-file", str(other), *chain]) == 1
    assert capsys.readouterr().out.count("not sealed by the grantee's wallet") == 3


def test_a_zec_payment_is_matched_with_its_zreceipt(sealed, capsys):
    """A spend paid in ZEC names its payment; the real zreceipt of 9f76e7ed (0.001 TAZ) must agree."""
    tmp, chain, key, _ = sealed
    shutil.copy(ROOT / "docs" / "receipts" / "9f76e7ed.verified.json", tmp / "spends" / "9f76e7ed.verified.json")
    inv = tmp / "spends" / "zec-invoice.txt"
    inv.write_text("DEMO: invoice paid in ZEC, 0.001 TAZ = 0.05 USD\n")
    txid = "9f76e7ed02d46e7eb6901926d2b4aaf52960d4c2c45a2acec072cfa5bce23817"
    for value, out_code in ((100000, 0), (200000, 1)):
        assert main(["grant-spend", str(inv), "--grant", "DEMO-GRANT-001", "--line", "services",
                     "--amount", "0.05", "--paid-txid", txid, "--paid-zat", str(value),
                     "--paid-zreceipt", "9f76e7ed.verified.json", *chain]) == 0
        recs = [f"spends/{n}.spend.json" for n in RECEIPTS] + ["spends/zec-invoice.txt.spend.json"]
        assert _check(sealed, _report(tmp, "3020.05", recs)) == out_code
    out = capsys.readouterr().out
    assert "paid in tx 9f76e7ed02d4... (100000 zat, zreceipt)" in out
    assert "the zreceipt shows 100000 zat paid, the record says 200000" in out


def test_grant_check_needs_a_key_or_a_seal_list(sealed, capsys):
    assert main(["grant-check", str(sealed[3])]) == 2


# --- the live example ---------------------------------------------------------------


def test_live_example_matches_its_published_seals(capsys):
    seals = EXAMPLE / "spend-seals.testnet.json"
    assert main(["grant-check", str(EXAMPLE / "report.json"), "--seals", str(seals)]) == 0
    out = capsys.readouterr().out
    assert "MATCHED" in out and out.count("published seal list, offline") == 3
    doc = json.loads(seals.read_text(encoding="utf-8"))
    assert len({s["txid"] for s in doc["seals"]}) == 3 and all(s["height"] for s in doc["seals"])
    for name in RECEIPTS:  # each seal receipt names the transaction the seal list has
        r = json.loads((EXAMPLE / "spends" / f"{name}.spend.json.mor.json").read_text(encoding="utf-8"))
        assert r["network"] == "test" and r["txid"] in {s["txid"] for s in doc["seals"]}


def test_live_example_with_one_changed_byte_fails(tmp_path, capsys):
    shutil.copytree(EXAMPLE, tmp_path / "g")
    f = tmp_path / "g" / "spends" / "timesheet-2026-11.txt"
    f.write_bytes(f.read_bytes() + b" ")
    assert main(["grant-check", str(tmp_path / "g" / "report.json"), "--seals",
                 str(tmp_path / "g" / "spend-seals.testnet.json")]) == 1
    assert "timesheet-2026-11.txt is not the one the sealed record names" in capsys.readouterr().out
