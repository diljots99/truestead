"""The reconciliation-check framework (T022, research R4-R6).

A check compares two independently derived figures. A failure is shown on the report and never
blocks generation. Later stories register their checks by name.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

from pfm.reporting.domain.model import Check

TOLERANCE = Decimal("0.005")  # half a paisa: figures are compared at paise


def compare(name: str, expected: Decimal | None, actual: Decimal | None) -> Check:
    """Equal at paise is ok; an unknown side can't be proved, so it fails visibly."""
    if expected is None or actual is None:
        return Check(name, expected, actual, ok=False)
    return Check(name, expected, actual, ok=abs(actual - expected) < TOLERANCE)


CheckFn = Callable[..., Check]
_REGISTRY: dict[str, CheckFn] = {}


def register(name: str) -> Callable[[CheckFn], CheckFn]:
    def wrap(fn: CheckFn) -> CheckFn:
        if name in _REGISTRY:
            raise ValueError(f"Check {name} is already registered")
        _REGISTRY[name] = fn
        return fn

    return wrap


def registered() -> list[str]:
    return sorted(_REGISTRY)


def run(name: str, *args: object, **kwargs: object) -> Check:
    return _REGISTRY[name](*args, **kwargs)


def run_all(specs: list[tuple[str, tuple[object, ...]]]) -> list[Check]:
    return [run(name, *args) for name, args in specs]


@register("net_worth_equation")
def net_worth_equation(
    assets: Decimal | None, liabilities: Decimal | None, net: Decimal | None
) -> Check:
    expected = None if assets is None or liabilities is None else assets - liabilities
    return compare("net_worth_equation", expected, net)


@register("net_worth_movement")
def net_worth_movement(parts_total: Decimal | None, closing: Decimal | None) -> Check:
    return compare("net_worth_movement", parts_total, closing)


@register("cash_flow_ties")
def cash_flow_ties(sections_total: Decimal, change_in_cash: Decimal) -> Check:
    return compare("cash_flow_ties", change_in_cash, sections_total)


@register("trial_balance_nets")
def trial_balance_nets(debits: Decimal, credits: Decimal) -> Check:
    return compare("trial_balance_nets", debits, credits)


@register("schedule_ties")
def schedule_ties(
    name: str, schedule_total: Decimal | None, statement_line: Decimal | None
) -> Check:
    return compare(f"schedule_ties:{name}", statement_line, schedule_total)


@register("monthly_sums")
def monthly_sums(monthly_total: Decimal, period_total: Decimal) -> Check:
    return compare("monthly_sums", period_total, monthly_total)


@register("locked_regeneration")
def locked_regeneration(saved_hash: str, new_hash: str) -> Check:
    # Hashes are compared as 0 / 1 so the check keeps the same shape as the others.
    return compare("locked_regeneration", Decimal(0), Decimal(0 if saved_hash == new_hash else 1))
