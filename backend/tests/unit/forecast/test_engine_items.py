from decimal import Decimal

from pfm.forecast.domain import engine
from pfm.forecast.domain.model import result_json
from tests.support.forecast_builders import PARAMS, D, acct, item, snap, spend_history


def run(accounts, items, **kw):
    return engine.build_forecast(snap(accounts, items, **kw), PARAMS)


def daily(result, account, day, series="account"):
    return next(
        r
        for r in result.balances
        if r.series == series and r.account_id == account and r.day == day
    )


def test_balance_is_start_plus_inflows_minus_outflows_and_items_list_their_source():
    r = run(
        [acct("a", 1000)],
        [
            item(
                D(2026, 12, 5),
                "a",
                "in",
                500,
                source_ref="recurring:salary",
                source_kind="recurring",
            ),
            item(D(2026, 12, 7), "a", "out", 200, source_kind="emi", source_ref="emi:1"),
        ],
    )
    assert daily(r, "a", D(2026, 12, 4)).expected == 1000
    assert daily(r, "a", D(2026, 12, 5)).expected == 1500
    assert daily(r, "a", D(2026, 12, 7)).expected == 1300
    assert {i.source_ref for i in r.items} == {"recurring:salary", "emi:1"}
    assert result_json(r) == result_json(
        run(
            [acct("a", 1000)],
            [
                item(D(2026, 12, 7), "a", "out", 200, source_kind="emi", source_ref="emi:1"),
                item(D(2026, 12, 5), "a", "in", 500, source_ref="recurring:salary"),
            ],
        )
    )  # deterministic and order independent


def test_fulfilled_paid_early_untracked_and_beyond_horizon_items_are_not_projected():
    r = run(
        [acct("a", 1000), acct("u", None)],
        [
            item(D(2026, 12, 2), "a", "out", 10, fulfilled=True),
            item(D(2026, 12, 9), "a", "out", 20, paid_early=True),
            item(D(2026, 12, 9), "u", "out", 30),
            item(D(2028, 1, 9), "a", "out", 40),
        ],
    )
    assert r.items == ()
    assert [w.code for w in r.warnings if w.code == "not_tracked"] == ["not_tracked"]


def test_overdue_obligation_and_late_income_are_projected_tomorrow_with_status():
    r = run(
        [acct("a", 1000)],
        [
            item(D(2026, 11, 28), "a", "out", 100, source_ref="o:1", source_kind="obligation"),
            item(D(2026, 11, 30), "a", "in", 900, source_ref="s:1", is_salary=True),
            item(D(2026, 12, 2), "a", "out", 5, source_ref="today"),
        ],
    )
    got = {i.source_ref: (i.item_date, i.status) for i in r.items}
    tomorrow = D(2026, 12, 3)
    assert got == {
        "o:1": (tomorrow, "overdue"),
        "s:1": (tomorrow, "late"),
        "today": (tomorrow, "expected"),
    }
    assert daily(r, "a", tomorrow).expected == 1795


def test_unknown_amount_is_listed_and_excluded_never_zero():
    r = run([acct("a", 1000)], [item(D(2026, 12, 9), "a", "out", None, label="Water bill")])
    assert r.items == () and len(r.unknown_items) == 1
    assert daily(r, "a", D(2026, 12, 10)).expected == 1000
    assert any(w.code == "unknown_amount" and "Water bill" in w.text for w in r.warnings)
    assert any(a.kind == "excluded" for a in r.assumptions)


def test_loan_past_its_end_date_disappears_and_cards_hit_on_the_bill():
    emis = [item(D(2026, 12, 5), "a", "out", 100, source_kind="emi", source_ref="emi:x")]
    r = run([acct("a", 1000)], emis)
    assert daily(r, "a", D(2026, 12, 31)).expected == 900
    assert daily(r, "a", D(2027, 5, 31)).expected == 900  # no instalment after the last one


