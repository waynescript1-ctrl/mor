"""Command line: python -m mor <command> ...

    seal FILE [--salt] [--replaces TXID]     put sha256(file) (or sha256(salt||file)) on chain; names the seal it replaces
    link FILE --to UA [--salt]               a ZIP 321 payment link that makes the same seal from any wallet
    verify FILE --ufvk-file F [--salt S]     find the seal with the sealer's viewing key
    who FILE --ufvk-file F | --ufvk KEY      confirm the seal is in the organization's published wallet
    batch DIR [--salt] [--proofs OUT]        one Merkle root for every file in DIR, one memo
    batch-send DIR --to recipients.json      the same root, AND each file's proof in a memo to its recipient: one tx
    verify FILE --inbox [--seals S]          recipient: the batch-send proof memo in their own wallet (or --memo TEXT)
    prove FILE --batch B [--ufvk-file F]     inclusion proof of one file in a batch (+ chain check)
    proofs B [--ufvk-file F] [--out DIR]     a proof for every file of a batch (+ tx and height once mined)
    supersede OLD NEW                        mark an earlier commitment as replaced
    revoke HASH [--reason CODE]              withdraw a sealed commitment: verify answers REVOKED
    export --ufvk-file F -o seals.json       seal list for the offline web checker (web/index.html)
    check-testnet [--offline]                re-check examples/ documents; online: via your own watch-only wallet
    check-explorer [TXID]                    every published seal, PASS/FAIL per row, via a public explorer (no wallet)
    rows STATEMENT.csv [--out DIR]           one file per row (header + row), to batch-seal and disclose row by row
    statement -o FILE.csv                    per-transaction CSV of the zecd wallet (to seal, then disclose rows)
    verify ... --deadline-height H           sealed submission: ON TIME / LATE against a deadline (or --deadline T)
    tender DIR [--deadline-height H]         every entry of a call vs. its deadline block, via a public explorer
    priority DIR [--rules R] [--ufvk-file F] who reported first: FIRST / SECOND / TIE by block, reports never shown
    rules-at DIR --block N [--ufvk-file F]   which version of a sealed document (rules) was in force at block N
    verify FILE --zreceipt D.json            a seal disclosed with a zreceipt payment receipt, no viewing key
    verify FILE --ufvk KEY --txid T          one seal, no wallet: fetch tx T, open its outputs locally (tools/mor-vk)
    grant-spend RECEIPT --grant G --line L --amount A   seal one grant spend (record of the receipt file's hash)
    grant-check REPORT --ufvk-file F | --seals S        reviewer: sealed spends vs. approved lines and reported total
    funds-claim --min ZEC --challenge C      proof of funds: seal a claim in a self-send worth exactly that amount
    funds-check CLAIM --zreceipt D | --ufvk-file F      verifier: was at least that amount controlled, at which block
    disclose ZRCPT... --msg C -o D.json      ZIP 311 output disclosure from zreceipts, with a preview of what it shows
    disclosure-check D --recovered V.json    verifier: ZIP 311 structure, challenge, outputs recovered by zreceipt
    resources                                each listed resource: what it offers, what Mör does (test), what not
    demo                                     the whole flow offline on the mock chain
    scenarios [--live]                       15 trap questions of a doubting verifier, each attack run offline
    attacks [--n N] [--seed S]               28 named tampering tricks + N random byte edits: CAUGHT / OK table

Chain: --chain mock (default, offline file) or --chain zecd (a zecd wallet over JSON-RPC: --rpc URL,
password from ZECD_RPC_PASSWORD or --env-file). Exit code 0 = sealed/ok, 1 = not found/changed, 2 = error.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from . import __version__, batchsend, finality, hashing, memo, pending, records
from .chain import ChainError, ChainMemo, MockChain, ZecdChain
from .verify import (NOTE as NOTE_LINE, TRUST_NOTE, check_proof, describe, find, key_network, parse_viewing_key,
                     read_viewing_key, sealer_report)

RECEIPT_SUFFIX = ".mor.json"
BATCH_SUFFIX = ".mor-batch.json"
PROOF_SUFFIX = ".mor-proof.json"
SKIP_SUFFIXES = (RECEIPT_SUFFIX, BATCH_SUFFIX, PROOF_SUFFIX, pending.PENDING_SUFFIX)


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


def _send_once(a: argparse.Namespace, chain, path: Path, intent: dict[str, Any]) -> str:
    """Send through an intent record (mor/pending.py): a rerun after a crash never pays twice."""
    txid, recovered = pending.send_once(chain, path, intent, lambda text: _send(a, chain, text))
    if recovered:
        print(f"memo:  {intent['memo']}")
        print(f"txid:  {txid}  (already sent by the interrupted run; found in the wallet's sent list,"
              " nothing sent again)")
    return txid


def _resume(path: Path) -> dict[str, Any] | None:
    intent = pending.load(path)
    if intent:
        print(f"resuming an unfinished seal recorded in {path} (idempotency key {intent['key'][:8]}...)")
    return intent


# --- commands -------------------------------------------------------------------


def cmd_seal(a: argparse.Namespace) -> int:
    path = Path(a.file)
    receipt = Path(a.receipt) if a.receipt else path.with_name(path.name + RECEIPT_SUFFIX)
    intent_file = pending.pending_path(receipt)
    intent = None if a.dry_run else _resume(intent_file)
    if intent:  # same salt and memo as the interrupted run, so the wallet's sent list can be searched for it
        salt, replaces = intent.get("salt"), intent.get("replaces")
        c = hashing.commit_file(path, salt)
        if c != intent["commitment"]:
            raise ValueError(f"{path.name} changed since the interrupted seal recorded in {intent_file}; "
                             "check the wallet's sent list for its memo, then delete that file and seal again")
        text = intent["memo"]
    else:
        salt = hashing.new_salt() if a.salt else None
        replaces = a.replaces
        c = hashing.commit_file(path, salt)
        text = memo.seal_memo(c, salted=bool(salt), prev=replaces)
    print(f"file:  {path.name} ({path.stat().st_size} bytes)")
    print(f"commitment: {c}" + ("  (salted)" if salt else ""))
    if a.dry_run:
        print(f"memo:  {text}\n(dry run: nothing sent)")
        return 0
    chain = _sealing_chain(a)
    intent = intent or pending.new_intent(text, kind="seal", file=path.name, commitment=c, salt=salt,
                                          replaces=replaces or None)
    txid = _send_once(a, chain, intent_file, intent)
    _write_json(receipt, {"format": "mor-receipt/1", "file": path.name, "size": path.stat().st_size,
                          "commitment": c, "salted": bool(salt), "salt": salt, "memo": text, "txid": txid,
                          "replaces": replaces or None,
                          "chain": chain.name, "network": chain.network(), "sent_at": _now()})
    pending.done(intent_file)
    print(f"receipt: {receipt}")
    if salt:
        print(f"salt:  {salt}")
        print("       keep the salt private; give it only to the person who should verify this file")
    return 0


_AMOUNT = re.compile(r"^(0|[1-9][0-9]{0,7})(\.[0-9]{1,8})?$")
_UNIFIED = re.compile(r"^(u|utest)1[02-9ac-hj-np-z]{20,}$")


def zip321_link(address: str, memo_text: str, amount: str = "0.0001") -> str:
    """``zcash:<address>?amount=<ZEC>&memo=<base64url, no padding>`` as ZIP 321 defines it.

    Only unified addresses are accepted: ZIP 321 forbids a memo for a transparent address, and since NU8
    no new value may enter Sapling (ZIP 219), so the seal goes to the wallet's own Orchard receiver.
    """
    address = address.strip()
    if not _UNIFIED.match(address):
        raise ValueError("--to must be the sealing wallet's own unified address (u1... or utest1...); "
                         "a transparent address cannot carry a memo")
    if not _AMOUNT.match(amount) or Decimal(amount) > 21_000_000:
        raise ValueError("--amount must be a ZEC amount with at most 8 decimals, e.g. 0.0001")
    raw = memo_text.encode("utf-8")
    if len(raw) > memo.MEMO_MAX_BYTES:
        raise ValueError("memo longer than 512 bytes")
    b64 = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    return f"zcash:{address}?amount={amount}&memo={b64}"


def cmd_link(a: argparse.Namespace) -> int:
    path = Path(a.file)
    salt = hashing.new_salt() if a.salt else None
    c = hashing.commit_file(path, salt)
    text = memo.seal_memo(c, salted=bool(salt), prev=a.replaces)
    uri = zip321_link(a.to, text, a.amount)
    print(f"file:  {path.name} ({path.stat().st_size} bytes)")
    print(f"commitment: {c}" + ("  (salted)" if salt else ""))
    print(f"memo:  {text}")
    print(uri)
    print("Open or scan this link in the wallet that OWNS this address and send it to yourself. A payment from any")
    print("other wallet is a stranger's memo and never counts as a seal. Only the network fee is spent.")
    print("The link shows the commitment to anyone who sees it: open it only on your own device, do not share it.")
    receipt = Path(a.receipt) if a.receipt else path.with_name(path.name + RECEIPT_SUFFIX)
    _write_json(receipt, {"format": "mor-receipt/1", "file": path.name, "size": path.stat().st_size,
                          "commitment": c, "salted": bool(salt), "salt": salt, "memo": text, "txid": None,
                          "replaces": a.replaces or None, "via": "zip321-link", "uri": uri, "made_at": _now()})
    print(f"receipt: {receipt}")
    if salt:
        print(f"salt:  {salt}")
        print("       keep the salt private; give it only to the person who should verify this file")
    return 0


def _finality(a: argparse.Namespace, chain, r, recorded: dict[str, Any] | None):
    """Is the seal final (enough confirmations) and still in the block a proof recorded? See mor/finality.py."""
    min_conf = a.min_conf if getattr(a, "min_conf", None) is not None else finality.default_min_conf(chain.name)
    block_hash_at = getattr(chain, "block_hash", None)
    if recorded and recorded.get("txid"):
        hit = next((h for h in r.hits + r.pending if h.txid == recorded["txid"]), None)
        if hit:
            return finality.assess(hit.height, hit.confirmations, min_conf, recorded, block_hash_at)
        if recorded.get("block_hash") and recorded.get("height") is not None and block_hash_at:
            f = finality.assess(None, 0, min_conf, recorded, block_hash_at)
            if f.state == "reorged":
                return f
    if r.first:
        return finality.assess(r.first.height, r.first.confirmations, min_conf)
    return None


def _salt_from(a: argparse.Namespace) -> str | None:
    if a.salt:
        return a.salt
    if a.receipt:
        return json.loads(Path(a.receipt).read_text(encoding="utf-8")).get("salt")
    return None


def _deadline(a: argparse.Namespace) -> bool:
    return a.deadline_height is not None or bool(a.deadline)


def _print_deadline(a: argparse.Namespace, height, time, claimed: bool = False) -> bool:
    d = records.deadline_verdict(height, time, by_height=a.deadline_height, by_time=a.deadline, claimed=claimed)
    print(d.line)
    return d.on_time


def _verify_disclosed(a: argparse.Namespace, c: str, proof: dict[str, Any] | None) -> int:
    d = records.load_disclosed(a.zreceipt)
    ok, what = records.check_disclosed(c, d, proof)
    if not ok:
        print(f"NOT FOUND  {what}\n        the disclosed memo of tx {d['txid']} is not a seal of it"
              f" (memo: {str(d.get('memo'))[:80]})")
        return 1
    print(f"DISCLOSED  {what}\n        is the memo of output {d.get('index')} ({d.get('pool')}) of tx {d['txid']},"
          " as zreceipt recovered it from the raw transaction with a receipt for that one output")
    print(f"        where it is mined: python -m mor check-explorer {d['txid']}")
    print("        no viewing key was used; this shows the hash was in that transaction, not who sent it"
          " (use mor who with the viewing key for that)")
    print(NOTE_LINE)
    return 0


def _light_raw(a: argparse.Namespace, txid: str, network: str) -> tuple[str, str]:
    """The raw transaction for the light check, and where it came from."""
    from . import lightvk
    if a.tx_hex:
        return Path(a.tx_hex).read_text(encoding="utf-8").strip(), f"file {Path(a.tx_hex).name}"
    if a.tx_source == "node":
        chain = ZecdChain.from_env(a.rpc, a.env_file)
        return lightvk.fetch_raw_node(txid, chain.rpc), "the node's getrawtransaction"
    return lightvk.fetch_raw_explorer(txid, network), f"the explorer {explorer_api(network)}"


def explorer_api(network: str) -> str:
    from .explorer import EXPLORER_API
    return EXPLORER_API.get(network, "?")


def _verify_light(a: argparse.Namespace) -> int:
    """verify FILE --ufvk KEY --txid T: one transaction, opened on this machine, no wallet."""
    from . import lightvk
    from .explorer import http_fetch, locate
    from .verify import key_fingerprint
    from .zots import sha256_file
    key = _key_from(a)
    net = key_network(key)
    txid = lightvk.valid_txid(a.txid)
    salt = _salt_from(a)
    proof = json.loads(Path(a.proof).read_text(encoding="utf-8")) if a.proof else None
    if proof and not salt:
        salt = proof.get("salt")
    c = hashing.commit_file(a.file, salt)
    root = None
    if proof:
        root = check_proof(proof, c)
        if not root:
            print("NOT VALID  the batch proof does not match this file (changed, or wrong salt)")
            return 1
    try:
        raw, source = _light_raw(a, txid, net)
        report = lightvk.open_tx(key, raw, net, a.vk_tool)
    except (lightvk.LightError, OSError, ChainError) as e:
        print(f"ERROR  {e}")
        return 2
    r = lightvk.match(txid, report, c, sha256_file(a.file), batch_root=root,
                      batch_size=int(proof["size"]) if proof else None)
    where = None if a.tx_hex or net != "test" else locate(txid, http_fetch)
    if a.json:
        print(json.dumps({"valid": r.ok, "txid": txid, "kind": r.kind, "seal": r.seal, "reason": r.reason,
                          "output": None if not r.match else {k: v for k, v in vars(r.match).items() if k != "memo"},
                          "block": where[1] if where and where[0] == "mined" else None}, indent=2))
    else:
        print("\n".join(lightvk.describe(r, key_fingerprint(key), where, source)))
    return 0 if r.ok else 1


def cmd_verify(a: argparse.Namespace) -> int:
    a.file = a.file or a.file_opt
    if not a.file:
        raise ValueError("verify needs the file: verify FILE ... (or --file FILE)")
    if a.txid and (a.ufvk or a.ufvk_file) and a.inbox is None and not a.memo and not a.zreceipt:
        return _verify_light(a)
    if a.inbox is not None or a.memo:
        salt = _salt_from(a)
        proof = json.loads(Path(a.proof).read_text(encoding="utf-8")) if a.proof else None
        if proof and not salt:
            salt = proof.get("salt")
        return _verify_inbox(a, hashing.commit_file(a.file, salt), proof)
    if not a.ufvk_file and not a.proof and not a.zreceipt:
        raise ValueError("verify needs --ufvk-file (or, for the offline batch check only, --proof)")
    salt = _salt_from(a)
    proof = json.loads(Path(a.proof).read_text(encoding="utf-8")) if a.proof else None
    if proof and not salt:
        salt = proof.get("salt")  # a batch proof carries this one file's salt (and no one else's)
    c = hashing.commit_file(a.file, salt)
    if proof:
        root = check_proof(proof, c)
        if not root:
            print(f"NOT FOUND  commitment {c}\n        the batch proof does not match this file (changed, or wrong salt)")
            return 1
    if a.zreceipt:
        return _verify_disclosed(a, c, proof)
    if proof:
        if not a.ufvk_file:
            s = proof.get("sealed") or {}
            print(f"IN BATCH  commitment {c}\n        leaf {int(proof['index']) + 1} of {proof['size']}"
                  f" of batch root {root}")
            if s:
                print(f"        the proof says: root sealed in tx {s.get('txid')} at block {s.get('height')}"
                      f" ({s.get('time')} UTC, {s.get('network')})")
            print("        offline check only: add --ufvk-file KEY to confirm the root on chain")
            if _deadline(a):
                return 0 if _print_deadline(a, s.get("height"), s.get("time"), claimed=True) else 1
            return 0
    key = read_viewing_key(a.ufvk_file)
    chain = open_chain(a, key)
    memos = chain.outgoing_memos()
    if proof:
        r = find(c, memos, batch_root=root, batch_size=int(proof["size"]))
        r.batch = {"root": root, "index": int(proof["index"]), "size": int(proof["size"])}
    else:
        r = find(c, memos)
    fin = _finality(a, chain, r, (proof or {}).get("sealed"))
    if a.json:
        print(json.dumps({**r.to_dict(), "finality": fin.to_dict() if fin else None}, indent=2))
    else:
        print("\n".join(describe(r, fin)))
    ok = r.found and (fin is None or fin.state == "final") and not r.revoked_by
    if _deadline(a) and r.found:
        ok = _print_deadline(a, r.first.height, r.first.time) and ok
    return 0 if ok else 1


def _key_from(a: argparse.Namespace) -> str:
    """The organization's published UFVK: a file, or pasted text (``--ufvk KEY`` or ``--ufvk -`` for stdin)."""
    if a.ufvk_file:
        return read_viewing_key(a.ufvk_file)
    if a.ufvk:
        return parse_viewing_key(sys.stdin.read() if a.ufvk == "-" else a.ufvk)
    raise ValueError("who needs the organization's viewing key: --ufvk-file FILE or --ufvk KEY (or --ufvk - for stdin)")


