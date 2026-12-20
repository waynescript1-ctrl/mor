"""``python -m mor scenarios``: fifteen questions a doubting verifier asks, each answered by running the attack.

Every scenario builds the situation it asks about (a changed file, a stranger's wallet, a forged receipt, a lying
explorer, ...) in a fresh temporary folder on the offline mock chain or against a recorded explorer answer, runs
the same ``python -m mor`` commands a verifier would, and compares the verdict and exit code with the expected
one. Nothing here touches the network. A scenario needing Node (the online checker in ``functions/``) is
reported SKIP, with the reason, when Node is not installed.

``--live`` adds three read-only checks against the public testnet explorer and the online checker; they are
reported SKIP (not PASS) when the network cannot be reached or ``MOR_NO_NETWORK=1`` is set.

The questions, the commands and the expected verdicts are listed in docs/SCENARIOS.md; tests/test_scenarios.py
runs each scenario as its own test.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import batchsend, explorer, hashing, memo, priority, rules
from .chain import ChainMemo, MockChain, mock_key
from .verify import find, key_fingerprint

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "explorer-975cd7e7.json"
SEAL2_TX = "975cd7e78cebe229555c619bd58ead0fc3c041286228846aee5b51a67562c080"
SEAL2_H = 4762217
SEAL2_HASH = "00000d28838a79076d0e6438e7f4c9636dced53c871ecb1b7f4f7460ebaae025"
INVENTED_TX = "ab" * 32
ONLINE_CHECKER = "https://mor-seal.pages.dev/api/check"


class Skip(Exception):
    """The scenario cannot run here (a missing tool, no network): reported SKIP with the reason, never PASS."""


@dataclass
class Scenario:
    n: int
    question: str
    expect: str
    commands: list[str]
    run: Callable[[Path], list[tuple[str, bool]]]
    live: bool = False


@dataclass
class Outcome:
    scenario: Scenario
    status: str                       # PASS, FAIL, SKIP
    checks: list[tuple[str, bool]] = field(default_factory=list)
    reason: str = ""


# --- helpers ---------------------------------------------------------------------------------------------------


def cli(*args: str) -> tuple[int, str]:
    """Run ``python -m mor ARGS`` in-process; (exit code, stdout + stderr)."""
    from .cli import main
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main([str(a) for a in args])
    return code, out.getvalue()


class Lab:
    """A sealer's mock wallet in a temporary folder."""

    def __init__(self, work: Path):
        self.work = work
        self.dir = work / "chain"
        self.chain = MockChain(self.dir)
        self.key = self.dir / "sealer.ufvk.txt"
        self.args = ("--chain", "mock", "--mock-dir", str(self.dir))

    def file(self, name: str, data: bytes) -> Path:
        p = self.work / name
        p.write_bytes(data)
        return p

    def seal(self, path: Path, *extra: str) -> dict:
        code, out = cli("seal", path, "--salt", *extra, *self.args)
        assert code == 0, out
        return json.loads(path.with_name(path.name + ".mor.json").read_text(encoding="utf-8"))

    def stranger(self) -> tuple[MockChain, Path]:
        key = mock_key()
        kf = self.work / f"stranger-{key[-6:]}.ufvk.txt"
        kf.write_text(key + "\n", encoding="ascii")
        return MockChain(self.dir, key=key), kf


def expect(checks: list, label: str, got: tuple[int, str], code: int, *words: str, absent: tuple[str, ...] = ()) -> None:
    rc, out = got
    ok = rc == code and all(w in out for w in words) and not any(w in out for w in absent)
    shown = ", ".join(words) if words else "-"
    checks.append((f"{label}: exit {rc} (want {code}), {shown}" + ("" if ok else f"\n          output: {out.strip()[:400]}"), ok))


def check(checks: list, label: str, ok: bool) -> None:
    checks.append((label, bool(ok)))


def _fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["urls"]


def stub(urls: dict, calls: list | None = None) -> explorer.Fetch:
    """A recorded explorer: known URLs answer as recorded, anything else is 404."""
    def fetch(url: str):
        if calls is not None:
            calls.append(url)
        if url not in urls:
            return 404, {"error": "not found"}
        st, body = urls[url]
        if isinstance(body, Exception):
            raise body
        return st, copy.deepcopy(body)
    return fetch


def explorer_run(*args, **kw) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = explorer.run(*args, **kw)
    return code, out.getvalue()


TX_URL = f"{explorer.EXPLORER_API['test']}/api/tx/{SEAL2_TX}"
BLOCK_URL = f"{explorer.EXPLORER_API['test']}/api/block/{SEAL2_H}"


# --- the fifteen scenarios ---------------------------------------------------------------------------------------


def s01_one_byte(work: Path) -> list:
    c: list = []
    lab = Lab(work)
    doc = lab.file("contract.txt", b"Rent: 250000 KZT a month, from 2027-01-01.\n")
    lab.seal(doc)
    rec = doc.with_name("contract.txt.mor.json")
    expect(c, "original", cli("verify", doc, "--ufvk-file", lab.key, "--receipt", rec, *lab.args), 0, "SEALED")
    b = bytearray(doc.read_bytes())
    b[6] ^= 0x01                                         # "250000" -> "350000": one bit of one byte
    doc.write_bytes(bytes(b))
    expect(c, "one byte changed", cli("verify", doc, "--ufvk-file", lab.key, "--receipt", rec, *lab.args), 1, "NOT FOUND")
    doc.write_bytes(bytes(b[:6]) + b"2" + bytes(b[7:]) + b"\n")   # bytes restored, one extra byte at the end
    expect(c, "one byte appended", cli("verify", doc, "--ufvk-file", lab.key, "--receipt", rec, *lab.args), 1, "NOT FOUND")
    return c


