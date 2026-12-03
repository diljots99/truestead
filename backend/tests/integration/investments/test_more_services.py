"""Metals and pledges, SGB interest, manual holdings, reports, cash legs, identifiers, tasks."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.common.problems import Problem
from pfm.investments.application import (
    cash_legs,
    errors,
    identifiers,
    manual_holdings,
    metals,
    public,
    reports,
    sgb,
    shares,
)
from pfm.investments.application import transactions as txns
from pfm.investments.domain import cashflows, valuation_rules
from pfm.investments.infrastructure import tasks

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


@pytest.fixture
def item(actor: Any, audit: Any, people: dict[str, Any]) -> Any:
    return metals.create_item(
        actor,
        audit,
        metal="gold",
        description="Gold bangles",
        weight_grams=dec("20"),
        purity="22K",
        holders=[(people["owner"], dec(100), None)],
        effective_from=D(2024, 1, 1),
        purchase_date=D(2024, 1, 2),
        cost=dec("100000"),
        making_charges=dec("5000"),
    )


def test_metal_item_validation(actor, audit, people):
    holders = [(people["owner"], dec(100), None)]
    kw = {"description": "x", "purity": "22K", "holders": holders, "effective_from": D(2024, 1, 1)}
    with pytest.raises(errors.InvalidHolding):
        metals.create_item(actor, audit, metal="copper", weight_grams=dec("1"), **kw)
    with pytest.raises(errors.InvalidHolding):
        metals.create_item(actor, audit, metal="gold", weight_grams=dec("0"), **kw)
    with pytest.raises(errors.InvalidHolding):
        metals.create_item(
            actor,
            audit,
            metal="gold",
            weight_grams=dec("1"),
            cost=dec("10"),
            making_charges=dec("20"),
            **kw,
        )


def test_pledged_item_cannot_be_sold_until_released(actor, audit, item):
    class Loans:
        def loan_summary(self, loan_id: Any) -> dict[str, str]:
            return {"id": str(loan_id)}

    from pfm.investments.application import ports

    loan = __import__("uuid").uuid4()
    ports.set_loans(Loans())
    try:
        metals.pledge(audit, item, loan, D(2024, 2, 1))
        assert metals.is_pledged(item)
        assert metals.pledge_status(loan) == [item.id]
        with pytest.raises(errors.ItemPledged):
            metals.pledge(audit, item, loan, D(2024, 2, 2))
        with pytest.raises(errors.ItemPledged):
            metals.sell(actor, audit, item, D(2024, 3, 1), dec("120000"))
        assert metals.release_pledge(audit, loan, D(2024, 4, 1)) == 1
        assert not metals.is_pledged(item)
        with pytest.raises(errors.InvalidHolding):
            metals.release(audit, item, D(2024, 4, 2))
        sold = metals.sell(actor, audit, item, D(2024, 5, 1), dec("120000"))
        assert sold.sold_at == D(2024, 5, 1)
        with pytest.raises(errors.InvalidHolding):
            metals.sell(actor, audit, item, D(2024, 5, 2), dec("1"))
        ids = metals.pledge_items(audit, loan, [], D(2024, 6, 1))
        assert ids == []
    finally:
        ports.set_loans(ports.FakeLoans())


def test_pledge_refused_for_an_unknown_loan(audit, item):
    from pfm.investments.application import ports

    class NoLoans:
        def loan_summary(self, loan_id: Any) -> None:
            return None

    ports.set_loans(NoLoans())
    try:
        with pytest.raises(errors.InvalidHolding):
            metals.pledge(audit, item, __import__("uuid").uuid4(), D(2024, 2, 1))
    finally:
        ports.set_loans(ports.FakeLoans())


def test_manual_holding_with_owner_estimate_is_labelled(actor, audit, people):
    holding = manual_holdings.create(
        actor,
        audit,
        kind="unlisted_share",
        name="Unlisted Co",
        holders=[(people["owner"], dec(100), None)],
        effective_from=D(2024, 1, 1),
    )
    row = manual_holdings.owner_valuation(audit, holding, D(2024, 6, 1), dec("5000"), "last round")
    assert row.source_kind == "owner_estimate"


def test_sgb_expected_interest_and_credit_match(actor, audit, make_holding, make_instrument):
    series = make_instrument(
        kind="sgb_series",
        identifier_type="isin",
        identifier="IN0000000001",
        issue_date=D(2024, 1, 15),
        issue_price=dec("6000"),
        interest_rate_pct=dec("2.5"),
        maturity_date=D(2032, 1, 15),
    )
    holding = make_holding(kind="sgb", instrument_id=series.id, display_name="SGB")
    txns.record(
        actor,
        audit,
        holding,
        txns.TxnInput("purchase", D(2024, 1, 15), quantity=dec("10"), price=dec("6000")),
    )
    due = sgb.expected(holding, D(2025, 2, 1))
    assert [d.due_on for d in due] == [D(2024, 7, 15), D(2025, 1, 15)]
    assert due[0].amount == dec("750.0000")  # 10 x 6000 x 2.5% / 2
    assert sgb.match_credit(actor, audit, holding, D(2024, 7, 16), dec("750")) is not None
    assert sgb.match_credit(actor, audit, holding, D(2024, 7, 16), dec("751")) is None


def test_sgb_needs_its_terms(make_holding):
    with pytest.raises(errors.InvalidTransaction):
        sgb.terms_of(make_holding())


def test_reports_cover_gains_income_and_contributions(actor, audit, make_holding, buy, sell):
    holding = make_holding()
    buy(holding, D(2024, 4, 5), "10", "100")
    sell(holding, D(2024, 9, 1), "4", "150")
    txns.record(
        actor,
        audit,
        holding,
        txns.TxnInput("dividend_payout", D(2024, 10, 1), gross_amount=dec("50")),
    )
    gains = reports.realised_gains(2024)
    assert gains[0]["gain"] == "200.0000"
    assert reports.realised_gains(2023) == []
    assert reports.income_summary(2024)
    assert reports.foreign_asset_statement(2024) == []
    assert reports.section_80c_contributions(2024) == []
    ppf = make_holding(kind="ppf", instrument_id=None, display_name="PPF A")
    txns.record(
        actor,
        audit,
        ppf,
        txns.TxnInput("contribution_employee", D(2024, 5, 1), gross_amount=dec("1000")),
    )
    assert reports.section_80c_contributions(2024)[0]["amount"] == "1000.0000"
    assert reports.fy_bounds(2024) == (D(2024, 4, 1), D(2025, 3, 31))


def test_public_facade(actor, audit, make_holding, buy):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "100")
    assert public.holding_valuations(actor, D(2024, 6, 1)) is not None
    assert public.retirement_totals(actor, D(2024, 6, 1)) is not None
    assert public.allocation(actor, D(2024, 6, 1)) is not None
    assert public.sip_status(D(2024, 6, 1)) == []
    assert public.returns_for(actor, "portfolio", None, "all", D(2024, 6, 1)) is not None


def test_cash_leg_proposals_and_untracked_funding(actor, audit, make_holding, buy):
    holding = make_holding()
    row = buy(holding, D(2024, 1, 2), "10", "100")
    assert row.cash_leg_status == "pending_match"
    assert [p.transaction.id for p in cash_legs.proposals(actor)] == [row.id]
    assert cash_legs.auto_link(actor, audit) == 0  # no bank line to match
    funded = cash_legs.fund_untracked(actor, audit, row)
    assert funded.cash_leg_status == "funded_untracked"
    with pytest.raises(errors.InvalidTransaction):
        cash_legs.fund_untracked(actor, audit, funded)
    with pytest.raises(errors.InvalidTransaction):
        cash_legs.undo(actor, audit, funded)
    assert cash_legs.unmatched_older_than(0) == []


def test_identifier_reveal_and_blind_index(actor, audit, make_holding):
    holding = make_holding(identifier="9876543210", identifier_kind="folio")
    assert holding.account_ref_last4 == "3210"
    value, _ = identifiers.reveal(actor, audit, holding)
    assert value == "9876543210"
    assert identifiers.find_by_identifier("9876543210") == [holding.id]
    assert identifiers.find_by_identifier("0000") == []
    bare = make_holding(display_name="No id")
    with pytest.raises(errors.InvalidHolding):
        identifiers.reveal(actor, audit, bare)


def test_holders_guard_blocks_deactivating_a_holder(make_holding, people):
    holding = make_holding()
    assert "Sample Fund folio" in (shares.holders_guard(people["owner"]) or "")
    assert shares.holders_guard(people["spouse"]) is None
    assert holding


def test_nightly_task_counts_nothing_when_all_settled(household):
    assert tasks.nightly_for(str(household["tenant"].id)) == 0
    assert tasks.nightly() == 0


def test_valuation_rules_and_cashflow_classes():
    bond = valuation_rules.bond_value(dec("1000"), dec("2"), dec("8"), D(2024, 1, 1), D(2024, 7, 1))
    assert bond.amount is not None and bond.amount > dec("2000")
    steps = [valuation_rules.RateStep(D(2023, 1, 1), dec("7"))]
    po = valuation_rules.post_office_value(
        dec("1000"), D(2023, 4, 1), D(2024, 4, 1), steps, "annual", "v1"
    )
    assert po.amount is not None and po.amount > dec("1000")
    assert valuation_rules.p2p_value(None, dec("0"), D(2024, 1, 1)).amount is None
    assert valuation_rules.p2p_value(dec("500"), dec("700"), D(2024, 1, 1)).amount == dec("0.00")
    assert valuation_rules.at_cost(None, D(2024, 1, 1)).amount is None
    assert valuation_rules.at_cost(dec("10"), D(2024, 1, 1)).amount == dec("10.00")
    assert cashflows.classify("purchase") == -1
    assert cashflows.classify("sale") == 1
    assert cashflows.classify("interest_credit", True) == 1
    assert cashflows.classify("split") == 0
    with pytest.raises(ValueError):
        cashflows.classify("nonsense")
    assert len(cashflows.flows_for("dividend_reinvest", D(2024, 1, 1), dec("5"))) == 2
    assert cashflows.flows_for("split", D(2024, 1, 1), dec("5")) == []


def test_problem_type_is_used_for_errors():
    assert issubclass(errors.InvalidHolding, Problem)
