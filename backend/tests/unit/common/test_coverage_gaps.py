"""Small cases for branches the larger suites never reach."""

from __future__ import annotations

import base64
import datetime as dt
import uuid
from typing import Any

import pytest

from pfm.common import fieldcrypt
from pfm.common.api import paging


def test_a_negative_cursor_is_refused() -> None:
    negative = base64.urlsafe_b64encode(b"-5").decode()
    with pytest.raises(paging.BadCursor):
        paging.decode(negative)
    with pytest.raises(paging.BadCursor):
        paging.decode("not-a-cursor")


def test_paginate_encodes_and_decodes_positive_cursor() -> None:
    page1, cursor = paging.paginate([1, 2, 3], None, limit=2)
    assert page1 == [1, 2]
    assert cursor is not None
    page2, next_cursor = paging.paginate([1, 2, 3], cursor, limit=2)
    assert page2 == [3]
    assert next_cursor is None


def test_sealing_needs_a_master_key(settings: Any) -> None:
    settings.DOCUMENT_MASTER_KEY = ""
    with pytest.raises(RuntimeError):
        fieldcrypt._master()


@pytest.mark.django_db
def test_an_unknown_investment_account_has_no_holders(household: Any) -> None:
    from pfm.investments.application import public

    assert public.holder_shares(uuid.UUID(int=9), dt.date(2026, 1, 1)) == []
