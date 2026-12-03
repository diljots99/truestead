import datetime as dt
from decimal import Decimal as D

import pytest

from pfm.reporting.application.generate import generate
from pfm.reporting.domain import columns as cols
from pfm.reporting.domain import income_expense
from pfm.reporting.domain.classes import ReportClass
from pfm.reporting.domain.model import (
    Comparison,
    ParamsError,
    ReportParams,
    ReportType,
    Scope,
    View,
)
from pfm.reporting.domain.periods import resolve
from pfm.reporting.domain.ports import CategoryNode, FlowRow, RetirementFlows
from tests.unit.reporting.fakes import (
    FakeGains,
    FakeLedger,
    FakeShares,
    acct,
    make_facts,
    share,
    uid,
)

d = dt.date
SALARY, INTEREST, FOOD, GROC, FEES, UNCAT_E, UNCAT_I = (uid(100 + i) for i in range(7))
BANK, CARD, OLD = uid(1), uid(2), uid(3)


def nodes():
    return [
        CategoryNode(SALARY, "Salary", None, "income"),
        CategoryNode(INTEREST, "Interest", None, "income", flag="interest"),
        CategoryNode(UNCAT_I, "Uncategorised income", None, "income", True),
        CategoryNode(FOOD, "Food", None, "expense"),
        CategoryNode(GROC, "Groceries", FOOD, "expense"),
        CategoryNode(FEES, "Bank charges", None, "expense", flag="fees"),
        CategoryNode(UNCAT_E, "Uncategorised expense", None, "expense", True),
    ]


_n = iter(range(1000, 9999))


def row(cat, day, amount, carrier=BANK):
    return FlowRow(cat, carrier, day, D(amount), uid(next(_n)))


def ledger():
    return FakeLedger(
        nodes=nodes(),
        flow_rows=[
            row(SALARY, d(2026, 11, 5), "100000"),
            row(INTEREST, d(2026, 11, 20), "300"),
            row(FOOD, d(2026, 11, 8), "500"),
            row(GROC, d(2026, 11, 10), "12000"),
            row(GROC, d(2026, 11, 12), "-2000"),  # refund makes the expense smaller
            row(FEES, d(2026, 11, 15), "100"),
            row(UNCAT_E, d(2026, 11, 16), "700"),
            row(GROC, d(2026, 10, 10), "9000"),
        ],
    )


def params(**kw):
    kw.setdefault("period", resolve("month", d(2026, 11, 1)))
    return ReportParams(type=ReportType.INCOME_EXPENSE, **kw)


def facts(**kw):
    accounts = [
        acct(1, "Savings", "asset", ReportClass.CASH, first_activity=d(2026, 1, 1)),
        acct(2, "Card", "liability", ReportClass.CARD, first_activity=d(2026, 11, 14)),
    ]
    return make_facts(ledger(), accounts, **kw)


def line(statement, label):
    for s in statement.sections:
        for ln in s.lines:
            if ln.label == label:
                return ln
    raise AssertionError(label)


def test_statement_totals_and_tree():
    st = income_expense.build(params(), facts())
    assert st.totals["income"] == (D("100300"),)
    assert st.totals["expenses"] == (D("11300"),)
    assert st.totals["net_savings"] == (D("89000"),)
    assert line(st, "Food").values == (D("10500"),)
    assert line(st, "Groceries").values == (D("10000"),) and line(st, "Groceries").level == 1
    assert line(st, "Bank charges").values == (D("100"),)
    assert st.sections[0].subtotal == (D("100300"),)


def test_uncategorised_line_and_warning_and_notes():
    st = income_expense.build(params(), facts())
    assert line(st, "Uncategorised expense").values == (D("700"),)
    codes = {n.code: n for n in st.notes}
    assert codes["uncategorised"].severity == "warning"
    assert codes["started_mid_period"].line_keys == (f"account:{CARD}",)
    assert "port_unavailable" in codes
    assert "to_date" not in codes


