"""One decimal context for all money arithmetic (research R5, constitution Money & Ledger Rules)."""

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import ROUND_HALF_UP, Context, Decimal, localcontext

MONEY_PRECISION = 28
MONEY_CONTEXT = Context(prec=MONEY_PRECISION, rounding=ROUND_HALF_UP)

# Minor-unit scale per currency. INR is held to the paisa.
CURRENCY_SCALE: dict[str, int] = {"INR": 2, "USD": 2, "EUR": 2, "GBP": 2, "AED": 2, "JPY": 0}
DEFAULT_SCALE = 2


def scale_for(currency: str) -> int:
    return CURRENCY_SCALE.get(currency, DEFAULT_SCALE)


@contextmanager
def money_context() -> Iterator[Context]:
    with localcontext(MONEY_CONTEXT) as ctx:
        yield ctx


def round_half_up(value: Decimal, places: int) -> Decimal:
    """Round at a named boundary, half-up, never banker's rounding."""
    quantum = Decimal(1).scaleb(-places)
    with money_context():
        return value.quantize(quantum, rounding=ROUND_HALF_UP)
