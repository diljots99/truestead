"""Version chains: a document may replace one older document; chains are linear (FR-012).

`supersedes` maps each document id to the id of the older document it replaces (or None).
Pure Python.
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping

type Id = Hashable


def would_cycle(newer: Id, older: Id, supersedes: Mapping[Id, Id | None]) -> bool:
    """Would making `newer` replace `older` create a loop (or a self-replacement)?"""
    if newer == older:
        return True
    seen: set[Id] = set()
    current: Id | None = older
    while current is not None and current not in seen:
        if current == newer:
            return True
        seen.add(current)
        current = supersedes.get(current)
    return False


def successor_of(doc: Id, supersedes: Mapping[Id, Id | None]) -> Id | None:
    for newer, older in supersedes.items():
        if older == doc:
            return newer
    return None


def chain_containing(
    doc: Id, supersedes: Mapping[Id, Id | None], skip: frozenset[Id] = frozenset()
) -> list[Id]:
    """The whole chain through `doc`, oldest first. Members in `skip` (binned) are left out."""
    oldest = doc
    seen = {doc}
    while (older := supersedes.get(oldest)) is not None and older not in seen:
        oldest = older
        seen.add(oldest)
    ordered = [oldest]
    while (newer := successor_of(ordered[-1], supersedes)) is not None and newer not in ordered:
        ordered.append(newer)
    return [d for d in ordered if d not in skip]


def head(doc: Id, supersedes: Mapping[Id, Id | None]) -> Id:
    """The newest document in the chain through `doc`."""
    return chain_containing(doc, supersedes)[-1]


def bridge_on_purge(purged: Id, supersedes: Mapping[Id, Id | None]) -> dict[Id, Id | None]:
    """The map after `purged` leaves: its successor now replaces its predecessor, so the chain
    stays linear."""
    result = {k: v for k, v in supersedes.items() if k != purged}
    successor = successor_of(purged, supersedes)
    if successor is not None:
        result[successor] = supersedes.get(purged)
    return result
