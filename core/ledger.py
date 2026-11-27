"""Append-only, SHA-256 hash-chained ledger. Tamper-evident (not a blockchain)."""
import hashlib
import json

GENESIS = "0" * 64
FIELDS = ("seq", "ts", "group_id", "event_type", "entity_id", "member_id", "payload")


def row_hash(row: dict, prev_hash: str) -> str:
    body = json.dumps({k: row[k] for k in FIELDS}, sort_keys=True,
                      separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256((body + prev_hash).encode()).hexdigest()


def build(last: dict | None, *, ts, group_id, event_type, entity_id, payload, member_id=None) -> dict:
    prev = last["hash"] if last else GENESIS
    row = {"seq": (last["seq"] + 1) if last else 1, "ts": str(ts), "group_id": group_id,
           "event_type": event_type, "entity_id": entity_id,
           "member_id": member_id, "payload": payload, "prev_hash": prev}
    row["hash"] = row_hash(row, prev)
    return row


def append(rows: list[dict], **fields) -> dict:
    """Append to a plain list (tests, MemoryStore)."""
    row = build(rows[-1] if rows else None, **fields)
    rows.append(row)
    return row


def record(store, **fields) -> dict:
    """Append through any Store (memory, SQLite, Supabase)."""
    row = build(store.ledger_last(), **fields)
    store.ledger_append(row)
    return row


def verify_chain(rows: list[dict]) -> tuple[bool, int | None]:
    prev = GENESIS
    for i, row in enumerate(rows, start=1):
        if row["seq"] != i or row["prev_hash"] != prev or row_hash(row, prev) != row["hash"]:
            return False, i
        prev = row["hash"]
    return True, None
