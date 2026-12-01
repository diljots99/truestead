"""T102: every audited change in data-model.md writes exactly one audit record with the actor
(FR-010, SC-008)."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.ledger.infrastructure.models import Category, ExpectedEntry, RecurringItem

pytestmark = pytest.mark.django_db
_keys = count(1)
PDF = b"%PDF-1.7\n" + b"y" * 30


def key() -> str:
    return f"aud-key-{next(_keys):012d}"


def inr(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "INR"}


def run(client: APIClient, method: str, url: str, body: Any = None, **kw: Any) -> Any:
    kwargs = {"format": kw.pop("format", "json"), "HTTP_IDEMPOTENCY_KEY": key(), **kw}
    return getattr(client, method)(f"/api/v1{url}", body, **kwargs)


def audited(owner: Any, action: str, object_type: str, call: Any) -> None:
    """Run `call`; exactly one new record named `action` on `object_type`, by the owner."""
    before = set(AuditRecord.objects.values_list("id", flat=True))
    call()
    new = AuditRecord.objects.exclude(id__in=before).filter(action=action, object_type=object_type)
    assert new.count() == 1, f"{action}/{object_type}: {new.count()} records"
    record = new.get()
    assert record.actor_id == str(owner.pk) and record.actor_type == "user"


def test_every_audited_change_writes_one_record_with_the_actor(
    owner_client: APIClient,
    accounts: dict[str, Any],
    household: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "pfm.identity.application.auth.recently_authenticated", lambda request: True
    )
    owner = household["owner"]
    c = owner_client
    audited(
        owner,
        "create",
        "ledger_account",
        lambda: run(
            c,
            "post",
            "/ledger-accounts",
            {"code": "NEW", "name": "New", "type": "asset", "currency": "INR"},
        ),
    )
    audited(
        owner,
        "update",
        "ledger_account",
        lambda: run(c, "patch", f"/ledger-accounts/{accounts['hdfc'].id}", {"name": "HDFC main"}),
    )
    audited(
        owner,
        "create",
        "category",
        lambda: run(c, "post", "/categories", {"name": "Pets", "kind": "expense"}),
    )
    pets = Category.objects.get(name="Pets")
    audited(
        owner,
        "update",
        "category",
        lambda: run(c, "patch", f"/categories/{pets.id}", {"name": "Pet care"}),
    )

    holder: dict[str, Any] = {}

    def record() -> None:
        holder["entry"] = run(
            c,
            "post",
            "/transactions",
            {
                "kind": "expense",
                "date": "2026-11-03",
                "description": "x",
                "amount": inr("100.00"),
                "from_account_id": str(accounts["hdfc"].id),
            },
        ).json()

    audited(owner, "post", "journal_entry", record)
    entry = holder["entry"]
    line = next(ln for ln in entry["lines"] if ln["side"] == "D")
    groceries = Category.objects.get(name="Groceries")
    audited(
        owner,
        "tag",
        "journal_line",
        lambda: run(
            c,
            "post",
            "/category-tags",
            {
                "items": [
                    {
                        "entry_id": entry["id"],
                        "line_no": line["line_no"],
                        "category_id": str(groceries.id),
                    }
                ]
            },
        ),
    )
    audited(
        owner,
        "note",
        "journal_entry",
        lambda: run(c, "put", f"/entries/{entry['id']}/notes", {"text": "n"}),
    )
    audited(
        owner,
        "attach",
        "journal_entry",
        lambda: run(
            c,
            "post",
            f"/entries/{entry['id']}/attachments",
            {"file": SimpleUploadedFile("r.pdf", PDF, content_type="application/pdf")},
            format="multipart",
        ),
    )
    audited(
        owner,
        "status",
        "journal_entry",
        lambda: run(
            c, "post", f"/entries/{entry['id']}/status", {"status": "Verified", "reason": "checked"}
        ),
    )

    def pair() -> tuple[str, str]:
        one = run(
            c,
            "post",
            "/transactions",
            {
                "kind": "transfer",
                "date": "2026-11-03",
                "description": "s",
                "amount": inr("5.00"),
                "from_account_id": str(accounts["hdfc"].id),
            },
        ).json()
        two = run(
            c,
            "post",
            "/transactions",
            {
                "kind": "transfer",
                "date": "2026-11-03",
                "description": "r",
                "amount": inr("5.00"),
                "to_account_id": str(accounts["icici"].id),
            },
        ).json()
        return one["id"], two["id"]

    sent, received = pair()
    audited(
        owner,
        "link_counterpart",
        "journal_entry",
        lambda: run(
            c,
            "post",
            f"/entries/{sent}/links",
            {"to_entry_id": received, "link_type": "transfer_counterpart"},
        ),
    )
    audited(
        owner,
        "reclassify",
        "journal_entry",
        lambda: run(
            c,
            "post",
            f"/entries/{entry['id']}/reclassifications",
            {"line_no": 2, "to_account_id": str(accounts["equity"].id), "reason": "moved"},
        ),
    )
    other = run(
        c,
        "post",
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-11-04",
            "description": "y",
            "amount": inr("20.00"),
            "from_account_id": str(accounts["hdfc"].id),
        },
    ).json()
    audited(
        owner,
        "reverse",
        "journal_entry",
        lambda: run(c, "post", f"/entries/{other['id']}/corrections", {"reason": "mistake"}),
    )

    def rent() -> None:
        run(
            c,
            "post",
            "/recurring-items",
            {
                "name": "Rent",
                "kind": "expense",
                "amount": inr("100.00"),
                "currency": "INR",
                "from_account_id": str(accounts["hdfc"].id),
                "frequency": "monthly",
                "start_date": "2026-11-05",
            },
        )

    audited(owner, "create", "recurring_item", rent)
    item_id = str(RecurringItem.objects.get().id)
    audited(
        owner,
        "change",
        "recurring_item",
        lambda: run(c, "patch", f"/recurring-items/{item_id}", {"name": "Flat rent"}),
    )
    first, second = ExpectedEntry.objects.order_by("occurrence_date")[:2]
    paid = run(
        c,
        "post",
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-11-06",
            "description": "rent",
            "amount": inr("100.00"),
            "from_account_id": str(accounts["hdfc"].id),
        },
    ).json()
    audited(
        owner,
        "confirm",
        "expected_entry",
        lambda: run(c, "post", f"/expected-entries/{first.id}/confirm", {"entry_id": paid["id"]}),
    )
    audited(
        owner,
        "skip",
        "expected_entry",
        lambda: run(c, "post", f"/expected-entries/{second.id}/skip"),
    )
    audited(
        owner,
        "end",
        "recurring_item",
        lambda: run(c, "patch", f"/recurring-items/{item_id}", {"state": "ended"}),
    )
    audited(
        owner,
        "setting_period_locking",
        "tenant",
        lambda: run(c, "put", "/settings/period-locking", {"enabled": True}),
    )
    audited(owner, "lock", "period", lambda: run(c, "post", "/periods/2026-10/lock"))
    audited(
        owner,
        "unlock",
        "period",
        lambda: run(c, "post", "/periods/2026-10/unlock", {"reason": "late bill"}),
    )
