"""Cost per card (US5, R8): classified charge lines by type, card and financial year."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.accounts.application import card_port
from pfm.cards.application import classification, fmt, profiles
from pfm.cards.application.bills import money
from pfm.cards.domain import charge_rules
from pfm.cards.infrastructure.models import CardLineClassification, CardProfile
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port

ZERO = Decimal(0)


def financial_year(start_year: int) -> tuple[dt.date, dt.date]:
    """April to March: 2025 means 1 Apr 2025 to 31 Mar 2026."""
    return dt.date(start_year, 4, 1), dt.date(start_year + 1, 3, 31)


def _lines(profile: CardProfile, card: card_port.CardAccount, start: dt.date, end: dt.date):  # type: ignore[no-untyped-def]
    lines = accounts_port.lines_in_range(card.ledger_account_id, start, end)
    types = classification.current({ln.entry_id for ln in lines})
    return [(ln, types[ln.entry_id]) for ln in lines if ln.entry_id in types]


def card_costs(
    profile: CardProfile, card: card_port.CardAccount, start: dt.date, end: dt.date
) -> dict[str, Any]:
    by_type: dict[str, dict[str, Any]] = {}
    needs_type: list[str] = []
    for line, cls in _lines(profile, card, start, end):
        benefit = charge_rules.is_benefit(cls.charge_type)
        # a cost is a credit line on the card (it raises what is owed); a benefit is a debit line.
        # The opposite direction is a reversal and counts against the total.
        sign = Decimal(1) if (line.side == "D") == benefit else Decimal(-1)
        row = by_type.setdefault(
            cls.charge_type, {"total": ZERO, "benefit": benefit, "entry_ids": []}
        )
        row["total"] += sign * line.amount.amount
        row["entry_ids"].append(str(line.entry_id))
        if cls.confidence == "low":
            needs_type.append(str(line.entry_id))
    costs = sum((r["total"] for r in by_type.values() if not r["benefit"]), ZERO)
    benefits = sum((r["total"] for r in by_type.values() if r["benefit"]), ZERO)
    closing_points = profile.point_value
    return {
        "account_id": str(card.id),
        "nickname": card.nickname,
        "from": start.isoformat(),
        "to": end.isoformat(),
        "types": [
            {
                "charge_type": k,
                "kind": "benefit" if v["benefit"] else "cost",
                "total": money(v["total"], card.currency),
                "entry_ids": v["entry_ids"],
            }
            for k, v in sorted(by_type.items())
        ],
        "costs": money(costs, card.currency),
        "benefits": money(benefits, card.currency),
        "net_cost": money(costs - benefits, card.currency),
        "needs_type": needs_type,
        "point_value": fmt.amount(closing_points) if closing_points is not None else None,
    }


def costs_json(
    actor: Actor, financial_year_start: int | None, start: dt.date | None, end: dt.date | None
) -> dict[str, Any]:
    if start is None or end is None:
        if financial_year_start is None:
            raise Problem("Give a financial year, or both dates.")
        start, end = financial_year(financial_year_start)
    if end < start:
        raise Problem("The end date can't be before the start date.")
    cards = [
        card_costs(profiles.profile_for(c.id), c, start, end)
        for c in card_port.list_cards(actor, True)
    ]
    total = sum((Decimal(c["net_cost"]["amount"]) for c in cards), ZERO)
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "cards": cards,
        "net_cost": money(total, "INR"),
    }


def lines_json(
    actor: Actor, account_id: uuid.UUID, start: dt.date, end: dt.date, charge_type: str | None
) -> list[dict[str, Any]]:
    profile, card = profiles.visible_profile(actor, account_id)
    return [
        {
            "entry_id": str(line.entry_id),
            "date": line.entry_date.isoformat(),
            "description": line.description,
            "side": line.side,
            "amount": money(line.amount.amount, card.currency),
            "charge_type": cls.charge_type,
            "confidence": cls.confidence,
            "rule_id": cls.rule_id,
        }
        for line, cls in _lines(profile, card, start, end)
        if charge_type is None or cls.charge_type == charge_type
    ]


def set_line_type(
    actor: Actor, audit: Any, account_id: uuid.UUID, entry_id: uuid.UUID, charge_type: str
) -> CardLineClassification:
    from pfm.cards.application import holders as line_holders

    profile, card = profiles.visible_profile(actor, account_id)
    line_holders.require_line_rights(actor, profile, card, entry_id)
    return classification.set_type(audit, profile, entry_id, charge_type)
