"""Records on top of seals: statement rows, deadlines, and one seal disclosed with a payment receipt.

* ``split_rows``: one file per row of a CSV statement (header + that row). Sealed with ``mor batch --salt``,
  each row gets its own inclusion proof, so an auditor or an employer is given only the rows they need,
  and the proof shows nothing of the others (per-row salts).
* ``statement_from_entries``: a per-transaction CSV of a zecd wallet (``z_listtransactions``), the
  statement whose rows are then sealed and disclosed one by one.
* ``deadline_verdict``: ON TIME / LATE for a sealed submission against a deadline height or time.
* ``check_disclosed``: a seal shown to someone WITHOUT the viewing key. zreceipt (Cosmiq2025/zreceipt, the
  ZIP 311 output-recovery step) discloses exactly one output of a transaction: its value, recipient and
  memo, checked against the raw transaction. If that memo is a Mör seal of this file (or of the batch root
  of its proof), the file's commitment was in that transaction. The block it is mined in comes from
  ``mor check-explorer``. It does not say who sent the transaction (zreceipt does not prove spend
  authority yet), so it is a timestamp, not an authorship check: ``mor who`` with the viewing key is that.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from . import memo

ZAT = 100_000_000


# --- statement rows -----------------------------------------------------------------


def split_rows(csv_path: str | Path, out_dir: str | Path) -> list[Path]:
    """Write ``<stem>-row-NNN.csv`` (header line + one row, bytes as in the source) for every data row.

    A quoted field holding a line break would be cut in two, so such a file is refused.
    """
    src = Path(csv_path)
    raw = src.read_bytes()
    lines = raw.splitlines(keepends=True)
    if len(lines) < 2:
        raise ValueError(f"{src.name}: needs a header line and at least one row")
    for i, line in enumerate(lines, 1):
        if line.count(b'"') % 2:
            raise ValueError(f"{src.name}, line {i}: a quoted field spans lines; not supported")
    header, rows = lines[0], [ln for ln in lines[1:] if ln.strip()]
    if not header.endswith((b"\n", b"\r")):
        header += b"\n"
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    width = max(3, len(str(len(rows))))
    paths = []
    for n, row in enumerate(rows, 1):
        p = out / f"{src.stem}-row-{n:0{width}d}.csv"
        p.write_bytes(header + row)
        paths.append(p)
    return paths


def _zec(zat: int) -> str:
    sign = "-" if zat < 0 else ""
    zat = abs(zat)
    return f"{sign}{zat // ZAT}.{zat % ZAT:08d}"


STATEMENT_HEADER = ["block_height", "time_utc", "txid", "kind", "net_zec", "fee_zec", "to_others_zec", "memo"]


def statement_from_entries(entries: Iterable[dict[str, Any]]) -> list[dict[str, str]]:
    """One row per mined transaction of the wallet, oldest first.

    kind: ``received`` (no spend by this wallet), ``seal`` (spent, every output back to itself, a ``MOR1``
    memo), ``self`` (same without a seal memo), ``sent`` (value left to someone else). ``net_zec`` is the
    wallet's balance change including the fee.
    """
    txs: dict[str, dict[str, Any]] = {}
    for e in entries:
        if e.get("status", "mined") != "mined" or e.get("blockheight") is None or not e.get("txid"):
            continue
        t = txs.setdefault(e["txid"], {"height": int(e["blockheight"]), "time": e.get("blocktime"),
                                        "send": 0, "receive": 0, "fee": 0, "memos": [], "spent": False})
        zat = int(e.get("amountZat") if e.get("amountZat") is not None else round(float(e.get("amount", 0)) * ZAT))
        if e.get("category") == "send":
            t["spent"] = True
            t["send"] += -zat
            fee = e.get("feeZat")
            if fee is not None:
                t["fee"] = max(t["fee"], -int(fee))
        elif e.get("category") == "receive":
            t["receive"] += zat
        text = str(e.get("memoStr") or "").rstrip("\x00").replace("\r", " ").replace("\n", " ")
        if text and text not in t["memos"]:
            t["memos"].append(text)
    rows = []
    for txid, t in sorted(txs.items(), key=lambda kv: (kv[1]["height"], kv[0])):
        to_others = max(t["send"] - t["receive"], 0) if t["spent"] else 0
        net = (t["receive"] - t["send"] - t["fee"]) if t["spent"] else t["receive"]
        sealed = any(memo.parse(m).kind != "foreign" for m in t["memos"])
        kind = ("received" if not t["spent"] else "sent" if to_others else "seal" if sealed else "self")
        when = (datetime.fromtimestamp(int(t["time"]), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                if t["time"] is not None else "")
        rows.append({"block_height": str(t["height"]), "time_utc": when, "txid": txid, "kind": kind,
                     "net_zec": _zec(net), "fee_zec": _zec(t["fee"]), "to_others_zec": _zec(to_others),
                     "memo": " / ".join(t["memos"])})
    return rows


def statement_csv(rows: list[dict[str, str]]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=STATEMENT_HEADER, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


# --- deadlines ---------------------------------------------------------------------


def parse_time(text: str) -> datetime:
    t = text.strip().replace("Z", "+00:00")
    d = datetime.fromisoformat(t)
    if d.tzinfo is None:
        raise ValueError(f"{text}: give a time zone (e.g. 2026-12-20T18:59:00Z or +05:00)")
    return d.astimezone(timezone.utc)


@dataclass
class Deadline:
    on_time: bool
    line: str


def deadline_verdict(height: int | None, time: str | None, *, by_height: int | None = None,
                     by_time: str | None = None, claimed: bool = False) -> Deadline:
    """Was the seal mined by the deadline? Height is exact; block time is set by miners (approximate)."""
    if by_height is None and by_time is None:
        raise ValueError("a deadline needs --deadline-height or --deadline")
    src = " (as the proof claims; confirm with --ufvk-file)" if claimed else ""
    if height is None:
        return Deadline(False, "LATE  the seal is not mined yet, so it cannot count as before the deadline")
    if by_height is not None:
        ok = height <= by_height
        return Deadline(ok, f"{'ON TIME' if ok else 'LATE'}  sealed at block {height}, deadline block {by_height}{src}")
    if not time:
        return Deadline(False, "LATE  the seal has no block time to compare; use --deadline-height")
    when, limit = parse_time(time), parse_time(by_time)
    ok = when <= limit
    return Deadline(ok, f"{'ON TIME' if ok else 'LATE'}  sealed in block {height} at {when:%Y-%m-%d %H:%M:%S} UTC,"
                        f" deadline {limit:%Y-%m-%d %H:%M:%S} UTC{src} (block time is approximate; a height is exact)")


# --- a seal disclosed with a zreceipt ---------------------------------------------------

_TXID = re.compile(r"^[0-9a-f]{64}$")


def load_disclosed(path: str | Path) -> dict[str, Any]:
    """The JSON that ``zreceipt verify`` prints (or one ``disclosed`` object of ``zreceipt create``)."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(doc, list):
        doc = doc[0] if doc else {}
    if "disclosed" in doc:
        doc = doc["disclosed"]
    if not isinstance(doc, dict) or not _TXID.match(str(doc.get("txid", ""))) or "memo" not in doc:
        raise ValueError(f"{path}: not a zreceipt disclosure (needs txid and memo)")
    return doc


def check_disclosed(commitment: str, disclosed: dict[str, Any], proof: dict[str, Any] | None = None) -> tuple[bool, str]:
    """Is the disclosed output's memo a seal of this commitment (or of the batch root its proof leads to)?"""
    s = memo.parse(str(disclosed.get("memo") or ""))
    if proof is not None:
        root = proof.get("root")
        ok = s.kind == "batch" and s.digest == root and s.leaves == int(proof["size"])
        what = f"batch root {root}"
    else:
        ok = s.kind in ("file", "salted") and s.digest == commitment
        what = f"commitment {commitment}"
    return ok, what
