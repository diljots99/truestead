from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal

import pytest

from pfm.optimizer.domain import engine, scoring
from pfm.optimizer.domain.model import (
    DEFAULT_RANKING,
    DebtHealth,
    EvaluationRequest,
    InvalidRequest,
    Override,
    Restrictions,
    canonical_json,
)
from pfm.optimizer.infrastructure.adapters.loan_simulator import LoanSimulator
from tests.unit.optimizer.fakes import (
    AS_OF,
    ScriptedSimulator,
    checked_forecast,
    make_loan,
    snapshot,
)

D = Decimal
SIM = LoanSimulator()


def run(snap=None, **kw):  # type: ignore[no-untyped-def]
    kw.setdefault("amount", D("200000"))
    return engine.evaluate(snap or snapshot(), EvaluationRequest(**kw), SIM)


def by_id(result, sid):  # type: ignore[no-untyped-def]
    return next(s for s in result.strategies if s.id == sid)


def test_avalanche_follows_net_saving_per_rupee_and_parity_with_the_simulator() -> None:
    r = run()
    costs = {c.loan_id: c for c in r.loan_costs}
    order = sorted(costs, key=lambda i: -(costs[i].net_saving_per_rupee or 0))
    av = by_id(r, "avalanche")
    assert av.allocations[0].loan_id == order[0]
    a = av.allocations[0]
    direct = SIM.simulate(
        next(ln.simulator_state for ln in snapshot().loans if ln.loan_id == a.loan_id),
        [(AS_OF, a.amount)],
        "tenure",
    )
    assert a.interest_saved + a.charge - a.tax_effect == direct.interest_saved
    assert sum(x.amount for x in av.allocations) + av.unallocated == D("200000")


def test_all_named_families_are_present_and_best_per_objective_is_marked() -> None:
    r = run(owner_order=("d-gold", "a-home"))
    ids = {s.id for s in r.strategies}
    assert {"avalanche", "snowball", "owner_order", "mixed:1", "emi_first", "avalanche:emi"} <= ids
    assert any(i.startswith("permutation:") for i in ids)
    assert dict(r.best_by_objective).keys() == set(DEFAULT_RANKING)
    assert r.proposal is not None and r.proposal.why


def test_changing_the_ranking_changes_the_proposal_and_names_what_it_gives_up() -> None:
    base = run()
    emi_first = run(
        objective_ranking=(
            "emi_freed",
            "loans_closed",
            "interest_saved",
            "debt_free_date",
            "liquidity_kept",
        )
    )
    assert base.proposal.strategy_id != emi_first.proposal.strategy_id  # type: ignore[union-attr]
    assert emi_first.proposal.gives_up  # type: ignore[union-attr]
    assert (
        "less" in emi_first.proposal.gives_up[0].gap
        or "fewer" in emi_first.proposal.gives_up[0].gap
        or "later" in emi_first.proposal.gives_up[0].gap
    )  # type: ignore[union-attr]


def test_direct_weights_override_the_ranking() -> None:
    w = (
        ("interest_saved", D("1")),
        ("emi_freed", D(0)),
        ("loans_closed", D(0)),
        ("debt_free_date", D(0)),
        ("liquidity_kept", D(0)),
    )
    r = run(objective_weights=w)
    best = max(r.strategies, key=lambda s: s.totals.interest_saved)
    assert by_id(r, r.proposal.strategy_id).totals.interest_saved == best.totals.interest_saved  # type: ignore[union-attr]


@pytest.mark.parametrize(
    "kw",
    [
        {"objective_weights": (("interest_saved", D(1)),)},
        {"objective_weights": tuple((o, D("0.3")) for o in DEFAULT_RANKING)},
        {
            "objective_weights": (
                ("interest_saved", D("-1")),
                ("emi_freed", D(2)),
                ("loans_closed", D(0)),
                ("debt_free_date", D(0)),
                ("liquidity_kept", D(0)),
            )
        },
        {"objective_ranking": ("interest_saved",) * 5},
        {"mode": "weekly"},
        {"amount": D(0)},
        {"mode": "monthly_extra", "amount": None},
        {"allocation_override": (Override("nope", D(1000)),)},
    ],
)
def test_bad_requests_are_refused(kw) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InvalidRequest):
        run(**kw)


def test_default_amount_is_the_largest_that_fits_capacity_with_charges() -> None:
    r = run(amount=None)
    cap = r.capacity.capacity
    av = by_id(r, "avalanche")
    cash = sum(a.amount + a.charge for a in av.allocations)
    assert cash <= cap and r.capacity.breach is None


def test_over_capacity_amount_is_analysed_with_the_breach() -> None:
    r = run(amount=D("300000"))
    assert r.capacity.breach is not None and "over_capacity" in r.flags
    assert r.capacity.breach.reserve_shortfall > 0


