"""Attacks by a dishonest sealer or organization that SECURITY.md lists; ids SEC-xx are the table rows.

Rows that rest on tests elsewhere are named in SECURITY.md; the ones here are the cases that needed
their own test, including the two honest "not prevented" ones (SEC-03, SEC-07), which assert what happens.
"""

import json
from pathlib import Path

from mor import hashing, memo
from mor.chain import ChainMemo, MockChain
from mor.cli import main
from mor.verify import find

DOCS = {"a.txt": b"alpha\n", "b.txt": b"bravo\n", "c.txt": b"charlie\n"}


def _batch(tmp: Path, name: str, docs: dict[str, bytes]):
    d = tmp / name
    for n, b in docs.items():
        (d / n).parent.mkdir(parents=True, exist_ok=True)
        (d / n).write_bytes(b)
    chain = ["--chain", "mock", "--mock-dir", str(tmp / "chain")]
    assert main(["batch", str(d), "--salt", "--proofs", str(tmp / (name + "-proofs")), *chain]) == 0
    manifest = json.loads((tmp / (name + ".mor-batch.json")).read_text())
    return d, chain, manifest, tmp / (name + "-proofs"), str(tmp / "chain" / "sealer.ufvk.txt")


def test_sec02_forged_claim_in_proof_is_replaced_by_the_chain(tmp_path, capsys):
    """SEC-02 backdating: a proof may say any block; verification with the key reports the chain's block."""
    d, chain, manifest, proofs, key = _batch(tmp_path, "q4", DOCS)
    p = proofs / "a.txt.mor-proof.json"
    proof = json.loads(p.read_text())
    proof["sealed"] = {"txid": "ee" * 32, "height": 1, "time": "2009-01-03T18:15:05+00:00", "network": "test"}
    p.write_text(json.dumps(proof))
    capsys.readouterr()
    assert main(["verify", str(d / "a.txt"), "--proof", str(p), "--ufvk-file", key, *chain]) == 0
    out = capsys.readouterr().out
    assert "block 1 " not in out and "2009" not in out
    real = MockChain(tmp_path / "chain").outgoing_memos()[0]
    assert f"block {real.height}" in out and real.txid in out


def test_sec02_resealing_later_never_moves_the_time_earlier_or_later():
    """SEC-02: the earliest mined seal counts; a copy sealed later changes nothing."""
    c = "aa" * 32
    m = [ChainMemo("t1", memo.seal_memo(c), 10, "x", 5), ChainMemo("t2", memo.seal_memo(c), 99, "y", 5)]
    assert find(c, m).first.height == 10 and find(c, list(reversed(m))).first.height == 10


def test_sec03_two_versions_sealed_both_verify(tmp_path, capsys):
    """SEC-03 NOT PREVENTED: a sealer can seal two different texts as 'the' report; each verifies alone."""
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    key = str(tmp_path / "chain" / "sealer.ufvk.txt")
    v1, v2 = tmp_path / "v1.txt", tmp_path / "v2.txt"
    v1.write_text("balance 100\n")
    v2.write_text("balance 900\n")
    assert main(["seal", str(v1), *chain]) == 0 and main(["seal", str(v2), *chain]) == 0
    assert main(["verify", str(v1), "--ufvk-file", key, *chain]) == 0
    assert main(["verify", str(v2), "--ufvk-file", key, *chain]) == 0
    capsys.readouterr()
    # neither is marked as replacing the other unless the sealer declared it
    assert main(["verify", str(v1), "--ufvk-file", key, *chain]) == 0
    out = capsys.readouterr().out
    assert "SUPERSEDED" not in out and "VERSION 1" in out


def test_sec06_proof_of_one_batch_does_not_open_another_root(tmp_path):
    """SEC-06 reuse of a leaf: a proof made for batch 1 cannot be pointed at batch 2's root."""
    d1, chain, m1, p1, key = _batch(tmp_path, "one", DOCS)
    d2, _, m2, p2, _ = _batch(tmp_path, "two", {"a.txt": DOCS["a.txt"], "z.txt": b"zulu\n"})
    proof = json.loads((p1 / "a.txt.mor-proof.json").read_text())
    swapped = {**proof, "root": m2["root"], "memo": m2["memo"], "size": m2["size"]}
    bad = tmp_path / "swapped.json"
    bad.write_text(json.dumps(swapped))
    assert main(["verify", str(d1 / "a.txt"), "--proof", str(bad)]) == 1
    assert main(["verify", str(d1 / "a.txt"), "--proof", str(bad), "--ufvk-file", key, *chain]) == 1
    # the same document in two batches (different salts) has two unrelated leaves
    assert m1["files"][0]["commitment"] != m2["files"][0]["commitment"]


def test_sec07_forged_seal_list_is_accepted_by_a_list_check_but_not_by_the_chain(tmp_path):
    """SEC-07: a seals.json is only as good as its giver. NOT PREVENTED for the page; mor verify on a wallet is."""
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    key = str(tmp_path / "chain" / "sealer.ufvk.txt")
    doc = tmp_path / "never-sealed.txt"
    doc.write_text("I never sealed this\n")
    MockChain(tmp_path / "chain")  # a sealer with an empty history
    forged = ChainMemo("ff" * 32, memo.seal_memo(hashing.commit_file(doc)), 4762100, "2026-12-19T10:34:10+00:00", 9)
    assert find(hashing.commit_file(doc), [forged]).found          # a forged list says SEALED
    assert main(["verify", str(doc), "--ufvk-file", key, *chain]) == 1  # the chain says NOT FOUND


def test_sec12_false_tx_and_block_in_proof_do_not_survive_a_chain_check(tmp_path, capsys):
    """SEC-12: a proof naming another tx is flagged by who (TRANSACTION DIFFERS)."""
    d, chain, manifest, proofs, key = _batch(tmp_path, "q4", DOCS)
    p = proofs / "b.txt.mor-proof.json"
    proof = json.loads(p.read_text())
    proof["sealed"] = {**(proof.get("sealed") or {}), "txid": "dd" * 32}
    p.write_text(json.dumps(proof))
    capsys.readouterr()
    assert main(["who", str(d / "b.txt"), "--proof", str(p), "--ufvk-file", key, *chain]) == 1
    assert "TRANSACTION DIFFERS" in capsys.readouterr().out


def test_sec05_withheld_proof_means_no_answer_not_a_false_yes(tmp_path):
    """SEC-05: without its proof (and salt) a batched document cannot be shown sealed."""
    d, chain, manifest, proofs, key = _batch(tmp_path, "q4", DOCS)
    assert main(["verify", str(d / "a.txt"), "--ufvk-file", key, *chain]) == 1
