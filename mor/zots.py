"""``python -m mor verify-zots``: check a receipt made by zOpenTimestamps (``zots``) with Mör's own code.

Mör does not use zots and zots does not use Mör, but both put a SHA-256 fingerprint into the encrypted
memo of a shielded Zcash transaction. This reads the other format, so a ``.zots`` receipt can be checked
without installing zots:

* a plain zots proof (JSON): ``{"version": 1, "hash", "hash_algorithm": "sha256", "attestations": [...]}``;
* a ProofStamp batch receipt (JSON): ``{"proofstamp_batch": 1, "leaf_hash", "path": [{side, hash}], "zots": {...}}``.
  Its tree is RFC 6962 style (leaf = SHA-256(0x00 || file digest), node = SHA-256(0x01 || left || right)),
  the same hashing as Mör's own batches (mor/hashing.py); the path names the side of each sibling.

Three steps, each optional after the first:

1. offline: the file's SHA-256 equals the receipt's hash (or, for a batch, leads to the stamped root);
2. ``--explorer``: a public testnet explorer shows the transaction mined at the height the receipt records
   (the height is written by the stamping software, not proven by the transaction);
3. ``--ufvk-file KEY --chain zecd``: a watch-only zecd wallet made from the issuer's viewing key decrypts the
   transaction's memo and finds the zots memo for that hash: ``\\x00zOTS\\x00\\x00\\x01`` + 32 hash bytes,
   zero-padded to 512 bytes (zots-zcash/src/memo.rs).

The compact ``zots1...`` (CBOR) form is not read; save the JSON form instead.
Standard library only; nothing from zots or ProofStamp is run.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .hashing import _leaf, _node

ZOTS_MAGIC = bytes([0x00, 0x7A, 0x4F, 0x54, 0x53, 0x00, 0x00, 0x01])
HEX64 = re.compile(r"^[0-9a-f]{64}$")
MAX_PATH = 64


class ZotsError(ValueError):
    pass


@dataclass
class Attestation:
    network: str
    txid: str
    block_height: int | None
    block_time: int | None


@dataclass
class Receipt:
    kind: str                         # "zots" or "proofstamp-batch"
    stamped_hash: str                 # what the memo holds: the file hash, or the batch root
    file_hash: str                    # what the file must hash to
    path: list[tuple[str, str]] = field(default_factory=list)
    attestations: list[Attestation] = field(default_factory=list)


def _hex64(v: Any, what: str) -> str:
    if not isinstance(v, str) or not HEX64.match(v):
        raise ZotsError(f"{what} is not 64 lower-case hex characters")
    return v


def _zots_proof(d: Any) -> tuple[str, list[Attestation]]:
    if not isinstance(d, dict) or d.get("version") != 1:
        raise ZotsError("not a zots proof (version 1 JSON)")
    if d.get("hash_algorithm", "sha256") != "sha256":
        raise ZotsError(f"hash algorithm {d.get('hash_algorithm')!r} is not supported (only sha256)")
    h = _hex64(d.get("hash"), "hash")
    atts = []
    for a in d.get("attestations") or []:
        if not isinstance(a, dict):
            raise ZotsError("attestation is not an object")
        hgt, t = a.get("block_height"), a.get("block_time")
        atts.append(Attestation(str(a.get("network", "")), _hex64(a.get("txid"), "txid"),
                                int(hgt) if isinstance(hgt, int) else None, int(t) if isinstance(t, int) else None))
    return h, atts


def parse(text: str) -> Receipt:
    s = text.strip()
    if s.startswith("zots1"):
        raise ZotsError("compact zots1 (CBOR) receipts are not read; use the JSON receipt (zots decode)")
    try:
        d = json.loads(s)
    except ValueError as e:
        raise ZotsError(f"not JSON: {e}") from None
    if isinstance(d, dict) and d.get("proofstamp_batch") == 1:
        root, atts = _zots_proof(d.get("zots"))
        leaf = _hex64(d.get("leaf_hash"), "leaf_hash")
        steps = d.get("path")
        if not isinstance(steps, list) or len(steps) > MAX_PATH:
            raise ZotsError("path is not a list (or is too long)")
        path = []
        for st in steps:
            if not isinstance(st, dict) or st.get("side") not in ("left", "right"):
                raise ZotsError("path step needs side left|right")
            path.append((st["side"], _hex64(st.get("hash"), "path hash")))
        return Receipt("proofstamp-batch", root, leaf, path, atts)
    h, atts = _zots_proof(d)
    return Receipt("zots", h, h, [], atts)


def load(path: str | Path) -> Receipt:
    return parse(Path(path).read_text(encoding="utf-8"))


def root_from_sides(file_hash: str, path: list[tuple[str, str]]) -> str:
    """Leaf of the file digest, then up the path; each step names the side the sibling sits on."""
    node = _leaf(bytes.fromhex(file_hash))
    for side, sib in path:
        s = bytes.fromhex(sib)
        node = _node(s, node) if side == "left" else _node(node, s)
    return node.hex()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def memo_bytes(stamped_hash: str) -> bytes:
    """The 512-byte memo zots writes for this hash."""
    return (ZOTS_MAGIC + bytes.fromhex(stamped_hash)).ljust(512, b"\x00")


def memo_hash(memo: bytes) -> str | None:
    """The hash a zots memo carries, or None if it is not one."""
    if len(memo) < 40 or memo[:8] != ZOTS_MAGIC:
        return None
    return memo[8:40].hex()


def check_offline(r: Receipt, file: str | Path | None) -> tuple[bool, list[str]]:
    lines: list[str] = []
    ok = True
    if r.kind == "proofstamp-batch":
        got = root_from_sides(r.file_hash, r.path)
        good = got == r.stamped_hash
        ok &= good
        lines.append(f"  {'OK  ' if good else 'FAIL'}  batch path ({len(r.path)} steps) leads from the file's leaf "
                     f"to the stamped root {r.stamped_hash[:16]}...")
    if file is not None:
        fh = sha256_file(file)
        good = fh == r.file_hash
        ok &= good
        lines.append(f"  {'OK  ' if good else 'FAIL'}  SHA-256 of the file {fh[:16]}... "
                     f"{'matches' if good else 'differs from'} the receipt's {r.file_hash[:16]}..."
                     + ("" if good else "  -> MODIFIED (not the file that was stamped)"))
    else:
        lines.append("  ----  no --file given: only the receipt itself was checked")
    if not r.attestations:
        ok = False
        lines.append("  FAIL  the receipt names no transaction (pending stamp)")
    return ok, lines


def memos_in_entries(entries: list[dict[str, Any]], txid: str) -> tuple[list[str], bool]:
    """zots hashes found in memos of TXID as zecd z_listtransactions lists them, and whether the wallet spent in it."""
    found, authored = [], False
    for e in entries:
        if e.get("txid") != txid:
            continue
        authored |= e.get("category") == "send"
        raw = e.get("memo")
        try:
            h = memo_hash(bytes.fromhex(raw)) if isinstance(raw, str) else None
        except ValueError:
            h = None
        if h and h not in found:
            found.append(h)
    return found, authored


def run(receipt: str, file: str | None, explorer: bool, chain=None, min_conf: int = 10, fetch=None,
        light=None) -> int:
    try:
        r = load(receipt)
    except (OSError, ZotsError) as e:
        print(f"cannot read {receipt}: {e}")
        return 2
    print(f"receipt: {Path(receipt).name} ({r.kind}), stamped hash {r.stamped_hash[:16]}...")
    ok, lines = check_offline(r, file)
    print("\n".join(lines))
    worst = 0 if ok else 1
    if explorer and r.attestations:
        from . import explorer as ex
        for a in r.attestations:
            if a.network != "testnet":
                print(f"  ----  {a.network}: no explorer configured, skipped")
                continue
            res = ex.apply_finality(ex.check(a.txid, a.block_height or 0, "test", fetch or ex.http_fetch), min_conf)
            if res.status == "fail":
                st, got, _ = ex.locate(a.txid, fetch or ex.http_fetch)
                if st == "mined" and got is not None and got != a.block_height:
                    print(f"  NOTE  tx {a.txid[:16]}... is mined, but in block {got}, not {a.block_height} as the"
                          f" receipt records (zots writes the height itself; the transaction does not prove it)")
                    res = ex.apply_finality(ex.check(a.txid, got, "test", fetch or ex.http_fetch), min_conf)
            print(f"  {'OK  ' if res.ok else 'FAIL'}  explorer: tx {a.txid[:16]}... {res.status.upper()}")
            if not res.ok:
                worst = max(worst, 2 if res.status == "error" else 1)
    if chain is not None and r.attestations:
        if chain.can_spend():
            print("  FAIL  the zecd wallet can spend: use a watch-only wallet made from the issuer's viewing key")
            return 2
        entries = chain._entries()
        for a in r.attestations:
            found, authored = memos_in_entries(entries, a.txid)
            good = r.stamped_hash in found
            print(f"  {'OK  ' if good else 'FAIL'}  viewing key: memo of tx {a.txid[:16]}... "
                  + (f"holds the zots stamp of {r.stamped_hash[:16]}..." if good else
                     ("holds another hash" if found else "not readable with this key (other issuer, or not synced)"))
                  + ("" if not good else " (the wallet spent in it: written by the key holder)" if authored else
                     " (seen only as RECEIVED: anyone can send a memo to a published address, so this alone does"
                     " not show the key holder wrote it; Mör's own seals count only memos the key holder spent in)"))
            if not good:
                worst = max(worst, 1)
    if light is not None and r.attestations:
        for a in r.attestations:
            try:
                opened = light(a.txid)   # [(pool, index, how, memo bytes)] this key opens in that one transaction
            except Exception as e:  # noqa: BLE001 - reported as ERROR, never as a verdict
                print(f"  FAIL  viewing key (light): {e}")
                worst = 2
                continue
            hits = [o for o in opened if memo_hash(o[3]) == r.stamped_hash]
            if hits:
                pool, index, how = hits[0][:3]
                print(f"  OK    viewing key (light, no wallet): {pool} output {index} of tx {a.txid[:16]}... holds the"
                      f" zots stamp of {r.stamped_hash[:16]}..., opened on this machine as {how}; the note commitment"
                      " matches (who wrote it is not checked: anyone can send a memo to a published key)")
            else:
                print(f"  FAIL  viewing key (light): tx {a.txid[:16]}... "
                      + ("holds another hash" if any(memo_hash(o[3]) for o in opened) else
                         "has no output this key opens with a zots memo"))
                worst = max(worst, 1)
    verdict = {0: "VALID", 1: "NOT VALID", 2: "ERROR"}[worst]
    scope = ("receipt and file" if chain is None and light is None else
             "receipt, file and the memo read with the viewing key")
    print(f"{verdict} ({scope}{', explorer' if explorer else ''})")
    if chain is None and light is None:
        print("Without --ufvk-file/--chain zecd the memo itself is not read: that the transaction carries this hash"
              " rests on the receipt.")
    return worst
