"""T018: net worth = assets - liabilities; shares add up to totals on both bases."""

from __future__ import annotations

import dataclasses
import uuid
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from pfm.common.networth_contract import LIABILITY_KINDS, Kind, ShareAmount
from pfm.networth.domain import balance_sheet as bs
from tests.fakes.networth import item

P = [uuid.UUID(int=i + 1) for i in range(3)]
paise = st.integers(min_value=0, max_value=10**9).map(lambda n: Decimal(n) / 100)


@st.composite
def items(draw):  # type: ignore[no-untyped-def]
    kind = draw(st.sampled_from(sorted(Kind, key=lambda k: k.value)))
    value = draw(paise)
    cuts = sorted(draw(st.lists(st.integers(0, int(value * 100)), min_size=2, max_size=2)))
    parts = [
        Decimal(cuts[0]) / 100,
        Decimal(cuts[1] - cuts[0]) / 100,
        value - Decimal(cuts[1]) / 100,
    ]
    legal = parts
    resp = draw(st.permutations(parts))
    it = item(kind, str(value))
    shares = tuple(ShareAmount(P[i], legal[i], resp[i]) for i in range(3))
    return dataclasses.replace(it, shares=shares)


@given(st.lists(items(), max_size=12), st.sampled_from(["legal", "responsibility"]))
def test_net_worth_is_assets_minus_liabilities(held, basis) -> None:  # type: ignore[no-untyped-def]
    sheet = bs.build(held, basis, None)
    assets = sum((i.value_inr for i in held if i.kind not in LIABILITY_KINDS), Decimal(0))
    liabilities = sum((i.value_inr for i in held if i.kind in LIABILITY_KINDS), Decimal(0))
    assert sheet.assets_total == assets and sheet.liabilities_total == liabilities
    assert sheet.net_worth == assets - liabilities


@given(st.lists(items(), max_size=12), st.sampled_from(["legal", "responsibility"]))
def test_person_figures_add_up_to_the_household_on_both_bases(held, basis) -> None:  # type: ignore[no-untyped-def]
    whole = bs.build(held, basis, None)
    parts = [bs.build(held, basis, p) for p in P]
    assert sum(s.assets_total for s in parts) == whole.assets_total
    assert sum(s.liabilities_total for s in parts) == whole.liabilities_total
    assert sum(s.net_worth for s in parts) == whole.net_worth


@given(st.lists(items(), max_size=12))
def test_the_two_bases_each_recompute_the_same_household_total(held) -> None:  # type: ignore[no-untyped-def]
    assert (
        bs.build(held, "legal", None).net_worth == bs.build(held, "responsibility", None).net_worth
    )
