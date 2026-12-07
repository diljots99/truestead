"""Facts for the EMI optimizer (FR-012): lower regime, marginal rate, room per section."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.common.clock import household_today
from pfm.identity.application.membership import Actor
from pfm.tax.application import access, estimates, facts, rulesets
from pfm.tax.application.present import ESTIMATE_LABEL, money
from pfm.tax.domain import compare, engine


def planning_facts(
    actor: Actor, person_id: uuid.UUID, fy: int, as_of: dt.date | None = None
) -> dict[str, Any]:
    access.require_view(actor, person_id)
    estimates.check_supported(person_id)
    resolved = rulesets.resolve(fy)
    assembly = facts.assemble(person_id, fy, resolved.rules, as_of or household_today())
    old = engine.compute(assembly.facts, resolved.rules, "old")
    new = engine.compute(assembly.facts, resolved.rules, "new")
    lower = compare.compare(old, new).lower_regime
    rate = engine.marginal_rate(assembly.facts, resolved.rules, lower)
    rows = []
    for regime in ("old", "new"):
        for r in engine.deduction_results(assembly.facts, resolved.rules, regime):
            if r.available and regime == lower:
                rows.append(
                    {"section": r.section, "regimes": list(r.regimes), "room": money(r.room)}
                )
    return {
        "regime": lower,
        "marginal_rate": f"{rate.quantize(Decimal('0.0001')):f}",
        "sections": rows,
        "rule_set": rulesets.ref_json(resolved),
        "label": ESTIMATE_LABEL,
    }
