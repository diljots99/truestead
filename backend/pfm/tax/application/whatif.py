"""What-if: stateless. Applies the request's hypothetical items in memory; writes nothing."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from pfm.common.clock import household_today
from pfm.identity.application.membership import Actor
from pfm.tax.application import access, errors, estimates, facts, rulesets
from pfm.tax.application.present import money_req
from pfm.tax.domain import whatif as wi

MAX_ITEMS = 50
KINDS = {"deduction", "income", "exemption"}


def parse_items(raw: Any) -> tuple[wi.HypotheticalItem, ...]:
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_ITEMS:
        raise errors.Invalid(f"Give between 1 and {MAX_ITEMS} items.")
    items = []
    for row in raw:
        try:
            kind = row["kind"]
            amount = Decimal(str(row["amount"]["amount"]))
        except (KeyError, TypeError, InvalidOperation) as exc:
            raise errors.Invalid("Each item needs a kind and an amount.") from exc
        if kind not in KINDS or amount < 0:
            raise errors.Invalid("Each item needs a known kind and an amount of zero or more.")
        items.append(wi.HypotheticalItem(kind, amount, row.get("section"), row.get("label")))
    return tuple(items)


def run(
    actor: Actor, person_id: uuid.UUID, fy: int, body: dict[str, Any], as_of: dt.date | None = None
) -> dict[str, Any]:
    access.require_view(actor, person_id)
    estimates.check_supported(person_id)
    items = parse_items(body.get("items"))
    resolved = rulesets.resolve(fy)
    assembly = facts.assemble(person_id, fy, resolved.rules, as_of or household_today())
    out = wi.run(assembly.facts, resolved.rules, items)
    return {
        "scenario_label": wi.SCENARIO_LABEL,
        "rule_set": rulesets.ref_json(resolved),
        "regimes": [
            {
                "regime": r.regime,
                "base_tax": money_req(r.base_tax),
                "scenario_tax": money_req(r.scenario_tax),
                "change": money_req(r.change),
                "unavailable_items": list(r.unavailable_items),
            }
            for r in out.regimes
        ],
        "lower_regime_base": out.lower_base,
        "lower_regime_scenario": out.lower_scenario,
        "lower_regime_changed": out.lower_base != out.lower_scenario,
        "no_benefit": [
            {"label": n.label, "amount": money_req(n.amount), "reason": n.reason}
            for n in out.no_benefit
        ],
    }