def test_to_date_note_and_no_activity():
    empty = make_facts(FakeLedger(nodes=nodes()), [])
    st = income_expense.build(params(period=resolve("month", d(2026, 12, 1))), empty)
    assert {n.code for n in st.notes} >= {"no_activity", "to_date"}
    assert st.totals["net_savings"] == (D(0),)


def test_comparison_columns_and_change():
    st = income_expense.build(params(comparison=Comparison.PREVIOUS_PERIOD), facts())
    g = line(st, "Groceries")
    assert g.values == (D("10000"), D("9000"))
    assert g.change == {"amount": "1000.00", "percent": "11.1"}
    zero_base = line(st, "Salary")
    assert zero_base.change == {"amount": "100000.00", "percent": None}


def test_monthly_layout_sums_to_period():
    p = params(period=resolve("quarter", d(2026, 10, 1)), comparison=Comparison.MONTHLY)
    st = income_expense.build(p, facts())
    g = line(st, "Groceries")
    assert g.values == (D("9000"), D("10000"), D(0), D("19000"))
    assert [c.key for c in st.columns][-1] == "total"
    assert st.checks[0].ok and st.checks[0].name == "monthly_sums"


def test_realised_gains_line_and_unavailable_note():
    st = income_expense.build(params(), facts(gains=FakeGains(D("2500"))))
    assert line(st, "Realised investment gains").values == (D("2500"),)
    assert st.totals["income"] == (D("102800"),)
    assert all(n.code != "port_unavailable" for n in st.notes)
    zero = income_expense.build(params(), facts(gains=FakeGains(D(0))))
    assert all(ln.label != "Realised investment gains" for s in zero.sections for ln in s.lines)


def test_gains_in_monthly_layout():
    p = params(period=resolve("quarter", d(2026, 10, 1)), comparison=Comparison.MONTHLY)
    st = income_expense.build(p, facts(gains=FakeGains(D("10"))))
    assert line(st, "Realised investment gains").values == (D(10), D(10), D(10), D(30))


class Ret:
    def __init__(self, flows):
        self.f = flows

    def flows(self, start, end):
        return self.f


def test_retirement_lines_keep_eps_out_of_net_savings():
    f = facts(retirement=Ret(RetirementFlows(D("1800"), D("1250"))))
    st = income_expense.build(params(), f)
    assert line(st, "Employer EPF and NPS contributions").values == (D("1800"),)
    assert st.totals["income"] == (D("102100"),)
    eps = st.sections[-1]
    assert eps.key == "not_in_net_savings" and eps.lines[0].values == (D("1250"),)
    assert st.totals["net_savings"] == (D("90800"),)
    none = income_expense.build(params(), facts(retirement=Ret(None)))
    assert none.totals["income"] == (D("100300"),)
    zero = income_expense.build(params(), facts(retirement=Ret(RetirementFlows(D(0), D(0)))))
    assert len(zero.sections) == 2


def test_member_scope_uses_share_in_force_on_entry_date():
    a, b = 51, 52
    shares = FakeShares(
        {
            BANK: [
                (d(2026, 1, 1), (share(a, "50"), share(b, "50"))),
                (d(2026, 11, 9), (share(a, "100"),)),
            ]
        }
    )
    led = ledger()
    led.flow_rows = [row(GROC, d(2026, 11, 8), "1001"), row(GROC, d(2026, 11, 10), "400")]
    f = make_facts(led, [], shares)
    mine = income_expense.build(params(scope=Scope("member", uid(a))), f)
    theirs = income_expense.build(params(scope=Scope("member", uid(b))), f)
    whole = income_expense.build(params(), f)
    # 1001 splits 500.50 / 500.50 (50:50); 400 is all person a's
    assert line(mine, "Groceries").values == (D("900.50"),)
    assert line(theirs, "Groceries").values == (D("500.50"),)
    assert line(whole, "Groceries").values == (D("1401"),)
    legal = income_expense.build(params(scope=Scope("member", uid(a)), view=View.LEGAL), f)
    assert line(legal, "Groceries").values == (D("900.50"),)


