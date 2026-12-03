"""T028: no null-valued item ever enters a total; excludes counts the unknown ones."""

from __future__ import annotations

from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from pfm.common.networth_contract import Kind, Side
from pfm.networth.domain import balance_sheet as bs
from pfm.networth.domain.unknowns import excludes, unknown_items
from tests.fakes.networth import item

kinds = st.sampled_from([Kind.BANK_ACCOUNT, Kind.MUTUAL_FUND, Kind.HOME_LOAN, Kind.CARD_BILLED])
values = st.one_of(st.none(), st.integers(0, 10**7).map(lambda n: str(Decimal(n) / 100)))


@given(st.lists(st.tuples(kinds, values), max_size=15))
def test_unknown_items_never_enter_totals(rows) -> None:  # type: ignore[no-untyped-def]
    held = [item(k, v) for k, v in rows]
    sheet = bs.build(held, "responsibility", None)
    known_assets = sum(
        (i.value_inr for i in held if i.side is Side.ASSET and i.value_inr is not None), Decimal(0)
    )
    assert sheet.assets_total == known_assets
    assert sheet.excludes_assets == sum(1 for i in held if i.side is Side.ASSET and i.is_unknown)
    assert sheet.excludes_liabilities == excludes(held, Side.LIABILITY)
    assert sheet.complete == (not any(i.is_unknown for i in held))
    assert len(unknown_items(held)) == sum(1 for i in held if i.is_unknown)


def test_unknown_list_is_sorted_assets_first_and_explained() -> None:
    held = [
        item(Kind.HOME_LOAN, None, label="Loan", reason=None),
        item(Kind.MUTUAL_FUND, None, label="Zed fund"),
        item(Kind.STOCK, None, label="Alpha stock"),
    ]
    listed = unknown_items(held)
    assert [u.label for u in listed] == ["Alpha stock", "Zed fund", "Loan"]
    assert all(u.reason_message and u.fix_action for u in listed)
