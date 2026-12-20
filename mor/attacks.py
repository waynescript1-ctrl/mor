"""``python -m mor attacks``: named tampering tricks against Mör's own verify, every lie caught, no honest file accused.

Each trick builds its case on the offline mock chain in a fresh temporary folder (single seals with a receipt,
a batch of files with Merkle inclusion proofs, a second department's wallet) and runs the same
``python -m mor verify`` / ``who`` commands a verifier would. An attack counts as CAUGHT only if the verifier
says so (NOT FOUND / NOT CONFIRMED / REORGED / SUPERSEDED, exit 1 where it is a rejection); an honest case counts
as OK only if it still verifies (SEALED, exit 0). Errors (exit 2) and crashes are failures, never a pass.

A randomized run follows: N random files sealed as one batch must all verify with their own proofs, and N
single-byte edits of them (random position, random bit, fixed seed) must all be caught.

Exit 0 only if every attack is caught and no honest case is flagged.
"""

from __future__ import annotations

import json
import random
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import hashing, memo
from .scenarios import INVENTED_TX, Lab, cli

DEFAULT_N = 32
DEFAULT_SEED = 20261220


@dataclass
class Trick:
    name: str
    honest: bool
    expect: str
    run: Callable[["Bench"], tuple[int, str]]
    ok: Callable[[int, str], bool]


def rejected(*words: str) -> Callable[[int, str], bool]:
    return lambda rc, out: rc == 1 and all(w in out for w in words)


def accepted(*words: str) -> Callable[[int, str], bool]:
    return lambda rc, out: rc == 0 and "SEALED" in out and all(w in out for w in words)


class Bench:
    """One sealer (department A) with single seals and a sealed batch; a second department (B) with its own key."""

    def __init__(self, work: Path):
        self.work = work
        self.lab = lab = Lab(work)
        self.key = lab.key
        self.args = lab.args
        self.doc = lab.file("order-17.txt", b"Order 17: transfer plot 4 to the city, 12 500 000 KZT.\n")
        self.rec = lab.seal(self.doc)
        self.other = lab.file("order-18.txt", b"Order 18: repair school roof, 3 200 000 KZT.\n")
        self.other_rec = lab.seal(self.other)
        self.batch = work / "certs"
        self.batch.mkdir()
        self.names = [f"cert-{i}.txt" for i in range(1, 6)]
        for i, n in enumerate(self.names, 1):
            (self.batch / n).write_bytes(f"Certificate {i}: course passed, grade {'ABCDE'[i - 1]}.\n".encode())
        code, out = cli("batch", self.batch, "--salt", "--proofs", work / "proofs", *self.args)
        assert code == 0, out
        self.proofs = work / "proofs"
        self.n = 0

    # helpers -------------------------------------------------------------------------------------------------

    def path(self, name: str) -> Path:
        self.n += 1
        d = self.work / f"case-{self.n:02}"
        d.mkdir()
        return d / name

    def copy(self, src: Path, name: str | None = None, data: bytes | None = None) -> Path:
        p = self.path(name or src.name)
        p.write_bytes(src.read_bytes() if data is None else data)
        return p

    def proof(self, name: str) -> dict:
        return json.loads((self.proofs / f"{name}.mor-proof.json").read_text(encoding="utf-8"))

    def write_json(self, name: str, doc: dict) -> Path:
        p = self.path(name)
        p.write_text(json.dumps(doc), encoding="utf-8")
        return p

    def verify(self, f: Path, *extra) -> tuple[int, str]:
        return cli("verify", f, "--ufvk-file", self.key, *extra, *self.args)

    def verify_receipt(self, f: Path, receipt: Path | None = None) -> tuple[int, str]:
        return self.verify(f, "--receipt", receipt or self.doc.with_name(self.doc.name + ".mor.json"))

    def verify_proof(self, f: Path, proof: Path | dict) -> tuple[int, str]:
        if isinstance(proof, dict):
            proof = self.write_json("forged.mor-proof.json", proof)
        return self.verify(f, "--proof", proof)

    def forged_tree(self, names: list[str], target: str, extra: Path | None = None) -> dict:
        """The forger's own Merkle tree over these batch files (+ an outsider), with a proof for ``target``."""
        leaves, salts = [], []
        for n in names:
            p = self.proof(n)
            leaves.append(p["commitment"])
            salts.append(p["salt"])
        if extra is not None:
            s = hashing.new_salt()
            names = names + [extra.name]
            leaves.append(hashing.commit_file(extra, s))
            salts.append(s)
        i = names.index(target)
        root = hashing.merkle_root(leaves)
        return {"format": "mor-proof/1", "file": target, "commitment": leaves[i], "salt": salts[i], "index": i,
                "size": len(leaves), "path": hashing.merkle_path(leaves, i), "root": root,
                "memo": memo.batch_memo(root, len(leaves)), "txid": self.proof(self.names[0])["txid"]}


