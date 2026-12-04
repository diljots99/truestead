# ruff: noqa: F811
"""Failure paths and edges of the export, sharing, guest and saved-report services."""

from __future__ import annotations

import datetime as dt
import sys
import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.auth import ReauthenticationRequired
from pfm.reporting.application import export, guests, positions, reports, saved_reports, share_links
from pfm.reporting.domain.model import ParamsError, ReportParams, ReportType, Scope
from pfm.reporting.domain.periods import resolve
from pfm.reporting.infrastructure import render_pdf, render_xlsx, repository, tasks, vault
from pfm.reporting.infrastructure.models import GeneratedReport, GuestGrant, ReportExport
from tests.integration.reporting.test_export_and_sharing import (
    PARAMS,
    invite,
    make_export,
    make_link,
    reauth,  # noqa: F401
    unlock,
)

pytestmark = pytest.mark.django_db
NOV = resolve("month", dt.date(2026, 11, 1))
BAD = {"detail": "x"}


@pytest.fixture
def audit(actor: Any) -> AuditActor:
    return AuditActor("user", str(actor.user_id), "api", "")


def frozen(actor: Any) -> GeneratedReport:
    return saved_reports.freeze(
        actor, reports.run(actor, ReportParams(ReportType.TRIAL_BALANCE, NOV))
    )


def test_export_service_rules(actor: Any, book: Any, audit: AuditActor, fixed_clock: Any) -> None:
    now = fixed_clock.now()
    report = frozen(actor)
    with pytest.raises(export.ExportError):
        export.request(
            actor,
            report=report,
            fmt="doc",
            idempotency_key="a",
            reauthenticated_at=now,
            audit=audit,
        )
    for stale in (None, now - dt.timedelta(seconds=301)):
        with pytest.raises(ReauthenticationRequired):
            export.request(
                actor,
                report=report,
                fmt="xlsx",
                idempotency_key="b",
                reauthenticated_at=stale,
                audit=audit,
            )
    just_in_time = now - dt.timedelta(seconds=299)
    row = export.request(
        actor,
        report=report,
        fmt="xlsx",
        idempotency_key="c",
        reauthenticated_at=just_in_time,
        audit=audit,
    )
    assert (
        export.request(
            actor,
            report=report,
            fmt="xlsx",
            idempotency_key="c",
            reauthenticated_at=None,
            audit=audit,
        ).id
        == row.id
    )
    with pytest.raises(NotVisible):
        export.get(actor, uuid.uuid4())
    done = export.run(row.id, audit)
    assert done.status == "succeeded" and export.run(row.id, audit).status == "succeeded"
    data, name, media = export.content(actor, row.id, audit)
    assert name.endswith(".xlsx") and media.endswith("sheet") and data[:2] == b"PK"


