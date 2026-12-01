"""T095: every endpoint refuses cross-tenant access (404), with and without the ORM filter."""

from __future__ import annotations

import datetime as dt
from itertools import count
from typing import Any

import pytest
from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.common.tenancy import TenantOwnedModel, tenant_context
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import evidence, recurring, transactions
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.infrastructure.models import ExpectedEntry, LedgerAccount

pytestmark = pytest.mark.django_db
_keys = count(1)
PDF = b"%PDF-1.7\n" + b"x" * 50


def key() -> str:
    return f"iso-key-{next(_keys):012d}"


@pytest.fixture
def theirs(household: Any, other_household: Any) -> dict[str, Any]:
    """Data that belongs to the other household: an entry with a file and note, a recurring item."""
    from pfm.common.money import Money

    tenant = other_household["tenant"]
    owner = other_household["owner"]
    audit = AuditActor("user", str(owner.pk), "api", "")
    with tenant_context(tenant.id):
        cash = LedgerAccount.objects.create(code="THEIR-CASH", name="Their cash", type="asset")
        entry = transactions.record(
            transactions.TransactionRequest(
                kind="expense",
                date=dt.date(2026, 11, 3),
                description="Theirs",
                amount=Money("50.00"),
                from_account_id=cash.id,
            ),
            actor_for(owner.pk),
            PostingContext(actor=audit),
        )
        attached = evidence.attach(entry, PDF, "theirs.pdf", True, audit)
        item = recurring.create(
            recurring.RecurringRequest(
                name="Their rent",
                kind="expense",
                currency="INR",
                frequency="monthly",
                start_date=dt.date(2026, 11, 5),
                amount=Money("100.00"),
                from_account_id=cash.id,
            ),
            actor_for(owner.pk),
            audit,
        )
        occurrence = ExpectedEntry.objects.filter(recurring_item=item).first()
    return {
        "account": cash,
        "entry": entry,
        "document": attached.document,
        "item": item,
        "expected": occurrence,
    }


def test_every_endpoint_that_takes_an_id_says_not_found_for_another_household(
    owner_client: APIClient, theirs: dict[str, Any]
) -> None:
    entry, account = theirs["entry"].id, theirs["account"].id
    expected, item = theirs["expected"].id, theirs["item"].id
    body = {"to_entry_id": str(entry), "link_type": "transfer_counterpart"}
    calls = [
        ("get", f"/entries/{entry}", None),
        ("patch", f"/entries/{entry}", {"date": "2026-11-03", "description": "x", "lines": []}),
        ("delete", f"/entries/{entry}", None),
        ("post", f"/entries/{entry}/post", {}),
        ("post", f"/entries/{entry}/corrections", {"reason": "x"}),
        (
            "post",
            f"/entries/{entry}/reclassifications",
            {"line_no": 1, "to_account_id": str(account), "reason": "x"},
        ),
        ("post", f"/entries/{entry}/links", body),
        ("get", f"/entries/{entry}/audit", None),
        ("put", f"/entries/{entry}/notes", {"text": "x"}),
        ("post", f"/entries/{entry}/status", {"status": "Verified", "reason": "x"}),
        ("get", f"/ledger-accounts/{account}", None),
        ("get", f"/ledger-accounts/{account}/balance?as_of=2026-11-30", None),
        ("patch", f"/ledger-accounts/{account}", {"name": "Hijacked"}),
        (
            "post",
            f"/ledger-accounts/{account}/opening-balance",
            {"as_of": "2026-11-01", "amount": {"amount": "1.00", "currency": "INR"}},
        ),
        ("get", f"/documents/{theirs['document'].id}/content", None),
        ("patch", f"/recurring-items/{item}", {"name": "Hijacked"}),
        ("post", f"/expected-entries/{expected}/skip", {}),
        ("post", f"/expected-entries/{expected}/confirm", {"entry_id": str(entry)}),
    ]
    for method, url, payload in calls:
        response = (
            getattr(owner_client, method)(
                f"/api/v1{url}", payload, format="json", HTTP_IDEMPOTENCY_KEY=key()
            )
            if method != "get" and method != "delete"
            else getattr(owner_client, method)(f"/api/v1{url}")
        )
        assert response.status_code == 404, (
            method,
            url,
            response.status_code,
            response.content[:200],
        )


def test_attaching_to_another_households_entry_is_refused(
    owner_client: APIClient, theirs: dict[str, Any]
) -> None:
    response = owner_client.post(
        f"/api/v1/entries/{theirs['entry'].id}/attachments",
        {"file": SimpleUploadedFile("x.pdf", PDF, content_type="application/pdf")},
        format="multipart",
        HTTP_IDEMPOTENCY_KEY=key(),
    )
    assert response.status_code == 404


def test_listings_never_show_another_households_rows(
    owner_client: APIClient, theirs: dict[str, Any]
) -> None:
    for url in ("/entries", "/ledger-accounts", "/people", "/categories"):
        text = owner_client.get(f"/api/v1{url}").content.decode()
        assert "Theirs" not in text and "THEIR-CASH" not in text and "Their" not in text, url
    assert owner_client.get("/api/v1/recurring-items").json() == []
    assert owner_client.get("/api/v1/expected-entries").json() == []
    assert owner_client.get("/api/v1/periods").json() == []
    totals = owner_client.get("/api/v1/reports/trial-balance", {"as_of": "2026-11-30"}).json()
    assert all(row["account_name"] != "Their cash" for row in totals["rows"])


def test_the_database_hides_every_tenant_table_from_the_wrong_household(
    household: Any, theirs: dict[str, Any], other_household: Any
) -> None:
    """With the ORM filter bypassed, row-level security still hides the other tenant."""
    checked = 0
    other = str(other_household["tenant"].id)
    for model in apps.get_models():
        if not issubclass(model, TenantOwnedModel):
            continue
        with connection.cursor() as cursor:
            cursor.execute(
                f'SELECT count(*) FROM "{model._meta.db_table}" WHERE tenant_id = %s', [other]
            )
            assert cursor.fetchone()[0] == 0, model._meta.db_table
        checked += 1
    assert checked >= 15  # ledger, documents, recurring, periods, audit, identity, idempotency
    with tenant_context(other_household["tenant"].id):
        assert LedgerAccount.objects.filter(
            code="THEIR-CASH"
        ).exists()  # it is there, just not for us
