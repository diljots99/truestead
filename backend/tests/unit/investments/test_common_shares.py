"""pfm.common.shares (extracted from F02): the validation F02 and F06 share."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from pfm.accounts.domain import shares as accounts_shares
from pfm.common import shares

dec = Decimal


def share(legal: str, resp: str | None = None) -> shares.Share:
    return shares.Share(uuid.uuid4(), dec(legal), dec(resp if resp is not None else legal))


def test_accounts_re_exports_the_shared_module():
    assert accounts_shares.validate_shares is shares.validate_shares
    assert accounts_shares.ShareError is shares.ShareError


def test_validation_rules():
    shares.validate_shares([share("60"), share("40")])
    with pytest.raises(shares.ShareError):
        shares.validate_shares([])
    person = uuid.uuid4()
    with pytest.raises(shares.ShareError):
        shares.validate_shares(
            [shares.Share(person, dec("50"), dec("50")), shares.Share(person, dec("50"), dec("50"))]
        )
    with pytest.raises(shares.ShareError):
        shares.validate_shares([share("150", "100")])
    with pytest.raises(shares.ShareError):
        shares.validate_shares([share("0", "100")])
    with pytest.raises(shares.ShareError):
        shares.validate_shares([share("60"), share("30")])


def test_describe_and_allocation():
    import datetime as dt

    from pfm.common.money import Money

    with pytest.raises(shares.ShareError, match="extra"):
        shares.validate_shares([share("70"), share("50")])
    first = shares.ShareVersion(dt.date(2024, 1, 1), (share("100"),))
    second = shares.ShareVersion(dt.date(2024, 6, 1), (share("100"),))
    assert shares.shares_on([first, second], dt.date(2024, 7, 1)) is second
    assert shares.shares_on([second], dt.date(2024, 1, 1)) is None
    split = (share("60"), share("40"))
    with pytest.raises(shares.ShareError):
        shares.allocate_balance(Money(dec("10"), "INR"), split, "nonsense")
    out = shares.allocate_balance(Money(dec("-10.01"), "INR"), split, "legal")
    assert sum((m.amount for m in out.amounts.values()), dec(0)) == dec("-10.01")
