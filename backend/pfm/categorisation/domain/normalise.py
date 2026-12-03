"""Text normalisation shared by payee resolution and rule matching (research R3). Pure functions."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

_PUNCT = re.compile(r"[^\w@.\s]|_", re.UNICODE)
_SPACES = re.compile(r"\s+")
_SUFFIXES = {"LTD", "LIMITED", "PVT", "PRIVATE", "INDIA", "INC", "LLP", "CO"}
_TRAILING_DIGITS = re.compile(r"\s*\d+$")


@lru_cache(maxsize=16384)
def normalise(text: str) -> str:
    """Upper-case, NFKC, punctuation removed, runs of spaces collapsed."""
    folded = unicodedata.normalize("NFKC", text or "").upper()
    folded = _PUNCT.sub(" ", folded).replace(".", " ") if "@" not in folded else folded
    if "@" in folded:
        folded = _PUNCT.sub(" ", folded)
    return _SPACES.sub(" ", folded).strip()


@lru_cache(maxsize=16384)
def normalise_payee(text: str) -> str:
    """Normalise a payee name: also drop company suffixes and trailing digits."""
    tokens = [t for t in normalise(text).split() if t not in _SUFFIXES]
    return _TRAILING_DIGITS.sub("", " ".join(tokens)).strip()


@lru_cache(maxsize=16384)
def _tokens(text: str) -> tuple[str, ...]:
    return tuple(normalise(text).split())


def tokens(text: str) -> list[str]:
    return list(_tokens(text))


def contains_tokens(haystack: str, needle: str) -> bool:
    """Whole-token match: every token of `needle` appears in order and adjacent in `haystack`."""
    want, have = _tokens(needle), _tokens(haystack)
    if not want:
        return False
    return any(have[i : i + len(want)] == want for i in range(len(have) - len(want) + 1))


def normalise_vpa(vpa: str) -> str:
    return (vpa or "").strip().upper()


def looks_like_vpa(text: str) -> bool:
    return re.fullmatch(r"[\w.\-]{2,}@[A-Za-z]{2,}", (text or "").strip()) is not None
