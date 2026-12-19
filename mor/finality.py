"""When a seal counts as final: enough confirmations, and still in the block it was recorded in.

A mined transaction can still leave the chain if the blocks on top of it are replaced (a reorg). Zcash
reorgs are rare and shallow, so a seal is reported as final only after ``min_conf`` confirmations
(default 10, ``--min-conf`` changes it). Before that the verdict is PENDING, not SEALED.

When a proof or receipt records where the seal was mined (``height`` and ``block_hash``), the chain is asked
for the hash of the block at that height now. A different hash, or the transaction no longer at that
height, means the block was replaced: the verdict is REORGED, and the document should be sealed again.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Callable

DEFAULT_MIN_CONF = 10
MOCK_MIN_CONF = 1  # the offline mock chain mines every seal at once and never reorgs on its own


@dataclass
class Finality:
    state: str                 # final, pending, reorged
    confirmations: int
    needed: int
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def default_min_conf(chain_name: str) -> int:
    return MOCK_MIN_CONF if chain_name == "mock" else DEFAULT_MIN_CONF


def assess(height: int | None, confirmations: int, min_conf: int, recorded: dict[str, Any] | None = None,
           block_hash_at: Callable[[int], str | None] | None = None) -> Finality:
    """Finality of one mined seal as the chain shows it now.

    ``recorded`` is what an earlier check wrote down (``{"height", "block_hash"}``, e.g. a proof's
    ``sealed``); ``block_hash_at(h)`` asks the chain for the hash of the block at height ``h`` today.
    """
    rec_h = (recorded or {}).get("height")
    rec_hash = (recorded or {}).get("block_hash")
    if rec_h is not None and rec_hash and block_hash_at is not None:
        now = block_hash_at(int(rec_h))
        if now != rec_hash:
            return Finality("reorged", confirmations, min_conf,
                            f"the block at height {rec_h} is no longer {rec_hash[:12]}... (now "
                            f"{(now or 'none')[:12]}...): a reorg replaced it")
        if height != int(rec_h):
            return Finality("reorged", confirmations, min_conf,
                            f"the transaction was recorded at block {rec_h} and is now "
                            + (f"at block {height}" if height is not None else "unmined"))
    if height is None:
        return Finality("pending", 0, min_conf, "not mined yet")
    if confirmations < min_conf:
        return Finality("pending", confirmations, min_conf,
                        f"mined at block {height}, {confirmations} of {min_conf} confirmations: not final yet")
    return Finality("final", confirmations, min_conf, f"{confirmations} confirmations (final at {min_conf})")
