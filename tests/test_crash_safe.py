"""Crash-safe sealing (mor/pending.py): a run killed between the wallet's send and the receipt never pays twice.

The crash is simulated on the mock chain: the wallet's send succeeds, then the process "dies" (an exception
nothing catches) before the receipt is written. The rerun must find the transaction in the wallet's sent
list and only finish the paperwork. No network, no real wallet.
"""

import json

import pytest

from mor import pending
from mor.chain import MockChain
from mor.cli import main


class PowerCut(BaseException):
    """Not an Exception: like a kill or a power cut, nothing in mor catches it."""


@pytest.fixture
def env(tmp_path):
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    doc = tmp_path / "doc.txt"
    doc.write_bytes(b"minutes of the board meeting\n")
    return tmp_path, chain, doc, str(tmp_path / "chain" / "sealer.ufvk.txt")


def _sent(tmp_path):
    return MockChain(tmp_path / "chain").outgoing_memos()


def _crash_after_send(monkeypatch):
    real = MockChain.seal

    def seal_then_die(self, memo, amount_zat=10_000, wait_secs=0):
        real(self, memo, amount_zat, wait_secs)  # the transaction IS sent ...
        raise PowerCut()                         # ... and the process dies before it learns the txid
    monkeypatch.setattr(MockChain, "seal", seal_then_die)


def _crash_before_send(monkeypatch):
    def die(self, memo, amount_zat=10_000, wait_secs=0):
        raise PowerCut()
    monkeypatch.setattr(MockChain, "seal", die)


@pytest.mark.parametrize("salted", [False, True])
def test_seal_crash_between_send_and_record_never_pays_twice(env, monkeypatch, capsys, salted):
    tmp, chain, doc, key = env
    flags = ["--salt"] if salted else []
    with monkeypatch.context() as m:
        _crash_after_send(m)
        with pytest.raises(PowerCut):
            main(["seal", str(doc), *flags, *chain])
    receipt = tmp / "doc.txt.mor.json"
    intent_file = pending.pending_path(receipt)
    assert not receipt.exists() and intent_file.exists()
    assert len(_sent(tmp)) == 1                                   # one transaction went out
    intent = json.loads(intent_file.read_text())
    assert intent["memo"] == _sent(tmp)[0].memo and len(intent["key"]) == 32

    capsys.readouterr()
    assert main(["seal", str(doc), *flags, *chain]) == 0          # the rerun
    out = capsys.readouterr().out
    assert "resuming an unfinished seal" in out and "nothing sent again" in out
    sent = _sent(tmp)
    assert len(sent) == 1                                         # still one: no second payment
    r = json.loads(receipt.read_text())
    assert r["txid"] == sent[0].txid and r["memo"] == sent[0].memo
    assert r["salt"] == intent["salt"]                            # the interrupted run's salt, not a new one
    assert not intent_file.exists()
    assert main(["verify", str(doc), "--ufvk-file", key, "--receipt", str(receipt), *chain]) == 0


def test_seal_crash_before_send_sends_once_on_rerun(env, monkeypatch):
    tmp, chain, doc, key = env
    with monkeypatch.context() as m:
        _crash_before_send(m)
        with pytest.raises(PowerCut):
            main(["seal", str(doc), "--salt", *chain])
    assert _sent(tmp) == [] and pending.pending_path(tmp / "doc.txt.mor.json").exists()
    assert main(["seal", str(doc), *chain]) == 0                  # no --salt now: the recorded salted intent wins
    sent = _sent(tmp)
    assert len(sent) == 1 and sent[0].memo.endswith("|S")
    assert json.loads((tmp / "doc.txt.mor.json").read_text())["txid"] == sent[0].txid


def test_old_seal_of_same_memo_is_not_mistaken_for_the_interrupted_one(env, monkeypatch):
    tmp, chain, doc, key = env
    assert main(["seal", str(doc), *chain]) == 0                  # an earlier, finished seal of the same file
    with monkeypatch.context() as m:
        _crash_before_send(m)
        with pytest.raises(PowerCut):
            main(["seal", str(doc), *chain])
    assert main(["seal", str(doc), *chain]) == 0                  # it was never sent: send it now
    assert len(_sent(tmp)) == 2


def test_file_changed_after_crash_is_refused_without_sending(env, monkeypatch):
    tmp, chain, doc, key = env
    with monkeypatch.context() as m:
        _crash_after_send(m)
        with pytest.raises(PowerCut):
            main(["seal", str(doc), *chain])
    doc.write_bytes(b"minutes of the board meeting, edited\n")
    assert main(["seal", str(doc), *chain]) == 2
    assert len(_sent(tmp)) == 1


def test_batch_crash_between_send_and_manifest_never_pays_twice(env, monkeypatch, capsys):
    tmp, chain, doc, key = env
    d = tmp / "pages"
    d.mkdir()
    for i in range(4):
        (d / f"p{i}.txt").write_text(f"page {i}")
    with monkeypatch.context() as m:
        _crash_after_send(m)
        with pytest.raises(PowerCut):
            main(["batch", str(d), "--salt", *chain])
    manifest_file = tmp / "pages.mor-batch.json"
    assert not manifest_file.exists() and len(_sent(tmp)) == 1
    assert main(["batch", str(d), "--salt", "--proofs", str(tmp / "proofs"), *chain]) == 0
    sent = _sent(tmp)
    manifest = json.loads(manifest_file.read_text())
    assert len(sent) == 1 and manifest["txid"] == sent[0].txid and manifest["memo"] == sent[0].memo
    assert not pending.pending_path(manifest_file).exists()
    proof = tmp / "proofs" / "p2.txt.mor-proof.json"
    assert main(["verify", str(d / "p2.txt"), "--ufvk-file", key, "--proof", str(proof), *chain]) == 0


def test_intent_record_is_never_sealed_as_part_of_a_batch(env, monkeypatch):
    tmp, chain, doc, key = env
    d = tmp / "folder"
    d.mkdir()
    (d / "a.txt").write_text("a")
    with monkeypatch.context() as m:
        _crash_before_send(m)
        with pytest.raises(PowerCut):
            main(["seal", str(d / "a.txt"), *chain])
    assert (d / ("a.txt.mor.json" + pending.PENDING_SUFFIX)).exists()
    assert main(["batch", str(d), "--dry-run", *chain]) == 0
    from mor.cli import _batch_files
    assert [p.name for p in _batch_files(d)] == ["a.txt"]


def test_find_sent_ignores_seals_mined_before_the_intent():
    from mor.chain import ChainMemo
    m = "MOR1|" + "ab" * 32
    intent = {"memo": m, "tip_before": 100}
    old = ChainMemo("aa" * 32, m, 90, "t", 11)
    assert pending.find_sent([old], intent) is None
    new = ChainMemo("bb" * 32, m, 101, "t", 1)
    unmined = ChainMemo("cc" * 32, m, None, None, 0)
    assert pending.find_sent([old, unmined, new], intent).txid == "bb" * 32
    assert pending.find_sent([old, unmined], intent).txid == "cc" * 32