def cmd_who(a: argparse.Namespace) -> int:
    """Was this document sealed by the wallet whose viewing key the organization published?"""
    key = _key_from(a)
    salt = _salt_from(a)
    proof = json.loads(Path(a.proof).read_text(encoding="utf-8")) if a.proof else None
    receipt = json.loads(Path(a.receipt).read_text(encoding="utf-8")) if a.receipt else {}
    if proof and not salt:
        salt = proof.get("salt")
    c = hashing.commit_file(a.file, salt)
    claimed = a.txid or receipt.get("txid") or ((proof or {}).get("sealed") or {}).get("txid") or (proof or {}).get("txid")
    chain = open_chain(a, key)
    memos = chain.outgoing_memos()
    if proof:
        root = check_proof(proof, c)
        if not root:
            print(f"NOT CONFIRMED  the batch proof does not match this file (changed, or wrong salt)")
            return 1
        r = find(c, memos, batch_root=root, batch_size=int(proof["size"]))
        r.batch = {"root": root, "index": int(proof["index"]), "size": int(proof["size"])}
    else:
        r = find(c, memos)
    ok, lines = sealer_report(r, key, claimed, a.org)
    ok = ok and not r.revoked_by  # describe() below prints REVOKED
    print("\n".join(lines))
    if r.found:
        print("\n".join(describe(r)))
    print("\n".join(TRUST_NOTE))
    return 0 if ok else 1


