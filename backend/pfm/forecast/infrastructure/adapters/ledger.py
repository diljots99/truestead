"""Ledger adapter: expected recurring income (F01), and creating a confirmed salary's item.

Recurring outflows come through bills and obligations, so nothing is counted twice."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.accounts.application import report_port
from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.forecast.domain.model import AccountState, ExpectedItem
from pfm.identity.application.membership import Actor, owner_actor
from pfm.ledger.application import recurring


class LedgerIncome:
    name = "ledger"
    available = True

    def items(
        self, as_of: dt.date, end: dt.date, accounts: list[AccountState]
    ) -> list[ExpectedItem]:
        actor = owner_actor()
        if actor is None:
            return []
        by_ledger = {k: str(v.financial_account_id) for k, v in report_port.classify().items()}
        out = []
        for expected in recurring.list_expected(
            actor, date_from=as_of - dt.timedelta(days=31), date_to=end
        ):
            item = expected.recurring_item
            if item.kind != "income" or expected.state not in ("upcoming",):
                continue
            account = by_ledger.get(item.to_account_id) if item.to_account_id else None
            if account is None or expected.expected_amount is None:
                continue
            amount = expected.expected_amount
            out.append(
                ExpectedItem(
                    date=expected.occurrence_date,
                    account_id=account,
                    direction="in",
                    amount=amount,
                    source_kind="recurring",
                    source_ref=f"recurring:{item.id}",
                    label=item.name,
                    income_amount=amount,
                    is_salary="salary" in item.name.lower(),
                )
            )
        return out


class LedgerWrite:
    """Creates the F01 recurring income item through the ledger's own interface."""

    def create_recurring_income(
        self, name: str, account_id: str, amount: Decimal, day_of_month: int, start: dt.date
    ) -> str:
        actor: Actor | None = owner_actor()
        assert actor is not None
        ledger_id = next(
            k
            for k, v in report_port.classify().items()
            if str(v.financial_account_id) == account_id
        )
        request = recurring.RecurringRequest(
            name=name,
            kind="income",
            currency="INR",
            frequency="monthly",
            start_date=start,
            amount=Money(amount),
            to_account_id=ledger_id,
            anchor_day=day_of_month,
        )
        item = recurring.create(request, actor, AuditActor("system", "forecast", "system", ""))
        return str(item.id)
