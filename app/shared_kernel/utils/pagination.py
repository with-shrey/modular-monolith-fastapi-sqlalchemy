from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Any


@dataclass
class OffsetPage:
    offset: int
    limit: int


@dataclass
class CursorPage:
    cursor: str | None
    limit: int


def calculate_offset(page: int, page_size: int) -> int:
    """Return the SQL OFFSET for a 1-based page number."""
    if page < 1:
        raise ValueError("page must be >= 1")
    if page_size < 1:
        raise ValueError("page_size must be >= 1")
    return (page - 1) * page_size


def encode_cursor(data: dict[str, Any]) -> str:
    """Encode a dict to a base64 opaque cursor string."""
    return base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()


def decode_cursor(cursor: str) -> dict[str, Any]:
    """Decode a base64 cursor back to a dict."""
    result: dict[str, Any] = json.loads(base64.urlsafe_b64decode(cursor.encode()))
    return result