def _batch_files(d: Path) -> list[Path]:
    return sorted((p for p in d.rglob("*") if p.is_file() and not p.name.endswith(SKIP_SUFFIXES)),
                  key=lambda p: p.relative_to(d).as_posix())


def _batch_dir(a: argparse.Namespace) -> tuple[Path, list[Path], Path, Path, dict[str, Any] | None]:
    d = Path(a.dir)
    if not d.is_dir():
        raise ValueError(f"{d} is not a directory")
    files = _batch_files(d)
    if not files:
        raise ValueError(f"{d} has no files")
    out = Path(a.out) if a.out else d.parent / (d.name + BATCH_SUFFIX)
    intent_file = pending.pending_path(out)
    intent = None if a.dry_run else _resume(intent_file)
    return d, files, out, intent_file, intent


def _batch_manifest(a: argparse.Namespace, d: Path, files: list[Path], intent_file: Path,
                    intent: dict[str, Any] | None) -> dict[str, Any]:
    if intent:  # the interrupted run's salts and root, so its memo can be found in the wallet's sent list
        manifest = intent["manifest"]
        now = {p.relative_to(d).as_posix(): p for p in files}
        if set(now) != {e["name"] for e in manifest["files"]} or any(
                hashing.commit_file(now[e["name"]], e.get("salt")) != e["commitment"] for e in manifest["files"]):
            raise ValueError(f"{d} changed since the interrupted seal recorded in {intent_file}; "
                             "check the wallet's sent list for its memo, then delete that file and seal again")
        return manifest
    entries = []
    for p in files:
        salt = hashing.new_salt() if a.salt else None
        entries.append({"name": p.relative_to(d).as_posix(), "commitment": hashing.commit_file(p, salt), "salt": salt})
    root = hashing.merkle_root([e["commitment"] for e in entries])
    return {"format": "mor-batch/1", "dir": d.name, "size": len(entries), "root": root,
            "salted": bool(a.salt), "memo": memo.batch_memo(root, len(entries), prev=a.replaces),
            "replaces": a.replaces or None, "files": entries, "txid": None, "chain": None, "created_at": _now()}


def cmd_batch(a: argparse.Namespace) -> int:
    d, files, out, intent_file, intent = _batch_dir(a)
    manifest = _batch_manifest(a, d, files, intent_file, intent)
    root, text, entries = manifest["root"], manifest["memo"], manifest["files"]
    print(f"batch: {len(entries)} files in {d}")
    print(f"root:  {root}")
    if a.dry_run:
        print(f"memo:  {text}\n(dry run: nothing sent)")
    else:
        chain = _sealing_chain(a)
        intent = intent or pending.new_intent(text, kind="batch", root=root, manifest=manifest)
        manifest["txid"] = _send_once(a, chain, intent_file, intent)
        manifest["chain"] = chain.name
    _write_json(out, manifest)
    pending.done(intent_file)
    print(f"manifest: {out}" + ("  (holds the salts: keep it private)" if a.salt else ""))
    if a.proofs:
        paths = write_proofs(manifest, Path(a.proofs))
        print(f"{len(paths)} proofs -> {a.proofs}  (one per file; after the seal is mined, "
              f"python -m mor proofs {out} --ufvk-file KEY adds the block height)")
    return 0


def _short(addr: str) -> str:
    return addr[:10] + "…" + addr[-6:]


