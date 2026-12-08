"""Asset suggestions for a collected batch of entries."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest

from pfm.assets.application import suggestions
from pfm.assets.infrastructure.models import AssetSuggestion
from pfm.ledger.application.events import EntriesPosted
from pfm.ledger.infrastructure.models import JournalLine
from tests.integration.ledger.test_entries_posted_event import record

pytestmark = pytest.mark.django_db


def event(household: Any, entry_id: uuid.UUID) -> EntriesPosted:
    day = dt.date(2026, 11, 3)
    return EntriesPosted(household["tenant"].id, entry_id, "expense", day, ())


def test_a_batch_with_no_purchase_lines_does_nothing(household: Any) -> None:
    suggestions.on_entries_posted_batch([event(household, uuid.uuid4())])
    assert AssetSuggestion.objects.count() == 0


def test_a_decided_suggestion_is_left_alone_and_a_new_line_is_looked_at(
    household: Any, accounts: dict[str, Any]
) -> None:
    decided = record(household, accounts)
    fresh = record(household, accounts)
    line = JournalLine.objects.get(entry=decided, side="D")
    AssetSuggestion.objects.create(
        line_id=line.id,
        entry_id=decided.id,
        amount="100.00",
        entry_date=dt.date(2026, 11, 3),
        reason="merchant",
        state="dismissed",
    )
    suggestions.on_entries_posted_batch([event(household, decided.id), event(household, fresh.id)])
    assert AssetSuggestion.objects.get(line_id=line.id).state == "dismissed"
