"""What changed between a saved snapshot and the current one (FR-015, US7)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from pfm.optimizer.domain.model import InputSnapshot, LoanState, q2


@dataclass(frozen=True)
class Change:
    field: str
    loan_id: str | None
    was: str | None
    now: str | None
    explanation: str


def _text(value: object) -> str | None:
    if value is None:
        return None
    return format(value, "f") if isinstance(value, Decimal) else str(value)


def _row(field: str, loan: str | None, was: object, now: object, why: str) -> Change | None:
    return None if was == now else Change(field, loan, _text(was), _text(now), why)


def _loan_changes(old: LoanState, new: LoanState) -> list[Change | None]:
    i = old.loan_id
    return [
        _row(
            "outstanding_principal",
            i,
            q2(old.outstanding_principal),
            q2(new.outstanding_principal),
            "The balance changed, for example after a prepayment or the EMIs paid since.",
        ),
        _row("nominal_rate", i, old.nominal_rate, new.nominal_rate, "The interest rate changed."),
        _row("emi", i, q2(old.emi), q2(new.emi), "The EMI changed."),
        _row(
            "remaining_months",
            i,
            old.remaining_months,
            new.remaining_months,
            "The remaining tenure changed.",
        ),
        _row(
            "data_status",
            i,
            old.data_status,
            new.data_status,
            "How current the loan data is changed.",
        ),
    ]


def changed_inputs(saved: InputSnapshot, current: InputSnapshot) -> tuple[Change, ...]:
    """Listed changes, loans by id, then liquidity, reserve, dues and tax."""
    out: list[Change | None] = []
    now = {loan.loan_id: loan for loan in current.loans}
    old = {loan.loan_id: loan for loan in saved.loans}
    for loan_id in sorted(old):
        if loan_id in now:
            out += _loan_changes(old[loan_id], now[loan_id])
        else:
            out.append(
                Change("loan", loan_id, old[loan_id].label, None, "The loan is no longer listed.")
            )
    for loan_id in sorted(set(now) - set(old)):
        out.append(Change("loan", loan_id, None, now[loan_id].label, "A loan was added."))
    a, b = saved, current
    out += [
        _row(
            "available_now",
            None,
            a.liquidity.available_now,
            b.liquidity.available_now,
            "Money available now changed.",
        ),
        _row(
            "accessible_with_notice",
            None,
            a.liquidity.accessible_with_notice,
            b.liquidity.accessible_with_notice,
            "Money accessible with notice changed.",
        ),
        _row(
            "emergency_target",
            None,
            a.emergency.amount,
            b.emergency.amount,
            "The emergency reserve target changed.",
        ),
        _row("dues_30d", None, a.dues.amount, b.dues.amount, "Dues in the next 30 days changed."),
        _row("tax", None, a.tax.persons, b.tax.persons, "A tax input changed."),
    ]
    return tuple(c for c in out if c is not None)
