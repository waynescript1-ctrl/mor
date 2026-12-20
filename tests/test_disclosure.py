"""ZIP 311 output disclosures (mor/disclosure.py) on the real zreceipts of seal 12 and of the payment 9f76e7ed."""

import hashlib
import json
import struct
from pathlib import Path

import pytest

from mor import disclosure, records
from mor.cli import main

ROOT = Path(__file__).resolve().parent.parent
POF = ROOT / "examples" / "proof-of-funds"
REC = ROOT / "docs" / "receipts"
CHALLENGE = "nonce-48d5f049c99f719c"


def _zr(path):
    return path.read_text(encoding="utf-8").strip()


def test_zrcpt_parses_into_the_zip311_output_fields():
    z = disclosure.parse_zrcpt(_zr(POF / "zreceipt.zrcpt.txt"))
    assert (z["net"], z["pool"], z["index"]) == ("test", "ironwood", 1)
    assert z["txid"].startswith("be4a972d") and len(z["ock"]) == 64
    for bad in ("zrcpt1!!!", "zrcpt2abc", "uview1abc", "zrcpt1" + "e30"):   # e30 = "{}"
        with pytest.raises(ValueError):
            disclosure.parse_zrcpt(bad)


def test_digest_uses_the_zip311_personalisation_and_covers_msg():
    d = disclosure.build([_zr(POF / "zreceipt.zrcpt.txt")], CHALLENGE)
    enc = disclosure.unsigned_encoding(d)
    want = hashlib.blake2b(enc, digest_size=32, person=b"ZIP311Signed" + struct.pack("<I", 1)).hexdigest()
    assert disclosure.digest(d) == want
    assert disclosure.digest({**d, "msg": "another"}) != want
    assert disclosure.digest({**d, "net": "main"}) != want                     # coin type 133 vs 1
    assert b"ock" in enc and b"\n" not in enc


def test_committed_disclosure_is_what_disclose_writes():
    d = disclosure.build([_zr(POF / "zreceipt.zrcpt.txt")], CHALLENGE)
    assert disclosure.load(POF / "zip311-disclosure.json") == d


def test_preview_says_what_is_and_is_not_disclosed():
    d = disclosure.build([_zr(POF / "zreceipt.zrcpt.txt")], CHALLENGE)
    text = "\n".join(disclosure.preview(d))
    assert "ironwood output 1: its value, recipient address and memo" in text
    assert "not disclosed: the other outputs and every spend" in text and CHALLENGE in text


def test_seal_12_outputs_disclosed_challenge_and_claim_seal_match():
    d = disclosure.load(POF / "zip311-disclosure.json")
    salt = json.loads((POF / "funds-claim.json.mor.json").read_text(encoding="utf-8"))["salt"]
    r = disclosure.check(d, [records.load_disclosed(POF / "zreceipt.verified.json")], CHALLENGE,
                         POF / "funds-claim.json", salt)
    assert r.ok, r.lines()
    text = "\n".join(r.lines())
    assert "OUTPUTS DISCLOSED" in text and "500000 zat" in text and "not a complete ZIP 311 disclosure" in text
    assert "requires at least one spend" in text                       # ZIP 311 step 1, said, not hidden


def test_wrong_challenge_missing_recovery_other_tx_and_duplicate_fail():
    d = disclosure.load(POF / "zip311-disclosure.json")
    v = records.load_disclosed(POF / "zreceipt.verified.json")
    assert not disclosure.check(d, [v], "nonce-of-another-verifier").ok
    assert not disclosure.check(d, []).ok                                 # step 5 not shown
    other = records.load_disclosed(REC / "9f76e7ed.verified.json")
    assert not disclosure.check(d, [v, other]).ok
    dup = {**d, "outputs": d["outputs"] * 2}
    assert not disclosure.check(dup, [v]).ok
    spends = {**d, "saplingSpends": [{"index": 0}]}
    assert not disclosure.check(spends, [v]).ok                           # cannot verify spend proofs: never OK
    assert not disclosure.check(d, [v], file=POF / "challenge.txt").ok    # another file's seal is not in the memo


def test_receipts_of_two_transactions_are_refused():
    with pytest.raises(ValueError):
        disclosure.build([_zr(POF / "zreceipt.zrcpt.txt"), _zr(REC / "9f76e7ed.zrcpt.txt")])


def test_cli_disclose_and_check_on_the_payment_receipt(tmp_path, capsys):
    out = tmp_path / "d.json"
    assert main(["disclose", str(REC / "9f76e7ed.zrcpt.txt"), "--msg", "audit-2026", "-o", str(out)]) == 0
    assert main(["disclosure-check", str(out), "--recovered", str(REC / "9f76e7ed.verified.json"),
                 "--challenge", "audit-2026"]) == 0
    assert main(["disclosure-check", str(out), "--recovered", str(REC / "9f76e7ed.verified.json"),
                 "--challenge", "other"]) == 1
    text = capsys.readouterr().out
    assert "ironwood output 0: recovered by zreceipt verify, 100000 zat" in text and "NOT DISCLOSED" in text
