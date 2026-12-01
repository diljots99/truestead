"""T060: SC-002, a pair is linked automatically if and only if every condition holds."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from pfm.accounts.domain import matching as m
from pfm.common.money import Money

ACCOUNTS = [uuid.uuid4() for _ in range(4)]
REFS = ["R1", "R2", "R3"]
SETTINGS = m.MatchSettings(
    window_days=3, fee_tolerance_amount=Decimal("500"), fee_tolerance_pct=Decimal("1")
)


@st.composite
def candidates(draw: st.DrawFn) -> m.Candidate:
    return m.Candidate(
        uuid.uuid4(),
        uuid.uuid4(),
        draw(st.sampled_from(ACCOUNTS)),
        dt.date(2026, 11, 1) + dt.timedelta(days=draw(st.integers(0, 8))),
        Money(draw(st.sampled_from(["1000", "1000", "990", "5000"])), "INR"),
        frozenset(draw(st.lists(st.sampled_from(REFS), max_size=2))),
    )


@settings(max_examples=300, deadline=None)
@given(st.lists(candidates(), max_size=5), st.lists(candidates(), max_size=5))
def test_a_pair_is_linked_automatically_only_when_every_condition_holds(
    outflows: list[m.Candidate], inflows: list[m.Candidate]
) -> None:
    pairings = m.pair_all(outflows, inflows, SETTINGS)
    for decision in m.decide(pairings):
        p = decision.pairing
        others_for_out = [x for x in pairings if x.outflow.line_id == p.outflow.line_id]
        others_for_in = [x for x in pairings if x.inflow.line_id == p.inflow.line_id]
        conditions = (
            len(others_for_out) == 1
            and len(others_for_in) == 1
            and p.outflow.amount == p.inflow.amount
            and bool(p.outflow.references & p.inflow.references)
        )
        assert decision.auto_link is conditions
        if decision.auto_link:
            assert abs((p.outflow.date - p.inflow.date).days) <= 3
            assert p.outflow.account_id != p.inflow.account_id


@settings(max_examples=200, deadline=None)
@given(
    st.lists(candidates(), min_size=1, max_size=4), st.lists(candidates(), min_size=2, max_size=4)
)
def test_an_ambiguous_side_is_never_auto_linked(
    outflows: list[m.Candidate], inflows: list[m.Candidate]
) -> None:
    decisions = m.decide(m.pair_all(outflows, inflows, SETTINGS))
    for d in decisions:
        if d.outflow_choices > 1 or d.inflow_choices > 1:
            assert not d.auto_link
    linked_out = [d.pairing.outflow.line_id for d in decisions if d.auto_link]
    linked_in = [d.pairing.inflow.line_id for d in decisions if d.auto_link]
    assert len(linked_out) == len(set(linked_out)) and len(linked_in) == len(set(linked_in))
