"""Acceptance on hand-computed inputs (SC-002, SC-004): shortfalls, disposable income, position."""

from __future__ import annotations

from decimal import Decimal

from pfm.forecast.domain import engine
from tests.support.forecast_builders import AS_OF, PARAMS, D, acct, item, snap, spend_history


def build(accounts: list, items: list, **kw: object):  # type: ignore[no-untyped-def,type-arg]
    return engine.build_forecast(snap(accounts, items, **kw), PARAMS)


def test_every_planted_shortfall_is_flagged_and_nothing_else() -> None:
    accounts = [acct("a", 30000), acct("b", 52000), acct("c", 500000)]
    items = [
        # a: an EMI the balance cannot meet (the bounced-instalment case)
        item(D(2026, 12, 3), "a", "out", 41000, source_kind="emi", source_ref="emi:home"),
        # b: ends above zero but under its own 50,000 minimum
        item(D(2026, 12, 9), "b", "out", 6000, source_kind="obligation", source_ref="bill:fee"),
        # c: large but affordable
        item(D(2026, 12, 15), "c", "out", 90000, source_kind="obligation", source_ref="bill:tax"),
    ]
    minimums = {"b": ((D(2026, 1, 1), Decimal(50000)),)}
    accounts[1] = acct("b", 52000, minimums=minimums["b"])
    result = build(accounts, items)
    flagged = {(f.account_id, f.kind) for f in result.flags}
    assert flagged == {("a", "negative"), ("b", "below_minimum")}
    by_account = {f.account_id: f for f in result.flags}
    assert by_account["a"].cause_source_ref == "emi:home"
    assert by_account["a"].shortfall == Decimal("11000.00")
    assert by_account["a"].first_breach_date == D(2026, 12, 3)
    assert by_account["a"].suggestion is not None
    # Completeness: any day an account is below its threshold belongs to a flagged account.
    for row in result.balances:
        if row.series == "account" and row.granularity == "day" and row.low < 0:
            assert row.account_id in {f.account_id for f in result.flags}


def test_disposable_income_matches_the_worked_example() -> None:
    items = [
        item(D(2026, 12, 28), "a", "in", 180000, source_ref="salary", is_salary=True),
        item(
            D(2026, 12, 5), "a", "out", 40000, source_kind="obligation", source_ref="rent",
            commitment_class="committed",
        ),
        item(
            D(2026, 12, 6), "a", "out", 25500, source_kind="emi", source_ref="emi",
            commitment_class="committed",
        ),
        item(
            D(2026, 12, 20), "a", "out", 10000, source_kind="sip", source_ref="sip",
            commitment_class="investing",
        ),
    ]  # fmt: skip
    result = build([acct("a", 200000)], items)
    month = next(d for d in result.disposable if d.month == "2026-12" and d.view == "actual_month")
    assert month.income == Decimal("180000.00")
    assert month.committed == Decimal("65500.00")
    assert month.disposable == Decimal("114500.00")
    assert [line.label for line in month.investing] == ["sip"]
    assert {line.source_ref for line in month.committed_items} == {"rent", "emi"}


def test_position_and_year_end_from_stated_inputs() -> None:
    items = [
        item(D(2026, 12, 28), "a", "in", 100000, source_ref="salary", is_salary=True),
        item(D(2027, 1, 28), "a", "in", 100000, source_ref="salary", is_salary=True),
        item(D(2026, 12, 5), "a", "out", 60000, source_kind="obligation", source_ref="rent"),
        item(D(2027, 1, 5), "a", "out", 60000, source_kind="obligation", source_ref="rent"),
    ]
    result = build(
        [acct("a", 100000)],
        items,
        net_worth=Decimal(1000000),
        actual_savings_ytd=Decimal(250000),
    )
    assert result.year_end is not None and result.position is not None
    assert result.year_end.fy_end == D(2027, 3, 31)
    assert result.year_end.actual == Decimal(250000)
    assert result.year_end.total == result.year_end.actual + result.year_end.projected
    assert result.position.horizon.year == 2027
    # Net worth moves by the projected savings, so it sits above today's with positive saving.
    assert result.position.net_worth is not None and result.position.net_worth > 1000000
    assert (
        result.position.net_worth_low <= result.position.net_worth <= result.position.net_worth_high
    )  # type: ignore[operator]


def test_a_forecast_of_the_same_inputs_is_identical() -> None:
    accounts = [acct("a", 90000)]
    spend = spend_history("a")
    first = build(accounts, [], spend_entries=spend)
    second = build(accounts, [], spend_entries=spend)
    assert first == second and first.as_of == AS_OF
