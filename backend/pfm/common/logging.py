"""Structured logging with an allow-list of fields (T100, Principle X).

Only the fields named in ALLOWED_FIELDS are ever written, as one JSON object per line. Free text
is scrubbed before it is written: email addresses, long digit runs (account or card numbers) and
UUIDs (which can identify an account or person) are replaced, so a stray message never leaks them.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

ALLOWED_FIELDS = frozenset(
    {"request_id", "method", "route", "status", "duration_ms", "tenant_ref", "task", "code"}
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_DIGITS = re.compile(r"(?<![\w.])\d[\d \-]{5,}\d(?![\w])")
_UUID = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)


def scrub(text: str) -> str:
    text = _EMAIL.sub("[email]", text)
    text = _UUID.sub("[id]", text)
    return _DIGITS.sub("[number]", text)


class AllowListFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": scrub(record.getMessage()),
        }
        for field in ALLOWED_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = scrub(value) if isinstance(value, str) else value
        if record.exc_info and record.exc_info[0] is not None:
            payload["exception"] = record.exc_info[0].__name__  # the type only, never its text
        return json.dumps(payload, sort_keys=True)