def cmd_batch_send(a: argparse.Namespace) -> int:
    """One transaction: the batch root to the sealer, each file's inclusion proof to its recipient's wallet."""
    d, files, out, intent_file, intent = _batch_dir(a)
    manifest = _batch_manifest(a, d, files, intent_file, intent)
    if not manifest.get("outputs"):
        recipients = batchsend.load_recipients(a.to, [e["name"] for e in manifest["files"]], mock=a.chain == "mock")
        manifest["outputs"] = batchsend.outputs(manifest, recipients, a.each_zat, compact=a.compact)
        manifest["delivery"] = "batch-send"
    outs, n = manifest["outputs"], manifest["size"]
    fee = batchsend.zip317_fee(n)
    print(f"batch-send: {n} files in {d}, one transaction with {n + 1} outputs (+ change)")
    print(f"root:  {manifest['root']}")
    print(f"  output 0  sealer's own address  {manifest['memo']}")
    for i, o in enumerate(outs, 1):
        print(f"  output {i}  {_short(o['address'])}  {o['file']}: {o['form']} proof memo, {o['memo_bytes']} bytes")
    print(f"cost: ZIP 317 fee {fee} zat ({max(2, n + 2)} logical actions x 5000, one input note) + {n} x "
          f"{outs[0]['amount_zat']} zat to the recipients; the {a.amount_zat} zat of output 0 come back to the sealer")
    if a.dry_run:
        for o in outs:
            print(f"memo {o['file']}: {o['memo']}")
        print("(dry run: nothing sent)")
        return 0
    chain = _sealing_chain(a)
    intent = intent or pending.new_intent(manifest["memo"], kind="batch-send", root=manifest["root"], manifest=manifest)

    def send(text: str) -> str:
        txid = chain.send_many(text, outs, amount_zat=a.amount_zat)
        print(f"txid:  {txid}  (chain: {chain.name}, network: {chain.network()})")
        return txid

    txid, recovered = pending.send_once(chain, intent_file, intent, send)
    if recovered:
        print(f"txid:  {txid}  (already sent by the interrupted run; found in the wallet's sent list, nothing sent again)")
    manifest["txid"], manifest["chain"] = txid, chain.name
    _write_json(out, manifest)
    pending.done(intent_file)
    print(f"manifest: {out}  (holds the recipients' addresses" + (" and the salts" if manifest["salted"] else "")
          + ": keep it private)")
    if a.proofs:
        paths = write_proofs(manifest, Path(a.proofs))
        print(f"{len(paths)} proofs -> {a.proofs}  (each recipient's memo already holds the path"
              + ("; hand each recipient their salt with their file" if manifest["salted"] else "") + ")")
    print("each recipient: python -m mor verify FILE --inbox --seals SEALS.json --chain zecd --rpc THEIR_WALLET")
    return 0


def _verify_inbox(a: argparse.Namespace, c: str, proof: dict[str, Any] | None) -> int:
    """A recipient checks a file against the batch-send proof memo in their own wallet (or pasted with --memo)."""
    if a.memo:
        memos = [ChainMemo(a.txid or "", a.memo, None, None, 0)]
        where = "the pasted memo"
    else:
        key = read_viewing_key(a.inbox) if a.inbox else None
        if a.chain == "mock" and not key:
            raise ValueError("on the mock chain --inbox needs the recipient's own (mock) viewing key file")
        chain = open_chain(a, key)
        memos = chain.incoming_memos()
        where = f"the memos this wallet received ({chain.name}, {chain.network()})"
    candidates = [(m, pm) for m in memos if (pm := batchsend.parse_proof_memo(m.memo))]
    hits = [(m, pm) for m, pm in candidates if batchsend.check_memo(c, pm, proof)]
    hits.sort(key=lambda h: (h[0].height is None, h[0].height or 0, h[0].txid))
    if not hits:
        compact = sum(1 for _, pm in candidates if pm.path is None)
        print(f"NOT FOUND  commitment {c}\n        no proof memo in {where} leads from this file to a batch root"
              f" ({len(candidates)} proof memo(s) checked)")
        if compact and not proof:
            print(f"        {compact} of them are compact (path in the .mor-proof.json): add --proof FILE")
        return 1
    m, pm = hits[0]
    print(f"IN BATCH  commitment {c}\n        leaf {pm.index + 1} of {pm.size} of batch root {pm.root}")
    form = f"full path, {len(pm.path)} hash(es)" if pm.path is not None else "compact: path from the proof file"
    mined = f"block {m.height} ({str(m.time).replace('+00:00', '')} UTC)" if m.height is not None else "not mined yet"
    print(f"        proof memo ({form}) from {where}" + (f": tx {m.txid}, {mined}" if m.txid else ""))
    if not a.seals:
        print("        a proof memo can be sent by anyone: the root counts only if the SEALER's own output of that"
              " transaction carries it; add --seals SEALS.json (the sealer's published list)"
              + (f" or run python -m mor check-explorer {m.txid}" if m.txid else ""))
        print(NOTE_LINE)
        return 0
    seals = json.loads(Path(a.seals).read_text(encoding="utf-8"))
    if m.txid:
        s = batchsend.anchor(seals, m.txid, pm.root, pm.size)
    else:
        s = next((x for x in seals.get("seals", []) if x.get("kind") == "batch" and x.get("digest") == pm.root
                  and int(x.get("leaves") or 0) == pm.size), None)
    if not s:
        print(f"NOT SEALED  the sealer's list {Path(a.seals).name} has no batch seal of root {pm.root[:16]}…"
              + (f" in tx {m.txid}" if m.txid else "")
              + "\n        this proof memo is not backed by the sealer (sent by someone else, or the list is older)")
        return 1
    same = " in the same transaction" if m.txid else f" in tx {s['txid']}"
    print(f"SEALED    the sealer's own output{same} carries MOR1|{pm.root[:16]}…|B{pm.size}:"
          f" block {s.get('height')} ({str(s.get('time')).replace('+00:00', '')} UTC), list {Path(a.seals).name}"
          f" (viewing key {seals.get('viewing_key_sha256')}, {seals.get('network')})")
    print(NOTE_LINE)
    return 0


def make_proof(manifest: dict[str, Any], index: int, sealed: dict[str, Any] | None = None) -> dict[str, Any]:
    """Inclusion proof of one manifest entry. It carries this file's name, commitment and salt and the
    sibling hashes on its Merkle path; nothing else of the batch (no other name, salt or commitment)."""
    files = manifest["files"]
    entry = files[index]
    proof = {"format": "mor-proof/1", "file": entry["name"], "commitment": entry["commitment"],
             "salt": entry.get("salt"), "index": index, "size": len(files),
             "path": hashing.merkle_path([f["commitment"] for f in files], index), "root": manifest["root"],
             "memo": manifest.get("memo"), "txid": manifest.get("txid")}
    if manifest.get("outputs"):  # batch-send: the memo this file's recipient received in that transaction
        proof["proof_memo"] = manifest["outputs"][index]["memo"]
    if sealed:
        # where the root was found mined; a claim of the proof's maker, checked against the seal list
        # (web page) or the viewing key (mor verify --ufvk-file), never taken on trust
        proof["sealed"] = sealed
    assert check_proof(proof, entry["commitment"]) == manifest["root"]
    return proof


def proof_filename(name: str) -> str:
    return name.replace("/", "__") + PROOF_SUFFIX


