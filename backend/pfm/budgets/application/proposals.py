"""Proposals for a new period: copy last month, or a 3 or 6 month average (research R17)."""

from __future__ import annotations

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.budgets.application import budgets as svc
from pfm.budgets.domain import periods as p
from pfm.budgets.infrastructure.models import Budget
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import queries

PAISA = Decimal("0.01")


def propose(
    actor: Actor, *, method: str, target_start: dt.date, scope: str = "household"
) -> list[dict[str, Any]]:
    """Drafts for a month; nothing is saved. Methods: copy, avg3, avg6."""
    if method not in ("copy", "avg3", "avg6"):
        raise Problem("Method is copy, avg3 or avg6.")
    if not p.is_start("month", target_start):
        raise Problem("A new month starts on the 1st.")
    previous = p.previous_start("month", target_start)
    mine = svc.visible(actor).filter(period_kind="month", scope=scope)
    out = []
    if method == "copy":
        for b in mine.filter(period_start=previous):
            out.append(
                {
                    "category_id": str(b.category_id),
                    "amount": str(b.amount),
                    "basis": "last month's budget",
                }
            )
        return out
    n = 3 if method == "avg3" else 6
    months = p.months_back(target_start, n)
    ids = {b.category_id for b in mine.filter(period_start__in=months)} | {
        b.category_id for b in mine.filter(period_start=previous)
    }
    for cid in sorted(ids, key=str):
        total = sum(
            (
                queries.category_actuals(m, p.period_end("month", m), {cid}).get(cid, Decimal(0))
                for m in months
            ),
            Decimal(0),
        )
        out.append(
            {
                "category_id": str(cid),
                "amount": str((total / n).quantize(PAISA, rounding=ROUND_HALF_UP)),
                "basis": f"average of the last {n} months' actual spending",
            }
        )
    return out


@transaction.atomic
def bulk_save(actor: Actor, items: list[dict[str, Any]], audit: AuditActor) -> list[Budget]:
    """Save several budgets together; one bad item saves none."""
    return [svc.create(actor, item, audit) for item in items]
