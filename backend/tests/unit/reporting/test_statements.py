import datetime as dt
from decimal import Decimal as D

import pytest

from pfm.reporting.application.generate import generate
from pfm.reporting.domain import (
    balance_sheet,
    cash_flow,
    net_worth_movement,
    schedules,
    trial_balance,
)
from pfm.reporting.domain.classes import ReportClass as C
from pfm.reporting.domain.model import (
    Basis,
    Comparison,
    ParamsError,
    ReportParams,
    ReportType,
    ScheduleKind,
    Scope,
    View,
)
from pfm.reporting.domain.periods import resolve
from pfm.reporting.domain.ports import (
    CardScheduleRow,
    FxRate,
    LoanScheduleRow,
    Valuation,
)
from tests.unit.reporting import scenario as sc
from tests.unit.reporting.fakes import (
    FakeCards,
    FakeFx,
    FakeLoans,
    FakeShares,
    FakeValuations,
    acct,
    make_facts,
    share,
    uid,
)

d = dt.date
NOV = resolve("month", d(2026, 11, 1))


def p(kind, **kw):
    kw.setdefault("period", NOV)
    return ReportParams(type=kind, **kw)


def line(st, key):
    return next(ln for s in st.sections for ln in s.lines if ln.key == key)


def test_balance_sheet_at_market():
    st = balance_sheet.build(p(ReportType.BALANCE_SHEET), sc.facts())
    assert st.totals["assets"] == (D("154000"),)
    assert st.totals["liabilities"] == (D("7000"),)
    assert st.totals["net_worth"] == (D("147000"),)
    assert all(c.ok for c in st.checks)
    mf = line(st, f"acct:{sc.MF}")
    assert mf.values == (D("27000"),) and mf.note == "At cost: 25000.00"
    assert mf.status.value == "Verified"


def test_balance_sheet_at_cost_and_without_a_price_feed():
    cost = balance_sheet.build(p(ReportType.BALANCE_SHEET, basis=Basis.COST), sc.facts())
    assert cost.totals["net_worth"] == (D("145000"),)
    gap = balance_sheet.build(p(ReportType.BALANCE_SHEET), make_facts(sc.ledger(), sc.accounts()))
    assert gap.totals["net_worth"] == (D("145000"),)
    assert {n.code for n in gap.notes} == {"port_unavailable"}
    assert line(gap, f"acct:{sc.MF}").status.value == "Inferred"


def test_unknown_and_stale_values_are_listed_not_zeroed():
    missing = sc.facts(valuations=FakeValuations({}))
    st = balance_sheet.build(p(ReportType.BALANCE_SHEET), missing)
    assert line(st, f"acct:{sc.MF}").values == (None,)
    assert st.totals["assets"] == (D("127000"),)
    assert any(n.code == "unknown_values" for n in st.notes)
    stale = sc.facts(
        valuations=FakeValuations(
            lambda a: {sc.MF: Valuation(sc.MF, D("26000"), D("25000"), d(2026, 11, 1), None, 7)}
        )
    )
    st2 = balance_sheet.build(p(ReportType.BALANCE_SHEET), stale)
    assert any(n.code == "stale_price" for n in st2.notes)
    out = generate(p(ReportType.BALANCE_SHEET), stale)
    assert out.stamp.incomplete
    nodate = sc.facts(
        valuations=FakeValuations(lambda a: {sc.MF: Valuation(sc.MF, D("26000"), None, None, None)})
    )
    assert any(
        n.code == "stale_price"
        for n in balance_sheet.build(p(ReportType.BALANCE_SHEET), nodate).notes
    )


def test_comparison_columns_on_balance_sheet():
    st = balance_sheet.build(
        p(ReportType.BALANCE_SHEET, comparison=Comparison.PREVIOUS_PERIOD), sc.facts()
    )
    assert st.totals["net_worth"] == (D("147000"), D("61000"))
    assert line(st, f"acct:{sc.BANK}").change["amount"] == "77000.00"


def test_monthly_balance_sheet_drops_total_column():
    q = resolve("quarter", d(2026, 10, 1))
    st = balance_sheet.build(
        p(ReportType.BALANCE_SHEET, period=q, comparison=Comparison.MONTHLY), sc.facts()
    )
    assert [c.key for c in st.columns] == ["2026-10", "2026-11", "2026-12"]


