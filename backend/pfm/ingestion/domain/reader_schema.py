"""Reader-definition validation: JSON Schema, RE2 patterns, limits, canonical hash (R5).

A reader is data, never code (FR-009a). Household readers may not use hooks.
"""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import jsonschema  # type: ignore[import-untyped]
import re2  # type: ignore[import-untyped]

MAX_BYTES = 200 * 1024
MAX_PATTERNS = 500
SCHEMA_PATH = (
    Path(__file__).resolve().parent.parent
    / "infrastructure"
    / "reference"
    / "reader-spec.schema.json"
)


class ReaderInvalid(ValueError):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@lru_cache(maxsize=1)
def _validator() -> jsonschema.Draft202012Validator:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema)


def canonical(definition: dict[str, Any]) -> str:
    return json.dumps(definition, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def definition_sha256(definition: dict[str, Any]) -> str:
    return hashlib.sha256(canonical(definition).encode()).hexdigest()


def collect_patterns(node: Any, path: str = "") -> list[tuple[str, str]]:
    """Every pattern-bearing value: (where, pattern)."""
    found: list[tuple[str, str]] = []
    pattern_keys = {
        "pattern",
        "value_pattern",
        "credit_narration",
        "credit_flag",
        "line_regex",
        "when",
        "row_starts_when",
        "after",
        "before",
    }
    if isinstance(node, dict):
        for key, value in node.items():
            here = f"{path}.{key}" if path else key
            if key in pattern_keys and isinstance(value, str):
                found.append((here, value))
            else:
                found.extend(collect_patterns(value, here))
    elif isinstance(node, list):
        for i, item in enumerate(node):
            found.extend(collect_patterns(item, f"{path}[{i}]"))
    return found


def validate(definition: dict[str, Any], *, builtin: bool = False) -> None:
    """Raise ReaderInvalid with plain problems, or return."""
    problems: list[str] = []
    if len(canonical(definition).encode()) > MAX_BYTES:
        raise ReaderInvalid(["The reader definition is larger than 200 KB."])
    for err in sorted(_validator().iter_errors(definition), key=lambda e: list(e.path)):
        where = ".".join(str(p) for p in err.path) or "reader"
        problems.append(f"{where}: {err.message[:160]}")
    if problems:
        raise ReaderInvalid(problems[:20])
    if definition.get("hooks") and not builtin:
        problems.append("hooks: household readers cannot use hooks.")
    patterns = collect_patterns(definition)
    if len(patterns) > MAX_PATTERNS:
        problems.append(f"The reader has {len(patterns)} patterns; the limit is {MAX_PATTERNS}.")
    for where, pattern in patterns:
        try:
            re2.compile(pattern)
        except Exception as exc:
            problems.append(f"{where}: pattern is not valid RE2 ({str(exc)[:80]}).")
    if problems:
        raise ReaderInvalid(problems[:20])
