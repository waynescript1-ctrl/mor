"""Verification: does a commitment (or a batch proof) appear among the sealer's outgoing memos?

What a positive answer proves, and what it does not:

* the exact bytes (plus salt, if any) existed NO LATER THAN the time of the block that mined the seal;
* the file is unchanged since then (any changed byte gives a different sha256);
* the seal was written by whoever holds the spending key behind the given viewing key.

It does NOT prove that the content is true, who wrote it, or who owns it: someone can seal a file they
copied. It also does not prove the file did not exist earlier.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from . import hashing, memo
from .chain import ChainMemo

_VK = re.compile(r"^(uview|uviewtest|uviewregtest|uviewmock)1[0-9a-z]{20,}$")


def read_viewing_key(path: str | Path) -> str:
    """A UFVK from a file. Spending keys and seeds are refused (they must never be handed to a verifier)."""
    return parse_viewing_key(Path(path).read_text(encoding="utf-8"))


def parse_viewing_key(text: str) -> str:
    """A UFVK from pasted text (same refusals as read_viewing_key)."""
    text = text.strip()
    key = text.split()[0] if text else ""
    if not _VK.match(key):
        if re.search(r"\b(secret-extended-key|uskey|zxview)|(?:\b[a-z]{3,8}\s+){11,}", text):
            raise ValueError("this file looks like a spending key or seed phrase: give only the viewing key (UFVK)")
        raise ValueError("not a unified full viewing key (expected uview1... / uviewtest1...)")
    return key


def key_fingerprint(key: str) -> str:
    """Short public name of a viewing key: the first 16 hex of its sha256. The key itself is never printed."""
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def key_network(key: str) -> str:
    hrp = key.split("1", 1)[0]
    return {"uview": "main", "uviewtest": "test", "uviewregtest": "regtest", "uviewmock": "mock"}[hrp]


@dataclass
class SealHit:
    txid: str
    height: int | None
    time: str | None
    confirmations: int
    kind: str
    memo: str


@dataclass
class Result:
    commitment: str
    found: bool = False
    first: SealHit | None = None  # earliest mined seal (the "existed no later than" evidence)
    hits: list[SealHit] = field(default_factory=list)
    pending: list[SealHit] = field(default_factory=list)
    superseded_by: list[SealHit] = field(default_factory=list)  # SUPERSEDE memos naming this as old
    replaces: list[SealHit] = field(default_factory=list)  # SUPERSEDE memos naming this as new
    revoked_by: list[SealHit] = field(default_factory=list)  # mined REVOKE memos naming this, at or after the seal
    revoke_pending: list[SealHit] = field(default_factory=list)  # REVOKE memos naming this, not mined yet
    batch: dict[str, Any] | None = None
    version: dict[str, Any] | None = None  # see versions(): number, replaces, replaced_by, superseded

    def to_dict(self) -> dict[str, Any]:
        from dataclasses import asdict
        return asdict(self)


def _hit(m: ChainMemo, s: memo.Seal) -> SealHit:
    return SealHit(m.txid, m.height, m.time, m.confirmations, s.kind, m.memo)


def _order(h: SealHit) -> tuple[int, str]:
    return (h.height if h.height is not None else 1 << 62, h.txid)


def find(commitment: str, memos: Iterable[ChainMemo], *, batch_root: str | None = None,
         batch_size: int | None = None) -> Result:
    """Look up a file commitment, or (with ``batch_root``) a Merkle root of the given size."""
    target = batch_root or commitment
    memos = list(memos)
    r = Result(commitment=commitment)
    for m in memos:
        s = memo.parse(m.memo)
        h = _hit(m, s)
        if batch_root:
            if s.kind == "batch" and s.digest == batch_root and s.leaves == batch_size:
                (r.hits if m.height is not None else r.pending).append(h)
        elif s.kind in ("file", "salted") and s.digest == target:
            (r.hits if m.height is not None else r.pending).append(h)
        if s.kind == "supersede":
            if s.old == target:
                r.superseded_by.append(h)
            elif s.digest == target:
                # the supersede memo itself puts the new hash on chain
                r.replaces.append(h)
                (r.hits if m.height is not None else r.pending).append(h)
        if s.kind == "revoke" and s.digest in (commitment, target):
            (r.revoked_by if m.height is not None else r.revoke_pending).append(h)
    for lst in (r.hits, r.pending, r.superseded_by, r.replaces, r.revoked_by, r.revoke_pending):
        lst.sort(key=_order)
    r.found = bool(r.hits)
    r.first = r.hits[0] if r.hits else None
    # a revocation mined before the first seal names a hash that was not sealed yet: it does not count
    r.revoked_by = [h for h in r.revoked_by if r.first and h.height >= r.first.height]
    if r.first:
        r.version = versions(r.first, target, memos)
    return r


def _link(m: ChainMemo, s: memo.Seal) -> dict[str, Any]:
    return {"txid": m.txid, "height": m.height, "time": m.time, "digest": s.digest, "kind": s.kind}


def versions(first: SealHit, target: str, memos: list[ChainMemo]) -> dict[str, Any]:
    """Where this seal stands in a version chain, from the sealer's own memos only (offline, no network).

    A seal names its predecessor by transaction (``|R<txid>``), or the sealer wrote a SUPERSEDE memo
    old -> new. The number is 1 + the number of predecessors the chain declares; a predecessor whose
    transaction is not among the sealer's memos is counted but listed as unknown. A superseded version
    keeps its own proof: it still "existed no later than block H"; it is only marked as replaced once a
    mined newer seal naming it is known.
    """
    parsed = [(m, memo.parse(m.memo)) for m in memos]
    # One transaction can carry several memos (batch-send: the root for the sealer plus one MOR1P proof memo per
    # recipient). Only a seal memo can name a predecessor, so a non-seal memo of the same txid must not hide it.
    by_txid: dict[str, tuple[ChainMemo, memo.Seal]] = {}
    for m, s in parsed:
        if s.kind != "foreign":
            by_txid.setdefault(m.txid, (m, s))
    start = next(((m, s) for m, s in parsed if m.txid == first.txid and s.kind != "foreign" and s.digest == target),
                 None)
    if start:
        by_txid[first.txid] = start

    def earliest_by_digest(d: str):
        c = [(m, s) for m, s in parsed if s.kind in ("file", "salted", "batch", "supersede") and s.digest == d
             and m.height is not None]
        return min(c, key=lambda x: _order(_hit(x[0], x[1]))) if c else None

    number, back, unknown = 1, [], False
    cur_tx, cur_digest, seen = first.txid, target, {first.txid}
    while True:
        m, s = by_txid[cur_tx]
        nxt = None
        if s.kind != "supersede" and s.prev:  # named by txid
            if s.prev in seen:
                break
            number += 1
            if s.prev not in by_txid:
                back.append({"txid": s.prev, "height": None, "time": None, "digest": None, "kind": "unknown"})
                unknown = True
                break
            nxt = by_txid[s.prev]
        else:
            old = s.old if s.kind == "supersede" else ""
            if not old:  # a plain seal: is it the NEW side of a supersede memo?
                sup = [ss for mm, ss in parsed if ss.kind == "supersede" and ss.digest == cur_digest]
                old = sup[0].old if sup else ""
            if not old:
                break
            number += 1
            nxt = earliest_by_digest(old)
            if nxt is None or nxt[0].txid in seen:
                back.append({"txid": None, "height": None, "time": None, "digest": old, "kind": "unknown"})
                unknown = True
                break
        back.append(_link(*nxt))
        seen.add(nxt[0].txid)
        cur_tx, cur_digest = nxt[0].txid, nxt[1].digest
    forward = []
    for m, s in parsed:
        if m.txid == first.txid:
            continue
        if s.prev == first.txid or (s.kind == "supersede" and s.old == target):
            forward.append(_link(m, s))
    forward.sort(key=lambda d: (d["height"] is None, d["height"] or 0, d["txid"]))
    return {"number": number, "predecessor_unknown": unknown, "replaces": back, "replaced_by": forward,
            "superseded": any(f["height"] is not None for f in forward)}


def check_proof(proof: dict[str, Any], commitment: str) -> str | None:
    """Recompute the batch root from a proof; None if the proof does not fit this commitment."""
    if proof.get("commitment") != commitment:
        return None
    try:
        root = hashing.root_from_path(commitment, int(proof["index"]), int(proof["size"]), list(proof["path"]))
    except (KeyError, ValueError, TypeError):
        return None
    if not root or root != proof.get("root"):
        return None
    if proof.get("memo") is not None:
        # the memo is what the chain holds: its root and leaf count must be the proof's (a wrong size can
        # still rebuild the same root for some leaves, so the size is bound here too)
        m = memo.parse(proof["memo"])
        if m.kind != "batch" or m.digest != root or m.leaves != int(proof["size"]):
            return None
    return root


NOTE = "Note: a seal proves existence and integrity at a time, not truth, authorship or ownership."


def describe(r: Result, fin: Any = None) -> list[str]:
    """Human-readable verdict. ``fin`` (mor/finality.py) turns a mined but not yet final, or reorged, seal
    into PENDING or REORGED instead of SEALED."""
    lines: list[str] = []
    if fin is not None and fin.state == "reorged":
        return [f"REORGED  commitment {r.commitment}", f"        {fin.detail}",
                "        the seal is not where it was recorded: reseal (python -m mor seal / batch) and hand out"
                " the new receipt or proof", NOTE]
    if fin is not None and fin.state == "pending" and r.first:
        f = r.first
        return [f"PENDING commitment {r.commitment} is in tx {f.txid}", f"        {fin.detail}",
                f"        check again later: it counts as SEALED after {fin.needed} confirmations"
                " (--min-conf changes this)", NOTE]
    if r.first:
        f = r.first
        lines.append(f"SEALED  commitment {r.commitment}")
        if r.batch:
            lines.append(f"        in batch root {r.batch['root']} (leaf {r.batch['index'] + 1} of {r.batch['size']})")
        lines.append(f"        existed no later than block {f.height} ({f.time} UTC), tx {f.txid}")
        lines.append(f"        {f.confirmations} confirmation(s); file is byte-for-byte unchanged since then")
        if len(r.hits) > 1:
            lines.append(f"        sealed {len(r.hits)} times; the earliest one counts")
    elif r.pending:
        lines.append(f"PENDING commitment {r.commitment} is in tx {r.pending[0].txid}, not mined yet")
    else:
        lines.append(f"NOT FOUND  commitment {r.commitment}")
        lines.append("        no seal by this viewing key matches: the file changed, the salt is wrong,"
                     " or it was never sealed by this key")
    v = r.version
    if v and r.first:
        lines.append(f"VERSION {v['number']}  this document is version {v['number']} of its seal chain"
                     + ("; the chain names an earlier seal that is not in this wallet's history" if v["predecessor_unknown"] else ""))
        for p in v["replaces"]:
            ref = p["txid"] or p["digest"]
            at = f" (block {p['height']})" if p["height"] is not None else ""
            lines.append(f"        replaces {ref}{at}")
        for n in v["replaced_by"]:
            at = f"block {n['height']}" if n["height"] is not None else "not mined yet"
            lines.append(f"        replaced by tx {n['txid']} ({at})")
        if v["superseded"]:
            lines.append(f"        STATUS: SUPERSEDED. This version is still genuine: it existed no later than block"
                         f" {r.first.height}; a newer seal exists")
    for s in r.superseded_by:
        new = memo.parse(s.memo).digest
        lines.append(f"SUPERSEDED by {new} at block {s.height} ({s.time} UTC), tx {s.txid}")
    for s in r.replaces:
        old = memo.parse(s.memo).old
        lines.append(f"REPLACES {old} (supersede at block {s.height})")
    if r.revoked_by and r.first:
        s = r.revoked_by[0]
        why = memo.parse(s.memo).reason
        lines.append(f"REVOKED by the sealer at block {s.height} ({s.time} UTC), tx {s.txid}"
                     + (f", reason: {why}" if why else ""))
        lines.append(f"        the file is still the one sealed at block {r.first.height}, but its issuer has withdrawn"
                     " it: do not accept it as valid")
    elif r.revoke_pending and r.first:
        lines.append(f"REVOCATION PENDING  tx {r.revoke_pending[0].txid} withdraws this seal, not mined yet")
    lines.append(NOTE)
    return lines


def sealer_report(r: Result, key: str, claimed_txid: str | None = None, org: str | None = None) -> tuple[bool, list[str]]:
    """The "who sealed it" answer for a result found with the organisation's published viewing key.

    Returns (confirmed, lines). Confirmed means: the seal is in that wallet's history as a transaction the
    wallet SPENT in (the authorship rule in chain.py), and, when the receipt or proof names a transaction,
    that transaction is one of the matching seals. Nothing here needs, reads or prints a spending key.
    """
    who = f"the wallet with viewing-key fingerprint {key_fingerprint(key)}" + (f" (published by {org})" if org else "")
    lines: list[str] = []
    ok = r.found
    if not r.found:
        lines.append(f"NOT CONFIRMED  no seal of this document is in the history of {who}")
        return False, lines
    txids = {h.txid for h in r.hits + r.pending}
    if claimed_txid:
        if claimed_txid in txids:
            lines.append(f"TRANSACTION MATCHES  the transaction named in the receipt/proof ({claimed_txid}) is in that wallet's history")
        else:
            ok = False
            lines.append(f"TRANSACTION DIFFERS  the receipt/proof names {claimed_txid}, which is not a seal of this "
                         "document in that wallet's history")
    if ok:
        lines.insert(0, f"SEALED BY {who}")
        lines.append(f"        earliest seal: tx {r.first.txid}, block {r.first.height} ({r.first.time} UTC)")
    return ok, lines


TRUST_NOTE = [
    "What this shows: the seal is in the history of the wallet behind that viewing key, as a transaction the wallet",
    "spent in, so only the holder of its spending key could have made it. No spending key was needed or read.",
    "What it does not show: that the key really belongs to the organization (that rests on where you got the key:",
    "its own website over HTTPS, not a copy someone sent you); that a named person approved the seal; that the key",
    "holder has not shared or lost control of the wallet; or anything about the content. Anyone holding a viewing key",
    "can also see that wallet's whole history, so an organization should publish the key of a wallet used only for seals.",
]
