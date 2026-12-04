"""Adapters from the facts ports to other modules' public application functions (T016).

Nothing is stored here. Account numbers never pass through: only the masked last four.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from decimal import Decimal

from pfm.accounts.application import report_port as accounts_port
from pfm.common.clock import get_clock, household_today
from pfm.identity.application import membership
from pfm.identity.application.membership import Actor
from pfm.investments.application import public as investments
from pfm.ledger.application import periods, queries
from pfm.ledger.application import report_queries as rq
from pfm.reporting.domain.classes import ReportClass, fallback_class
from pfm.reporting.domain.ports import (
    AccountInfo,
    CardScheduleRow,
    CategoryNode,
    EquityPosting,
    Facts,
    FlowRow,
    LegRow,
    LoanScheduleRow,
    NullFxRates,
    NullRetirement,
    ShareFraction,
    TrialRow,
    Valuation,
)

SYSTEM_CLASS = {
    "SYS-RECEIVABLES": ReportClass.RECEIVABLE,
    "SYS-PAYABLES": ReportClass.PAYABLE,
}
ZERO = Decimal(0)


def _flag(name: str) -> str | None:
    lowered = name.lower()
    if "interest" in lowered:
        return "interest"
    if "fee" in lowered or "charge" in lowered:
        return "fees"
    return None


class Ledger:
    """LedgerFacts over `ledger.application`."""

    def category_tree(self, cutoff: dt.datetime) -> Sequence[CategoryNode]:
        return [
            CategoryNode(c.id, c.name, c.parent_id, c.kind, c.is_uncategorised, _flag(c.name))
            for c in rq.category_tree_as_of(cutoff)
        ]

    def flows(self, start: dt.date, end: dt.date, cutoff: dt.datetime) -> Sequence[FlowRow]:
        return [
            FlowRow(
                f.category_id, f.carrier_account_id, f.on, f.amount, f.entry_id, f.ledger_account_id
            )
            for f in rq.flows_by_leg(start, end, cutoff)
        ]

    def net_debits(self, as_of: dt.date, since: dt.date | None = None) -> dict[uuid.UUID, Decimal]:
        return rq.net_debits(as_of, since)

    def legs(self, start: dt.date, end: dt.date, touching: set[uuid.UUID]) -> Sequence[LegRow]:
        return [
            LegRow(leg.entry_id, leg.ledger_account_id, leg.on, leg.net_debit)
            for leg in rq.legs_touching(start, end, touching)
        ]

    def equity_postings(self, start: dt.date, end: dt.date) -> Sequence[EquityPosting]:
        return [
            EquityPosting(e.ledger_account_id, e.name, e.net_credit, e.entry_ids)
            for e in rq.equity_postings(start, end)
        ]

    def trial_balance(self, as_of: dt.date) -> Sequence[TrialRow]:
        raw = queries.trial_balance(as_of)
        rows: dict[uuid.UUID, TrialRow] = {}
        for r in raw["rows"]:  # type: ignore[attr-defined]
            account_id = uuid.UUID(r["account_id"])
            rows[account_id] = TrialRow(
                account_id,
                r["account_name"],
                r["type"],
                Decimal(r["debit"]["amount"]),
                Decimal(r["credit"]["amount"]),
                r["debit"]["currency"],
            )
        for account in rq.ledger_accounts():
            rows.setdefault(
                account.id,
                TrialRow(account.id, account.name, account.type, ZERO, ZERO, account.currency),
            )
        return list(rows.values())

    def locking_enabled(self) -> bool:
        return membership.period_locking_enabled()

    def locked_months(self) -> set[str]:
        return rq.locked_months()

    def tag_cutoff(self, months: list[str]) -> dt.datetime | None:
        return rq.lock_cutoff(months)


class Accounts:
    """AccountClassifier: ledger accounts classified by the modules that own them (research R2)."""

    def __init__(self) -> None:
        self._cache: dict[uuid.UUID, AccountInfo] | None = None

    def accounts(self) -> dict[uuid.UUID, AccountInfo]:
        if self._cache is not None:
            return self._cache
        classified = accounts_port.classify()
        holdings = {h["ledger_account_id"]: h for h in investments.report_holdings()}
        first = rq.first_activity()
        rows = rq.ledger_accounts()
        by_id = {a.id: a for a in rows}
        out: dict[uuid.UUID, AccountInfo] = {}

        def class_of(
            account_id: uuid.UUID, seen: int = 0
        ) -> tuple[ReportClass, bool, str | None, uuid.UUID | None]:
            row = by_id[account_id]
            if account_id in classified:
                c = classified[account_id]
                return ReportClass(c.report_class), True, c.last4, c.financial_account_id
            if account_id in holdings:
                h = holdings[account_id]
                gold = h["kind"] in ("physical_metal", "gold_etf", "sgb", "digital_gold")
                return (
                    (ReportClass.GOLD if gold else ReportClass.INVESTMENT),
                    True,
                    h["last4"],
                    None,
                )
            if row.code in SYSTEM_CLASS:
                return SYSTEM_CLASS[row.code], True, None, None
            if row.type in ("equity", "income", "expense"):
                return fallback_class(row.type), True, None, None
            if row.parent_id in by_id and seen < 5:  # a card's sub-account reports like the card
                parent_class, ok, _, fin = class_of(row.parent_id, seen + 1)
                return parent_class, ok, None, fin
            return fallback_class(row.type), row.is_system, None, None

        for row in rows:
            report_class, ok, last4, fin = class_of(row.id)
            out[row.id] = AccountInfo(
                row.id,
                row.name,
                row.type,
                report_class,
                row.currency,
                last4,
                ok,
                first.get(row.id),
                fin,
            )
        for account_id, c in classified.items():  # a financial account shows its own nickname
            out[account_id] = AccountInfo(**{**out[account_id].__dict__, "name": c.name})
        self._cache = out
        return out


class Shares:
    def __init__(self, accounts: Accounts) -> None:
        self._accounts = accounts
        self._names: dict[uuid.UUID, str] | None = None

    def fractions(self, ledger_account_id: uuid.UUID, on: dt.date) -> tuple[ShareFraction, ...]:
        info = self._accounts.accounts().get(ledger_account_id)
        if info is None:
            return ()
        if info.financial_account_id is not None:
            rows = accounts_port.responsibility_shares_as_of(info.financial_account_id, on)
            return tuple(
                ShareFraction(r.person_id, r.legal_pct, r.responsibility_pct) for r in rows
            )
        if info.report_class in (ReportClass.INVESTMENT, ReportClass.GOLD):
            return tuple(
                ShareFraction(p, Decimal(legal), Decimal(resp))
                for p, legal, resp in investments.holder_shares(ledger_account_id, on)
            )
        return ()

    def person_name(self, person_id: uuid.UUID) -> str:
        if self._names is None:
            self._names = accounts_port.person_names()
        return self._names.get(person_id, "Someone")

    def change_dates(
        self, ledger_account_id: uuid.UUID, start: dt.date, end: dt.date
    ) -> list[dt.date]:
        info = self._accounts.accounts().get(ledger_account_id)
        if info is None or info.financial_account_id is None:
            return []
        return accounts_port.share_change_dates(info.financial_account_id, start, end)


class Valuations:
    """Market values from the investments module (F06); each holding carries its own status."""

    def __init__(self, actor: Actor) -> None:
        self._actor = actor

    def market_values(self, as_of: dt.date) -> dict[uuid.UUID, Valuation] | None:
        month = f"{as_of.year:04d}-{as_of.month:02d}"
        # a locked month is valued with the prices known when it was locked (reproducibility, R7)
        summary = investments.holding_valuations(
            self._actor, as_of, knowledge=rq.lock_cutoff([month])
        )
        mapping = {h["id"]: h["ledger_account_id"] for h in investments.report_holdings()}
        out: dict[uuid.UUID, Valuation] = {}
        for holding in summary["holdings"]:
            ledger_id = mapping.get(uuid.UUID(str(holding["id"])))
            if ledger_id is None or holding["state"] != "active":
                continue
            value = holding.get("value_inr") or holding.get("value")
            cost = holding.get("cost_inr") or holding.get("cost")
            when = holding.get("value_date")
            out[ledger_id] = Valuation(
                ledger_id,
                Decimal(value["amount"]) if value else None,
                Decimal(cost["amount"]) if cost else None,
                dt.date.fromisoformat(when) if when else None,
                None,
                stale=bool(holding.get("stale")),
                label=holding["display_name"],
            )
        return out


class Gains:
    def total(self, start: dt.date, end: dt.date) -> Decimal | None:
        return rq.realised_gains(start, end)


class Loans:
    """Loan balances per loan account, from the ledger (the lender schedules stay with F05)."""

    def __init__(self, accounts: Accounts) -> None:
        self._accounts = accounts

    def rows(self, as_of: dt.date) -> list[LoanScheduleRow] | None:
        balances = rq.net_debits(as_of)
        return [
            LoanScheduleRow(a.id, a.name, -balances.get(a.id, ZERO))
            for a in self._accounts.accounts().values()
            if a.report_class is ReportClass.LOAN and (a.id in balances or a.first_activity)
        ]


class Cards:
    def __init__(self, accounts: Accounts) -> None:
        self._accounts = accounts

    def rows(self, as_of: dt.date) -> list[CardScheduleRow] | None:
        balances = rq.net_debits(as_of)
        return [
            CardScheduleRow(a.id, a.name, -balances.get(a.id, ZERO))
            for a in self._accounts.accounts().values()
            if a.report_class is ReportClass.CARD and (a.id in balances or a.first_activity)
        ]


def build_facts(actor: Actor) -> Facts:
    accounts = Accounts()
    tenant = membership.current_tenant()
    return Facts(
        ledger=Ledger(),
        accounts=accounts,
        shares=Shares(accounts),
        valuations=Valuations(actor),
        gains=Gains(),
        fx=NullFxRates(),  # F02 has no exchange-rate store in this tree: foreign values are Unknown
        loans=Loans(accounts),
        cards=Cards(accounts),
        now=get_clock().now(),
        today=household_today(tenant.time_zone),
        retirement=NullRetirement(),
    )


_ = periods
