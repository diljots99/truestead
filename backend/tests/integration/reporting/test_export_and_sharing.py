"""Export, share links, guest access and the saved-report API, end to end (T049-T093)."""

from __future__ import annotations

import datetime as dt
import io
import re
from decimal import Decimal
from typing import Any

import pytest
from openpyxl import load_workbook
from rest_framework.test import APIClient

from pfm.reporting.infrastructure.models import ReportExport, ShareLink
from tests.conftest import make_user

pytestmark = pytest.mark.django_db
PARAMS = {
    "type": "income_expense",
    "period": {"kind": "month", "start": "2026-11-01", "end": "2026-11-30"},
}
PASSWORD = "a long enough password"
KEY = "k" * 20


@pytest.fixture
def reauth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pfm.reporting.api.views.recently_authenticated", lambda r: True)


def make_export(client: APIClient, key: str = KEY, fmt: str = "xlsx") -> dict[str, Any]:
    response = client.post(
        "/api/v1/report-exports",
        {"params": PARAMS, "format": fmt},
        format="json",
        headers={"Idempotency-Key": key},
    )
    assert response.status_code == 202, response.content
    return dict(response.json())


def make_link(
    client: APIClient, export_id: str, key: str = "l" * 20, **extra: Any
) -> dict[str, Any]:
    response = client.post(
        "/api/v1/share-links",
        {"export_id": export_id, "password": PASSWORD, **extra},
        format="json",
        headers={"Idempotency-Key": key},
    )
    assert response.status_code == 201, response.content
    body = dict(response.json())
    body["token"] = body["url"].rsplit("/", 1)[1]
    return body


def unlock(token: str, password: str = PASSWORD) -> Any:
    return APIClient().post(
        f"/api/v1/public/share-links/{token}/unlock", {"password": password}, format="json"
    )


def test_period_names_resolve_in_the_indian_financial_year(
    owner_client: APIClient, book: Any
) -> None:
    fy = owner_client.get("/api/v1/report-periods?kind=fy&year=2025").json()
    assert (fy["start"], fy["end"], fy["label"]) == ("2025-04-01", "2026-03-31", "FY 2025-26")
    q3 = owner_client.get("/api/v1/report-periods?kind=fy_quarter&year=2026&index=3").json()
    assert (q3["start"], q3["end"], q3["label"]) == ("2026-10-01", "2026-12-31", "Q3 FY 2026-27")
    assert (
        owner_client.get("/api/v1/report-periods?kind=month&year=2026&index=13").status_code == 422
    )
    assert owner_client.get("/api/v1/report-periods?kind=nope&year=2026").status_code == 422
    assert owner_client.get("/api/v1/report-periods").status_code == 422


def test_generate_and_reject_bad_requests(owner_client: APIClient, book: Any) -> None:
    out = owner_client.post("/api/v1/reports/generate", PARAMS, format="json").json()
    assert out["statements"][0]["totals"]["income"] == ["100000.00"]
    assert out["stamp"]["result_hash"] and out["checks"] == []
    assert (
        owner_client.post("/api/v1/reports/generate", {"type": "x"}, format="json").status_code
        == 422
    )


def test_saved_reports_round_trip_and_resave(
    owner_client: APIClient, book: Any, actor: Any
) -> None:
    created = owner_client.post(
        "/api/v1/saved-reports",
        {"name": "Nov", "params": PARAMS},
        format="json",
        headers={"Idempotency-Key": "s" * 20},
    )
    assert created.status_code == 201
    rid = created.json()["id"]
    listing = owner_client.get("/api/v1/saved-reports?type=income_expense").json()
    assert listing["results"][0]["name"] == "Nov"
    assert owner_client.get("/api/v1/saved-reports?type=cash_flow").json()["results"] == []
    assert owner_client.get(f"/api/v1/saved-reports/{rid}").json()["report"]["statements"]
    renamed = owner_client.patch(f"/api/v1/saved-reports/{rid}", {"name": "Nov 26"}, format="json")
    assert renamed.json()["name"] == "Nov 26"
    again = owner_client.post(f"/api/v1/saved-reports/{rid}/regenerate").json()
    assert again["outcome"] == "identical" and again["differences"] == []
    from pfm.audit.application.services import AuditActor
    from pfm.reporting.application import saved_reports

    audit = AuditActor("user", str(actor.user_id), "api", "")
    successor = saved_reports.resave(actor, __import__("uuid").UUID(rid), audit)
    assert saved_reports.get(actor, successor.id).name == "Nov 26"
    assert owner_client.delete(f"/api/v1/saved-reports/{successor.id}").status_code == 204