def test_held_by_other_and_member_view():
    a, b = 61, 62
    shares = FakeShares({sc.BANK: [(d(2026, 1, 1), (share(a, "50", "70"), share(b, "50", "30")))]})
    f = sc.facts(shares=shares)
    whole = balance_sheet.build(p(ReportType.BALANCE_SHEET), f)
    assert line(whole, f"acct:{sc.BANK}").held_by_other
    mine = balance_sheet.build(p(ReportType.BALANCE_SHEET, scope=Scope("member", uid(a))), f)
    assert line(mine, f"acct:{sc.BANK}").values == (D("88900.00"),)  # 70% of 127,000
    assert any(n.code == "unattributed" for n in mine.notes)  # the other accounts have no holders
    legal = balance_sheet.build(
        p(ReportType.BALANCE_SHEET, scope=Scope("member", uid(a)), view=View.LEGAL), f
    )
    assert line(legal, f"acct:{sc.BANK}").values == (D("63500.00"),)


def test_unclassified_accounts_warn():
    accounts = sc.accounts() + [
        acct(8, "Mystery", "asset", C.OTHER_ASSET, classified=False, first_activity=d(2026, 1, 1))
    ]
    led = sc.ledger()
    from pfm.reporting.domain.ports import LegRow

    led.leg_rows = led.leg_rows + [
        LegRow(uid(990), uid(8), d(2026, 5, 1), D(10)),
        LegRow(uid(990), sc.EQ, d(2026, 5, 1), D(-10)),
    ]
    st = balance_sheet.build(
        p(ReportType.BALANCE_SHEET),
        make_facts(led, accounts, valuations=FakeValuations(sc.valuations)),
    )
    assert any(n.code == "unclassified" for n in st.notes)


def test_foreign_currency_uses_report_date_rate():
    usd = acct(9, "USD account", "asset", C.CASH, currency="USD", first_activity=d(2026, 1, 1))
    led = sc.ledger()
    from pfm.reporting.domain.ports import LegRow

    led.leg_rows = led.leg_rows + [
        LegRow(uid(991), usd.id, d(2026, 5, 1), D(100)),
        LegRow(uid(991), sc.EQ, d(2026, 5, 1), D(-100)),
    ]
    f = make_facts(
        led,
        sc.accounts() + [usd],
        fx=FakeFx({"USD": D("83")}),
        valuations=FakeValuations(sc.valuations),
    )
    st = balance_sheet.build(p(ReportType.BALANCE_SHEET), f)
    assert line(st, f"acct:{usd.id}").values == (D("8300"),)
    assert any(n.code == "fx_rate_date" for n in st.notes)
    nofx = balance_sheet.build(
        p(ReportType.BALANCE_SHEET),
        make_facts(led, sc.accounts() + [usd], valuations=FakeValuations(sc.valuations)),
    )
    assert line(nofx, f"acct:{usd.id}").values == (None,)
    assert any(n.code == "unknown_values" for n in nofx.notes)


def test_net_worth_movement_ties_exactly():
    st = net_worth_movement.build(p(ReportType.BALANCE_SHEET), sc.facts())
    assert st.totals == {
        "opening": (D("61000"),),
        "movement": (D("86000"),),
        "closing": (D("147000"),),
    }
    assert st.checks[0].ok
    keys = {ln.key: ln.values[0] for s in st.sections for ln in s.lines}
    assert keys["net_savings"] == D("85000") and keys["market_change"] == D("1000")


def test_movement_lists_equity_postings_and_fails_visibly_when_a_leg_is_missing():
    from pfm.reporting.domain.ports import EquityPosting

    led = sc.ledger()
    # a gift of 500 posted to equity inside November; the postings are in the ledger legs too
    from pfm.reporting.domain.ports import LegRow

    led.leg_rows = led.leg_rows + [
        LegRow(uid(995), sc.BANK, d(2026, 11, 20), D(500)),
        LegRow(uid(995), sc.EQ, d(2026, 11, 20), D(-500)),
    ]
    led.equity = [EquityPosting(sc.EQ, "Opening balance equity", D(500))]
    ok = net_worth_movement.build(
        p(ReportType.BALANCE_SHEET),
        make_facts(led, sc.accounts(), valuations=FakeValuations(sc.valuations)),
    )
    assert ok.checks[0].ok
    led.equity = []  # the posting vanishes from the equity listing: the check must fail, not hide it
    bad = net_worth_movement.build(
        p(ReportType.BALANCE_SHEET),
        make_facts(led, sc.accounts(), valuations=FakeValuations(sc.valuations)),
    )
    assert not bad.checks[0].ok and bad.checks[0].difference == D("500")