def _batch_anchor(a: argparse.Namespace, manifest: dict[str, Any]) -> dict[str, Any] | None:
    """Earliest mined seal of the manifest's root under the viewing key, or None."""
    if not getattr(a, "ufvk_file", None):
        return None
    key = read_viewing_key(a.ufvk_file)
    chain = open_chain(a, key)
    r = find(manifest["root"], chain.outgoing_memos(), batch_root=manifest["root"], batch_size=len(manifest["files"]))
    if not r.first:
        return None
    block_hash = r.first.block_hash if hasattr(r.first, "block_hash") else None
    if not block_hash and hasattr(chain, "block_hash"):
        block_hash = chain.block_hash(r.first.height)
    sealed = {"txid": r.first.txid, "height": r.first.height, "time": r.first.time, "network": chain.network()}
    if block_hash:  # lets a later check notice a reorg (mor/finality.py)
        sealed["block_hash"] = block_hash
    return sealed


def write_proofs(manifest: dict[str, Any], out_dir: Path, sealed: dict[str, Any] | None = None) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, entry in enumerate(manifest["files"]):
        p = out_dir / proof_filename(entry["name"])
        _write_json(p, make_proof(manifest, i, sealed))
        paths.append(p)
    return paths


def cmd_proofs(a: argparse.Namespace) -> int:
    manifest = json.loads(Path(a.batch).read_text(encoding="utf-8"))
    sealed = _batch_anchor(a, manifest)
    if a.ufvk_file and not sealed:
        print(f"root {manifest['root']} is not (yet) mined under this viewing key; proofs written without 'sealed'")
    out = Path(a.out) if a.out else Path(a.batch).with_name(manifest.get("dir", "batch") + ".proofs")
    paths = write_proofs(manifest, out, sealed)
    print(f"{len(paths)} proofs -> {out}")
    if sealed:
        print(f"batch root sealed in tx {sealed['txid']} at block {sealed['height']} ({sealed['time']} UTC)")
    print("each proof reveals only its own file's name, commitment and salt; hand each one out with its file")
    return 0


def cmd_prove(a: argparse.Namespace) -> int:
    manifest = json.loads(Path(a.batch).read_text(encoding="utf-8"))
    files = manifest["files"]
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
    sealed = _batch_anchor(a, manifest)
    proof = make_proof(manifest, index, sealed)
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


def cmd_revoke(a: argparse.Namespace) -> int:
    text = memo.revoke_memo(a.commitment, a.reason)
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
                      "kind": s.kind, "digest": s.digest, "old": s.old or None, "leaves": s.leaves or None, "prev": s.prev or None,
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


def cmd_rows(a: argparse.Namespace) -> int:
    src = Path(a.file)
    out = Path(a.out) if a.out else src.with_name(src.stem + ".rows")
    paths = records.split_rows(src, out)
    print(f"{len(paths)} row file(s) -> {out}  (header + one row each)")
    print(f"next: python -m mor batch {out} --salt --proofs {out}.proofs   then hand out only the rows asked for,"
          " each with its proof")
    return 0


def cmd_statement(a: argparse.Namespace) -> int:
    if a.chain != "zecd":
        raise ValueError("statement reads a zecd wallet: add --chain zecd --rpc URL")
    chain = open_chain(a)
    entries: list[dict[str, Any]] = []
    skip = 0
    while True:
        page = chain.rpc.call("z_listtransactions", 500, skip, False) or []
        entries.extend(page)
        if len(page) < 500:
            break
        skip += 500
    rows = records.statement_from_entries(entries)
    Path(a.out).write_bytes(records.statement_csv(rows))
    print(f"{len(rows)} transaction(s) -> {a.out}  (network: {chain.network()}; addresses are left out)")
    return 0


def _resuming(path: Path) -> bool:
    """An unfinished seal of this file is recorded: keep the file as it is (``cmd_seal`` resumes it)."""
    return path.exists() and pending.pending_path(path.with_name(path.name + RECEIPT_SUFFIX)).exists()


def cmd_grant_spend(a: argparse.Namespace) -> int:
    from . import grants
    payment = None
    if a.paid_txid:
        payment = {"txid": a.paid_txid, "value_zat": a.paid_zat, "zreceipt": a.paid_zreceipt}
    doc = grants.spend_record(a.file, grant_id=a.grant, milestone=a.milestone, line=a.line, amount=a.amount,
                              currency=a.currency, date=a.date, description=a.description, payment=payment)
    rec = Path(a.out) if a.out else Path(a.file).with_name(Path(a.file).name + ".spend.json")
    if not _resuming(rec):
        grants.write_record(doc, rec)
    print(f"spend record: {rec}  ({a.amount} {a.currency} on {a.line!r}, receipt sha256 {doc['receipt_sha256'][:16]}...)")
    a.file, a.salt, a.receipt, a.replaces = str(rec), True, None, None
    return cmd_seal(a)


def _seal_list(paths: list[str]):
    from .chain import ChainMemo
    out = []
    for f in paths:
        for s in json.loads(Path(f).read_text(encoding="utf-8"))["seals"]:
            out.append(ChainMemo(s["txid"], s["memo"], s.get("height"), s.get("time"), s.get("confirmations") or 0))
    return out


def cmd_grant_check(a: argparse.Namespace) -> int:
    from . import grants
    if a.ufvk_file:
        chain = open_chain(a, read_viewing_key(a.ufvk_file))
        memos, source = chain.outgoing_memos(), f"the grantee's wallet, read with its viewing key ({chain.name})"
    elif a.seals:
        memos, source = _seal_list(a.seals), "published seal list, offline"
    else:
        raise ValueError("grant-check needs the grantee's viewing key (--ufvk-file) or a seal list (--seals)")
    r = grants.check_report(a.report, memos, source)
    print("\n".join(r.lines()))
    print("        a seal shows each record existed unchanged by its block; it does not show the invoice is genuine")
    return 0 if r.ok else 1


def cmd_funds_claim(a: argparse.Namespace) -> int:
    from . import funds
    t = funds.zat(a.min)
    chain = None if a.dry_run else _sealing_chain(a)
    net = chain.network() if chain else ("mock" if a.chain == "mock" else "test")
    out = Path(a.out)
    if not _resuming(out):  # a rerun after a failed send keeps the claim the intent record committed to
        _write_json(out, funds.claim(t, a.challenge, a.verifier, net, _now()))
    print(f"claim: {out}  (at least {a.min} ZEC, challenge {a.challenge!r}, for {a.verifier!r})")
    a.file, a.salt, a.receipt, a.replaces, a.amount_zat = str(out), True, None, None, t
    print(f"self-send of exactly {t} zat carries the seal; only the fee is spent")
    return cmd_seal(a)


def cmd_funds_check(a: argparse.Namespace) -> int:
    from . import funds
    salt = a.salt or (json.loads(Path(a.receipt).read_text(encoding="utf-8")).get("salt") if a.receipt else None)
    if a.zreceipt:
        r = funds.check_disclosed(a.claim, salt, records.load_disclosed(a.zreceipt), a.challenge, height=a.height)
    elif a.ufvk_file:
        chain = open_chain(a, read_viewing_key(a.ufvk_file))
        if chain.name != "zecd":
            raise ValueError("funds-check --ufvk-file needs a zecd watch-only wallet (--chain zecd)")
        entries, skip = [], 0
        while True:
            page = chain.rpc.call("z_listtransactions", 500, skip, False) or []
            entries.extend(page)
            if len(page) < 500:
                break
            skip += 500
        r = funds.check_entries(a.claim, salt, entries, a.challenge, chain.network())
    else:
        raise ValueError("funds-check needs --zreceipt (one output disclosed) or --ufvk-file (whole wallet)")
    print("\n".join(r.lines()))
    if a.zreceipt and r.ok:
        print(f"        block: python -m mor check-explorer {r.txid}" + (f" --height {a.height}" if a.height else ""))
    return 0 if r.ok else 1


