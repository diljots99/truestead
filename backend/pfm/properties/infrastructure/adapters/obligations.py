"""A deposit refund still owed becomes a one-off F10 obligation. A reminder is never a payment."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.audit.application.services import SYSTEM
from pfm.identity.application.membership import owner_actor
from pfm.obligations.application import obligations
from pfm.obligations.application.dto import ObligationData, TermsData
from pfm.properties.application.errors import PortUnavailable


class ObligationsAdapter:
    def create_refund_obligation(
        self, tenancy_id: uuid.UUID, amount: Decimal, due_on: dt.date, currency: str
    ) -> uuid.UUID:
        actor = owner_actor()
        if actor is None:
            raise PortUnavailable("There is no household owner to remind.")
        ob = obligations.create(
            actor,
            SYSTEM,
            ObligationData(
                kind="other",
                payee_label="Security deposit refund",
                terms=TermsData(
                    effective_from=due_on,
                    schedule_kind="one_off",
                    anchor_date=due_on,
                    responsible_person_id=actor.person_id,
                    amount=amount,
                    estimate=amount,
                    currency=currency,
                    amount_is_fixed=True,
                ),
                linked_type="tenancy",
                linked_id=tenancy_id,
                source_ref=tenancy_id,
                owner_module="properties",
                confirm_duplicate=True,
            ),
        )
        return uuid.UUID(str(ob.id))
