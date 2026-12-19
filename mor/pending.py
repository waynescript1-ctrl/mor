"""Crash-safe sealing: a seal is paid for at most once, even if the program stops halfway.

Sealing has two steps that cannot be made atomic together: the wallet sends the transaction, then ``mor``
writes the receipt (or batch manifest). If the program is killed, the machine loses power or the RPC answer
is lost between the two, a plain rerun would send a second transaction and pay a second fee.

So before sending, ``mor`` writes an intent record next to where the receipt will go
(``<receipt>.mor-pending.json``): the memo, the commitment or Merkle root, the salt(s) chosen for this seal,
a random idempotency key and the wallet's chain height just before sending. A rerun that finds the record:

* reuses its memo and salts (a fresh random salt would give a different memo and a second seal);
* looks for that memo in the wallet's own sent list (the same ``outgoing_memos`` the verifier reads), mined
  after the recorded height or still unmined. Found: nothing is sent, the receipt is written with that txid;
* not found (the program stopped before the wallet sent anything): sends once, as usual.

The record is deleted once the receipt is written. It holds the salt, so it is as private as the receipt.
"""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .chain import ChainError, ChainMemo

PENDING_SUFFIX = ".mor-pending.json"
FORMAT = "mor-pending/1"


def pending_path(record: Path) -> Path:
    """Where the intent record of a receipt or manifest lives."""
    return record.with_name(record.name + PENDING_SUFFIX)


def load(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("format") != FORMAT or not doc.get("memo") or not doc.get("key"):
        raise ChainError(f"{path} is not a mor intent record; move it away and run again")
    return doc


def new_intent(memo_text: str, **fields: Any) -> dict[str, Any]:
    return {"format": FORMAT, "memo": memo_text, "key": secrets.token_hex(16),
            "created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(), **fields}


def _write(path: Path, doc: dict[str, Any]) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(path)  # atomic: a crash leaves the old record or the new one, never half of one


def find_sent(memos: list[ChainMemo], intent: dict[str, Any]) -> ChainMemo | None:
    """The wallet's own transaction carrying this intent's memo, sent after the intent was recorded."""
    after = intent.get("tip_before")
    hits = [m for m in memos if m.memo == intent["memo"]
            and (m.height is None or after is None or m.height > int(after))]
    hits.sort(key=lambda m: (m.height is None, m.height or 0, m.txid))
    return hits[0] if hits else None


def send_once(chain, path: Path, intent: dict[str, Any], send: Callable[[str], str]) -> tuple[str, bool]:
    """Send ``intent['memo']`` at most once across crashes. Returns (txid, recovered_from_an_earlier_run)."""
    if path.exists():
        hit = find_sent(chain.outgoing_memos(), intent)
        if hit:
            return hit.txid, True
    else:
        intent["tip_before"] = chain.tip()
        _write(path, intent)
    return send(intent["memo"]), False


def done(path: Path) -> None:
    path.unlink(missing_ok=True)