def s02_strangers_wallet(work: Path) -> list:
    c: list = []
    lab = Lab(work)
    doc = lab.file("diploma.md", b"Diploma: A. Student, grade A.\n")
    stranger, skey = lab.stranger()
    text = memo.seal_memo(hashing.commit_file(doc))
    stranger.seal(text)                                  # the stranger seals the document from their own wallet
    stranger.receive(text, key=lab.chain.key)            # and pays the organization's address with the same memo
    expect(c, "verify with the organization's key", cli("verify", doc, "--ufvk-file", lab.key, *lab.args), 1, "NOT FOUND")
    expect(c, "who: the organization's wallet", cli("who", doc, "--ufvk-file", lab.key, *lab.args), 1, "NOT CONFIRMED")
    fp = key_fingerprint(stranger.key)
    expect(c, "who: the stranger's own key names the stranger's wallet",
           cli("who", doc, "--ufvk-file", skey, *lab.args), 0, f"SEALED BY the wallet with viewing-key fingerprint {fp}")
    check(c, "the stranger's fingerprint is not the organization's", fp != key_fingerprint(lab.chain.key))
    return c


def s03_memo_other_hash(work: Path) -> list:
    c: list = []
    lab = Lab(work)
    a = lab.file("invoice-a.txt", b"Invoice A: 100 USD\n")
    b = lab.file("invoice-b.txt", b"Invoice B: 900 USD\n")
    ra = lab.seal(a)
    forged = dict(ra, file=b.name, commitment=hashing.commit_file(b, ra["salt"]))   # A's txid, B's hash
    fr = work / "invoice-b.forged.mor.json"
    fr.write_text(json.dumps(forged), encoding="utf-8")
    expect(c, "B with a receipt naming A's transaction (B never sealed)",
           cli("who", b, "--ufvk-file", lab.key, "--receipt", fr, *lab.args), 1, "NOT CONFIRMED")
    lab.seal(b)                                          # B sealed too, in its own later transaction
    rb = json.loads(b.with_name("invoice-b.txt.mor.json").read_text())
    expect(c, "B sealed elsewhere, receipt still names A's transaction",
           cli("who", b, "--ufvk-file", lab.key, "--receipt", b.with_name("invoice-b.txt.mor.json"), "--txid", ra["txid"],
               *lab.args), 1, "TRANSACTION DIFFERS")
    check(c, "the memo of A's transaction is A's hash, not B's",
          memo.parse(ra["memo"]).digest == ra["commitment"] != rb["commitment"])
    return c


def s04_same_seal_other_file(work: Path) -> list:
    c: list = []
    lab = Lab(work)
    d = work / "batch"
    d.mkdir()
    (d / "a.txt").write_bytes(b"Certificate of A\n")
    (d / "c.txt").write_bytes(b"Certificate of C\n")
    expect(c, "batch sealed", cli("batch", d, "--salt", "--proofs", work / "proofs", *lab.args), 0, "manifest")
    other = lab.file("b.txt", b"Certificate of B\n")
    pa = work / "proofs" / "a.txt.mor-proof.json"
    expect(c, "A with A's proof", cli("verify", d / "a.txt", "--proof", pa, "--ufvk-file", lab.key, *lab.args), 0, "SEALED")
    expect(c, "B with A's proof (offline)", cli("verify", other, "--proof", pa), 1, "NOT FOUND",
           "the batch proof does not match this file")
    expect(c, "B with A's proof and the key", cli("verify", other, "--proof", pa, "--ufvk-file", lab.key, *lab.args), 1,
           "NOT FOUND")
    single = lab.file("letter.txt", b"Letter 1\n")
    lab.seal(single)
    other2 = lab.file("letter2.txt", b"Letter 2\n")
    expect(c, "a single seal's receipt shown with another file",
           cli("verify", other2, "--ufvk-file", lab.key, "--receipt", single.with_name("letter.txt.mor.json"), *lab.args),
           1, "NOT FOUND")
    return c


def s05_salt_swapped(work: Path) -> list:
    c: list = []
    lab = Lab(work)
    doc = lab.file("thesis.txt", b"Thesis draft, chapter 1.\n")
    r = lab.seal(doc)
    expect(c, "the right salt", cli("verify", doc, "--ufvk-file", lab.key, "--salt", r["salt"], *lab.args), 0, "SEALED")
    expect(c, "another random salt", cli("verify", doc, "--ufvk-file", lab.key, "--salt", hashing.new_salt(), *lab.args),
           1, "NOT FOUND")
    other = lab.seal(lab.file("other.txt", b"other\n"))
    expect(c, "the salt of another sealed file", cli("verify", doc, "--ufvk-file", lab.key, "--salt", other["salt"],
                                                     *lab.args), 1, "NOT FOUND")
    expect(c, "no salt at all", cli("verify", doc, "--ufvk-file", lab.key, *lab.args), 1, "NOT FOUND")
    expect(c, "a malformed salt is refused, not guessed around",
           cli("verify", doc, "--ufvk-file", lab.key, "--salt", r["salt"][:-2], *lab.args), 2, "salt must be")
    return c


