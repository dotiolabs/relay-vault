"""Cryptographic SHA-256 hash-chained token escrow & inspection audit ledger."""

import hashlib
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

GENESIS_HASH = "0" * 64


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def compute_entry_hash(
    prev_hash: str,
    booking_id: Optional[str],
    from_user_id: Optional[str],
    to_user_id: Optional[str],
    event_type: str,
    amount_vt: int,
    description: str,
    created_at: str,
) -> str:
    """Compute SHA-256 chain hash linking this ledger entry to the prior entry."""
    payload = "|".join(
        [
            prev_hash,
            booking_id or "SYSTEM",
            from_user_id or "VAULT",
            to_user_id or "VAULT",
            event_type,
            str(amount_vt),
            description,
            created_at,
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def append_ledger_entry(
    conn: sqlite3.Connection,
    *,
    booking_id: Optional[str],
    from_user_id: Optional[str],
    to_user_id: Optional[str],
    event_type: str,
    amount_vt: int,
    description: str,
    created_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Append an immutable hash-chained entry inside the active SQLite transaction."""
    ts = created_at or utc_now_iso()
    last = conn.execute(
        "SELECT entry_hash FROM ledger_entries ORDER BY seq_id DESC LIMIT 1"
    ).fetchone()
    prev_hash = last["entry_hash"] if last else GENESIS_HASH
    entry_hash = compute_entry_hash(
        prev_hash,
        booking_id,
        from_user_id,
        to_user_id,
        event_type,
        amount_vt,
        description,
        ts,
    )
    cur = conn.execute(
        """
        INSERT INTO ledger_entries (
            booking_id, from_user_id, to_user_id, event_type,
            amount_vt, description, prev_hash, entry_hash, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            booking_id,
            from_user_id,
            to_user_id,
            event_type,
            amount_vt,
            description,
            prev_hash,
            entry_hash,
            ts,
        ),
    )
    return {
        "seq_id": cur.lastrowid,
        "booking_id": booking_id,
        "from_user_id": from_user_id,
        "to_user_id": to_user_id,
        "event_type": event_type,
        "amount_vt": amount_vt,
        "description": description,
        "prev_hash": prev_hash,
        "entry_hash": entry_hash,
        "created_at": ts,
    }


def verify_ledger_chain(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Verify that every ledger row links cleanly via SHA-256 without tampering."""
    rows: List[sqlite3.Row] = conn.execute(
        "SELECT * FROM ledger_entries ORDER BY seq_id ASC"
    ).fetchall()
    expected_prev = GENESIS_HASH
    for idx, row in enumerate(rows):
        if row["prev_hash"] != expected_prev:
            return {
                "valid": False,
                "checked_entries": idx + 1,
                "broken_seq_id": row["seq_id"],
                "reason": "Previous hash link mismatch",
            }
        recomputed = compute_entry_hash(
            row["prev_hash"],
            row["booking_id"],
            row["from_user_id"],
            row["to_user_id"],
            row["event_type"],
            row["amount_vt"],
            row["description"],
            row["created_at"],
        )
        if row["entry_hash"] != recomputed:
            return {
                "valid": False,
                "checked_entries": idx + 1,
                "broken_seq_id": row["seq_id"],
                "reason": "Entry payload hash mismatch",
            }
        expected_prev = row["entry_hash"]

    return {
        "valid": True,
        "checked_entries": len(rows),
        "head_hash": expected_prev,
    }
