"""One transaction, one sealed batch, and every recipient's own inclusion proof delivered to their wallet.

``mor batch`` seals the Merkle root of N files with one memo and leaves the proofs to be handed out by hand.
``mor batch-send`` puts all of it in ONE shielded transaction with N+1 outputs:

* output to the sealer's own address, memo ``MOR1|<root>|B<n>``: the batch seal, exactly as ``mor batch``;
* one output to each recipient's unified address, memo ``MOR1P|...`` below: that recipient's inclusion proof.

Each recipient output is encrypted to its recipient, so a graduate's wallet decrypts the graduate's proof and
nothing of the others'. The proof arrives in the very transaction that seals the root, so "is this root sealed?"
and "when did I get my proof?" are the same txid.

Proof memo (ASCII, at most 512 bytes, ZIP 302 text):

    MOR1P|<root hex>|<index>|<size>|<path>        full form: the RFC 9162 path, each 32-byte sibling as
                                                  43 base64url characters (no padding), concatenated
    MOR1P|<root hex>|<index>|<size>|H<sha256 hex> compact form, used when the full path does not fit:
                                                  sha256 of the path's sibling bytes, concatenated; the path
                                                  itself comes in the recipient's .mor-proof.json

The full form fits up to 10 path hashes (at most 511 bytes), a batch of up to 1024 files; leaves of larger
batches whose path is longer get the compact form. The
txid of the root is not in the memo: it is the txid of the transaction the memo arrived in (a memo cannot name
its own transaction).

What the memo does NOT carry: the file, its name, its salt or its commitment. The recipient hashes the file
they were given (with its salt, if the batch is salted) and the memo's path must lead from that hash to the
root. Why no salt: the sealer's published viewing key (UFVK) also decrypts the outputs the sealer sent, so
anything in a proof memo is visible to every holder of that key; sibling hashes of salted commitments say
nothing, a salt would.

Why a proof memo alone is not enough: anyone can send any memo to a published address. The root counts only
if the SEALER's own output in that transaction carries ``MOR1|<root>|B<n>`` (the published seal list, made
from the sealer's UFVK, or ``mor verify`` with that key). ``mor verify FILE --inbox --seals LIST`` checks both.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import hashing, memo

PREFIX = "MOR1P"
SEP = "|"
HASH_B64 = 43  # 32 bytes in base64url without padding
EACH_ZAT = 1_000  # value of each recipient output (0.00001 ZEC); recipients keep it
MARGINAL_FEE = 5_000  # ZIP 317 marginal fee per logical action
GRACE_ACTIONS = 2
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_UNIFIED = re.compile(r"^(u|utest)1[02-9ac-hj-np-z]{20,}$")
_MOCK = re.compile(r"^uviewmock1[0-9a-f]{48}$")


class ProofMemoError(ValueError):
    pass


def _b64(h: str) -> str:
    return base64.urlsafe_b64encode(bytes.fromhex(h)).rstrip(b"=").decode("ascii")


def _unb64(s: str) -> str:
    return base64.urlsafe_b64decode(s + "=").hex()


def path_digest(path: list[str]) -> str:
    """sha256 over the path's sibling hashes (raw 32 bytes each, in order): what the compact form pins."""
    return hashlib.sha256(b"".join(bytes.fromhex(p) for p in path)).hexdigest()


def proof_memo(root: str, index: int, size: int, path: list[str], compact: bool = False) -> str:
    """The proof memo of one leaf: the full form if it fits in 512 bytes (or ``compact`` is asked), else compact."""
    if not _HEX64.match(root) or not 0 <= index < size or size > 9_999_999:
        raise ProofMemoError("bad root, index or size")
    head = SEP.join((PREFIX, root, str(index), str(size)))
    if not compact:
        text = head + SEP + "".join(_b64(p) for p in path)
        if len(text.encode()) <= memo.MEMO_MAX_BYTES:
            return text
    return head + SEP + "H" + path_digest(path)


@dataclass(frozen=True)
class ProofMemo:
    root: str
    index: int
    size: int
    path: list[str] | None  # full form
    path_sha256: str | None  # compact form

    def to_dict(self) -> dict[str, Any]:
        return {"root": self.root, "index": self.index, "size": self.size, "path": self.path,
                "path_sha256": self.path_sha256}


