"""The trial balance at a date (US4): every account's net debit or credit, nets to zero."""

from __future__ import annotations

from decimal import Decimal

from pfm.reporting.domain import checks
from pfm.reporting.domain.model import (
    Column,
    DrillDescriptor,
    Line,
    Note,
    ReportParams,
    Section,
    Statement,
    Status,
)
from pfm.reporting.domain.ports import Facts

ZERO = Decimal(0)
ORDER = ("asset", "liability", "equity", "income", "expense")
LABEL = {
    "asset": "Assets",
    "liability": "Liabilities",
    "equity": "Equity",
    "income": "Income",
    "expense": "Expenses",
}


def build(params: ReportParams, facts: Facts) -> Statement:
    as_at = params.period.end
    rows = [
        r
        for r in facts.ledger.trial_balance(as_at)
        if params.include_zero_balances or r.debit or r.credit
    ]
    columns = [Column("debit", "Debit", None, as_at), Column("credit", "Credit", None, as_at)]
    sections: list[Section] = []
    for ledger_type in ORDER:
        mine = sorted(
            (r for r in rows if r.ledger_type == ledger_type), key=lambda r: r.name.lower()
        )
        if not mine:
            continue
        lines = [
            Line(
                f"acct:{r.account_id}",
                r.name,
                1,
                (r.debit, r.credit),
                Status.DERIVED,
                drill=DrillDescriptor(kind="accounts", account_ids=(r.account_id,), as_of=as_at),
            )
            for r in mine
        ]
        sections.append(
            Section(
                ledger_type,
                LABEL[ledger_type],
                lines,
                (sum((r.debit for r in mine), ZERO), sum((r.credit for r in mine), ZERO)),
            )
        )
    debits = sum((r.debit for r in rows), ZERO)
    credits = sum((r.credit for r in rows), ZERO)
    notes = []
    currencies = {r.currency for r in rows}
    if len(currencies) > 1:
        notes.append(
            Note(
                "mixed_currency",
                "info",
                "Accounts in different currencies are shown in their own currency.",
            )
        )
    statement = Statement(
        "trial_balance",
        "Trial balance",
        columns,
        sections,
        {"total": (debits, credits)},
        notes,
    )
    # per-currency netting: a ledger invariant, so each currency is checked on its own
    for currency in sorted(currencies):
        d = sum((r.debit for r in rows if r.currency == currency), ZERO)
        c = sum((r.credit for r in rows if r.currency == currency), ZERO)
        statement.checks.append(checks.run("trial_balance_nets", d, c))
    if not currencies:
        statement.checks.append(checks.run("trial_balance_nets", ZERO, ZERO))
    return statement