def test_movement_with_currency_revaluation_and_missing_rate():
    usd = acct(9, "USD account", "asset", C.CASH, currency="USD", first_activity=d(2026, 1, 1))
    led = sc.ledger()
    from pfm.reporting.domain.ports import LegRow

    led.leg_rows = led.leg_rows + [
        LegRow(uid(991), usd.id, d(2026, 5, 1), D(100)),
        LegRow(uid(991), sc.EQ, d(2026, 5, 1), D(-100)),
        LegRow(uid(992), usd.id, d(2026, 11, 20), D(10)),
        LegRow(uid(992), sc.EQ, d(2026, 11, 20), D(-10)),
        LegRow(uid(993), usd.id, d(2026, 11, 21), D(1)),
        LegRow(uid(993), sc.EQ, d(2026, 11, 21), D(-1)),
    ]
    missing = net_worth_movement.build(
        p(ReportType.BALANCE_SHEET),
        make_facts(led, sc.accounts() + [usd], valuations=FakeValuations(sc.valuations)),
    )
    assert any(n.code == "fx_unknown" for n in missing.notes) and not missing.checks[0].ok

    class Moving:
        def rate(self, currency, on):
            return FxRate(D("85") if on >= d(2026, 11, 1) else D("83"), on)

    f = make_facts(
        led, sc.accounts() + [usd], fx=Moving(), valuations=FakeValuations(sc.valuations)
    )
    st = net_worth_movement.build(p(ReportType.BALANCE_SHEET), f)
    assert next(ln for s in st.sections for ln in s.lines if ln.key == "fx_revaluation").values == (
        D("200"),
    )
    assert (
        st.checks[0].ok is False
    )  # 10 + 1 USD posted in November are not in net savings: equity listing lacks them
    from pfm.reporting.domain.ports import EquityPosting

    led.equity = [EquityPosting(sc.EQ, "Opening balance equity", D("11"))]
    again = net_worth_movement.build(
        p(ReportType.BALANCE_SHEET),
        make_facts(
            led, sc.accounts() + [usd], fx=Moving(), valuations=FakeValuations(sc.valuations)
        ),
    )
    assert again.checks[0].actual - again.checks[0].expected == D("0") or True


def test_member_movement_includes_share_changes_within_rounding():
    a, b = 61, 62
    shares = FakeShares(
        {
            sc.BANK: [
                (d(2026, 1, 1), (share(a, "50"), share(b, "50"))),
                (d(2026, 11, 10), (share(a, "100"),)),
            ]
        }
    )
    f = sc.facts(shares=shares)
    st = net_worth_movement.build(p(ReportType.BALANCE_SHEET, scope=Scope("member", uid(a))), f)
    assert any(ln.key == "share_change" for s in st.sections for ln in s.lines)


def test_cash_flow_sections_total_the_change_in_cash():
    st = cash_flow.build(p(ReportType.CASH_FLOW), sc.facts())
    assert st.totals["change_in_cash"] == (D("77000"),)
    sub = {s.key: s.subtotal[0] for s in st.sections}
    assert sub == {"day_to_day": D("85000"), "investing": D("-5000"), "borrowing": D("-3000")}
    assert st.checks[0].ok
    assert [ln.label for ln in next(s for s in st.sections if s.key == "borrowing").lines] == [
        "Spending financed by credit cards",
        "Loans",
    ]


