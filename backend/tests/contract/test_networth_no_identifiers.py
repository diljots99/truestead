"""T091: no response carries a full account number; dashboard reads are rate limited."""

from __future__ import annotations

import re
from typing import Any

import pytest
from django.core.cache import cache

from tests.integration.accounts.conftest import inr
from tests.integration.networth.conftest import api  # noqa: F401

pytestmark = pytest.mark.django_db
NUMBER = "123456789012"


def test_no_dashboard_response_has_the_full_account_number(api: Any, register: Any) -> None:  # noqa: F811
    register(
        nickname="HDFC", account_number=NUMBER, last4=NUMBER[-4:], opening_balance=inr("10.00")
    )
    seen = ""
    for path in (
        "",
        "/balance-sheet",
        "/unknowns",
        "/freshness",
        "/liquidity",
        "/cash-flow",
        "/history",
        "/lines/assets.bank_and_cash.bank_account",
    ):
        seen += api(path).content.decode()
    assert NUMBER not in seen and NUMBER[:8] not in seen
    assert "9012" in seen  # the last four are the most a label may carry
    assert not re.search(
        r"\d{9,}", re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}|\d{4}-\d\d-\d\dT[\d:.+]+", "", seen)
    )


def test_dashboard_reads_are_rate_limited(api: Any, register: Any) -> None:  # noqa: F811
    cache.clear()
    codes = [api("/forecast-tile").status_code for _ in range(125)]
    cache.clear()
    assert codes.count(429) >= 1 and codes[0] == 200
