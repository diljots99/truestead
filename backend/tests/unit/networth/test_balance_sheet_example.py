"""T019: the spec's worked example (scenario 1): ₹14,90,000 / ₹34,03,000 / -₹19,13,000."""

from __future__ import annotations

from decimal import Decimal

from pfm.common.networth_contract import Kind
from pfm.networth.domain import balance_sheet as bs
from tests.fakes.networth import item


def example() -> list:  # type: ignore[type-arg]
    return [
        item(Kind.BANK_ACCOUNT, "250000.00", label="Savings"),
        item(Kind.FIXED_DEPOSIT, "300000.00", label="FD"),
        item(Kind.MUTUAL_FUND, "400000.00", label="MF", cost_inr=Decimal("350000.00")),
        item(Kind.EPF, "540000.00", label="EPF"),
        item(Kind.HOME_LOAN, "3000000.00", label="Home loan"),
        item(Kind.CARD_BILLED, "250000.00", label="Card"),
        item(Kind.PRIVATE_LOAN_TAKEN, "153000.00", label="Friend"),
    ]


def test_totals_and_net_worth() -> None:
    sheet = bs.build(example(), "responsibility", None)
    assert sheet.assets_total == Decimal("1490000.00")
    assert sheet.liabilities_total == Decimal("3403000.00")
    assert sheet.net_worth == Decimal("-1913000.00")
    assert sheet.complete


def test_lines_two_levels_cost_beside_value_and_drill_keys() -> None:
    held = example()
    sheet = bs.build(held, "responsibility", None)
    investments = bs.find_line(sheet, "assets.investments")
    assert investments is not None and investments.amount == Decimal("400000.00")
    child = bs.find_line(sheet, "assets.investments.mutual_fund")
    assert child is not None and child.cost == Decimal("350000.00") and child.item_count == 1
    assert bs.find_line(sheet, "liabilities.loans") is not None
    assert bs.find_line(sheet, "nope") is None
    assert [ln.side.value for ln in sheet.lines][:1] == ["asset"]
    assert [i.label for i in bs.items_of_line(held, child, None)] == ["MF"]
