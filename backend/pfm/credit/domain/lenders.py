"""Lender name normalisation and alias resolution (research R7)."""

from __future__ import annotations

import re
from collections.abc import Mapping

from pfm.credit.domain import reference

_NOISE = {"ltd", "limited", "pvt", "private", "the", "co", "company", "of", "and"}
_PUNCT = re.compile(r"[^a-z0-9 ]+")


def normalise(name: str) -> str:
    """Case, punctuation and company suffixes removed: 'HDFC Bank Ltd.' -> 'hdfc bank'."""
    text = _PUNCT.sub(" ", name.lower().replace("&", " and "))
    tokens = [t for t in text.split() if t not in _NOISE]
    return " ".join(tokens)


def resolve(name: str, household: Mapping[str, str] | None = None) -> str | None:
    """Institution code for a bureau lender name; the household's own aliases come first."""
    key = normalise(name)
    if household and key in household:
        return household[key]
    shared = reference.lender_aliases()
    if key in shared:
        return shared[key]
    # The shared list stores names with their noise words already removed.
    return shared.get(normalise(key))