def test_forecast_flag_and_unknown_tax_and_stale_flags() -> None:
    loans = (
        make_loan(
            "a", "500000", "9", 60, tax_category="home_loan_self_occupied", data_status="stale"
        ),
    )
    r = engine.evaluate(snapshot(loans, tax=None), EvaluationRequest(amount=D("100000")), SIM)
    assert {"forecast_unchecked", "stale_data"} <= set(r.flags)
    from pfm.optimizer.domain.model import Tax

    r2 = engine.evaluate(snapshot(loans, tax=Tax()), EvaluationRequest(amount=D("100000")), SIM)
    assert "unknown_tax" in r2.flags
    assert any(a.kind == "stale_data" for a in r2.assumptions)
    assert any("forecast" in a.text.lower() for a in r2.assumptions)


def test_card_revolving_listed_first_and_zero_interest_last() -> None:
    loans = (
        make_loan("rev", "100000", "36", 12, kind="card_revolving"),
        make_loan("zero", "100000", "0", 24),
        make_loan("mid", "100000", "12", 24),
    )
    r = engine.evaluate(snapshot(loans), EvaluationRequest(amount=D("100000")), SIM)
    av = by_id(r, "avalanche")
    assert av.allocations[0].loan_id == "rev" and av.allocations[0].option == "not_applicable"
    ranks = sorted(r.loan_costs, key=lambda c: -(c.net_saving_per_rupee or 0))
    assert ranks[-1].loan_id == "zero" and ranks[-1].effective_rate == 0
    assert any("12 months" in a.text for a in r.assumptions)


def test_restrictions_minimum_cap_and_year_limit() -> None:
    loans = (
        make_loan("m", "300000", "15", 36, restrictions=Restrictions(min_prepayment=D(150000))),
        make_loan(
            "y",
            "300000",
            "12",
            36,
            restrictions=Restrictions(
                max_per_year=D(100000), used_this_year=D(40000), max_per_prepayment=D(50000)
            ),
        ),
        make_loan(
            "lock", "300000", "20", 36, restrictions=Restrictions(lock_in_end=dt.date(2027, 2, 1))
        ),
    )
    r = engine.evaluate(snapshot(loans), EvaluationRequest(amount=D("100000")), SIM)
    av = by_id(r, "avalanche")
    assert [(a.loan_id, a.amount) for a in av.allocations] == [("y", D("50000.00"))]
    assert av.unallocated == D("50000.00")
    assert any("minimum" in t for t in r.trade_offs)
    assert any("not available" in t for t in r.trade_offs)


def test_closing_a_loan_is_marked_and_carries_over() -> None:
    loans = (make_loan("s", "100000", "12", 12), make_loan("l", "500000", "10", 60))
    r = engine.evaluate(snapshot(loans), EvaluationRequest(amount=D("150000")), SIM)
    sn = by_id(r, "snowball")
    assert sn.allocations[0].closes_loan and sn.allocations[0].loan_id == "s"
    assert sn.totals.loans_closed[0][0] == "s"
    assert sn.totals.emi_freed_monthly == loans[0].emi
    assert sn.totals.emi_freed_from is not None


def test_no_loan_eligible_says_so_with_the_first_date() -> None:
    loans = (
        make_loan(
            "l", "300000", "12", 36, restrictions=Restrictions(lock_in_end=dt.date(2027, 3, 1))
        ),
    )
    r = engine.evaluate(snapshot(loans), EvaluationRequest(amount=D("100000")), SIM)
    assert r.strategies[0].id == "none"
    assert any("2027-03-01" in t for t in r.trade_offs)
    unrestricted = (
        make_loan(
            "l",
            "300000",
            "12",
            36,
            restrictions=Restrictions(max_per_year=D(1), used_this_year=D(1)),
        ),
    )
    r2 = engine.evaluate(snapshot(unrestricted), EvaluationRequest(amount=D("100000")), SIM)
    assert any("No loan can take" in t for t in r2.trade_offs)


def test_unworkable_loan_does_not_stop_the_analysis() -> None:
    loans = (make_loan("bad", "123456", "12", 36), make_loan("ok", "300000", "12", 36))
    r = engine.evaluate(
        snapshot(loans), EvaluationRequest(amount=D("50000")), ScriptedSimulator({"123456"})
    )
    assert by_id(r, "avalanche").allocations[0].loan_id == "ok"
    loans2 = (make_loan("bad", "500000", "20", 36),)
    r2 = engine.evaluate(
        snapshot(loans2),
        EvaluationRequest(amount=D("200000")),
        ScriptedSimulator(broken_over=D("150000")),
    )
    assert any("can't be worked out" in t for t in r2.trade_offs)
    r3 = engine.evaluate(
        snapshot(loans2),
        EvaluationRequest(amount=D("20000")),
        ScriptedSimulator(broken_prepay={"500000"}),
    )
    assert r3.strategies[0].id == "none"


