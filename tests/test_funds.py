"""Proof of funds to one verifier: a sealed claim in a self-send worth the threshold."""

import json
from pathlib import Path

import pytest

from mor import funds, hashing, memo
from mor.cli import main

ROOT = Path(__file__).resolve().parent.parent
LIVE = ROOT / "examples" / "proof-of-funds"
TXID = "ab" * 32


@pytest.fixture
def claimed(tmp_path, capsys):
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    out = tmp_path / "claim.json"
    assert main(["funds-claim", "--min", "0.005", "--challenge", "nonce-1", "--verifier", "V",
                 "-o", str(out), *chain]) == 0
    assert "self-send of exactly 500000 zat" in capsys.readouterr().out
    salt = json.loads((tmp_path / "claim.json.mor.json").read_text())["salt"]
    return out, salt


def _disclosed(claim, salt, value=500000):
    c = hashing.commit_file(claim, salt)
    return {"txid": TXID, "pool": "ironwood", "index": 0, "value_zat": value, "recipient": "utest1x",
            "memo": memo.seal_memo(c, salted=True)}


def test_claim_file_is_what_the_verifier_asked(claimed):
    doc = json.loads(claimed[0].read_text())
    assert (doc["format"], doc["threshold_zat"], doc["challenge"], doc["verifier"]) == \
        ("mor-funds-claim/1", 500000, "nonce-1", "V")


def test_zreceipt_of_the_output_shows_the_threshold(claimed):
    r = funds.check_disclosed(*claimed, _disclosed(*claimed), "nonce-1", height=7)
    assert r.ok and r.value_zat == 500000
    text = "\n".join(r.lines())
    assert "FUNDS SHOWN  at least 0.00500000 ZEC was controlled at block 7" in text
    assert funds.NOT_PROVEN in text and "who sent it is not shown by a zreceipt" in text


@pytest.mark.parametrize("change,why", [
    ({"value": 499999}, "output value 499999 zat < threshold 500000 zat"),
    ({"challenge": "nonce-2"}, "the claim carries a different challenge (replayed?)"),
    ({"salt": "00" * 32}, "the output's memo is not a seal of this claim"),
])
def test_wrong_value_challenge_or_claim_fails(claimed, change, why):
    claim, salt = claimed
    d = _disclosed(claim, salt, change.get("value", 500000))
    r = funds.check_disclosed(claim, change.get("salt", salt), d, change.get("challenge", "nonce-1"))
    assert not r.ok and why in "\n".join(r.lines()) and "NOT SHOWN" in "\n".join(r.lines())


def test_an_edited_claim_fails(claimed):
    claim, salt = claimed
    d = _disclosed(claim, salt)
    claim.write_text(claim.read_text().replace("500000", "5000000"))
    assert not funds.check_disclosed(claim, salt, d, "nonce-1").ok


def _entries(claim, salt, value=500000, authored=True):
    m = memo.seal_memo(hashing.commit_file(claim, salt), salted=True)
    rows = [{"txid": TXID, "category": "receive", "amountZat": value, "memoStr": m, "blockheight": 9,
             "status": "mined"}]
    if authored:
        rows.append({"txid": TXID, "category": "send", "amountZat": -10000, "memoStr": m, "blockheight": 9,
                     "status": "mined"})
    return rows


def test_viewing_key_route_also_shows_the_wallet_sent_it(claimed):
    r = funds.check_entries(*claimed, _entries(*claimed), "nonce-1", "test")
    assert not r.ok  # the mock claim says network "mock"
    r = funds.check_entries(*claimed, _entries(*claimed), "nonce-1", "mock")
    assert r.ok and r.height == 9 and "this wallet itself spent in that transaction" in "\n".join(r.lines())


def test_funds_sent_to_the_wallet_by_someone_else_do_not_count(claimed):
    r = funds.check_entries(*claimed, _entries(*claimed, authored=False), "nonce-1", "mock")
    assert not r.ok and "sent TO this wallet by someone else" in "\n".join(r.lines())


def test_no_output_with_the_seal(claimed):
    claim, salt = claimed
    r = funds.check_entries(claim, salt, _entries(claim, "11" * 32), "nonce-1", "mock")
    assert not r.ok and "no mined output of this wallet carries a seal of this claim" in r.lines()[0]


def test_threshold_must_be_a_positive_amount(tmp_path):
    for bad in ("0", "-1", "abc", "0.000000001"):
        assert main(["funds-claim", "--min", bad, "--challenge", "x", "-o", str(tmp_path / "c.json"),
                     "--dry-run"]) == 2
    assert main(["funds-claim", "--min", "0.01", "--challenge", " ", "-o", str(tmp_path / "c.json"),
                 "--dry-run"]) == 2


# --- the live run on testnet ------------------------------------------------------------


def test_live_claim_checks_with_its_zreceipt(capsys):
    challenge = (LIVE / "challenge.txt").read_text(encoding="utf-8")
    assert main(["funds-check", str(LIVE / "funds-claim.json"), "--receipt", str(LIVE / "funds-claim.json.mor.json"),
                 "--challenge", challenge, "--zreceipt", str(LIVE / "zreceipt.verified.json")]) == 0
    out = capsys.readouterr().out
    assert "FUNDS SHOWN  at least 0.00500000 ZEC" in out
    receipt = json.loads((LIVE / "funds-claim.json.mor.json").read_text(encoding="utf-8"))
    disclosed = json.loads((LIVE / "zreceipt.verified.json").read_text(encoding="utf-8"))
    assert receipt["txid"] == disclosed["txid"] and receipt["network"] == "test"
    assert main(["funds-check", str(LIVE / "funds-claim.json"), "--receipt", str(LIVE / "funds-claim.json.mor.json"),
                 "--challenge", "another-verifier", "--zreceipt", str(LIVE / "zreceipt.verified.json")]) == 1


def test_live_claim_checks_with_the_viewing_key_entries():
    """z_listtransactions of the sealer wallet, saved after the run (addresses removed)."""
    entries = json.loads((LIVE / "wallet-entries.json").read_text(encoding="utf-8"))
    challenge = (LIVE / "challenge.txt").read_text(encoding="utf-8")
    salt = json.loads((LIVE / "funds-claim.json.mor.json").read_text(encoding="utf-8"))["salt"]
    r = funds.check_entries(LIVE / "funds-claim.json", salt, entries, challenge, "test")
    assert r.ok and r.value_zat == 500000 and r.height and r.height > 4764890


def test_a_rerun_after_a_failed_send_keeps_the_claim(tmp_path, monkeypatch):
    from mor.chain import ChainError, MockChain
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    out = tmp_path / "claim.json"
    real = MockChain.seal

    def broke(self, *a, **k):
        raise ChainError("Insufficient funds: 0 zatoshis spendable")
    monkeypatch.setattr(MockChain, "seal", broke)
    assert main(["funds-claim", "--min", "0.005", "--challenge", "n", "-o", str(out), *chain]) == 2
    first = out.read_bytes()
    monkeypatch.setattr(MockChain, "seal", real)
    assert main(["funds-claim", "--min", "0.005", "--challenge", "n", "-o", str(out), *chain]) == 0
    assert out.read_bytes() == first  # the made_at time of the first attempt, which its intent committed to
    assert json.loads((tmp_path / "claim.json.mor.json").read_text())["txid"]
