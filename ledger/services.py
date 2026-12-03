"""The CertChain consensus / mining layer.

The engine implements a small, self-contained proof-of-work blockchain:

* every block holds a list of transactions (one per credential action),
* the ``merkle_root`` commits to those transactions,
* the block hash commits to ``index | timestamp | previous_hash | merkle_root | nonce``,
* a valid block hash must start with ``POW_DIFFICULTY`` hexadecimal zeros.

Because the chain is append-only and each hash depends on the previous one,
any retroactive edit of an issued certificate is detectable by recomputing the
chain — which :func:`verify_chain` does on demand.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable

from django.conf import settings
from django.db import transaction as db_transaction
from django.db.models import F, Max

from .models import Block, TransactionType

logger = logging.getLogger(__name__)

GENESIS_PREVIOUS_HASH = "0" * 64


# ---------------------------------------------------------------------------
# Hashing primitives
# ---------------------------------------------------------------------------
def sha256_hex(payload: Any) -> str:
    """Return the SHA-256 hex digest of any JSON serialisable payload."""
    if isinstance(payload, (bytes, bytearray)):
        data = bytes(payload)
    elif isinstance(payload, str):
        data = payload.encode("utf-8")
    else:
        data = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode(
            "utf-8"
        )
    return hashlib.sha256(data).hexdigest()


def merkle_root(hashes: Iterable[str]) -> str:
    """Build a Merkle root from a list of hex digests."""
    level = list(hashes)
    if not level:
        return sha256_hex(b"")
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [
            sha256_hex(level[i] + level[i + 1]) for i in range(0, len(level), 2)
        ]
    return level[0]


def _block_digest(index: int, timestamp: datetime, previous_hash: str, root: str, nonce: int) -> str:
    stamp = timestamp.astimezone(timezone.utc).isoformat()
    return sha256_hex(f"{index}|{stamp}|{previous_hash}|{root}|{nonce}")


# ---------------------------------------------------------------------------
# Chain reading
# ---------------------------------------------------------------------------
def get_chain() -> list[Block]:
    """Return every block of the chain, oldest first."""
    return list(Block.objects.all().order_by("index"))


def head_block() -> Block | None:
    """Return the newest block (``None`` for an empty chain)."""
    return Block.objects.order_by("-index").first()


def chain_height() -> int:
    return Block.objects.count()


def _difficulty() -> int:
    return settings.CERTCHAIN.get("POW_DIFFICULTY", 2)


# ---------------------------------------------------------------------------
# Chain writing
# ---------------------------------------------------------------------------
def mine_block(
    data_type: str,
    transactions: list[dict],
    *,
    timestamp: datetime | None = None,
) -> Block:
    """Mine and persist a new block containing ``transactions``.

    Mining finds a ``nonce`` so that the resulting hash satisfies the proof of
    work difficulty configured in ``settings.CERTCHAIN["POW_DIFFICULTY"]``.
    """
    difficulty = _difficulty()
    stamp = timestamp or datetime.now(timezone.utc)
    root = merkle_root([sha256_hex(tx) for tx in transactions]) if transactions else merkle_root([])

    highest = Block.objects.aggregate(m=Max("index"))["m"]
    index = 0 if highest is None else highest + 1
    previous_hash = head_block().hash if index > 0 else GENESIS_PREVIOUS_HASH

    nonce = 0
    digest = _block_digest(index, stamp, previous_hash, root, nonce)
    while not digest.startswith("0" * difficulty):
        nonce += 1
        digest = _block_digest(index, stamp, previous_hash, root, nonce)
        if nonce > 20_000_000:  # pragma: no cover - safety valve
            raise RuntimeError("Proof of work could not be satisfied.")

    block = Block.objects.create(
        index=index,
        timestamp=stamp,
        previous_hash=previous_hash,
        merkle_root=root,
        nonce=nonce,
        hash=digest,
        data_type=data_type,
        data={"transactions": transactions},
    )
    logger.info("Mined block #%s (%s)", block.index, block.data_type)
    return block


@db_transaction.atomic
def record_event(data_type: str, payload: dict) -> Block:
    """Append a single transaction of ``data_type`` to the chain."""
    ensure_genesis_block()
    return mine_block(data_type, [payload])


# ---------------------------------------------------------------------------
# Chain verification
# ---------------------------------------------------------------------------
@dataclass
class ChainReport:
    """Result of a full chain audit."""

    valid: bool
    length: int
    head_hash: str
    issues: list[str] = field(default_factory=list)
    checked_blocks: int = 0
    algorithm: str = "SHA-256"

    @property
    def summary(self):
        if self.valid:
            return f"All {self.length} blocks verified. The ledger is intact."
        return f"{len(self.issues)} integrity issue(s) detected."


def verify_chain() -> ChainReport:
    """Recompute the entire chain and report any integrity problem."""
    chain = get_chain()
    issues: list[str] = []

    if not chain:
        return ChainReport(valid=True, length=0, head_hash=GENESIS_PREVIOUS_HASH, issues=[])

    expected_previous = GENESIS_PREVIOUS_HASH
    expected_index = 0

    for block in chain:
        if block.index != expected_index:
            issues.append(
                f"Block #{block.index}: out-of-order index (expected #{expected_index})."
            )
        if block.previous_hash != expected_previous:
            issues.append(
                f"Block #{block.index}: previous hash does not match the preceding block."
            )

        transactions = block.data.get("transactions", []) if isinstance(block.data, dict) else []
        expected_root = (
            merkle_root([sha256_hex(tx) for tx in transactions]) if transactions else merkle_root([])
        )
        if expected_root != block.merkle_root:
            issues.append(f"Block #{block.index}: Merkle root mismatch — payload was altered.")

        expected_digest = _block_digest(
            block.index, block.timestamp, block.previous_hash, block.merkle_root, block.nonce
        )
        if expected_digest != block.hash:
            issues.append(f"Block #{block.index}: hash mismatch — block content was modified.")

        if not block.hash.startswith("0" * _difficulty()):
            issues.append(f"Block #{block.index}: proof of work is invalid.")

        expected_previous = block.hash
        expected_index += 1

    head = chain[-1]
    return ChainReport(
        valid=not issues,
        length=len(chain),
        head_hash=head.hash,
        issues=issues,
        checked_blocks=len(chain),
    )


def is_anchored(block_index, document_hash: str) -> bool:
    """Check that block ``block_index`` is intact and commits to ``document_hash``."""
    if block_index is None or not document_hash:
        return False
    block = Block.objects.filter(index=block_index).first()
    if block is None or not isinstance(block.data, dict):
        return False
    transactions = block.data.get("transactions", [])
    if merkle_root([sha256_hex(tx) for tx in transactions]) != block.merkle_root:
        return False
    digest = _block_digest(
        block.index, block.timestamp, block.previous_hash, block.merkle_root, block.nonce
    )
    if digest != block.hash:
        return False
    return any(tx.get("document_hash") == document_hash for tx in transactions)


# ---------------------------------------------------------------------------
# Genesis
# ---------------------------------------------------------------------------
def ensure_genesis_block() -> Block:
    """Create the genesis block when the ledger is empty."""
    if Block.objects.exists():
        return head_block()
    return mine_block(
        TransactionType.GENESIS,
        [
            {
                "type": TransactionType.GENESIS,
                "message": "CertChain public ledger initialised.",
                "institution": "CertChain Authority",
                "algorithm": "SHA-256",
            }
        ],
    )
