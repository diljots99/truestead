"""Spec 024 domain rules: roles, kinds, balances and portions (invented values only)."""

from __future__ import annotations

from decimal import Decimal

from pfm.accounts.domain import upi_ids as upi
from pfm.categorisation.domain import counterparties as c


def test_upi_ids_are_trimmed_lower_case_and_checked() -> None:
    assert upi.normalise("  Sample.User@OkBank ") == "sample.user@okbank"
    assert upi.normalise(None) == ""  # type: ignore[arg-type]
    assert upi.is_valid(" Sample.User@OkBank ")
    assert not upi.is_valid("no-at-sign")
    assert not upi.is_valid("@bank")
    assert upi.in_text("UPI/DR/1/NAME/BANK/Abc.D@okaxis/x and qq@ybl") == ["abc.d@okaxis", "qq@ybl"]
    assert upi.in_text("") == []


def test_roles_are_tidied_and_limited() -> None:
    assert c.normalise_roles([" Family ", "family", "House  Help", ""]) == ["family", "house help"]
    assert c.roles_problem(["a"] * 13)
    assert c.roles_problem(["x" * 41])
    assert c.roles_problem(["family"]) is None
    assert c.has_balance_role(["friend", "lender"]) and not c.has_balance_role(["friend"])


def test_balance_kinds_have_signs_and_others_none() -> None:
    d = Decimal("100")
    assert c.balance_delta("lent", d) == 100
    assert c.balance_delta("repaid_by_me", d) == 100
    assert c.balance_delta("repaid_to_me", d) == -100
    assert c.balance_delta("borrowed", d) == -100
    assert c.balance_delta("gift", d) == 0


def test_running_balance_is_dated_and_skips_non_balance_rows() -> None:
    rows = [
        c.BalanceRow("b", "2026-02-01", "repaid_to_me", Decimal("30")),
        c.BalanceRow("a", "2026-01-01", "lent", Decimal("100")),
        c.BalanceRow("c", "2026-03-01", "gift", Decimal("5")),
    ]
    assert [(r.key, t) for r, t in c.running_balance(rows)] == [
        ("a", Decimal("100")),
        ("b", Decimal("70")),
    ]
    assert c.running_balance([]) == []


def test_portions_must_fit_the_entry() -> None:
    d = Decimal
    assert c.portions_fit(d("100"), [d("60"), d("40")])
    assert not c.portions_fit(d("100"), [d("60"), d("50")])
    assert c.portions_fit(d("100"), [None])
    assert not c.portions_fit(d("100"), [None, d("10")])
    assert not c.portions_fit(d("100"), [None, None])