def cmd_disclose(a: argparse.Namespace) -> int:
    from . import disclosure
    texts = [Path(r).read_text(encoding="utf-8").strip() if Path(r).is_file() else r for r in a.receipts]
    d = disclosure.build(texts, a.msg)
    print("\n".join(disclosure.preview(d)))
    print(f"digest: {disclosure.digest(d)}  (ZIP 311 BLAKE2b-256 personalisation; unsigned: no spend)")
    if a.out:
        _write_json(Path(a.out), d)
        print(f"written: {a.out}")
    return 0


def cmd_disclosure_check(a: argparse.Namespace) -> int:
    from . import disclosure
    d = disclosure.load(a.disclosure)
    rec = [records.load_disclosed(f) for f in a.recovered or []]
    r = disclosure.check(d, rec, a.challenge, a.file, a.salt)
    print("\n".join(r.lines()))
    return 0 if r.ok else 1


def cmd_resources(a: argparse.Namespace) -> int:
    from .resources import main as run
    return run((["--run"] if a.run else []) + (["--json"] if a.json else []))


def cmd_site(a: argparse.Namespace) -> int:
    from .site import build
    out = Path(a.out)
    files = build(out)
    print(f"web/example.js regenerated; {len(files)} file(s) -> {out}")
    print(f"Open {out / 'index.html'} in a browser, or upload the folder {out} as it is to any static host.")
    return 0


def cmd_check_testnet(a: argparse.Namespace) -> int:
    from .testnet import run
    return run(a.dir, a.ufvk_file, a.birthday_file, a.offline, a.name, a.port, a.distro, a.timeout, a.keep)


def cmd_check_explorer(a: argparse.Namespace) -> int:
    from .explorer import run
    return run(a.txid, a.height, a.seals or [], min_conf=a.min_conf, block_hash=a.block_hash, steps=a.steps)


def cmd_verify_zots(a: argparse.Namespace) -> int:
    from .zots import run
    chain = light = None
    if a.ufvk_file and a.light:
        from . import lightvk
        key = read_viewing_key(a.ufvk_file)
        net = key_network(key)

        def light(txid: str):
            if a.tx_hex:
                raw = Path(a.tx_hex).read_text(encoding="utf-8")
            else:
                raw = lightvk.fetch_raw_explorer(txid, net)
            rep = lightvk.open_tx(key, raw, net, a.vk_tool)
            if rep.get("txid") != txid:
                raise lightvk.LightError(f"the raw transaction is {rep.get('txid')}, not {txid}")
            return [(o.pool, o.index, o.how, o.memo) for o in lightvk.opened_outputs(rep)]
    elif a.ufvk_file:
        if a.chain != "zecd":
            print("--ufvk-file needs --chain zecd: a watch-only zecd wallet made from that viewing key")
            return 2
        chain = open_chain(a, read_viewing_key(a.ufvk_file))
    return run(a.receipt, a.file, a.explorer, chain,
               min_conf=a.min_conf if a.min_conf is not None else finality.DEFAULT_MIN_CONF, light=light)


def cmd_tender(a: argparse.Namespace) -> int:
    from .tender import run
    return run(a.dir, a.deadline_height, a.min_conf)


def _key_memos(a: argparse.Namespace):
    """The sealer's memos read with --ufvk-file (None: use the public explorer), and the confirmations to ask."""
    if not a.ufvk_file:
        return None, a.min_conf if a.min_conf is not None else finality.DEFAULT_MIN_CONF
    key = read_viewing_key(a.ufvk_file)
    chain = open_chain(a, key)
    return chain.outgoing_memos(), a.min_conf if a.min_conf is not None else finality.default_min_conf(chain.name)


def cmd_priority(a: argparse.Namespace) -> int:
    from .priority import run
    memos, min_conf = _key_memos(a)
    return run(a.dir, min_conf, memos=memos, rules_dir=a.rules)


def cmd_rules_at(a: argparse.Namespace) -> int:
    from .rules import RulesError, run
    memos, min_conf = _key_memos(a)
    try:
        return run(a.dir, a.block, min_conf, memos=memos)
    except RulesError as e:
        print(f"FAIL  {e}")
        return 1


def cmd_attacks(a: argparse.Namespace) -> int:
    from . import attacks
    return attacks.main(n=a.n, seed=a.seed, verbose=a.verbose)


