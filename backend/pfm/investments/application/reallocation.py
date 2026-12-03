"""Re-allocation after a back-dated transaction (research R5, FR-009).

A purchase dated before an existing sale changes which lots FIFO takes. The proposal shows each
affected sale's old and new gain; applying it, in one atomic step, supersedes the old lot
allocations, writes the new ones and posts the net change in cost taken as one adjustment entry.
A locked month blocks it.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import DatabaseError, transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.ids import uuid7
from pfm.common.money import Money
from pfm.common.problems import Problem
from pfm.investments.application import transactions as txns
from pfm.investments.application.errors import PeriodBlocked
from pfm.investments.domain.lots import money4
from pfm.investments.infrastructure.models import Holding, InvestmentTransaction, LotAllocation
from pfm.ledger.application import investments_port as ledger

SALE_TYPES = ("sale", "redemption", "maturity", "call", "switch_out")


@dataclass(frozen=True)
class Change:
    sale_id: uuid.UUID
    sale_date: dt.date
    old_cost: Decimal
    new_cost: Decimal
    old_gain: Decimal
    new_gain: Decimal


def proposal(holding: Holding) -> list[Change]:
    """Sales whose FIFO result differs from the one that was posted."""
    position = txns.holding_position(holding)
    changes: list[Change] = []
    for sale in InvestmentTransaction.objects.filter(holding=holding, type__in=SALE_TYPES):
        posted = list(
            LotAllocation.objects.filter(sale_transaction=sale, superseded_by_batch__isnull=True)
        )
        if not posted:
            continue
        old_cost = sum((a.cost for a in posted), Decimal(0))
        proceeds = sum((a.proceeds for a in posted), Decimal(0))
        fresh = [a for a in position.allocations if a.sale_id == sale.id]
        new_cost = sum((a.cost for a in fresh), Decimal(0))
        if new_cost != old_cost or {a.origin_id for a in fresh} != {
            a.acquisition_transaction_id for a in posted
        }:
            changes.append(
                Change(
                    sale.id,
                    sale.trade_date,
                    old_cost,
                    new_cost,
                    proceeds - old_cost,
                    proceeds - new_cost,
                )
            )
    return sorted(changes, key=lambda c: (c.sale_date, str(c.sale_id)))


def proposal_json(changes: list[Change]) -> list[dict[str, Any]]:
    return [
        {
            "sale_id": str(c.sale_id),
            "sale_date": c.sale_date.isoformat(),
            "old_gain": f"{c.old_gain:f}",
            "new_gain": f"{c.new_gain:f}",
            "old_cost": f"{c.old_cost:f}",
            "new_cost": f"{c.new_cost:f}",
        }
        for c in changes
    ]


@transaction.atomic
def apply(audit: AuditActor, holding: Holding) -> uuid.UUID | None:
    """Apply the proposal. Returns the batch id, or None when nothing changed."""
    changes = proposal(holding)
    if not changes:
        return None
    batch = uuid7()
    position = txns.holding_position(holding)
    delta = sum((c.new_cost - c.old_cost for c in changes), Decimal(0))
    for change in changes:
        LotAllocation.objects.filter(
            sale_transaction_id=change.sale_id, superseded_by_batch__isnull=True
        ).update(superseded_by_batch=batch)
        sale = InvestmentTransaction.objects.get(id=change.sale_id)
        txns._persist_allocations(sale, position, change.new_cost)
    if delta != 0:
        try:
            with transaction.atomic():
                ledger.post_event(
                    "investment_cost_adjustment",
                    on=changes[0].sale_date,
                    description=f"{holding.display_name}: cost re-allocated",
                    ctx=ledger.derived_context(audit, "investment re-allocation"),
                    amount=Money(money4(abs(delta)), holding.currency),
                    holding=holding.ledger_account_id,
                    gain_account=txns.SYS_GAIN,
                    cost_increased=delta > 0,
                )
        except Problem as exc:
            if exc.code == "period_locked":
                raise PeriodBlocked(
                    "A locked month blocks this re-allocation. Unlock it or review it."
                ) from exc
            raise
        except DatabaseError as exc:  # pragma: no cover - the posting layer maps these
            raise PeriodBlocked(str(exc)) from exc
    record_audit(
        audit,
        "reallocate",
        "investment_holding",
        holding.id,
        after={"batch": str(batch), "sales": len(changes), "cost_delta": f"{delta:f}"},
    )
    return batch
