"""
Cursor-based pagination helpers.

A cursor encodes three values:
  - snapshot_time  : the moment browsing started; gates which products are visible
  - last_created_at: created_at of the last product on the previous page
  - last_id        : id of the last product on the previous page (tiebreaker)

Encoding: JSON → UTF-8 bytes → base64url (URL-safe, no padding)
This makes cursors opaque to the client and safe to pass as query params.
"""

import base64
import json
from datetime import datetime, timezone


def encode_cursor(snapshot_time: datetime, last_created_at: datetime, last_id: int) -> str:
    payload = {
        "s": snapshot_time.isoformat(),
        "c": last_created_at.isoformat(),
        "i": last_id,
    }
    raw = json.dumps(payload, separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple:
    # Restore padding
    padding = 4 - len(cursor) % 4
    if padding != 4:
        cursor += "=" * padding

    raw = base64.urlsafe_b64decode(cursor).decode()
    payload = json.loads(raw)

    snapshot_time = datetime.fromisoformat(payload["s"])
    last_created_at = datetime.fromisoformat(payload["c"])
    last_id = int(payload["i"])

    return snapshot_time, last_created_at, last_id
