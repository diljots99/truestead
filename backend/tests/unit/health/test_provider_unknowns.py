"""When a provider answers Unknown, the component is unknown with that reason, never zero."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from pfm.health.application import compute as comp
from pfm.health.application import history
from pfm.health.application import ports as p
from pfm.health.domain.types import Key, Reason, Unknown
from tests.unit.health.fakes import default_settings, ports_for, query, scenario

NO = Unknown(Reason.PROVIDER_NOT_AVAILABLE)


class Out:
    """A port that answers Unknown for everything it is asked."""

    def monthly(self, q: p.Query, months: list[str]) -> Unknown:
        return NO

    def tiers(self, q: p.Query) -> Unknown:
        return NO

    def totals(self, q: p.Query) -> Unknown:
        return NO

    def emis(self, q: p.Query, months: list[str]) -> Unknown:
        return NO


def run(**changes: object) -> dict[Key, object]:
    base = ports_for(scenario())
    c = comp.compute(query(), default_settings(), replace(base, **changes))
    return {s.key: s for s in c.total.components}


def reason(s: object) -> Reason | None:
    return s.outcome.unknown  # type: ignore[attr-defined,no-any-return]


def test_cash_flow_unknown_reaches_savings_and_debt() -> None:
    s = run(cash_flow=Out())
    assert reason(s[Key.SAVINGS]) is Reason.PROVIDER_NOT_AVAILABLE
    assert reason(s[Key.DEBT]) is Reason.PROVIDER_NOT_AVAILABLE


def test_cash_flow_unknown_with_no_essential_marking_reaches_liquidity() -> None:
    base = ports_for(scenario(essential_avg=None))
    c = comp.compute(query(), default_settings(), replace(base, cash_flow=Out()))
    liq = next(s for s in c.total.components if s.key is Key.LIQUIDITY)
    assert liq.outcome.unknown is Reason.PROVIDER_NOT_AVAILABLE


def test_debt_provider_unknown_reaches_debt_and_liquidity() -> None:
    s = run(debt=Out())
    assert reason(s[Key.DEBT]) is Reason.PROVIDER_NOT_AVAILABLE
    assert reason(s[Key.LIQUIDITY]) is Reason.PROVIDER_NOT_AVAILABLE


def test_liquidity_and_asset_providers_unknown() -> None:
    s = run(liquidity=Out(), assets=Out())
    assert reason(s[Key.LIQUIDITY]) is Reason.PROVIDER_NOT_AVAILABLE
    assert reason(s[Key.INVESTMENTS]) is Reason.PROVIDER_NOT_AVAILABLE


@pytest.mark.parametrize(
    ("before", "after", "text"),
    [
        (None, Decimal(5), "Cash is now known"),
        (Decimal(5), None, "Cash is now unknown"),
        (Decimal(5), Decimal(9), "Cash rose by 4"),
        (Decimal(9), Decimal(5), "Cash fell by 4"),
    ],
)
def test_reason_sentences(before: Decimal | None, after: Decimal | None, text: str) -> None:
    assert history._reason("Cash", "count", before, after) == text