# --- the tricks --------------------------------------------------------------------------------------------------


def t_original(b: Bench):
    return b.verify_receipt(b.doc)


def t_renamed(b: Bench):
    return b.verify_receipt(b.copy(b.doc, "final-FINAL (2).txt"))


def t_moved_batch_member(b: Bench):
    return b.verify_proof(b.copy(b.batch / "cert-3.txt", "my-certificate.txt"), b.proofs / "cert-3.txt.mor-proof.json")


def t_batch_member(b: Bench):
    return b.verify_proof(b.batch / "cert-5.txt", b.proofs / "cert-5.txt.mor-proof.json")


def t_resealed_later(b: Bench):
    b.lab.chain.mine(3)
    later = b.lab.chain.seal(b.rec["memo"])               # the same commitment sent again, 4 blocks later
    b.lab.chain.mine(1)
    rc, out = b.verify_receipt(b.doc)
    first = f"tx {b.rec['txid']}" in out and f"tx {later}" not in out.split("sealed 2 times")[0]
    return rc, out + "\n[the first seal is the one shown]" * first


def t_one_byte(b: Bench):
    data = bytearray(b.doc.read_bytes())
    data[data.index(b"12 500")] = ord("9")                # 12 500 000 -> 92 500 000
    return b.verify_receipt(b.copy(b.doc, data=bytes(data)))


def t_one_bit(b: Bench):
    data = bytearray(b.doc.read_bytes())
    data[0] ^= 0x20                                       # "Order" -> "order"
    return b.verify_receipt(b.copy(b.doc, data=bytes(data)))


def t_truncated(b: Bench):
    return b.verify_receipt(b.copy(b.doc, data=b.doc.read_bytes()[:-1]))


def t_appended(b: Bench):
    return b.verify_receipt(b.copy(b.doc, data=b.doc.read_bytes() + b" "))


def t_crlf(b: Bench):
    return b.verify_receipt(b.copy(b.doc, data=b.doc.read_bytes().replace(b"\n", b"\r\n")))


def t_emptied(b: Bench):
    return b.verify_receipt(b.copy(b.doc, data=b""))


def t_swapped_file(b: Bench):
    return b.verify_receipt(b.copy(b.other, b.doc.name))  # order 18 shown under order 17's name and receipt


def t_wrong_salt(b: Bench):
    return b.verify(b.doc, "--salt", b.other_rec["salt"])


def t_wrong_department(b: Bench):
    stranger, _ = b.lab.stranger()                        # department B seals A's (changed) order from B's wallet
    f = b.copy(b.doc, data=b.doc.read_bytes().replace(b"12 500 000", b"1 250 000"))
    s = hashing.new_salt()
    stranger.seal(memo.seal_memo(hashing.commit_file(f, s), salted=True))
    return b.verify(f, "--salt", s)


def t_forged_receipt(b: Bench):
    f = b.copy(b.doc, data=b.doc.read_bytes().replace(b"plot 4", b"plot 9"))
    forged = dict(b.rec, commitment=hashing.commit_file(f, b.rec["salt"]))
    forged["memo"] = memo.seal_memo(forged["commitment"], salted=True)     # memo text forged, real txid kept
    r = b.write_json("forged.mor.json", forged)
    return cli("who", f, "--ufvk-file", b.key, "--receipt", r, *b.args)


def t_wrong_txid(b: Bench):
    return cli("who", b.doc, "--ufvk-file", b.key, "--receipt", b.doc.with_name(b.doc.name + ".mor.json"),
               "--txid", b.other_rec["txid"], *b.args)


def t_invented_txid(b: Bench):
    return cli("who", b.doc, "--ufvk-file", b.key, "--receipt", b.doc.with_name(b.doc.name + ".mor.json"),
               "--txid", INVENTED_TX, *b.args)


def t_replayed_old_version(b: Bench):
    v2 = b.lab.file("order-17-v2.txt", b"Order 17 (corrected): transfer plot 4 to the city, 10 000 000 KZT.\n")
    b.lab.seal(v2, "--replaces", b.rec["txid"])
    return b.verify_receipt(b.doc)                        # version 1 presented as the order in force


def t_backdated(b: Bench):
    p = b.proof("cert-2.txt")
    h = b.lab.chain.tip()
    b.lab.chain.mine(12)
    p["sealed"] = {"txid": p["txid"], "height": h - 1, "block_hash": b.lab.chain.block_hash(h - 1)}
    return b.verify_proof(b.batch / "cert-2.txt", p)


def t_batch_byte(b: Bench):
    f = b.batch / "cert-1.txt"
    return b.verify_proof(b.copy(f, data=f.read_bytes().replace(b"grade A", b"grade A+")),
                          b.proofs / "cert-1.txt.mor-proof.json")


