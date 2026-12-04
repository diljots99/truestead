"""`build()`: the only code that calls ports (research R2, R14).

Every upstream figure the engine uses ends up in the returned `InputSnapshot`, so a saved analysis
can be reproduced from it. A port that fails gives that figure "unavailable" with a reason and the
rest of the analysis continues (Principle V); unknowns are passed through, never defaulted.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import logging
from collections.abc import Callable

from pfm.common.clock import household_today
from pfm.identity.application.membership import Actor, current_tenant
from pfm.optimizer.application import ports as ports_mod
from pfm.optimizer.domain.model import (
    ZERO,
    AssetHolding,
    DebtHealth,
    Dues,
    Emergency,
    Forecast,
    InputSnapshot,
    Liquidity,
    LoanState,
    Tax,
)
from pfm.optimizer.domain.opportunity import weighted_default

STALE_DAYS = 92  # three months without a reconciled statement
log = logging.getLogger(__name__)


def today() -> dt.date:
    return household_today(current_tenant().time_zone)


def _safe[T](call: Callable[[], T], fallback: T, label: str, notes: list[str]) -> T:
    """A failing port gives the fallback and a note; it never fails the analysis."""
    try:
        return call()
    except Exception as exc:  # no silent failure: the reason is shown with the figure
        log.warning("optimizer port %s failed: %s", label, type(exc).__name__)
        notes.append(f"{label} is not available right now ({exc}).")
        return fallback


def _aged(loan: LoanState, as_of: dt.date) -> LoanState:
    if loan.data_status == "unknown":
        return loan
    recent = (
        loan.last_reconciled_on is not None and (as_of - loan.last_reconciled_on).days <= STALE_DAYS
    )
    return dataclasses.replace(loan, data_status="current" if recent else "stale")


def build(
    actor: Actor,
    *,
    source_account_ids: tuple[str, ...] = (),
    legal_view: bool = False,
    as_of: dt.date | None = None,
) -> InputSnapshot:
    p = ports_mod.get()
    day = as_of or today()
    notes: list[str] = []
    book = _safe(
        lambda: p.loan_book.loans(actor, day, legal_view),
        ports_mod.LoanBookResult([], ["Loans are not available yet."], False),
        "Loans",
        notes,
    )
    cards = _safe(
        lambda: p.cards.loans(actor, day),
        ports_mod.LoanBookResult([], [], False),
        "Card balances",
        notes,
    )
    notes.extend(book.notes + cards.notes)
    loans = tuple(
        sorted((_aged(ln, day) for ln in [*book.loans, *cards.loans]), key=lambda ln: ln.loan_id)
    )
    emis = sum((ln.emi for ln in loans), start=ZERO)
    liquidity = _safe(
        lambda: p.liquidity.liquidity(actor, day, source_account_ids),
        Liquidity(None, None, status="unavailable", reason="Money available is not available."),
        "Money available",
        notes,
    )
    emergency = _safe(
        lambda: p.emergency.target(day, emis),
        Emergency(None, None, "computed", True, "The emergency target is not available."),
        "The emergency target",
        notes,
    )
    dues = _safe(
        lambda: p.dues.dues(actor, day), Dues(None, reason="Dues are not available."), "Dues", notes
    )
    forecast = _safe(
        lambda: p.forecast.forecast(actor, day, source_account_ids),
        Forecast("unchecked", reason="The forecast is not available."),
        "The forecast",
        notes,
    )
    health = _safe(
        lambda: p.health.health(actor, day),
        DebtHealth("unavailable", reason="The financial health score is not available."),
        "The financial health score",
        notes,
    )
    tax = _safe(lambda: p.tax.tax(day), Tax(), "Tax inputs", notes)
    holdings: tuple[AssetHolding, ...] = _safe(
        lambda: p.growth.holdings(actor, day), (), "Alternative returns", notes
    )
    mine = next((t for t in tax.persons if t.person_id == str(actor.person_id)), None)
    return InputSnapshot(
        as_of=day,
        loans=loans,
        liquidity=dataclasses.replace(liquidity, source_account_ids=source_account_ids),
        emergency=emergency,
        dues=dues,
        forecast=forecast,
        tax=tax,
        debt_health=health,
        alternative_default=weighted_default(holdings, mine.marginal_rate if mine else None),
        notes=tuple(notes),
    )


__all__ = ["STALE_DAYS", "build", "today"]
