import hashlib

import pytest

from mor import hashing


def test_plain_and_salted(tmp_path):
    p = tmp_path / "f.bin"
    p.write_bytes(b"hello")
    assert hashing.commit_file(p) == hashlib.sha256(b"hello").hexdigest()
    salt = "11" * 32
    assert hashing.commit_file(p, salt) == hashlib.sha256(bytes.fromhex(salt) + b"hello").hexdigest()
    assert hashing.commit_bytes(b"hello", salt) == hashing.commit_file(p, salt)


def test_streaming_large_file(tmp_path):
    data = b"x" * (3 * hashing.CHUNK + 17)
    p = tmp_path / "big"
    p.write_bytes(data)
    assert hashing.commit_file(p) == hashlib.sha256(data).hexdigest()


def test_salt_validation():
    assert len(hashing.new_salt()) == 64
    with pytest.raises(ValueError):
        hashing.parse_salt("abcd")
    with pytest.raises(ValueError):
        hashing.parse_salt("zz" * 32)


def _c(i):
    return hashlib.sha256(str(i).encode()).hexdigest()


def test_single_leaf_root_is_leaf_hash():
    c = _c(0)
    assert hashing.merkle_root([c]) == hashlib.sha256(b"\x00" + bytes.fromhex(c)).hexdigest()
    assert hashing.merkle_path([c], 0) == []


def test_two_leaves_rfc6962_shape():
    a, b = _c(1), _c(2)
    la = hashlib.sha256(b"\x00" + bytes.fromhex(a)).digest()
    lb = hashlib.sha256(b"\x00" + bytes.fromhex(b)).digest()
    assert hashing.merkle_root([a, b]) == hashlib.sha256(b"\x01" + la + lb).hexdigest()


@pytest.mark.parametrize("n", list(range(1, 34)) + [100])
def test_every_proof_verifies(n):
    cs = [_c(i) for i in range(n)]
    root = hashing.merkle_root(cs)
    for i in range(n):
        path = hashing.merkle_path(cs, i)
        assert hashing.root_from_path(cs[i], i, n, path) == root


def test_tampered_proofs_fail():
    cs = [_c(i) for i in range(7)]
    root = hashing.merkle_root(cs)
    path = hashing.merkle_path(cs, 3)
    assert hashing.root_from_path(_c(99), 3, 7, path) != root  # other content
    assert hashing.root_from_path(cs[3], 4, 7, path) != root  # wrong position
    # wrong size (the batch memo B<n> binds the size; a left-subtree leaf can share its path)
    assert hashing.root_from_path(cs[6], 6, 8, hashing.merkle_path(cs, 6)) != root
    bad = list(path)
    bad[0] = "00" * 32
    assert hashing.root_from_path(cs[3], 3, 7, bad) != root
    assert hashing.root_from_path(cs[3], 3, 7, path + ["00" * 32]) is None  # too long
    assert hashing.root_from_path(cs[3], 9, 7, path) is None


def test_leaf_is_not_a_node():
    # domain separation: an inner node value sealed as a "file" cannot pose as a 2-leaf root
    a, b = _c(1), _c(2)
    assert hashing.merkle_root([a, b]) != hashing.merkle_root([hashing.merkle_root([a, b])])
