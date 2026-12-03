"""T034: status split uses absolute values, estimated flag, unknown counted by item."""

from __future__ import annotations

from decimal import Decimal

from pfm.common.networth_contract import FactStatus, Kind
from pfm.networth.domain.status_split import status_split
from tests.fakes.networth import OWNER, item


def test_each_status_and_estimated_override() -> None:
    held = [
        item(Kind.BANK_ACCOUNT, "100", fact_status=FactStatus.VERIFIED),
        item(Kind.BANK_ACCOUNT, "200", fact_status=FactStatus.DERIVED),
        item(Kind.BANK_ACCOUNT, "300", fact_status=FactStatus.INFERRED),
        item(Kind.PROPERTY, "400", fact_status=FactStatus.DERIVED, estimated=True),
        item(Kind.BANK_ACCOUNT, None),
    ]
    split = status_split(held, "responsibility", None)
    assert (split.verified, split.derived, split.inferred, split.estimated) == (
        Decimal(100),
        Decimal(200),
        Decimal(300),
        Decimal(400),
    )
    assert split.unknown_count == 1 and split.total == Decimal(1000)


def test_assets_and_liabilities_are_separate_and_absolute() -> None:
    held = [item(Kind.HOME_LOAN, "500")]
    assert status_split(held, "legal", OWNER).derived == Decimal(500)
    assert status_split([], "legal", None).total == 0
