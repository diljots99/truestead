"""Reward points (US6): the chain, the balance and what expires soon. Points are never money."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from pfm.cards.application import profiles
from pfm.cards.application.bills import money
from pfm.cards.application.statements import current_day
from pfm.cards.domain import points as rules
from pfm.cards.infrastructure.models import CardStatementPoints
from pfm.identity.application.membership import Actor


def rewards_json(actor: Actor, account_id: uuid.UUID) -> dict[str, Any]:
    profile, card = profiles.visible_profile(actor, account_id)
    rows = list(
        CardStatementPoints.objects.filter(
            statement__profile=profile, statement__superseded_by__isnull=True
        )
        .select_related("statement")
        .order_by("-statement__statement_date")
    )
    today = current_day()
    latest = rows[0] if rows else None
    flags: list[str] = []
    if latest is not None:
        if not latest.chain_ok:
            flags.append("points_chain_broken")
        if latest.continues_previous is False:
            flags.append("points_not_continuous")
    soon = bool(
        latest and rules.expiring_soon(latest.expiring_on, today) and latest.expiring_soon_points
    )
    value = None
    if latest and latest.closing is not None and profile.point_value is not None:
        value = {
            "label": "estimate",
            "fact_status": "derived",
            "amount": money(Decimal(latest.closing) * profile.point_value, card.currency),
        }
    return {
        "account_id": str(account_id),
        "balance": latest.closing if latest else None,
        "as_of": latest.statement.statement_date.isoformat() if latest else None,
        "expiring_soon": soon,
        "expiring_points": latest.expiring_soon_points if soon and latest else None,
        "expiring_on": latest.expiring_on.isoformat()
        if soon and latest and latest.expiring_on
        else None,
        "flags": flags,
        "estimated_value": value,
        "history": [
            {
                "statement_date": r.statement.statement_date.isoformat(),
                "opening": r.opening,
                "earned": r.earned,
                "redeemed": r.redeemed,
                "expired": r.expired,
                "closing": r.closing,
                "chain_ok": r.chain_ok,
                "continues_previous": r.continues_previous,
            }
            for r in rows
        ],
    }