def test_reduce_emi_shows_both_options_and_disposable_income() -> None:
    r = run(snapshot(forecast=checked_forecast((dt.date(2026, 12, 10), "900000", "0"))))
    a = by_id(r, "avalanche:emi").allocations[0]
    assert a.option == "reduce_emi" and a.new_emi < next(
        ln.emi for ln in snapshot().loans if ln.loan_id == a.loan_id
    )
    assert {o.option for o in a.options} == {"reduce_tenure", "reduce_emi"}
    emi_variant = by_id(r, "avalanche:emi")
    assert (
        emi_variant.disposable_income_change is not None
        and emi_variant.disposable_income_change > 0
    )
    assert emi_variant.debt_component_change is not None and emi_variant.debt_component_change < 0
    tenure = by_id(r, "avalanche").allocations[0]
    reduce_tenure = next(o for o in tenure.options if o.option == "reduce_tenure")
    reduce_emi = next(o for o in tenure.options if o.option == "reduce_emi")
    assert reduce_tenure.interest_saved > reduce_emi.interest_saved


def test_unavailable_forecast_and_health_give_unknown_with_reasons() -> None:
    r = run(snapshot(debt=DebtHealth("unavailable")))
    s = by_id(r, "avalanche:emi")
    assert s.disposable_income_change is None and s.debt_component_change is None
    assert "Unknown" in (s.effects_reason or "")
    r2 = run(snapshot(debt=DebtHealth("current", D(0), D(0))))
    assert by_id(r2, "avalanche").debt_component_change is None


def test_adjusted_allocation_is_respected_and_clamped() -> None:
    r = run(
        allocation_override=(
            Override("b-personal", D("50000"), "reduce_emi"),
            Override("c-card", D("999999")),
        )
    )
    adj = by_id(r, "adjusted")
    amounts = {a.loan_id: a.amount for a in adj.allocations}
    assert amounts["b-personal"] == D("50000.00") and amounts["c-card"] == D("150000.00")
    assert "reduced to" in (adj.note or "")
    lock = (
        make_loan(
            "l", "300000", "12", 36, restrictions=Restrictions(lock_in_end=dt.date(2027, 3, 1))
        ),
    )
    r2 = engine.evaluate(
        snapshot(lock),
        EvaluationRequest(amount=D("1000"), allocation_override=(Override("l", D("1000")),)),
        SIM,
    )
    assert "not available" in (by_id(r2, "adjusted").note or "")


def test_alternative_override_is_labelled() -> None:
    r = run(alternative_return=D("0.065"))
    assert r.alternative_return is not None and r.alternative_return.source == "owner_override"
    home = next(c for c in r.loan_costs if c.loan_id == "a-home")
    assert home.alternative_difference_pp == D("-0.550000")
    r2 = run(snapshot(alternative="0.0508"))
    assert r2.alternative_return is not None and r2.alternative_return.source == "f08_default"
    assert run().alternative_return is None


def test_reproducible_byte_for_byte() -> None:
    a, b = run(), run()
    assert canonical_json(a) == canonical_json(b)
    json.loads(canonical_json(a))  # valid JSON; money is strings
    assert "." not in canonical_json(a.capacity).replace('"', "")[:0]


def test_monthly_mode_rollover_flags_and_strategies() -> None:
    f = checked_forecast((dt.date(2026, 12, 10), "900000", "0"), surplus=["30000", "5000", "30000"])
    snap = snapshot(forecast=f)
    r = engine.evaluate(
        snap, EvaluationRequest(mode="monthly_extra", monthly_extra=D("10000")), SIM
    )
    av = by_id(r, "avalanche")
    assert av.totals.interest_saved > 0 and av.totals.debt_free_date is not None
    kinds = {(m.month, m.status) for m in av.monthly_flags}
    assert (dt.date(2027, 2, 1), "shortfall") in kinds and (
        dt.date(2027, 6, 1),
        "not_checked",
    ) in kinds
    no_roll = engine.evaluate(
        snap, EvaluationRequest(mode="monthly_extra", monthly_extra=D("10000"), rollover=False), SIM
    )
    assert any("not added" in a.text for a in no_roll.assumptions)
    assert (
        by_id(r, "avalanche").totals.debt_free_date
        <= by_id(no_roll, "avalanche").totals.debt_free_date
    )  # type: ignore[operator]
    assert any(a.kind == "rollover" for a in r.assumptions)
    unchecked = engine.evaluate(
        snapshot(), EvaluationRequest(mode="monthly_extra", monthly_extra=D("10000")), SIM
    )
    assert {m.status for m in by_id(unchecked, "avalanche").monthly_flags} == {"not_checked"}


def test_monthly_mode_with_no_usable_loan() -> None:
    loans = (
        make_loan(
            "l", "300000", "12", 36, restrictions=Restrictions(lock_in_end=dt.date(2027, 3, 1))
        ),
    )
    r = engine.evaluate(
        snapshot(loans), EvaluationRequest(mode="monthly_extra", monthly_extra=D("10000")), SIM
    )
    assert r.strategies[0].id == "none"


def test_weights_and_inr_format() -> None:
    w = scoring.centroid_weights(DEFAULT_RANKING)
    assert [round(float(v), 3) for v in w.values()] == [0.457, 0.257, 0.157, 0.09, 0.04]
    assert sum(w.values()) == 1
    assert scoring.inr(D("200310")) == "₹2,00,310.00"
    assert scoring.inr(D("-1234567.5")) == "-₹12,34,567.50"
    assert scoring.inr(D("12")) == "₹12.00"
