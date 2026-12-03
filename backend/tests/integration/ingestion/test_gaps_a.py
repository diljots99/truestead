"""Remaining branches, part A: accounts, assistant API, collection, intake, mappings, alerts."""

from __future__ import annotations

import copy
import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from pfm.accounts.application import ingestion_support as support
from pfm.common.problems import NotVisible, Problem
from pfm.ingestion.api import views
from pfm.ingestion.application import (
    alerts,
    assistant,
    collection,
    intake,
    mailboxes,
    mappings,
    routes,
)
from pfm.ingestion.domain import engine
from pfm.ingestion.infrastructure.mail.fake import FakeMailbox
from pfm.ingestion.infrastructure.mail.port import Attachment, MailError, MailItem, MessageRef
from pfm.ingestion.infrastructure.models import ExtractedLine, Import, MailboxConnection
from tests.integration.accounts.conftest import inr, payload
from tests.integration.accounts.conftest import post as api_post
from tests.integration.ingestion.conftest import AUDIT
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"
SENDER, ALERTS = "statements@hdfcbank.test", "alerts@hdfcbank.test"


def upload(client: Any, st: Any, name: str = "s.pdf", **extra: Any) -> Any:
    file = SimpleUploadedFile(name, gen.render_pdf(st), content_type="application/pdf")
    return client.post("/api/v1/imports", {"file": file, **extra}, format="multipart")


def idem(client: Any, path: str, body: Any = None) -> Any:
    return client.post(
        f"/api/v1{path}", body or {}, format="json", HTTP_IDEMPOTENCY_KEY=f"g-{uuid.uuid4()}"
    )


# ---- accounts support


def test_account_found_by_its_blind_index_and_other_support_edges(
    owner_client: Any, folks: Any, actor: Any
) -> None:
    body = payload(folks, account_number="50100123451234", nickname="With number")
    made = api_post(owner_client, "/financial-accounts", body).json()
    index = support.blind_index_of("50100123451234")
    found = support.find_accounts(
        number_index=index, institution_code=None, last4=None, is_card=False
    )
    assert [a.id for a in found] == [uuid.UUID(made["id"])]
    from pfm.accounts.infrastructure.models import Statement

    assert support.mark_cleared(actor, AUDIT, Statement(account_id=uuid.UUID(made["id"])), []) == 0  # type: ignore[arg-type]
    st = support.create_import_statement(
        actor,
        AUDIT,
        uuid.UUID(made["id"]),
        dt.date(2026, 10, 1),
        dt.date(2026, 10, 31),
        Decimal("1"),
        Decimal("1"),
        None,  # type: ignore[arg-type]
    )
    support.retire_import_statement(AUDIT, st.id, "first")
    support.retire_import_statement(AUDIT, st.id, "again")


# ---- assistant API surfaces


