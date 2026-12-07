"""DebtHealth port over F12: the EMIs due and income behind the debt component, so the optimizer
can recompute the ratio with a lower EMI total. A pure read: nothing is written."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.health.application import compute as health_compute
from pfm.health.application import ports as health_ports
from pfm.health.application import settings as health_settings
from pfm.health.domain.types import Key
from pfm.identity.application.membership import Actor
from pfm.optimizer.domain.model import DebtHealth

WINDOW_MONTHS = 3


class DebtHealthSource:
    def health(self, actor: Actor, as_of: dt.date) -> DebtHealth:
        q = health_ports.Query(
            None, "responsibility", as_of, as_of, actor.is_owner, actor.person_id, actor.user_id
        )
        computed = health_compute.compute(q, health_settings.current())
        outcome = next(s for s in computed.total.components if s.key is Key.DEBT).outcome
        found = {i.key: i.value for i in outcome.inputs}
        if "emi_3m" not in found or "income_3m" not in found:
            return DebtHealth("unavailable", reason="The debt component could not be worked out.")
        return DebtHealth(
            "current",
            Decimal(str(found["income_3m"])) / WINDOW_MONTHS,
            Decimal(str(found["emi_3m"])) / WINDOW_MONTHS,
        )
