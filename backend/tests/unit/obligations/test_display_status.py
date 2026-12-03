# ruff: noqa: B008
"""T017: computed display status."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal as Dec

import pytest

from pfm.obligations.domain.display_status import display_status

D = dt.date
TODAY = D(2026, 11, 30)


def status(state="expected", amount=Dec("100"), matched=Dec(0), covered=False, due=D(2026, 12, 5)):
    return display_status(state, amount, matched, covered, due, TODAY)


@pytest.mark.parametrize("state", ["waived", "cancelled", "skipped"])
def test_terminal_states_win_over_matches(state) -> None:
    assert status(state=state, matched=Dec(100)).status == state


def test_covered_is_paid_in_advance() -> None:
    assert status(covered=True).status == "paid_in_advance"


def test_paid_partly_paid_and_unknown_amount() -> None:
    assert status(matched=Dec(100)).status == "paid"
    assert status(matched=Dec(150)).status == "paid"
    part = status(matched=Dec(40))
    assert (part.status, part.remainder) == ("partly_paid", Dec(60))
    assert status(amount=None, matched=Dec(5)).status == "paid"


def test_overdue_received_and_expected() -> None:
    late = status(due=D(2026, 11, 25))
    assert (late.status, late.days_overdue) == ("overdue", 5)
    assert status(state="received").status == "received"
    assert status().status == "expected"
    assert status(due=TODAY).status == "expected"  # due today is not overdue
    assert status(due=D(2026, 11, 29), matched=Dec(100)).status == "paid"  # paid beats overdue
