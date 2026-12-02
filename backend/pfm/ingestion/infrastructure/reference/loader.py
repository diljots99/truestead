"""Built-in reader definitions: versioned JSON shipped with the code, validated at start-up.

Shared reference data, not tenant-owned (data-model.md BuiltinReader). Each file holds one reader:
{"version": n, "dataset_version": "readers_v1", "definition": {...}}.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from pfm.ingestion.domain import reader_schema

READERS_DIR = Path(__file__).resolve().parent / "readers"


@dataclass(frozen=True)
class BuiltinReader:
    key: str
    version: int
    dataset_version: str
    institution_code: str | None
    statement_type: str
    input: str
    definition: dict[str, Any]


@lru_cache(maxsize=1)
def load_all() -> tuple[BuiltinReader, ...]:
    readers = []
    for path in sorted(READERS_DIR.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        definition = raw["definition"]
        reader_schema.validate(definition, builtin=True)
        readers.append(
            BuiltinReader(
                key=definition["key"],
                version=int(raw["version"]),
                dataset_version=raw["dataset_version"],
                institution_code=definition.get("institution_code"),
                statement_type=definition["statement_type"],
                input=definition["input"],
                definition=definition,
            )
        )
    keys = [r.key for r in readers]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate built-in reader key")
    return tuple(readers)
