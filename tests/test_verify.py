import pytest

from mor import memo
from mor.chain import ChainMemo
from mor.verify import describe, find, key_network, read_viewing_key

A, B, C = "aa" * 32, "bb" * 32, "cc" * 32


def cm(txid, text, height):
    return ChainMemo(txid, text, height, None if height is None else f"t{height}", 0 if height is None else 5)


def test_earliest_mined_seal_counts():
    r = find(A, [cm("x2", memo.seal_memo(A), 20), cm("x1", memo.seal_memo(A, salted=True), 10),
                 cm("x3", memo.seal_memo(A), None)])
    assert r.found and r.first.txid == "x1" and len(r.hits) == 2 and len(r.pending) == 1


def test_not_found_and_pending_only():
    assert not find(A, [cm("x", memo.seal_memo(B), 5)]).found
    r = find(A, [cm("x", memo.seal_memo(A), None)])
    assert not r.found and r.pending
    assert describe(r)[0].startswith("PENDING")


def test_foreign_memos_ignored():
    assert not find(A, [cm("x", "hello " + A, 5), cm("y", "AQ1|x|PROP|P1|" + A, 6)]).found


def test_supersede_both_directions():
    memos = [cm("s1", memo.seal_memo(A), 10), cm("s2", memo.supersede_memo(A, B), 11)]
    old = find(A, memos)
    assert old.found and old.superseded_by[0].txid == "s2"
    assert any(line.startswith("SUPERSEDED") for line in describe(old))
    new = find(B, memos)
    assert new.found and new.first.txid == "s2" and new.replaces


def test_batch_needs_root_and_size():
    memos = [cm("b", memo.batch_memo(C, 6), 12)]
    assert find(A, memos, batch_root=C, batch_size=6).found
    assert not find(A, memos, batch_root=C, batch_size=7).found
    assert not find(C, memos).found  # a batch root is not a file seal


def test_describe_states_limits():
    text = "\n".join(describe(find(A, [cm("x", memo.seal_memo(A), 3)])))
    assert "no later than block 3" in text and "not truth, authorship or ownership" in text


def test_read_viewing_key(tmp_path):
    f = tmp_path / "k.txt"
    f.write_text("uviewtest1" + "q" * 300 + "\n")
    assert key_network(read_viewing_key(f)) == "test"
    f.write_text("abandon " * 23 + "art")
    with pytest.raises(ValueError, match="seed"):
        read_viewing_key(f)
    f.write_text("secret-extended-key-test1qqq")
    with pytest.raises(ValueError, match="spending key"):
        read_viewing_key(f)
    f.write_text("utest1notakey")
    with pytest.raises(ValueError):
        read_viewing_key(f)


def test_real_testnet_key_file_is_a_testnet_ufvk():
    from pathlib import Path
    p = Path(__file__).resolve().parent.parent / "proof" / "sealer.ufvk.txt"
    assert key_network(read_viewing_key(p)) == "test"
