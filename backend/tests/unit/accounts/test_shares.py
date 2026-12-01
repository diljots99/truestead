"""T028: the share domain."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

import pytest

from pfm.accounts.domain.shares import (
    Share,
    ShareError,
    SharesNot100,
    ShareVersion,
    allocate_balance,
    held_by_others,
    my_pct,
    shares_on,
    validate_shares,
    with_default_responsibility,
)
from pfm.common.money import Money

OWNER, SPOUSE, MOTHER, OUTSIDER = (uuid.uuid4() for _ in range(4))
D = Decimal


def s(person: uuid.UUID, legal: str, resp: str | None = None) -> Share:
    return Share(person, D(legal), D(legal if resp is None else resp))


def test_both_sets_must_add_up_to_exactly_100_and_the_error_names_the_gap() -> None:
    validate_shares([s(OWNER, "50"), s(SPOUSE, "50")])
    validate_shares([s(OWNER, "33.333334"), s(SPOUSE, "33.333333"), s(MOTHER, "33.333333")])
    with pytest.raises(SharesNot100, match="missing 10%") as short:
        validate_shares([s(OWNER, "50"), s(SPOUSE, "40")])
    assert short.value.details == {"basis": "legal", "total": "90", "difference": "10"}
    with pytest.raises(SharesNot100, match="extra 20%") as over:
        validate_shares([s(OWNER, "60"), s(SPOUSE, "60")])
    assert over.value.details["difference"] == "-20"
    with pytest.raises(SharesNot100, match="Responsibility shares") as resp:
        validate_shares([s(MOTHER, "100", "70")])
    assert resp.value.details["basis"] == "responsibility"


def test_other_share_rules() -> None:
    with pytest.raises(ShareError, match="at least one holder"):
        validate_shares([])
    with pytest.raises(ShareError, match="only once"):
        validate_shares([s(OWNER, "50"), s(OWNER, "50")])
    with pytest.raises(ShareError, match="between 0% and 100%"):
        validate_shares([s(OWNER, "150"), s(SPOUSE, "-50")])
    with pytest.raises(ShareError, match="legally hold"):
        validate_shares([s(OWNER, "0", "100"), s(SPOUSE, "0", "0")])
    # a person can bear a cost without legally holding: parent's account, owner 100% responsible
    validate_shares([s(MOTHER, "100", "0"), s(OWNER, "0", "100")])


def test_responsibility_defaults_to_the_legal_share() -> None:
    shares = with_default_responsibility([(OWNER, D("50"), None), (SPOUSE, D("50"), D("100"))])
    assert [x.responsibility_pct for x in shares] == [D("50"), D("100")]


def test_shares_on_a_date_picks_the_latest_version_effective_by_then() -> None:
    v1 = ShareVersion(dt.date(2026, 4, 1), (s(OWNER, "100"),))
    v2 = ShareVersion(dt.date(2026, 7, 1), (s(OWNER, "50"), s(SPOUSE, "50")))
    assert shares_on([v2, v1], dt.date(2026, 3, 31)) is None
    assert shares_on([v2, v1], dt.date(2026, 4, 1)) is v1
    assert shares_on([v2, v1], dt.date(2026, 6, 30)) is v1
    assert shares_on([v2, v1], dt.date(2026, 7, 1)) is v2
    assert shares_on([], dt.date(2026, 7, 1)) is None


def test_allocation_adds_up_exactly_and_says_who_carries_the_extra_paisa() -> None:
    thirds = [s(OWNER, "33.333334"), s(SPOUSE, "33.333333"), s(MOTHER, "33.333333")]
    result = allocate_balance(Money("100.00"), thirds, "responsibility")
    assert sum((m.amount for m in result.amounts.values()), D(0)) == D("100.00")
    assert len(result.adjusted_people) == 1  # exactly one paisa to place
    assert sorted(m.amount for m in result.amounts.values()) == [D("33.33"), D("33.33"), D("33.34")]
    half = allocate_balance(Money("40000.00"), [s(OWNER, "50"), s(SPOUSE, "50")], "responsibility")
    assert half.amounts[OWNER].as_string() == "20000.00" and half.adjusted_people == ()


def test_negative_balances_split_with_the_sign_kept() -> None:
    result = allocate_balance(Money("-100.01"), [s(OWNER, "50"), s(SPOUSE, "50")], "legal")
    assert sum((m.amount for m in result.amounts.values()), D(0)) == D("-100.01")
    assert all(m.amount < 0 for m in result.amounts.values())


def test_the_two_bases_give_different_answers_for_a_parents_account() -> None:
    parents = [s(MOTHER, "100", "0"), s(OWNER, "0", "100")]
    mine_resp = allocate_balance(Money("5000.00"), parents, "responsibility").amounts[OWNER]
    mine_legal = allocate_balance(Money("5000.00"), parents, "legal").amounts[OWNER]
    assert mine_resp.as_string() == "5000.00" and mine_legal.as_string() == "0.00"
    assert my_pct(parents, OWNER, "responsibility") == D("100") and my_pct(
        parents, OWNER, "legal"
    ) == D("0")
    with pytest.raises(ShareError, match="responsibility or legal"):
        allocate_balance(Money("1.00"), parents, "ownership")


def test_held_by_others_when_the_viewer_has_no_legal_share() -> None:
    parents = [s(MOTHER, "100", "0"), s(OWNER, "0", "100")]
    assert held_by_others(parents, OWNER) is True
    assert held_by_others([s(OWNER, "50"), s(SPOUSE, "50")], OWNER) is False
    assert held_by_others(parents, None) is True


def test_a_person_outside_the_household_is_excluded_from_my_figures() -> None:
    """An outsider can bear part of an account; that part is never in the owner's amount."""
    shares = [s(OWNER, "100", "60"), s(OUTSIDER, "0", "40")]
    result = allocate_balance(Money("1000.00"), shares, "responsibility")
    assert result.amounts[OWNER].as_string() == "600.00"  # only the owner's own share
    assert result.amounts[OUTSIDER].as_string() == "400.00"
    assert my_pct(shares, OWNER, "responsibility") == D("60")
