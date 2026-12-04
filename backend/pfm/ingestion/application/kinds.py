"""The statement-kind extension point other features use (loans, investments, tax, ...).

A kind has a `key`, a `gate(extracted) -> GateResult` and `apply(extracted, import_id)`. The
pipeline (vault, reader selection, review queue, audit) is F03's; the gate and the posting adapter
are the kind's. A failing gate sends the import to review and posts nothing; `apply` runs in one
transaction after the gate passes and the owner confirms, and a raise rolls everything back.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from pfm.ingestion.domain.engine import Extraction as Extraction


@dataclass(frozen=True)
class GateResult:
    passed: bool
    reason: str = ""
    checks: tuple[tuple[str, bool], ...] = ()  # per-item results shown on the review screen


class StatementKind(Protocol):
    @property
    def key(self) -> str: ...

    def gate(self, extracted: Extraction) -> GateResult: ...

    def apply(self, extracted: Extraction, import_id: uuid.UUID) -> None: ...


@dataclass(frozen=True)
class _SimpleKind:
    key: str
    _gate: Callable[[Extraction], GateResult]
    _apply: Callable[[Extraction, uuid.UUID], None]
    reader_keys: tuple[str, ...] = ()

    def gate(self, extracted: Extraction) -> GateResult:
        return self._gate(extracted)

    def apply(self, extracted: Extraction, import_id: uuid.UUID) -> None:
        self._apply(extracted, import_id)


_kinds: dict[str, StatementKind] = {}


def register(kind: StatementKind) -> None:
    """Register (or replace) a kind. Called from the owning module's `apps.py`."""
    _kinds[kind.key] = kind


def register_statement_kind(
    kind: str,
    reader_set: Sequence[dict[str, Any]],
    gate: Callable[[Extraction], GateResult],
    posting_adapter: Callable[[Extraction, uuid.UUID], None],
) -> StatementKind:
    """The shape features 006, 007 and 016 assumed: reader definitions, a gate and a poster."""
    from pfm.ingestion.application import readers

    for definition in reader_set:
        readers.register_builtin(definition)
    registered = _SimpleKind(kind, gate, posting_adapter, tuple(d["key"] for d in reader_set))
    register(registered)
    return registered


def get(key: str) -> StatementKind | None:
    return _kinds.get(key)


def registered() -> list[str]:
    return sorted(_kinds)


def clear() -> None:
    """Forget every kind (tests only)."""
    _kinds.clear()


def register_reader_hook(name: str, hook: Any) -> None:
    """Let a module add a reviewed reader hook (built-in readers only)."""
    from pfm.ingestion.domain import engine

    engine.register_hook(name, hook)
