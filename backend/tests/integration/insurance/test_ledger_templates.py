"""T105: the claim templates post balanced entries and the insurer receivable nets to zero."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.audit.application.services import SYSTEM
from pfm.common.money import Money
from pfm.ledger.application import investments_port
from pfm.ledger.application.queries import account_balance
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine


def money(value: str) -> Money:
    return Money(Decimal(value), "INR")


def test_system_account_exists(household: Any) -> None:
    account = repositories.system_account("SYS-INSURER-RECEIVABLE")
    assert account.type == "asset" and account.name == "Receivables from insurers"


def test_claim_cycle_nets_receivable_to_zero(household: Any) -> None:
    ctx = investments_port.derived_context(SYSTEM, "claim test")
    day = dt.date(2026, 11, 1)
    expense = repositories.system_account("SYS-HOUSEHOLD-EXPENSES")
    uncategorised = repositories.system_account("SYS-UNCAT-INCOME")
    receivable = repositories.system_account("SYS-INSURER-RECEIVABLE")
    filed = investments_port.post_event(
        "claim_receivable",
        on=day,
        description="Claim filed",
        ctx=ctx,
        amount=money("62000"),
        receivable=receivable.id,
        expense_account=expense.id,
    )
    assert account_balance(receivable).amount == Decimal("62000.0000")
    investments_port.post_event(
        "claim_settlement",
        on=day,
        description="Claim settled",
        ctx=ctx,
        amount=money("55500"),
        credit_account=uncategorised.id,
        receivable=receivable.id,
    )
    investments_port.post_event(
        "claim_writeback",
        on=day,
        description="Claim written back",
        ctx=ctx,
        amount=money("6500"),
        expense_account=expense.id,
        receivable=receivable.id,
    )
    assert account_balance(receivable).amount == Decimal("0.0000")
    for entry in JournalEntry.objects.filter(id=filed):
        debits = sum(line.amount for line in JournalLine.objects.filter(entry=entry, side="D"))
        credits = sum(line.amount for line in JournalLine.objects.filter(entry=entry, side="C"))
        assert debits == credits == Decimal("62000")


def test_templates_refuse_wrong_account_types() -> None:
    import uuid

    import pytest

    from pfm.ledger.domain.templates import AccountRef, get_template

    def ref(kind: str) -> AccountRef:
        return AccountRef(uuid.uuid4(), "INR", kind)

    amount = money("10")
    receivable, expense, income = ref("asset"), ref("expense"), ref("income")
    cases = [
        ("claim_receivable", {"receivable": expense, "expense_account": expense}),
        ("claim_receivable", {"receivable": receivable, "expense_account": income}),
        ("claim_settlement", {"credit_account": expense, "receivable": receivable}),
        ("claim_settlement", {"credit_account": income, "receivable": expense}),
        ("claim_writeback", {"expense_account": income, "receivable": receivable}),
        ("claim_writeback", {"expense_account": expense, "receivable": expense}),
    ]
    for name, kwargs in cases:
        with pytest.raises(ValueError):
            get_template(name)(amount=amount, **kwargs)


def test_port_refuses_entries_without_the_expected_line(
    household: Any, accounts: dict[str, Any]
) -> None:
    import pytest

    from pfm.audit.application.services import SYSTEM
    from pfm.common.problems import Problem
    from pfm.ledger.application import insurance_port as port
    from tests.support import insurance as ins

    receipt = ins.receive(accounts, dt.date(2026, 11, 5), "100", "Insurer credit")
    payment = ins.spend(accounts, dt.date(2026, 11, 5), "100", "Premium")
    account = accounts["hdfc"].id
    with pytest.raises(Problem):
        port.reclassify_expense_to_asset(receipt.id, account, SYSTEM)
    with pytest.raises(Problem):
        port.post_proceeds(account, payment.id, Decimal("0"), Decimal("100"), SYSTEM)


def test_proceeds_with_no_cost_are_all_gain(household: Any, accounts: dict[str, Any]) -> None:
    from pfm.audit.application.services import SYSTEM
    from pfm.ledger.application import insurance_port as port
    from tests.support import insurance as ins

    receipt = ins.receive(accounts, dt.date(2026, 11, 5), "100", "Maturity credit")
    assert port.post_proceeds(accounts["hdfc"].id, receipt.id, Decimal("0"), Decimal("100"), SYSTEM)


def test_candidates_merge_lines_of_one_entry(household: Any, accounts: dict[str, Any]) -> None:
    from pfm.ledger.application import insurance_port as port
    from tests.support.networth import post_entry

    day = dt.date(2026, 11, 6)
    post_entry(
        day,
        [
            (accounts["expenses"], "D", "100"),
            (accounts["hdfc"], "C", "60"),
            (accounts["hdfc"], "C", "40"),
        ],
        description="Split premium",
    )
    found = port.outgoing_candidates(day, day)
    assert [c.amount for c in found] == [Decimal("100")]


def test_port_needs_an_owner_to_act_for(
    household: Any, accounts: dict[str, Any], monkeypatch: Any
) -> None:
    import pytest

    from pfm.audit.application.services import SYSTEM
    from pfm.common.problems import Problem
    from pfm.ledger.application import insurance_port as port
    from tests.support import insurance as ins

    payment = ins.spend(accounts, dt.date(2026, 11, 5), "100", "Premium")
    monkeypatch.setattr(port, "owner_actor", lambda: None)
    with pytest.raises(Problem):
        port.reclassify_expense_to_asset(payment.id, accounts["hdfc"].id, SYSTEM)