def s06_txid_unknown(work: Path) -> list:
    c: list = []
    calls: list = []
    f = stub(_fixture(), calls)
    expect(c, "check-explorer INVENTED --height H", explorer_run(INVENTED_TX, SEAL2_H, [], fetch=f, min_conf=1), 1,
           "FAIL", "the explorer does not know this transaction")
    expect(c, "check-explorer INVENTED (height from the explorer)", explorer_run(INVENTED_TX, None, [], fetch=f), 1,
           "NOT FOUND on Zcash testnet")
    n = len(calls)
    expect(c, "a malformed txid", explorer_run("not-a-txid", None, [], fetch=f), 2, "not a transaction id")
    check(c, "the malformed txid sent no request", len(calls) == n)
    lab = Lab(work)
    doc = lab.file("report.txt", b"Report\n")
    lab.seal(doc)
    expect(c, "who with a receipt naming an invented transaction",
           cli("who", doc, "--ufvk-file", lab.key, "--receipt", doc.with_name("report.txt.mor.json"), "--txid", INVENTED_TX,
               *lab.args), 1, "TRANSACTION DIFFERS")
    return c


def s07_few_confirmations(work: Path) -> list:
    c: list = []
    lab = Lab(work)
    doc = lab.file("bid.txt", b"Bid: 1000 units\n")
    lab.seal(doc)
    rec = doc.with_name("bid.txt.mor.json")
    expect(c, "1 confirmation, 3 needed", cli("verify", doc, "--ufvk-file", lab.key, "--receipt", rec, "--min-conf", "3",
                                              *lab.args), 1, "PENDING", absent=("SEALED  commitment",))
    lab.chain.mine(2)
    expect(c, "3 confirmations", cli("verify", doc, "--ufvk-file", lab.key, "--receipt", rec, "--min-conf", "3",
                                     *lab.args), 0, "SEALED")
    urls = _fixture()
    urls[TX_URL][1]["confirmations"] = 3
    expect(c, "explorer: 3 of 10 confirmations", explorer_run(SEAL2_TX, SEAL2_H, [], fetch=stub(urls), min_conf=10), 1,
           "PENDING", "not final yet")
    return c


def s08_backdated(work: Path) -> list:
    c: list = []
    lab = Lab(work)
    lab.chain.mine(20)
    d = work / "entries"
    d.mkdir()
    (d / "entry.txt").write_bytes(b"Competition entry\n")
    expect(c, "batch sealed", cli("batch", d, "--salt", "--proofs", work / "proofs", *lab.args), 0)
    h = lab.chain.tip()
    expect(c, "the answer is 'no later than', never 'since'",
           cli("verify", d / "entry.txt", "--proof", work / "proofs" / "entry.txt.mor-proof.json", "--ufvk-file", lab.key,
               *lab.args), 0, f"existed no later than block {h}", "not truth")
    expect(c, "deadline one block before the seal", cli("verify", d / "entry.txt", "--proof",
           work / "proofs" / "entry.txt.mor-proof.json", "--ufvk-file", lab.key, "--deadline-height", h - 1, *lab.args),
           1, "LATE")
    p = json.loads((work / "proofs" / "entry.txt.mor-proof.json").read_text())
    p["sealed"] = {"txid": p["txid"], "height": h - 10, "block_hash": lab.chain.block_hash(h - 10)}   # backdated claim
    forged = work / "entry.backdated.mor-proof.json"
    forged.write_text(json.dumps(p), encoding="utf-8")
    expect(c, "a proof claiming an earlier block, checked with the key",
           cli("verify", d / "entry.txt", "--proof", forged, "--ufvk-file", lab.key, *lab.args), 1, "REORGED",
           f"recorded at block {h - 10} and is now at block {h}")
    expect(c, "offline, the claim is labelled as the proof's claim",
           cli("verify", d / "entry.txt", "--proof", forged, "--deadline-height", h - 5), 0,
           "as the proof claims; confirm with --ufvk-file")
    expect(c, "explorer: a real seal claimed 7 blocks earlier",
           explorer_run(SEAL2_TX, SEAL2_H - 7, [], fetch=stub(_fixture()), min_conf=1), 1,
           f"it is in block {SEAL2_H}, not {SEAL2_H - 7} as stated")
    return c


def s09_two_seals(work: Path) -> list:
    c: list = []
    lab = Lab(work)
    doc = lab.file("minutes.txt", b"Board minutes, 2026-12-01\n")
    r1 = lab.seal(doc)
    h1 = lab.chain.tip()
    lab.chain.mine(5)
    t2 = lab.chain.seal(r1["memo"])                      # the same commitment sealed again, later
    rec = doc.with_name("minutes.txt.mor.json")
    expect(c, "verify", cli("verify", doc, "--ufvk-file", lab.key, "--receipt", rec, *lab.args), 0,
           "sealed 2 times; the earliest one counts", f"existed no later than block {h1}", f"tx {r1['txid']}")
    expect(c, "who with the receipt of the later seal", cli("who", doc, "--ufvk-file", lab.key, "--receipt", rec, "--txid", t2,
                                                            *lab.args), 0, "TRANSACTION MATCHES",
           f"earliest seal: tx {r1['txid']}, block {h1}")
    v2 = lab.file("minutes-v2.txt", b"Board minutes, 2026-12-01 (corrected)\n")
    r2 = lab.seal(v2, "--replaces", r1["txid"])
    expect(c, "version 2 names version 1", cli("verify", v2, "--ufvk-file", lab.key, "--receipt",
                                               v2.with_name("minutes-v2.txt.mor.json"), *lab.args), 0,
           "VERSION 2", f"replaces {r1['txid']}")
    expect(c, "version 1 stays genuine and says it was replaced",
           cli("verify", doc, "--ufvk-file", lab.key, "--receipt", rec, *lab.args), 0, "STATUS: SUPERSEDED",
           f"replaced by tx {r2['txid']}")
    return c


