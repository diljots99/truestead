"""Opaque cursor pagination over an ordered sequence (offset inside the cursor)."""

from __future__ import annotations

import base64
from collections.abc import Sequence
from typing import Any

from pfm.common.problems import Problem

DEFAULT_LIMIT = 50


class BadCursor(Problem):
    status = 400
    code = "bad_cursor"
    title = "The cursor is not valid"


def decode(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        offset = int(base64.urlsafe_b64decode(cursor.encode()).decode())
    except ValueError as exc:
        raise BadCursor("Start again from the first page.") from exc
    if offset < 0:
        raise BadCursor("Start again from the first page.")
    return offset


def encode(offset: int) -> str:
    return base64.urlsafe_b64encode(str(offset).encode()).decode()


def paginate[T](
    rows: Sequence[T] | Any, cursor: str | None, limit: int = DEFAULT_LIMIT
) -> tuple[list[T], str | None]:
    start = decode(cursor)
    window = list(rows[start : start + limit + 1])
    more = len(window) > limit
    return window[:limit], encode(start + limit) if more else None
