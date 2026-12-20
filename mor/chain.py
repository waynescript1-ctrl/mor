"""Chain backends: a real zecd wallet over JSON-RPC, and a file-backed mock for offline demos and tests.

Both answer the same two questions:

* ``seal(memo)``: the sealer sends a shielded transaction to its OWN address with the memo, and gets a txid;
* ``outgoing_memos()``: every memo the key holder wrote on an outgoing note, with block height and time.

Why only memos of transactions the key holder SPENT in count: a viewing key also shows memos that strangers SENT to the sealer's
address, and anyone can send a transaction with any memo to a published address. Only the holder
of the spending key can create an outgoing note, so a seal is accepted only from a transaction with a ``category == send``
entries. A memo that merely arrived is never treated as a seal (tests/test_chain.py covers it).

The zecd JSON-RPC client and the ``z_sendmany`` + ``z_waitforoperation`` flow are copied and trimmed
from ashyq-qor core/chain_zecd.py (our earlier Zcash testnet project, see README "Existing work").
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from .memo import memo_to_text

ZAT_PER_ZEC = 100_000_000
DEFAULT_URL = "http://127.0.0.1:18242/"
DEFAULT_USER = "zec"
PAGE = 500


class ChainError(RuntimeError):
    pass


@dataclass(frozen=True)
class ChainMemo:
    txid: str
    memo: str
    height: int | None  # None while unmined
    time: str | None  # ISO 8601 UTC block time, None while unmined
    confirmations: int
    block_hash: str | None = None  # hash of the block that mined it, when the wallet reports one


def _iso(ts: Any) -> str | None:
    try:
        return datetime.fromtimestamp(int(ts), timezone.utc).replace(microsecond=0).isoformat()
    except (TypeError, ValueError, OSError):
        return None


# --- zecd ---------------------------------------------------------------------


class ZecdRpc:
    """Minimal JSON-RPC 1.0 client for zecd (HTTP Basic auth). From ashyq-qor core/chain_zecd.py."""

    def __init__(self, url: str, user: str, password: str, timeout: float = 60.0):
        self.url = url if url.endswith("/") else url + "/"
        self.timeout = timeout
        self._auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
        self._id = 0

    def call(self, method: str, *params: Any) -> Any:
        self._id += 1
        body = json.dumps({"jsonrpc": "1.0", "id": self._id, "method": method, "params": list(params)}).encode()
        req = urllib.request.Request(self.url, data=body, method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": self._auth})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            raw = e.read()
            if not raw or e.code == 401:
                raise ChainError(f"{method}: HTTP {e.code} {e.reason}") from None
        except (urllib.error.URLError, OSError) as e:
            raise ChainError(f"{method}: zecd unreachable at {self.url}: {e}") from None
        try:
            doc = json.loads(raw)
        except ValueError:
            raise ChainError(f"{method}: non-JSON reply") from None
        if doc.get("error"):
            raise ChainError(f"{method}: {doc['error'].get('message')}")
        return doc.get("result")


def read_env_file(path: str | Path) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return out
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def outgoing_from_entries(entries: list[dict[str, Any]]) -> list[ChainMemo]:
    """zecd z_listtransactions entries -> memos the wallet wrote on outgoing notes (one per txid+memo)."""
    # A tx counts as written by the key holder only if the wallet SPENT in it (a "send" entry). zecd lists a
    # self-send as "send" + "receive" rows and the memo may sit on either, so every memo of such a tx is
    # taken; a tx with only "receive" rows came from someone else and is ignored.
    authored = {e.get("txid") for e in entries if e.get("category") == "send"}
    return _memos(entries, lambda e: e["txid"] in authored)


def incoming_from_entries(entries: list[dict[str, Any]]) -> list[ChainMemo]:
    """Memos of transactions this wallet did NOT spend in: what someone else sent it (one per txid+memo)."""
    authored = {e.get("txid") for e in entries if e.get("category") == "send"}
    return _memos(entries, lambda e: e["txid"] not in authored and e.get("category") == "receive")


def _memos(entries: list[dict[str, Any]], keep) -> list[ChainMemo]:
    out: list[ChainMemo] = []
    seen: set[tuple[str, str]] = set()
    for e in entries:
        if not e.get("txid") or not keep(e):
            continue
        if e.get("status") == "expired" or (e.get("confirmations") or 0) < 0:
            continue
        if e.get("memoStr"):
            text = str(e["memoStr"]).rstrip("\x00")
        elif e.get("memo"):
            try:
                text = memo_to_text(bytes.fromhex(e["memo"]))
            except ValueError:
                text = ""
        else:
            text = ""
        if not text or (e["txid"], text) in seen:
            continue
        seen.add((e["txid"], text))
        mined = e.get("blockheight") is not None and e.get("status", "mined") == "mined"
        out.append(ChainMemo(txid=str(e["txid"]), memo=text,
                             height=int(e["blockheight"]) if mined else None,
                             time=_iso(e.get("blocktime")) if mined else None,
                             confirmations=int(e.get("confirmations") or 0),
                             block_hash=str(e["blockhash"]) if mined and e.get("blockhash") else None))
    return out


class ZecdChain:
    """A zecd wallet: a spending one to seal, a watch-only one (``zecd init --ufvk``) to verify."""

    name = "zecd"

    def __init__(self, rpc: ZecdRpc):
        self.rpc = rpc

    @classmethod
    def from_env(cls, url: str | None = None, env_file: str | None = None) -> "ZecdChain":
        file_env = read_env_file(env_file) if env_file else {}
        password = os.environ.get("ZECD_RPC_PASSWORD") or file_env.get("ZECD_RPC_PASSWORD")
        if not password:
            raise ChainError("ZECD_RPC_PASSWORD is not set (environment or --env-file)")
        user = os.environ.get("ZECD_RPC_USER") or file_env.get("ZECD_RPC_USER") or DEFAULT_USER
        return cls(ZecdRpc(url or os.environ.get("ZECD_URL") or DEFAULT_URL, user, password))

    def network(self) -> str:
        name = str((self.rpc.call("getblockchaininfo") or {}).get("chain") or "").lower()
        return {"mainnet": "main", "testnet": "test"}.get(name, name)

    def tip(self) -> int:
        return int(self.rpc.call("getblockcount"))

    def can_spend(self) -> bool:
        return (self.rpc.call("getwalletinfo") or {}).get("private_keys_enabled") is not False

    def block_hash(self, height: int) -> str | None:
        """Hash of the block at ``height`` in the chain the node follows now (changes after a reorg)."""
        try:
            return str(self.rpc.call("getblockhash", int(height)))
        except ChainError:
            return None

    def own_address(self) -> str:
        return str(self.rpc.call("getnewaddress", "", "orchard"))

    def seal(self, memo: str, amount_zat: int = 10_000, wait_secs: int = 300) -> str:
        """Self-send: the value comes back to the sealer, only the network fee is spent."""
        to = self.own_address()
        amount = float(Decimal(amount_zat) / ZAT_PER_ZEC)
        opid = self.rpc.call("z_sendmany", "ANY_ORCHARD",
                             [{"address": to, "amount": amount, "memo": memo.encode("utf-8").hex()}])
        res = self.rpc.call("z_waitforoperation", opid, wait_secs) if opid else None
        if not isinstance(res, dict) or res.get("status") != "success":
            raise ChainError(f"z_sendmany {opid}: {json.dumps(res)[:400]}")
        txid = (res.get("result") or {}).get("txid")
        if not txid:
            raise ChainError(f"z_sendmany {opid}: no txid")
        return str(txid)

    def send_many(self, root_memo: str, outputs: list[dict[str, Any]], amount_zat: int = 10_000,
                  wait_secs: int = 600) -> str:
        """ONE transaction: the root memo to the sealer's own address, and each output (address, memo,
        amount_zat) to its recipient (mor/batchsend.py)."""
        recipients = [{"address": self.own_address(), "amount": float(Decimal(amount_zat) / ZAT_PER_ZEC),
                       "memo": root_memo.encode("utf-8").hex()}]
        recipients += [{"address": o["address"], "amount": float(Decimal(o["amount_zat"]) / ZAT_PER_ZEC),
                        "memo": o["memo"].encode("utf-8").hex()} for o in outputs]
        opid = self.rpc.call("z_sendmany", "ANY_ORCHARD", recipients)
        res = self.rpc.call("z_waitforoperation", opid, wait_secs) if opid else None
        if not isinstance(res, dict) or res.get("status") != "success":
            raise ChainError(f"z_sendmany {opid}: {json.dumps(res)[:400]}")
        txid = (res.get("result") or {}).get("txid")
        if not txid:
            raise ChainError(f"z_sendmany {opid}: no txid")
        return str(txid)

    def _entries(self) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        skip = 0
        while True:
            page = self.rpc.call("z_listtransactions", PAGE, skip, False) or []
            entries.extend(page)
            if len(page) < PAGE:
                break
            skip += PAGE
        return entries

    def outgoing_memos(self) -> list[ChainMemo]:
        return outgoing_from_entries(self._entries())

    def incoming_memos(self) -> list[ChainMemo]:
        """Memos OTHERS sent to this wallet (a recipient reading its batch-send proof)."""
        return incoming_from_entries(self._entries())


# --- mock ---------------------------------------------------------------------

MOCK_GENESIS_TIME = 1_797_000_000
MOCK_BLOCK_SECS = 75  # Zcash target block spacing


def mock_key() -> str:
    """A stand-in 'viewing key' for the mock chain. Not a real UFVK; it only names the sealer."""
    return "uviewmock1" + secrets.token_hex(24)


class MockChain:
    """A JSON file pretending to be a chain. Each seal is mined in the next block immediately.

    The sealer is identified by a mock key in ``<dir>/sealer.ufvk.txt``; verification lists only the
    outgoing memos of the key it is given, exactly like a watch-only wallet would.
    """

    name = "mock"

    def __init__(self, directory: str | Path, key: str | None = None):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.file = self.dir / "chain.json"
        self.key_file = self.dir / "sealer.ufvk.txt"
        if key is None:
            if not self.key_file.exists():
                self.key_file.write_text(mock_key() + "\n", encoding="ascii")
            key = self.key_file.read_text(encoding="ascii").strip()
        self.key = key

    def _load(self) -> dict[str, Any]:
        if self.file.exists():
            return json.loads(self.file.read_text(encoding="utf-8"))
        return {"tip": 1000, "txs": []}

    def _save(self, doc: dict[str, Any]) -> None:
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc, indent=1), encoding="utf-8")
        tmp.replace(self.file)

    def network(self) -> str:
        return "mock"

    def tip(self) -> int:
        return int(self._load()["tip"])

    def can_spend(self) -> bool:
        return True

    def block_hash(self, height: int) -> str | None:
        """Mock block hash: changes for every height a reorg replaced (``reorg``)."""
        doc = self._load()
        if height is None or int(height) > doc["tip"]:
            return None
        forks = sum(1 for f in doc.get("forks", []) if f <= int(height))
        return hashlib.sha256(f"mock-block|{height}|{forks}".encode()).hexdigest()

    def mine(self, blocks: int = 1) -> int:
        """Empty blocks on top (tests: confirmations grow)."""
        doc = self._load()
        doc["tip"] += blocks
        self._save(doc)
        return doc["tip"]

    def reorg(self, depth: int) -> list[str]:
        """Replace the last ``depth`` blocks by other ones of the same height. Transactions mined in them go
        back to unmined, as after a real reorg before they are mined again. Returns their txids."""
        doc = self._load()
        start = doc["tip"] - depth + 1
        doc.setdefault("forks", []).append(start)
        moved = []
        for t in doc["txs"]:
            if t["height"] is not None and t["height"] >= start:
                t["height"], t["blocktime"] = None, None
                moved.append(t["txid"])
        self._save(doc)
        return moved

    def _add(self, key: str, memo: str, direction: str) -> str:
        doc = self._load()
        doc["tip"] += 1
        txid = hashlib.sha256(f"{doc['tip']}|{key}|{memo}|{time.time_ns()}".encode()).hexdigest()
        doc["txs"].append({"txid": txid, "key": key, "direction": direction, "memo": memo,
                           "height": doc["tip"], "blocktime": MOCK_GENESIS_TIME + doc["tip"] * MOCK_BLOCK_SECS})
        self._save(doc)
        return txid

    def seal(self, memo: str, amount_zat: int = 10_000, wait_secs: int = 0) -> str:
        return self._add(self.key, memo, "out")

    def send_many(self, root_memo: str, outputs: list[dict[str, Any]], amount_zat: int = 10_000,
                  wait_secs: int = 0) -> str:
        """One mock transaction with N+1 outputs. The sealer's own rows (root and, as an outgoing viewing key
        shows them, every recipient memo) are 'out'; each recipient gets an 'in' row under its address, which
        on the mock chain is the recipient's mock key."""
        doc = self._load()
        doc["tip"] += 1
        h = doc["tip"]
        txid = hashlib.sha256(f"{h}|{self.key}|{root_memo}|{time.time_ns()}".encode()).hexdigest()
        bt = MOCK_GENESIS_TIME + h * MOCK_BLOCK_SECS
        rows = [{"txid": txid, "key": self.key, "direction": "out", "memo": root_memo, "height": h, "blocktime": bt}]
        for o in outputs:
            rows.append({"txid": txid, "key": self.key, "direction": "out", "memo": o["memo"], "height": h,
                         "blocktime": bt})
            rows.append({"txid": txid, "key": o["address"], "direction": "in", "memo": o["memo"], "height": h,
                         "blocktime": bt})
        doc["txs"].extend(rows)
        self._save(doc)
        return txid

    def incoming_memos(self) -> list[ChainMemo]:
        """Memos others sent to this key (mock)."""
        return self._rows("in")

    def receive(self, memo: str, key: str | None = None) -> str:
        """Someone else pays the sealer with a memo (tests: such memos must never count as seals)."""
        return self._add(key or self.key, memo, "in")

    def outgoing_memos(self) -> list[ChainMemo]:
        return self._rows("out")

    def _rows(self, direction: str) -> list[ChainMemo]:
        doc = self._load()
        out = []
        for t in doc["txs"]:
            if t["key"] != self.key or t["direction"] != direction:
                continue
            h = t["height"]
            out.append(ChainMemo(t["txid"], t["memo"], h, _iso(t["blocktime"]) if h is not None else None,
                                 doc["tip"] - h + 1 if h is not None else 0,
                                 self.block_hash(h) if h is not None else None))
        return out


def as_dict(m: ChainMemo) -> dict[str, Any]:
    return asdict(m)