def test_export_needs_reauth_then_stores_a_vault_copy_that_reads_back(
    owner_client: APIClient, book: Any, reauth: None
) -> None:
    first = make_export(owner_client)
    assert first["status"] == "succeeded" and first["document_id"]
    assert ReportExport.objects.get(id=first["id"]).content_hash
    again = make_export(owner_client)  # same key: the same export, nothing doubled
    assert again["id"] == first["id"] and ReportExport.objects.count() == 1
    body = owner_client.get(f"/api/v1/report-exports/{first['id']}/content")
    assert body.status_code == 200 and body["Cache-Control"] == "private, no-store"
    workbook = load_workbook(io.BytesIO(body.content))
    cells = {
        c.value for row in workbook.worksheets[0].iter_rows() for c in row if c.value is not None
    }
    assert Decimal("100000.00") in cells and "Check" in workbook.sheetnames
    listed = owner_client.get("/api/v1/report-exports").json()["results"]
    assert [x["id"] for x in listed] == [first["id"]]
    assert owner_client.get(f"/api/v1/report-exports/{first['id']}").json()["report_type"] == (
        "income_expense"
    )


def test_export_of_a_saved_report_and_the_error_cases(
    owner_client: APIClient, book: Any, reauth: None
) -> None:
    rid = owner_client.post(
        "/api/v1/saved-reports",
        {"name": "Nov", "params": PARAMS},
        format="json",
        headers={"Idempotency-Key": "s" * 20},
    ).json()["id"]
    ok = owner_client.post(
        "/api/v1/report-exports",
        {"saved_report_id": rid, "format": "xlsx"},
        format="json",
        headers={"Idempotency-Key": "e" * 20},
    )
    assert ok.status_code == 202 and ok.json()["status"] == "succeeded"
    neither = owner_client.post(
        "/api/v1/report-exports",
        {"format": "xlsx"},
        format="json",
        headers={"Idempotency-Key": "n" * 20},
    )
    assert neither.status_code == 422
    unknown = owner_client.post(
        "/api/v1/report-exports",
        {"params": PARAMS, "format": "xlsx", "extra": 1},
        format="json",
        headers={"Idempotency-Key": "u" * 20},
    )
    assert unknown.status_code == 400


def test_export_without_recent_reauth_is_refused(owner_client: APIClient, book: Any) -> None:
    response = owner_client.post(
        "/api/v1/report-exports",
        {"params": PARAMS, "format": "xlsx"},
        format="json",
        headers={"Idempotency-Key": "r" * 20},
    )
    assert response.status_code == 401 and response.json()["code"] == "reauthentication_required"
    assert ReportExport.objects.count() == 0


