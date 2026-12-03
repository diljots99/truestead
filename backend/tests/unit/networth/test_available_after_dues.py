"""T043: available after dues."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.common.networth_contract import Due, Kind
from pfm.networth.domain.liquidity import liquidity
from tests.fakes.networth import OWNER, SPOUSE, item

D = dt.date
TODAY = D(2026, 11, 30)


def test_known_dues_subtract_and_unknown_dues_are_named() -> None:
    held = [
        item(Kind.BANK_ACCOUNT, "100000"),
        item(Kind.FIXED_DEPOSIT, "50000"),
        item(Kind.EPF, "70000"),
        item(Kind.MUTUAL_FUND, "9"),
    ]
    dues = [
        Due("a", "EMI", D(2026, 12, 5), Decimal("12000")),
        Due("b", "Card", D(2026, 12, 10), Decimal("8000"), billed_card=True),
        Due("c", "Rent", D(2026, 12, 1), None),
        Due("far", "Insurance", D(2027, 1, 15), Decimal("999")),
        Due("past", "Old", D(2026, 11, 1), Decimal("999")),
    ]
    got = liquidity(held, dues, TODAY, "responsibility", None)
    assert got.immediately_available.amount == Decimal("100000")
    assert got.accessible_with_notice.amount == Decimal("50000")
    assert got.locked.amount == Decimal("70000")
    assert got.dues_total == Decimal("20000")
    assert [d.id for d in got.dues_unknown] == ["c"]
    assert [d.id for d in got.dues] == ["c", "a", "b"]
    assert got.available_after_dues == Decimal("80000")


def test_unknown_items_counted_not_added_and_unbilled_is_a_note() -> None:
    held = [
        item(Kind.BANK_ACCOUNT, None),
        item(Kind.BANK_ACCOUNT, "10"),
        item(Kind.CARD_UNBILLED, "300"),
        item(Kind.CARD_UNBILLED, None),
    ]
    got = liquidity(held, [], TODAY, "responsibility", None)
    assert got.immediately_available.amount == 10 and got.immediately_available.unknown_count == 1
    assert got.unbilled_card_note == Decimal("300")
    assert liquidity([], [], TODAY, "legal", None).unbilled_card_note is None


def test_someone_elses_account_counts_by_responsibility_share() -> None:
    mine = item(Kind.BANK_ACCOUNT, "1000", shares={SPOUSE: ("1000", "300"), OWNER: ("0", "700")})
    got_owner = liquidity([mine], [], TODAY, "responsibility", OWNER)
    got_legal = liquidity([mine], [], TODAY, "legal", OWNER)
    assert (
        got_owner.immediately_available.amount == 700
        and got_legal.immediately_available.amount == 0
    )
    nobody = liquidity([mine], [], TODAY, "legal", __import__("uuid").uuid4())
    assert nobody.immediately_available.item_count == 0
