"""mor verify-zots: receipts made by zots / ProofStamp, checked with Mör's own code (fixtures: tests/fixtures/proofstamp)."""

import hashlib
import json
from pathlib import Path

import pytest

from mor import zots
from mor.cli import main
from mor.hashing import merkle_root

F = Path(__file__).resolve().parent / "fixtures" / "proofstamp"
REAL = F / "proofstamp-test.txt.zots"
TX_SINGLE = "26b5dc2ec788d1c1173ea15107bb0ac9cf9f647814a8a8854dd6e76cabc23516"
TX_BATCH = "7fb10f58913a295b79e18dd21ad272e53a1a3a825b94225f335f8e436f0fabca"
ROOT = "ea4917cb4ef5a91bc564ee1ff2413bc5e7b84ab695019cd28f58eada1d1180b5"


def test_reads_real_zots_receipt():
    r = zots.load(REAL)
    assert r.kind == "zots" and r.stamped_hash == r.file_hash
    assert [(a.network, a.txid, a.block_height) for a in r.attestations] == [("testnet", TX_SINGLE, 4762440)]


def test_file_valid_and_edited_copy_modified():
    r = zots.load(REAL)
    assert zots.check_offline(r, F / "proofstamp-test.txt")[0]
    ok, lines = zots.check_offline(r, F / "proofstamp-test-edited.txt")
    assert not ok and "MODIFIED" in "\n".join(lines)


@pytest.mark.parametrize("i", [1, 2, 3, 4])
def test_every_batch_receipt_leads_to_the_stamped_root(i):
    r = zots.load(F / "batch" / f"certificate-{i}.txt.proofstamp.json")
    assert r.kind == "proofstamp-batch" and r.stamped_hash == ROOT
    assert r.attestations[0].txid == TX_BATCH
    assert zots.check_offline(r, F / "batch" / f"certificate-{i}.txt")[0]
    other = F / "batch" / f"certificate-{i % 4 + 1}.txt"
    assert not zots.check_offline(r, other)[0]


def test_tampered_batch_path_fails():
    d = json.loads((F / "batch" / "certificate-1.txt.proofstamp.json").read_text(encoding="utf-8"))
    d["path"][0]["side"] = "left"
    assert not zots.check_offline(zots.parse(json.dumps(d)), F / "batch" / "certificate-1.txt")[0]


def test_their_tree_is_moers_tree():
    """ProofStamp pairs neighbours and carries an odd node up; that is the RFC 6962 tree mor/hashing.py builds."""
    files = [hashlib.sha256(f"doc {i}".encode()).hexdigest() for i in range(64)]

    def carry_up(digests):
        level = [zots._leaf(bytes.fromhex(d)) for d in digests]
        while len(level) > 1:
            level = [zots._node(level[i], level[i + 1]) if i + 1 < len(level) else level[i]
                     for i in range(0, len(level), 2)]
        return level[0].hex()

    for n in range(2, 65):
        assert carry_up(files[:n]) == merkle_root(files[:n]), n
    four = [zots.sha256_file(F / "batch" / f"certificate-{i}.txt") for i in (1, 2, 3, 4)]
    assert merkle_root(four) == ROOT


def test_memo_format():
    m = zots.memo_bytes(ROOT)
    assert len(m) == 512 and m[:8] == b"\x00zOTS\x00\x00\x01" and zots.memo_hash(m) == ROOT
    assert zots.memo_hash(b"MOR1|" + b"0" * 60) is None


def test_rejects_bad_receipts():
    for bad in ["zots1abc", "{}", '{"version":1,"hash":"XYZ","attestations":[]}',
                '{"version":1,"hash":"' + "a" * 64 + '","hash_algorithm":"sha1"}']:
        with pytest.raises(zots.ZotsError):
            zots.parse(bad)


class _Watch:
    """The listing a watch-only zecd wallet made from ProofStamp's published viewing key returned on 2026-12-20."""

    def __init__(self, entries):
        self.entries = entries

    def can_spend(self):
        return False

    def _entries(self):
        return self.entries


def _watch():
    return _Watch(json.loads((F / "watch-listtransactions.json").read_text(encoding="utf-8")))


def test_viewing_key_memos_hold_their_stamps(capsys):
    entries = _watch().entries
    assert zots.memos_in_entries(entries, TX_BATCH) == ([ROOT], True)
    found, authored = zots.memos_in_entries(entries, TX_SINGLE)
    assert found == [zots.load(REAL).stamped_hash] and authored is False   # seen only as received
    assert zots.run(str(REAL), str(F / "proofstamp-test.txt"), False, _watch()) == 0
    assert "seen only as RECEIVED" in capsys.readouterr().out
    rc = zots.run(str(F / "batch" / "certificate-2.txt.proofstamp.json"), str(F / "batch" / "certificate-2.txt"),
                  False, _watch())
    assert rc == 0 and "written by the key holder" in capsys.readouterr().out


def test_other_issuer_key_reads_nothing():
    assert zots.run(str(REAL), str(F / "proofstamp-test.txt"), False, _Watch([])) == 1


def test_spending_wallet_refused():
    w = _watch()
    w.can_spend = lambda: True
    assert zots.run(str(REAL), None, False, w) == 2


def test_cli(capsys):
    assert main(["verify-zots", str(REAL), "--file", str(F / "proofstamp-test.txt")]) == 0
    assert main(["verify-zots", str(REAL), "--file", str(F / "proofstamp-test-edited.txt")]) == 1
    assert main(["verify-zots", str(REAL), "--ufvk-file", str(REAL)]) == 2   # needs --chain zecd
    assert "VALID" in capsys.readouterr().out
