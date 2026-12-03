"""Accounts as a net-worth contributor (F07 T014).

Bank, cash, wallet and deposit accounts become `ValuedItem`s with shares as of each date, how
current their statements are, and which statement months are missing. The same module answers the
share resolver the dashboard uses to attribute income and expense to people (research R10).
Cards and loans are other modules' items: they are not declared here, so they show as "not yet
tracked" until their own contributors register.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable, Sequence
from decimal import Decimal

from pfm.accounts.application import holdings
from pfm.accounts.domain import coverage as rules
from pfm.accounts.domain.shares import Share, allocate_balance
from pfm.accounts.infrastructure import repositories
from pfm.accounts.infrastructure.models import FinancialAccount, Statement
from pfm.common.money import Money
from pfm.common.networth_contract import (
    ChangeRef,
    CoverageDeclaration,
    FactStatus,
    Kind,
    ShareAmount,
    SharePct,
    Side,
    SourceRef,
    UnknownReason,
    ValuedItem,
)
from pfm.identity.application.membership import Actor
from pfm.ledger.application import reporting_port
from pfm.ledger.application.visibility import get_visibility

T = FinancialAccount.Type
KIND_OF_TYPE = {
    T.SAVINGS: Kind.BANK_ACCOUNT,
    T.CURRENT: Kind.BANK_ACCOUNT,
    T.SALARY: Kind.BANK_ACCOUNT,
    T.CASH_WALLET: Kind.CASH,
    T.PREPAID_WALLET: Kind.WALLET,
    T.FIXED_DEPOSIT: Kind.FIXED_DEPOSIT,
    T.RECURRING_DEPOSIT: Kind.RECURRING_DEPOSIT,
}
REVIEW_STATES = ("open", "active", "dormant")

# (currency, date) -> INR per unit, or None when no rate is published. No rate source is built yet,
# so a foreign-currency account is Unknown ("no exchange rate"), never converted at a guess.
RateLookup = Callable[[str, dt.date], tuple[Decimal, dt.date] | None]


def no_rates(currency: str, day: dt.date) -> tuple[Decimal, dt.date] | None:
    return None


def _month(day: dt.date) -> str:
    return rules.month_key(day)


class AccountsContributor:
    module = "accounts"

    def __init__(self, rates: RateLookup = no_rates) -> None:
        self._rates = rates

    # ----------------------------------------------------------------- positions
    def positions(
        self,
        as_of_dates: Sequence[dt.date],
        scope_people: Sequence[uuid.UUID] | None,
        acting_person: uuid.UUID | None,
    ) -> dict[dt.date, list[ValuedItem]]:
        accounts = self._visible_accounts(acting_person)
        result: dict[dt.date, list[ValuedItem]] = {d: [] for d in as_of_dates}
        if not accounts or not as_of_dates:
            return result
        balances = reporting_port.balances_as_of_many(
            [a.ledger_account_id for a in accounts], list(as_of_dates)
        )
        versions = repositories.versions_for_accounts([a.id for a in accounts])
        statements = self._statements([a.id for a in accounts])
        for day in as_of_dates:
            for account in accounts:
                if account.open_date > day or (account.close_date and account.close_date < day):
                    continue
                result[day].append(
                    self._item(
                        account,
                        day,
                        balances[(account.ledger_account_id, day)],
                        holdings.shares_for_versions(versions.get(account.id, []), day),
                        statements.get(account.id, []),
                        acting_person,
                    )
                )
        return result

    def _visible_accounts(self, acting_person: uuid.UUID | None) -> list[FinancialAccount]:
        queryset = repositories.accounts().filter(type__in=[t.value for t in KIND_OF_TYPE])
        if acting_person is not None:
            actor = Actor(user_id=0, role="member", person_id=acting_person)
            visible = get_visibility().visible_ids(actor)
            if visible is not None:  # pragma: no branch (a member's visibility is always a set)
                queryset = queryset.filter(ledger_account_id__in=visible)
        return list(queryset.order_by("nickname", "id"))

    @staticmethod
    def _statements(account_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[Statement]]:
        found: dict[uuid.UUID, list[Statement]] = {}
        for s in Statement.objects.filter(account_id__in=account_ids).exclude(state="superseded"):
            found.setdefault(s.account_id, []).append(s)
        return found

    def _item(
        self,
        account: FinancialAccount,
        day: dt.date,
        balance: Decimal,
        shares: Sequence[Share],
        statements: Sequence[Statement],
        viewer: uuid.UUID | None,
    ) -> ValuedItem:
        kind = KIND_OF_TYPE[FinancialAccount.Type(account.type)]
        label = f"{account.nickname} ····{account.last4}" if account.last4 else account.nickname
        reconciled = [s for s in statements if s.state == "reconciled" and s.period_end <= day]
        through = max((s.period_end for s in reconciled), default=None)
        missing = (
            self._missing_months(account, statements, day) if account.statements_expected else ()
        )
        common = {
            "item_id": account.id,
            "source": SourceRef("accounts", "financial_account", str(account.id)),
            "kind": kind,
            "label": label,
            "valuation_date": day,
            "valuation_source": "ledger balance",
            "held_in_other_name": bool(shares)
            and viewer is not None
            and not any(s.person_id == viewer and s.legal_pct > 0 for s in shares),
            "last_reconciled_through": through,
            "missing_months": missing,
            "fix_link": f"/accounts/{account.id}",
        }
        if not account.opening_balance_known:
            return self._unknown(common, UnknownReason.UNKNOWN_OPENING_BALANCE)
        value, native, rate = Money(balance, account.currency), None, None
        if account.currency != "INR":
            found = self._rates(account.currency, day)
            if found is None:
                return self._unknown(common, UnknownReason.NO_EXCHANGE_RATE)
            rate = found
            native = balance
            value = Money(balance * found[0], "INR").rounded()
        inr = value.amount
        side = Side.ASSET
        if inr < 0:  # overdrawn: money owed to the bank, not an asset
            side, inr, common["kind"] = Side.LIABILITY, -inr, Kind.OTHER_PAYABLE
            common["label"] = f"{label} (overdrawn)"
        status = (
            FactStatus.VERIFIED
            if any(s.period_end == day for s in reconciled)
            else FactStatus.INFERRED
        )
        return ValuedItem(
            side=side,
            value_inr=inr,
            fact_status=status,
            native_value=native,
            native_currency=account.currency if native is not None else None,
            fx_rate=rate[0] if rate else None,
            fx_rate_date=rate[1] if rate else None,
            shares=self._shares(shares, Money(inr, "INR")),
            **common,  # type: ignore[arg-type]
        )

    @staticmethod
    def _unknown(common: dict[str, object], reason: UnknownReason) -> ValuedItem:
        return ValuedItem(
            side=Side.ASSET,
            value_inr=None,
            unknown_reason=reason,
            fact_status=FactStatus.UNKNOWN,
            **common,  # type: ignore[arg-type]
        )

    @staticmethod
    def _shares(shares: Sequence[Share], value: Money) -> tuple[ShareAmount, ...]:
        if not shares:  # pragma: no cover (an account has a holding version from its open date)
            return ()
        legal = allocate_balance(value, shares, "legal").amounts
        resp = allocate_balance(value, shares, "responsibility").amounts
        return tuple(
            ShareAmount(s.person_id, legal[s.person_id].amount, resp[s.person_id].amount)
            for s in shares
        )

    @staticmethod
    def _missing_months(
        account: FinancialAccount, statements: Sequence[Statement], day: dt.date
    ) -> tuple[str, ...]:
        """Months from opening to the last month completed on `day` with no reconciled statement."""
        last = rules.add_months(_month(day), -1)
        first = _month(account.open_date)
        if first > last:
            return ()
        spans = [
            rules.Span(s.period_start, s.period_end, s.state, str(s.id))
            for s in statements
            if s.period_start <= day
        ]
        months = rules.classify(
            first,
            last,
            opened=account.open_date,
            closed=account.close_date,
            spans=spans,
            today=day,
            expected=True,
        )
        return tuple(m.month for m in months if m.state in rules.GAP_STATES)

    # ----------------------------------------------------------------- change and coverage
    def changed_since(self, as_of: dt.date, since: dt.datetime) -> list[ChangeRef]:
        rows = Statement.objects.filter(created_at__gt=since, period_start__lte=as_of)
        return [
            ChangeRef("statement", str(s.id), min(s.period_end, as_of), s.created_at)
            for s in rows.order_by("created_at", "id")
        ]

    def coverage(self) -> CoverageDeclaration:
        return CoverageDeclaration("accounts", frozenset(set(KIND_OF_TYPE.values())))


class AccountsShareResolver:
    """Who bears or holds each ledger account on each date (percentages), for income and expense."""

    def shares(
        self, ledger_account_ids: Sequence[uuid.UUID], dates: Sequence[dt.date]
    ) -> dict[tuple[uuid.UUID, dt.date], dict[uuid.UUID, SharePct]]:
        by_ledger = repositories.accounts_by_ledger_ids(ledger_account_ids)
        versions = repositories.versions_for_accounts([a.id for a in by_ledger.values()])
        out: dict[tuple[uuid.UUID, dt.date], dict[uuid.UUID, SharePct]] = {}
        for ledger_id, account in by_ledger.items():
            for day in dates:
                found = holdings.shares_for_versions(versions.get(account.id, []), day)
                if found:
                    out[(ledger_id, day)] = {
                        s.person_id: SharePct(s.legal_pct, s.responsibility_pct) for s in found
                    }
        return out
