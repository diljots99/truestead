"""Mailbox connections (FR-027, FR-030): connect, scope, disconnect.

Access is explicit, read-only and scoped to the senders the owner lists. A credential is an OAuth
refresh token or an app password (never the main password), wrapped with the vault key service and
never returned. Disconnecting erases it.
"""

from __future__ import annotations

import datetime as dt
import re
import uuid
from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.common.problems import NotVisible, Problem
from pfm.documents.application import keys
from pfm.identity.application.membership import Actor
from pfm.ingestion.application.errors import OwnerOnly
from pfm.ingestion.infrastructure.mail import imap, rest
from pfm.ingestion.infrastructure.mail.port import MailboxClient
from pfm.ingestion.infrastructure.models import MailboxConnection, MailboxSender

PURPOSE = "mailbox-credential"
_EMAIL = re.compile(r"^[^@\s*]+@[^@\s*]+\.[^@\s*]+$")
ClientFactory = Callable[[MailboxConnection, str], MailboxClient]
_factory: ClientFactory | None = None


def set_client_factory(factory: ClientFactory | None) -> None:
    """Tests install a fake provider here."""
    global _factory
    _factory = factory


def credential_of(mailbox: MailboxConnection) -> str:
    return keys.unwrap(bytes(mailbox.wrapped_credential or b""), PURPOSE).decode()


def client_for(mailbox: MailboxConnection) -> MailboxClient:
    secret = credential_of(mailbox)
    if _factory is not None:
        return _factory(mailbox, secret)
    if mailbox.provider == "imap":
        return imap.ImapClient(
            mailbox.imap_host or "", mailbox.imap_port or 993, mailbox.address, secret
        )
    client_id = getattr(settings, f"{mailbox.provider.upper()}_CLIENT_ID", "")
    client_secret = getattr(settings, f"{mailbox.provider.upper()}_CLIENT_SECRET", "")
    cls = rest.GmailClient if mailbox.provider == "gmail" else rest.GraphClient
    return cls(secret, client_id, client_secret)


def _senders(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not items:
        raise Problem("List at least one sender address to collect from.")
    cleaned = []
    for item in items:
        address = str(item.get("sender_address", "")).strip().lower()
        if not _EMAIL.match(address):
            raise Problem(
                "A sender is one exact address, such as alerts@bank.example (no wildcards)."
            )
        accepts = item.get("accepts", "statements")
        if accepts not in ("statements", "alerts", "both"):
            raise Problem("A sender provides statements, alerts or both.")
        cleaned.append(
            {
                "sender_address": address,
                "institution_code": item.get("institution_code"),
                "accepts": accepts,
            }
        )
    return cleaned


def _json(m: MailboxConnection) -> dict[str, Any]:
    return {
        "id": str(m.id),
        "provider": m.provider,
        "address": m.address,
        "status": m.status,
        "credential_kind": m.credential_kind,
        "start_date": m.start_date,
        "folders": list(m.folders),
        "store_other_attachments": m.store_other_attachments,
        "last_collected_at": m.last_collected_at,
        "last_error": m.last_error,
        "senders": [
            {
                "sender_address": s.sender_address,
                "institution_code": s.institution_code,
                "accepts": s.accepts,
            }
            for s in m.senders.order_by("sender_address")
        ],
    }


def list_mailboxes() -> list[dict[str, Any]]:
    return [
        _json(m)
        for m in MailboxConnection.objects.exclude(status="disconnected").order_by("address")
    ]


@transaction.atomic
def connect(
    actor: Actor,
    audit: AuditActor,
    *,
    provider: str,
    address: str,
    credential_kind: str,
    credential: str,
    start_date: dt.date,
    senders: list[dict[str, Any]],
    folders: list[str] | None = None,
    imap_host: str | None = None,
    imap_port: int | None = None,
    store_other_attachments: bool = False,
) -> dict[str, Any]:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to connect a mailbox.")
    if provider not in ("gmail", "outlook", "imap"):
        raise Problem("Choose Gmail, Outlook or another mailbox (IMAP).")
    if credential_kind not in ("oauth_refresh", "app_password"):
        raise Problem("Use a read-only connection or an app password, never your main password.")
    if provider == "imap" and (not imap_host or credential_kind != "app_password"):
        raise Problem("A mailbox over IMAP needs its server and an app password.")
    if not credential.strip():
        raise Problem("Enter the connection details.")
    clean = _senders(senders)
    mailbox = MailboxConnection.objects.create(
        owner_person_id=actor.person_id,
        provider=provider,
        address=address.strip().lower(),
        credential_kind=credential_kind,
        wrapped_credential=keys.wrap(credential.encode(), PURPOSE),
        imap_host=imap_host,
        imap_port=imap_port or (993 if provider == "imap" else None),
        start_date=start_date,
        folders=folders or [],
        store_other_attachments=store_other_attachments,
        created_by=audit.actor_id,
    )
    for s in clean:
        MailboxSender.objects.create(mailbox=mailbox, created_by=audit.actor_id, **s)
    record_audit(
        audit,
        "connect",
        "ingestion_mailbox",
        mailbox.id,
        after={"provider": provider, "address": mailbox.address, "senders": len(clean)},
    )
    return _json(mailbox)


def _get(mailbox_id: uuid.UUID) -> MailboxConnection:
    mailbox: MailboxConnection | None = MailboxConnection.objects.filter(id=mailbox_id).first()
    if mailbox is None:
        raise NotVisible("No such mailbox.")
    return mailbox


@transaction.atomic
def update_scope(
    actor: Actor,
    audit: AuditActor,
    mailbox_id: uuid.UUID,
    *,
    start_date: dt.date | None = None,
    senders: list[dict[str, Any]] | None = None,
    folders: list[str] | None = None,
    credential: str | None = None,
) -> dict[str, Any]:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to change a mailbox.")
    mailbox = _get(mailbox_id)
    if mailbox.status == "disconnected":
        raise Problem("This mailbox is disconnected. Connect it again.")
    if start_date is not None:
        mailbox.start_date = start_date
    if folders is not None:
        mailbox.folders = folders
    if credential:
        mailbox.wrapped_credential = keys.wrap(credential.encode(), PURPOSE)
        mailbox.status, mailbox.last_error = "active", None
    mailbox.save()
    if senders is not None:
        clean = _senders(senders)
        MailboxSender.objects.filter(mailbox=mailbox).exclude(
            sender_address__in=[s["sender_address"] for s in clean]
        ).delete()
        for s in clean:
            MailboxSender.objects.update_or_create(
                mailbox=mailbox,
                sender_address=s["sender_address"],
                defaults={
                    "institution_code": s["institution_code"],
                    "accepts": s["accepts"],
                    "created_by": audit.actor_id,
                },
            )
    record_audit(audit, "scope_change", "ingestion_mailbox", mailbox.id)
    return _json(mailbox)


@transaction.atomic
def disconnect(actor: Actor, audit: AuditActor, mailbox_id: uuid.UUID) -> None:
    """Erase the stored credential and stop collecting (the provider grant is revoked by the owner
    in the provider's own security page, shown on screen)."""
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to disconnect a mailbox.")
    mailbox = _get(mailbox_id)
    mailbox.wrapped_credential = None
    mailbox.status, mailbox.disconnected_at = "disconnected", get_clock().now()
    mailbox.save()
    record_audit(audit, "disconnect", "ingestion_mailbox", mailbox.id)
