"""Starter rule set: shipped reference data, resolved against the household's categories."""

from __future__ import annotations

import json
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Any

from pfm.categorisation.infrastructure.models import StarterRuleOverride
from pfm.ledger.infrastructure.models import Category

PATH = (
    Path(__file__).resolve().parent.parent
    / "infrastructure"
    / "reference"
    / "starter_rules_v1.json"
)
NAMESPACE = uuid.UUID("5f0c6f0e-6d1a-4c53-9a53-0d2c1f6b7a10")


@lru_cache(maxsize=1)
def load() -> dict[str, Any]:
    with PATH.open(encoding="utf-8") as handle:
        return json.load(handle)  # type: ignore[no-any-return]


def rule_id(key: str) -> uuid.UUID:
    """Stable id of a starter rule: stored on tags as the rule id (R5)."""
    return uuid.uuid5(NAMESPACE, key)


def starter_rules() -> list[dict[str, Any]]:
    return load()["rules"]  # type: ignore[no-any-return]


def categories_by_ref() -> dict[str, Category]:
    return {c.template_ref: c for c in Category.objects.exclude(template_ref="")}


def overrides() -> dict[str, bool]:
    return dict(StarterRuleOverride.objects.values_list("rule_key", "enabled"))


def listing() -> list[dict[str, Any]]:
    cats, off = categories_by_ref(), overrides()
    return [
        {
            "key": r["key"],
            "name": r["name"],
            "conditions": r["conditions"],
            "category_id": str(cats[r["category_ref"]].id) if r["category_ref"] in cats else None,
            "enabled": off.get(r["key"], True),
        }
        for r in starter_rules()
    ]
