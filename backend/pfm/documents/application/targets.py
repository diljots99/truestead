"""The link-target registry (research R3).

Modules that own records a document can prove (ledger entries, accounts, statements, loans, ...)
register a `LinkTarget` at startup, so the vault never imports their tables. The vault asks the
registry whether a record exists, how to label it, and which of a batch the caller may see.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from typing import Any, Protocol

from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor


class UnknownTarget(Problem):
    code = "unknown_link_target"
    title = "That kind of record can't be linked to a document"


class LinkTarget(Protocol):
    kind: str

    def exists(self, target_id: uuid.UUID) -> bool: ...

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]: ...

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]: ...


_registry: dict[str, LinkTarget] = {}


def register(target: LinkTarget) -> None:
    if target.kind in _registry:
        raise ValueError(f"Link target {target.kind!r} is already registered")
    _registry[target.kind] = target


def get(kind: str) -> LinkTarget:
    try:
        return _registry[kind]
    except KeyError:
        raise UnknownTarget(f"{kind!r} is not a record type documents can be linked to.") from None


def kinds() -> list[str]:
    return sorted(_registry)


def reset(targets: dict[str, Any] | None = None) -> None:
    """Empty (or replace) the registry. Tests only."""
    _registry.clear()
    if targets:
        _registry.update(targets)
