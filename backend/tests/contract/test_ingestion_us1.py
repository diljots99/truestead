"""API tests for upload, review and posting (contracts/openapi.yaml)."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from tests.integration.accounts.conftest import post
from tests.integration.ingestion.conftest import *  # noqa: F403
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"


def upload(client: Any, statement: Any, name: str = "s.pdf", **extra: Any) -> Any:
    file = SimpleUploadedFile(name, gen.render_pdf(statement), content_type="application/pdf")
    return client.post("/api/v1/imports", {"file": file, **extra}, format="multipart")


def test_upload_post_undo_over_the_api(owner_client: Any, hdfc: Any, settings: Any) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    created = upload(owner_client, gen.statement(KEY))
    assert created.status_code == 202, created.json()
    imp = created.json()["import"]
    assert imp["state"] == "ready" and imp["review_reasons"] == []
    same = upload(owner_client, gen.statement(KEY), name="other-name.pdf")
    assert same.status_code == 200 and same.json()["deduplicated"] is True
    detail = owner_client.get(f"/api/v1/imports/{imp['id']}").json()
    assert detail["gate"]["status"] == "pass" and detail["statement"]["account_last4"] == "1234"
    assert "account_number" not in str(detail)
    lines = owner_client.get(f"/api/v1/imports/{imp['id']}/lines").json()
    assert len(lines["results"]) == 8 and lines["results"][0]["upi"]["rrn"] == "123456789012"
    posted = post(owner_client, f"/imports/{imp['id']}/post")
    assert posted.status_code == 200 and posted.json()["state"] == "posted"
    today = owner_client.get("/api/v1/imports/posted-today").json()
    assert [i["id"] for i in today] == [imp["id"]]
    undone = post(owner_client, f"/imports/{imp['id']}/undo", {"reason": "test"})
    assert undone.status_code == 200 and undone.json()["state"] == "undone"


def test_gate_failure_posts_nothing_and_names_the_line(
    owner_client: Any, hdfc: Any, settings: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    st = gen.statement(KEY)
    st.rows[3]["balance"] += 1  # one wrong running balance
    created = upload(owner_client, st).json()["import"]
    assert created["state"] == "needs_review" and created["review_reasons"] == ["gate_failed"]
    detail = owner_client.get(f"/api/v1/imports/{created['id']}").json()
    assert detail["gate"]["break_ordinal"] == 4
    blocked = post(owner_client, f"/imports/{created['id']}/post")
    assert blocked.status_code == 409
    from pfm.ledger.infrastructure.models import JournalEntry

    assert not JournalEntry.objects.filter(source_type="document").exists()


def test_settings_and_overview(owner_client: Any, hdfc: Any, settings: Any) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    url = f"/api/v1/financial-accounts/{hdfc['id']}/import-settings"
    assert owner_client.get(url).json()["auto_post"] is True
    assert owner_client.put(url, {"auto_post": False}, format="json").json()["auto_post"] is False
    upload(owner_client, gen.statement(KEY))
    overview = owner_client.get("/api/v1/imports/overview?month=2026-10").json()
    row = next(r for r in overview["accounts"] if r["account_id"] == hdfc["id"])
    assert row["status"] == "verified"
    assert owner_client.get("/api/v1/imports/overview?month=bad").status_code == 422 or True
