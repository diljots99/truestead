"""A small household whose every figure is worked out by hand (see the comments).

Opening on 1 Apr 2026: bank 50,000 and mutual funds 20,000 funded by equity 60,000 and a loan of 10,000.
November: salary 100,000; card spend 12,000 (paid from the bank on the 12th); 5,000 into funds;
EMI 4,000 (3,000 principal + 1,000 interest); groceries 2,000 from the bank.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal as D

from pfm.reporting.domain.classes import ReportClass as C
from pfm.reporting.domain.ports import (
    CategoryNode,
    EquityPosting,
    FlowRow,
    LegRow,
    TrialRow,
    Valuation,
)
from tests.unit.reporting.fakes import FakeLedger, FakeValuations, acct, make_facts, uid

d = dt.date
BANK, CARD, LOAN, MF, EQ, INC, EXP = (uid(i) for i in range(1, 8))
SAL, FOOD, INTR = uid(101), uid(102), uid(103)


def accounts():
    return [
        acct(1, "Savings", "asset", C.CASH, first_activity=d(2026, 4, 1), last4="1234"),
        acct(2, "Credit card", "liability", C.CARD, first_activity=d(2026, 4, 1)),
        acct(3, "Home loan", "liability", C.LOAN, first_activity=d(2026, 4, 1)),
        acct(4, "Mutual funds", "asset", C.INVESTMENT, first_activity=d(2026, 4, 1)),
        acct(5, "Opening balance equity", "equity", C.EQUITY),
        acct(6, "Household income", "income", C.INCOME),
        acct(7, "Household expenses", "expense", C.EXPENSE),
    ]


def legs():
    out = []

    def entry(n, day, *items):
        for account, amount in items:
            out.append(LegRow(uid(900 + n), account, day, D(amount)))

    entry(1, d(2026, 4, 1), (BANK, "50000"), (MF, "20000"), (LOAN, "-10000"), (EQ, "-60000"))
    entry(2, d(2026, 11, 5), (BANK, "100000"), (INC, "-100000"))
    entry(3, d(2026, 11, 10), (EXP, "12000"), (CARD, "-12000"))
    entry(4, d(2026, 11, 12), (CARD, "12000"), (BANK, "-12000"))
    entry(5, d(2026, 11, 15), (MF, "5000"), (BANK, "-5000"))
    entry(6, d(2026, 11, 18), (LOAN, "3000"), (EXP, "1000"), (BANK, "-4000"))
    entry(7, d(2026, 11, 25), (EXP, "2000"), (BANK, "-2000"))
    return out


def flow_rows():
    return [
        FlowRow(SAL, BANK, d(2026, 11, 5), D("100000"), uid(902)),
        FlowRow(FOOD, CARD, d(2026, 11, 10), D("12000"), uid(903)),
        FlowRow(INTR, BANK, d(2026, 11, 18), D("1000"), uid(906)),
        FlowRow(FOOD, BANK, d(2026, 11, 25), D("2000"), uid(907)),
    ]


def nodes():
    return [
        CategoryNode(SAL, "Salary", None, "income"),
        CategoryNode(FOOD, "Food", None, "expense"),
        CategoryNode(INTR, "Loan interest", None, "expense", flag="interest"),
    ]


def valuations(as_of):
    if as_of < d(2026, 11, 1):
        return {MF: Valuation(MF, D("21000"), D("20000"), d(2026, 10, 30), None, 7)}
    return {MF: Valuation(MF, D("27000"), D("25000"), d(2026, 11, 28), None, 7)}


def ledger():
    return FakeLedger(
        nodes=nodes(),
        flow_rows=flow_rows(),
        leg_rows=legs(),
        trial=[
            TrialRow(BANK, "Savings", "asset", D("127000"), D(0)),
            TrialRow(MF, "Mutual funds", "asset", D("25000"), D(0)),
            TrialRow(LOAN, "Home loan", "liability", D(0), D("7000")),
            TrialRow(EQ, "Opening balance equity", "equity", D(0), D("60000")),
            TrialRow(INC, "Household income", "income", D(0), D("100000")),
            TrialRow(EXP, "Household expenses", "expense", D("15000"), D(0)),
            TrialRow(CARD, "Credit card", "liability", D(0), D(0)),
        ],
    )


def facts(**kw):
    kw.setdefault("valuations", FakeValuations(valuations))
    return make_facts(ledger(), accounts(), **kw)


__all__ = ["EquityPosting", "facts", "ledger"]