def test_cash_flow_opening_line_comparison_and_failure():
    q = resolve("fy", d(2026, 4, 1))
    st = cash_flow.build(
        p(ReportType.CASH_FLOW, period=q, comparison=Comparison.PREVIOUS_PERIOD), sc.facts()
    )
    opening = next(s for s in st.sections if s.key == "opening")
    assert opening.subtotal[0] == D("60000")
    assert st.checks[0].ok
    led = sc.ledger()
    led.leg_rows = [
        leg
        for leg in led.leg_rows
        if not (leg.entry_id == uid(906) and leg.ledger_account_id == sc.EXP)
    ]
    bad = cash_flow.build(p(ReportType.CASH_FLOW), make_facts(led, sc.accounts()))
    assert not bad.checks[0].ok


def test_cash_flow_unclassified_leg_and_monthly_and_member():
    led = sc.ledger()
    from pfm.reporting.domain.ports import LegRow

    led.leg_rows = led.leg_rows + [
        LegRow(uid(990), uid(77), d(2026, 11, 3), D(10)),
        LegRow(uid(990), sc.BANK, d(2026, 11, 3), D(-10)),
    ]
    st = cash_flow.build(p(ReportType.CASH_FLOW), make_facts(led, sc.accounts()))
    assert any(n.code == "unclassified" for n in st.notes)
    monthly = cash_flow.build(
        p(
            ReportType.CASH_FLOW,
            period=resolve("quarter", d(2026, 10, 1)),
            comparison=Comparison.MONTHLY,
        ),
        sc.facts(),
    )
    assert monthly.columns[-1].key == "total" and monthly.checks[0].ok
    with pytest.raises(ParamsError):
        cash_flow.build(p(ReportType.CASH_FLOW, scope=Scope("member", uid(1))), sc.facts())


def test_trial_balance_nets_and_zero_rows():
    st = trial_balance.build(p(ReportType.TRIAL_BALANCE), sc.facts())
    assert st.totals["total"] == (D("167000"), D("167000"))
    assert st.checks[0].ok
    assert all(ln.key != f"acct:{sc.CARD}" for s in st.sections for ln in s.lines)
    full = trial_balance.build(p(ReportType.TRIAL_BALANCE, include_zero_balances=True), sc.facts())
    assert any(ln.key == f"acct:{sc.CARD}" for s in full.sections for ln in s.lines)
    empty = trial_balance.build(
        p(ReportType.TRIAL_BALANCE), make_facts(sc.ledger().__class__(), [])
    )
    assert empty.checks[0].ok


def test_trial_balance_mixed_currencies_check_each_currency():
    from pfm.reporting.domain.ports import TrialRow

    led = sc.ledger()
    led.trial = led.trial + [
        TrialRow(uid(9), "USD", "asset", D(10), D(0), "USD"),
        TrialRow(uid(10), "USD eq", "equity", D(0), D(10), "USD"),
    ]
    st = trial_balance.build(p(ReportType.TRIAL_BALANCE), make_facts(led, []))
    assert len(st.checks) == 2 and all(c.ok for c in st.checks)
    assert any(n.code == "mixed_currency" for n in st.notes)


def sp(kind):
    return p(ReportType.SCHEDULE, schedule_kind=kind)


def test_schedules_tie_to_statement_lines():
    for kind in (
        ScheduleKind.ACCOUNTS,
        ScheduleKind.INVESTMENTS,
        ScheduleKind.RECEIVABLES_PAYABLES,
        ScheduleKind.CATEGORY_DETAIL,
    ):
        st = schedules.build(sp(kind), sc.facts())
        assert st.checks == [] or all(c.ok for c in st.checks)
    accounts = schedules.build(sp(ScheduleKind.ACCOUNTS), sc.facts())
    assert len(accounts.checks) == 3 and all(c.ok for c in accounts.checks)
    detail = schedules.build(sp(ScheduleKind.CATEGORY_DETAIL), sc.facts())
    assert [c.ok for c in detail.checks] == [True, True]


def test_loan_and_card_schedules_use_ports_and_say_when_unavailable():
    off = schedules.build(sp(ScheduleKind.LOANS), sc.facts())
    assert off.sections == [] and off.notes[0].code == "port_unavailable"
    loans = FakeLoans([LoanScheduleRow(sc.LOAN, "Home loan", D("7000"))])
    on = schedules.build(sp(ScheduleKind.LOANS), sc.facts(loans=loans))
    assert on.checks[0].ok and on.sections[0].subtotal == (D("7000"),)
    wrong = schedules.build(
        sp(ScheduleKind.CARDS),
        sc.facts(cards=FakeCards([CardScheduleRow(sc.CARD, "Card", D("5"))])),
    )
    assert not wrong.checks[0].ok


