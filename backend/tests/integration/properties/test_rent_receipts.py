from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.documents.application import services as vault
from pfm.properties.application import matching, rent_receipts, tenancies
from pfm.properties.application.errors import Invalid
from pfm.properties.infrastructure import models as m
from tests.integration.properties.conftest import TODAY, tenancy_input

pytestmark = pytest.mark.django_db
ACCOUNT = uuid.UUID(int=77)


@pytest.fixture
def paid(actor: AuditActor, unit: m.Unit, fakes: Any) -> m.Tenancy:
    term = tenancies.TermInput(dt.date(2026, 9, 1), D("25000"), 5)
    t = tenancies.create_tenancy(
        actor, tenancy_input(unit, start_date=dt.date(2026, 9, 1), term=term), TODAY
    )
    for month in (9, 10):
        entry = fakes.add_credit(ACCOUNT, "25000", dt.date(2026, month, 6))
        matching.match_credit(actor, t.id, entry, "owner", TODAY)
    return t


def test_receipts_are_numbered_without_gaps_and_stored(actor: AuditActor, paid: m.Tenancy) -> None:
    first = rent_receipts.generate(actor, paid, dt.date(2026, 9, 1), dt.date(2026, 10, 31), TODAY)
    second = rent_receipts.generate(actor, paid, dt.date(2026, 9, 1), dt.date(2026, 9, 30), TODAY)
    assert (first.number, second.number) == (1, 2)
    assert (first.amount, second.amount) == (D("50000"), D("25000"))
    data = vault.read(vault.get_document(first.document_id))
    assert data.startswith(b"%PDF")
    assert [r.number for r in rent_receipts.list_for(paid)] == [1, 2]


def test_nothing_received_or_bad_request_is_refused(actor: AuditActor, paid: m.Tenancy) -> None:
    with pytest.raises(Invalid):
        rent_receipts.generate(actor, paid, dt.date(2026, 11, 1), dt.date(2026, 11, 30), TODAY)
    with pytest.raises(Invalid):
        rent_receipts.generate(actor, paid, dt.date(2026, 10, 1), dt.date(2026, 9, 1), TODAY)
    with pytest.raises(Invalid):
        rent_receipts.generate(
            actor, paid, dt.date(2026, 9, 1), dt.date(2026, 9, 30), TODAY, include_landlord_pan=True
        )
    assert m.RentReceipt.objects.count() == 0


def test_api_generate_and_list(owner_client: Any, paid: m.Tenancy) -> None:
    url = f"/api/v1/tenancies/{paid.id}/rent-receipts"
    r = owner_client.post(
        url, {"from": "2026-09-01", "to": "2026-10-31"}, format="json",
        HTTP_IDEMPOTENCY_KEY="rr-key-00000001",
    )  # fmt: skip
    assert r.status_code == 201 and r.json()["number"] == "1" and r.json()["amount"] == "50000.0000"
    assert owner_client.get(url).json()[0]["from"] == "2026-09-01"
    bad = owner_client.post(
        url, {"from": "2026-11-01", "to": "2026-11-30"}, format="json",
        HTTP_IDEMPOTENCY_KEY="rr-key-00000002",
    )  # fmt: skip
    assert bad.status_code == 422 or bad.status_code == 400


def test_a_concurrent_number_clash_is_a_conflict(
    actor: AuditActor, paid: m.Tenancy, monkeypatch: pytest.MonkeyPatch
) -> None:
    from django.db import IntegrityError

    from pfm.properties.application.errors import Conflict

    def clash(**kw: Any) -> None:
        raise IntegrityError("duplicate number")

    monkeypatch.setattr(m.RentReceipt.objects, "create", clash)
    with pytest.raises(Conflict):
        rent_receipts.generate(actor, paid, dt.date(2026, 9, 1), dt.date(2026, 9, 30), TODAY)