def s10_truncated_memo(work: Path) -> list:
    c: list = []
    lab = Lab(work)
    d = work / "pages"
    d.mkdir()
    for i in range(12):
        (d / f"page-{i:02}.txt").write_bytes(f"page {i}\n".encode())
    expect(c, "batch of 12 built (not sent)", cli("batch", d, "--salt", "--proofs", work / "proofs", "--dry-run",
                                                  *lab.args), 0)
    man = json.loads((work / "pages.mor-batch.json").read_text())
    full = man["memo"]                                   # MOR1|<root>|B12
    lab.chain.seal(full[:-1])                            # only the cut memo MOR1|<root>|B1 reaches the chain
    proof = work / "proofs" / "page-03.txt.mor-proof.json"
    expect(c, "cut memo B12 -> B1", cli("verify", d / "page-03.txt", "--proof", proof, "--ufvk-file", lab.key, *lab.args),
           1, "NOT FOUND")
    salted = memo.seal_memo(man["files"][0]["commitment"], salted=True)
    bad = []
    for text in (full, salted):
        whole = memo.parse(text).digest
        for i in range(len(text)):
            s = memo.parse(text[:i])
            if s.kind != "foreign" and s.digest != whole:
                bad.append(text[:i])
    check(c, f"no prefix of a seal memo names another hash ({len(full) + len(salted)} prefixes)", not bad)
    cut_in_hash = [memo.parse(full[:i]).kind for i in range(5, 5 + 64)]
    check(c, "a memo cut inside its hash is no seal at all", set(cut_in_hash) == {"foreign"})
    check(c, "a ZIP 302 non-text memo (0xF6...) is no seal", memo.parse(b"\xf6" + full.encode()).kind == "foreign")
    padded = full.encode() + b"\x00" * (512 - len(full))
    check(c, "the real 512-byte memo, NUL-padded, still parses", memo.parse(padded).digest == man["root"])
    lab.chain.seal(full)
    expect(c, "once the whole memo is on chain", cli("verify", d / "page-03.txt", "--proof", proof, "--ufvk-file", lab.key,
                                                     *lab.args), 0, "SEALED")
    return c


def _receipt(folder: Path, name: str, data: bytes, txid: str, salt: bool = True, replaces: str | None = None) -> dict:
    (folder / name).write_bytes(data)
    s = hashing.new_salt() if salt else None
    cm = hashing.commit_bytes(data, s)
    r = {"format": "mor-receipt/1", "file": name, "commitment": cm, "salted": bool(s), "salt": s,
         "memo": memo.seal_memo(cm, salted=bool(s), prev=replaces), "txid": txid, "replaces": replaces, "network": "test"}
    (folder / (name + ".mor.json")).write_text(json.dumps(r), encoding="utf-8")
    return r


def _cm(txid: str, text: str, height: int, tip: int = 1200) -> ChainMemo:
    return ChainMemo(txid, text, height, f"t{height}", tip - height + 1)


def s11_priority_rules(work: Path) -> list:
    c: list = []
    T = {k: (k * 64)[:64] for k in "123456"}
    rd = work / "rules"
    rd.mkdir()
    v1 = _receipt(rd, "rules-v1.md", b"Reward: 500 USD\n", T["1"], salt=False)
    v2 = _receipt(rd, "rules-v2.md", b"Reward: 300 USD\n", T["2"], salt=False, replaces=T["1"])
    memos = [_cm(T["1"], v1["memo"], 1000), _cm(T["2"], v2["memo"], 1050)]
    chain = rules.load(rd, memos=memos, min_conf=1)
    check(c, "rules-at 1020 -> version 1, 1060 -> version 2",
          rules.at(chain, 1020).name == "rules-v1.md" and rules.at(chain, 1060).name == "rules-v2.md")
    check(c, "rules-at before version 1 -> none", rules.at(chain, 999) is None)

    def refused(edit, why: str) -> None:
        d = work / f"rules-{len(c)}"
        shutil.copytree(rd, d)
        edit(d)
        try:
            ch = rules.load(d, memos=memos2 if why == "early" else memos, min_conf=1)
            ok = any(v.state == "fail" for v in ch)
            check(c, f"{why}: a version fails ({'; '.join(v.detail for v in ch if v.state == 'fail')})", ok)
        except rules.RulesError as e:
            check(c, f"{why}: refused ({e})", True)

    memos2 = [_cm(T["1"], v1["memo"], 1000), _cm(T["2"], v2["memo"], 990)]
    refused(lambda d: (d / "rules-v1.md").write_bytes(b"Reward: 5000 USD\n"), "version 1 edited after sealing")

    def swap_replaces(d: Path) -> None:
        r = json.loads((d / "rules-v2.md.mor.json").read_text())
        r["replaces"] = T["5"]
        (d / "rules-v2.md.mor.json").write_text(json.dumps(r))
    refused(swap_replaces, "receipt's 'replaces' differs from its memo")

    def other_tx(d: Path) -> None:
        r = json.loads((d / "rules-v2.md.mor.json").read_text())
        r["txid"] = T["6"]
        (d / "rules-v2.md.mor.json").write_text(json.dumps(r))
    memos.append(_cm(T["6"], memo.seal_memo("ee" * 32), 1010))
    refused(other_tx, "version 2's receipt names another transaction of the wallet")
    refused(lambda d: None, "early")

    pd = work / "reports"
    pd.mkdir()
    r1 = _receipt(pd, "report-1.md", b"XSS in /login\n", T["3"])
    r2 = _receipt(pd, "report-2.md", b"XSS in /login (same bug)\n", T["4"])
    old = _cm(T["5"], memo.seal_memo("dd" * 32), 900)    # an older, unrelated seal of the second reporter's wallet
    pm = [_cm(T["3"], r1["memo"], 1100), _cm(T["4"], r2["memo"], 1110), old]
    got = {r.name: r.verdict for r in priority.evaluate(pd, memos=pm, min_conf=1)}
    check(c, f"honest: {got}", got == {"report-1.md": "FIRST", "report-2.md": "SECOND"})
    rp = json.loads((pd / "report-2.md.mor.json").read_text())
    rp["txid"] = T["5"]                                  # report 2 claims the older transaction to come first
    (pd / "report-2.md.mor.json").write_text(json.dumps(rp))
    reps = {r.name: r for r in priority.evaluate(pd, memos=pm, min_conf=1)}
    check(c, f"report 2 claims an older transaction: {reps['report-2.md'].verdict} ({reps['report-2.md'].detail})",
          reps["report-2.md"].verdict == "FAIL" and reps["report-1.md"].verdict == "FIRST")
    rp["txid"] = T["3"]                                  # ... or report 1's transaction
    (pd / "report-2.md.mor.json").write_text(json.dumps(rp))
    got = {r.name: r.verdict for r in priority.evaluate(pd, memos=pm, min_conf=1)}
    check(c, f"report 2 copies report 1's transaction: {got}", got == {"report-1.md": "FAIL", "report-2.md": "FAIL"})
    return c


