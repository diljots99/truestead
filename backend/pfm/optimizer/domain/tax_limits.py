"""The interim deduction limits (research R5, plan Q11): a small versioned file owned by F13
until the Tax planner (F14) takes it over."""

from __future__ import annotations

import json
from decimal import Decimal
from importlib import resources

from pfm.optimizer.domain.model import TaxLimit

HEAD_ALIASES = {"home_loan_interest_self_occupied": "home_loan_self_occupied"}


def load() -> tuple[str, tuple[TaxLimit, ...]]:
    """`(dataset_version, limits)` read from `reference/tax_limits_v1.json`."""
    raw = json.loads(
        resources.files("pfm.optimizer.domain.reference")
        .joinpath("tax_limits_v1.json")
        .read_text(encoding="utf-8")
    )
    limits = tuple(
        TaxLimit(HEAD_ALIASES.get(x["head"], x["head"]), x["regime"], Decimal(x["annual_limit"]))
        for x in raw["limits"]
    )
    return raw["dataset_version"], limits
