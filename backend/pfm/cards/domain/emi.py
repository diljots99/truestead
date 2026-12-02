"""EMI schedule and remaining principal (R12). Reducing balance, exact `Decimal`."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Context, Decimal

PAISA = Decimal("0.01")
_CTX = Context(prec=60)


@dataclass(frozen=True)
class ScheduledInstalment:
    sequence: int
    instalment: Decimal
    principal_part: Decimal
    interest_part: Decimal
    remaining_after: Decimal


def monthly_instalment(principal: Decimal, annual_rate_pct: Decimal, months: int) -> Decimal:
    """P x r / (1 - (1 + r)^-n) with r = annual rate / 12, rounded half-up to the paisa."""
    if months <= 0:
        raise ValueError("The tenure must be at least one month.")
    r = annual_rate_pct / Decimal(1200)
    if r == 0:
        return (principal / months).quantize(PAISA, rounding=ROUND_HALF_UP)
    factor = _CTX.power(Decimal(1) + r, -months)
    return (principal * r / (Decimal(1) - factor)).quantize(PAISA, rounding=ROUND_HALF_UP)


def schedule(
    principal: Decimal, annual_rate_pct: Decimal, months: int
) -> list[ScheduledInstalment]:
    """Every instalment; the last one absorbs the rounding residue so principal ends at zero."""
    emi = monthly_instalment(principal, annual_rate_pct, months)
    r = annual_rate_pct / Decimal(1200)
    remaining = principal
    rows: list[ScheduledInstalment] = []
    for n in range(1, months + 1):
        interest = (remaining * r).quantize(PAISA, rounding=ROUND_HALF_UP)
        part = remaining if n == months else min(max(emi - interest, Decimal(0)), remaining)
        remaining -= part
        rows.append(ScheduledInstalment(n, part + interest, part, interest, remaining))
    return rows


def remaining_principal(principal: Decimal, principal_parts: list[Decimal]) -> Decimal:
    """Principal not yet billed. Never negative, never rises."""
    return max(principal - sum(principal_parts, Decimal(0)), Decimal(0))


def instalments_remaining(tenure_months: int | None, billed: int) -> int | None:
    return None if tenure_months is None else max(tenure_months - billed, 0)