def s12_batch_send_swap(work: Path) -> list:
    c: list = []
    lab = Lab(work)
    d = work / "diplomas"
    d.mkdir()
    keys = {}
    for i in range(1, 4):
        (d / f"diploma-{i}.md").write_bytes(f"Diploma {i}: grade B\n".encode())
        keys[f"diploma-{i}.md"] = work / f"grad{i}.ufvk.txt"
        keys[f"diploma-{i}.md"].write_text(mock_key() + "\n", encoding="ascii")
    rec = work / "recipients.json"
    rec.write_text(json.dumps({n: k.read_text().strip() for n, k in keys.items()}), encoding="utf-8")
    expect(c, "batch-send", cli("batch-send", d, "--to", rec, "--salt", "--proofs", work / "proofs", *lab.args), 0)
    expect(c, "seal list exported", cli("export", "--ufvk-file", lab.key, "-o", work / "seals.json", *lab.args), 0)
    salt2 = json.loads((work / "proofs" / "diploma-2.md.mor-proof.json").read_text())["salt"]
    k2 = keys["diploma-2.md"]
    inbox = ("--inbox", k2, "--seals", work / "seals.json", *lab.args)
    expect(c, "graduate 2, own diploma, own wallet", cli("verify", d / "diploma-2.md", "--salt", salt2, *inbox), 0,
           "IN BATCH", "SEALED")
    forged = lab.file("diploma-2.forged.md", b"Diploma 2: grade A\n")
    expect(c, "diploma 2 with the grade changed", cli("verify", forged, "--salt", salt2, *inbox), 1, "NOT FOUND")
    expect(c, "diploma 2 checked in graduate 1's wallet",
           cli("verify", d / "diploma-2.md", "--salt", salt2, "--inbox", keys["diploma-1.md"], *lab.args), 1, "NOT FOUND")
    # the forger builds a batch around the changed diploma and sends graduate 2 a proof memo from their own wallet
    leaves = [hashing.commit_bytes(b"x1", hashing.new_salt()), hashing.commit_file(forged, salt2),
              hashing.commit_bytes(b"x3", hashing.new_salt())]
    root = hashing.merkle_root(leaves)
    pm = batchsend.proof_memo(root, 1, 3, hashing.merkle_path(leaves, 1))
    forger, _ = lab.stranger()
    forger.send_many(memo.batch_memo(root, 3), [{"address": k2.read_text().strip(), "memo": pm, "amount_zat": 1000}])
    expect(c, "the forger's own proof memo for the changed diploma", cli("verify", forged, "--salt", salt2, *inbox), 1,
           "IN BATCH", "NOT SEALED")
    return c


def s13_other_viewing_key(work: Path) -> list:
    c: list = []
    lab = Lab(work)
    doc = lab.file("statement.csv", b"date,amount\n2026-12-01,100\n")
    r = lab.seal(doc)
    _, other = lab.stranger()
    expect(c, "verify with another wallet's key", cli("verify", doc, "--ufvk-file", other, "--salt", r["salt"], *lab.args),
           1, "NOT FOUND")
    fp = key_fingerprint(other.read_text().strip())
    expect(c, "who names the key that was actually used", cli("who", doc, "--ufvk-file", other, "--salt", r["salt"],
                                                              *lab.args), 1, "NOT CONFIRMED", fp)
    sk = work / "spending.txt"
    sk.write_text("secret-extended-key-test1qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq\n", encoding="ascii")
    expect(c, "a spending key handed over as the 'viewing key'", cli("verify", doc, "--ufvk-file", sk, *lab.args), 2,
           "looks like a spending key")
    seed = work / "seed.txt"
    seed.write_text(" ".join(["abandon"] * 23 + ["art"]) + "\n", encoding="ascii")
    expect(c, "a seed phrase", cli("verify", doc, "--ufvk-file", seed, *lab.args), 2, "looks like a spending key")
    expect(c, "the organization's key", cli("verify", doc, "--ufvk-file", lab.key, "--salt", r["salt"], *lab.args), 0,
           "SEALED")
    return c