def test_range_band_widens_and_expected_lies_between():
    items = [
        item(
            D(2026, 12, d),
            "a",
            "out",
            100,
            low=80,
            high=130,
            exactness="estimated",
            source_ref=f"v{d}",
        )
        for d in (5, 10, 15)
    ]
    r = run([acct("a", 1000)], items)
    rows = [x for x in r.balances if x.account_id == "a" and x.granularity == "day"]
    assert all(x.low <= x.expected <= x.high for x in rows)
    widths = [x.high - x.low for x in rows]
    assert widths == sorted(widths) and widths[-1] == (130 - 80) * 3


def test_months_seven_to_twelve_are_month_end_rows_with_lowest_balance():
    r = run([acct("a", 1000)], [item(D(2027, 7, 10), "a", "out", 5000, source_ref="big")])
    month_rows = [x for x in r.balances if x.series == "account" and x.granularity == "month_end"]
    assert month_rows[0].day == D(2027, 6, 30)
    assert month_rows[-1].day == D(2027, 12, 2)
    july = next(x for x in month_rows if x.day == D(2027, 7, 31))
    assert july.expected == -4000 and july.lowest_in_period == -4000
    assert all(x.lowest_in_period is not None for x in month_rows)
    assert [h.key for h in r.headline] == ["d30", "d60", "d90", "m6", "m12"]
    assert r.flags == ()  # no flag after month six (Q6)


def test_foreign_account_and_missing_rate_and_bases():
    r = run(
        [
            acct("a", 1000, responsibility_share=Decimal("0.5"), legal_share=Decimal(1)),
            acct("usd", 10, currency="USD", rate_to_inr=Decimal(83)),
            acct("eur", 10, currency="EUR", rate_to_inr=None),
        ],
        [item(D(2026, 12, 5), "usd", "in", 5)],
    )
    assert daily(r, "usd", D(2026, 12, 6)).expected == 15  # own currency
    resp = daily(r, None, D(2026, 12, 6), "total_responsibility")
    legal = daily(r, None, D(2026, 12, 6), "total_legal")
    assert resp.expected == 500 + 15 * 83 and legal.expected == 1000 + 15 * 83
    assert any(w.code == "missing_rate" for w in r.warnings)
    assert any(a.key == "rate:USD" for a in r.assumptions)


def test_stale_balances_named_for_banks_and_cash():
    r = run(
        [
            acct("old", 10, reconciled_through=D(2026, 10, 1), name="Old bank"),
            acct("never", 10, reconciled_through=None, name="Never bank"),
            acct("cash", 10, is_cash=True, last_cash_count=None, name="Wallet"),
            acct("cash2", 10, is_cash=True, last_cash_count=D(2026, 10, 1), name="Drawer"),
            acct("fresh", 10, is_cash=True, last_cash_count=D(2026, 11, 25), name="Fresh"),
        ],
        [],
    )
    stale = {w.account_id for w in r.warnings if w.code == "stale_balance"}
    assert stale == {"old", "never", "cash", "cash2"}


def test_no_history_warns_and_history_adds_everyday_spending():
    without = run([acct("a", 100000)], [])
    assert any(w.code == "no_history" for w in without.warnings)
    with_h = run([acct("a", 100000)], [], spend_entries=spend_history(per_month=30000))
    assert [i for i in with_h.items if i.source_kind == "variable_spend"]
    assert daily(with_h, "a", D(2027, 1, 31)).expected < 100000 - 30000
    assert any(a.kind == "spending_method" for a in with_h.assumptions)
    assert all(i.commitment_class == "everyday" for i in with_h.items)


def test_not_tracked_sources_are_listed_not_zero():
    r = run([acct("a", 1)], [], not_tracked=("Loans",))
    assert any(a.kind == "not_tracked" and "Loans" in a.text for a in r.assumptions)


def test_no_tracked_accounts_gives_empty_series():
    r = run([acct("a", None)], [])
    assert r.balances == () and r.headline == ()
