"""Grant expenditure verification: sealed spends matched against the approved budget of a milestone.

The grantee, for every spend, writes a small spend record (``spend_record``): grant id, milestone, budget
line, amount, currency and the sha256 of the invoice or receipt file, then seals that record with a salt
(``mor grant-spend``, one seal per spend). On chain there is only a salted hash in an encrypted memo.

At the milestone the grantee hands the reviewer a report (``mor-grant-report/1``): the approved budget lines,
the reported total, and the spend records with their seal receipts (which hold the salts) and the receipt
files. ``check_report`` then answers, spend by spend and for the whole report:

* the receipt file is the one the sealed record names (sha256), so a swapped or edited invoice fails;
* the record is for this grant, and its line is an approved expense line;
* the record itself was sealed by the grantee's wallet (``find`` over the seals the reviewer reads with the
  grantee's viewing key, or a published seal list offline), so it cannot be written after the fact;
* no receipt file is claimed twice; no line spends more than approved;
* the sealed amounts add up exactly to the reported total.

What it does not prove: that the invoice is genuine or the money really went to that vendor (a seal proves a
record existed by a block, not that it is true). A spend paid in ZEC can carry a zreceipt of the payment
(``payment``: txid + value), which ties the record to one real shielded output.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable

from . import hashing
from .chain import ChainMemo
from .records import load_disclosed
from .verify import find

SPEND_FORMAT = "mor-grant-spend/1"
REPORT_FORMAT = "mor-grant-report/1"
RECEIPT_SUFFIX = ".mor.json"


def _amount(text: Any, what: str) -> Decimal:
    try:
        d = Decimal(str(text))
    except InvalidOperation:
        raise ValueError(f"{what}: {text!r} is not an amount") from None
    if not d.is_finite() or d < 0 or d.as_tuple().exponent < -8:
        raise ValueError(f"{what}: {text!r} is not an amount (0 or more, at most 8 decimals)")
    return d


def sha256_file(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def spend_record(receipt_file: str | Path, *, grant_id: str, milestone: str, line: str, amount: str,
                 currency: str, date: str, description: str, payment: dict[str, Any] | None = None) -> dict[str, Any]:
    """The record a grantee seals for one spend (the receipt file is named by its sha256, not copied)."""
    p = Path(receipt_file)
    _amount(amount, "amount")
    doc = {"format": SPEND_FORMAT, "grant_id": grant_id, "milestone": milestone, "line": line,
           "amount": str(amount), "currency": currency, "date": date, "description": description,
           "receipt_file": p.name, "receipt_sha256": sha256_file(p)}
    if payment:
        doc["payment"] = payment
    return doc


def write_record(doc: dict[str, Any], path: str | Path) -> Path:
    out = Path(path)
    out.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return out


@dataclass
class SpendResult:
    record: str
    ok: bool
    line: str = ""
    amount: Decimal = Decimal(0)
    detail: str = ""
    seal: dict[str, Any] | None = None


@dataclass
class ReportResult:
    ok: bool
    spends: list[SpendResult] = field(default_factory=list)
    totals: list[tuple[bool, str]] = field(default_factory=list)

    def lines(self) -> list[str]:
        out = []
        for s in self.spends:
            out.append(f"  {'OK  ' if s.ok else 'FAIL'}  {s.record}: {s.detail}")
        for ok, text in self.totals:
            out.append(f"  {'OK  ' if ok else 'FAIL'}  {text}")
        out.append(("MATCHED  " if self.ok else "MISMATCH  ") + ("every sealed spend matches the report and the "
                    "approved budget" if self.ok else "the report does not match its sealed spends; see FAIL lines"))
        return out


def _check_payment(rec: dict[str, Any], base: Path) -> tuple[bool, str]:
    pay = rec.get("payment")
    if not pay:
        return True, ""
    if not pay.get("zreceipt"):
        return False, "payment named without a zreceipt to show it"
    d = load_disclosed(base / pay["zreceipt"])
    if d["txid"] != pay.get("txid"):
        return False, f"the zreceipt is for tx {d['txid'][:12]}..., the record names {str(pay.get('txid'))[:12]}..."
    if int(d.get("value_zat", -1)) != int(pay.get("value_zat", -2)):
        return False, f"the zreceipt shows {d.get('value_zat')} zat paid, the record says {pay.get('value_zat')}"
    return True, f"; paid in tx {d['txid'][:12]}... ({int(d['value_zat'])} zat, zreceipt)"


def check_report(report_path: str | Path, memos: Iterable[ChainMemo], source: str) -> ReportResult:
    """Every spend of the report against its receipt file, the approved budget and the seals in ``memos``."""
    rp = Path(report_path)
    base = rp.parent
    rep = json.loads(rp.read_text(encoding="utf-8"))
    if rep.get("format") != REPORT_FORMAT:
        raise ValueError(f"{rp.name}: not a {REPORT_FORMAT} file")
    grant, currency = rep["grant_id"], rep["currency"]
    approved = {k: _amount(v, f"approved line {k}") for k, v in rep["approved"].items()}
    reported = _amount(rep["reported_total"], "reported_total")
    memos = list(memos)
    res = ReportResult(ok=True)
    seen_files: dict[str, str] = {}
    for item in rep["spends"]:
        rec_path = base / item["record"]
        name = item["record"]
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        s = SpendResult(name, False, rec.get("line", ""), _amount(rec.get("amount", "0"), f"{name} amount"))
        res.spends.append(s)
        receipt = rec_path.parent / rec.get("receipt_file", "")
        problems = []
        if rec.get("format") != SPEND_FORMAT:
            problems.append(f"not a {SPEND_FORMAT} record")
        if rec.get("grant_id") != grant:
            problems.append(f"record is for grant {rec.get('grant_id')!r}, not {grant!r}")
        if rec.get("currency") != currency:
            problems.append(f"record is in {rec.get('currency')}, the report in {currency}")
        if s.line not in approved:
            problems.append(f"line {s.line!r} is not an approved expense line")
        if not receipt.is_file():
            problems.append(f"receipt file {rec.get('receipt_file')} is missing")
        elif sha256_file(receipt) != rec.get("receipt_sha256"):
            problems.append(f"receipt file {receipt.name} is not the one the sealed record names (sha256 differs)")
        else:
            h = rec["receipt_sha256"]
            if h in seen_files:
                problems.append(f"the same receipt file was already claimed by {seen_files[h]}")
            seen_files[h] = name
        pay_ok, pay_text = _check_payment(rec, rec_path.parent)
        if not pay_ok:
            problems.append(pay_text)
        seal_file = base / item.get("seal", item["record"] + RECEIPT_SUFFIX)
        salt = json.loads(seal_file.read_text(encoding="utf-8")).get("salt") if seal_file.is_file() else None
        c = hashing.commit_file(rec_path, salt)
        r = find(c, memos)
        if r.first:
            s.seal = {"txid": r.first.txid, "height": r.first.height, "time": r.first.time}
            sealed = f"record sealed in tx {r.first.txid[:12]}... at block {r.first.height} ({source})"
        else:
            problems.append(f"the record is not sealed by the grantee's wallet ({source}); it may have been "
                            "written or changed after the fact")
            sealed = ""
        s.ok = not problems
        s.detail = (f"{s.amount} {currency} on {s.line!r}, receipt {rec.get('receipt_file')} matches; {sealed}{pay_text}"
                    if s.ok else "; ".join(problems))
    res.ok = all(s.ok for s in res.spends)
    by_line: dict[str, Decimal] = {}
    for s in res.spends:
        if s.ok:
            by_line[s.line] = by_line.get(s.line, Decimal(0)) + s.amount
    for line, cap in approved.items():
        spent = by_line.get(line, Decimal(0))
        ok = spent <= cap
        res.totals.append((ok, f"line {line!r}: {spent} of {cap} {currency} approved" + ("" if ok else " (OVER BUDGET)")))
        res.ok = res.ok and ok
    total = sum(by_line.values(), Decimal(0))
    ok = total == reported and res.ok
    res.totals.append((total == reported, f"reported total {reported} {currency}; sealed and matching spends add up "
                       f"to {total} {currency}" + ("" if total == reported else " (DIFFERENT)")))
    res.ok = ok
    return res