def parse_proof_memo(text: str | bytes | None) -> ProofMemo | None:
    """A ``MOR1P`` memo, or None. Never raises."""
    t = memo.memo_to_text(text).strip()
    if not t.isascii() or len(t.encode()) > memo.MEMO_MAX_BYTES:
        return None
    f = t.split(SEP)
    if len(f) != 5 or f[0] != PREFIX or not _HEX64.match(f[1]):
        return None
    if not re.fullmatch(r"0|[1-9][0-9]{0,6}", f[2]) or not re.fullmatch(r"[1-9][0-9]{0,6}", f[3]):
        return None
    index, size = int(f[2]), int(f[3])
    if index >= size:
        return None
    # compact is "H" + 64 hex (65 chars); a full path is a multiple of 43 chars and may itself start with "H"
    if len(f[4]) == 1 + 64 and f[4].startswith("H"):
        return ProofMemo(f[1], index, size, None, f[4][1:]) if _HEX64.match(f[4][1:]) else None
    if len(f[4]) % HASH_B64 or not re.fullmatch(r"[A-Za-z0-9_-]*", f[4]):
        return None
    try:
        path = [_unb64(f[4][i:i + HASH_B64]) for i in range(0, len(f[4]), HASH_B64)]
    except ValueError:
        return None
    if any(len(p) != 64 for p in path):
        return None
    return ProofMemo(f[1], index, size, path, None)


def check_memo(commitment: str, pm: ProofMemo, proof: dict[str, Any] | None = None) -> str | None:
    """Root the memo proves for this commitment, or None. The compact form needs the recipient's proof file
    (its path must hash to the memo's ``H`` value, and index and size must agree)."""
    path = pm.path
    if path is None:
        if not proof:
            return None
        path = list(proof.get("path") or [])
        try:
            if path_digest(path) != pm.path_sha256:
                return None
        except ValueError:
            return None
        if int(proof.get("index", -1)) != pm.index or int(proof.get("size", -1)) != pm.size:
            return None
    try:
        root = hashing.root_from_path(commitment, pm.index, pm.size, path)
    except ValueError:
        return None
    return root if root == pm.root else None


# --- the sender's side ------------------------------------------------------------------


def load_recipients(path: str | Path, names: list[str], mock: bool = False) -> dict[str, str]:
    """recipients.json -> {file name: unified address}, one distinct address for every file of the batch.

    Accepted: ``{"diploma-1.txt": "utest1...", ...}`` or ``{"recipients": [{"file": ..., "address": ...}]}``."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(doc, dict) and isinstance(doc.get("recipients"), list):
        pairs = [(str(r.get("file")), str(r.get("address", "")).strip()) for r in doc["recipients"]]
    elif isinstance(doc, dict):
        pairs = [(str(k), str(v).strip()) for k, v in doc.items() if not k.startswith("_")]
    else:
        raise ValueError(f"{path}: expected an object of file name -> unified address")
    out: dict[str, str] = {}
    for name, addr in pairs:
        if name in out:
            raise ValueError(f"{path}: {name} is listed twice")
        if not (_UNIFIED.match(addr) or (mock and _MOCK.match(addr))):
            raise ValueError(f"{path}: {name}: not a unified address (u1... / utest1...); a transparent address "
                             "cannot carry a memo")
        out[name] = addr
    missing, extra = sorted(set(names) - set(out)), sorted(set(out) - set(names))
    if missing or extra:
        raise ValueError(f"{path}: every file needs exactly one recipient; missing {missing or '-'}, "
                         f"not in the batch {extra or '-'}")
    if len(set(out.values())) != len(out):
        raise ValueError(f"{path}: two files go to the same address; each recipient needs their own")
    return out


def outputs(manifest: dict[str, Any], recipients: dict[str, str], each_zat: int = EACH_ZAT,
            compact: bool = False) -> list[dict[str, Any]]:
    """One output per batch file: its recipient's address, its proof memo, its value."""
    files = manifest["files"]
    commitments = [f["commitment"] for f in files]
    out = []
    for i, f in enumerate(files):
        path = hashing.merkle_path(commitments, i)
        text = proof_memo(manifest["root"], i, len(files), path, compact=compact)
        out.append({"file": f["name"], "address": recipients[f["name"]], "memo": text,
                    "form": "compact" if parse_proof_memo(text).path is None else "full",
                    "memo_bytes": len(text.encode()), "amount_zat": each_zat})
    return out


def zip317_fee(n_recipients: int) -> int:
    """ZIP 317 conventional fee of the batch-send: Orchard logical actions = max(spends, outputs); the outputs
    are the N recipients, the sealer's own root output and the change. Assumes a single input note (more notes
    than outputs would cost 5000 zat each)."""
    return MARGINAL_FEE * max(GRACE_ACTIONS, n_recipients + 2)


# --- the recipient's side ---------------------------------------------------------------


def anchor(seals: dict[str, Any], txid: str, root: str, size: int) -> dict[str, Any] | None:
    """The sealer's batch seal of this root in the transaction the proof arrived in, from a published seal list
    (mor-seals/1, exported with the sealer's viewing key: outgoing memos only)."""
    for s in seals.get("seals", []):
        if s.get("txid") == txid and s.get("kind") == "batch" and s.get("digest") == root \
                and int(s.get("leaves") or 0) == size:
            return s
    return None
