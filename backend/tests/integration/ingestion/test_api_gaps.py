"""The remaining API paths: corrections, account creation, filters, owner-only refusals."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from tests.integration.ingestion.conftest import *  # noqa: F403
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"


def upload(client: Any, statement: Any, name: str = "s.pdf", **extra: Any) -> Any:
    file = SimpleUploadedFile(name, gen.render_pdf(statement), content_type="application/pdf")
    return client.post("/api/v1/imports", {"file": file, **extra}, format="multipart")


def post(client: Any, path: str, body: Any = None) -> Any:
    return client.post(
        f"/api/v1{path}", body or {}, format="json", HTTP_IDEMPOTENCY_KEY=f"k-{uuid.uuid4()}"
    )


def test_corrections_and_listing_over_the_api(owner_client: Any, hdfc: Any, settings: Any) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    bad = gen.statement(KEY)
    bad.rows[2]["balance"] += 1
    made = upload(owner_client, bad).json()["import"]
    iid = made["id"]
    lines = owner_client.get(f"/api/v1/imports/{iid}/lines?limit=2").json()
    assert len(lines["results"]) == 2 and lines["next_cursor"]
    more = owner_client.get(
        f"/api/v1/imports/{iid}/lines?cursor={lines['next_cursor']}&limit=bad"
    ).json()
    assert more["results"][0]["ordinal"] == 3
    only = owner_client.get(f"/api/v1/imports/{iid}/lines?dup_status=new").json()
    assert len(only["results"]) == 8
    third = only["results"][2]
    fixed = owner_client.patch(
        f"/api/v1/imports/{iid}/lines/{third['id']}",
        {
            "reason": "misread",
            "running_balance": {
                "amount": str(Decimal(third["running_balance"]["amount"]) - 1),
                "currency": "INR",
            },
        },
        format="json",
    )
    assert fixed.status_code == 200 and fixed.json()["state"] == "ready", fixed.json()
    for field in ({"opening_balance": {"amount": "9999.00", "currency": "INR"}},):
        stmt = owner_client.patch(
            f"/api/v1/imports/{iid}/statement", {"reason": "typo", **field}, format="json"
        )
        assert stmt.status_code == 200 and stmt.json()["state"] == "needs_review"
    assert owner_client.get(
        f"/api/v1/imports?state=needs_review&month=2026-10&kind=statement&account_id={hdfc['id']}"
    ).json()["results"]
    assert owner_client.get("/api/v1/imports?limit=1").status_code == 200
    page = owner_client.get("/api/v1/imports/review-queue?limit=1").json()
    assert (page["results"] and page["next_cursor"] is None) or page["next_cursor"]
    assert owner_client.get(f"/api/v1/imports/{iid}/lines/{third['id']}").status_code in (404, 405)
    bad_value = owner_client.patch(
        f"/api/v1/imports/{iid}/lines/{third['id']}",
        {"reason": "x", "amount": {"amount": "-1", "currency": "INR"}},
        format="json",
    )
    assert bad_value.status_code == 422
    nothing = owner_client.patch(
        f"/api/v1/imports/{iid}/lines/{third['id']}", {"reason": "x"}, format="json"
    )
    assert nothing.status_code == 422
    gone = owner_client.patch(
        f"/api/v1/imports/{iid}/lines/{uuid.uuid4()}",
        {"reason": "x", "description": "d"},
        format="json",
    )
    assert gone.status_code == 404


def test_create_the_account_from_the_statement(owner_client: Any, settings: Any) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    made = upload(owner_client, gen.statement(KEY)).json()["import"]
    assert made["review_reasons"] == ["account_needed"]
    assert post(owner_client, f"/imports/{made['id']}/account", {}).status_code == 422
    created = post(
        owner_client, f"/imports/{made['id']}/account", {"create": {"name": "From statement"}}
    )
    assert created.status_code == 200, created.json()
    assert created.json()["state"] == "ready" and created.json()["account_id"]
    nobody = post(owner_client, f"/imports/{made['id']}/account", {"account_id": str(uuid.uuid4())})
    assert nobody.status_code in (404, 409, 422)


def test_opening_gap_decision_and_confirm_endpoint(
    owner_client: Any, hdfc: Any, settings: Any
) -> None:
    import datetime as dt

    settings.CELERY_TASK_ALWAYS_EAGER = True
    first = upload(owner_client, gen.statement(KEY)).json()["import"]
    assert post(owner_client, f"/imports/{first['id']}/post").status_code == 200
    nov = gen.statement(KEY, start=dt.date(2026, 11, 1), end=dt.date(2026, 11, 30), opening="1.00")
    second = upload(owner_client, nov, "nov.pdf").json()["import"]
    assert second["review_reasons"] == ["opening_gap"]
    done = post(
        owner_client, f"/imports/{second['id']}/opening", {"decision": "accept_gap", "reason": "ok"}
    )
    assert done.status_code == 200 and done.json()["state"] == "ready"
    refused = post(owner_client, f"/imports/{second['id']}/confirm/gate_failed")
    assert refused.status_code == 422
    unknown = post(owner_client, f"/imports/{second['id']}/confirm/nonsense")
    assert unknown.status_code == 422
    unopened = post(owner_client, f"/imports/{second['id']}/confirm/opening_gap")
    assert unopened.status_code == 404
    rerun = post(owner_client, f"/imports/{second['id']}/rerun")
    assert rerun.status_code == 202
    assert owner_client.get(f"/api/v1/imports/{second['id']}/matches").json() == []


def test_upload_refusals(owner_client: Any) -> None:
    assert owner_client.post("/api/v1/imports", {}, format="multipart").status_code == 422
    assert owner_client.get("/api/v1/imports/overview?month=2026-13").status_code == 422
    assert owner_client.get("/api/v1/imports/overview?month=2026-10").status_code == 200
    bogus = owner_client.post(
        "/api/v1/imports/" + str(uuid.uuid4()) + "/replace-document",
        {"file": SimpleUploadedFile("x.pdf", b"x")},
        format="multipart",
    )
    assert bogus.status_code == 404


def test_members_cannot_change_imports(
    owner_client: Any, hdfc: Any, member: Any, settings: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    made = upload(owner_client, gen.statement(KEY)).json()["import"]
    client, _ = member
    iid = made["id"]
    attempts = [
        ("post", f"/imports/{iid}/rerun", {}),
        ("post", f"/imports/{iid}/account", {"account_id": hdfc["id"]}),
        ("post", f"/imports/{iid}/opening", {"decision": "accept_gap"}),
        ("post", f"/imports/{iid}/confirm/opening_gap", {}),
        ("post", f"/imports/{iid}/unlock", {"password": "x"}),
        ("post", f"/imports/{iid}/replace-document", None),
        (
            "post",
            f"/imports/{iid}/mapping",
            {
                "columns": {"date": "a", "description": "b"},
                "date_format": "DD/MM/YYYY",
                "amount_style": "signed_amount",
            },
        ),
        (
            "post",
            f"/imports/{iid}/matches/bulk",
            {"decisions": [{"match_id": str(uuid.uuid4()), "decision": "confirm"}]},
        ),
        (
            "patch",
            f"/imports/{iid}/statement",
            {"reason": "x", "opening_balance": {"amount": "1", "currency": "INR"}},
        ),
        ("put", f"/financial-accounts/{hdfc['id']}/import-settings", {"auto_post": False}),
        ("post", "/mailboxes/" + str(uuid.uuid4()) + "/collect", {}),
        ("patch", "/readers/" + str(uuid.uuid4()), {"status": "retired"}),
        ("put", "/ai-reading", {"enabled": False, "provider": "anthropic", "model": "m"}),
        ("delete", "/ai-reading", None),
        ("post", "/alerts/discrepancies/" + str(uuid.uuid4()) + "/resolve", {"resolution": "keep"}),
    ]
    for method, path, body in attempts:
        kwargs: dict[str, Any] = {"HTTP_IDEMPOTENCY_KEY": f"m-{uuid.uuid4()}"}
        call = getattr(client, method)
        response = (
            call(f"/api/v1{path}", body, format="json", **kwargs)
            if body is not None
            else call(f"/api/v1{path}", **kwargs)
        )
        assert response.status_code in (403, 404, 422), (method, path, response.status_code)


def test_readers_detail_retire_and_resolution_over_the_api(
    owner_client: Any, hdfc: Any, settings: Any
) -> None:
    from pfm.audit.application.services import SYSTEM
    from pfm.ingestion.application import readers

    settings.CELERY_TASK_ALWAYS_EAGER = True
    made = upload(owner_client, gen.statement(KEY)).json()["import"]
    import copy

    definition = copy.deepcopy(gen.definition(KEY))
    definition["key"] = "mine.pdf"
    from pfm.ingestion.infrastructure.models import Import

    reader = readers.submit(definition, [Import.objects.get(id=made["id"]).id], "owner", SYSTEM)
    detail = owner_client.get(f"/api/v1/readers/{reader.id}").json()
    assert detail["key"] == "mine.pdf" and detail["samples"]
    assert (
        owner_client.patch(
            f"/api/v1/readers/{reader.id}", {"status": "active"}, format="json"
        ).status_code
        == 422
    )
    retired = owner_client.patch(
        f"/api/v1/readers/{reader.id}", {"status": "retired"}, format="json"
    )
    assert retired.json()["status"] == "retired"
    bad = owner_client.post(
        f"/api/v1/alerts/discrepancies/{uuid.uuid4()}/resolve",
        {"resolution": "keep"},
        format="json",
    )
    assert bad.status_code == 404
    bad2 = owner_client.post(
        f"/api/v1/alerts/discrepancies/{uuid.uuid4()}/resolve", {"resolution": "zzz"}, format="json"
    )
    assert bad2.status_code == 400