def cmd_scenarios(a: argparse.Namespace) -> int:
    from . import scenarios
    return scenarios.main(live=a.live, only=a.only, verbose=a.verbose)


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
    g.add_argument("--min-conf", type=int, default=None, metavar="N",
                   help=f"confirmations before a seal counts as final (default {finality.DEFAULT_MIN_CONF}; "
                   f"{finality.MOCK_MIN_CONF} on the mock chain)")

    ap = argparse.ArgumentParser(prog="python -m mor", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"mor {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("seal", parents=[common], help="seal one file")
    p.add_argument("file")
    p.add_argument("--salt", action="store_true", help="salted commitment (stops guessing attacks)")
    p.add_argument("--receipt", help=f"receipt path (default FILE{RECEIPT_SUFFIX})")
    p.add_argument("--replaces", metavar="TXID", help="txid of the earlier seal this one replaces (a new version)")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_seal)

    p = sub.add_parser("link", help="ZIP 321 payment link that seals FILE from any wallet (sent to itself)")
    p.add_argument("file")
    p.add_argument("--to", required=True, metavar="UA", help="the sealing wallet's own unified address")
    p.add_argument("--amount", default="0.0001", help="ZEC sent to yourself (comes back; only the fee is spent)")
    p.add_argument("--salt", action="store_true", help="salted commitment (stops guessing attacks)")
    p.add_argument("--receipt", help=f"receipt path (default FILE{RECEIPT_SUFFIX})")
    p.add_argument("--replaces", metavar="TXID", help="txid of the earlier seal this one replaces (a new version)")
    p.set_defaults(fn=cmd_link)

    p = sub.add_parser("verify", parents=[common], help="verify a file against the sealer's viewing key")
    p.add_argument("file", nargs="?")
    p.add_argument("--file", dest="file_opt", metavar="FILE", help="the same as the FILE argument")
    p.add_argument("--ufvk-file", help="the sealer's viewing key (required unless --proof is given)")
    p.add_argument("--ufvk", help="the viewing key as text ('-' reads stdin); with --txid: the light check, no wallet")
    p.add_argument("--salt", help="64 hex chars, given by the owner")
    p.add_argument("--receipt", help="take the salt from a seal receipt")
    p.add_argument("--proof", help=f"batch inclusion proof ({PROOF_SUFFIX})")
    p.add_argument("--json", action="store_true")
    p.add_argument("--deadline-height", type=int, metavar="H", help="sealed submission: ON TIME only if mined at block H or earlier")
    p.add_argument("--deadline", metavar="TIME", help="the same by block time, e.g. 2026-12-20T18:59:00Z (approximate)")
    p.add_argument("--zreceipt", metavar="FILE", help="what `zreceipt verify` printed for one output of the seal"
                   " transaction: check the file against it without any viewing key")
    p.add_argument("--inbox", nargs="?", const="", metavar="MY_UFVK_FILE",
                   help="recipient of a batch-send: find the proof memo among the memos THIS wallet received "
                        "(--chain zecd --rpc YOUR_WALLET; on the mock chain give your own mock viewing key file)")
    p.add_argument("--memo", help="recipient: the proof memo text (MOR1P|...) as any wallet app shows it")
    p.add_argument("--txid", help="with --memo: the transaction it arrived in; with --ufvk/--ufvk-file: check only "
                   "this transaction, opened on this machine by tools/mor-vk (no wallet, no sync)")
    p.add_argument("--tx-hex", metavar="FILE", help="light check: the raw transaction from a file (no network)")
    p.add_argument("--tx-source", choices=("explorer", "node"), default="explorer",
                   help="light check: fetch the raw transaction from the public explorer (default) or from "
                        "--rpc with getrawtransaction")
    p.add_argument("--vk-tool", metavar="CMD", help="light check: how to run mor-vk (default: MOR_VK, "
                   "tools/mor-vk/target/release, PATH)")
    p.add_argument("--seals", metavar="LIST", help="with --inbox/--memo: the sealer's published seal list "
                   "(mor-seals/1); the root must be the sealer's own seal in that same transaction")
    p.set_defaults(fn=cmd_verify)

    p = sub.add_parser("who", parents=[common], help="was this sealed by the wallet whose viewing key an organization published?")
    p.add_argument("file")
    p.add_argument("--ufvk-file", help="the organization's published viewing key (file)")
    p.add_argument("--ufvk", help="the same key pasted as text; '-' reads it from stdin (keeps it out of shell history)")
    p.add_argument("--org", help="name of the organization, for the report only")
    p.add_argument("--txid", help="transaction the receipt/proof names (read from --receipt/--proof if not given)")
    p.add_argument("--salt", help="64 hex chars, given by the owner")
    p.add_argument("--receipt", help="seal receipt (salt and txid)")
    p.add_argument("--proof", help=f"batch inclusion proof ({PROOF_SUFFIX})")
    p.set_defaults(fn=cmd_who)

    p = sub.add_parser("batch", parents=[common], help="seal every file of a directory with one memo")
    p.add_argument("dir")
    p.add_argument("--salt", action="store_true", help="one random salt per file")
    p.add_argument("--out", help=f"manifest path (default DIR{BATCH_SUFFIX})")
    p.add_argument("--replaces", metavar="TXID", help="txid of the earlier batch seal this one replaces")
    p.add_argument("--proofs", metavar="DIR", help="also write one inclusion proof per file into DIR")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_batch)

    p = sub.add_parser("batch-send", parents=[common], help="one transaction: the batch root to the sealer, and each "
                       "file's inclusion proof in a memo to its recipient's wallet")
    p.add_argument("dir")
    p.add_argument("--to", required=True, metavar="recipients.json",
                   help="file name -> recipient's unified address (u1... / utest1...), one distinct address per file")
    p.add_argument("--salt", action="store_true", help="salted commitments (hand each recipient their salt)")
    p.add_argument("--proofs", metavar="OUT", help="also write one .mor-proof.json per file into OUT")
    p.add_argument("--out", help=f"manifest path (default DIR{BATCH_SUFFIX})")
    p.add_argument("--replaces", metavar="TXID", help="txid of the earlier batch seal this one replaces")
    p.add_argument("--each-zat", type=int, default=batchsend.EACH_ZAT,
                   help="value of each recipient output in zatoshi (the recipient keeps it)")
    p.add_argument("--compact", action="store_true", help="compact proof memos (path hash) even when the path fits")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_batch_send)

    p = sub.add_parser("prove", parents=[common], help="inclusion proof of one file in a batch")
    p.add_argument("file")
    p.add_argument("--batch", required=True)
    p.add_argument("--ufvk-file")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_prove)

    p = sub.add_parser("proofs", parents=[common], help="one inclusion proof per file of a batch manifest")
    p.add_argument("batch", help=f"the manifest ({BATCH_SUFFIX})")
    p.add_argument("--ufvk-file", help="look the root up on chain and record tx, height and time in every proof")
    p.add_argument("--out", help="output directory (default <dir>.proofs next to the manifest)")
    p.set_defaults(fn=cmd_proofs)

    p = sub.add_parser("supersede", parents=[common], help="mark OLD commitment as replaced by NEW")
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_supersede)

    p = sub.add_parser("revoke", parents=[common], help="withdraw a sealed commitment (a revoked diploma or "
                       "certificate): verify and who then answer REVOKED and exit 1")
    p.add_argument("commitment", help="the commitment to withdraw (a file's or a batch leaf's, as verify prints it)")
    p.add_argument("--reason", help="optional public short code, e.g. issued-in-error (a-z, 0-9, '-')")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_revoke)

    p = sub.add_parser("export", parents=[common], help="seal list JSON for web/index.html")
    p.add_argument("--ufvk-file", required=True)
    p.add_argument("-o", "--out", default="seals.json")
    p.set_defaults(fn=cmd_export)

    p = sub.add_parser("site", help="static web checker with the sealed Ashyq Qor example, ready to upload")
    p.add_argument("--out", default="dist/site")
    p.set_defaults(fn=cmd_site)

    p = sub.add_parser("check-testnet", help="re-check the sealed examples/ documents: offline, and through a separate watch-only wallet")
    p.add_argument("--dir", default=None, help="one folder with documents/, proofs/ and seals.testnet.json "
                   "(default: every such folder under examples/)")
    p.add_argument("--ufvk-file", default="proof/sealer.ufvk.txt", help="the published viewing key")
    p.add_argument("--birthday-file", default="proof/sealer.birthday.txt", help="the published wallet birthday height")
    p.add_argument("--offline", action="store_true", help="only the offline part")
    p.add_argument("--name", default="morcheck", help="watch-only wallet name (default morcheck)")
    p.add_argument("--port", type=int, default=18332, help="its RPC port (default 18332)")
    p.add_argument("--distro", default="Ubuntu", help="WSL distribution")
    p.add_argument("--timeout", type=int, default=900, help="seconds to wait for the wallet to sync")
    p.add_argument("--keep", action="store_true", help="do not print the hint about stopping the wallet")
    p.set_defaults(fn=cmd_check_testnet)

    p = sub.add_parser("check-explorer", help="ask a public testnet explorer whether each seal transaction is mined "
                       "at its stated block (network request; the memo stays unreadable to it)")
    p.add_argument("txid", nargs="?", help="one transaction (default: every seal of the published seal lists)")
    p.add_argument("--height", type=int, help="the block height the proof or seal list states for TXID")
    p.add_argument("--seals", action="append", metavar="FILE", help="seal list(s) to take transactions from")
    p.add_argument("--min-conf", type=int, default=finality.DEFAULT_MIN_CONF, metavar="N",
                   help=f"confirmations before a seal counts as final (default {finality.DEFAULT_MIN_CONF})")
    p.add_argument("--block-hash", help="the block hash recorded for TXID earlier: a different one now means a reorg")
    p.add_argument("--steps", action="store_true", help="every step of every seal instead of one table row each")
    p.set_defaults(fn=cmd_check_explorer)

    p = sub.add_parser("verify-zots", parents=[common], help="check a zOpenTimestamps (.zots) or ProofStamp batch "
                       "receipt with Mör's code: file hash, batch path, explorer, memo read with the issuer's viewing key")
    p.add_argument("receipt", help=".zots JSON receipt, or a ProofStamp *.proofstamp.json batch receipt")
    p.add_argument("--file", help="the document the receipt is for")
    p.add_argument("--explorer", action="store_true", help="also ask the public testnet explorer about the transaction")
    p.add_argument("--ufvk-file", help="the issuer's viewing key; needs --chain zecd (a watch-only wallet from it)"
                   " or --light")
    p.add_argument("--light", action="store_true", help="with --ufvk-file: no wallet; fetch each stamped transaction"
                   " and open it on this machine with tools/mor-vk")
    p.add_argument("--tx-hex", metavar="FILE", help="with --light: the raw transaction from a file (no network)")
    p.add_argument("--vk-tool", metavar="CMD", help="with --light: how to run mor-vk (default: MOR_VK, "
                   "tools/mor-vk/target/release, PATH)")
    p.set_defaults(fn=cmd_verify_zots)

    p = sub.add_parser("tender", help="sealed entries of a call: ON TIME / LATE against its deadline block, "
                       "checked through a public explorer (no wallet, no key)")
    p.add_argument("dir", help="folder with call.json, the entry files and their .mor.json receipts")
    p.add_argument("--deadline-height", type=int, metavar="H", help="deadline block (default: call.json)")
    p.add_argument("--min-conf", type=int, default=finality.DEFAULT_MIN_CONF, metavar="N",
                   help=f"confirmations before an on-time entry counts (default {finality.DEFAULT_MIN_CONF})")
    p.set_defaults(fn=cmd_tender)

    p = sub.add_parser("priority", parents=[common], help="who reported it first (bug report, invention, idea): "
                       "sealed reports ranked FIRST, SECOND, ... by block, the reports themselves never shown")
    p.add_argument("dir", help="folder with the report files and their .mor.json receipts (one issue per folder)")
    p.add_argument("--rules", metavar="DIR", help="folder of sealed rule versions: show the version in force at "
                   "each report's block (see rules-at)")
    p.add_argument("--ufvk-file", help="read the memos with the sealer's viewing key instead of a public explorer")
    p.set_defaults(fn=cmd_priority)

    p = sub.add_parser("rules-at", parents=[common], help="which version of a sealed document (rules, terms, a "
                       "policy) was in force at block N; versions chained with seal --replaces")
    p.add_argument("dir", nargs="?", default=".", help="folder with the versions and their .mor.json receipts")
    p.add_argument("--block", type=int, required=True, metavar="N", help="the block height to ask about")
    p.add_argument("--ufvk-file", help="read the memos with the sealer's viewing key instead of a public explorer")
    p.set_defaults(fn=cmd_rules_at)

    p = sub.add_parser("rows", help="one file per row of a CSV statement, to seal as a batch and disclose row by row")
    p.add_argument("file")
    p.add_argument("--out", help="output directory (default <stem>.rows next to the file)")
    p.set_defaults(fn=cmd_rows)

    p = sub.add_parser("statement", parents=[common], help="per-transaction CSV of a zecd wallet (no addresses)")
    p.add_argument("-o", "--out", default="statement.csv")
    p.set_defaults(fn=cmd_statement)

    p = sub.add_parser("grant-spend", parents=[common], help="seal one grant spend: a record of the receipt file's "
                       "hash, amount, grant and budget line (salted)")
    p.add_argument("file", help="the invoice or receipt file")
    p.add_argument("--grant", required=True, help="grant id")
    p.add_argument("--milestone", default="", help="milestone name")
    p.add_argument("--line", required=True, help="approved budget line the spend is charged to")
    p.add_argument("--amount", required=True, help="amount, e.g. 400.00")
    p.add_argument("--currency", default="USD")
    p.add_argument("--date", default="", help="date on the receipt")
    p.add_argument("--description", default="")
    p.add_argument("--paid-txid", help="if paid in ZEC: the payment transaction")
    p.add_argument("--paid-zat", type=int, help="its value in zatoshi")
    p.add_argument("--paid-zreceipt", help="path (relative to the record) of the zreceipt that shows it")
    p.add_argument("--out", help="spend record path (default RECEIPT.spend.json)")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_grant_spend)

    p = sub.add_parser("grant-check", parents=[common], help="reviewer: match a milestone report's sealed spends "
                       "against the approved budget and the reported total")
    p.add_argument("report", help="mor-grant-report/1 JSON")
    p.add_argument("--ufvk-file", help="the grantee's viewing key (checks the seals on chain)")
    p.add_argument("--seals", action="append", metavar="FILE", help="published seal list (offline check)")
    p.set_defaults(fn=cmd_grant_check)

    p = sub.add_parser("funds-claim", parents=[common], help="proof of funds: write a claim for a verifier's "
                       "challenge and seal it in a self-send worth exactly the threshold")
    p.add_argument("--min", required=True, help="threshold in ZEC, e.g. 0.005")
    p.add_argument("--challenge", required=True, help="fresh text chosen by the verifier")
    p.add_argument("--verifier", default="", help="who the claim is for")
    p.add_argument("-o", "--out", default="funds-claim.json")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_funds_claim)

    p = sub.add_parser("funds-check", parents=[common], help="verifier: check a proof-of-funds claim with a "
                       "zreceipt of its output or the wallet's viewing key")
    p.add_argument("claim")
    p.add_argument("--receipt", help="the claim's seal receipt (holds the salt)")
    p.add_argument("--salt", help="the claim's salt (instead of --receipt)")
    p.add_argument("--challenge", help="the challenge you gave (checked against the claim)")
    p.add_argument("--zreceipt", help="zreceipt verify output for the sealing output (no viewing key)")
    p.add_argument("--height", type=int, help="block of the transaction (from mor check-explorer)")
    p.add_argument("--ufvk-file", help="the wallet's viewing key (also shows the wallet itself sent it)")
    p.set_defaults(fn=cmd_funds_check)

    p = sub.add_parser("disclose", help="ZIP 311 output disclosure built from zreceipt receipts, with a preview")
    p.add_argument("receipts", nargs="+", help="zrcpt1... text or a .zrcpt.txt file (one transaction)")
    p.add_argument("--msg", default="", help="ZIP 311 msg, e.g. the verifier's challenge")
    p.add_argument("-o", "--out", help="write the disclosure JSON here")
    p.set_defaults(fn=cmd_disclose)

    p = sub.add_parser("disclosure-check", help="verifier: check a ZIP 311 output disclosure")
    p.add_argument("disclosure")
    p.add_argument("--recovered", action="append", metavar="V.json",
                   help="zreceipt verify output for a disclosed output (step 5)")
    p.add_argument("--challenge", help="the challenge you gave (compared with msg)")
    p.add_argument("--file", help="a file whose seal should be one of the disclosed memos")
    p.add_argument("--salt", help="that file's salt")
    p.set_defaults(fn=cmd_disclosure_check)

    p = sub.add_parser("resources", help="each listed resource: what it offers, what Mör does with a test, what not; "
                       "fails if a test or run named is missing")
    p.add_argument("--run", action="store_true", help="also run every mapped test")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_resources)

    p = sub.add_parser("scenarios", help="15 trap questions (changed byte, stranger's wallet, swapped salt, lying "
                       "explorer, ...): each attack is run offline and its verdict checked (docs/SCENARIOS.md)")
    p.add_argument("--live", action="store_true", help="also 3 read-only checks against the public explorer and "
                   "the online checker (SKIP without network or with MOR_NO_NETWORK=1)")
    p.add_argument("--only", type=int, nargs="+", metavar="N", help="run only these scenario numbers")
    p.add_argument("-v", "--verbose", action="store_true", help="print every check, not only failures")
    p.set_defaults(fn=cmd_scenarios)

    p = sub.add_parser("attacks", help="named tampering tricks (changed byte, swapped file, another leaf's proof, "
                       "reordered batch, wrong department key, replayed old version, ...) run offline against verify: "
                       "every attack must be CAUGHT, every honest case OK; plus N random single-byte edits")
    p.add_argument("--n", type=int, default=32, help="random honest files and random single-byte edits (default 32)")
    p.add_argument("--seed", type=int, default=20261220, help="seed of the random run (default 20261220)")
    p.add_argument("-v", "--verbose", action="store_true", help="print the verifier output of failed tricks in full")
    p.set_defaults(fn=cmd_attacks)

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
