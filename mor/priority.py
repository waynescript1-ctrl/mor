"""``python -m mor priority DIR``: who reported it first, by block height, without showing any report.

A bug report, an invention disclosure, an idea: whoever can show it existed first gets the credit (a bounty,
a patent claim, a grant). Each reporter seals their report before telling anyone
(``mor seal report.md --salt``): only a salted hash goes on chain, inside an encrypted memo, so the chain
shows neither the text nor the advisory ID nor who the reporter is. Later, the reporters hand the report and
its receipt (``report.md.mor.json``) to the one who decides (a maintainer, a program, a patent office),
privately. They put the reports about one issue in one folder and run one command. For each report:

1. the file is the one the receipt committed to (``sha256(salt || file)``, and the receipt's memo is the seal
   memo of that commitment): a changed report fails here, offline;
2. where its transaction is mined: through a public explorer (no wallet, no key, no node), or, with
   ``--ufvk-file KEY``, from the sealer's own memos, read with the viewing key;
3. the reports are ranked by block: FIRST, SECOND, THIRD, ... Two in the same block are a TIE (the order
   inside one block is set by the miner and is no claim of priority). A report not final yet (fewer than
   ``--min-conf`` confirmations) or not mined is PENDING and gets no rank.

The output names each report by its file name and shows only the first characters of its commitment: no
text, no advisory ID, no salt. Rename the files before running it in public.

A receipt that is not the reporter's own fails: two reports naming one transaction or one commitment both
fail, offline. With the explorer alone, the memo stays encrypted, so a receipt that names another, earlier
transaction of the same reporter's wallet is not caught; with ``--ufvk-file`` the memo of the named
transaction is read and must be this report's seal, and the earliest seal of the commitment in that wallet
is the one that counts.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from . import explorer, memo, tender

RECEIPT_SUFFIX = tender.RECEIPT_SUFFIX
ORDINALS = ["FIRST", "SECOND", "THIRD"]


def ordinal(n: int) -> str:
    return ORDINALS[n - 1] if n <= len(ORDINALS) else f"{n}TH"


@dataclass
class Report:
    name: str
    verdict: str                     # FIRST, SECOND, ..., (with TIE), PENDING, FAIL, ERROR
    detail: str
    txid: str | None = None
    commitment: str | None = None
    height: int | None = None
    confirmations: int | None = None
    rank: int | None = None
    rules: str | None = None         # the rule version in force at its block (--rules)


def _check_offline(folder: Path) -> list[tuple[Report, dict[str, Any] | None]]:
    """Every receipt of the folder: the file matches, and no seal is claimed by two reports."""
    out: list[tuple[Report, dict[str, Any] | None]] = []
    seen_tx: dict[str, str] = {}
    seen_c: dict[str, str] = {}
    for rp in tender.receipts(folder):
        r, problem = tender.check_file(rp)
        name = str((r or {}).get("file") or rp.name[:-len(RECEIPT_SUFFIX)])
        rep = Report(name, "FAIL", problem or "", (r or {}).get("txid"), (r or {}).get("commitment"))
        out.append((rep, None if problem else r))
        if problem:
            continue
        other = seen_tx.get(rep.txid) or seen_c.get(rep.commitment)
        if other:
            why = "one transaction or commitment cannot be two reports (someone else's receipt)"
            rep.detail = f"the same seal as {other}: {why}"
            out[-1] = (rep, None)
            for i, (o, _) in enumerate(out):
                if o.name == other:
                    o.verdict, o.detail = "FAIL", f"the same seal as {name}: {why}"
                    out[i] = (o, None)
            continue
        seen_tx[rep.txid], seen_c[rep.commitment] = name, name
    return out


def _place_explorer(rep: Report, fetch: explorer.Fetch, min_conf: int) -> None:
    state, height, err = explorer.locate(rep.txid, fetch)
    if state == "error":
        rep.verdict, rep.detail = "ERROR", f"could not ask the explorer: {err}"
    elif state == "unknown":
        rep.verdict, rep.detail = "FAIL", "the explorer does not know this transaction"
    elif state == "unmined":
        rep.verdict, rep.detail = "PENDING", "the transaction is not mined yet"
    else:
        res = explorer.check(rep.txid, height, "test", fetch)
        rep.height, rep.confirmations = height, res.confirmations
        if res.status == "error":
            rep.verdict, rep.detail = "ERROR", f"could not ask the explorer: {res.error}"
        elif not res.ok:
            rep.verdict, rep.detail = "FAIL", explorer.why(res)
        elif int(res.confirmations or 0) < min_conf:
            rep.verdict, rep.detail = "PENDING", (f"block {height}, only {int(res.confirmations or 0)} of"
                                                  f" {min_conf} confirmations")
        else:
            rep.verdict, rep.detail = "", ""


def _place_memos(rep: Report, receipt: dict[str, Any], memos: list, min_conf: int) -> None:
    """With the viewing key: the named transaction must carry this report's seal; the earliest seal counts."""
    named = [m for m in memos if m.txid == rep.txid]
    if not named:
        rep.verdict, rep.detail = "FAIL", "the transaction is not among this viewing key's sealed memos"
        return
    parsed = [(m, memo.parse(m.memo)) for m in memos]
    if not any(s.kind in ("file", "salted") and s.digest == rep.commitment for m, s in parsed if m.txid == rep.txid):
        rep.verdict, rep.detail = "FAIL", ("the memo of that transaction is not this report's seal"
                                           " (a receipt naming someone else's transaction)")
        return
    hits = sorted((m for m, s in parsed if s.kind in ("file", "salted") and s.digest == rep.commitment),
                  key=lambda m: (m.height is None, m.height or 0, m.txid))
    first = hits[0]
    if first.height is None:
        rep.verdict, rep.detail = "PENDING", "the transaction is not mined yet"
        return
    rep.height, rep.confirmations = first.height, first.confirmations
    if first.txid != rep.txid:
        rep.txid = first.txid                    # an earlier seal of the same report: that one counts
    if int(first.confirmations or 0) < min_conf:
        rep.verdict, rep.detail = "PENDING", (f"block {first.height}, only {int(first.confirmations or 0)} of"
                                              f" {min_conf} confirmations")
        return
    rep.verdict, rep.detail = "", ""