def test_pdf_without_the_engine_fails_in_plain_words_and_keeps_nothing(
    owner_client: APIClient, book: Any, reauth: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sys

    from pfm.documents.infrastructure.models import Document

    before = Document.objects.count()
    monkeypatch.setitem(sys.modules, "weasyprint", None)
    out = make_export(owner_client, key="p" * 20, fmt="pdf")
    assert out["status"] == "failed" and "Excel" in out["failure_reason"]
    assert out["document_id"] is None and Document.objects.count() == before
    assert owner_client.get(f"/api/v1/report-exports/{out['id']}/content").status_code == 404


def test_the_pdf_page_is_escaped_and_stamped() -> None:
    from pfm.reporting.infrastructure import render_pdf

    report = {
        "stamp": {
            "generated_at": "2026-11-30T06:30:00+00:00",
            "data_state": "provisional",
            "to_date": True,
            "incomplete": True,
            "result_hash": "a" * 64,
        },
        "checks": [{"name": "n<b>", "ok": False}, {"name": "ok", "ok": True}],
        "statements": [
            {
                "title": "<script>x</script>",
                "columns": [{"label": "Nov"}],
                "sections": [
                    {
                        "label": "S",
                        "lines": [
                            {"label": "<i>a</i>", "level": 1, "values": ["1.00"]},
                            {"label": "b", "level": 0, "values": [None]},
                        ],
                    }
                ],
                "notes": [{"severity": "warning", "text": "<n>"}],
            }
        ],
    }
    html = render_pdf.build_html(report)
    assert "<script>" not in html and "&lt;script&gt;" in html and "Unknown" in html
    assert "to date" in html and "incomplete" in html and "Do not rely on this report" in html


def test_a_member_cannot_see_the_owners_exports(
    owner_client: APIClient, member: Any, book: Any, reauth: None
) -> None:
    out = make_export(owner_client)
    client, _ = member
    assert client.get(f"/api/v1/report-exports/{out['id']}").status_code == 404
    assert client.get("/api/v1/report-exports").json()["results"] == []
    assert client.get("/api/v1/share-links").status_code == 403
    assert client.get("/api/v1/guest-grants").status_code == 403


def test_share_link_flow_with_limits_and_revocation(
    owner_client: APIClient, book: Any, reauth: None
) -> None:
    export_id = make_export(owner_client)["id"]
    short = owner_client.post(
        "/api/v1/share-links",
        {"export_id": export_id, "password": "short"},
        format="json",
        headers={"Idempotency-Key": "z" * 20},
    )
    assert short.status_code == 400
    link = make_link(owner_client, export_id, max_downloads=1)
    token = link["token"]
    assert ShareLink.objects.get(id=link["id"]).token_hash != token  # only the hash is stored
    wrong = unlock(token, "not the password")
    unknown = unlock("nonsense")
    assert wrong.status_code == 401 and wrong.json()["code"] == "wrong_password"
    assert unknown.status_code == 404 and unknown.json()["code"] == "link_unavailable"
    ok = unlock(token).json()
    assert ok["file_kind"] == "xlsx" and ok["ticket"]
    anon = APIClient()
    content = f"/api/v1/public/share-links/{token}/content"
    assert anon.get(content).status_code == 404  # no ticket
    assert anon.get(content, headers={"X-Download-Ticket": "bad"}).status_code == 404
    file = anon.get(content, headers={"X-Download-Ticket": ok["ticket"]})
    assert file.status_code == 200
    assert file["Cache-Control"] == "private, no-store" and file["X-Robots-Tag"] == "noindex"
    again = anon.get(content, headers={"X-Download-Ticket": ok["ticket"]})
    assert again.status_code == 404  # a ticket works once
    assert unlock(token).status_code == 404  # the one allowed download is spent
    shown = owner_client.get("/api/v1/share-links").json()["results"][0]
    assert shown["state"] == "exhausted" and shown["download_count"] == 1
    log = owner_client.get(f"/api/v1/share-links/{link['id']}/access-log").json()["results"]
    assert {"bad_password", "unlocked", "downloaded"} <= {e["outcome"] for e in log}
    revoked = owner_client.post(f"/api/v1/share-links/{link['id']}/revoke").json()
    assert revoked["state"] in ("revoked", "exhausted")


def test_a_ticket_cannot_be_used_on_another_link(
    owner_client: APIClient, book: Any, reauth: None
) -> None:
    export_id = make_export(owner_client)["id"]
    first = make_link(owner_client, export_id)
    second = make_link(owner_client, export_id, key="m" * 20)
    ticket = unlock(first["token"]).json()["ticket"]
    other = APIClient().get(
        f"/api/v1/public/share-links/{second['token']}/content",
        headers={"X-Download-Ticket": ticket},
    )
    assert other.status_code == 404


def test_ten_wrong_passwords_lock_the_link_even_for_the_right_one(
    owner_client: APIClient, book: Any, reauth: None
) -> None:
    token = make_link(owner_client, make_export(owner_client)["id"])["token"]
    for _ in range(10):
        assert unlock(token, "bad").status_code == 401
    locked = unlock(token)
    assert locked.status_code == 429 and locked.json()["code"] == "too_many_attempts"


def test_an_expired_link_and_a_removed_vault_file_both_stop_the_link(
    owner_client: APIClient, book: Any, reauth: None, fixed_clock: Any
) -> None:
    export = make_export(owner_client)
    token = make_link(owner_client, export["id"])["token"]
    row = ReportExport.objects.get(id=export["id"])
    owner_client.delete(f"/api/v1/documents/{row.document_id}")
    assert unlock(token).status_code == 404
    second = make_export(owner_client, key="y" * 20, fmt="xlsx")
    other_token = make_link(owner_client, second["id"], key="q" * 20, expires_in_days=1)["token"]
    fixed_clock._at += dt.timedelta(days=2)
    assert unlock(other_token).status_code == 404


def test_a_ticket_expires_after_five_minutes(
    owner_client: APIClient, book: Any, reauth: None, fixed_clock: Any
) -> None:
    token = make_link(owner_client, make_export(owner_client)["id"])["token"]
    ticket = unlock(token).json()["ticket"]
    fixed_clock._at += dt.timedelta(minutes=6)
    late = APIClient().get(
        f"/api/v1/public/share-links/{token}/content", headers={"X-Download-Ticket": ticket}
    )
    assert late.status_code == 404


def invite(owner: APIClient, export_id: str, key: str = "g" * 20, **extra: Any) -> Any:
    return owner.post(
        "/api/v1/guest-grants",
        {
            "email": "Adviser@Example.test",
            "expires_at": dt.datetime(2026, 12, 30, tzinfo=dt.UTC).isoformat(),
            "periods": [{"start": "2026-04-01", "end": "2027-03-31"}],
            "pack_kinds": ["income_expense"],
            "export_ids": [export_id],
            **extra,
        },
        format="json",
        headers={"Idempotency-Key": key},
    )


def test_guest_sees_only_granted_packs_and_nothing_else(
    owner_client: APIClient, book: Any, reauth: None
) -> None:
    export_id = make_export(owner_client)["id"]
    created = invite(owner_client, export_id)
    assert created.status_code == 201
    grant = created.json()
    assert grant["email_masked"] == "a***@example.test" and grant["export_ids"] == [export_id]
    token = re.search(r"/guest/invitation/(.+)$", created["X-Invitation-Url"]).group(1)  # type: ignore[union-attr]
    anon = APIClient()
    seen = anon.get(f"/api/v1/public/guest-invitations/{token}").json()
    assert seen["household_name"] == "Sample household"
    assert anon.get("/api/v1/public/guest-invitations/nonsense").status_code == 404
    assert anon.post(f"/api/v1/public/guest-invitations/{token}/accept").status_code == 204
    assert anon.post(f"/api/v1/public/guest-invitations/{token}/accept").status_code == 404  # once
    from django.contrib.auth import get_user_model

    guest = get_user_model().objects.get(email="adviser@example.test")
    assert not guest.has_usable_password()
    client = APIClient()
    client.force_authenticate(guest)
    packs = client.get("/api/v1/guest/packs").json()
    assert [p["export_id"] for p in packs] == [export_id] and packs[0][
        "report_type"
    ] == "income_expense"
    assert client.get(f"/api/v1/guest/packs/{export_id}/content").status_code == 200
    stranger = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/api/v1/guest/packs/{stranger}/content").status_code == 404
    for path in (
        "/api/v1/saved-reports",
        "/api/v1/report-exports",
        "/api/v1/investments/portfolio",
    ):
        assert client.get(path).status_code in (401, 403, 404)
    log = owner_client.get(f"/api/v1/guest-grants/{grant['id']}/access-log").json()["results"]
    assert {"list", "download"} <= {e["action"] for e in log}
    assert owner_client.get("/api/v1/guest-grants").json()["results"][0]["last_access_at"]
    revoked = owner_client.post(f"/api/v1/guest-grants/{grant['id']}/revoke").json()
    assert revoked["status"] == "revoked"
    assert client.get("/api/v1/guest/packs").status_code in (401, 403, 404)


def test_guest_grant_scope_updates_and_limits(
    owner_client: APIClient, book: Any, reauth: None
) -> None:
    export_id = make_export(owner_client)["id"]
    outside = invite(
        owner_client, export_id, periods=[{"start": "2025-04-01", "end": "2026-03-31"}]
    )
    assert outside.status_code == 422
    wrong_kind = invite(owner_client, export_id, pack_kinds=["balance_sheet"])
    assert wrong_kind.status_code == 422
    past = invite(owner_client, export_id, expires_at="2020-01-01T00:00:00Z")
    assert past.status_code == 422
    grant = invite(owner_client, export_id).json()
    url = f"/api/v1/guest-grants/{grant['id']}"
    updated = owner_client.patch(
        url,
        {"expires_at": "2027-01-30T00:00:00Z", "export_ids": [], "pack_kinds": ["income_expense"]},
        format="json",
    )
    assert updated.status_code == 200 and updated.json()["export_ids"] == []
    relinked = owner_client.patch(url, {"export_ids": [export_id]}, format="json")
    assert relinked.json()["export_ids"] == [export_id]
    assert (
        owner_client.patch(url, {"expires_at": "2020-01-01T00:00:00Z"}, format="json").status_code
        == 422
    )
    owner_client.post(f"{url}/revoke")
    assert owner_client.patch(url, {"pack_kinds": ["cash_flow"]}, format="json").status_code == 422


def test_drill_down_net_worth_and_tenant_isolation(
    owner_client: APIClient, book: Any, other_household: Any
) -> None:
    out = owner_client.post("/api/v1/reports/generate", PARAMS, format="json").json()
    descriptor = next(
        ln["drill"]
        for s in out["statements"][0]["sections"]
        for ln in s["lines"]
        if ln.get("drill")
    )
    page = owner_client.post(
        "/api/v1/reports/drill-down", {"descriptor": descriptor, "limit": 5}, format="json"
    ).json()
    assert page["count"] >= 1 and page["items"]
    broken = owner_client.post("/api/v1/reports/drill-down", {"limit": 5}, format="json")
    assert broken.status_code == 422
    worth = owner_client.get("/api/v1/positions/net-worth?as_of=2026-11-30").json()
    assert worth["net_worth"] == {"amount": "137000.00", "currency": "INR"}
    assert owner_client.get("/api/v1/positions/net-worth").status_code == 422
    assert (
        owner_client.get("/api/v1/positions/net-worth?as_of=2026-11-30&view=x").status_code == 422
    )
    owner_client.post(
        "/api/v1/saved-reports",
        {"name": "Mine", "params": PARAMS},
        format="json",
        headers={"Idempotency-Key": "i" * 20},
    )
    from pfm.common.tenancy import tenant_context
    from pfm.reporting.infrastructure.models import GeneratedReport

    with tenant_context(other_household["tenant"].id):
        assert GeneratedReport.objects.count() == 0


def test_a_guest_role_member_cannot_use_household_endpoints(
    owner_client: APIClient, book: Any, reauth: None
) -> None:
    created = invite(owner_client, make_export(owner_client)["id"])
    token = re.search(r"/guest/invitation/(.+)$", created["X-Invitation-Url"]).group(1)  # type: ignore[union-attr]
    APIClient().post(f"/api/v1/public/guest-invitations/{token}/accept")
    from django.contrib.auth import get_user_model

    client = APIClient()
    client.force_authenticate(get_user_model().objects.get(email="adviser@example.test"))
    assert client.get("/api/v1/ledger-accounts").status_code == 403
    assert (
        make_user("outsider@example.test") and client.get("/api/v1/guest/packs").status_code == 200
    )
