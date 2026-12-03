"""Every ingestion endpoint, collector and grant is household-scoped (SC-010)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from pfm.common import tenancy
from tests.integration.ingestion.conftest import *  # noqa: F403
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"
ASSISTANT_SCOPES = ["readers:read", "statements:read_for_review", "imports:rerun"]


def upload(client: Any) -> dict[str, Any]:
    data = gen.render_pdf(gen.statement(KEY))
    file = SimpleUploadedFile("s.pdf", data, content_type="application/pdf")
    return client.post("/api/v1/imports", {"file": file}, format="multipart").json()["import"]  # type: ignore[no-any-return]


def test_another_household_sees_nothing_and_can_change_nothing(
    owner_client: Any, hdfc: Any, settings: Any, household: Any, other_household: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    created = upload(owner_client)
    mailbox = owner_client.post(
        "/api/v1/mailboxes",
        {
            "provider": "imap",
            "address": "o@x.test",
            "credential_kind": "app_password",
            "credential": "pw",
            "start_date": "2026-10-01",
            "imap_host": "h",
            "senders": [{"sender_address": "a@b.test"}],
        },
        format="json",
    ).json()
    grant = owner_client.post(
        "/api/v1/assistant/grants", {"client_name": "A", "scopes": ASSISTANT_SCOPES}, format="json"
    ).json()
    stranger = APIClient()
    stranger.force_authenticate(other_household["owner"])
    iid, mid, gid = created["id"], mailbox["id"], grant["id"]
    with tenancy.tenant_context(other_household["tenant"].id):
        assert stranger.get("/api/v1/imports").json()["results"] == []
        assert stranger.get("/api/v1/mailboxes").json() == []
        assert stranger.get("/api/v1/assistant/grants").json() == []
        assert stranger.get("/api/v1/imports/posted-today").json() == []
        assert stranger.get("/api/v1/imports/review-queue").json()["results"] == []
        assert stranger.get("/api/v1/alerts/discrepancies").json() == []
        cases: list[tuple[str, str, Any]] = [
            ("get", f"/api/v1/imports/{iid}", None),
            ("get", f"/api/v1/imports/{iid}/lines", None),
            ("get", f"/api/v1/imports/{iid}/matches", None),
            ("get", f"/api/v1/imports/{iid}/mapping", None),
            ("post", f"/api/v1/imports/{iid}/post", {}),
            ("post", f"/api/v1/imports/{iid}/undo", {"reason": "x"}),
            ("post", f"/api/v1/imports/{iid}/rerun", {}),
            ("patch", f"/api/v1/imports/{iid}/statement", {"reason": "x"}),
            ("patch", f"/api/v1/mailboxes/{mid}", {"start_date": "2026-01-01"}),
            ("delete", f"/api/v1/mailboxes/{mid}", None),
            ("post", f"/api/v1/mailboxes/{mid}/collect", {}),
            ("delete", f"/api/v1/assistant/grants/{gid}", None),
            ("get", f"/api/v1/assistant/grants/{gid}/activity", None),
            ("get", f"/api/v1/financial-accounts/{hdfc['id']}/import-settings", None),
            ("get", f"/api/v1/readers/{uuid.uuid4()}", None),
        ]
        for method, path, body in cases:
            kwargs: dict[str, Any] = {"HTTP_IDEMPOTENCY_KEY": f"iso-{uuid.uuid4()}"}
            if body is not None:
                kwargs["format"] = "json"
                response = getattr(stranger, method)(path, body, **kwargs)
            else:
                response = getattr(stranger, method)(path, **kwargs)
            # a stranger gets "not found" or a refusal, and nothing changes for the owner
            if path.endswith("/activity"):  # a list: empty for a stranger
                assert response.json() == []
                continue
            assert response.status_code in (403, 404, 422), (method, path, response.status_code)
    assert owner_client.get(f"/api/v1/imports/{iid}").json()["state"] == "ready"
    holder = APIClient()
    holder.credentials(HTTP_AUTHORIZATION=f"Bearer {grant['token']}")
    assert holder.get("/api/v1/assistant/readers").status_code == 200


def test_a_member_cannot_post_undo_or_connect(
    owner_client: Any, hdfc: Any, member: Any, settings: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    created = upload(owner_client)
    client, _membership = member
    mailbox = {
        "provider": "imap",
        "address": "a@b.test",
        "credential_kind": "app_password",
        "credential": "x",
        "start_date": "2026-10-01",
        "imap_host": "h",
        "senders": [{"sender_address": "a@b.test"}],
    }
    for path, body in [
        (f"/api/v1/imports/{created['id']}/post", {}),
        (f"/api/v1/imports/{created['id']}/undo", {"reason": "x"}),
        ("/api/v1/assistant/grants", {"client_name": "x", "scopes": ["readers:read"]}),
        ("/api/v1/mailboxes", mailbox),
    ]:
        response = client.post(path, body, format="json", HTTP_IDEMPOTENCY_KEY=f"m-{uuid.uuid4()}")
        assert response.status_code in (403, 404), (path, response.status_code)