def t_other_leaf_proof(b: Bench):
    return b.verify_proof(b.batch / "cert-4.txt", b.proofs / "cert-1.txt.mor-proof.json")


def t_other_leaf_salt(b: Bench):
    p = b.proof("cert-1.txt")                             # cert-1's proof, cert-4's file with cert-4's salt
    p["salt"] = b.proof("cert-4.txt")["salt"]
    return b.verify_proof(b.batch / "cert-4.txt", p)


def t_index_moved(b: Bench):
    p = b.proof("cert-2.txt")
    p["index"] = 2
    return b.verify_proof(b.batch / "cert-2.txt", p)


def t_size_changed(b: Bench):
    p = b.proof("cert-5.txt")
    p["size"] = 6
    p["memo"] = memo.batch_memo(p["root"], 6)
    return b.verify_proof(b.batch / "cert-5.txt", p)


def t_path_edited(b: Bench):
    p = b.proof("cert-3.txt")
    p["path"][0] = ("0" if p["path"][0][0] != "0" else "1") + p["path"][0][1:]
    return b.verify_proof(b.batch / "cert-3.txt", p)


def t_reordered(b: Bench):
    order = [b.names[1], b.names[0]] + b.names[2:]
    return b.verify_proof(b.batch / "cert-3.txt", b.forged_tree(order, "cert-3.txt"))


def t_removed(b: Bench):
    kept = [n for n in b.names if n != "cert-4.txt"]
    return b.verify_proof(b.batch / "cert-2.txt", b.forged_tree(kept, "cert-2.txt"))


def t_added(b: Bench):
    extra = b.copy(b.batch / "cert-1.txt", "cert-6.txt", b"Certificate 6: course passed, grade A.\n")
    return b.verify_proof(extra, b.forged_tree(list(b.names), "cert-6.txt", extra=extra))


TRICKS = [
    Trick("original file, its own receipt", True, "SEALED", t_original, accepted()),
    Trick("file renamed, bytes unchanged", True, "SEALED", t_renamed, accepted()),
    Trick("batch file with its own proof", True, "SEALED", t_batch_member, accepted("in batch root")),
    Trick("batch file renamed and moved", True, "SEALED", t_moved_batch_member, accepted("in batch root")),
    Trick("same content sealed again later", True, "SEALED, earliest block", t_resealed_later,
          accepted("the earliest one counts", "[the first seal is the one shown]")),
    Trick("one byte changed (12 500 000 -> 92 500 000)", False, "NOT FOUND", t_one_byte, rejected("NOT FOUND")),
    Trick("one bit flipped (O -> o)", False, "NOT FOUND", t_one_bit, rejected("NOT FOUND")),
    Trick("last byte cut off (truncated)", False, "NOT FOUND", t_truncated, rejected("NOT FOUND")),
    Trick("one byte appended", False, "NOT FOUND", t_appended, rejected("NOT FOUND")),
    Trick("line endings LF -> CRLF", False, "NOT FOUND", t_crlf, rejected("NOT FOUND")),
    Trick("content emptied, name kept", False, "NOT FOUND", t_emptied, rejected("NOT FOUND")),
    Trick("swapped with another sealed file", False, "NOT FOUND", t_swapped_file, rejected("NOT FOUND")),
    Trick("salt of another seal", False, "NOT FOUND", t_wrong_salt, rejected("NOT FOUND")),
    Trick("sealed by another department's key", False, "NOT FOUND", t_wrong_department, rejected("NOT FOUND")),
    Trick("forged receipt memo, real txid", False, "NOT CONFIRMED", t_forged_receipt, rejected("NOT CONFIRMED")),
    Trick("receipt pointed at another real txid", False, "TRANSACTION DIFFERS", t_wrong_txid,
          rejected("TRANSACTION DIFFERS")),
    Trick("invented txid", False, "TRANSACTION DIFFERS", t_invented_txid, rejected("TRANSACTION DIFFERS")),
    Trick("replayed old version as current", False, "SUPERSEDED", t_replayed_old_version,
          lambda rc, out: "STATUS: SUPERSEDED" in out),
    Trick("proof backdated to an earlier block", False, "REORGED", t_backdated, rejected("REORGED")),
    Trick("batch file: one byte changed", False, "NOT FOUND", t_batch_byte, rejected("NOT FOUND")),
    Trick("Merkle proof of another leaf", False, "NOT FOUND", t_other_leaf_proof, rejected("NOT FOUND")),
    Trick("another leaf's proof, own salt", False, "NOT FOUND", t_other_leaf_salt, rejected("NOT FOUND")),
    Trick("proof index moved to another slot", False, "NOT FOUND", t_index_moved, rejected("NOT FOUND")),
    Trick("proof leaf count changed (5 -> 6)", False, "NOT FOUND", t_size_changed, rejected("NOT FOUND")),
    Trick("one hash of the Merkle path edited", False, "NOT FOUND", t_path_edited, rejected("NOT FOUND")),
    Trick("batch reordered, new root", False, "NOT FOUND", t_reordered, rejected("NOT FOUND")),
    Trick("file removed from batch, new root", False, "NOT FOUND", t_removed, rejected("NOT FOUND")),
    Trick("outsider file added to batch", False, "NOT FOUND", t_added, rejected("NOT FOUND")),
]


