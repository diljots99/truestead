"""T014: entry validation rules (FR-001..004, FR-037)."""

import datetime as dt
import uuid

import pytest

from pfm.common.money import Money
from pfm.ledger.domain import entries as e
from pfm.ledger.domain.entries import EntryDraft, Line, Side

A, B = uuid.uuid4(), uuid.uuid4()
TODAY = dt.date(2026, 11, 30)


def line(
    side: Side,
    amount: str,
    currency: str = "INR",
    account_currency: str = "INR",
    account: uuid.UUID = A,
) -> Line:
    return Line(
        account_id=account,
        side=side,
        amount=Money(amount, currency),
        account_currency=account_currency,
    )


def draft(*lines: Line, date: dt.date = TODAY) -> EntryDraft:
    return EntryDraft(entry_date=date, description="Groceries", kind="expense", lines=lines)


def test_balanced_entry_passes() -> None:
    draft(line(Side.DEBIT, "450.00"), line(Side.CREDIT, "450.00", account=B)).validate(TODAY)


def test_needs_two_lines() -> None:
    with pytest.raises(e.TooFewLines):
        draft(line(Side.DEBIT, "450")).validate()


def test_unbalanced_names_the_difference() -> None:
    with pytest.raises(e.Unbalanced) as info:
        draft(line(Side.DEBIT, "1000.00"), line(Side.CREDIT, "900.00")).validate()
    assert "100.00" in str(info.value)
    assert info.value.details["difference"] == "100.00"
    assert info.value.code == "unbalanced_entry"


def test_unbalanced_credits_bigger_is_explained() -> None:
    with pytest.raises(e.Unbalanced, match=r"Credits are 50\.00 more"):
        draft(line(Side.DEBIT, "100"), line(Side.CREDIT, "150")).validate()


def test_balance_is_checked_per_currency() -> None:
    lines = (
        line(Side.DEBIT, "100", "USD", "USD"),
        line(Side.CREDIT, "100", "INR"),
    )
    with pytest.raises(e.Unbalanced):
        draft(*lines).validate()


def test_zero_or_negative_amounts_refused() -> None:
    with pytest.raises(e.NonPositiveAmount):
        draft(line(Side.DEBIT, "0"), line(Side.CREDIT, "0")).validate()
    with pytest.raises(e.NonPositiveAmount):
        draft(line(Side.DEBIT, "-5"), line(Side.CREDIT, "-5")).validate()


def test_inr_more_than_two_decimals_refused() -> None:
    with pytest.raises(e.InvalidScale):
        draft(line(Side.DEBIT, "1.001"), line(Side.CREDIT, "1.001")).validate()


def test_line_currency_must_match_account_currency() -> None:
    with pytest.raises(e.CurrencyNotAccountCurrency):
        draft(line(Side.DEBIT, "1", "USD", "INR"), line(Side.CREDIT, "1", "USD", "INR")).validate()


def test_future_dated_refused_against_household_today() -> None:
    future = draft(line(Side.DEBIT, "1"), line(Side.CREDIT, "1"), date=TODAY + dt.timedelta(days=1))
    with pytest.raises(e.FutureDatedEntry):
        future.validate(TODAY)
    future.validate()  # without a "today", the date rule is not applied (drafts)


def test_totals_by_currency() -> None:
    d = draft(line(Side.DEBIT, "10"), line(Side.CREDIT, "4"), line(Side.CREDIT, "6"))
    assert {k: (str(v[0]), str(v[1])) for k, v in d.totals_by_currency().items()} == {
        "INR": ("10", "10")
    }