def test_member_scope_unattributable_amounts_are_noted():
    led = ledger()
    led.flow_rows = [
        row(GROC, d(2026, 11, 8), "100", carrier=None),
        row(GROC, d(2026, 11, 9), "50", carrier=OLD),
    ]
    f = make_facts(led, [], FakeShares())
    st = income_expense.build(params(scope=Scope("member", uid(51))), f)
    assert any(n.code == "unattributed" for n in st.notes)
    assert st.totals["expenses"] == (D(0),)


def test_params_validation():
    with pytest.raises(ParamsError):
        Scope("member")
    with pytest.raises(ParamsError):
        Scope("galaxy")
    with pytest.raises(ParamsError):
        ReportParams(ReportType.SCHEDULE, resolve("month", d(2026, 1, 1)))
    with pytest.raises(ParamsError):
        params(comparison=Comparison.MONTHLY)  # one month is not a layout of 2-13 months
    with pytest.raises(ParamsError):
        params(include_zero_balances=True)
    with pytest.raises(ParamsError, match="whole"):
        from pfm.reporting.domain.periods import Period, PeriodKind

        params(period=Period(PeriodKind.MONTH, d(2026, 1, 2), d(2026, 1, 31)))


def test_params_round_trip_json():
    p = params(
        comparison=Comparison.PREVIOUS_PERIOD, scope=Scope("member", uid(7)), view=View.LEGAL
    )
    assert ReportParams.from_json(p.to_json()) == p
    with pytest.raises(ParamsError):
        ReportParams.from_json({"type": "nope"})
    with pytest.raises(ParamsError):
        ReportParams.from_json({"period": {}})
    with pytest.raises(ParamsError):
        ReportParams.from_json({**p.to_json(), "scope": {"kind": "member", "person_id": None}})


def test_drill_descriptor_round_trip():
    st = income_expense.build(params(), facts())
    drill = line(st, "Groceries").drill
    from pfm.reporting.domain.model import DrillDescriptor

    assert DrillDescriptor.from_json(drill.to_json()) == drill


def test_generate_stamps_and_collects_checks():
    out = generate(params(comparison=Comparison.PREVIOUS_PERIOD), facts())
    assert out.stamp.data_state == "provisional" and not out.stamp.incomplete
    assert out.to_json()["stamp"]["result_hash"] == out.stamp.result_hash
    assert out.source_index["income_expense/cat:" + str(GROC)]
    again = generate(params(comparison=Comparison.PREVIOUS_PERIOD), facts())
    assert again.stamp.result_hash == out.stamp.result_hash


def test_columns_helpers():
    p = params(comparison=Comparison.SAME_PERIOD_LAST_YEAR)
    columns = cols.build_columns(p)
    assert len(columns) == 2
    assert cols.change(Comparison.NONE, (D(1),)) is None
    assert cols.change(Comparison.PREVIOUS_PERIOD, (None, D(1))) == {
        "amount": None,
        "percent": None,
    }
    assert cols.column_index(columns, d(2026, 11, 3)) == [0]


def test_rows_between_comparison_ranges_are_ignored_and_share_cache_reused():
    led = ledger()
    led.flow_rows = [
        row(GROC, d(2026, 5, 1), "7"),
        row(GROC, d(2026, 11, 8), "10"),
        row(GROC, d(2026, 11, 8), "20"),
    ]
    shares = FakeShares({BANK: [(d(2026, 1, 1), (share(51, "100"),))]})
    st = income_expense.build(
        params(comparison=Comparison.SAME_PERIOD_LAST_YEAR, scope=Scope("member", uid(51))),
        make_facts(led, [], shares),
    )
    assert line(st, "Groceries").values == (D("30"), D(0))


def test_no_retirement_port():
    st = income_expense.build(params(), facts(retirement=None))
    assert st.totals["income"] == (D("100300"),)
