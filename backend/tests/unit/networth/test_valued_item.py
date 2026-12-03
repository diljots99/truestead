"""ValuedItem invariants (data-model.md ValuedItem)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

import pytest

from pfm.common.networth_contract import (
    FactStatus,
    ItemError,
    Kind,
    ShareAmount,
    Side,
    SourceRef,
    UnknownReason,
    ValuedItem,
)

P1, P2 = uuid.uuid4(), uuid.uuid4()
REF = SourceRef("t", "k", "1")


def item(**kw: object) -> ValuedItem:
    base: dict[str, object] = {
        "item_id": uuid.uuid4(),
        "source": REF,
        "side": Side.ASSET,
        "kind": Kind.BANK_ACCOUNT,
        "label": "Savings",
        "value_inr": Decimal("100.00"),
    }
    base.update(kw)
    return ValuedItem(**base)  # type: ignore[arg-type]


def test_known_item_is_valid() -> None:
    assert not item().is_unknown


def test_value_and_reason_go_together() -> None:
    with pytest.raises(ItemError):
        item(value_inr=None)
    with pytest.raises(ItemError):
        item(unknown_reason=UnknownReason.NO_VALUATION)
    unknown = item(
        value_inr=None, unknown_reason=UnknownReason.NO_VALUATION, fact_status=FactStatus.UNKNOWN
    )
    assert unknown.is_unknown and unknown.amount_for("legal", None) is None


def test_unknown_status_needs_no_value() -> None:
    with pytest.raises(ItemError):
        item(fact_status=FactStatus.UNKNOWN)


def test_kind_must_match_side() -> None:
    with pytest.raises(ItemError):
        item(side=Side.LIABILITY)
    with pytest.raises(ItemError):
        item(kind=Kind.HOME_LOAN)


def test_liability_value_is_positive() -> None:
    with pytest.raises(ItemError):
        item(side=Side.LIABILITY, kind=Kind.HOME_LOAN, value_inr=Decimal("-1"))
    item(side=Side.LIABILITY, kind=Kind.HOME_LOAN, value_inr=Decimal("1"))


def test_cost_only_on_investments() -> None:
    with pytest.raises(ItemError):
        item(cost_inr=Decimal(1))
    item(kind=Kind.MUTUAL_FUND, cost_inr=Decimal(1))


def test_shares_sum_to_value_on_both_bases() -> None:
    ok = (
        ShareAmount(P1, Decimal("60"), Decimal("40")),
        ShareAmount(P2, Decimal("40"), Decimal("60")),
    )
    item(shares=ok)
    with pytest.raises(ItemError):
        item(shares=(ShareAmount(P1, Decimal("99"), Decimal("100")),))
    with pytest.raises(ItemError):
        item(shares=(ShareAmount(P1, Decimal("100"), Decimal("99")),))


def test_foreign_value_needs_rate_and_date() -> None:
    with pytest.raises(ItemError):
        item(native_value=Decimal(1), native_currency="USD")
    item(
        native_value=Decimal(1),
        native_currency="USD",
        fx_rate=Decimal("83.5"),
        fx_rate_date=dt.date(2026, 1, 1),
    )
    item(native_value=Decimal(1), native_currency="INR")


def test_amount_for_scope() -> None:
    it = item(
        shares=(
            ShareAmount(P1, Decimal("60"), Decimal("40")),
            ShareAmount(P2, Decimal("40"), Decimal("60")),
        )
    )
    assert it.amount_for("legal", None) == Decimal("100.00")
    assert it.amount_for("legal", P1) == Decimal("60")
    assert it.amount_for("responsibility", P1) == Decimal("40")
    assert it.amount_for("legal", uuid.uuid4()) == Decimal(0)
    assert it.involves(P1) and it.involves(None) and not it.involves(uuid.uuid4())
    assert item().involves(P1)  # no shares recorded
