"""File commitments and the batch Merkle tree.

Commitment of a file:
    plain   sha256(file bytes)
    salted  sha256(salt || file bytes), salt = 32 random bytes (64 hex chars) kept by the owner

A plain hash of a guessable file (a form letter, a grade sheet with few possible values) can be
confirmed by anyone who guesses the content and hashes it. The salt stops that: without it the
on-chain hash says nothing, and the owner reveals it only to the person who should verify.

Batch: an RFC 6962 / RFC 9162 Merkle tree over the file commitments (leaf = H(0x00 || c),
node = H(0x01 || left || right), no duplicated last leaf), so one memo seals thousands of files and
each file gets a short inclusion proof.
"""

from __future__ import annotations

import hashlib
import secrets
from pathlib import Path

CHUNK = 1 << 20
SALT_BYTES = 32


def new_salt() -> str:
    return secrets.token_hex(SALT_BYTES)


def parse_salt(salt: str) -> bytes:
    s = str(salt).strip().lower()
    try:
        b = bytes.fromhex(s)
    except ValueError:
        raise ValueError("salt must be hex") from None
    if len(b) != SALT_BYTES:
        raise ValueError(f"salt must be {SALT_BYTES} bytes ({SALT_BYTES * 2} hex characters)")
    return b


def commit_bytes(data: bytes, salt: str | None = None) -> str:
    h = hashlib.sha256()
    if salt:
        h.update(parse_salt(salt))
    h.update(data)
    return h.hexdigest()


def commit_file(path: str | Path, salt: str | None = None) -> str:
    """Streamed, so large files (scans, datasets) never sit in memory whole."""
    h = hashlib.sha256()
    if salt:
        h.update(parse_salt(salt))
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


# --- Merkle tree (RFC 9162 section 2.1) ------------------------------------------


def _leaf(c: bytes) -> bytes:
    return hashlib.sha256(b"\x00" + c).digest()


def _node(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def _split(n: int) -> int:
    k = 1
    while k << 1 < n:
        k <<= 1
    return k


def _mth(leaves: list[bytes]) -> bytes:
    if len(leaves) == 1:
        return _leaf(leaves[0])
    k = _split(len(leaves))
    return _node(_mth(leaves[:k]), _mth(leaves[k:]))


def _path(m: int, leaves: list[bytes]) -> list[bytes]:
    if len(leaves) == 1:
        return []
    k = _split(len(leaves))
    if m < k:
        return _path(m, leaves[:k]) + [_mth(leaves[k:])]
    return _path(m - k, leaves[k:]) + [_mth(leaves[:k])]


def merkle_root(commitments: list[str]) -> str:
    if not commitments:
        raise ValueError("a batch needs at least one file")
    return _mth([bytes.fromhex(c) for c in commitments]).hex()


def merkle_path(commitments: list[str], index: int) -> list[str]:
    if not 0 <= index < len(commitments):
        raise IndexError("leaf index out of range")
    return [p.hex() for p in _path(index, [bytes.fromhex(c) for c in commitments])]


def root_from_path(commitment: str, index: int, size: int, path: list[str]) -> str | None:
    """RFC 9162 2.1.3.2: recompute the root from one leaf and its path; None if the path is malformed."""
    if not 0 <= index < size:
        return None
    fn, sn = index, size - 1
    r = _leaf(bytes.fromhex(commitment))
    for p_hex in path:
        p = bytes.fromhex(p_hex)
        if sn == 0:
            return None
        if fn & 1 or fn == sn:
            r = _node(p, r)
            if not fn & 1:
                while not fn & 1 and fn != 0:
                    fn >>= 1
                    sn >>= 1
        else:
            r = _node(r, p)
        fn >>= 1
        sn >>= 1
    return r.hex() if sn == 0 else None