def rank(reports: list[Report]) -> None:
    """FIRST, SECOND, ... by block height for every report still undecided (verdict ''); ties share a rank."""
    placed = sorted((r for r in reports if r.verdict == ""), key=lambda r: (r.height, r.name))
    n = 0
    prev_h = None
    for i, r in enumerate(placed):
        if r.height != prev_h:
            n, prev_h = i + 1, r.height
        same = [o for o in placed if o.height == r.height]
        r.rank = n
        r.verdict = ordinal(n) + (" (TIE)" if len(same) > 1 else "")
        if n == 1 and len(same) == 1:
            nxt = next((o.height for o in placed if o.height > r.height), None)
            r.detail = f"block {r.height}" + (f", {nxt - r.height} block(s) before the next report" if nxt else "")
        elif len(same) > 1:
            r.detail = f"block {r.height}, the same block as " + ", ".join(o.name for o in same if o is not r)
        else:
            first = placed[0].height
            r.detail = f"block {r.height}, {r.height - first} block(s) after the first report"


def evaluate(folder: Path, fetch: explorer.Fetch | None = None, min_conf: int = 10,
             memos: list | None = None) -> list[Report]:
    """Rank the reports of FOLDER. ``memos`` (the sealer's memos, read with a viewing key) replaces the explorer."""
    out = []
    for rep, receipt in _check_offline(folder):
        out.append(rep)
        if receipt is None:
            continue
        if memos is not None:
            _place_memos(rep, receipt, memos, min_conf)
        else:
            _place_explorer(rep, fetch or explorer.http_fetch, min_conf)
    rank(out)
    return out


def report(folder: Path, reports: list[Report], source: str) -> list[str]:
    head = f"{'#':>3}  {'report':<22} {'commitment':<12} {'transaction':<15} {'block':>8} {'conf':>5}  {'verdict':<13} detail"
    lines = [f"reports: {folder}", f"source: {source}",
             "shown: file name, the first 8 characters of each commitment, its transaction and block;"
             " never the text, the advisory ID or the salt",
             head, "-" * len(head)]
    order = sorted(reports, key=lambda r: (r.rank is None, r.rank or 0, r.name))
    for n, r in enumerate(order, 1):
        tx = f"{r.txid[:8]}…{r.txid[-4:]}" if r.txid and len(r.txid) == 64 else "-"
        c = f"{r.commitment[:8]}…" if r.commitment else "-"
        conf = "" if r.confirmations is None else r.confirmations
        detail = r.detail + (f"; rules in force: {r.rules}" if r.rules else "")
        lines.append(f"{n:>3}  {r.name[:22]:<22} {c:<12} {tx:<15} {r.height or '-':>8} {conf:>5}  {r.verdict:<13} {detail}")
    ranked = sum(r.rank is not None for r in reports)
    counts = {v: sum(r.verdict == v for r in reports) for v in ("PENDING", "FAIL", "ERROR")}
    lines.append(f"{len(reports)} reports: {ranked} ranked" + "".join(f", {k} {v}" for k, v in counts.items() if v))
    if source.startswith("explorer"):
        lines.append("The explorer shows each transaction and its block, not its encrypted memo: that a transaction"
                     " holds the report\nrests on the receipt until checked with the reporter's viewing key"
                     " (mor priority DIR --ufvk-file KEY --chain zecd).\nThe explorer sees your IP address and the"
                     " transaction ids asked about.")
    lines.append("A seal proves a report existed no later than its block, not who found the issue or that it is"
                 " valid.")
    return lines


def run(folder: str, min_conf: int = 10, fetch: explorer.Fetch | None = None, memos: list | None = None,
        rules_dir: str | None = None, rules_fetch: Callable | None = None) -> int:
    d = Path(folder)
    reports = evaluate(d, fetch, min_conf, memos)
    if not reports:
        print(f"{d}: no report receipts (*{RECEIPT_SUFFIX})")
        return 2
    if rules_dir:
        from . import rules
        versions = rules.load(Path(rules_dir), fetch if memos is None else None, min_conf, memos)
        for r in reports:
            if r.height is not None and r.verdict not in ("FAIL", "ERROR"):
                v = rules.at(versions, r.height)
                r.rules = f"version {v.number} ({v.name})" if v else "none yet"
    source = ("viewing key: the sealer's own memos, read through the wallet" if memos is not None else
              f"explorer {explorer.EXPLORER_API['test']} (Zcash testnet); read-only: no wallet, no key, no node")
    print("\n".join(report(d, reports, source)))
    if any(r.verdict == "ERROR" for r in reports):
        return 2
    return 1 if any(r.verdict in ("FAIL", "PENDING") for r in reports) else 0
