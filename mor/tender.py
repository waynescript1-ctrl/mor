"""``python -m mor tender DIR``: which sealed entries made a deadline block, checked with no wallet.

A call (a tender, a contest, a grant round) publishes a deadline as a block height. Each participant seals
their entry before it (``mor seal entry --salt``: only a salted hash goes on chain, in an encrypted memo)
and later hands in the file with its receipt (``entry.mor.json``: salt, commitment, txid). The organizer
puts the files and receipts in one folder next to ``call.json`` and runs one command. For each entry:

1. the file is the one the receipt committed to (``sha256(salt || file)`` = the receipt's commitment, and
   the receipt's memo is the seal memo of that commitment): a changed file fails here, offline;
2. a public explorer says where the receipt's transaction is mined (read-only: no wallet, no key, no node),
   and that block lists it;
3. ON TIME if that block is at or below the deadline height and the seal is final (``--min-conf``
   confirmations), LATE if it is above it, PENDING if on time but not final yet.

Two entries that name the same transaction, or the same commitment, both fail: one seal cannot be two
entries. A height is exact; a block time is set by miners, so the deadline is a height.

What the explorer cannot show: the memo is encrypted, so it cannot tell that the transaction carries this
commitment. Step 2 shows the transaction exists at that block; that it holds this entry rests on the
receipt until checked with the participant's viewing key (``mor verify FILE --salt S --ufvk-file KEY
--chain zecd --deadline-height H``) or a zreceipt of the output (``mor verify FILE --zreceipt D``).
Without one of those, a participant could hand in a receipt naming an older transaction of their own.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import explorer, hashing, memo

RECEIPT_SUFFIX = ".mor.json"


@dataclass
class Entry:
    name: str
    verdict: str                     # ON TIME, LATE, PENDING, FAIL, ERROR
    detail: str
    txid: str | None = None
    commitment: str | None = None
    height: int | None = None
    confirmations: int | None = None


@dataclass
class Call:
    title: str
    deadline_height: int
    network: str = "test"
    extra: dict[str, Any] = field(default_factory=dict)


def load_call(folder: Path, deadline_height: int | None = None) -> Call:
    f = folder / "call.json"
    doc = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    h = deadline_height if deadline_height is not None else doc.get("deadline_height")
    if h is None:
        raise ValueError(f"{folder}: no call.json with deadline_height; pass --deadline-height H")
    if not isinstance(h, int) or h <= 0:
        raise ValueError("the deadline height must be a positive block height")
    if doc.get("network", "test") != "test":
        raise ValueError("only Zcash testnet calls are supported")
    return Call(str(doc.get("title") or folder.name), int(h), "test", doc)


def receipts(folder: Path) -> list[Path]:
    return sorted(p for p in folder.glob(f"*{RECEIPT_SUFFIX}") if p.is_file())


def check_file(receipt_path: Path) -> tuple[dict[str, Any] | None, str | None]:
    """(receipt, None) if the file is the one the receipt committed to, else (receipt or None, reason)."""
    try:
        r = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None, f"unreadable receipt: {e}"
    if r.get("format") != "mor-receipt/1" or not explorer.HEX64.match(str(r.get("txid", ""))):
        return r, "not a mor seal receipt with a transaction id"
    if r.get("network", "test") != "test":
        return r, "the receipt is not for Zcash testnet"
    name = str(r.get("file") or "")
    doc = receipt_path.parent / name
    if not name or Path(name).name != name or not doc.is_file():
        return r, f"the entry file {name!r} named by the receipt is missing"
    try:
        c = hashing.commit_file(doc, r.get("salt") or None)
    except ValueError as e:
        return r, f"bad salt in the receipt: {e}"
    if c != r.get("commitment"):
        return r, "the file is not the one sealed (its hash differs from the receipt's commitment)"
    m = memo.parse(str(r.get("memo") or ""))
    if m.kind not in ("file", "salted") or m.digest != c or (m.kind == "salted") != bool(r.get("salt")):
        return r, "the receipt's memo is not a seal of this commitment"
    return r, None


def verdict(height: int, confirmations: int | None, deadline: int, min_conf: int) -> tuple[str, str]:
    if height > deadline:
        return "LATE", f"block {height} is {height - deadline} after the deadline block {deadline}"
    conf = int(confirmations or 0)
    if conf < min_conf:
        return "PENDING", f"block {height} is before the deadline, but only {conf} of {min_conf} confirmations"
    margin = deadline - height
    return "ON TIME", (f"block {height}, " + ("the deadline block itself" if margin == 0
                                             else f"{margin} before the deadline block {deadline}"))


def evaluate(folder: Path, deadline: int, fetch: explorer.Fetch, min_conf: int = 10) -> list[Entry]:
    out: list[Entry] = []
    seen_tx: dict[str, str] = {}
    seen_c: dict[str, str] = {}
    for rp in receipts(folder):
        r, problem = check_file(rp)
        name = str((r or {}).get("file") or rp.name[:-len(RECEIPT_SUFFIX)])
        e = Entry(name, "FAIL", problem or "", (r or {}).get("txid"), (r or {}).get("commitment"))
        out.append(e)
        if problem:
            continue
        if e.txid in seen_tx or e.commitment in seen_c:
            other = seen_tx.get(e.txid) or seen_c.get(e.commitment)
            e.detail = f"the same seal as {other}: one transaction or commitment cannot be two entries"
            for o in out:
                if o.name == other and o.verdict != "FAIL":
                    o.verdict, o.detail = "FAIL", f"the same seal as {name}: one transaction or commitment cannot be two entries"
            continue
        seen_tx[e.txid], seen_c[e.commitment] = name, name
        state, height, err = explorer.locate(e.txid, fetch)
        if state == "error":
            e.verdict, e.detail = "ERROR", f"could not ask the explorer: {err}"
            continue
        if state == "unknown":
            e.detail = "the explorer does not know this transaction"
            continue
        if state == "unmined":
            e.verdict, e.detail = "PENDING", "the transaction is not mined yet"
            continue
        res = explorer.check(e.txid, height, "test", fetch)
        e.height, e.confirmations = height, res.confirmations
        if res.status == "error":
            e.verdict, e.detail = "ERROR", f"could not ask the explorer: {res.error}"
            continue
        if not res.ok:
            e.detail = explorer.why(res)
            continue
        e.verdict, e.detail = verdict(height, res.confirmations, deadline, min_conf)
    return out


def report(call: Call, entries: list[Entry]) -> list[str]:
    head = f"{'#':>3}  {'entry':<24} {'transaction':<15} {'block':>8} {'conf':>5}  {'verdict':<8} detail"
    lines = [f"call: {call.title}", f"deadline: block {call.deadline_height} (sealed in that block or earlier counts)",
             f"explorer: {explorer.EXPLORER_API['test']} (Zcash testnet); read-only: no wallet, no key, no node",
             head, "-" * len(head)]
    for n, e in enumerate(entries, 1):
        tx = f"{e.txid[:8]}…{e.txid[-4:]}" if e.txid and len(e.txid) == 64 else "-"
        lines.append(f"{n:>3}  {e.name[:24]:<24} {tx:<15} {e.height or '-':>8} "
                     f"{'' if e.confirmations is None else e.confirmations:>5}  {e.verdict:<8} {e.detail}")
    counts = {v: sum(e.verdict == v for e in entries) for v in ("ON TIME", "LATE", "PENDING", "FAIL", "ERROR")}
    lines.append(f"{len(entries)} entries: " + ", ".join(f"{k} {v}" for k, v in counts.items() if v or k in
                                                         ("ON TIME", "LATE")))
    lines.append("The explorer shows each transaction and its block, not its encrypted memo: that the transaction"
                 " holds the entry\nrests on the receipt until checked with the participant's viewing key"
                 " (mor verify ... --ufvk-file KEY --deadline-height H)\nor a zreceipt of the output."
                 " The explorer sees your IP address and the transaction ids asked about.")
    return lines


def run(folder: str, deadline_height: int | None = None, min_conf: int = 10,
        fetch: explorer.Fetch | None = None) -> int:
    d = Path(folder)
    call = load_call(d, deadline_height)
    entries = evaluate(d, call.deadline_height, fetch or explorer.http_fetch, min_conf)
    if not entries:
        print(f"{d}: no entry receipts (*{RECEIPT_SUFFIX})")
        return 2
    print("\n".join(report(call, entries)))
    if any(e.verdict == "ERROR" for e in entries):
        return 2
    return 1 if any(e.verdict in ("FAIL", "PENDING") for e in entries) else 0
