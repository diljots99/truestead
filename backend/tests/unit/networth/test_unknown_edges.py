"""T028 unit cases: a member with no records, and unknown shown in lines."""

from __future__ import annotations

import uuid
from decimal import Decimal

from pfm.common.networth_contract import Kind
from pfm.networth.domain import balance_sheet as bs
from tests.fakes.networth import OWNER, item


def test_a_member_with_no_records_has_nothing_not_a_zero_net_worth() -> None:
    held = [item(Kind.BANK_ACCOUNT, "100")]
    sheet = bs.build(held, "responsibility", uuid.uuid4())
    assert sheet.lines == [] and sheet.excludes_assets == 0
    # nothing involves them: the application layer reports "nothing recorded" from the empty lines


def test_unknown_item_shows_in_its_line_count_not_amount() -> None:
    held = [item(Kind.MUTUAL_FUND, None, label="MF"), item(Kind.MUTUAL_FUND, "50")]
    sheet = bs.build(held, "responsibility", OWNER)
    line = bs.find_line(sheet, "assets.investments.mutual_fund")
    assert line is not None
    assert (line.amount, line.item_count, line.unknown_count) == (Decimal(50), 2, 1)
    assert line.status_split.unknown_count == 1
