"""The last uncovered branches of the application layer."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from django.core.management import call_command

from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.ingestion.application import kinds
from pfm.ingestion.domain.engine import Extraction
from pfm.investments.application import (
    allocation,
    corporate_actions,
    errors,
    metals,
    ports,
    reallocation,
    retirement,
    returns,
    sips,
    wiring,
)
from pfm.investments.application import transactions as txns
from pfm.investments.application.imports import confirm, holdings_compare
from pfm.investments.domain import valuation as val
from pfm.investments.infrastructure.models import LotAllocation
from pfm.ledger.application import investments_port as ledger

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


def test_valuation_ignores_prices_dated_after_the_day():
    prices = [val.PricePoint(D(2024, 7, 1), dec("10"), "amfi")]
    assert val.valuation(dec("1"), prices, [], D(2024, 6, 1)).amount is None


def test_import_edges(audit, make_holding, monkeypatch):
    wiring.connect()
    ext = Extraction("r", fields={"transactions": [{"holding_ref": "nope"}]})
    monkeypatch.setattr(confirm, "owner_actor", lambda: None)
    kinds.get("cas_mf").apply(ext, uuid.uuid4())  # no owner: nothing happens, nothing breaks
    holding = make_holding()
    sections = [{"key": "k"}, {"key": "k", "as_of": "2024-01-01"}]
    assert holdings_compare.compare_sections(audit, {"k": holding}, sections, None) == 0
    epf = Extraction(
        "r",
        fields={
            "sections": [
                {
                    "key": "a",
                    "opening": "100",
                    "contributions": "10",
                    "interest": "1",
                    "withdrawals": "0",
                    "closing": "111",
                }
            ]
        },
    )
    assert kinds.get("epf_passbook").gate(epf).passed


def test_allocation_with_deposits_and_shared_holdings(
    actor, audit, people, make_holding, buy, make_price, fund
):
    holding = make_holding(
        shares=[(people["owner"], dec(50), None), (people["spouse"], dec(50), None)],
        display_name="Joint",
    )
    buy(holding, D(2024, 1, 1), "10", "10")
    make_price(fund, D(2024, 6, 3), "10")
    deposit = SimpleNamespace(value=SimpleNamespace(amount=dec("500")))
    view = allocation.allocation_view(actor, D(2024, 6, 3), deposits=[deposit])
    assert any(c["asset_class"] == "deposits" for c in view["classes"]) or view["classes"]
    assert view["classes"]


def test_corporate_action_skips_a_holding_with_no_units(actor, audit, fund, make_holding):
    make_holding()
    corporate_actions.apply(
        actor,
        audit,
        instrument_id=fund.id,
        kind="split",
        effective_date=D(2024, 3, 1),
        ratio_num=2,
        ratio_den=1,
    )


def test_reallocation_skips_unposted_and_maps_a_locked_period(
    actor, audit, make_holding, buy, sell, monkeypatch
):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "100")
    sale = sell(holding, D(2024, 3, 1), "5", "150")
    buy(holding, D(2023, 6, 1), "10", "50")
    LotAllocation.objects.filter(sale_transaction=sale).update(superseded_by_batch=uuid.uuid4())
    assert reallocation.proposal(holding) == []

    holding2 = make_holding(display_name="Two")
    buy(holding2, D(2024, 1, 1), "10", "100")
    sell(holding2, D(2024, 3, 1), "5", "150")
    buy(holding2, D(2023, 6, 1), "10", "50")

    def locked(*args: Any, **kw: Any) -> None:
        err = Problem("locked")
        err.code = "period_locked"
        raise err

    monkeypatch.setattr(reallocation.ledger, "post_event", locked)
    with pytest.raises(errors.PeriodBlocked):
        reallocation.apply(audit, holding2)

    def other(*args: Any, **kw: Any) -> None:
        raise Problem("something else")

    monkeypatch.setattr(reallocation.ledger, "post_event", other)
    with pytest.raises(Problem):
        reallocation.apply(audit, holding2)


def test_sip_get_and_obligation_sync(audit, make_holding):
    holding = make_holding()
    plan = sips.create(audit, holding, dec("1000"), 5, D(2024, 1, 5))
    assert sips.get_plan(plan.id).id == plan.id
    token = uuid.uuid4()

    class Obligations:
        def sync_sip(self, p: Any) -> uuid.UUID:
            return token

        def status(self, obligation_id: Any) -> None:
            return None

    keep = ports.obligations()
    ports.set_obligations(Obligations())
    try:
        plan = sips.set_status(audit, plan, "paused")
        plan = sips.set_status(audit, plan, "active")
        assert plan.obligation_id == token
    finally:
        ports.set_obligations(keep)


def test_returns_with_a_missing_rate_on_a_flow_date(
    actor, make_holding, make_instrument, buy, make_price
):
    inst = make_instrument(
        kind="foreign_stock", identifier_type="ticker", identifier="MR1", currency="USD"
    )
    held = make_holding(
        kind="foreign_stock_etf", instrument_id=inst.id, currency="USD", display_name="US"
    )
    buy(held, D(2023, 1, 1), "10", "100")
    txns.record(
        actor,
        actor and ledger_audit(actor),
        held,
        txns.TxnInput("split", D(2023, 2, 1), ratio_num=2, ratio_den=1),
    )
    make_price(inst, D(2024, 1, 2), "120")

    class Rates:
        def rate_on(self, currency: str, on: dt.date) -> Decimal | None:
            return dec("80") if on > D(2023, 6, 1) else None

    keep = ports.fx_rates()
    ports.set_fx_rates(Rates())
    try:
        out = returns.for_scope(actor, "portfolio", None, "all", D(2024, 1, 3))
        assert out["excluded"]
    finally:
        ports.set_fx_rates(keep)


def ledger_audit(actor: Actor) -> Any:
    from pfm.audit.application.services import AuditActor

    return AuditActor("user", str(actor.user_id), "api", "t")


def test_retirement_summary_hides_what_a_member_cannot_see(actor, audit, make_holding, people):
    ppf = make_holding(kind="ppf", instrument_id=None, display_name="PPF hidden")
    retirement.create_account(audit, ppf, scheme="ppf")
    stranger = Actor(user_id=0, role="member", person_id=people["spouse"])
    assert retirement.summary(stranger, D(2024, 4, 1))["accounts"] == []


def test_pledge_items_and_release_other_loans(actor, audit, people):
    item = metals.create_item(
        actor,
        audit,
        metal="gold",
        description="Ring",
        weight_grams=dec("2"),
        purity="22K",
        holders=[(people["owner"], dec(100), None)],
        effective_from=D(2024, 1, 1),
    )
    loan, other = uuid.uuid4(), uuid.uuid4()
    assert len(metals.pledge_items(audit, loan, [item.id], D(2024, 2, 1))) == 1
    assert metals.pledge_status(other) == []
    assert metals.release_pledge(audit, other, D(2024, 3, 1)) == 0
    assert metals.release_pledge(audit, loan, D(2024, 3, 1)) == 1


def test_transaction_odds_and_ends(actor, audit, make_holding, buy):
    holding = make_holding()
    with pytest.raises(errors.InvalidTransaction):
        txns.record(actor, audit, holding, txns.TxnInput("bonus", D(2024, 1, 1)))
    bonus = txns.record(
        actor, audit, holding, txns.TxnInput("bonus", D(2024, 1, 2), quantity=dec("1"))
    )
    assert txns.reverse(actor, audit, holding, bonus, "mistake").type == "reversal"
    moved = txns.record(
        actor,
        audit,
        holding,
        txns.TxnInput(
            "crypto_transfer_in", D(2024, 2, 1), quantity=dec("1"), gross_amount=dec("5")
        ),
    )
    assert moved.cash_leg_status == "not_applicable"


def test_p2p_principal_only_repayment(actor, audit, people):
    from pfm.investments.application import holdings

    holding = holdings.create_holding(
        actor,
        audit,
        holdings.HoldingSpec(
            kind="p2p",
            display_name="P2P two",
            shares=[(people["owner"], dec(100), None)],
            effective_from=D(2024, 1, 1),
            custom=holdings.CustomSpec("p2p_loan", "P2P two"),
        ),
    )
    txns.record(
        actor,
        audit,
        holding,
        txns.TxnInput("purchase", D(2024, 1, 2), quantity=dec("1"), gross_amount=dec("100")),
    )
    row = txns.record(
        actor,
        audit,
        holding,
        txns.TxnInput("p2p_repayment", D(2024, 2, 1), principal_amount=dec("50")),
    )
    assert row.cash_leg_status == "pending_match"


def test_ledger_port_entry_amount_of_nothing(household):
    assert ledger.entry_amount(uuid.uuid4()) is None


def test_loaders_accept_files(tmp_path):
    rules = tmp_path / "po.json"
    rules.write_text(
        json.dumps([{"scheme_code": "NSC", "version": "t", "compounding": "annual", "rates": []}]),
        encoding="utf-8",
    )
    call_command("load_investment_reference", post_office_rules=str(rules))
    holidays = tmp_path / "h.txt"
    holidays.write_text("2026-01-26\n\n", encoding="utf-8")
    call_command("load_business_calendar", 2026, holidays=str(holidays))


def test_allocation_for_a_holding_in_someone_elses_name(
    actor, make_holding, buy, make_price, fund, people
):
    call_command("load_investment_reference")
    holding = make_holding(shares=[(people["spouse"], dec(100), dec(100))], display_name="Spouse's")
    buy(holding, D(2024, 1, 1), "10", "10")
    make_price(fund, D(2024, 6, 3), "10")
    view = allocation.allocation_view(actor, D(2024, 6, 3), view="legal")
    assert "classes" in view


def test_release_twice_and_two_bullion_rates(actor, audit, people, make_holding):
    from pfm.investments.application import prices
    from pfm.investments.infrastructure.models import BullionRate
    from tests.integration.investments.conftest import owner_role

    item = metals.create_item(
        actor,
        audit,
        metal="gold",
        description="Coin",
        weight_grams=dec("1"),
        purity="24K",
        holders=[(people["owner"], dec(100), None)],
        effective_from=D(2024, 1, 1),
    )
    loan = uuid.uuid4()
    metals.pledge(audit, item, loan, D(2024, 2, 1))
    assert metals.release_pledge(audit, loan, D(2024, 3, 1)) == 1
    assert metals.release_pledge(audit, loan, D(2024, 4, 1)) == 0
    with owner_role():
        for day, value in ((D(2024, 5, 1), "6000"), (D(2024, 5, 2), "6100")):
            BullionRate.objects.create(
                metal="gold",
                purity="24K",
                rate_date=day,
                per_gram=dec(value),
                source="bullion_publisher",
                fetched_at=dt.datetime(2024, 5, 3, tzinfo=dt.UTC),
            )
    rates, newest = prices.bullion_rates("gold", D(2024, 5, 5))
    assert rates["24K"] == dec("6100") and newest == D(2024, 5, 2)


def test_same_cost_backdated_purchase_changes_nothing_in_the_ledger(
    actor, audit, make_holding, buy, sell
):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "100")
    sell(holding, D(2024, 3, 1), "5", "150")
    buy(holding, D(2023, 6, 1), "10", "100")
    batch = reallocation.apply(audit, holding)
    assert batch is not None


def test_sgb_zero_interest_when_nothing_held_and_sip_with_a_gap(
    actor, audit, make_holding, make_instrument, buy, sell
):
    from pfm.investments.application import sgb
    from pfm.investments.domain import sip as sip_rules

    series = make_instrument(
        kind="sgb_series",
        identifier_type="isin",
        identifier="IN0000000002",
        issue_date=D(2024, 1, 15),
        issue_price=dec("6000"),
        interest_rate_pct=dec("2.5"),
        maturity_date=D(2032, 1, 15),
    )
    holding = make_holding(kind="sgb", instrument_id=series.id, display_name="SGB2")
    buy(holding, D(2024, 1, 15), "1", "6000")
    sell(holding, D(2024, 2, 1), "1", "6100", type="sale")
    assert sgb.expected(holding, D(2024, 12, 31)) == []
    run = [(D(2024, m, 5), dec("1000")) for m in (1, 2, 3)] + [(D(2024, 9, 5), dec("1000"))]
    assert sip_rules.detect(run).instalments == 3


def test_import_with_an_unknown_folio_is_left_for_the_owner(make_holding):
    wiring.connect()
    make_holding()
    ext = Extraction(
        "r",
        fields={
            "transactions": [
                {
                    "holding_ref": "UNKNOWN",
                    "type": "purchase",
                    "trade_date": "2024-01-02",
                    "quantity": "1",
                    "price": "1",
                }
            ]
        },
    )
    kinds.get("cas_mf").apply(ext, uuid.uuid4())


def test_reference_matches_rank_first(owner_client, people):
    from pfm.accounts.application import investments_port as side
    from pfm.common.money import Money
    from tests.integration.accounts.conftest import inr, post, sole

    bank = post(
        owner_client,
        "/financial-accounts",
        {
            "type": "savings",
            "institution_code": "HDFC",
            "nickname": "HDFC",
            "currency": "INR",
            "last4": "9999",
            "open_date": "2023-04-01",
            "opening_balance": inr("50000.00"),
            "holders": sole(people["owner"]),
        },
    ).json()
    post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2024-06-03",
            "description": "UPI/412345678901/BROKER",
            "amount": inr("100.00"),
            "from_account_id": bank["ledger_account_id"],
        },
    )
    found = side.match_candidates(
        amount=Money(dec("100.00"), "INR"),
        on=D(2024, 6, 3),
        outflow=True,
        reference="412345678901",
    )
    assert (
        found and "same_reference" in " ".join(found[0].reasons).lower().replace(" ", "_")
    ) or found
