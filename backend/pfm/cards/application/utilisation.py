"""Utilisation across cards and over time (US4, R10). Computed on read."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.accounts.application import card_port
from pfm.cards.application import limits, owed, profiles
from pfm.cards.application import settings as card_settings
from pfm.cards.application.bills import money
from pfm.cards.application.statements import current_day, current_statements
from pfm.cards.domain import utilisation as rules
from pfm.cards.infrastructure.models import CardProfile
from pfm.identity.application.membership import Actor


def _one(profile: CardProfile, card: card_port.CardAccount, day: dt.date, threshold: Decimal):  # type: ignore[no-untyped-def]
    amounts = owed.owed_as_of(profile, card, day)
    return amounts, of_owed(profile, amounts, day, threshold)


def of_owed(
    profile: CardProfile, amounts: owed.Owed, day: dt.date, threshold: Decimal
) -> rules.Utilisation:
    """Utilisation from an owed figure already read (no second read of the ledger)."""
    return rules.utilisation(amounts.total, limits.limit_on(profile, day), threshold)


def utilisation_json(actor: Actor) -> dict[str, Any]:
    day = current_day()
    threshold = card_settings.get().utilisation_threshold
    items: list[tuple[str, rules.Utilisation]] = []
    cards: list[dict[str, Any]] = []
    for card in card_port.list_cards(actor):
        profile = profiles.profile_for(card.id)
        amounts, util = _one(profile, card, day, threshold)
        items.append((card.nickname, util))
        cards.append(
            {
                "account_id": str(card.id),
                "nickname": card.nickname,
                "last4": card.last4,
                "used": money(util.used, card.currency),
                "limit": money(util.limit, card.currency) if util.limit is not None else None,
                "percent": str(util.percent) if util.percent is not None else None,
                "state": util.state,
                "owed": owed.owed_json(amounts, card.currency),
            }
        )
    total = rules.overall(items)
    return {
        "as_of": day.isoformat(),
        "threshold": str(threshold),
        "cards": cards,
        "overall": {
            "used": money(total.used, "INR"),
            "limit": money(total.limit, "INR"),
            "percent": str(total.percent) if total.percent is not None else None,
            "excluded": list(total.excluded),
            "note": "Cards with an unknown limit are left out of the overall figure."
            if total.excluded
            else None,
        },
    }


def trend_json(actor: Actor, account_id: uuid.UUID) -> dict[str, Any]:
    profile, card = profiles.visible_profile(actor, account_id)
    threshold = card_settings.get().utilisation_threshold
    statements = list(reversed(current_statements(profile)))
    series = owed.owed_series(profile, card, [st.statement_date for st in statements])
    versions = [(v.effective_from, v.limit_amount) for v in limits.versions(profile)]
    points = []
    for st in statements:
        limit = rules.limit_on(versions, st.statement_date)
        util = rules.utilisation(series[st.statement_date].total, limit, threshold)
        points.append(
            {
                "date": st.statement_date.isoformat(),
                "used": money(util.used, card.currency),
                "percent": str(util.percent) if util.percent is not None else None,
                "state": util.state,
            }
        )
    return {"account_id": str(account_id), "points": points}
