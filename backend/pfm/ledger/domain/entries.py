"""Journal entry and line value objects and their validation rules (FR-001..004, FR-037).

Pure Python: no Django imports (import-linter contract).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from pfm.common.money import Money, TooManyDecimals


class Side(StrEnum):
    DEBIT = "D"
    CREDIT = "C"


class LedgerRuleError(ValueError):
    """A ledger rule was broken. `code` matches the API problem code."""

    code = "invalid_entry"

    def __init__(self, message: str, **details: object) -> None:
        super().__init__(message)
        self.details = details


class Unbalanced(LedgerRuleError):
    code = "unbalanced_entry"


class TooFewLines(LedgerRuleError):
    code = "too_few_lines"


class ZeroTotal(LedgerRuleError):
    code = "zero_total"


class NonPositiveAmount(LedgerRuleError):
    code = "non_positive_amount"


class CurrencyNotAccountCurrency(LedgerRuleError):
    code = "currency_mismatch"


class InvalidScale(LedgerRuleError):
    code = "too_many_decimals"


class FutureDatedEntry(LedgerRuleError):
    code = "future_dated"


class InvalidExchange(LedgerRuleError):
    code = "invalid_exchange"


@dataclass(frozen=True)
class Line:
    account_id: uuid.UUID
    side: Side
    amount: Money
    account_currency: str
    memo: str = ""
    counterparty_person_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    original_amount: Money | None = None
    exchange_rate: Decimal | None = None


def reversal_lines(lines: tuple[Line, ...]) -> tuple[Line, ...]:
    """Every original line with its side flipped (data-model.md Reversal template)."""
    flip = {Side.DEBIT: Side.CREDIT, Side.CREDIT: Side.DEBIT}
    return tuple(
        Line(
            account_id=line.account_id,
            side=flip[line.side],
            amount=line.amount,
            account_currency=line.account_currency,
            memo=line.memo,
            counterparty_person_id=line.counterparty_person_id,
            category_id=line.category_id,
            original_amount=line.original_amount,
            exchange_rate=line.exchange_rate,
        )
        for line in lines
    )


@dataclass(frozen=True)
class EntryDraft:
    entry_date: dt.date
    description: str
    kind: str
    lines: tuple[Line, ...] = field(default_factory=tuple)

    def totals_by_currency(self) -> dict[str, tuple[Decimal, Decimal]]:
        sums: dict[str, list[Decimal]] = defaultdict(lambda: [Decimal(0), Decimal(0)])
        for line in self.lines:
            idx = 0 if line.side is Side.DEBIT else 1
            sums[line.amount.currency][idx] += line.amount.amount
        return {cur: (d, c) for cur, (d, c) in sums.items()}

    def _validate_exchange(self) -> None:
        """A currency exchange: INR on one side, one other currency, the same rate on every leg.

        The rate is INR per one unit of the foreign currency, and the two legs must agree with it
        to within a paisa (FR-039).
        """
        currencies = {line.amount.currency for line in self.lines}
        if len(currencies) != 2 or "INR" not in currencies:
            raise InvalidExchange(
                "A currency exchange has legs in INR and in one other currency, for example "
                "INR and USD."
            )
        rates = {line.exchange_rate for line in self.lines}
        if None in rates or len(rates) != 1:
            raise InvalidExchange("Give the same exchange rate on every leg of the exchange.")
        rate = rates.pop()
        assert rate is not None
        if rate <= 0:
            raise InvalidExchange("The exchange rate must be above zero.")
        foreign = next(c for c in currencies if c != "INR")
        inr_total = sum(
            (
                ln.amount.amount
                for ln in self.lines
                if ln.amount.currency == "INR" and ln.side is Side.DEBIT
            ),
            Decimal(0),
        )
        foreign_total = sum(
            (
                ln.amount.amount
                for ln in self.lines
                if ln.amount.currency == foreign and ln.side is Side.DEBIT
            ),
            Decimal(0),
        )
        if abs(inr_total - foreign_total * rate) > Decimal("0.01"):
            raise InvalidExchange(
                f"₹{inr_total} does not match {foreign} {foreign_total} at {rate}. "
                "Check the amounts and the rate.",
                inr=str(inr_total),
                foreign=str(foreign_total),
                rate=str(rate),
            )

    def validate(self, today: dt.date | None = None) -> None:
        """Check every rule a posted entry must satisfy. Raises the first broken rule."""
        if len(self.lines) < 2:
            raise TooFewLines("An entry needs at least two lines.")
        for no, line in enumerate(self.lines, start=1):
            if not line.amount.is_positive():
                raise NonPositiveAmount(f"Line {no} must have an amount above zero.", line=no)
            try:
                line.amount.check_scale()
            except TooManyDecimals as exc:
                raise InvalidScale(str(exc), line=no) from exc
            if line.amount.currency != line.account_currency:
                raise CurrencyNotAccountCurrency(
                    f"Line {no} is in {line.amount.currency} but its account uses "
                    f"{line.account_currency}.",
                    line=no,
                )
        for currency, (debits, credits) in sorted(self.totals_by_currency().items()):
            if debits != credits:
                difference = Money(abs(debits - credits), currency)
                bigger = "Debits" if debits > credits else "Credits"
                raise Unbalanced(
                    f"This entry is off by {currency} {difference.as_string()}. {bigger} are "
                    f"{difference.as_string()} more; debits and credits must match.",
                    currency=currency,
                    difference=difference.as_string(),
                    debits=Money(debits, currency).as_string(),
                    credits=Money(credits, currency).as_string(),
                )
        if self.kind == "exchange":
            self._validate_exchange()
        if today is not None and self.entry_date > today:
            raise FutureDatedEntry(
                f"The entry is dated {self.entry_date.isoformat()}, after today "
                f"({today.isoformat()}). Record it as an expected entry instead.",
            )
