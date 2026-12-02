"""Deleting a document: which deletes need confirmation, and the impact token (FR-030)."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable

LIGHT_TARGETS = frozenset({"person"})


def is_heavy(target_types: Iterable[str]) -> bool:
    """A delete is heavy when the document is linked to anything other than a person."""
    return any(t not in LIGHT_TARGETS for t in target_types)


def impact_token(link_ids: Iterable[str]) -> str:
    """Changes whenever the set of links changes, so a stale confirmation is detected."""
    digest = hashlib.sha256("|".join(sorted(link_ids)).encode()).hexdigest()
    return digest[:32]
