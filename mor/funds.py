"""Proof of funds to one verifier: "this wallet controlled at least T at block H", with nothing public.

How it works with tools that exist today (no new circuit):

1. The verifier picks a fresh challenge (any random text) and the threshold T.
2. The prover writes a claim file (``claim``: threshold, challenge, verifier, network) and seals it with a
   salt in a self-send whose value is exactly T (``mor funds-claim``). To send T to itself, the wallet must
   spend notes worth at least T plus the fee in that transaction: whoever made it controlled at least T at
   that block. On chain anyone sees only a shielded transaction; the memo (a salted hash) is encrypted.
3. The prover hands the verifier, privately, the claim file, its salt, and one of:

   * a zreceipt for the one output that carries the seal (ZIP 311 output disclosure): the verifier learns
     that output's value, recipient address and memo, and nothing else of the wallet (``check_disclosed``);
   * the wallet's viewing key: the verifier also sees that the wallet itself spent in that transaction
     (the authorship rule of ``mor who``), at the cost of seeing the wallet's whole history
     (``check_entries``).

What the verifier then knows: a transaction mined at block H, made after the challenge existed (the
challenge is inside the sealed claim), created an output worth at least T carrying a seal of this claim.

What it does NOT prove, and is said with every result:

* that the funds are still there after block H (the output can be spent in the next block; ask for a recent
  H, or for a second claim later);
* the wallet's full balance (only that it had at least T + fee);
* with a zreceipt only: who sent the transaction (zreceipt has no spend-authority proof yet), so another
  person holding T could have made it for the prover; the viewing-key route closes that for this wallet;
* that the wallet belongs to the prover and not to someone lending it (true of any proof of funds).

The zero-knowledge version (balance >= T over unspent notes, nothing else revealed) is described in
docs/PROOF_OF_FUNDS.md; this is the honest interim.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from . import hashing, memo

CLAIM_FORMAT = "mor-funds-claim/1"
ZAT = 100_000_000

NOT_PROVEN = ("not proven: that the funds are still held after that block, the wallet's full balance, "
              "or who owns the wallet")


def zat(zec: str) -> int:
    from decimal import Decimal, InvalidOperation
    try:
        d = Decimal(str(zec))
    except InvalidOperation:
        raise ValueError(f"{zec!r} is not a ZEC amount") from None
    if not d.is_finite() or d <= 0 or d.as_tuple().exponent < -8:
        raise ValueError(f"{zec!r}: give a ZEC amount above 0 with at most 8 decimals")
    return int(d * ZAT)


def claim(threshold_zat: int, challenge: str, verifier: str, network: str, made_at: str) -> dict[str, Any]:
    if not challenge.strip():
        raise ValueError("the challenge must come from the verifier and cannot be empty")
    return {"format": CLAIM_FORMAT, "statement": "the wallet that sealed this claim controlled at least "
            "threshold_zat in the transaction that seals it", "threshold_zat": int(threshold_zat),
            "challenge": challenge, "verifier": verifier, "network": network, "made_at": made_at}


def load_claim(path: str | Path) -> dict[str, Any]:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if doc.get("format") != CLAIM_FORMAT or int(doc.get("threshold_zat", 0)) <= 0:
        raise ValueError(f"{path}: not a {CLAIM_FORMAT} file")
    return doc


@dataclass
class FundsResult:
    ok: bool
    checks: list[tuple[bool, str]] = field(default_factory=list)
    txid: str | None = None
    height: int | None = None
    value_zat: int | None = None
    notes: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        out = [f"  {'OK  ' if ok else 'FAIL'}  {t}" for ok, t in self.checks]
        out += [f"  NOTE  {t}" for t in self.notes]
        if self.ok:
            h = f"block {self.height}" if self.height is not None else "the block of that transaction"
            out.append(f"FUNDS SHOWN  at least {self.value_zat / ZAT:.8f} ZEC was controlled at {h} "
                       f"(tx {self.txid})")
        else:
            out.append("NOT SHOWN  see FAIL lines")
        out.append("        " + NOT_PROVEN)
        return out


def _common(c: dict[str, Any], commitment: str, memo_text: str, value_zat: int, challenge: str | None,
            network: str | None) -> list[tuple[bool, str]]:
    s = memo.parse(memo_text)
    checks = [(s.kind == "salted" and s.digest == commitment,
               "the output's memo is the salted seal of this claim" if s.kind == "salted" and s.digest == commitment
               else f"the output's memo is not a seal of this claim (memo: {memo_text[:60]})")]
    t = int(c["threshold_zat"])
    checks.append((value_zat >= t, f"output value {value_zat} zat {'>=' if value_zat >= t else '<'} "
                                   f"threshold {t} zat"))
    if challenge is not None:
        checks.append((c.get("challenge") == challenge, "the claim carries your challenge" if
                       c.get("challenge") == challenge else "the claim carries a different challenge (replayed?)"))
    if network is not None:
        checks.append((c.get("network") == network, f"claim network {c.get('network')}, transaction on {network}"))
    return checks


def check_disclosed(claim_path: str | Path, salt: str | None, disclosed: dict[str, Any],
                    challenge: str | None, network: str | None = None, height: int | None = None) -> FundsResult:
    """With a zreceipt of the sealing output (no viewing key)."""
    c = load_claim(claim_path)
    commitment = hashing.commit_file(claim_path, salt)
    checks = _common(c, commitment, str(disclosed.get("memo") or ""), int(disclosed.get("value_zat", -1)),
                     challenge, network)
    notes = ["who sent it is not shown by a zreceipt (no spend-authority proof); --ufvk-file shows that"]
    if height is not None:
        notes.append(f"block {height} as given with --height; mor check-explorer confirms it")
    ok = all(k for k, _ in checks)
    return FundsResult(ok, checks, disclosed.get("txid"), height, int(disclosed.get("value_zat", 0)), notes)


def check_entries(claim_path: str | Path, salt: str | None, entries: Iterable[dict[str, Any]],
                  challenge: str | None, network: str | None = None) -> FundsResult:
    """With the wallet's viewing key: zecd ``z_listtransactions`` entries of a watch-only wallet."""
    c = load_claim(claim_path)
    commitment = hashing.commit_file(claim_path, salt)
    entries = list(entries)
    spent = {e.get("txid") for e in entries if e.get("category") == "send"}
    best: dict[str, Any] | None = None
    for e in entries:
        text = str(e.get("memoStr") or "").rstrip("\x00")
        if e.get("category") != "receive" or not text:
            continue
        s = memo.parse(text)
        if s.kind == "salted" and s.digest == commitment and e.get("status", "mined") == "mined":
            if best is None or int(e.get("amountZat", 0)) > int(best.get("amountZat", 0)):
                best = e
    if best is None:
        return FundsResult(False, [(False, "no mined output of this wallet carries a seal of this claim")])
    checks = _common(c, commitment, str(best["memoStr"]).rstrip("\x00"), int(best["amountZat"]), challenge, network)
    authored = best["txid"] in spent
    checks.append((authored, "this wallet itself spent in that transaction (only its spending key can)" if authored
                   else "the transaction was sent TO this wallet by someone else; it shows their funds, not these"))
    ok = all(k for k, _ in checks)
    h = int(best["blockheight"]) if best.get("blockheight") is not None else None
    return FundsResult(ok, checks, best["txid"], h, int(best["amountZat"]))