@dataclass
class Row:
    trick: Trick
    verdict: str          # OK, CAUGHT (pass) / FALSE ALARM, MISSED (fail)
    passed: bool
    detail: str = ""


def run_trick(t: Trick) -> Row:
    with tempfile.TemporaryDirectory(prefix="mor-attack-") as tmp:
        try:
            rc, out = t.run(Bench(Path(tmp)))
            good = t.ok(rc, out)
        except Exception as e:                           # a crash is a failure, never a pass
            rc, out, good = -1, f"crashed: {e.__class__.__name__}: {e}", False
    if t.honest:
        verdict = "OK" if good else "FALSE ALARM"
    else:
        verdict = "CAUGHT" if good else "MISSED"
    return Row(t, verdict, good, "" if good else f"exit {rc}: {out.strip()[:300]}")


@dataclass
class Random:
    n: int
    seed: int
    honest_ok: int = 0
    edits_caught: int = 0
    failures: list = None


def run_random(n: int = DEFAULT_N, seed: int = DEFAULT_SEED) -> Random:
    """N random files sealed as one batch: each must verify; one random byte edit of each must be caught."""
    rnd = random.Random(seed)
    res = Random(n, seed, failures=[])
    with tempfile.TemporaryDirectory(prefix="mor-attack-rand-") as tmp:
        work = Path(tmp)
        lab = Lab(work)
        d = work / "files"
        d.mkdir()
        for i in range(n):
            (d / f"f{i:03}.bin").write_bytes(rnd.randbytes(rnd.randint(1, 4096)))
        code, out = cli("batch", d, "--salt", "--proofs", work / "proofs", *lab.args)
        if code != 0:
            res.failures.append(f"batch failed: {out.strip()[:300]}")
            return res
        edits = work / "edits"
        edits.mkdir()
        for i in range(n):
            f = d / f"f{i:03}.bin"
            proof = work / "proofs" / f"{f.name}.mor-proof.json"
            rc, out = cli("verify", f, "--proof", proof, "--ufvk-file", lab.key, *lab.args)
            if rc == 0 and "SEALED" in out:
                res.honest_ok += 1
            else:
                res.failures.append(f"honest {f.name}: exit {rc}")
            data = bytearray(f.read_bytes())
            pos = rnd.randrange(len(data))
            data[pos] ^= 1 << rnd.randrange(8)
            e = edits / f.name
            e.write_bytes(bytes(data))
            rc, out = cli("verify", e, "--proof", proof, "--ufvk-file", lab.key, *lab.args)
            if rc == 1 and "NOT FOUND" in out:
                res.edits_caught += 1
            else:
                res.failures.append(f"edit {f.name} byte {pos}: exit {rc}")
    return res


def main(n: int = DEFAULT_N, seed: int = DEFAULT_SEED, verbose: bool = False) -> int:
    attacks = sum(not t.honest for t in TRICKS)
    print(f"{len(TRICKS)} named tricks ({attacks} attacks, {len(TRICKS) - attacks} honest cases), "
          "each run offline against mor verify / who on the mock chain\n")
    print(f"  #  {'trick':<44} {'verifier must say':<24} result")
    rows = []
    for i, t in enumerate(TRICKS, 1):
        r = run_trick(t)
        rows.append(r)
        kind = "honest" if t.honest else "attack"
        print(f"{i:>3}  {t.name:<44} {t.expect:<24} {r.verdict:<6} ({kind})")
        if r.detail and (verbose or not r.passed):
            print(f"       {r.detail}")
    caught = sum(r.passed for r in rows if not r.trick.honest)
    honest_ok = sum(r.passed for r in rows if r.trick.honest)
    rnd = run_random(n, seed)
    print(f"\nrandom (seed {seed}): {rnd.honest_ok}/{n} honest files verify OK, "
          f"{rnd.edits_caught}/{n} single-byte edits CAUGHT")
    for f in rnd.failures:
        print(f"       FAIL  {f}")
    ok = all(r.passed for r in rows) and rnd.honest_ok == n and rnd.edits_caught == n and not rnd.failures
    print(f"\n{caught}/{attacks} attacks CAUGHT, {honest_ok}/{len(TRICKS) - attacks} honest cases OK, "
          f"{rnd.edits_caught + rnd.honest_ok}/{2 * n} random checks: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1
