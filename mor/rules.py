"""``python -m mor rules-at DIR --block N``: which version of a document was in force at block N.

Rules change: a bug bounty raises a reward, a contest moves a limit, a policy gets a new clause. A dispute
then turns on which version applied when something happened (a report, a bid, a claim). Mör keeps versions
as a chain of seals: version 1 is sealed with ``mor seal rules-v1.md``, each next version with
``mor seal rules-v2.md --replaces <txid of the previous version>``, so its memo ends with ``|R<txid>``
(see mor/memo.py) and names the seal it replaces.

DIR holds the versions and their receipts. The command:

1. checks every file against its receipt (offline): a changed version fails;
2. builds the chain from the receipts: exactly one version names no earlier seal, each other names the
   transaction of the one before it, in its receipt and in its memo; a fork (two versions replacing the same
   one), a gap or a loop fails;
3. finds the block of every seal: through a public explorer (no wallet, no key), or with ``--ufvk-file KEY``
   from the sealer's own memos, where the memo of each transaction is read and must be that version's seal;
4. answers: the version in force at block N is the last one sealed in block N or earlier. Before version 1's
   block: none. A version must have ``--min-conf`` confirmations to count; a later one that is not final yet
   is reported, not used.

Rules are meant to be public, so the files may be sealed without a salt; the command prints each version's
hash, so anyone holding the file can compare it. A seal shows the version existed by that block, not that it
was announced then; announce it where the participants read it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import explorer, memo, tender


@dataclass
class Version:
    name: str
    txid: str
    commitment: str
    replaces: str | None
    salted: bool
    number: int = 0
    height: int | None = None
    confirmations: int | None = None
    state: str = ""                  # final, pending, fail, error
    detail: str = ""


class RulesError(ValueError):
    pass


def _chain(folder: Path) -> list[Version]:
    vs: list[Version] = []
    for rp in tender.receipts(folder):
        r, problem = tender.check_file(rp)
        name = str((r or {}).get("file") or rp.name[:-len(tender.RECEIPT_SUFFIX)])
        if problem:
            raise RulesError(f"{name}: {problem}")
        prev = memo.parse(r["memo"]).prev or None
        if (r.get("replaces") or None) != prev:
            raise RulesError(f"{name}: the receipt says it replaces {r.get('replaces')}, its memo says {prev}")
        vs.append(Version(name, r["txid"], r["commitment"], prev, bool(r.get("salt"))))
    if not vs:
        raise RulesError(f"{folder}: no version receipts (*{tender.RECEIPT_SUFFIX})")
    if len({v.txid for v in vs}) != len(vs):
        raise RulesError("two versions name the same transaction")
    roots = [v for v in vs if not v.replaces]
    if len(roots) != 1:
        raise RulesError(f"{len(roots)} versions name no earlier seal; a chain has exactly one first version")
    by_prev: dict[str, list[Version]] = {}
    for v in vs:
        if v.replaces:
            by_prev.setdefault(v.replaces, []).append(v)
    chain = [roots[0]]
    while True:
        nxt = by_prev.get(chain[-1].txid, [])
        if len(nxt) > 1:
            raise RulesError(f"a fork: {', '.join(n.name for n in nxt)} all replace {chain[-1].name}")
        if not nxt:
            break
        chain.append(nxt[0])
    if len(chain) != len(vs):
        loose = [v.name for v in vs if v not in chain]
        raise RulesError(f"not in the chain from {chain[0].name}: {', '.join(loose)} (it replaces a seal"
                         " that is not one of these versions)")
    for i, v in enumerate(chain, 1):
        v.number = i
    return chain


def _place_explorer(v: Version, fetch: explorer.Fetch, min_conf: int) -> None:
    state, height, err = explorer.locate(v.txid, fetch)
    if state == "error":
        v.state, v.detail = "error", f"could not ask the explorer: {err}"
        return
    if state != "mined":
        v.state, v.detail = ("fail", "the explorer does not know this transaction") if state == "unknown" else \
            ("pending", "not mined yet")
        return
    res = explorer.check(v.txid, height, "test", fetch)
    v.height, v.confirmations = height, res.confirmations
    if res.status == "error":
        v.state, v.detail = "error", f"could not ask the explorer: {res.error}"
    elif not res.ok:
        v.state, v.detail = "fail", explorer.why(res)
    elif int(res.confirmations or 0) < min_conf:
        v.state, v.detail = "pending", f"only {int(res.confirmations or 0)} of {min_conf} confirmations"
    else:
        v.state = "final"


def _place_memos(v: Version, memos: list, min_conf: int) -> None:
    want = memo.seal_memo(v.commitment, salted=v.salted, prev=v.replaces)
    hit = next((m for m in memos if m.txid == v.txid and memo.parse(m.memo).raw.strip() == want), None)
    if hit is None:
        v.state, v.detail = "fail", "that transaction's memo is not this version's seal (read with the viewing key)"
        return
    v.height, v.confirmations = hit.height, hit.confirmations
    if hit.height is None:
        v.state, v.detail = "pending", "not mined yet"
    elif int(hit.confirmations or 0) < min_conf:
        v.state, v.detail = "pending", f"only {int(hit.confirmations or 0)} of {min_conf} confirmations"
    else:
        v.state = "final"


def load(folder: Path, fetch: explorer.Fetch | None = None, min_conf: int = 10,
         memos: list | None = None) -> list[Version]:
    chain = _chain(folder)
    for v in chain:
        if memos is not None:
            _place_memos(v, memos, min_conf)
        else:
            _place_explorer(v, fetch or explorer.http_fetch, min_conf)
    for a, b in zip(chain, chain[1:]):
        if a.height is not None and b.height is not None and b.height < a.height and b.state == "final":
            b.state, b.detail = "fail", f"sealed in block {b.height}, before the version it replaces ({a.height})"
    return chain


def at(chain: list[Version], block: int) -> Version | None:
    """The last final version sealed in block ``block`` or earlier (None: no version yet)."""
    best = None
    for v in chain:
        if v.state == "final" and v.height is not None and v.height <= block:
            best = v
    return best


def report(folder: Path, chain: list[Version], block: int, source: str) -> tuple[list[str], int]:
    lines = [f"versions: {folder}", f"source: {source}"]
    for i, v in enumerate(chain):
        nxt = chain[i + 1] if i + 1 < len(chain) else None
        span = ""
        if v.state == "final":
            end = f"to block {nxt.height - 1}" if nxt and nxt.state == "final" and nxt.height else "on"
            span = f"in force from block {v.height} {end}"
        rep = f", replaces version {v.number - 1} (tx {v.replaces[:8]}…)" if v.replaces else ""
        lines.append(f"  version {v.number}  {v.name:<20} sha256 {v.commitment[:16]}…  tx {v.txid[:8]}…{v.txid[-4:]}"
                     f"  block {v.height or '-'}{rep}")
        lines.append(f"             {v.state.upper()}  " + (span or v.detail))
    bad = [v for v in chain if v.state in ("fail", "error")]
    if bad:
        lines.append(f"FAIL  {bad[0].name}: {bad[0].detail}")
        return lines, 2 if bad[0].state == "error" else 1
    v = at(chain, block)
    if v is None:
        first = chain[0]
        lines.append(f"at block {block}: NO VERSION YET (version 1 is sealed in block {first.height or '-'})")
        code = 1
    else:
        lines.append(f"at block {block}: VERSION {v.number} ({v.name})")
        lines.append(f"  {'salted commitment' if v.salted else 'sha256'} {v.commitment}")
        lines.append(f"  sealed in block {v.height}, tx {v.txid}")
        code = 0
    later = [x for x in chain if x.state == "pending"]
    if later:
        lines.append(f"note: {', '.join(x.name for x in later)} not final yet; it may take effect at a block"
                     " after its seal is final")
    lines.append("A seal shows a version existed no later than its block; that it was announced is up to the"
                 " publisher.")
    return lines, code


def run(folder: str, block: int, min_conf: int = 10, fetch: explorer.Fetch | None = None,
        memos: list | None = None) -> int:
    if block <= 0:
        raise ValueError("--block must be a positive block height")
    d = Path(folder)
    chain = load(d, fetch, min_conf, memos)
    source = ("viewing key: the sealer's own memos, read through the wallet" if memos is not None else
              f"explorer {explorer.EXPLORER_API['test']} (Zcash testnet); read-only: no wallet, no key, no node")
    lines, code = report(d, chain, block, source)
    print("\n".join(lines))
    return code
