"""Version chains: a seal names the seal it replaces (|R<txid>); verify reports version N, offline."""

import json

import pytest

from mor import memo
from mor.chain import ChainMemo
from mor.cli import main
from mor.verify import describe, find

A, B, C = "aa" * 32, "bb" * 32, "cc" * 32
T1, T2, T3 = "11" * 32, "22" * 32, "33" * 32


def cm(txid, text, height):
    return ChainMemo(txid, text, height, None if height is None else f"t{height}", 0 if height is None else 5)


def test_memo_roundtrip_and_strictness():
    for text, kind in ((memo.seal_memo(B, prev=T1), "file"), (memo.seal_memo(B, salted=True, prev=T1), "salted"),
                       (memo.batch_memo(B, 4, prev=T1), "batch")):
        s = memo.parse(text)
        assert (s.kind, s.digest, s.prev) == (kind, B, T1)
        assert len(text.encode()) < memo.MEMO_MAX_BYTES
    assert memo.parse(memo.seal_memo(B)).prev == ""
    assert memo.parse("MOR1|" + B + "|R" + "11" * 31).kind == "foreign"  # short txid
    assert memo.parse("MOR1|" + B + "|R" + ("ab" * 32).upper()).kind == "foreign"
    assert memo.parse("MOR1|SUPERSEDE|" + A + "|" + B + "|R" + T1).kind == "foreign"
    with pytest.raises(memo.MemoError):
        memo.seal_memo(B, prev="nothex")


def test_three_versions_each_verifies_and_is_marked():
    memos = [cm(T1, memo.seal_memo(A), 10), cm(T2, memo.seal_memo(B, prev=T1), 20),
             cm(T3, memo.seal_memo(C, prev=T2), 30)]
    v1, v2, v3 = (find(x, memos) for x in (A, B, C))
    assert [r.version["number"] for r in (v1, v2, v3)] == [1, 2, 3]
    assert all(r.found for r in (v1, v2, v3))  # the old versions still verify
    assert v1.first.height == 10 and v1.version["superseded"] and v1.version["replaced_by"][0]["txid"] == T2
    assert v2.version["superseded"] and v2.version["replaces"][0]["txid"] == T1
    assert not v3.version["superseded"] and v3.version["replaces"][0]["txid"] == T2
    text = "\n".join(describe(v1))
    assert "version 1" in text and "SUPERSEDED" in text and "block 10" in text
    assert "version 3" in "\n".join(describe(v3))


def test_newer_seal_not_mined_yet_does_not_supersede():
    memos = [cm(T1, memo.seal_memo(A), 10), cm(T2, memo.seal_memo(B, prev=T1), None)]
    r = find(A, memos)
    assert r.found and not r.version["superseded"] and r.version["replaced_by"][0]["height"] is None
    assert "not mined yet" in "\n".join(describe(r))


def test_unknown_predecessor_is_counted_not_invented():
    r = find(B, [cm(T2, memo.seal_memo(B, prev=T1), 20)])
    assert r.version["number"] == 2 and r.version["predecessor_unknown"]
    assert r.version["replaces"][0] == {"txid": T1, "height": None, "time": None, "digest": None, "kind": "unknown"}


def test_cycle_does_not_hang():
    memos = [cm(T1, memo.seal_memo(A, prev=T2), 10), cm(T2, memo.seal_memo(B, prev=T1), 20)]
    assert find(A, memos).version["number"] == 2


def test_supersede_memo_also_counts_as_a_version_link():
    memos = [cm(T1, memo.seal_memo(A), 10), cm(T2, memo.supersede_memo(A, B), 11)]
    assert find(A, memos).version["number"] == 1 and find(A, memos).version["superseded"]
    r = find(B, memos)
    assert r.version["number"] == 2 and r.version["replaces"][0]["txid"] == T1


def test_batch_versions():
    memos = [cm(T1, memo.batch_memo(A, 3), 10), cm(T2, memo.batch_memo(B, 4, prev=T1), 20)]
    r = find(C, memos, batch_root=B, batch_size=4)
    assert r.version["number"] == 2 and r.version["replaces"][0]["txid"] == T1


def test_cli_replaces_end_to_end(tmp_path, capsys):
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    key = str(tmp_path / "chain" / "sealer.ufvk.txt")
    doc = tmp_path / "thesis.txt"
    doc.write_bytes(b"draft one")
    assert main(["seal", str(doc), *chain]) == 0
    t1 = json.loads((tmp_path / "thesis.txt.mor.json").read_text())["txid"]
    doc.write_bytes(b"draft two")
    assert main(["seal", str(doc), "--replaces", t1, *chain]) == 0
    r2 = json.loads((tmp_path / "thesis.txt.mor.json").read_text())
    assert r2["replaces"] == t1 and r2["memo"].endswith("|R" + t1)
    capsys.readouterr()
    assert main(["verify", str(doc), "--ufvk-file", key, *chain]) == 0
    out = capsys.readouterr().out
    assert "version 2" in out and f"replaces {t1}" in out
    doc.write_bytes(b"draft one")  # the old version: still verifies, marked superseded
    assert main(["verify", str(doc), "--ufvk-file", key, *chain]) == 0
    out = capsys.readouterr().out
    assert "version 1" in out and "SUPERSEDED" in out and "replaced by tx" in out
    assert main(["seal", str(doc), "--replaces", "xyz", *chain]) == 2


@pytest.mark.parametrize("order", ["root first", "root last"])
def test_batch_send_transaction_with_several_memos_keeps_its_version_link(order):
    """batch-send puts the root memo and one MOR1P proof memo per recipient in ONE transaction; the sealer's
    wallet lists them all under that txid. The proof memos must not hide the root's |R<txid> (it did: the last
    memo of a txid won, so a replacing batch-send read as VERSION 1)."""
    proofs = [cm(T2, f"MOR1P|{B}|{i}|3|" + "A" * 43, 20) for i in range(3)]
    root = cm(T2, memo.batch_memo(B, 3, prev=T1), 20)
    memos = [cm(T1, memo.batch_memo(A, 3), 10)] + ([root] + proofs if order == "root first" else proofs + [root])
    r = find(C, memos, batch_root=B, batch_size=3)
    assert r.version["number"] == 2 and r.version["replaces"][0]["txid"] == T1 and not r.version["predecessor_unknown"]
    old = find(C, memos, batch_root=A, batch_size=3)
    assert old.version["superseded"] and old.version["replaced_by"][0]["txid"] == T2


def test_batch_send_replaces_end_to_end(tmp_path, capsys):
    from mor.chain import mock_key
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    d = tmp_path / "docs"
    d.mkdir()
    for i in range(3):
        (d / f"f{i}.txt").write_text(f"file {i}")
    rec = tmp_path / "rec.json"
    rec.write_text(json.dumps({f"f{i}.txt": mock_key() for i in range(3)}))
    assert main(["batch", str(d), "--out", str(tmp_path / "b1.json"), *chain]) == 0
    t1 = json.loads((tmp_path / "b1.json").read_text())["txid"]
    (d / "f0.txt").write_text("file 0, corrected")
    assert main(["batch-send", str(d), "--to", str(rec), "--replaces", t1, "--proofs", str(tmp_path / "p"), *chain]) == 0
    capsys.readouterr()
    assert main(["verify", str(d / "f0.txt"), "--proof", str(tmp_path / "p" / "f0.txt.mor-proof.json"), "--ufvk-file",
                 str(tmp_path / "chain" / "sealer.ufvk.txt"), *chain]) == 0
    out = capsys.readouterr().out
    assert "VERSION 2" in out and f"replaces {t1}" in out
