"""Owner-entered fallbacks for ports whose owning feature is not built yet (research R2).

Goals (F08) and the Tax planner (F14) do not exist yet. The emergency target is computed from the
EMIs and flagged for the owner to confirm; there are no alternative-return defaults, so the
comparison says so; tax comes from the owner's own inputs and the interim limits file (Q11).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.identity.application.membership import Actor
from pfm.optimizer.domain import tax_limits
from pfm.optimizer.domain.model import (
    AssetHolding,
    Emergency,
    Tax,
    TaxPerson,
)

TARGET_MONTHS = 6


class ComputedEmergencyTarget:
    """Six months of EMIs until a goal sets the target; never final, the owner must confirm."""

    def target(self, as_of: dt.date, monthly_emis: Decimal) -> Emergency:
        return Emergency(
            monthly_emis * TARGET_MONTHS,
            TARGET_MONTHS,
            "computed",
            True,
            "No emergency goal exists yet: six months of EMIs is used. Confirm it or set a goal.",
        )


class NoGrowthRates:
    def holdings(self, actor: Actor, as_of: dt.date) -> tuple[AssetHolding, ...]:
        return ()


class OwnerTaxContext:
    """Regime and marginal rate the owner entered, with the interim limits file."""

    owns_inputs = False

    def tax(self, as_of: dt.date) -> Tax:
        from pfm.optimizer.infrastructure.models import OptimizerTaxInput

        version, limits = tax_limits.load()
        rows = OptimizerTaxInput.objects.order_by("person_id", "-assessment_year")
        seen: set[str] = set()
        persons = []
        for r in rows:
            if str(r.person_id) in seen:
                continue
            seen.add(str(r.person_id))
            persons.append(TaxPerson(str(r.person_id), r.regime, r.marginal_rate, r.remaining_80c))
        return Tax(tuple(persons), limits, version, "owner_entered" if persons else "unknown")
