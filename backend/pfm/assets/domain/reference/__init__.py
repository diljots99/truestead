"""Shared, versioned reference data for assets (data-model.md "Shared reference data").

Kept as read-only JSON datasets loaded once; they are not tenant data, and a household overrides a
depreciation rate in its own `DepreciationOverride` rows.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

CATEGORIES = ("electronics", "appliance", "furniture", "vehicle", "property", "other")
_HERE = Path(__file__).parent


@cache
def _load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((_HERE / name).read_text(encoding="utf-8"))
    return data


def default_rate(category: str) -> Decimal | None:
    """The shared yearly rate (percent) for a category, or None when there is no default."""
    raw = _load("depreciation_defaults_v1.json")["rates_pct"].get(category)
    return None if raw is None else Decimal(raw)


def normalise_merchant(text: str) -> str:
    """Upper case with punctuation and runs of spaces collapsed (data-model DurableMerchant)."""
    return re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9]+", " ", text or "")).strip().upper()


@cache
def durable_merchants() -> dict[str, tuple[str, str]]:
    """normalised name -> (display name, suggested category)."""
    return {
        m["name"]: (m["display"], m["category"])
        for m in _load("durable_merchants_v1.json")["merchants"]
    }


def merchant_match(description: str) -> tuple[str, str, str] | None:
    """(normalised name, display name, category) when the text contains a listed merchant."""
    text = normalise_merchant(description)
    for name, (display, category) in durable_merchants().items():
        if name in text:
            return name, display, category
    return None


def looks_like_gold(name: str) -> bool:
    words = set(normalise_merchant(name).split())
    return bool(words & set(_load("gold_keywords_v1.json")["keywords"]))
