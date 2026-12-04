"""Re-allocation after a back-dated purchase, and the locked-period block (T067)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.common.problems import Problem
from pfm.investments.application import errors, reallocation

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


def backdated(make_holding, buy, sell):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "100")
    sell(holding, D(2024, 3, 1), "5", "150")
    buy(holding, D(2023, 6, 1), "10", "50")  # an older lot FIFO would now take first
    return holding


def test_a_backdated_purchase_proposes_new_gains_and_applying_settles_them(
    audit, make_holding, buy, sell
):
    holding = backdated(make_holding, buy, sell)
    (change,) = reallocation.proposal(holding)
    assert change.new_cost != change.old_cost
    assert change.old_gain != change.new_gain
    assert reallocation.apply(audit, holding) is not None
    assert reallocation.proposal(holding) == []


def test_a_locked_month_blocks_it_and_changes_nothing(
    audit, make_holding, buy, sell, monkeypatch: pytest.MonkeyPatch
):
    holding = backdated(make_holding, buy, sell)

    def locked(*args: Any, **kw: Any) -> None:
        err = Problem("locked")
        err.code = "period_locked"
        raise err

    monkeypatch.setattr(reallocation.ledger, "post_event", locked)
    with pytest.raises(errors.PeriodBlocked):
        reallocation.apply(audit, holding)
    assert reallocation.proposal(holding)  # still waiting, nothing superseded