def s14_lying_explorer(work: Path) -> list:
    c: list = []

    def run(edit=None, recorded=SEAL2_HASH):
        urls = _fixture()
        if edit:
            edit(urls)
        return explorer_run(SEAL2_TX, SEAL2_H, [], fetch=stub(urls), min_conf=10, block_hash=recorded)

    expect(c, "the recorded answer", run(), 0, "MATCH")

    def other_chain(u):                                  # the explorer serves another chain, consistently
        u[TX_URL][1]["blockHash"] = u[BLOCK_URL][1]["hash"] = "00000f" + "e" * 58
    expect(c, "another block at that height than the seal list recorded", run(other_chain), 1, "REORGED")

    def other_tx(u):
        u[TX_URL][1]["txid"] = INVENTED_TX
    expect(c, "the answer is about another transaction", run(other_tx), 2, "ERROR")

    def not_listed(u):
        u[BLOCK_URL][1]["transactions"] = [{"txid": INVENTED_TX}, {"txid": "cd" * 32}]
    expect(c, "the block does not list the transaction", run(not_listed), 1, "FAIL", "the block does not match")

    def moved(u):
        u[TX_URL][1]["blockHeight"] = str(SEAL2_H + 3)
    expect(c, "the transaction moved to another block", run(moved), 1, f"it is in block {SEAL2_H + 3}")

    def half_lie(u):
        u[TX_URL][1]["blockHash"] = "00000f" + "e" * 58
    expect(c, "tx and block answers disagree on the block hash", run(half_lie), 1, "FAIL")

    def unmined(u):
        u[TX_URL][1].update(blockHeight=None, status="pending")
    expect(c, "the transaction is said to be unmined", run(unmined), 1, "not mined")

    def garbage(u):
        u[TX_URL] = [200, None]
    expect(c, "a non-JSON answer", run(garbage), 2, "ERROR")

    def fake_listed(u):                                  # the limit: a lie that copies the real block hash
        u[TX_URL.replace(SEAL2_TX, INVENTED_TX)] = [200, dict(u[TX_URL][1], txid=INVENTED_TX)]
        u[BLOCK_URL][1]["transactions"] = [{"txid": SEAL2_TX}, {"txid": INVENTED_TX}]
    urls = _fixture()
    fake_listed(urls)
    rc, out = explorer_run(INVENTED_TX, SEAL2_H, [], fetch=stub(urls), min_conf=10, block_hash=SEAL2_HASH)
    check(c, "LIMIT (stated in mor/explorer.py and the README): an explorer that lies consistently, with the real "
             f"block hash, is believed (exit {rc}); the viewing-key check (`mor verify --chain zecd`) does not use it",
          rc == 0)
    return c


_API_SCRIPT = r"""
import { handle } from "%s";
const H = "ab".repeat(32);
const calls = [];
const fetch = async (u) => { calls.push(u); return { ok: false, status: 599, json: async () => null }; };
const base = "https://mor-seal.pages.dev";
const cases = [
  ["GET", "/api/check", null],
  ["GET", "/api/check?txid=xyz", null],
  ["GET", "/api/check?txid=" + H.slice(1), null],
  ["GET", "/api/check?txid=" + H + "&height=-5", null],
  ["GET", "/api/check?txid=" + H + "&height=1e9", null],
  ["GET", "/api/check?txid=" + H + "&height=4762217.5", null],
  ["GET", "/api/check?txid=" + H + "&min_conf=abc", null],
  ["GET", "/api/check?sha256=%%3Cscript%%3Ealert(1)%%3C/script%%3E&format=html", null],
  ["GET", "/api/check?txid=../../etc/passwd", null],
  ["POST", "/api/check", "not json"],
  ["POST", "/api/check", "[1,2,3]"],
  ["POST", "/api/check", "null"],
  ["POST", "/api/check", JSON.stringify({ txid: [H] })],
  ["POST", "/api/check", JSON.stringify({ sha256: H, proof: "x" })],
  ["POST", "/api/check", JSON.stringify({ sha256: H, proof: { format: "mor-proof/2" } })],
  ["POST", "/api/check", JSON.stringify({ sha256: H, proof: { format: "mor-proof/1", commitment: H, index: "0", size: "x", path: "zz", root: H } })],
  ["POST", "/api/check", JSON.stringify({ sha256: H, proof: { format: "mor-proof/1", commitment: H, index: 0, size: 2, path: ["<b>"], root: H } })],
  ["POST", "/api/check", JSON.stringify({ sha256: H, proof: { format: "mor-proof/1", commitment: H, index: 5, size: 2, path: [H], root: H } })],
  ["POST", "/api/check", "{" + " ".repeat(70 * 1024) + "}"],
  ["POST", "/api/check", JSON.stringify({ __proto__: { txid: H }, height: "1" })],
  ["PUT", "/api/check", "{}"],
  ["DELETE", "/api/check?txid=" + H, null],
  ["GET", "/api/nothing", null],
  ["GET", "/api/health/../check?txid=xyz", null],
];
const out = [];
for (const [method, path, body] of cases) {
  const req = new Request(base + path, { method, body: body === null ? undefined : body,
    headers: { "content-type": "application/json", accept: path.includes("format=html") ? "text/html" : "application/json" } });
  const before = calls.length;
  const res = await handle(req, { fetchFn: fetch });
  const text = await res.text();
  let json = null; try { json = JSON.parse(text); } catch {}
  out.push({ method, path: path.slice(0, 80), body: body === null ? null : body.slice(0, 60), status: res.status, verdict: json ? json.verdict ?? null : null,
             ok: json ? json.ok : null, html: !json, raw: text.includes("<script>"), requests: calls.length - before });
}
console.log(JSON.stringify(out));
"""