def test_assistant_api_without_and_with_credentials(
    owner_client: Any, hdfc: Any, settings: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    anon = APIClient()
    assert anon.get("/api/v1/assistant/readers").status_code in (401, 403)
    bad = APIClient()
    bad.credentials(HTTP_AUTHORIZATION="Bearer notatoken")
    assert bad.get("/api/v1/assistant/readers").status_code in (401, 403)
    ok = APIClient()
    ok.credentials(HTTP_AUTHORIZATION="Basic abc")
    assert ok.get("/api/v1/assistant/readers").status_code in (401, 403)
    grant = owner_client.post(
        "/api/v1/assistant/grants",
        {
            "client_name": "A",
            "scopes": ["readers:read", "statements:read_for_review", "readers:submit"],
            "redaction": "strict",
        },
        format="json",
    ).json()
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {grant['token']}")
    assert client.get("/api/v1/reader-schema").status_code == 200
    # a sheet waiting for a reader shows rows, not words
    sheet = SimpleUploadedFile("x.xlsx", gen.render_xlsx(gen.render_rows(gen.statement(KEY))))
    imp = owner_client.post(
        "/api/v1/imports", {"file": sheet, "account_id": hdfc["id"]}, format="multipart"
    ).json()["import"]
    layout = client.get(f"/api/v1/assistant/review-statements/{imp['id']}/text").json()
    assert layout["lines"][0]["cells"][0] == "Txn Date"
    # a statement waiting for something else is not listed
    upload(owner_client, gen.statement(KEY, last4="9999"), "other.pdf")
    listed = client.get("/api/v1/assistant/review-statements").json()
    assert [r["import_id"] for r in listed] == [imp["id"]]
    # a reader exists: list (summary) and detail
    from pfm.ingestion.application import readers

    pdf_imp = Import.objects.get(source_ref__input="pdf", state="needs_review")
    definition = copy.deepcopy(gen.definition(KEY))
    definition["key"] = "gap.reader"
    reader = readers.submit(definition, [pdf_imp.id], "owner", AUDIT)
    names = [r["key"] for r in client.get("/api/v1/assistant/readers").json()]
    assert names == ["gap.reader"]
    assert client.get(f"/api/v1/assistant/readers/{reader.id}").json()["samples"]
    assert assistant.get_reader(reader.id)["key"] == "gap.reader"
    # a sample statement is visible even though it is not waiting for a reader
    assert client.get(f"/api/v1/assistant/review-statements/{pdf_imp.id}/text").status_code == 200


# ---- views


def test_big_upload_confirm_bulk_and_resolution_over_the_api(
    owner_client: Any, hdfc: Any, settings: Any, monkeypatch: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    monkeypatch.setattr(views, "MAX_UPLOAD", 10)
    assert upload(owner_client, gen.statement(KEY)).status_code == 422
    monkeypatch.undo()
    typed = api_post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-10-05",
            "description": "ATM",
            "amount": inr("2000.00"),
            "from_account_id": hdfc["ledger_account_id"],
        },
    )
    assert typed.status_code == 201
    made = upload(owner_client, gen.statement(KEY)).json()["import"]
    assert made["review_reasons"] == ["duplicates_to_decide"]
    match = owner_client.get(f"/api/v1/imports/{made['id']}/matches").json()[0]
    assert match["entry_summary"]["description"] == "ATM"
    done = idem(
        owner_client,
        f"/imports/{made['id']}/matches/bulk",
        {"decisions": [{"match_id": match["id"], "decision": "confirm"}]},
    )
    assert done.status_code == 200 and done.json()["state"] == "ready"
    stray = idem(
        owner_client,
        f"/imports/{made['id']}/matches/bulk",
        {"decisions": [{"match_id": str(uuid.uuid4()), "decision": "confirm"}]},
    )
    assert stray.status_code == 404


