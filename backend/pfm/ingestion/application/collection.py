"""Collect statements and alerts from a connected mailbox (FR-027 to FR-029, R10).

Only mail from a listed sender since the start date is asked for, so out-of-scope mail is never
listed or downloaded (SC-007). Each message is recorded once in the collection ledger (no subject
or body); statements go to intake as email imports, alerts become Inferred entries.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common import events
from pfm.common.clock import get_clock
from pfm.common.ingestion_events import MailboxNeedsReconnect
from pfm.common.problems import NotVisible
from pfm.common.tenancy import current_tenant_id
from pfm.documents.application import services as documents
from pfm.ingestion.application import intake, mailboxes, routes
from pfm.ingestion.infrastructure.mail.port import (
    MailError,
    MailItem,
    MailQuery,
    sender_in_scope,
)
from pfm.ingestion.infrastructure.models import (
    Import,
    MailboxConnection,
    MailboxSender,
    MailMessage,
)

STATEMENT_TYPES = {
    ".pdf": "application/pdf",
    ".xlsx": "xlsx",
    ".xls": "xls",
    ".csv": "csv",
}


def _is_statement(filename: str) -> bool:
    return any(filename.lower().endswith(ext) for ext in STATEMENT_TYPES)


def _record(
    mailbox: MailboxConnection, item: MailItem, decision: str, import_id: uuid.UUID | None, by: str
) -> None:
    MailMessage.objects.create(
        mailbox=mailbox,
        provider_message_id=item.ref.message_id,
        sender=item.ref.sender,
        received_at=item.ref.received_at,
        decision=decision,
        import_id=import_id,
        created_by=by,
    )


def _source_ref(mailbox: MailboxConnection, item: MailItem) -> dict[str, Any]:
    return {
        "mailbox_id": str(mailbox.id),
        "provider_message_id": item.ref.message_id,
        "sender": item.ref.sender,
        "received_at": item.ref.received_at.isoformat(),
    }


def _handle(
    mailbox: MailboxConnection, item: MailItem, rule: MailboxSender, audit: AuditActor, actor: Any
) -> list[Import]:
    made: list[Import] = []
    sender = item.ref.sender
    for route in routes.route_for(sender):
        for att in item.attachments:
            stored = documents.store(att.data, att.filename, audit, source="email")
            if route.handler(stored.document.id, sender):
                _record(mailbox, item, "imported", None, audit.actor_id)
                return made
    if rule.accepts in ("alerts", "both") and not item.attachments:
        if not item.authenticated:
            _record(mailbox, item, "rejected_auth", None, audit.actor_id)
            return made
        created = intake.create_import(
            item.raw or item.body_text.encode(),
            f"alert-{item.ref.message_id}.eml",
            audit,
            source="email",
            source_ref=_source_ref(mailbox, item),
            kind="alert",
            issuer_hint=rule.institution_code,
        )
        _record(mailbox, item, "alert", created.imp.id, audit.actor_id)
        if created.created:
            made.append(created.imp)
        return made
    if rule.accepts in ("statements", "both"):
        first: Import | None = None
        for att in item.attachments:
            if not _is_statement(att.filename):
                continue
            created = intake.create_import(
                att.data,
                att.filename,
                audit,
                source="email",
                source_ref=_source_ref(mailbox, item),
                issuer_hint=rule.institution_code or sender,
            )
            first = first or created.imp
            if created.created:
                made.append(created.imp)
        if first is not None:
            _record(mailbox, item, "imported", first.id, audit.actor_id)
            return made
    _record(mailbox, item, "ignored", None, audit.actor_id)
    return made


def collect(mailbox_id: uuid.UUID, audit: AuditActor, actor: Any) -> list[Import]:
    """One collection run for one mailbox. Returns the imports it created (not yet read)."""
    mailbox = MailboxConnection.objects.filter(id=mailbox_id).first()
    if mailbox is None:
        raise NotVisible("No such mailbox.")
    if mailbox.status not in ("active", "error"):
        return []
    senders = list(MailboxSender.objects.filter(mailbox=mailbox))
    allowed = tuple(s.sender_address for s in senders)
    by_sender = {s.sender_address: s for s in senders}
    query = MailQuery(allowed, mailbox.start_date, tuple(mailbox.folders))
    created: list[Import] = []
    try:
        client = mailboxes.client_for(mailbox)
        known = set(
            MailMessage.objects.filter(mailbox=mailbox).values_list(
                "provider_message_id", flat=True
            )
        )
        for ref in client.list_messages(query):
            if ref.message_id in known:
                continue
            item = client.fetch(ref)
            if not sender_in_scope(item.ref.sender, allowed):
                continue  # second check: never kept, never recorded
            if item.ref.received_at.date() < mailbox.start_date:
                continue
            with transaction.atomic():
                created += _handle(mailbox, item, by_sender[item.ref.sender.lower()], audit, actor)
    except MailError as exc:
        mailbox.last_error = str(exc)[:200]
        mailbox.status = "needs_reconnect" if exc.reconnect else "error"
        mailbox.save(update_fields=["last_error", "status"])
        record_audit(
            audit,
            "collection_error",
            "ingestion_mailbox",
            mailbox.id,
            after={"reconnect": exc.reconnect},
        )
        if exc.reconnect:
            events.publish(MailboxNeedsReconnect(current_tenant_id(), mailbox.id, mailbox.address))
        return created
    mailbox.last_collected_at, mailbox.last_error = get_clock().now(), None
    if mailbox.status == "error":
        mailbox.status = "active"
    mailbox.save(update_fields=["last_collected_at", "last_error", "status"])
    return created


def collect_and_process(mailbox_id: uuid.UUID, audit: AuditActor, actor: Any) -> list[Import]:
    from pfm.ingestion.application import runner

    imports = collect(mailbox_id, audit, actor)
    return [runner.process(i.id) for i in imports]
