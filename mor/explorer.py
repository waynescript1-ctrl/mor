"""``python -m mor check-explorer``: ask a public block explorer whether a seal's transaction is on the chain.

The same rules as ``chainCheck`` in web/mor.js (the page's "Check on the chain" button):

* the transaction id exists on Zcash testnet and is mined in the canonical chain;
* it is in the block whose height the proof or seal list states, and that block lists it.

What this proves: the transaction is real and sits at that height. What it cannot prove: what its memo says.
The memo is encrypted; only the sealer's viewing key reads it, so whether the transaction carries *this*
commitment still rests on the seal list or on ``mor verify --ufvk-file KEY --chain zecd``. It also trusts the
explorer's answer. The explorer sees your IP address and the transaction ids you ask about.

Standard library only. ``fetch`` is injectable, so the tests run without a network.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

EXPLORER_API = {"test": "https://api.testnet.cipherscan.app"}
HEX64 = re.compile(r"^[0-9a-f]{64}$")

# fetch(url) -> (http status, parsed JSON or None)
Fetch = Callable[[str], "tuple[int, object]"]


@dataclass
class ExplorerResult:
    ok: bool
    status: str                       # match, fail, error, unsupported, badInput
    steps: list[dict] = field(default_factory=list)
    explorer: str | None = None
    confirmations: int | None = None
    block_time: str | None = None
    error: str | None = None


def http_fetch(url: str, timeout: float = 20.0) -> tuple[int, object]:
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "mor-check"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    try:
        return status, json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return status, None


def check(txid: str, height: int, network: str = "test", fetch: Fetch = http_fetch) -> ExplorerResult:
    base = EXPLORER_API.get(network)
    if not base:
        return ExplorerResult(False, "unsupported")
    if not HEX64.match(str(txid)) or not isinstance(height, int) or height <= 0:
        return ExplorerResult(False, "badInput")
    out = ExplorerResult(False, "fail", explorer=base)
    steps = out.steps
    try:
        st, tx = fetch(f"{base}/api/tx/{txid}")
        if st == 404:
            steps.append({"id": "tx", "status": "fail"})
            return out
        if not (200 <= st < 300) or not isinstance(tx, dict) or tx.get("txid") != txid:
            raise OSError(f"explorer answered HTTP {st}")
        steps.append({"id": "tx", "status": "pass"})
        got = None if tx.get("blockHeight") is None else int(tx["blockHeight"])
        mined = got is not None and tx.get("status") != "pending" and tx.get("isCanonical") is not False
        steps.append({"id": "mined", "status": "pass" if mined else "fail", "confirmations": tx.get("confirmations")})
        if not mined:
            return out
        out.confirmations = tx.get("confirmations")
        if tx.get("blockTime"):
            out.block_time = datetime.fromtimestamp(int(tx["blockTime"]), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        steps.append({"id": "height", "status": "pass" if got == height else "fail", "got": got, "expected": height})
        if got != height:
            return out
        st, block = fetch(f"{base}/api/block/{height}")
        if not (200 <= st < 300) or not isinstance(block, dict):
            raise OSError(f"explorer answered HTTP {st} for the block")
        txs = block.get("transactions")
        listed = [x if isinstance(x, str) else (x or {}).get("txid") for x in txs] if isinstance(txs, list) else None
        complete = listed is not None and (block.get("transaction_count") is None
                                           or int(block["transaction_count"]) == len(listed))
        in_block = (txid in listed) if listed is not None else None
        hash_ok = block.get("hash") == tx.get("blockHash") and int(block.get("height", -1)) == height
        block_ok = hash_ok and (in_block is not False or not complete)
        steps.append({"id": "block", "status": "pass" if block_ok else "fail", "hash": block.get("hash"),
                      "listed": in_block})
        out.ok = block_ok
        out.status = "match" if block_ok else "fail"
        return out
    except (OSError, ValueError, TypeError) as e:
        return ExplorerResult(False, "error", steps, explorer=base, error=str(e))


def apply_finality(r: ExplorerResult, min_conf: int, recorded_hash: str | None = None) -> ExplorerResult:
    """A match counts only when final: the block still has the recorded hash, and enough confirmations.

    Kept apart from ``check`` (which web/mor.js mirrors step for step): REORGED when the block the explorer
    shows at the stated height is not the one recorded earlier, PENDING when it has fewer than ``min_conf``
    confirmations. See mor/finality.py.
    """
    if not r.ok and r.status != "fail":
        return r
    block = next((s for s in r.steps if s["id"] == "block"), None)
    if recorded_hash and block and block.get("hash") and block["hash"] != recorded_hash:
        r.ok, r.status = False, "reorged"
        r.steps.append({"id": "final", "status": "fail", "reason": "reorged", "hash": block["hash"],
                        "recorded": recorded_hash})
        return r
    if r.ok:
        conf = int(r.confirmations or 0)
        if conf < min_conf:
            r.ok, r.status = False, "pending"
        r.steps.append({"id": "final", "status": "pass" if r.ok else "fail", "reason": "confirmations",
                        "confirmations": conf, "needed": min_conf})
    return r


def final_text(s: dict) -> str:
    if s.get("reason") == "reorged":
        return (f"the block at that height is now {s['hash'][:12]}..., not {s['recorded'][:12]}... as recorded:"
                " a reorg replaced it, reseal")
    if s["status"] == "pass":
        return f"{s['confirmations']} confirmations: final (needs {s['needed']})"
    return f"only {s['confirmations']} of {s['needed']} confirmations: not final yet, check again later"


TEXT = {
    "tx": ("the transaction exists on Zcash testnet", "the explorer does not know this transaction"),
    "mined": ("it is mined in the canonical chain", "it is not mined (or not in the canonical chain)"),
    "height": ("it is in block {expected}, the height the seal list or proof states",
               "it is in block {got}, not {expected} as stated"),
    "block": ("block {hash12}... lists it", "the block does not match the transaction"),
}


def describe(r: ExplorerResult) -> list[str]:
    lines = []
    for s in r.steps:
        if s["id"] == "final":
            lines.append(("  OK    " if s["status"] == "pass" else "  FAIL  ") + final_text(s))
            continue
        ok_text, bad_text = TEXT[s["id"]]
        text = ok_text if s["status"] == "pass" else bad_text
        lines.append(("  OK    " if s["status"] == "pass" else "  FAIL  ")
                     + text.format(expected=s.get("expected"), got=s.get("got"), hash12=(s.get("hash") or "")[:12]))
    if r.status == "error":
        lines.append(f"  ERROR could not ask the explorer: {r.error}")
    return lines


NOTE = ("What this proves: the transaction exists and is mined at that height. What it cannot prove: what its memo\n"
        "says (encrypted; read it with the sealer's viewing key: mor verify --ufvk-file KEY --chain zecd).\n"
        "The explorer sees your IP address and the transaction ids asked about.")


def seals_to_check(files: list[Path]) -> list[tuple[str, int, str, str | None]]:
    """(txid, height, source, recorded block hash or None) of every mined seal in the given seal lists, each
    transaction once."""
    seen: set[str] = set()
    out = []
    for f in files:
        doc = json.loads(f.read_text(encoding="utf-8"))
        for s in doc.get("seals", []):
            if s.get("height") is None or s["txid"] in seen:
                continue
            seen.add(s["txid"])
            try:
                src = f.resolve().relative_to(Path(__file__).resolve().parent.parent).as_posix()
            except ValueError:
                src = str(f)
            out.append((s["txid"], int(s["height"]), src, s.get("block_hash")))
    return out


def run(txid: str | None, height: int | None, seal_files: list[str], fetch: Fetch | None = None,
        min_conf: int = 10, block_hash: str | None = None) -> int:
    fetch = fetch or http_fetch
    root = Path(__file__).resolve().parent.parent
    if txid:
        if height is None:  # learn the height from the explorer, then check it like any other
            if not HEX64.match(txid):
                print("not a transaction id (64 lower-case hex characters)")
                return 2
            try:
                st, tx = fetch(f"{EXPLORER_API['test']}/api/tx/{txid}")
            except OSError as e:
                print(f"could not ask the explorer: {e}")
                return 2
            if st == 404:
                print(f"tx {txid[:16]}...: NOT FOUND on Zcash testnet")
                return 1
            got = tx.get("blockHeight") if isinstance(tx, dict) else None
            if got is None:
                print(f"tx {txid[:16]}...: not mined yet (or the explorer answered HTTP {st}); try again later")
                return 1
            height = int(got)
            print(f"block height taken from the explorer: {height}")
        jobs = [(txid, height, "command line", block_hash)]
    else:
        files = [Path(p) for p in seal_files] or sorted(root.glob("examples/*/seals.testnet.json")) + \
            [root / "proof" / "seals.testnet.json"]
        jobs = seals_to_check([f for f in files if f.exists()])
    if not jobs:
        print("nothing to check")
        return 2
    print(f"explorer: {EXPLORER_API['test']} (Zcash testnet)")
    worst = 0
    for t, h, src, recorded in jobs:
        r = apply_finality(check(t, h, "test", fetch), min_conf, recorded)
        verdict = "REORGED - RESEAL" if r.status == "reorged" else r.status.upper()
        print(f"tx {t[:16]}... block {h} ({src}): {verdict}")
        for line in describe(r):
            print(line)
        worst = max(worst, 0 if r.ok else (2 if r.status == "error" else 1))
    print(NOTE)
    return worst
