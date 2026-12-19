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
    out: list[ChainMemo] = []
    seen: set[tuple[str, str]] = set()
    for e in entries:
        if not e.get("txid") or e["txid"] not in authored:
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
                             confirmations=int(e.get("confirmations") or 0)))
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

    def outgoing_memos(self) -> list[ChainMemo]:
        entries: list[dict[str, Any]] = []
        skip = 0
        while True:
            page = self.rpc.call("z_listtransactions", PAGE, skip, False) or []
            entries.extend(page)
            if len(page) < PAGE:
                break
            skip += PAGE
        return outgoing_from_entries(entries)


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

    def receive(self, memo: str, key: str | None = None) -> str:
        """Someone else pays the sealer with a memo (tests: such memos must never count as seals)."""
        return self._add(key or self.key, memo, "in")

    def outgoing_memos(self) -> list[ChainMemo]:
        doc = self._load()
        return [ChainMemo(t["txid"], t["memo"], t["height"], _iso(t["blocktime"]), doc["tip"] - t["height"] + 1)
                for t in doc["txs"] if t["key"] == self.key and t["direction"] == "out"]


def as_dict(m: ChainMemo) -> dict[str, Any]:
    return asdict(m)
