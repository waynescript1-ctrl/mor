"""ZIP 311 payment disclosures, output part only: build, preview and check one for Mör's seals and payments.

ZIP 311 (Draft, https://zips.z.cash/zip-0311) defines a payment disclosure as ``txid``, ``msg`` (for example a
verifier's challenge), ``transparentInputs``, ``saplingSpends`` (each with a spend proof and a
``spendAuthSig`` over a ZIP 311 digest) and ``saplingOutputs`` (each an ``index`` and the ``ock`` that recovers
that output). Its verifier checks the structure (step 1), verifies every spend signature and proof against
``digest = BLAKE2b-256("ZIP311Signed" || coinType, unsignedPaymentDisclosure)`` (steps 2 to 4), and recovers
every output with its ``ock`` (step 5).

What this module does, and what it does not:

* ``build``: a disclosure document from zreceipt receipts (``zrcpt1...``, each one ``(txid, pool, index,
  ock)``), with ``msg``. Its outputs are Ironwood/Orchard outputs, which ZIP 311 does not cover yet ("TODO:
  Add support for Orchard"); zreceipt extends the output step to them.
* ``unsigned_encoding`` / ``digest``: ZIP 311 leaves the encoding a TODO, so the encoding here is Mör's own
  (canonical JSON of the five ZIP 311 fields); the digest uses ZIP 311's BLAKE2b-256 personalisation
  ``"ZIP311Signed" || coinType`` (SLIP-44 coin type, 4 bytes little-endian: 133 mainnet, 1 testnet).
  Nothing signs it: there is no spend.
* ``preview``: what the verifier will learn, output by output, and what not, before the file is handed over.
* ``check``: ZIP 311 step 1 (txid, unique indices, at least one spend or transparent input), the challenge in
  ``msg``, and step 5 as done by ``zreceipt verify`` (Mör reads its result; it does not decrypt outputs
  itself). Optionally: is one disclosed memo a Mör seal of a given file.

Not done, and said with every result: spends (proof and ``spendAuthSig``), so a disclosure here never shows who
sent the transaction, and ZIP 311 step 1 itself calls a disclosure without a spend or transparent input
invalid; ``msg`` is bound to nothing without that signature (anyone can edit it), so a challenge must also be
inside something sealed, as ``mor funds-claim`` does; the raw transaction is not parsed here (``zreceipt
verify`` checks the outputs against it).
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from . import hashing, memo

FORMAT = "mor-zip311-outputs/1"
COIN_TYPE = {"main": 133, "test": 1}
PERSONAL = b"ZIP311Signed"
_TXID = re.compile(r"^[0-9a-f]{64}$")
_OCK = re.compile(r"^[0-9a-f]{64}$")
POOLS = ("sapling", "orchard", "ironwood")

INCOMPLETE = ("not a complete ZIP 311 disclosure: no spend (proof + spendAuthSig), so it does not show who sent "
              "the transaction, and msg is not signed")


def parse_zrcpt(text: str) -> dict[str, Any]:
    """One zreceipt receipt ``zrcpt1<base64url JSON>``: v, net, txid, pool, index, ock."""
    t = text.strip()
    if not t.startswith("zrcpt1"):
        raise ValueError("not a zreceipt (zrcpt1...)")
    body = t[len("zrcpt1"):]
    try:
        std = body.replace("-", "+").replace("_", "/")
        doc = json.loads(base64.b64decode(std + "=" * (-len(std) % 4), validate=True))
    except (ValueError, json.JSONDecodeError):
        raise ValueError("zreceipt: not base64 JSON") from None
    if not isinstance(doc, dict) or doc.get("v") != 1:
        raise ValueError("zreceipt: unknown version")
    if doc.get("net") not in COIN_TYPE or not _TXID.match(str(doc.get("txid", ""))):
        raise ValueError("zreceipt: needs net main|test and a 64-hex txid")
    if doc.get("pool") not in POOLS or not isinstance(doc.get("index"), int) or doc["index"] < 0:
        raise ValueError("zreceipt: needs a pool and an output index")
    if not _OCK.match(str(doc.get("ock", ""))):
        raise ValueError("zreceipt: needs a 32-byte ock")
    return doc


def build(receipts: Iterable[str], msg: str = "") -> dict[str, Any]:
    rs = [parse_zrcpt(r) for r in receipts]
    if not rs:
        raise ValueError("give at least one zreceipt")
    txids, nets = {r["txid"] for r in rs}, {r["net"] for r in rs}
    if len(txids) != 1 or len(nets) != 1:
        raise ValueError("a disclosure covers one transaction: the receipts name different transactions or networks")
    return {"format": FORMAT, "zip": "ZIP 311 (Draft), output part; encoding is Mör's own (ZIP 311: TODO)",
            "net": rs[0]["net"], "txid": rs[0]["txid"], "msg": msg, "transparentInputs": [], "saplingSpends": [],
            "outputs": [{"pool": r["pool"], "index": r["index"], "ock": r["ock"]} for r in rs]}


def load(path: str | Path) -> dict[str, Any]:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(d, dict) or d.get("format") != FORMAT:
        raise ValueError(f"{path}: not a {FORMAT} file")
    return d


def unsigned_encoding(d: dict[str, Any]) -> bytes:
    """The five ZIP 311 fields, canonical JSON (sorted keys, no spaces, UTF-8)."""
    body = {k: d.get(k) for k in ("txid", "msg", "transparentInputs", "saplingSpends", "outputs")}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(d: dict[str, Any]) -> str:
    """BLAKE2b-256 with personalisation "ZIP311Signed" || coinType (u32 little-endian), as in ZIP 311."""
    person = PERSONAL + struct.pack("<I", COIN_TYPE[d["net"]])
    return hashlib.blake2b(unsigned_encoding(d), digest_size=32, person=person).hexdigest()


def preview(d: dict[str, Any]) -> list[str]:
    """What the verifier learns from this disclosure, and what not (the SDK idea of a disclosure preview)."""
    out = [f"disclosure of tx {d['txid']} ({d['net']}net), {len(d['outputs'])} output(s):"]
    for o in d["outputs"]:
        out.append(f"  {o['pool']} output {o['index']}: its value, recipient address and memo")
    out.append(f"  msg: {d['msg']!r}" if d.get("msg") else "  msg: (empty)")
    out.append("not disclosed: the other outputs and every spend of the transaction, the wallet's balance, "
               "other transactions, any viewing or spending key")
    out.append("anyone holding this file can recover these outputs; hand it only to the verifier")
    return out


@dataclass
class Result:
    ok: bool
    checks: list[tuple[bool, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    digest: str = ""

    def lines(self) -> list[str]:
        out = [f"  {'OK  ' if ok else 'FAIL'}  {t}" for ok, t in self.checks]
        out += [f"  NOTE  {t}" for t in self.notes]
        out.append(f"  digest (ZIP 311 BLAKE2b-256 personalisation, over Mör's encoding): {self.digest}")
        out.append("OUTPUTS DISCLOSED  every disclosed output was recovered and matches" if self.ok
                   else "NOT DISCLOSED  see FAIL lines")
        out.append("        " + INCOMPLETE)
        return out


def check(d: dict[str, Any], recovered: Iterable[dict[str, Any]], challenge: str | None = None,
          file: str | Path | None = None, salt: str | None = None) -> Result:
    """``recovered``: what ``zreceipt verify --tx RAW --receipt R`` printed for each output (records.load_disclosed)."""
    r = Result(ok=False, digest=digest(d))
    rec = list(recovered)
    outs = d.get("outputs") or []
    keys = [(o.get("pool"), o.get("index")) for o in outs]
    r.checks.append((bool(outs), f"{len(outs)} output(s) disclosed" if outs else "no output disclosed"))
    r.checks.append((len(set(keys)) == len(keys), "output indices are unique" if len(set(keys)) == len(keys)
                     else "an output is disclosed twice (ZIP 311 step 1: indices must be unique)"))
    if d.get("saplingSpends") or d.get("transparentInputs"):
        r.checks.append((False, "the disclosure has spends or transparent inputs; Mör cannot verify their proofs "
                                "or signatures"))
    else:
        r.notes.append("ZIP 311 step 1 requires at least one spend or transparent input; this has none")
    for o in outs:
        hit = [x for x in rec if x.get("txid") == d["txid"] and x.get("pool") == o.get("pool")
               and int(x.get("index", -1)) == int(o.get("index", -2))]
        r.checks.append((bool(hit), f"{o.get('pool')} output {o.get('index')}: recovered by zreceipt verify, "
                         f"{hit[0].get('value_zat')} zat, memo {str(hit[0].get('memo'))[:40]!r}" if hit else
                         f"{o.get('pool')} output {o.get('index')}: no zreceipt verify result for it in tx "
                         f"{d['txid'][:12]}... (step 5 not shown)"))
    others = [x for x in rec if x.get("txid") != d["txid"]]
    if others:
        r.checks.append((False, f"a recovered output is of another transaction ({others[0].get('txid', '')[:12]}...)"))
    if challenge is not None:
        same = d.get("msg") == challenge
        r.checks.append((same, "msg carries your challenge" if same else "msg carries a different challenge"))
        r.notes.append("msg is not signed here (no spend): put the challenge inside something sealed as well")
    if file is not None:
        c = hashing.commit_file(file, salt)
        memos = [memo.parse(str(x.get("memo") or "")) for x in rec if x.get("txid") == d["txid"]]
        sealed = any(m.kind in ("file", "salted") and m.digest == c for m in memos)
        r.checks.append((sealed, f"a disclosed memo is the seal of {Path(file).name}" if sealed
                         else f"no disclosed memo is a seal of {Path(file).name}"))
    r.ok = all(ok for ok, _ in r.checks)
    return r