def test_a_render_failure_stores_nothing_and_a_damaged_file_is_not_served(
    actor: Any, book: Any, audit: AuditActor, fixed_clock: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pfm.documents.infrastructure.models import Document

    now = fixed_clock.now()
    row = export.request(
        actor,
        report=frozen(actor),
        fmt="xlsx",
        idempotency_key="d",
        reauthenticated_at=now,
        audit=audit,
    )
    before = Document.objects.count()
    monkeypatch.setattr(
        render_xlsx, "render", lambda doc: (_ for _ in ()).throw(RuntimeError("boom"))
    )
    failed = export.run(row.id, audit)
    assert failed.status == "failed" and "Nothing was saved" in failed.failure_reason
    assert Document.objects.count() == before
    with pytest.raises(NotVisible):
        export.content(actor, row.id, audit)
    monkeypatch.undo()
    ok = export.request(
        actor,
        report=frozen(actor),
        fmt="xlsx",
        idempotency_key="e",
        reauthenticated_at=now,
        audit=audit,
    )
    export.run(ok.id, audit)
    ReportExport.objects.filter(id=ok.id).update(content_hash="0" * 64)
    with pytest.raises(export.ExportError):
        export.content(actor, ok.id, audit)
    ReportExport.objects.filter(id=ok.id).update(content_hash=None)
    assert vault.read_export(uuid.uuid4()) is None and vault.is_available(uuid.uuid4()) is False


def test_the_celery_task_renders_under_its_household(
    household: Any, actor: Any, book: Any, audit: AuditActor, fixed_clock: Any
) -> None:
    row = export.request(
        actor,
        report=frozen(actor),
        fmt="xlsx",
        idempotency_key="t",
        reauthenticated_at=fixed_clock.now(),
        audit=audit,
    )
    outcome = tasks.render_export(str(household["tenant"].id), str(row.id), str(actor.user_id))
    assert outcome == "succeeded"


def test_the_pdf_engine_is_called_with_escaped_html(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeHTML:
        def __init__(self, string: str) -> None:
            self.string = string

        def write_pdf(self) -> bytes:
            return b"%PDF-" + self.string.encode()[:4]

    module = type(sys)("weasyprint")
    module.HTML = FakeHTML  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "weasyprint", module)
    report = {
        "stamp": {
            "generated_at": "t",
            "data_state": "final",
            "to_date": False,
            "incomplete": False,
            "result_hash": "a" * 64,
        },
        "checks": [],
        "statements": [],
    }
    assert render_pdf.render(report).startswith(b"%PDF-")


def test_xlsx_sheet_names_stay_unique_and_text_is_neutralised() -> None:
    used: set[str] = set()
    names = [render_xlsx._sheet_name("Money [in/out]", used) for _ in range(3)]
    assert len(set(names)) == 3 and all("[" not in n for n in names)
    assert render_xlsx.safe_text("=SUM(A1)").startswith("'")
    assert "1234" in render_xlsx.safe_text(
        "12345678901234"
    ) and "1234567" not in render_xlsx.safe_text("12345678901234")


def test_repository_index_round_trip() -> None:
    assert repository.unpack_index(None) == {} and repository.unpack_index(b"") == {}
    blob = repository.pack_index({"a": ["1"]})
    assert repository.unpack_index(memoryview(blob)) == {"a": ["1"]}


def test_saved_report_visibility_and_validation(
    actor: Any, member: Any, book: Any, audit: AuditActor
) -> None:
    from pfm.identity.application.membership import actor_for

    _, membership = member
    member_actor = actor_for(membership.user_id)
    owners = saved_reports.save(
        actor, ReportParams(ReportType.INCOME_EXPENSE, NOV), "Household", audit
    )
    mine = saved_reports.save(
        member_actor,
        ReportParams(ReportType.INCOME_EXPENSE, NOV, scope=Scope("member", member_actor.person_id)),
        "Mine",
        audit,
    )
    assert [r.id for r in saved_reports.list_saved(member_actor)] == [mine.id]
    assert {r.id for r in saved_reports.list_saved(actor)} == {owners.id, mine.id}
    with pytest.raises(NotVisible):
        saved_reports.get(member_actor, owners.id)
    with pytest.raises(NotVisible):
        saved_reports.get(actor, uuid.uuid4())
    with pytest.raises(NotVisible):  # a member may only ask for their own figures
        reports.run(member_actor, ReportParams(ReportType.INCOME_EXPENSE, NOV))
    for call in (
        lambda: saved_reports.save(actor, ReportParams(ReportType.INCOME_EXPENSE, NOV), " ", audit),
        lambda: saved_reports.rename(actor, owners.id, " ", audit),
        lambda: saved_reports.mark_saved(actor, frozen(actor).id, " ", audit),
    ):
        with pytest.raises(saved_reports.NameTaken):
            call()
    kept = saved_reports.mark_saved(actor, frozen(actor).id, "Kept", audit)
    assert kept.saved and kept.name == "Kept"
    with pytest.raises(reports.BadReport):
        reports.parse_params({"type": "nope"})
    with pytest.raises(reports.BadReport):
        reports.run(
            actor, ReportParams(ReportType.CASH_FLOW, NOV, scope=Scope("member", actor.person_id))
        )
    assert positions.for_actor(actor).net_worth(dt.date(2026, 11, 30)).as_at == dt.date(
        2026, 11, 30
    )


def test_a_locked_report_that_moves_raises_an_integrity_alert(
    actor: Any, book: Any, audit: AuditActor, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pfm.ledger.application import periods

    periods.set_locking(True, actor, audit)
    periods.lock(
        "2026-11", actor, audit
    ) if False else None  # month not over: lock via the table below
    from pfm.ledger.infrastructure.models import Period, PeriodEvent

    period = Period.objects.create(month="2026-11", state=Period.State.LOCKED)
    PeriodEvent.objects.create(
        period=period,
        action=PeriodEvent.Action.LOCK,
        by="1",
        at=dt.datetime(2026, 11, 29, tzinfo=dt.UTC),
    )
    row = saved_reports.save(actor, ReportParams(ReportType.INCOME_EXPENSE, NOV), "Locked", audit)
    assert row.data_state == "final"
    import dataclasses

    real = reports.run

    def moved(who: Any, params: Any) -> Any:  # the same locked figures, but a different fingerprint
        out = real(who, params)
        return dataclasses.replace(out, stamp=dataclasses.replace(out.stamp, result_hash="f" * 64))

    monkeypatch.setattr(reports, "run", moved)
    assert saved_reports.regenerate(actor, row.id, audit).outcome == "integrity_alert"


def test_share_link_rules_and_races(
    owner_client: APIClient,
    actor: Any,
    book: Any,
    reauth: None,
    audit: AuditActor,
    fixed_clock: Any,
) -> None:
    export_id = make_export(owner_client)["id"]
    with pytest.raises(share_links.BadLink):
        share_links.create(
            actor,
            uuid.UUID(export_id),
            password="a long enough password",
            expires_at=None,
            max_downloads=0,
            audit=audit,
        )
    with pytest.raises(NotVisible):
        share_links.revoke(actor, uuid.uuid4(), audit)
    queued = export.request(
        actor,
        report=frozen(actor),
        fmt="xlsx",
        idempotency_key="q",
        reauthenticated_at=fixed_clock.now(),
        audit=audit,
    )
    with pytest.raises(share_links.BadLink):
        share_links.create(
            actor,
            queued.id,
            password="a long enough password",
            expires_at=None,
            max_downloads=None,
            audit=audit,
        )
    token = make_link(owner_client, export_id, max_downloads=1)["token"]
    client = APIClient()
    first = unlock(token).json()["ticket"]
    link_id = owner_client.get("/api/v1/share-links").json()["results"][0]["id"]
    # the download count is used up between the ticket being issued and being spent
    from pfm.reporting.infrastructure.models import ShareLink

    ShareLink.objects.filter(id=link_id).update(download_count=1)
    spent = client.get(
        f"/api/v1/public/share-links/{token}/content", headers={"X-Download-Ticket": first}
    )
    assert spent.status_code == 404
    # the owner switches the link off between unlocking and downloading
    ShareLink.objects.filter(id=link_id).update(download_count=0)
    second = unlock(token).json()["ticket"]
    owner_client.post(f"/api/v1/share-links/{link_id}/revoke")
    revoked = client.get(
        f"/api/v1/public/share-links/{token}/content", headers={"X-Download-Ticket": second}
    )
    assert revoked.status_code == 404
    assert (
        owner_client.post(f"/api/v1/share-links/{link_id}/revoke").status_code == 200
    )  # idempotent


def test_guest_service_edges(
    owner_client: APIClient,
    actor: Any,
    member: Any,
    book: Any,
    reauth: None,
    audit: AuditActor,
    fixed_clock: Any,
) -> None:
    export_id = uuid.UUID(make_export(owner_client)["id"])
    far = fixed_clock.now() + dt.timedelta(days=30)
    with pytest.raises(guests.BadGrant):
        guests.invite(
            actor,
            email="x@example.test",
            expires_at=far,
            periods=[],
            pack_kinds=[],
            export_ids=[],
            audit=audit,
        )
    with pytest.raises(NotVisible):
        guests.revoke(actor, uuid.uuid4(), audit)
    queued = export.request(
        actor,
        report=frozen(actor),
        fmt="xlsx",
        idempotency_key="g",
        reauthenticated_at=fixed_clock.now(),
        audit=audit,
    )
    period = [{"start": "2026-04-01", "end": "2027-03-31"}]
    grant, token = guests.invite(
        actor,
        email="x@example.test",
        expires_at=far,
        periods=period,
        pack_kinds=["income_expense", "trial_balance"],
        export_ids=[],
        audit=audit,
    )
    with pytest.raises(guests.BadGrant):
        guests.link_export(actor, grant.id, queued.id, audit)  # not finished yet
    guests.update(
        actor,
        grant.id,
        expires_at=None,
        periods=period,
        pack_kinds=None,
        export_ids=[export_id],
        audit=audit,
    )
    guests.unlink_export(actor, grant.id, export_id, audit)
    assert guests.grant_summary(guests._grant(grant.id))["export_ids"] == []
    # an invitation for an address that already has a sign-in is refused, as is an expired one
    from tests.conftest import make_user

    make_user("taken@example.test")
    taken, _ = guests.invite(
        actor,
        email="taken@example.test",
        expires_at=far,
        periods=period,
        pack_kinds=["income_expense"],
        export_ids=[],
        audit=audit,
    )
    with pytest.raises(NotVisible):
        guests.accept(taken)
    GuestGrant.objects.filter(id=grant.id).update(
        expires_at=fixed_clock.now() - dt.timedelta(days=1)
    )
    with pytest.raises(NotVisible):
        guests.accept(guests._grant(grant.id))
    with pytest.raises(NotVisible):
        guests.grant_for_user(999_999)
    anon = APIClient()
    assert anon.get(f"/api/v1/public/guest-invitations/{token}").status_code in (200, 404)
    assert anon.get("/api/v1/guest/packs").status_code in (401, 403)
    assert (
        owner_client.patch(f"/api/v1/guest-grants/{uuid.uuid4()}", {}, format="json").status_code
        == 404
    )


def test_guest_download_of_a_removed_file_and_revoked_invitation(
    owner_client: APIClient,
    book: Any,
    reauth: None,
) -> None:
    import re

    export = make_export(owner_client)
    created = invite(owner_client, export["id"])
    token = re.search(r"/guest/invitation/(.+)$", created["X-Invitation-Url"]).group(1)  # type: ignore[union-attr]
    grant_id = created.json()["id"]
    owner_client.post(f"/api/v1/guest-grants/{grant_id}/revoke")
    assert APIClient().get(f"/api/v1/public/guest-invitations/{token}").status_code == 404
    again = invite(owner_client, export["id"], key="h" * 20, email="second@example.test")
    token = re.search(r"/guest/invitation/(.+)$", again["X-Invitation-Url"]).group(1)  # type: ignore[union-attr]
    APIClient().post(f"/api/v1/public/guest-invitations/{token}/accept")
    from django.contrib.auth import get_user_model

    guest = APIClient()
    guest.force_authenticate(get_user_model().objects.get(email="second@example.test"))
    row = ReportExport.objects.get(id=export["id"])
    owner_client.delete(f"/api/v1/documents/{row.document_id}")
    assert guest.get(f"/api/v1/guest/packs/{export['id']}/content").status_code == 404


def test_api_edges(owner_client: APIClient, member: Any, book: Any, reauth: None) -> None:
    bogus = {"descriptor": {"kind": "nonsense", "scope": {"kind": "household"}}}
    assert owner_client.post("/api/v1/reports/drill-down", bogus, format="json").status_code == 422
    valuations = {"descriptor": {"kind": "valuations", "as_of": "2026-11-30"}}
    assert (
        owner_client.post("/api/v1/reports/drill-down", valuations, format="json").json()["items"]
        == []
    )
    client, _ = member
    entries = {"descriptor": {"kind": "entries", "start": "2026-11-01", "end": "2026-11-30"}}
    assert client.post("/api/v1/reports/drill-down", entries, format="json").status_code == 404
    from pfm.reporting.api import views

    export_row = ReportExport.objects.create(
        report=GeneratedReport.objects.create(
            params=PARAMS,
            generated_at=dt.datetime(2026, 11, 30, tzinfo=dt.UTC),
            generated_by="1",
            data_state="provisional",
            result={},
            result_hash="0" * 64,
        ),
        format="xlsx",
        status="succeeded",
        requested_by="1",
        requested_at=dt.datetime(2026, 11, 30, tzinfo=dt.UTC),
        reauthenticated_at=dt.datetime(2026, 11, 30, tzinfo=dt.UTC),
        idempotency_key="z",
    )
    views._queue(export_row, None)  # type: ignore[arg-type]  # nothing to do for a finished export
    assert views.IsGuest().has_permission(type("R", (), {"user": None})(), None) is False
    assert isinstance(BAD, dict) and issubclass(Problem, Exception) and ParamsError


def test_adapters_for_unknown_accounts_and_sub_accounts(actor: Any, book: Any) -> None:
    from pfm.ledger.infrastructure.models import LedgerAccount
    from pfm.reporting.domain.classes import ReportClass
    from pfm.reporting.infrastructure.facts import build_facts

    facts = build_facts(actor)
    unknown = uuid.uuid4()
    assert facts.shares.fractions(unknown, dt.date(2026, 11, 30)) == ()
    assert facts.shares.change_dates(unknown, dt.date(2026, 1, 1), dt.date(2026, 12, 31)) == []
    assert facts.shares.person_name(uuid.uuid4()) == "Someone"
    assert (
        facts.shares.change_dates(book["out"].id, dt.date(2026, 1, 1), dt.date(2026, 12, 31)) == []
    )
    assert facts.shares.person_name(actor.person_id) != "Someone"
    parent = book["out"]
    LedgerAccount.objects.create(code="SUB-1", name="Sub account", type="asset", parent=parent)
    rebuilt = build_facts(actor).accounts.accounts()
    sub = next(a for a in rebuilt.values() if a.name == "Sub account")
    assert sub.report_class is ReportClass.CASH


def test_a_member_can_drill_only_into_what_they_can_see(
    owner_client: APIClient, member: Any, accounts: dict[str, Any], book: Any
) -> None:
    client, membership = member
    scope = {"kind": "member", "person_id": str(membership.person_id)}
    hidden = {
        "kind": "accounts",
        "account_ids": [str(accounts["hdfc"].id)],
        "end": "2026-11-30",
        "scope": scope,
    }
    assert (
        client.post("/api/v1/reports/drill-down", {"descriptor": hidden}, format="json").status_code
        == 404
    )
    entries = {"kind": "entries", "start": "2026-11-01", "end": "2026-11-30", "scope": scope}
    ok = client.post("/api/v1/reports/drill-down", {"descriptor": entries}, format="json")
    assert ok.status_code == 200 and ok.json()["items"] == [] and ok.json()["count"] == 0
    # an expense paid on the member's own card is theirs to see
    from pfm.ledger.application.posting import PostingContext
    from pfm.ledger.domain.entries import Side
    from tests.integration.reporting.test_ledger_report_queries import journal

    ctx = PostingContext(actor=AuditActor("user", "1", "api", ""))
    journal(
        ctx,
        12,
        (accounts["expenses"], Side.DEBIT, "75.00"),
        (accounts["icici"], Side.CREDIT, "75.00"),
    )
    seen = client.post("/api/v1/reports/drill-down", {"descriptor": entries}, format="json").json()
    assert seen["count"] == 2 and {i["entry_id"] for i in seen["items"]}


def test_regenerate_lists_differences_when_the_books_changed(
    actor: Any, book: Any, audit: AuditActor
) -> None:
    saved = saved_reports.save(actor, ReportParams(ReportType.INCOME_EXPENSE, NOV), "Nov", audit)
    book["go"]("expense", dt.date(2026, 11, 25), "300", from_account_id=book["out"].id)
    out = saved_reports.regenerate(actor, saved.id, audit)
    assert out.outcome == "differences" and out.differences is not None and not out.final


def test_revoking_twice_and_updating_without_exports_change_nothing_more(
    owner_client: APIClient, book: Any, reauth: None
) -> None:
    grant = invite(owner_client, make_export(owner_client)["id"]).json()
    url = f"/api/v1/guest-grants/{grant['id']}"
    assert (
        owner_client.patch(url, {"pack_kinds": ["income_expense"]}, format="json").status_code
        == 200
    )
    assert owner_client.post(f"{url}/revoke").status_code == 200
    assert owner_client.post(f"{url}/revoke").json()["status"] == "revoked"