def test_confirm_endpoint_success_and_listing_cursors(
    owner_client: Any, hdfc: Any, settings: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    first = upload(owner_client, gen.statement(KEY)).json()["import"]
    idem(owner_client, f"/imports/{first['id']}/post")
    nov = gen.statement(KEY, start=dt.date(2026, 11, 1), end=dt.date(2026, 11, 30), opening="1.00")
    second = upload(owner_client, nov, "nov.pdf").json()["import"]
    ok = idem(owner_client, f"/imports/{second['id']}/confirm/opening_gap")
    assert ok.status_code == 200 and ok.json()["state"] == "ready"
    assert owner_client.get("/api/v1/imports?limit=1").json()["next_cursor"]
    first_page = owner_client.get("/api/v1/imports?limit=1").json()
    nxt = owner_client.get(f"/api/v1/imports?limit=1&cursor={first_page['next_cursor']}").json()
    assert nxt["results"][0]["id"] != first_page["results"][0]["id"]
    third = upload(owner_client, gen.statement(KEY, last4="9999"), "z.pdf").json()["import"]
    fourth = upload(owner_client, gen.statement(KEY, last4="8888"), "y.pdf").json()["import"]
    queue = owner_client.get("/api/v1/imports/review-queue?limit=1").json()
    assert queue["next_cursor"]
    more = owner_client.get(
        f"/api/v1/imports/review-queue?limit=1&cursor={queue['next_cursor']}"
    ).json()
    assert more["results"]
    del third, fourth
    from pfm.ingestion.application import queries

    imp = Import.objects.get(id=first["id"])
    imp.posted_at = imp.posted_at - dt.timedelta(days=3)
    imp.save(update_fields=["posted_at"])
    assert queries.posted_today() == []


def test_two_matching_accounts_ask_which(owner_client: Any, folks: Any, settings: Any) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    for name in ("One", "Two"):
        api_post(owner_client, "/financial-accounts", payload(folks, nickname=name))
    made = upload(owner_client, gen.statement(KEY)).json()["import"]
    assert made["review_reasons"] == ["account_ambiguous"]
    detail = owner_client.get(f"/api/v1/imports/{made['id']}").json()
    assert {c["name"] for c in detail["candidate_accounts"]} == {"One", "Two"}


# ---- overview statuses


def test_overview_covers_every_status(owner_client: Any, make_account: Any, settings: Any) -> None:
    from pfm.ingestion.infrastructure.models import ExtractedStatement

    names = {
        "posted": "posted",
        "in_review": "needs_review",
        "verified": "ready",
        "processing": "reading",
    }
    ids: dict[str, str] = {}
    for status, state in names.items():
        acct = make_account(nickname=f"A {status}", last4=str(1000 + len(ids)))
        ids[status] = acct["id"]
        doc = SimpleUploadedFile(
            f"{status}.pdf", gen.render_pdf(gen.statement(KEY, last4=str(7000 + len(ids))))
        )
        from pfm.documents.application import services

        stored = services.store(doc.read(), f"{status}.pdf", AUDIT, source="ingestion").document
        imp = Import.objects.create(
            document_id=stored.id, account_id=uuid.UUID(acct["id"]), state=state, statement_id=None
        )
        ExtractedStatement.objects.create(import_obj=imp, period_end=dt.date(2026, 10, 31))
    make_account(nickname="Nothing", last4="4444")
    rows = {
        r["name"]: r["status"]
        for r in owner_client.get("/api/v1/imports/overview?month=2026-10").json()["accounts"]
    }
    assert rows["A posted"] == "posted" and rows["A in_review"] == "in_review"
    assert rows["A verified"] == "verified" and rows["A processing"] == "processing"
    assert rows["Nothing"] == "missing"
    from pfm.accounts.infrastructure.models import FinancialAccount

    FinancialAccount.objects.filter(nickname="Nothing").update(statements_expected=False)
    rows = {
        r["name"]: r["status"]
        for r in owner_client.get("/api/v1/imports/overview?month=2026-10").json()["accounts"]
    }
    assert rows["Nothing"] == "not_expected"


# ---- intake, mailboxes, mappings


def test_intake_replacement_target_and_queued_dispatch(
    actor: Any, household: Any, monkeypatch: Any, settings: Any
) -> None:
    from pfm.ingestion.infrastructure import tasks

    with pytest.raises(NotVisible):
        intake.create_import(
            gen.render_pdf(gen.statement(KEY)), "a.pdf", AUDIT, supersedes=uuid.uuid4()
        )
    settings.CELERY_TASK_ALWAYS_EAGER = False
    queued: list[Any] = []
    monkeypatch.setattr(tasks.process_import, "delay", lambda *a: queued.append(a))
    out = intake.submit(actor, AUDIT, gen.render_pdf(gen.statement(KEY)), "q.pdf")
    assert out.created and len(queued) == 1 and out.imp.state == "received"


def test_default_imap_client(actor: Any) -> None:
    mailboxes.set_client_factory(None)
    box = mailboxes.connect(
        actor,
        AUDIT,
        provider="imap",
        address="a@b.test",
        credential_kind="app_password",
        credential="pw",
        start_date=dt.date(2026, 10, 1),
        imap_host="imap.example.test",
        senders=[{"sender_address": "s@bank.test"}],
    )
    client = mailboxes.client_for(MailboxConnection.objects.get(id=box["id"]))
    assert type(client).__name__ == "ImapClient"


def test_mapping_refusals(owner_client: Any, actor: Any, hdfc: Any, settings: Any) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    pdf = upload(owner_client, gen.statement(KEY)).json()["import"]
    base = {
        "columns": {"date": "Txn Date", "description": "Description"},
        "date_format": "DD/MM/YYYY",
        "amount_style": "signed_amount",
    }
    with pytest.raises(Problem, match="spreadsheets"):
        mappings.preview(Import.objects.get(id=pdf["id"]))
    sheet = SimpleUploadedFile(
        "m.xlsx", gen.render_xlsx(gen.render_rows(gen.statement(KEY, last4="9999")))
    )
    imp = owner_client.post("/api/v1/imports", {"file": sheet}, format="multipart").json()["import"]
    iid = uuid.UUID(imp["id"])
    with pytest.raises(NotVisible):
        mappings.save_mapping(uuid.uuid4(), base, actor, AUDIT)
    with pytest.raises(Problem, match="amounts are shown"):
        mappings.save_mapping(iid, {**base, "amount_style": "weird"}, actor, AUDIT)
    with pytest.raises(Problem, match="amount column"):
        mappings.save_mapping(iid, base, actor, AUDIT)
    with pytest.raises(Problem, match="no column called"):
        mappings.save_mapping(
            iid,
            {
                **base,
                "columns": {"date": "Nope", "description": "Description", "amount": "Withdrawal"},
            },
            actor,
            AUDIT,
        )
    with pytest.raises(Problem):
        mappings.save_mapping(
            iid,
            {**base, "name": "x" * 300, "columns": {**base["columns"], "amount": "Withdrawal"}},
            actor,
            AUDIT,
        )
    posted = Import.objects.get(id=pdf["id"])
    posted.state = "posted"
    posted.save(update_fields=["state"])
    with pytest.raises(Problem, match="posted"):
        mappings.save_mapping(posted.id, base, actor, AUDIT)
    empty = engine.Extraction("k")
    mappings.apply_sheet_facts(Import.objects.get(id=iid), empty)
    assert "period_start" not in empty.fields


def test_sheet_post_records_the_row_and_declared_balances(
    owner_client: Any, hdfc: Any, settings: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    st = gen.statement(KEY)
    sheet = SimpleUploadedFile("m.xlsx", gen.render_xlsx(gen.render_rows(st)))
    imp = owner_client.post(
        "/api/v1/imports", {"file": sheet, "account_id": hdfc["id"]}, format="multipart"
    ).json()["import"]
    mapping = {
        "columns": {
            "date": "Txn Date",
            "description": "Description",
            "debit": "Withdrawal",
            "credit": "Deposit",
            "balance": "Balance",
        },
        "date_format": "DD/MM/YYYY",
        "amount_style": "separate_debit_credit",
    }
    saved = idem(owner_client, f"/imports/{imp['id']}/mapping", mapping).json()
    assert saved["state"] == "ready"
    edited = owner_client.patch(
        f"/api/v1/imports/{imp['id']}/statement",
        {
            "reason": "owner knows",
            "closing_balance": {"amount": str(st.closing + 1), "currency": "INR"},
        },
        format="json",
    ).json()
    assert (
        edited["statement"]["balances_declared_by_owner"] is True
        and edited["state"] == "needs_review"
    )
    desc = owner_client.get(f"/api/v1/imports/{imp['id']}/lines").json()["results"][0]
    renamed = owner_client.patch(
        f"/api/v1/imports/{imp['id']}/lines/{desc['id']}",
        {"reason": "clearer", "description": "Tea shop"},
        format="json",
    )
    assert renamed.status_code == 200
    back = owner_client.patch(
        f"/api/v1/imports/{imp['id']}/statement",
        {"reason": "undo", "closing_balance": {"amount": str(st.closing), "currency": "INR"}},
        format="json",
    ).json()
    assert back["state"] == "ready"
    posted = idem(owner_client, f"/imports/{imp['id']}/post")
    assert posted.status_code == 200
    from pfm.documents.application.links import links_for_document

    assert any(
        link["locator"] and link["locator"].get("row")
        for link in links_for_document(uuid.UUID(imp["document_id"]))
    )


# ---- collection and alerts


def item(
    msg_id: str,
    sender: str,
    day: int,
    *,
    attachments: tuple[Attachment, ...] = (),
    raw: bytes = b"",
    auth: bool = True,
) -> MailItem:
    return MailItem(
        MessageRef(msg_id, sender, dt.datetime(2026, 10, day, 5, 0, tzinfo=dt.UTC)),
        "",
        attachments,
        auth,
        raw,
    )


class Loose(FakeMailbox):
    """A provider that ignores the query, to prove the second check on our side."""

    def list_messages(self, query: Any) -> list[MessageRef]:
        return [i.ref for i in self.items]


@pytest.fixture
def mbox(actor: Any, household: Any) -> Any:
    out = mailboxes.connect(
        actor,
        AUDIT,
        provider="imap",
        address="o@example.test",
        credential_kind="app_password",
        credential="pw",
        start_date=dt.date(2026, 10, 10),
        imap_host="h",
        senders=[
            {"sender_address": SENDER, "institution_code": "HDFC", "accepts": "both"},
            {"sender_address": ALERTS, "institution_code": "HDFC", "accepts": "alerts"},
        ],
    )
    yield uuid.UUID(out["id"])
    mailboxes.set_client_factory(None)


def test_collection_branches(mbox: Any, actor: Any, hdfc: Any) -> None:
    pdf = Attachment("s.pdf", "application/pdf", gen.render_pdf(gen.statement(KEY)))
    note = Attachment("note.txt", "text/plain", b"hello")
    box = Loose()
    box.items = [
        item("o1", "stranger@evil.test", 20, attachments=(pdf,)),
        item("o2", SENDER, 5, attachments=(pdf,)),  # before the start date
        item("o3", ALERTS, 20, attachments=(pdf,)),  # an alert sender with an attachment
        item("o4", SENDER, 21, attachments=(note,)),  # no statement among the attachments
        item("o5", SENDER, 22, attachments=(pdf, pdf)),  # the same file twice
    ]
    mailboxes.set_client_factory(lambda m, s: box)
    made = collection.collect(mbox, AUDIT, actor)
    assert len(made) == 1
    decisions = dict(
        __import__(
            "pfm.ingestion.infrastructure.models", fromlist=["x"]
        ).MailMessage.objects.values_list("provider_message_id", "decision")
    )
    assert decisions == {"o3": "ignored", "o4": "ignored", "o5": "imported"}
    # a route that declines leaves the message to the normal path
    routes.register_mail_route(SENDER, lambda doc, sender: False)
    box.items = [
        item(
            "r1",
            SENDER,
            23,
            attachments=(
                Attachment(
                    "r.pdf", "application/pdf", gen.render_pdf(gen.statement(KEY, last4="9999"))
                ),
            ),
        )
    ]
    assert len(collection.collect(mbox, AUDIT, actor)) == 1
    routes.clear()
    # the same attachment again arrives in another message: not a second import
    box.items = [
        item(
            "r2",
            SENDER,
            24,
            attachments=(
                Attachment(
                    "r.pdf", "application/pdf", gen.render_pdf(gen.statement(KEY, last4="9999"))
                ),
            ),
        )
    ]
    assert collection.collect(mbox, AUDIT, actor) == []


def test_a_provider_error_then_recovery(mbox: Any, actor: Any) -> None:
    box = FakeMailbox(fail=MailError("temporary"))
    mailboxes.set_client_factory(lambda m, s: box)
    collection.collect(mbox, AUDIT, actor)
    row = MailboxConnection.objects.get()
    assert row.status == "error" and row.last_error == "temporary"
    box.fail = None
    collection.collect(mbox, AUDIT, actor)
    assert MailboxConnection.objects.get().status == "active"
    from pfm.ingestion.infrastructure import tasks

    box.items = []
    assert tasks.collect_mail() == 0


def test_alert_reading_failures(mbox: Any, actor: Any, hdfc: Any, household: Any) -> None:
    def alert_item(msg_id: str, text: str) -> MailItem:
        from pfm.ingestion.infrastructure.mail.port import parse_message

        raw = gen.alert_eml(text, ALERTS, subject=f"alert {msg_id}")
        parsed = parse_message(raw, msg_id)
        return MailItem(
            MessageRef(msg_id, ALERTS, dt.datetime(2026, 10, 20, tzinfo=dt.UTC)),
            parsed.body_text,
            (),
            True,
            raw,
        )

    box = FakeMailbox(
        items=[
            alert_item("u1", "A message with nothing a reader knows"),
            alert_item(
                "u2",
                "Dear Customer, has been debited from account XX1234 on 99-99-9999 please call",
            ),
        ]
    )
    mailboxes.set_client_factory(lambda m, s: box)
    done = collection.collect_and_process(mbox, AUDIT, actor)
    assert {i.state for i in done} == {"failed"} and len(done) == 2
    assert (
        alerts._select(
            __import__("pfm.ingestion.domain.layout", fromlist=["x"]).layout_from_text("no")
        )
        is None
    )


def test_discrepancy_helpers(actor: Any, hdfc: Any) -> None:
    assert (
        alerts.flag_discrepancies(
            None, uuid.UUID(hdfc["id"]), dt.date(2026, 10, 1), dt.date(2026, 10, 31), []
        )
        == []
    )  # type: ignore[arg-type]
    assert ExtractedLine.objects.count() == 0
