"""Registering an asset from a purchase: spending falls, nothing is edited, net worth holds."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from pfm.assets.application import core, register
from pfm.assets.application.register import NewAsset, PurchaseInput
from pfm.common.problems import Problem
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine, LedgerAccount

pytestmark = pytest.mark.django_db
D = Decimal


def new(**kw: Any) -> NewAsset:
    base: dict[str, Any] = {
        "mode": "from_purchase",
        "name": "Washing machine",
        "category": "appliance",
    }
    base.update(kw)
    return NewAsset(**base)


def test_register_full_purchase_moves_cost_out_of_spending(
    actor: Any, audit: Any, spend: Any
) -> None:
    entry, line = spend("42000.00")
    asset = register.register(
        actor, audit, new(purchases=[PurchaseInput(line.id)], serial_number="SN12345678")
    )
    assert core.cost(asset) == D("42000.00")
    assert asset.capitalised and asset.cost_source == "purchase_transaction"
    assert asset.serial_last4 == "5678"
    account = LedgerAccount.objects.get(id=asset.ledger_account_id)
    from pfm.ledger.application import accounts_port

    assert accounts_port.balances([account.id], None)[account.id].amount == D("42000.00")
    original = JournalEntry.objects.get(id=entry.id)
    assert original.state == "posted"  # untouched
    assert JournalEntry.objects.filter(kind="reclassification").count() == 1


def test_partial_capitalisation_and_remaining(actor: Any, audit: Any, spend: Any) -> None:
    _, line = spend("50000.00")
    a1 = register.register(actor, audit, new(purchases=[PurchaseInput(line.id, D("30000.00"))]))
    assert core.cost(a1) == D("30000.00")
    assert core.linked_to_line(line.id) == D("30000.00")
    with pytest.raises(Problem):
        register.register(
            actor, audit, new(name="Second", purchases=[PurchaseInput(line.id, D("25000.00"))])
        )
    a2 = register.register(
        actor, audit, new(name="Second", purchases=[PurchaseInput(line.id, D("20000.00"))])
    )
    assert core.cost(a2) == D("20000.00")


def test_components_must_add_up(actor: Any, audit: Any, spend: Any) -> None:
    _, line = spend("10000.00")
    with pytest.raises(Problem, match="add up"):
        register.register(
            actor,
            audit,
            new(purchases=[PurchaseInput(line.id)], components=[("item_price", D("9000"), None)]),
        )
    asset = register.register(
        actor,
        audit,
        new(
            purchases=[PurchaseInput(line.id)],
            components=[("item_price", D("9000.00"), None), ("tax", D("1000.00"), None)],
        ),
    )
    assert asset.components.count() == 2


def test_warranty_only_has_no_cost_or_account(actor: Any, audit: Any) -> None:
    asset = register.register(actor, audit, new(mode="warranty_only", name="Old TV"))
    assert not asset.capitalised and asset.ledger_account_id is None
    assert core.cost(asset) == 0


def test_opening_asset_uses_the_opening_balance(actor: Any, audit: Any) -> None:
    import datetime as dt

    asset = register.register(
        actor,
        audit,
        new(
            mode="opening",
            name="Sofa",
            category="furniture",
            opening_cost=D("25000.00"),
            opening_date=dt.date(2026, 1, 1),
            purchase_date=dt.date(2025, 6, 1),
        ),
    )
    assert core.cost(asset) == D("25000.00") and asset.cost_source == "owner_entered"
    assert JournalEntry.objects.filter(kind="opening_balance").exists()


def test_gold_is_redirected(actor: Any, audit: Any) -> None:
    with pytest.raises(Problem) as err:
        register.register(actor, audit, new(mode="warranty_only", name="Gold necklace"))
    assert err.value.code == "gold_belongs_in_investments"


def test_bought_for_someone_else_defaults_zero_responsibility(
    actor: Any, audit: Any, household: Any
) -> None:
    import uuid

    other = uuid.uuid4()
    from pfm.identity.infrastructure.models import Person

    person = Person.objects.create(display_name="Mother")
    asset = register.register(
        actor, audit, new(mode="warranty_only", acquired_for_person_id=person.id)
    )
    shares = {s.person_id: s for s in core.shares_of(asset)}
    assert shares[person.id].legal_pct == 100 and shares[person.id].responsibility_pct == 0
    _ = other


def test_registration_leaves_net_worth_unchanged(actor: Any, audit: Any, spend: Any) -> None:
    _, line = spend("42000.00")

    def total() -> Decimal:
        rows = JournalLine.objects.filter(ledger_account__type__in=["asset", "liability"])
        return sum((r.amount if r.side == "D" else -r.amount) for r in rows) or D(0)

    assert total() == D("-42000.00")  # the bank paid; the money is gone from the accounts
    register.register(actor, audit, new(purchases=[PurchaseInput(line.id)]))
    # the asset now stands at its cost, so net worth is back where it was before the purchase
    assert total() == D(0)
    expenses = JournalLine.objects.filter(ledger_account__type="expense")
    assert sum((r.amount if r.side == "D" else -r.amount) for r in expenses) == D(0)
