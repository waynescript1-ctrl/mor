"""The MOR1 memo format: what a seal looks like inside a Zcash memo field.

    MOR1|<sha256 hex>              a file commitment: sha256(file)
    MOR1|<sha256 hex>|S            a salted commitment: sha256(salt || file), salt kept by the owner
    MOR1|<merkle root hex>|B<n>    a batch: RFC 6962 Merkle root over n file commitments
    MOR1|SUPERSEDE|<old>|<new>     the sealer marks an earlier commitment as replaced by a newer one
    MOR1|REVOKE|<hash>[|<reason>]  the sealer withdraws a commitment (a revoked diploma, a cancelled
                                   certificate) with no replacement; reason is an optional short code

Any of the first three may end with ``|R<txid>``: the seal names the earlier seal transaction it replaces
(a version chain: "this is the next version of the seal in that transaction").

Only the hash goes on chain. The memo is plain ASCII, far below the 512-byte memo field.
Parsing never raises: anything else is ``kind="foreign"`` and is ignored by verification.

The memo-to-text rule (ZIP 302: first byte >= 0xF5 is not text, trailing NULs dropped) is copied
from ashyq-qor core/memo.py (our earlier Zcash testnet project, see README "Existing work").
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

PREFIX = "MOR1"
SEP = "|"
MEMO_MAX_BYTES = 512
SUPERSEDE = "SUPERSEDE"
REVOKE = "REVOKE"
_REASON = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_BATCH = re.compile(r"^B([1-9][0-9]{0,6})$")
_PREV = re.compile(r"^R([0-9a-f]{64})$")

Kind = Literal["file", "salted", "batch", "supersede", "revoke", "foreign"]


class MemoError(ValueError):
    pass


@dataclass(frozen=True)
class Seal:
    kind: Kind
    digest: str = ""  # file/salted/batch: the committed hash; supersede: the new hash
    old: str = ""  # supersede only
    leaves: int = 0  # batch only
    prev: str = ""  # file/salted/batch: txid of the earlier seal this one replaces ("" = none named)
    reason: str = ""  # revoke only: optional short code such as "issued-in-error"
    raw: str = ""


def _hex(d: str) -> str:
    d = str(d).strip().lower()
    if not _HEX64.match(d):
        raise MemoError("a commitment must be 64 lower-case hex characters (sha256)")
    return d


def _prev_field(prev: str | None) -> tuple[str, ...]:
    if not prev:
        return ()
    return ("R" + _hex(prev),)


def seal_memo(digest: str, salted: bool = False, prev: str | None = None) -> str:
    parts = (PREFIX, _hex(digest)) + (("S",) if salted else ()) + _prev_field(prev)
    return SEP.join(parts)


def batch_memo(root: str, leaves: int, prev: str | None = None) -> str:
    if isinstance(leaves, bool) or not isinstance(leaves, int) or not 1 <= leaves <= 9_999_999:
        raise MemoError("batch size must be 1..9999999")
    return SEP.join((PREFIX, _hex(root), f"B{leaves}") + _prev_field(prev))


def supersede_memo(old: str, new: str) -> str:
    old, new = _hex(old), _hex(new)
    if old == new:
        raise MemoError("a commitment cannot supersede itself")
    return SEP.join((PREFIX, SUPERSEDE, old, new))


def revoke_memo(digest: str, reason: str | None = None) -> str:
    """The sealer withdraws ``digest``. The old seal stays on chain (it still proves the file existed), but a
    verifier sees REVOKED. ``reason`` is a short public code (a-z, 0-9, '-'; at most 32), never personal data."""
    parts = (PREFIX, REVOKE, _hex(digest))
    if reason:
        if not _REASON.match(reason):
            raise MemoError("a revoke reason is a short code: a-z, 0-9 and '-', at most 32 characters")
        parts += (reason,)
    return SEP.join(parts)


def memo_to_text(memo: str | bytes | None) -> str:
    """Raw memo bytes (or text) to text; ZIP 302 non-text memos become ''."""
    if memo is None:
        return ""
    if isinstance(memo, (bytes, bytearray, memoryview)):
        b = bytes(memo)
        if not b or b[0] >= 0xF5:
            return ""
        return b.rstrip(b"\x00").decode("utf-8", errors="replace")
    return str(memo).rstrip("\x00")


def parse(memo: str | bytes | None) -> Seal:
    """Parse any memo. Never raises; strict byte-for-byte format (no case folding, no spaces)."""
    raw = memo_to_text(memo)
    text = raw.strip()
    foreign = Seal("foreign", raw=raw)
    if not text.isascii() or len(text.encode()) > MEMO_MAX_BYTES:
        return foreign
    f = text.split(SEP)
    if len(f) < 2 or f[0] != PREFIX:
        return foreign
    if f[1] == SUPERSEDE:
        if len(f) == 4 and _HEX64.match(f[2]) and _HEX64.match(f[3]) and f[2] != f[3]:
            return Seal("supersede", digest=f[3], old=f[2], raw=raw)
        return foreign
    if f[1] == REVOKE:
        if len(f) in (3, 4) and _HEX64.match(f[2]) and (len(f) == 3 or _REASON.match(f[3])):
            return Seal("revoke", digest=f[2], reason=f[3] if len(f) == 4 else "", raw=raw)
        return foreign
    if not _HEX64.match(f[1]):
        return foreign
    prev = ""
    if len(f) >= 3:
        pm = _PREV.match(f[-1])
        if pm:
            prev = pm.group(1)
            f = f[:-1]
    if len(f) == 2:
        return Seal("file", digest=f[1], prev=prev, raw=raw)
    if len(f) == 3:
        if f[2] == "S":
            return Seal("salted", digest=f[1], prev=prev, raw=raw)
        m = _BATCH.match(f[2])
        if m:
            return Seal("batch", digest=f[1], leaves=int(m.group(1)), prev=prev, raw=raw)
    return foreign
