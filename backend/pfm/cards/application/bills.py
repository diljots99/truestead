"""Bills: a statement summary plus the payments that settle it. Computed on read, never stored."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.accounts.application.card_port import CardAccount
from pfm.cards.application import cycle as cycle_service
from pfm.cards.application import fmt
from pfm.cards.application import payments as payments_reader
from pfm.cards.application import settings as card_settings
from pfm.cards.application.statements import current_day, current_statements, statement_json
from pfm.cards.domain import bill_status, interest
from pfm.cards.infrastructure.models import CardCycleVersion, CardProfile, CardStatement
from pfm.common.problems import NotVisible

ZERO = Decimal(0)
UNKNOWN_DUE = "due_date_unknown"


money = fmt.money


def _bill(st: CardStatement) -> bill_status.Bill | None:
    if st.due_date is None or st.minimum_due is None:
        return None
    return bill_status.Bill(st.id, st.statement_date, st.due_date, st.total_due, st.minimum_due)


def known_bills(statements: list[CardStatement]) -> list[bill_status.Bill]:
    """The statements that have a due date and a minimum due, as bills to evaluate."""
    return [b for b in (_bill(s) for s in statements) if b is not None]


def evaluate(
    profile: CardProfile,
    card: CardAccount,
    today: dt.date,
    *,
    force_unconfirmed: frozenset[uuid.UUID] = frozenset(),
    force_confirmed: frozenset[uuid.UUID] = frozenset(),
) -> dict[str, Any]:
    """Statuses of every bill with a known due date, with their applications."""
    statements = current_statements(profile, with_mismatches=True)
    bills = known_bills(statements)
    read = payments_reader.read(
        profile, card, force_unconfirmed=force_unconfirmed, force_confirmed=force_confirmed
    )
    results, applications, unapplied = bill_status.evaluate(bills, read.payments, today)
    return {
        "statements": {s.id: s for s in statements},
        "cycles": cycle_service.confirmed_versions(profile),
        "results": {r.bill_id: r for r in results},
        "applications": applications,
        "unapplied": unapplied,
        "read": read,
    }


def statuses(
    profile: CardProfile, card: CardAccount, today: dt.date, **force: Any
) -> dict[uuid.UUID, str]:
    return {k: r.status for k, r in evaluate(profile, card, today, **force)["results"].items()}


def _estimate(
    profile: CardProfile,
    result: bill_status.BillResult,
    st: CardStatement,
    currency: str,
    cycles: list[CardCycleVersion],
) -> dict[str, Any] | None:
    """The interest estimate, only when interest will be charged and a rate is recorded."""
    if not result.interest_warning:
        return None
    rate = cycle_service.rate_on(profile, st.statement_date, cycles)
    if rate is None:
        return None
    gst = (
        cycle_service.gst_on(profile, st.statement_date, cycles)
        or card_settings.get().default_gst_rate
    )
    est = interest.estimate_interest(result.remaining, rate, gst)
    return {
        "fact_status": "derived",
        "label": "estimate",
        "method": "unpaid amount x monthly rate, plus GST; issuers may charge from the "
        "transaction date",
        "monthly_rate": fmt.amount(rate),
        "gst_rate": fmt.amount(gst),
        "interest": money(est.interest, currency),
        "gst": money(est.gst, currency),
        "total": money(est.total, currency),
    }


def bill_json(
    profile: CardProfile,
    card: CardAccount,
    st: CardStatement,
    ctx: dict[str, Any],
    today: dt.date,
) -> dict[str, Any]:
    result: bill_status.BillResult | None = ctx["results"].get(st.id)
    cur = card.currency
    base = {
        "statement": statement_json(st, cur),
        "statement_id": str(st.id),
        "account_id": str(card.id),
        "card": {"nickname": card.nickname, "last4": card.last4},
        "total_due": money(st.total_due, cur),
        "minimum_due": money(st.minimum_due, cur),
        "due_date": st.due_date.isoformat() if st.due_date else None,
        "fact_status": st.fact_status,
    }
    if result is None:
        return {
            **base,
            "status": UNKNOWN_DUE,
            "applied": None,
            "remaining": None,
            "payments": [],
            "flags": [],
            "estimate": None,
            "interest_warning": False,
            "on_time": None,
        }
    nxt = [s for s in ctx["statements"].values() if s.statement_date > st.statement_date]
    actual = min(nxt, key=lambda s: s.statement_date).interest if nxt else None
    estimate = _estimate(profile, result, st, cur, ctx["cycles"])
    comparison = None
    if estimate is not None and actual is not None:
        diff = interest.actual_vs_estimate(actual, Decimal(estimate["interest"]["amount"]))
        comparison = {
            "actual": money(diff.actual, cur),
            "estimate": money(diff.estimate, cur),
            "difference": money(diff.difference, cur),
        }
    return {
        **base,
        "status": result.status,
        "on_time": result.on_time,
        "applied": money(result.applied, cur),
        "remaining": money(result.remaining, cur),
        "unconfirmed": money(result.unconfirmed, cur),
        "interest_warning": result.interest_warning,
        "estimate": estimate,
        "actual_vs_estimate": comparison,
        "flags": list(result.flags),
        "payments": [
            {
                "entry_id": str(a.payment_id),
                "date": a.payment_date.isoformat(),
                "amount": money(a.amount, cur),
            }
            for a in ctx["applications"]
            if a.bill_id == st.id
        ],
        "credits_received": [
            {"entry_id": str(e), "date": d.isoformat(), "amount": money(a, cur)}
            for e, d, a in ctx["read"].credits_received
            if d > st.statement_date
        ],
    }


def bills_of(
    profile: CardProfile, card: CardAccount, today: dt.date | None = None
) -> list[dict[str, Any]]:
    today = today or current_day()
    ctx = evaluate(profile, card, today)
    return [bill_json(profile, card, s, ctx, today) for s in ctx["statements"].values()]


def one_bill(profile: CardProfile, card: CardAccount, statement_id: uuid.UUID) -> dict[str, Any]:
    today = current_day()
    ctx = evaluate(profile, card, today)
    st = ctx["statements"].get(statement_id)
    if st is None:
        raise NotVisible("No such bill.")
    return bill_json(profile, card, st, ctx, today)


OPEN_STATUSES = ("due", "partly_paid", "overdue", "minimum_paid")


def open_bills(profile: CardProfile, card: CardAccount, today: dt.date) -> list[dict[str, Any]]:
    return [b for b in bills_of(profile, card, today) if b["status"] in OPEN_STATUSES]
