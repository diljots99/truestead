"""Advance-tax schedule and the instalment obligations (reminders; paid only by matching)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.common.clock import household_today
from pfm.identity.application.membership import Actor
from pfm.tax.application import access, estimates, payments
from pfm.tax.application.ports import get_ports
from pfm.tax.application.present import ESTIMATE_LABEL, money, money_req
from pfm.tax.domain import advance_tax as adv
from pfm.tax.domain import compare
from pfm.tax.domain.types import ZERO, SourceRef
from pfm.tax.infrastructure import models as m


def _net_liability(live: estimates.Live) -> tuple[Decimal, list[tuple[dt.date, Decimal]]]:
    lower = live.old if compare.compare(live.old, live.new).lower_regime == "old" else live.new
    ports = get_ports()
    person = uuid.UUID(live.estimate["person_id"])
    fy = live.estimate["financial_year"]
    deducted = sum((t.amount for t in payments.dedupe_tds(live.assembly.tds)), ZERO)
    paid = [
        (when, amount)
        for p, amount, when in payments.matched_payments(person, fy, ports)
        if p.kind in ("advance_tax", "self_assessment")
    ]
    return adv.liability_for_advance(lower.total_tax, deducted), paid


def _ids(person_id: uuid.UUID, fy: int) -> dict[int, m.AdvanceInstalment]:
    return {
        i.sequence: i
        for i in m.AdvanceInstalment.objects.filter(person_id=person_id, financial_year=fy)
    }


def schedule_json(
    actor: Actor, person_id: uuid.UUID, fy: int, as_of: dt.date | None = None
) -> dict[str, Any]:
    access.require_view(actor, person_id)
    today = as_of or household_today()
    live = estimates.live(actor, person_id, fy, today)
    liability, paid = _net_liability(live)
    sched = adv.schedule(live.resolved.rules.advance, liability, paid, today)
    saved = _ids(person_id, fy)
    rows = []
    for r in sched.instalments:
        row = saved.get(r.sequence)
        ref = row.obligation_ref if row else None
        rows.append(
            {
                "id": str(row.id)
                if row
                else str(uuid.uuid5(uuid.NAMESPACE_URL, f"{person_id}:{fy}:{r.sequence}")),
                "sequence": r.sequence,
                "due_date": r.due_date.isoformat(),
                "cumulative_percent": f"{r.cumulative_percent:f}",
                "cumulative_due": money_req(r.cumulative_due),
                "paid": money_req(r.paid),
                "shortfall": money_req(r.shortfall),
                "past_due": r.past_due,
                "interest_estimate": money(r.interest_estimate),
                "obligation_ref": ref,
            }
        )
    return {
        "applies": sched.applies,
        "reason": sched.reason,
        "label": ESTIMATE_LABEL,
        "instalments": rows,
    }


def sync_obligations(
    actor: Actor, person_id: uuid.UUID, fy: int, as_of: dt.date | None = None
) -> dict[str, Any]:
    """Create or refresh one expected obligation per instalment; running it twice adds nothing."""
    access.require_view(actor, person_id)
    today = as_of or household_today()
    live = estimates.live(actor, person_id, fy, today)
    liability, paid = _net_liability(live)
    sched = adv.schedule(live.resolved.rules.advance, liability, paid, today)
    ports = get_ports()
    for r in sched.instalments:
        remaining = r.shortfall
        row = m.AdvanceInstalment.objects.filter(
            person_id=person_id, financial_year=fy, sequence=r.sequence
        ).first()
        values = {
            "due_date": r.due_date,
            "cumulative_percent": r.cumulative_percent,
            "expected_amount": r.cumulative_due,
            "rule_set_version": live.resolved.version,
        }
        if row is None:
            row = m.AdvanceInstalment.objects.create(
                person_id=person_id, financial_year=fy, sequence=r.sequence, **values
            )
        else:
            for key, value in values.items():
                setattr(row, key, value)
            row.save()
        if remaining > 0:
            ref: SourceRef = ports.obligations.upsert_expected(
                f"tax-advance:{person_id}:{fy}:{r.sequence}",
                person_id,
                r.due_date,
                remaining,
                f"Advance tax instalment {r.sequence}",
            )
            row.obligation_ref = ref.as_dict()
            row.save(update_fields=["obligation_ref"])
    return schedule_json(actor, person_id, fy, today)