def s15_api_garbage(work: Path) -> list:
    c: list = []
    node = shutil.which("node")
    if not node:
        raise Skip("node is not installed (the online checker is JavaScript: functions/_lib/check.js)")
    script = work / "api_garbage.mjs"
    script.write_text(_API_SCRIPT % (ROOT / "functions" / "_lib" / "check.js").as_uri(), encoding="utf-8")
    r = subprocess.run([node, str(script)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    if r.returncode != 0:
        check(c, f"node ran the script: {r.stderr.strip()[-400:]}", False)
        return c
    rows = json.loads(r.stdout.strip().splitlines()[-1])
    for row in rows:
        label = f"{row['method']} {row['path'][:60]}" + (f" {row['body'][:60]}" if row["body"] else "")
        refused = row["status"] in (400, 404) and row["ok"] in (False, None)
        not_in_batch = row["status"] == 200 and row["verdict"] == "NOT IN BATCH" and row["ok"] is False
        ok = (refused or not_in_batch) and row["requests"] == 0 and not row["raw"]
        check(c, f"{label} -> HTTP {row['status']} {row['verdict'] or ('html page' if row['html'] else '')}, "
                 f"{row['requests']} explorer request(s)", ok)
    return c


# --- live (opt-in) -----------------------------------------------------------------------------------------------


def _network() -> str | None:
    """None if the explorer answers, else the reason it is skipped."""
    if os.environ.get("MOR_NO_NETWORK"):
        return "MOR_NO_NETWORK is set"
    try:
        req = urllib.request.Request(f"{explorer.EXPLORER_API['test']}/api/blockchain-info",
                                     headers={"User-Agent": "mor-check"})
        with urllib.request.urlopen(req, timeout=8) as r:
            return None if r.status == 200 else f"the explorer answered HTTP {r.status}"
    except OSError as e:
        return f"the explorer cannot be reached ({e.__class__.__name__})"


def live_unknown_tx(work: Path) -> list:
    c: list = []
    expect(c, "the real explorer, an invented transaction", explorer_run(INVENTED_TX, None, []), 1,
           "NOT FOUND on Zcash testnet")
    return c


def live_recorded_block(work: Path) -> list:
    c: list = []
    expect(c, "the real explorer agrees with the recorded fixture", explorer_run(SEAL2_TX, SEAL2_H, [], min_conf=10,
                                                                                  block_hash=SEAL2_HASH), 0, "MATCH")
    return c


def live_api_garbage(work: Path) -> list:
    c: list = []
    try:
        req = urllib.request.Request(f"{ONLINE_CHECKER}?txid=xyz", headers={"User-Agent": "mor-check",
                                                                          "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            status, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, body = e.code, e.read()
    except OSError as e:
        raise Skip(f"{ONLINE_CHECKER} cannot be reached ({e.__class__.__name__})")
    try:
        doc = json.loads(body)
    except ValueError:
        doc = {}
    check(c, f"GET {ONLINE_CHECKER}?txid=xyz -> HTTP {status} {doc.get('verdict')}", status == 400
          and doc.get("verdict") == "BADINPUT")
    return c


SCENARIOS = [
    Scenario(1, "The file was changed by one byte after it was sealed.", "NOT FOUND, exit 1",
             ["python -m mor verify contract.txt --ufvk-file sealer.ufvk.txt --receipt contract.txt.mor.json"], s01_one_byte),
    Scenario(2, "The seal was made from someone else's wallet.", "NOT FOUND / NOT CONFIRMED, exit 1",
             ["python -m mor verify diploma.md --ufvk-file org.ufvk.txt", "python -m mor who diploma.md --ufvk-file org.ufvk.txt"],
             s02_strangers_wallet),
    Scenario(3, "The receipt names a transaction whose memo carries another hash.", "NOT CONFIRMED / TRANSACTION DIFFERS, exit 1",
             ["python -m mor who invoice-b.txt --ufvk-file org.ufvk.txt --receipt invoice-b.forged.mor.json"],
             s03_memo_other_hash),
    Scenario(4, "A real seal (receipt or batch proof) is shown with a different file.", "NOT FOUND, exit 1",
             ["python -m mor verify b.txt --proof a.txt.mor-proof.json",
              "python -m mor verify letter2.txt --ufvk-file org.ufvk.txt --receipt letter.txt.mor.json"], s04_same_seal_other_file),
    Scenario(5, "The salt was swapped.", "NOT FOUND, exit 1; a malformed salt: error, exit 2",
             ["python -m mor verify thesis.txt --ufvk-file org.ufvk.txt --salt OTHER_SALT"], s05_salt_swapped),
    Scenario(6, "The transaction id does not exist.", "FAIL / NOT FOUND, exit 1; malformed: exit 2, no request",
             ["python -m mor check-explorer abab...ab --height 4762217", "python -m mor who report.txt --ufvk-file org.ufvk.txt --txid abab...ab"],
             s06_txid_unknown),
    Scenario(7, "The seal has too few confirmations.", "PENDING, exit 1; SEALED once final",
             ["python -m mor verify bid.txt --ufvk-file org.ufvk.txt --receipt bid.txt.mor.json --min-conf 3"], s07_few_confirmations),
    Scenario(8, "Backdating: did the file exist before the block? Can a proof claim an earlier block?",
             "'no later than block H' only; LATE; REORGED for a backdated claim, exit 1",
             ["python -m mor verify entry.txt --proof entry.backdated.mor-proof.json --ufvk-file org.ufvk.txt",
              "python -m mor check-explorer 975cd7e7... --height 4762210"], s08_backdated),
    Scenario(9, "The same file was sealed twice: which seal counts?", "the earliest; a newer version is VERSION 2",
             ["python -m mor verify minutes.txt --ufvk-file org.ufvk.txt --receipt minutes.txt.mor.json"], s09_two_seals),
    Scenario(10, "The memo is cut short.", "NOT FOUND, exit 1; a cut never names another hash",
             ["python -m mor verify page-03.txt --proof page-03.txt.mor-proof.json --ufvk-file org.ufvk.txt"], s10_truncated_memo),
    Scenario(11, "priority / rules-at: a receipt is swapped to come first or to change which rules applied.",
             "FAIL or refused; honest reports FIRST/SECOND",
             ["python -m mor priority reports --ufvk-file org.ufvk.txt", "python -m mor rules-at rules --block N --ufvk-file org.ufvk.txt"],
             s11_priority_rules),
    Scenario(12, "batch-send: one file of the batch was swapped.", "NOT FOUND / NOT SEALED, exit 1",
             ["python -m mor verify diploma-2.forged.md --salt S --inbox grad2.ufvk.txt --seals seals.json"], s12_batch_send_swap),
    Scenario(13, "The viewing key belongs to another wallet (or is a spending key).", "NOT FOUND / NOT CONFIRMED, exit 1; spending key refused, exit 2",
             ["python -m mor verify statement.csv --ufvk-file other.ufvk.txt --salt S"], s13_other_viewing_key),
    Scenario(14, "check-explorer against a tampered explorer answer.", "REORGED / FAIL / ERROR; the limit is stated",
             ["python -m mor check-explorer 975cd7e7... --height 4762217 (recorded block hash from the seal list)"], s14_lying_explorer),
    Scenario(15, "The public /api/check is sent garbage.", "HTTP 400 BADINPUT (404 for other routes), no explorer request, nothing unescaped",
             ["curl 'https://mor-seal.pages.dev/api/check?txid=xyz'"], s15_api_garbage),
]

LIVE = [
    Scenario(6, "LIVE: the real explorer and an invented transaction id.", "NOT FOUND, exit 1",
             ["python -m mor check-explorer abab...ab"], live_unknown_tx, live=True),
    Scenario(14, "LIVE: the real explorer gives the block the fixture recorded.", "MATCH, exit 0",
             ["python -m mor check-explorer 975cd7e7... --height 4762217 --block-hash 00000d28..."], live_recorded_block, live=True),
    Scenario(15, "LIVE: the deployed /api/check refuses garbage.", "HTTP 400 BADINPUT",
             ["curl 'https://mor-seal.pages.dev/api/check?txid=xyz'"], live_api_garbage, live=True),
]


def run_one(s: Scenario) -> Outcome:
    with tempfile.TemporaryDirectory(prefix=f"mor-s{s.n:02}-") as tmp:
        try:
            checks = s.run(Path(tmp))
        except Skip as e:
            return Outcome(s, "SKIP", reason=str(e))
        except Exception as e:                           # a crash is a failure, never a pass
            return Outcome(s, "FAIL", [(f"crashed: {e.__class__.__name__}: {e}", False)])
    return Outcome(s, "PASS" if checks and all(ok for _, ok in checks) else "FAIL", checks)


def main(live: bool = False, only: list[int] | None = None, verbose: bool = False) -> int:
    todo = [s for s in SCENARIOS if not only or s.n in only]
    results = []
    print(f"{len(todo)} trap questions, each attack run offline (mock chain, recorded explorer answers)\n")
    for s in todo:
        o = run_one(s)
        results.append(o)
        _print(o, verbose)
    passed = sum(o.status == "PASS" for o in results)
    skipped = [o for o in results if o.status == "SKIP"]
    failed = [o for o in results if o.status == "FAIL"]
    ran = len(results) - len(skipped)
    line = f"{passed}/{ran} PASS" + (f", {len(skipped)} SKIP" if skipped else "") + (f", {len(failed)} FAIL" if failed else "")
    live_line = ""
    if live:
        print("\nlive checks (read-only: the public testnet explorer and the online checker)\n")
        why = _network()
        lp = ls = lf = 0
        for s in LIVE:
            if only and s.n not in only:
                continue
            o = Outcome(s, "SKIP", reason=why) if why else run_one(s)
            _print(o, verbose)
            lp, ls, lf = lp + (o.status == "PASS"), ls + (o.status == "SKIP"), lf + (o.status == "FAIL")
            failed += [o] if o.status == "FAIL" else []
        live_line = f"; live: {lp} PASS" + (f", {ls} SKIP" if ls else "") + (f", {lf} FAIL" if lf else "")
    else:
        live_line = f"; live: {len(LIVE)} not run (add --live; skipped without network)"
    print(f"\n{line} (offline){live_line}")
    return 1 if failed else 0


def _print(o: Outcome, verbose: bool) -> None:
    s = o.scenario
    tag = f"L{s.n:02}" if s.live else f"S{s.n:02}"
    print(f"{tag}  {o.status:<4}  {s.question}")
    print(f"           expected: {s.expect}")
    if o.status == "SKIP":
        print(f"           skipped: {o.reason}")
        return
    for text, ok in o.checks:
        if verbose or not ok or o.status == "FAIL":
            print(f"        {'ok  ' if ok else 'FAIL'}  {text}")
    if not verbose and o.status == "PASS":
        print(f"           {len(o.checks)} checks ok")
