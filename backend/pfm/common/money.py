"""Exact money: a Decimal amount plus an ISO 4217 currency. Floats are refused (research R5)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from pfm.common.decimal_context import money_context, round_half_up, scale_for

CURRENCY_SYMBOLS = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}


class MoneyError(ValueError):
    """Base class for money validation errors."""


class CurrencyMismatch(MoneyError):
    pass


class TooManyDecimals(MoneyError):
    pass


def _to_decimal(value: object) -> Decimal:
    if isinstance(value, (bool, float)):
        raise TypeError("Money cannot be built from a float or bool; use str, int or Decimal")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, int):
        result = Decimal(value)
    elif isinstance(value, str):
        try:
            result = Decimal(value.replace(",", "").strip())
        except InvalidOperation as exc:
            raise MoneyError(f"Not a number: {value!r}") from exc
    else:
        raise TypeError(f"Money cannot be built from {type(value).__name__}")
    if not result.is_finite():
        raise MoneyError("Money must be a finite number")
    return result


@dataclass(frozen=True, slots=True)
class Money:
    amount: Decimal
    currency: str

    def __init__(self, amount: object, currency: str = "INR") -> None:
        if not (isinstance(currency, str) and len(currency) == 3 and currency.isupper()):
            raise MoneyError(f"Invalid currency code {currency!r}")
        object.__setattr__(self, "amount", _to_decimal(amount))
        object.__setattr__(self, "currency", currency)

    # ---------------------------------------------------------------- validation
    def check_scale(self) -> Money:
        """Refuse more decimals than the currency allows (spec edge case: never silently round)."""
        exponent = self.amount.normalize().as_tuple().exponent
        assert isinstance(exponent, int)  # finite by construction
        if -exponent > scale_for(self.currency):
            raise TooManyDecimals(
                f"{self.currency} amounts allow at most {scale_for(self.currency)} decimals"
            )
        return self

    # ---------------------------------------------------------------- arithmetic
    def _same(self, other: Money) -> None:
        if not isinstance(other, Money):
            raise TypeError("Money can only be combined with Money")
        if other.currency != self.currency:
            raise CurrencyMismatch(f"Cannot combine {self.currency} with {other.currency}")

    def __add__(self, other: Money) -> Money:
        self._same(other)
        with money_context():
            return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: Money) -> Money:
        self._same(other)
        with money_context():
            return Money(self.amount - other.amount, self.currency)

    def __neg__(self) -> Money:
        return Money(-self.amount, self.currency)

    def __lt__(self, other: Money) -> bool:
        self._same(other)
        return self.amount < other.amount

    def is_zero(self) -> bool:
        return self.amount == 0

    def is_positive(self) -> bool:
        return self.amount > 0

    def rounded(self) -> Money:
        return Money(round_half_up(self.amount, scale_for(self.currency)), self.currency)

    def as_string(self) -> str:
        """Decimal string at the currency's scale, as the API serialises it."""
        return str(round_half_up(self.amount, scale_for(self.currency)))

    def display(self) -> str:
        """Plain-language form for summaries: "₹1,23,450.00", Indian grouping, true minus sign."""
        text = self.as_string()
        negative = text.startswith("-")
        whole, _, fraction = text.lstrip("-").partition(".")
        if len(whole) > 3:
            head, tail = whole[:-3], whole[-3:]
            groups: list[str] = []
            while len(head) > 2:
                groups.insert(0, head[-2:])
                head = head[:-2]
            whole = ",".join([head, *groups, tail]) if head else ",".join([*groups, tail])
        symbol = CURRENCY_SYMBOLS.get(self.currency, f"{self.currency} ")
        sign = "−" if negative else ""  # noqa: RUF001 (true minus sign, U+2212)
        return f"{sign}{symbol}{whole}{'.' + fraction if fraction else ''}"

    @classmethod
    def zero(cls, currency: str = "INR") -> Money:
        return cls(0, currency)
