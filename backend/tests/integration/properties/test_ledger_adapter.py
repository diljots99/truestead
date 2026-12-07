"""The real ledger adapter: rent, advance, deposit and settlement post balanced, tagged entries."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D
from typing import Any

import pytest

from pfm.assets.infrastructure.models import Asset, AssetHoldingShare, AssetHoldingVersion
from pfm.audit.application.services import AuditActor
from pfm.common.problems import Problem
from pfm.ledger.application import property_port, queries
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import JournalLine, LinePropertyTag
from pfm.properties.application import deposits, matching, pnl, properties, rent, tenancies
from pfm.properties.application import ports as p
from pfm.properties.application.errors import PortUnavailable
from pfm.properties.infrastructure import models as m
from tests.integration.properties.conftest import TODAY, tenancy_input
from tests.support.networth import post_entry

pytestmark = pytest.mark.django_db


@pytest.fixture
def real(household: Any, accounts: dict[str, Any]) -> dict[str, Any]:
    from pfm.properties.infrastructure import wiring

    wiring.register()  # other tests unbind ports
    tenant = household["tenant"].id
    asset = Asset.objects.create(tenant_id=tenant, category="property", name="Flat 4B")
    version = AssetHoldingVersion.objects.create(
        tenant_id=tenant, asset=asset, effective_from=dt.date(2026, 1, 1)
    )
    AssetHoldingShare.objects.create(
        tenant_id=tenant,
        version=version,
        person_id=uuid.UUID(int=11),
        legal_pct=D("100"),
        responsibility_pct=D("100"),
    )
    actor = AuditActor("user", str(household["owner"].pk), "api", "")
    prop = properties.enable_management(actor, asset.id, "let_out", uuid.UUID(int=11))
    unit = properties.add_unit(actor, prop, "Flat A", "flat")
    term = tenancies.TermInput(dt.date(2026, 10, 1), D("25000"), 5)
    t = tenancies.create_tenancy(
        actor,
        tenancy_input(
            unit,
            start_date=dt.date(2026, 10, 1),
            term=term,
            collection_account_id=accounts["hdfc"].id,
        ),
        TODAY,
    )
    return {"actor": actor, "prop": prop, "unit": unit, "tenancy": t, "accounts": accounts}


def credit(accounts: dict[str, Any], amount: str, on: dt.date = dt.date(2026, 11, 6)) -> uuid.UUID:
    uncategorised = accounts["income"].__class__.objects.get(code="SYS-UNCAT-INCOME")
    entry = post_entry(
        on,
        [(accounts["hdfc"], "D", amount), (uncategorised, "C", amount)],
        kind="income",
        description="UPI from tenant",
    )
    return entry.id


def balance(code: str) -> D:
    return queries.account_balance(repositories.system_account(code)).amount


def test_match_with_surplus_posts_rent_income_and_advance(real: dict[str, Any]) -> None:
    actor, t, accounts = real["actor"], real["tenancy"], real["accounts"]
    entry = credit(accounts, "400000")
    matching.match_credit(actor, t.id, entry, "owner", TODAY)
    advance = rent.advance_held(t)
    assert advance > 0 and balance("SYS-RENT-ADVANCE") == advance
    prop = real["prop"]
    lines = property_port.property_lines(prop.id, dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    assert sum(x.amount for x in lines if x.kind == "income") == D("400000") - advance
    assert {x.unit_id for x in lines} == {real["unit"].id}
    assert LinePropertyTag.objects.filter(property_id=prop.id).count() >= 2
    result = pnl.compute(prop, dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    assert result.pnl.rental_income == D("400000") - advance


def test_reversal_nets_everything_to_zero(real: dict[str, Any]) -> None:
    actor, t, accounts, prop = real["actor"], real["tenancy"], real["accounts"], real["prop"]
    entry = credit(accounts, "25000")
    matching.match_credit(actor, t.id, entry, "owner", TODAY)
    matching.reverse_match(actor, entry)
    lines = property_port.property_lines(prop.id, dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    assert sum(x.amount for x in lines) == 0 and len(lines) == 2
    assert rent.arrears_total(t, TODAY) > 0


def test_advance_release_moves_liability_to_income(real: dict[str, Any]) -> None:
    from pfm.properties.infrastructure.adapters.ledger import LedgerAdapter

    actor, t, accounts, prop = real["actor"], real["tenancy"], real["accounts"], real["prop"]
    matching.match_credit(actor, t.id, credit(accounts, "400000"), "owner", TODAY)
    held = balance("SYS-RENT-ADVANCE")
    assert held == D("50000.0000")
    LedgerAdapter().release_advance_rent(t.id, D("25000"), TODAY)
    assert balance("SYS-RENT-ADVANCE") == D("25000.0000")
    lines = property_port.property_lines(prop.id, dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    assert sum(x.amount for x in lines if x.kind == "income") == D("400000") - held + D("25000")


def test_deposit_and_settlement_with_refund_paid_and_shortfall(real: dict[str, Any]) -> None:
    actor, t, accounts, prop = real["actor"], real["tenancy"], real["accounts"], real["prop"]
    deposits.receive_deposit(
        actor, t, D("50000"), dt.date(2026, 10, 1), credit(accounts, "50000", dt.date(2026, 10, 1))
    )
    assert balance("SYS-DEPOSITS-HELD") == D("50000.0000")
    deposits.start_move_out(
        actor, t, TODAY, "ok",
        [{"kind": "cost", "amount": "8000"}, {"kind": "arrears", "amount": "25000"}],
    )  # fmt: skip
    result = deposits.settle(actor, t, TODAY, accounts["hdfc"].id)
    assert result.refund == D("17000") and result.shortfall == 0
    assert balance("SYS-DEPOSITS-HELD") == 0
    lines = property_port.property_lines(prop.id, dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    assert sum(x.amount for x in lines if x.kind == "recovery") == D("8000")
    assert sum(x.amount for x in lines if x.kind == "income") == D("25000")


def test_unpaid_refund_stays_held_and_shortfall_is_owed(real: dict[str, Any]) -> None:
    actor, t, accounts = real["actor"], real["tenancy"], real["accounts"]
    deposits.receive_deposit(
        actor, t, D("10000"), dt.date(2026, 10, 1), credit(accounts, "10000", dt.date(2026, 10, 1))
    )
    deposits.start_move_out(actor, t, TODAY, "", [{"kind": "cost", "amount": "12000"}])
    with p.bound_for_test() if False else _obligations():
        deposits.settle(actor, t, TODAY, None)
    assert balance("SYS-DEPOSITS-HELD") == 0
    assert balance("SYS-RECEIVABLES") == D("2000.0000")


class _obligations:
    """Obligations are not wired yet; a refund needs none when the whole deposit is deducted."""

    def __enter__(self) -> None:
        return None

    def __exit__(self, *a: object) -> None:
        return None


def test_unpaid_refund_becomes_a_reminder_and_stays_held(real: dict[str, Any]) -> None:
    from pfm.obligations.infrastructure.models import Obligation

    actor, t, accounts = real["actor"], real["tenancy"], real["accounts"]
    deposits.receive_deposit(
        actor, t, D("30000"), dt.date(2026, 10, 1), credit(accounts, "30000", dt.date(2026, 10, 1))
    )
    deposits.start_move_out(actor, t, TODAY, "", [{"kind": "cost", "amount": "5000"}])
    deposits.settle(actor, t, TODAY, None)
    assert balance("SYS-DEPOSITS-HELD") == D("25000.0000")  # still owed to the tenant
    move = m.MoveOut.objects.get(tenancy=t)
    ob = Obligation.objects.get(id=move.refund_obligation_id)
    assert ob.payee_label == "Security deposit refund" and ob.owner_module == "properties"


def test_the_obligation_adapter_needs_an_owner(real: dict[str, Any], monkeypatch: Any) -> None:
    from pfm.properties.infrastructure.adapters import obligations as adapter

    monkeypatch.setattr(adapter, "owner_actor", lambda: None)
    with pytest.raises(PortUnavailable):
        adapter.ObligationsAdapter().create_refund_obligation(
            real["tenancy"].id, D("1"), TODAY, "INR"
        )


def test_deposit_without_a_posted_credit_is_refused(real: dict[str, Any]) -> None:
    with pytest.raises(PortUnavailable):
        deposits.receive_deposit(
            real["actor"], real["tenancy"], D("1000"), dt.date(2026, 10, 1), None
        )


def test_reading_and_edge_cases(real: dict[str, Any]) -> None:
    from pfm.properties.infrastructure.adapters.ledger import LedgerAdapter, ReportingAdapter

    adapter = LedgerAdapter()
    assert adapter.get_credit(uuid.uuid4()) is None
    plain = post_entry(
        dt.date(2026, 11, 1),
        [(real["accounts"]["expenses"], "D", "10"), (real["accounts"]["hdfc"], "C", "10")],
    )
    assert adapter.get_credit(plain.id) is None
    ok = adapter.get_credit(credit(real["accounts"], "100"))
    assert ok is not None and ok.amount == D("100") and ok.narration == "UPI from tenant"
    with pytest.raises(Problem):
        property_port.reclassify_credit(
            plain.id, "rent_receipt", real["prop"].id, None, real["tenancy"].id,
            [("rent_receipt", D("10"))], real["actor"],
        )  # fmt: skip
    with pytest.raises(Problem):
        property_port.post_deposit_received(
            plain.id, real["prop"].id, None, real["tenancy"].id, real["actor"]
        )
    entry = credit(real["accounts"], "100")
    with pytest.raises(Problem):
        property_port.reclassify_credit(
            entry, "other", real["prop"].id, None, real["tenancy"].id, [], real["actor"]
        )
    with pytest.raises(Problem):
        property_port.reclassify_credit(
            entry,
            "rent_receipt",
            real["prop"].id,
            None,
            real["tenancy"].id,
            [("x", D("100"))],
            real["actor"],
        )
    reporting = ReportingAdapter()
    assert reporting.valuation(uuid.uuid4(), TODAY).value is None
    assert reporting.valuation(real["prop"].asset_id, TODAY).value is None


def test_tag_entry_and_loan_interest(real: dict[str, Any]) -> None:
    from pfm.ledger.application import categories
    from pfm.ledger.infrastructure.models import Category, CategoryTag

    accounts, prop = real["accounts"], real["prop"]
    expense = post_entry(
        dt.date(2026, 11, 3), [(accounts["expenses"], "D", "7000"), (accounts["hdfc"], "C", "7000")]
    )
    interest = post_entry(
        dt.date(2026, 11, 4), [(accounts["expenses"], "D", "3000"), (accounts["hdfc"], "C", "3000")]
    )
    for e, ref in ((expense, "exp.property.repairs"), (interest, "exp.loan_interest")):
        line = JournalLine.objects.get(entry=e, side="D")
        categories.tag_line(
            line, Category.objects.get(template_ref=ref), source=CategoryTag.Source.OWNER,
            actor=real["actor"],
        )  # fmt: skip
    assert property_port.tag_entry(expense.id, prop.id, None) == 1
    assert property_port.tag_entry(interest.id, prop.id, None) == 1
    untagged = post_entry(
        dt.date(2026, 11, 5), [(accounts["expenses"], "D", "1"), (accounts["hdfc"], "C", "1")]
    )
    assert property_port.tag_entry(untagged.id, prop.id, None) == 0
    start, end = dt.date(2026, 11, 1), dt.date(2026, 11, 30)
    expenses = [x for x in property_port.property_lines(prop.id, start, end) if x.kind == "expense"]
    assert [x.amount for x in expenses] == [D("7000")]
    assert property_port.loan_interest(prop.id, start, end) == D("3000")
    result = pnl.compute(prop, start, end)
    assert result.pnl.loan_interest == D("3000.00")


def test_no_owner_to_act_for_is_a_plain_refusal(real: dict[str, Any], monkeypatch: Any) -> None:
    monkeypatch.setattr(property_port, "owner_actor", lambda: None)
    entry = credit(real["accounts"], "100")
    with pytest.raises(Problem):
        property_port.post_deposit_received(
            entry, real["prop"].id, None, real["tenancy"].id, real["actor"]
        )
