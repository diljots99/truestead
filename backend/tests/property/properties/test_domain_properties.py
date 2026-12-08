"""Hypothesis properties (constitution IX): allocation, ageing, schedule, settlement, shares."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal as D
from uuid import UUID

from hypothesis import given
from hypothesis import strategies as st

from pfm.common.money import Money
from pfm.properties.domain import access as ac
from pfm.properties.domain import ageing, allocation, schedule, settlement, shares, utility
from pfm.properties.domain.access import AREAS

money = st.decimals(min_value=D("0"), max_value=D("500000"), places=2)
days = st.dates(min_value=date(2025, 1, 1), max_value=date(2030, 12, 28))


@given(
    payment=money,
    outs=st.lists(
        st.tuples(money, days, st.sampled_from(["rent", "recharge", "late_fee"])), max_size=8
    ),
)
def test_allocation_never_exceeds_payment_and_conserves(
    payment: D, outs: list[tuple[D, date, str]]
) -> None:
    items = [
        allocation.OpenItem(str(i), k, d.replace(day=1), d, amt)
        for i, (amt, d, k) in enumerate(outs)
    ]
    res = allocation.allocate_payment(payment, items)
    applied = sum((a.amount for a in res.applied), D(0))
    assert applied + res.advance == payment
    by_id = {i.item_id: i for i in items}
    assert all(a.amount <= by_id[a.item_id].outstanding for a in res.applied)
    # oldest first: once an item is only partly paid, nothing later is touched
    ordered = [a.item_id for a in res.applied]
    for a in res.applied[:-1]:
        assert a.amount == by_id[a.item_id].outstanding, ordered


@given(items=st.lists(st.tuples(days, money), max_size=10), today=days)
def test_ageing_partitions_overdue(items: list[tuple[date, D]], today: date) -> None:
    overdue = [ageing.Overdue(d, a) for d, a in items]
    buckets = ageing.age_arrears(overdue, today)
    expected = sum((a for d, a in items if today > d), D(0))
    assert sum(buckets.values(), D(0)) == expected


@given(
    base=st.decimals(min_value=D("1000"), max_value=D("200000"), places=2),
    pct=st.decimals(min_value=D("0"), max_value=D("20"), places=2),
    interval=st.integers(1, 24),
)
def test_escalation_is_monotone(base: D, pct: D, interval: int) -> None:
    t = schedule.Term(date(2026, 12, 1), base, 5, "percent", pct, interval)
    rows = schedule.build_schedule(date(2026, 12, 1), None, [t], date(2031, 12, 1))
    amounts = [r.amount for r in rows]
    assert amounts == sorted(amounts)
    assert amounts[0] == base.quantize(D("0.01"))


@given(
    held=money,
    ded=st.lists(st.decimals(min_value=D("0.01"), max_value=D("300000"), places=2), max_size=6),
)
def test_settlement_clears_deposit_exactly(held: D, ded: list[D]) -> None:
    s = settlement.settle_deposit(held, [settlement.Deduction("cost", d) for d in ded])
    assert s.released == held
    assert s.refund >= 0 and s.shortfall >= 0
    assert sum(ded, D(0)) == sum((d.amount for d in s.deductions), D(0)) + s.shortfall


@given(
    total=st.decimals(min_value=D("0"), max_value=D("100000"), places=2),
    pcts=st.lists(st.integers(1, 100), min_size=1, max_size=5),
)
def test_share_parts_sum_to_whole(total: D, pcts: list[int]) -> None:
    scale = sum(pcts)
    # build a valid set summing to exactly 100
    values = [D(p) * 100 / D(scale) for p in pcts]
    values[-1] = D(100) - sum(values[:-1], D(0))
    if values[-1] <= 0:
        return
    sh = [shares.Share(UUID(int=i + 1), v) for i, v in enumerate(values)]
    parts = shares.split(Money(total, "INR"), sh)
    assert sum((p.amount for p in parts.values()), D(0)) == total


@given(total=money, weights=st.lists(st.integers(1, 50), min_size=1, max_size=6))
def test_shared_meter_parts_equal_total(total: D, weights: list[int]) -> None:
    assert sum(utility.allocate_shared(total, [D(w) for w in weights]), D(0)) == total


area_grants = st.lists(
    st.builds(ac.AreaGrant, st.sampled_from(AREAS), st.sampled_from(["read", "write"])),
    max_size=5,
    unique_by=lambda a: a.area,
)


@given(
    areas=area_grants,
    action=st.sampled_from(["read", "write"]),
    area=st.sampled_from(AREAS),
    status=st.sampled_from(["invited", "active", "expired", "revoked"]),
    offset=st.integers(-5, 5),
)
def test_a_grant_never_widens_access(
    areas: list[ac.AreaGrant], action: str, area: str, status: str, offset: int
) -> None:
    today = date(2027, 1, 10)
    prop = UUID(int=1)
    g = ac.Grant("co_owner", prop, tuple(areas), status, today + timedelta(days=offset))
    allowed = ac.decide(g, action, ac.Resource(prop, area), today)
    if allowed:
        assert status == "active" and offset >= 0
        held = {a.area: a.level for a in areas}
        assert area in held and (action == "read" or held[area] == "write")