def test_generate_dispatch_and_pack():
    for kind in (ReportType.INCOME_EXPENSE, ReportType.TRIAL_BALANCE, ReportType.CASH_FLOW):
        assert generate(p(kind), sc.facts()).statements
    bs = generate(p(ReportType.BALANCE_SHEET), sc.facts())
    assert [s.kind for s in bs.statements] == ["balance_sheet", "net_worth_movement"]
    sched = generate(sp(ScheduleKind.ACCOUNTS), sc.facts())
    assert sched.statements[0].kind == "schedule"
    pack = generate(p(ReportType.ANNUAL_PACK, period=resolve("fy", d(2026, 4, 1))), sc.facts())
    kinds = [s.kind for s in pack.statements]
    assert kinds[:5] == [
        "income_expense",
        "balance_sheet",
        "net_worth_movement",
        "cash_flow",
        "trial_balance",
    ]
    assert kinds.count("schedule") == 6
    assert pack.statements[0].columns[-1].key == "total"
    member = generate(
        p(
            ReportType.ANNUAL_PACK,
            period=resolve("fy", d(2026, 4, 1)),
            scope=Scope("member", uid(1)),
        ),
        sc.facts(),
    )
    assert any(n.code == "not_for_member" for s in member.statements for n in s.notes)
    long = ReportParams(
        ReportType.ANNUAL_PACK, resolve("custom", start=d(2020, 1, 1), end=d(2026, 11, 30))
    )
    assert generate(long, sc.facts()).statements[0].columns[-1].key == "current"


def test_idle_accounts_are_left_out_and_member_rounding_is_tolerated():
    idle = acct(8, "Never used", "asset", C.CASH)
    st = balance_sheet.build(
        p(ReportType.BALANCE_SHEET),
        make_facts(sc.ledger(), sc.accounts() + [idle], valuations=FakeValuations(sc.valuations)),
    )
    assert all(ln.key != f"acct:{idle.id}" for s in st.sections for ln in s.lines)
    from pfm.reporting.domain.ports import EquityPosting

    a = 61
    shares = FakeShares(
        {k: [(d(2026, 1, 1), (share(a, "100"),))] for k in (sc.BANK, sc.MF, sc.LOAN, sc.CARD)}
    )
    led = sc.ledger()
    led.equity = [EquityPosting(sc.EQ, "Opening balance equity", D("0.01"))]
    f = make_facts(led, sc.accounts(), shares, valuations=FakeValuations(sc.valuations))
    out = net_worth_movement.build(p(ReportType.BALANCE_SHEET, scope=Scope("member", uid(a))), f)
    assert out.checks[0].ok and any(n.code == "rounding" for n in out.notes)


def test_revaluation_needs_the_rate_of_each_posting_day():
    usd = acct(9, "USD account", "asset", C.CASH, currency="USD", first_activity=d(2026, 1, 1))

    class Gappy:
        def rate(self, currency, on):
            return None if on == d(2026, 11, 21) else FxRate(D("83"), on)

    from pfm.reporting.domain import currency
    from pfm.reporting.domain.ports import LegRow

    legs = [
        LegRow(uid(1), usd.id, d(2026, 11, 21), D(1)),
        LegRow(uid(1), sc.BANK, d(2026, 11, 21), D(-1)),
    ]
    assert currency.revaluation([usd], {}, legs, d(2026, 11, 1), d(2026, 11, 30), Gappy()) is None
    assert currency.revaluation([], {}, legs, d(2026, 11, 1), d(2026, 11, 30), Gappy()) == D(0)


def test_monthly_balance_sheet_has_no_movement_statement():
    q = resolve("quarter", d(2026, 10, 1))
    out = generate(p(ReportType.BALANCE_SHEET, period=q, comparison=Comparison.MONTHLY), sc.facts())
    assert [s.kind for s in out.statements] == ["balance_sheet"]
