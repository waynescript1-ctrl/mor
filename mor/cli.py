"""Command line: python -m mor <command> ...

    seal FILE [--salt]                       put sha256(file) (or sha256(salt||file)) on chain
    verify FILE --ufvk-file F [--salt S]     find the seal with the sealer's viewing key
    batch DIR [--salt]                       one Merkle root for every file in DIR, one memo
    prove FILE --batch B [--ufvk-file F]     inclusion proof of one file in a batch (+ chain check)
    supersede OLD NEW                        mark an earlier commitment as replaced
    export --ufvk-file F -o seals.json       seal list for the offline web checker (web/index.html)
    demo                                     the whole flow offline on the mock chain

Chain: --chain mock (default, offline file) or --chain zecd (a zecd wallet over JSON-RPC: --rpc URL,
password from ZECD_RPC_PASSWORD or --env-file). Exit code 0 = sealed/ok, 1 = not found/changed, 2 = error.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__, hashing, memo
from .chain import ChainError, MockChain, ZecdChain
from .verify import check_proof, describe, find, key_network, read_viewing_key

RECEIPT_SUFFIX = ".mor.json"
BATCH_SUFFIX = ".mor-batch.json"
PROOF_SUFFIX = ".mor-proof.json"
SKIP_SUFFIXES = (RECEIPT_SUFFIX, BATCH_SUFFIX, PROOF_SUFFIX)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _write_json(path: Path, doc: dict[str, Any]) -> None:
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def open_chain(a: argparse.Namespace, key: str | None = None):
    if a.chain == "mock":
        return MockChain(a.mock_dir, key=key)
    chain = ZecdChain.from_env(a.rpc, a.env_file)
    net = chain.network()
    if net == "main" and not a.allow_mainnet:
        raise ChainError("the zecd wallet is on MAINNET; pass --allow-mainnet if you really mean it")
    if key and key_network(key) not in (net, "mock"):
        raise ChainError(f"viewing key is for {key_network(key)}, the wallet is on {net}")
    return chain


def _sealing_chain(a: argparse.Namespace):
    chain = open_chain(a)
    if not chain.can_spend():
        raise ChainError("this wallet is watch-only: seal from the wallet that holds the spending key")
    return chain


def _send(a: argparse.Namespace, chain, text: str) -> str:
    print(f"memo:  {text}")
    txid = chain.seal(text, amount_zat=a.amount_zat)
    print(f"txid:  {txid}  (chain: {chain.name}, network: {chain.network()})")
    return txid


# --- commands -------------------------------------------------------------------


def cmd_seal(a: argparse.Namespace) -> int:
    path = Path(a.file)
    salt = hashing.new_salt() if a.salt else None
    c = hashing.commit_file(path, salt)
    text = memo.seal_memo(c, salted=bool(salt))
    print(f"file:  {path.name} ({path.stat().st_size} bytes)")
    print(f"commitment: {c}" + ("  (salted)" if salt else ""))
    if a.dry_run:
        print(f"memo:  {text}\n(dry run: nothing sent)")
        return 0
    chain = _sealing_chain(a)
    txid = _send(a, chain, text)
    receipt = Path(a.receipt) if a.receipt else path.with_name(path.name + RECEIPT_SUFFIX)
    _write_json(receipt, {"format": "mor-receipt/1", "file": path.name, "size": path.stat().st_size,
                          "commitment": c, "salted": bool(salt), "salt": salt, "memo": text, "txid": txid,
                          "chain": chain.name, "network": chain.network(), "sent_at": _now()})
    print(f"receipt: {receipt}")
    if salt:
        print(f"salt:  {salt}")
        print("       keep the salt private; give it only to the person who should verify this file")
    return 0


def _salt_from(a: argparse.Namespace) -> str | None:
    if a.salt:
        return a.salt
    if a.receipt:
        return json.loads(Path(a.receipt).read_text(encoding="utf-8")).get("salt")
    return None


def cmd_verify(a: argparse.Namespace) -> int:
    key = read_viewing_key(a.ufvk_file)
    salt = _salt_from(a)
    proof = json.loads(Path(a.proof).read_text(encoding="utf-8")) if a.proof else None
    if proof and not salt:
        salt = proof.get("salt")  # a batch proof carries this one file's salt (and no one else's)
    c = hashing.commit_file(a.file, salt)
    chain = open_chain(a, key)
    memos = chain.outgoing_memos()
    if proof:
        root = check_proof(proof, c)
        if not root:
            print(f"NOT FOUND  commitment {c}\n        the batch proof does not match this file (changed, or wrong salt)")
            return 1
        r = find(c, memos, batch_root=root, batch_size=int(proof["size"]))
        r.batch = {"root": root, "index": int(proof["index"]), "size": int(proof["size"])}
    else:
        r = find(c, memos)
    if a.json:
        print(json.dumps(r.to_dict(), indent=2))
    else:
        print("\n".join(describe(r)))
    return 0 if r.found else 1


def _batch_files(d: Path) -> list[Path]:
    return sorted((p for p in d.rglob("*") if p.is_file() and not p.name.endswith(SKIP_SUFFIXES)),
                  key=lambda p: p.relative_to(d).as_posix())


def cmd_batch(a: argparse.Namespace) -> int:
    d = Path(a.dir)
    if not d.is_dir():
        raise ValueError(f"{d} is not a directory")
    files = _batch_files(d)
    if not files:
        raise ValueError(f"{d} has no files")
    entries = []
    for p in files:
        salt = hashing.new_salt() if a.salt else None
        entries.append({"name": p.relative_to(d).as_posix(), "commitment": hashing.commit_file(p, salt), "salt": salt})
    commitments = [e["commitment"] for e in entries]
    root = hashing.merkle_root(commitments)
    text = memo.batch_memo(root, len(entries))
    print(f"batch: {len(entries)} files in {d}")
    print(f"root:  {root}")
    manifest = {"format": "mor-batch/1", "dir": d.name, "size": len(entries), "root": root, "salted": bool(a.salt),
                "memo": text, "files": entries, "txid": None, "chain": None, "created_at": _now()}
    if a.dry_run:
        print(f"memo:  {text}\n(dry run: nothing sent)")
    else:
        chain = _sealing_chain(a)
        manifest["txid"] = _send(a, chain, text)
        manifest["chain"] = chain.name
    out = Path(a.out) if a.out else d.parent / (d.name + BATCH_SUFFIX)
    _write_json(out, manifest)
    print(f"manifest: {out}" + ("  (holds the salts: keep it private)" if a.salt else ""))
    return 0


def cmd_prove(a: argparse.Namespace) -> int:
    manifest = json.loads(Path(a.batch).read_text(encoding="utf-8"))
    files = manifest["files"]
    commitments = [f["commitment"] for f in files]
    path = Path(a.file)
    index = None
    for i, f in enumerate(files):  # match by content (with that entry's salt), not by name
        if hashing.commit_file(path, f.get("salt")) == f["commitment"]:
            index = i
            break
    if index is None:
        print(f"NOT IN BATCH  {path.name}: no file in {Path(a.batch).name} has this content (changed?)")
        return 1
    entry = files[index]
    proof = {"format": "mor-proof/1", "file": entry["name"], "commitment": entry["commitment"],
             "salt": entry.get("salt"), "index": index, "size": len(files),
             "path": hashing.merkle_path(commitments, index), "root": manifest["root"],
             "memo": manifest.get("memo"), "txid": manifest.get("txid")}
    assert check_proof(proof, entry["commitment"]) == manifest["root"]
    out = Path(a.out) if a.out else path.with_name(path.name + PROOF_SUFFIX)
    _write_json(out, proof)
    print(f"proof: {out}  (leaf {index + 1} of {len(files)}, {len(proof['path'])} hashes)")
    if not a.ufvk_file:
        print("root recomputed from the proof matches the manifest; add --ufvk-file to check the chain")
        return 0
    key = read_viewing_key(a.ufvk_file)
    r = find(entry["commitment"], open_chain(a, key).outgoing_memos(), batch_root=manifest["root"],
             batch_size=len(files))
    r.batch = {"root": manifest["root"], "index": index, "size": len(files)}
    print("\n".join(describe(r)))
    return 0 if r.found else 1


def cmd_supersede(a: argparse.Namespace) -> int:
    text = memo.supersede_memo(a.old, a.new)
    if a.dry_run:
        print(f"memo:  {text}\n(dry run: nothing sent)")
        return 0
    _send(a, _sealing_chain(a), text)
    return 0


def export_seals(memos, network: str, key: str) -> dict[str, Any]:
    import hashlib
    seals = []
    for m in memos:
        s = memo.parse(m.memo)
        if s.kind == "foreign":
            continue  # only seals leave the wallet, never other memos
        seals.append({"txid": m.txid, "height": m.height, "time": m.time, "confirmations": m.confirmations,
                      "kind": s.kind, "digest": s.digest, "old": s.old or None, "leaves": s.leaves or None,
                      "memo": m.memo})
    seals.sort(key=lambda x: (x["height"] is None, x["height"] or 0, x["txid"]))
    return {"format": "mor-seals/1", "network": network, "exported_at": _now(),
            "viewing_key_sha256": hashlib.sha256(key.encode()).hexdigest()[:16], "seals": seals}


def cmd_export(a: argparse.Namespace) -> int:
    key = read_viewing_key(a.ufvk_file)
    chain = open_chain(a, key)
    doc = export_seals(chain.outgoing_memos(), chain.network(), key)
    _write_json(Path(a.out), doc)
    print(f"{len(doc['seals'])} seal(s) -> {a.out}")
    return 0


def cmd_demo(a: argparse.Namespace) -> int:
    from .demo import run_demo
    return run_demo(Path(a.out))


# --- parser ---------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    g = common.add_argument_group("chain")
    g.add_argument("--chain", choices=["mock", "zecd"], default=os.environ.get("MOR_CHAIN", "mock"))
    g.add_argument("--mock-dir", default=os.environ.get("MOR_MOCK_DIR", ".mor-mock"))
    g.add_argument("--rpc", default=None, help="zecd JSON-RPC URL (default $ZECD_URL or 127.0.0.1:18242)")
    g.add_argument("--env-file", default=None, help="file with ZECD_RPC_PASSWORD=... (never printed)")
    g.add_argument("--allow-mainnet", action="store_true")
    g.add_argument("--amount-zat", type=int, default=10_000, help="value of the self-send (comes back; fee is spent)")

    ap = argparse.ArgumentParser(prog="python -m mor", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"mor {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("seal", parents=[common], help="seal one file")
    p.add_argument("file")
    p.add_argument("--salt", action="store_true", help="salted commitment (stops guessing attacks)")
    p.add_argument("--receipt", help=f"receipt path (default FILE{RECEIPT_SUFFIX})")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_seal)

    p = sub.add_parser("verify", parents=[common], help="verify a file against the sealer's viewing key")
    p.add_argument("file")
    p.add_argument("--ufvk-file", required=True)
    p.add_argument("--salt", help="64 hex chars, given by the owner")
    p.add_argument("--receipt", help="take the salt from a seal receipt")
    p.add_argument("--proof", help=f"batch inclusion proof ({PROOF_SUFFIX})")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_verify)

    p = sub.add_parser("batch", parents=[common], help="seal every file of a directory with one memo")
    p.add_argument("dir")
    p.add_argument("--salt", action="store_true", help="one random salt per file")
    p.add_argument("--out", help=f"manifest path (default DIR{BATCH_SUFFIX})")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_batch)

    p = sub.add_parser("prove", parents=[common], help="inclusion proof of one file in a batch")
    p.add_argument("file")
    p.add_argument("--batch", required=True)
    p.add_argument("--ufvk-file")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_prove)

    p = sub.add_parser("supersede", parents=[common], help="mark OLD commitment as replaced by NEW")
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_supersede)

    p = sub.add_parser("export", parents=[common], help="seal list JSON for web/index.html")
    p.add_argument("--ufvk-file", required=True)
    p.add_argument("-o", "--out", default="seals.json")
    p.set_defaults(fn=cmd_export)

    p = sub.add_parser("demo", help="full offline demo on the mock chain")
    p.add_argument("--out", default="demo-out")
    p.set_defaults(fn=cmd_demo)
    return ap


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    a = build_parser().parse_args(argv)
    try:
        return a.fn(a)
    except (ChainError, ValueError, OSError, KeyError, json.JSONDecodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
