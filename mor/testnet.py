"""``python -m mor check-testnet``: re-check every sealed document in examples/ against the published seals.

Every folder of examples/ with a ``seals.testnet.json`` is checked (``--dir`` checks one folder): one per
live batch seal of the published sealer wallet. Two parts:

* offline (always): each document and its proof against the published seal list ``seals.testnet.json``.
  This trusts that list only as far as you trust the repository it came from;
* online (unless ``--offline``): creates or reuses a SEPARATE watch-only zecd wallet built from the
  published viewing key and birthday, with the helper ``tools/zecd_wallet.py`` (WSL2/Linux), waits until it
  has synced past the seal, and checks every document against what that wallet reads from the chain.

No key or seed is printed. The wallet is named ``morcheck`` by default; names of other wallets on the
machine are refused.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

from . import hashing, memo
from .chain import ChainError, ChainMemo, ZecdChain, ZecdRpc
from .verify import check_proof, find, key_fingerprint, read_viewing_key

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_NAME, DEFAULT_PORT = "morcheck", 18332
RESERVED = {"fund", "fund2", "watch", "watch2", "donor", "mainwatch", "mainfund", "morseal", "cleanwatch",
            "kitrecv", "default"}
CONTROL = ("quarterly-0-4761185.md", b"balance 0.02000000 ZEC", b"balance 0.02100000 ZEC")


@dataclass
class DocResult:
    name: str
    ok: bool
    detail: str


def _seal_memos(seals_file: Path) -> list[ChainMemo]:
    doc = json.loads(seals_file.read_text(encoding="utf-8"))
    return [ChainMemo(s["txid"], s["memo"], s["height"], s["time"], s.get("confirmations") or 0)
            for s in doc["seals"]]


def check_documents(example: Path, memos: list[ChainMemo], source: str) -> list[DocResult]:
    """Every document of the example against the given seals; the last row is the changed-copy control."""
    out: list[DocResult] = []
    for pf in sorted((example / "proofs").glob("*.mor-proof.json")):
        proof = json.loads(pf.read_text(encoding="utf-8"))
        doc = example / "documents" / proof["file"]
        c = hashing.commit_file(doc, proof.get("salt"))
        root = check_proof(proof, c)
        if not root:
            out.append(DocResult(proof["file"], False, "the proof does not match this file"))
            continue
        r = find(c, memos, batch_root=root, batch_size=int(proof["size"]))
        if r.first:
            out.append(DocResult(proof["file"], True, f"leaf {proof['index'] + 1} of {proof['size']}, root "
                                 f"{root[:12]}..., block {r.first.height}, tx {r.first.txid[:12]}... ({source})"))
        else:
            out.append(DocResult(proof["file"], False, f"root {root[:12]}... is not among the seals of {source}"))
    name, find_b, repl_b = CONTROL
    control = example / "proofs" / (name + ".mor-proof.json")
    if not control.exists():  # other folders: the first document with one byte added
        first = sorted((example / "proofs").glob("*.mor-proof.json"))
        if not first:
            return out
        control = first[0]
        name = json.loads(control.read_text(encoding="utf-8"))["file"]
        raw = (example / "documents" / name).read_bytes()
        find_b, repl_b = raw, raw + b" "
    proof = json.loads(control.read_text(encoding="utf-8"))
    raw = (example / "documents" / name).read_bytes()
    if find_b in raw:
        c = hashing.commit_bytes(raw.replace(find_b, repl_b, 1), proof.get("salt"))
        rejected = check_proof(proof, c) is None
        out.append(DocResult("CONTROL changed copy of " + name, rejected,
                             "rejected, as it must be" if rejected else "ACCEPTED: the check is broken"))
    return out


def _print(rows: list[DocResult]) -> bool:
    for r in rows:
        print(f"  {'OK  ' if r.ok else 'FAIL'}  {r.name}: {r.detail}")
    return all(r.ok for r in rows)


def _load_wallet_helper():
    path = ROOT / "tools" / "zecd_wallet.py"
    if not path.exists():
        raise ChainError("tools/zecd_wallet.py not found: run this from a checkout of the repository")
    spec = importlib.util.spec_from_file_location("zecd_wallet", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _local_password() -> str:
    """ZECD_RPC_PASSWORD, or a random one kept in ~/.mor-check/rpc.env (outside the repository, never printed)."""
    pw = os.environ.get("ZECD_RPC_PASSWORD")
    if pw:
        return pw
    f = Path.home() / ".mor-check" / "rpc.env"
    if f.exists():
        m = re.search(r"^ZECD_RPC_PASSWORD=(\S+)", f.read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1)
    f.parent.mkdir(parents=True, exist_ok=True)
    pw = secrets.token_urlsafe(24)
    f.write_text(f"ZECD_RPC_PASSWORD={pw}\n", encoding="utf-8")
    try:
        f.chmod(0o600)
    except OSError:
        pass
    return pw


def _ensure_wallet(zw, name: str, port: int, distro: str, ufvk_file: Path, birthday: int) -> None:
    rc, _ = zw.sh(f"test -x {zw.BIN}", distro)
    if rc != 0:
        print("  installing zecd (checks its sha256) ...")
        if zw.main(["install", "--distro", distro]) != 0:
            raise ChainError("zecd install failed")
    rc, _ = zw.sh(f"test -e {zw.DATA}/{name}/default", distro)
    if rc == 0:
        print(f"  reusing the existing wallet '{name}'")
    else:
        print(f"  creating the watch-only wallet '{name}' from the published viewing key (birthday {birthday})")
        if zw.main(["--name", name, "--port", str(port), "--distro", distro, "init",
                    "--ufvk-file", str(ufvk_file), "--birthday", str(birthday)]) != 0:
            raise ChainError("wallet init failed")
    zw.main(["--name", name, "--port", str(port), "--distro", distro, "up"])


def check_online(example: Path, ufvk_file: Path, birthday: int, name: str, port: int, distro: str,
                 timeout: int, keep: bool) -> bool | None:
    if name in RESERVED:
        raise ChainError(f"wallet name '{name}' belongs to another wallet on this machine; choose another --name")
    zw = _load_wallet_helper()
    os.environ["ZECD_RPC_PASSWORD"] = _local_password()
    key = read_viewing_key(ufvk_file)
    _ensure_wallet(zw, name, port, distro, ufvk_file, birthday)
    chain = ZecdChain(ZecdRpc(f"http://127.0.0.1:{port}/", "zec", os.environ["ZECD_RPC_PASSWORD"], timeout=30))
    deadline = time.time() + timeout
    seals = _seal_memos(example / "seals.testnet.json")
    want = {m.memo for m in seals if m.memo}
    while True:
        try:
            if chain.can_spend():
                raise ChainError(f"wallet '{name}' can spend: refusing to use it; remove it or pick another --name")
            if chain.network() != "test":
                raise ChainError(f"wallet '{name}' is not on testnet")
            memos = chain.outgoing_memos()
            tip = chain.tip()
        except ChainError as e:
            if "can spend" in str(e) or "not on testnet" in str(e):
                raise
            memos, tip = [], None
        have = {m.memo for m in memos if m.height is not None}
        if want <= have:
            break
        if time.time() > deadline:
            print(f"  timed out after {timeout}s: the wallet has not found all published seals yet"
                  f" (chain height {tip}); run again later, it keeps syncing")
            return None
        print(f"  syncing ... chain height {tip}, seals found {len(want & have)}/{len(want)}")
        time.sleep(20)
    print(f"  wallet read the chain: viewing-key fingerprint {key_fingerprint(key)}, height {tip}, watch-only")
    rows = check_documents(example, memos, "the chain, through your own watch-only wallet")
    ok = _print(rows)
    if not keep:
        print(f"  (the wallet '{name}' keeps running for next time; stop it with: "
              f"python tools/zecd_wallet.py --name {name} --port {port} down)")
    return ok


def example_dirs(example: str | None = None) -> list[Path]:
    """The folders to check: the one given, or every folder of examples/ that has a seal list."""
    if example:
        return [Path(example)]
    return sorted(p.parent for p in (ROOT / "examples").glob("*/seals.testnet.json"))


def run(example: str | None, ufvk_file: str, birthday_file: str, offline: bool, name: str, port: int,
        distro: str, timeout: int, keep: bool) -> int:
    def here(p: str) -> str:  # a path given relative to the repository works from any folder
        return p if Path(p).exists() or not (ROOT / p).exists() else str(ROOT / p)

    ufvk_file, birthday_file = here(ufvk_file), here(birthday_file)
    dirs = example_dirs(here(example) if example else None)
    if not dirs:
        raise ChainError("no folder with seals.testnet.json under examples/")
    ok = True
    for ex in dirs:
        seals_file = ex / "seals.testnet.json"
        if not seals_file.exists():
            raise ChainError(f"{seals_file} not found")
        print(f"1/2 offline: documents and proofs against the published seal list ({seals_file})")
        ok = _print(check_documents(ex, _seal_memos(seals_file), "the published seal list")) and ok
    if offline:
        print("online step skipped (--offline). Steps to do it by hand: see PROOF.md, 'Re-verify with a watch-only wallet'.")
        print("OFFLINE OK" if ok else "OFFLINE FAIL")
        return 0 if ok else 1
    print("2/2 online: a separate watch-only wallet built from the published viewing key")
    try:
        online: bool | None = True
        for ex in dirs:
            one = check_online(ex, Path(ufvk_file), int(Path(birthday_file).read_text().strip()), name, port,
                               distro, timeout, keep)
            if one is None:
                online = None
                break
            online = online and one
    except (ChainError, OSError, ValueError) as e:
        print(f"  online step failed: {e}")
        print("  the offline result above still stands; see PROOF.md for the manual steps")
        print("OFFLINE OK, ONLINE NOT DONE" if ok else "FAIL")
        return 2 if ok else 1
    if online is None:
        print("OFFLINE OK, ONLINE NOT FINISHED" if ok else "FAIL")
        return 2 if ok else 1
    print("ALL OK" if ok and online else "FAIL")
    return 0 if ok and online else 1
