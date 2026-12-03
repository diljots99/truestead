"""Money and rate helpers for loans. `Decimal` only, never float (constitution, money rules)."""

from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

PAISA = Decimal("0.01")
HUNDRED = Decimal(100)


def paisa(value: Decimal) -> Decimal:
    """Round to two places, half up, as lenders do at a row boundary."""
    return value.quantize(PAISA, rounding=ROUND_HALF_UP)


def paisa_up(value: Decimal) -> Decimal:
    return value.quantize(PAISA, rounding=ROUND_CEILING)


def add_months(day: dt.date, months: int, anchor_day: int | None = None) -> dt.date:
    """The same day `months` later, clamped to the month end (an EMI on the 31st falls on the
    30th, or the 28th or 29th in February)."""
    index = day.year * 12 + (day.month - 1) + months
    year, month = divmod(index, 12)
    month += 1
    wanted = anchor_day if anchor_day is not None else day.day
    return dt.date(year, month, min(wanted, calendar.monthrange(year, month)[1]))


def emi_closed_form(principal: Decimal, annual_rate_pct: Decimal, months: int, up: bool) -> Decimal:
    """P r (1+r)^n / ((1+r)^n - 1) with r the monthly rate. Integer powers on `Decimal`."""
    if months <= 0:
        raise ValueError("The tenure must be at least one month")
    with localcontext() as ctx:
        ctx.prec = 40
        if annual_rate_pct == 0:
            raw = principal / months
        else:
            r = annual_rate_pct / (HUNDRED * 12)
            growth = (1 + r) ** months
            raw = principal * r * growth / (growth - 1)
        return paisa_up(raw) if up else paisa(raw)


@dataclass(frozen=True)
class ChargeRule:
    """A prepayment or foreclosure charge. Every field may be unknown (None)."""

    percent: Decimal | None = None
    tax_percent: Decimal | None = None
    free_amount_per_year: Decimal | None = None
    minimum_charge: Decimal | None = None
    applies_when: str | None = None

    @classmethod
    def from_json(cls, raw: dict[str, object] | None) -> ChargeRule:
        raw = raw or {}

        def dec(key: str) -> Decimal | None:
            value = raw.get(key)
            if value in (None, ""):
                return None
            try:
                return Decimal(str(value))
            except InvalidOperation as exc:
                raise ValueError(f"{key} isn't a number") from exc

        when = raw.get("applies_when")
        return cls(
            dec("percent"),
            dec("tax_percent"),
            dec("free_amount_per_year"),
            dec("minimum_charge"),
            str(when) if when else None,
        )

    def to_json(self) -> dict[str, str | None]:
        def text(value: Decimal | None) -> str | None:
            return None if value is None else str(value)

        return {
            "percent": text(self.percent),
            "tax_percent": text(self.tax_percent),
            "free_amount_per_year": text(self.free_amount_per_year),
            "minimum_charge": text(self.minimum_charge),
            "applies_when": self.applies_when,
        }

    @property
    def known(self) -> bool:
        return self.percent is not None

    def charge_on(
        self, amount: Decimal, already_paid_this_year: Decimal = Decimal(0)
    ) -> tuple[Decimal, Decimal]:
        """(charge, tax) on a prepayment of `amount`; (0, 0) when the rule is unknown or the
        amount falls inside the free allowance. Callers check `known` first to say Unknown."""
        if self.percent is None:
            return Decimal(0), Decimal(0)
        chargeable = amount
        if self.free_amount_per_year is not None:
            free_left = max(self.free_amount_per_year - already_paid_this_year, Decimal(0))
            chargeable = max(amount - free_left, Decimal(0))
        charge = paisa(chargeable * self.percent / HUNDRED) if chargeable > 0 else Decimal(0)
        if charge > 0 and self.minimum_charge is not None:
            charge = max(charge, self.minimum_charge)
        tax = paisa(charge * self.tax_percent / HUNDRED) if self.tax_percent else Decimal(0)
        return charge, tax
