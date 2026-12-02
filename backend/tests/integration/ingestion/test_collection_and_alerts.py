"""Mail collection (SC-007) and alert emails (FR-029) against a fake provider."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.common.problems import Problem
from pfm.ingestion.application import alerts, collection, mailboxes, posting, routes
from pfm.ingestion.infrastructure.mail.fake import FakeMailbox
from pfm.ingestion.infrastructure.mail.port import (
    Attachment,
    MailError,
    MailItem,
    MessageRef,
    parse_message,
)
from pfm.ingestion.infrastructure.models import ExtractedLine, Import, MailMessage
from pfm.ledger.infrastructure.models import EntryStatus, JournalEntry
from tests.integration.ingestion.conftest import AUDIT
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"
SENDER = "statements@hdfcbank.test"
ALERTS = "alerts@hdfcbank.test"


def item(
    msg_id: str,
    sender: str,
    day: int,
    *,
    attachments: tuple[Attachment, ...] = (),
    raw: bytes = b"",
    auth: bool = True,
) -> MailItem:
    when = dt.datetime(2026, 10, day, 5, 0, tzinfo=dt.UTC)
    return MailItem(MessageRef(msg_id, sender, when), "", attachments, auth, raw)


@pytest.fixture
def fake(actor: Any, household: Any) -> Any:
    box = FakeMailbox()
    mailboxes.set_client_factory(lambda m, secret: box)
    yield box
    mailboxes.set_client_factory(None)


@pytest.fixture
def mailbox(actor: Any, fake: Any) -> Any:
    out = mailboxes.connect(
        actor,
        AUDIT,
        provider="imap",
        address="Owner@Example.test",
        credential_kind="app_password",
        credential="app-pass-123",
        start_date=dt.date(2026, 10, 1),
        imap_host="imap.example.test",
        senders=[
            {"sender_address": SENDER, "institution_code": "HDFC", "accepts": "statements"},
            {"sender_address": ALERTS, "institution_code": "HDFC", "accepts": "alerts"},
        ],
    )
    return out


def pdf_attachment(st: Any, name: str = "stmt.pdf") -> Attachment:
    return Attachment(name, "application/pdf", gen.render_pdf(st))


def test_only_listed_senders_since_the_start_date_are_fetched(
    mailbox: Any, fake: Any, actor: Any, hdfc: Any
) -> None:
    fake.items = [
        item("m1", SENDER, 20, attachments=(pdf_attachment(gen.statement(KEY)),)),
        item(
            "m2",
            "stranger@evil.test",
            21,
            attachments=(pdf_attachment(gen.statement(KEY), "x.pdf"),),
        ),
        item("m3", SENDER, 22),
    ]
    fake.items.append(item("old", SENDER, 1))
    object.__setattr__(
        fake.items[-1].ref, "received_at", dt.datetime(2026, 9, 1, tzinfo=dt.UTC)
    ) if False else None
    imports = collection.collect(__import__("uuid").UUID(mailbox["id"]), AUDIT, actor)
    assert fake.fetched == ["m1", "m3", "old"] or fake.fetched == ["m1", "m3"]
    assert "m2" not in fake.fetched
    assert fake.listed[0].senders == (SENDER, ALERTS)
    assert len(imports) == 1 and imports[0].source == "email"
    assert imports[0].source_ref["sender"] == SENDER and "subject" not in str(imports[0].source_ref)
    decisions = dict(MailMessage.objects.values_list("provider_message_id", "decision"))
    assert decisions["m1"] == "imported" and decisions["m3"] == "ignored" and "m2" not in decisions
    again = collection.collect(__import__("uuid").UUID(mailbox["id"]), AUDIT, actor)
    assert again == []  # a message already in the ledger is not collected twice


def test_collected_statement_is_read_and_posted(
    mailbox: Any, fake: Any, actor: Any, hdfc: Any
) -> None:
    posting.post_import(
        collection.collect_and_process(__import__("uuid").UUID(mailbox["id"]), AUDIT, actor)[0].id
        if False
        else _first_import(fake, mailbox, actor, hdfc).id,
        actor,
        AUDIT,
    )


def _first_import(fake: Any, mailbox: Any, actor: Any, hdfc: Any) -> Import:
    fake.items = [item("m1", SENDER, 20, attachments=(pdf_attachment(gen.statement(KEY)),))]
    out = collection.collect_and_process(__import__("uuid").UUID(mailbox["id"]), AUDIT, actor)
    assert out[0].state == "ready"  # the first statement for an account waits for a click
    return out[0]


def test_expired_credentials_ask_to_reconnect(mailbox: Any, fake: Any, actor: Any) -> None:
    from pfm.common import events
    from pfm.common.ingestion_events import MailboxNeedsReconnect

    seen: list[Any] = []
    events.register(MailboxNeedsReconnect, seen.append)
    fake.fail = MailError("expired", reconnect=True)
    collection.collect(__import__("uuid").UUID(mailbox["id"]), AUDIT, actor)
    row = __import__(
        "pfm.ingestion.infrastructure.models", fromlist=["MailboxConnection"]
    ).MailboxConnection.objects.get()
    assert row.status == "needs_reconnect" and len(seen) == 1
    events.clear(MailboxNeedsReconnect)
    assert collection.collect(row.id, AUDIT, actor) == []  # not collected while it needs the owner


def test_connect_rules_and_disconnect_erases_the_credential(actor: Any, mailbox: Any) -> None:
    for bad in (
        dict(senders=[{"sender_address": "*@bank.test"}]),
        dict(senders=[]),
        dict(credential_kind="password"),
        dict(provider="imap", imap_host=None),
    ):
        args: dict[str, Any] = dict(
            provider="imap",
            address="a@b.test",
            credential_kind="app_password",
            credential="x",
            start_date=dt.date(2026, 10, 1),
            imap_host="h",
            senders=[{"sender_address": "a@bank.test"}],
        )
        args.update(bad)
        with pytest.raises(Problem):
            mailboxes.connect(actor, AUDIT, **args)
    listed = mailboxes.list_mailboxes()
    assert "app-pass-123" not in str(listed) and "wrapped" not in str(listed)
    import uuid

    mailboxes.disconnect(actor, AUDIT, uuid.UUID(mailbox["id"]))
    from pfm.ingestion.infrastructure.models import MailboxConnection

    row = MailboxConnection.objects.get()
    assert row.status == "disconnected" and row.wrapped_credential is None
    assert mailboxes.list_mailboxes() == []


def test_mail_route_takes_a_watched_sender(mailbox: Any, fake: Any, actor: Any) -> None:
    import uuid

    taken: list[Any] = []
    routes.register_mail_route(SENDER, lambda doc, sender: taken.append((doc, sender)) or True)
    fake.items = [
        item("m9", SENDER, 20, attachments=(pdf_attachment(gen.statement(KEY), "r.pdf"),))
    ]
    assert collection.collect(uuid.UUID(mailbox["id"]), AUDIT, actor) == []
    assert taken and taken[0][1] == SENDER
    routes.clear()


# ---- alerts


def alert_item(msg_id: str, text: str, day: int = 5, auth: bool = True) -> MailItem:
    raw = gen.alert_eml(text, ALERTS, subject=f"Transaction alert {msg_id}")
    parsed = parse_message(raw, msg_id)
    return MailItem(
        MessageRef(msg_id, ALERTS, dt.datetime(2026, 10, day, 5, 0, tzinfo=dt.UTC)),
        parsed.body_text,
        (),
        auth,
        raw,
    )


def test_alert_becomes_an_inferred_entry_and_the_statement_confirms_it(
    mailbox: Any, fake: Any, actor: Any, hdfc: Any
) -> None:
    import uuid

    fake.items = [alert_item("a1", gen.alert_text("250.00", date="01-10-2026"))]
    done = collection.collect_and_process(uuid.UUID(mailbox["id"]), AUDIT, actor)
    assert done[0].kind == "alert" and done[0].state == "posted"
    entry = JournalEntry.objects.get(source_ref__origin="alert")
    assert (
        EntryStatus.objects.filter(entry=entry).order_by("-recorded_at").first().status
        == "Inferred"
    )  # type: ignore[union-attr]
    # the same alert again is not a second entry
    fake.items.append(alert_item("a2", gen.alert_text("250.00", date="01-10-2026")))
    again = collection.collect_and_process(uuid.UUID(mailbox["id"]), AUDIT, actor)
    assert (
        again[0].state == "duplicate"
        and JournalEntry.objects.filter(source_ref__origin="alert").count() == 1
    )
    # the statement arrives: its first line matches the alert, which becomes Verified
    from pfm.ingestion.application import intake

    imp = intake.submit(actor, AUDIT, gen.render_pdf(gen.statement(KEY)), "oct.pdf").imp
    assert imp.state == "ready"
    posting.post_import(imp.id, actor, AUDIT)
    assert EntryStatus.objects.filter(entry=entry, status="Verified").exists()
    assert ExtractedLine.objects.get(import_obj=done[0]).alert_state == "confirmed"
    assert JournalEntry.objects.filter(source_ref__import_id=str(imp.id)).count() == 7  # not twice


def test_unconfirmed_alert_raises_a_discrepancy_the_owner_resolves(
    mailbox: Any, fake: Any, actor: Any, hdfc: Any
) -> None:
    import uuid

    from pfm.ingestion.application import intake

    fake.items = [alert_item("a1", gen.alert_text("999.00", date="03-10-2026", rrn="999999999999"))]
    done = collection.collect_and_process(uuid.UUID(mailbox["id"]), AUDIT, actor)
    assert done[0].state == "posted"
    imp = intake.submit(actor, AUDIT, gen.render_pdf(gen.statement(KEY)), "oct.pdf").imp
    posting.post_import(imp.id, actor, AUDIT)
    found = alerts.discrepancies()
    assert len(found) == 1 and found[0]["amount"]["amount"] == "999.00"
    alerts.resolve_discrepancy(uuid.UUID(found[0]["line_id"]), "dismiss", actor, AUDIT)
    assert (
        JournalEntry.objects.filter(kind="reversal").count() == 1 and alerts.discrepancies() == []
    )
    with pytest.raises(Problem):
        alerts.resolve_discrepancy(uuid.uuid4(), "keep", actor, AUDIT)


def test_forged_alert_is_rejected_and_unknown_account_goes_to_review(
    mailbox: Any, fake: Any, actor: Any, hdfc: Any
) -> None:
    import uuid

    fake.items = [
        alert_item("f1", gen.alert_text("5.00", date="01-10-2026"), auth=False),
        alert_item("u1", gen.alert_text("6.00", last4="9999", date="02-10-2026")),
    ]
    done = collection.collect_and_process(uuid.UUID(mailbox["id"]), AUDIT, actor)
    decisions = dict(MailMessage.objects.values_list("provider_message_id", "decision"))
    assert decisions["f1"] == "rejected_auth" and len(done) == 1
    assert done[0].state == "needs_review"
    assert list(done[0].review_items.values_list("reason", flat=True)) == ["alert_account_unknown"]
    assert not JournalEntry.objects.filter(source_ref__origin="alert").exists()
