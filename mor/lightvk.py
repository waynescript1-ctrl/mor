"""``mor verify FILE --ufvk KEY --txid TXID``: check one seal with a viewing key, no wallet and no sync.

The raw transaction is fetched by its id (from the public explorer, a node's ``getrawtransaction``, or a
saved hex file) and its shielded outputs are opened on this machine by ``mor-vk`` (``tools/mor-vk``, a small
Rust program on the official ``orchard`` / ``sapling-crypto`` / ``zcash_primitives`` crates): every Sapling
output and Orchard / Ironwood action is tried with the key's incoming and outgoing viewing keys. Note
decryption checks the note commitment, so a memo is only returned if it is the one the chain committed to.
The key is never sent anywhere; the explorer only learns which txid was asked for.

What it checks:

* the bytes the source returned ARE the transaction asked for (``mor-vk`` computes the txid from them);
* one output this key opens carries the seal of this file: a Mör memo (``MOR1|<commitment>``, salted, a
  batch root with ``--proof``) or a zots memo (``\\x00zOTS\\x00\\x00\\x01`` + SHA-256 of the file);
* where it is mined (explorer), unless the hex came from a file.

What it does not check: who wrote the memo. With a published viewing key anyone can build an output this key
opens (both as received and as sent). ``mor who`` with a synced watch-only wallet checks that the key holder
spent in the transaction; this light check is the same evidence ``zots verify --ufvk`` gives.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import memo as memo_mod
from . import zots
from .explorer import EXPLORER_API, HEX64, http_fetch

ROOT = Path(__file__).resolve().parent.parent


class LightError(RuntimeError):
    pass


def tool_command(explicit: str | None = None) -> list[str]:
    """How to run mor-vk: ``--vk-tool``, then ``MOR_VK`` (a command line, e.g. ``wsl ~/bin/mor-vk``),
    then a release build in tools/mor-vk, then ``mor-vk`` on PATH."""
    cmd = explicit or os.environ.get("MOR_VK")
    if cmd:
        return [cmd] if Path(cmd).exists() else shlex.split(cmd)
    for name in ("mor-vk.exe", "mor-vk"):
        p = ROOT / "tools" / "mor-vk" / "target" / "release" / name
        if p.exists():
            return [str(p)]
    found = shutil.which("mor-vk")
    if found:
        return [found]
    raise LightError("mor-vk is not built: cd tools/mor-vk && cargo build --release "
                     "(or set MOR_VK to its path)")


def open_tx(ufvk: str, raw_hex: str, network: str = "test", tool: str | None = None) -> dict[str, Any]:
    """Run mor-vk; the key and the transaction go through stdin, never the command line."""
    cmd = tool_command(tool) + ["--net", "main" if network == "main" else "test", "--stdin"]
    try:
        p = subprocess.run(cmd, input=f"{ufvk}\n{raw_hex.strip()}\n", capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise LightError(f"could not run mor-vk: {e}") from e
    if p.returncode != 0:
        raise LightError("mor-vk: " + (p.stderr.strip().splitlines() or ["failed"])[-1])
    return json.loads(p.stdout)


def fetch_raw_explorer(txid: str, network: str = "test", fetch: Callable = http_fetch) -> str:
    base = EXPLORER_API.get(network)
    if not base:
        raise LightError(f"no explorer configured for {network}; give --tx-hex FILE")
    st, d = fetch(f"{base}/api/tx/{txid}/raw")
    if st == 404:
        raise LightError(f"the explorer does not know transaction {txid}")
    if not (200 <= st < 300) or not isinstance(d, dict) or not isinstance(d.get("hex"), str):
        raise LightError(f"the explorer gave no raw transaction (HTTP {st})")
    return d["hex"]


def fetch_raw_node(txid: str, rpc) -> str:
    raw = rpc.call("getrawtransaction", txid, 0)
    if not isinstance(raw, str):
        raise LightError("the node gave no raw transaction")
    return raw


@dataclass
class Opened:
    pool: str
    index: int
    how: str           # received / sent
    scope: str         # external / internal
    value_zat: int
    memo: bytes


@dataclass
class LightResult:
    txid: str
    ok: bool
    kind: str = ""                     # mor / zots
    match: Opened | None = None
    seal: str = ""                     # the memo text (Mör) or the stamped hash (zots)
    opened: list[Opened] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    reason: str = ""


def opened_outputs(report: dict[str, Any]) -> list[Opened]:
    out = []
    for h in report.get("hits", []):
        out.append(Opened(h["pool"], int(h["index"]), h["how"], h["scope"], int(h["value_zat"]),
                          bytes.fromhex(h["memo_hex"])))
    return out


def match(txid: str, report: dict[str, Any], commitment: str, file_sha256: str, *,
          batch_root: str | None = None, batch_size: int | None = None) -> LightResult:
    """Does an output this key opened in TXID carry this file's seal?"""
    if report.get("txid") != txid:
        return LightResult(txid, False, reason=f"the source returned transaction {report.get('txid')}, not {txid}")
    counts = {k: int(report.get(k, 0)) for k in ("sapling_outputs", "orchard_actions", "ironwood_actions")}
    opened = opened_outputs(report)
    r = LightResult(txid, False, opened=opened, counts=counts)
    if not opened:
        r.reason = "this viewing key opens none of the transaction's shielded outputs (another wallet's transaction)"
        return r
    for o in sorted(opened, key=lambda o: (o.how != "sent", o.index)):
        s = memo_mod.parse(o.memo)
        if batch_root:
            hit = s.kind == "batch" and s.digest == batch_root and s.leaves == batch_size
        else:
            hit = (s.kind in ("file", "salted") and s.digest == commitment) or \
                  (s.kind == "supersede" and s.digest == commitment)
        if hit:
            r.ok, r.kind, r.match, r.seal = True, "mor", o, s.raw.strip()
            return r
        zh = zots.memo_hash(o.memo)
        if zh and zh == (batch_root or file_sha256):
            r.ok, r.kind, r.match, r.seal = True, "zots", o, zh
            return r
    seals = [memo_mod.memo_to_text(o.memo) or zots.memo_hash(o.memo) or "" for o in opened]
    seals = [x for x in seals if x]
    r.reason = ("the memos this key opens hold another seal" if seals else
                "the outputs this key opens carry no seal memo")
    return r


