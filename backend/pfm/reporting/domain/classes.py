"""Report classes: where an account sits in the statements (research R2).

The owning module classifies each account; reporting keeps no mapping table. An account nobody
classifies falls back to "Other assets" or "Other liabilities" from its ledger type, with a warning.
"""

from __future__ import annotations

from enum import StrEnum


class ReportClass(StrEnum):
    CASH = "cash"
    DEPOSIT = "deposit"
    INVESTMENT = "investment"
    GOLD = "gold"
    RECEIVABLE = "receivable"
    OTHER_ASSET = "other_asset"
    LOAN = "loan"
    CARD = "card"
    PAYABLE = "payable"
    OTHER_LIABILITY = "other_liability"
    EQUITY = "equity"
    INCOME = "income"
    EXPENSE = "expense"


ASSET_CLASSES = (
    ReportClass.CASH,
    ReportClass.DEPOSIT,
    ReportClass.INVESTMENT,
    ReportClass.GOLD,
    ReportClass.RECEIVABLE,
    ReportClass.OTHER_ASSET,
)
LIABILITY_CLASSES = (
    ReportClass.LOAN,
    ReportClass.CARD,
    ReportClass.PAYABLE,
    ReportClass.OTHER_LIABILITY,
)
MARKET_CLASSES = (ReportClass.INVESTMENT, ReportClass.GOLD)

LABELS: dict[ReportClass, str] = {
    ReportClass.CASH: "Cash and bank accounts",
    ReportClass.DEPOSIT: "Deposits",
    ReportClass.INVESTMENT: "Investments",
    ReportClass.GOLD: "Gold and metals",
    ReportClass.RECEIVABLE: "Money owed to you",
    ReportClass.OTHER_ASSET: "Other assets",
    ReportClass.LOAN: "Loans",
    ReportClass.CARD: "Credit cards",
    ReportClass.PAYABLE: "Money you owe",
    ReportClass.OTHER_LIABILITY: "Other liabilities",
    ReportClass.EQUITY: "Opening balances and adjustments",
    ReportClass.INCOME: "Income",
    ReportClass.EXPENSE: "Expenses",
}

_FALLBACK = {
    "asset": ReportClass.OTHER_ASSET,
    "liability": ReportClass.OTHER_LIABILITY,
    "equity": ReportClass.EQUITY,
    "income": ReportClass.INCOME,
    "expense": ReportClass.EXPENSE,
}


def fallback_class(ledger_type: str) -> ReportClass:
    """The class an unclassified account lands in, from its ledger type alone."""
    return _FALLBACK[ledger_type]
