"""Reminders port over F10: a monthly reminder for a plan's extra, created on the owner's action
and ended when the plan is abandoned. A reminder is never a payment."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.audit.application.services import SYSTEM
from pfm.common.clock import household_today
from pfm.identity.application.membership import current_tenant, owner_actor
from pfm.obligations.application import obligations
from pfm.obligations.application.dto import ObligationData, TermsData
from pfm.obligations.infrastructure.models import Obligation


class Reminders:
    def create(self, plan_id: uuid.UUID, label: str, amount: Decimal, start: dt.date) -> str:
        actor = owner_actor()
        if actor is None:
            raise RuntimeError("There is no household owner to remind.")
        ob = obligations.create(
            actor,
            SYSTEM,
            ObligationData(
                kind="other",
                payee_label=f"Extra prepayment: {label}"[:120],
                terms=TermsData(
                    effective_from=start,
                    schedule_kind="monthly",
                    anchor_date=start,
                    responsible_person_id=actor.person_id,
                    amount=amount,
                    estimate=amount,
                    amount_is_fixed=True,
                ),
                source_ref=plan_id,
                owner_module="optimizer",
            ),
        )
        return str(ob.id)

    def cancel(self, reminder_id: str) -> None:
        actor = owner_actor()
        ob = Obligation.objects.filter(id=reminder_id).first()
        if actor is None or ob is None or ob.state == "ended":
            return
        obligations.end(actor, SYSTEM, ob, household_today(current_tenant().time_zone))