def describe(r: LightResult, fingerprint: str, where: tuple[str, int | None, str | None] | None,
             source: str) -> list[str]:
    pools = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in r.counts.items() if v) or "no shielded outputs"
    lines = []
    if r.ok and r.match:
        m = r.match
        what = f"the Mör seal {r.seal}" if r.kind == "mor" else f"the zots stamp of SHA-256 {r.seal[:16]}..."
        lines.append(f"VALID  {what}")
        lines.append(f"        is the memo of {m.pool} output {m.index} of tx {r.txid} ({pools}),")
        lines.append(f"        opened on this machine with viewing key {fingerprint} as {m.how}"
                     f" ({m.scope}); the note commitment matches")
    else:
        lines.append(f"NOT VALID  {r.reason}")
        lines.append(f"        tx {r.txid} ({pools}); viewing key {fingerprint}")
    lines.append(f"        raw transaction from {source}; its txid was recomputed from the bytes")
    if where is not None:
        st, h, err = where
        lines.append(f"        mined in block {h} (explorer)" if st == "mined" else
                     f"        explorer: {st}" + (f" ({err})" if err else ""))
    if r.ok:
        lines.append("        not checked here: who wrote it (anyone can send a memo to a published key);"
                     " mor who with a watch-only wallet checks that the key holder spent in this transaction")
    return lines


def valid_txid(txid: str) -> str:
    t = str(txid).strip().lower()
    if not HEX64.match(t):
        raise ValueError("--txid must be the 64-hex transaction id")
    return t
