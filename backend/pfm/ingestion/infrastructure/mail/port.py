"""The mailbox port: one interface over Gmail, Microsoft Graph and IMAP (research R10).

The owner's scope (senders, start date, folders) is compiled into a provider-side query, so a
message outside it is never listed or downloaded. `MailQuery` is that scope; each adapter turns it
into its provider's search. Credentials are read-only and never leave the adapter.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
from typing import Protocol


class MailError(Exception):
    """The provider refused or failed. `reconnect` means the credential no longer works."""

    def __init__(self, message: str, *, reconnect: bool = False) -> None:
        super().__init__(message)
        self.reconnect = reconnect


@dataclass(frozen=True)
class MailQuery:
    senders: tuple[str, ...]
    since: dt.date
    folders: tuple[str, ...] = ()
    cursor: str | None = None


@dataclass(frozen=True)
class MessageRef:
    message_id: str
    sender: str
    received_at: dt.datetime


@dataclass(frozen=True)
class Attachment:
    filename: str
    content_type: str
    data: bytes


@dataclass(frozen=True)
class MailItem:
    ref: MessageRef
    body_text: str = ""
    attachments: tuple[Attachment, ...] = ()
    authenticated: bool = False  # the receiving server's SPF or DKIM verdict
    raw: bytes = field(default=b"", repr=False)


class MailboxClient(Protocol):
    def list_messages(self, query: MailQuery) -> list[MessageRef]: ...

    def fetch(self, ref: MessageRef) -> MailItem: ...


def parse_message(raw: bytes, message_id: str) -> MailItem:
    """A MIME message to what ingestion needs: sender, time, text, attachments, auth verdict."""
    message = message_from_bytes(raw, policy=policy.default)
    assert isinstance(message, EmailMessage)
    sender = parseaddr(str(message["From"] or ""))[1].lower()
    try:
        received = parsedate_to_datetime(str(message["Date"]))
    except (TypeError, ValueError):
        received = dt.datetime.now(dt.UTC)
    if received.tzinfo is None:
        received = received.replace(tzinfo=dt.UTC)
    text_parts, attachments = [], []
    for part in message.walk():
        if part.is_multipart():
            continue
        filename = part.get_filename()
        if filename:
            payload = part.get_payload(decode=True)
            if payload:
                attachments.append(Attachment(filename, part.get_content_type(), bytes(payload)))
        elif part.get_content_maintype() == "text":
            text_parts.append(part.get_content())
    verdict = " ".join(message.get_all("Authentication-Results") or []).lower()
    ok = ("dkim=pass" in verdict or "spf=pass" in verdict) and "fail" not in verdict
    return MailItem(
        MessageRef(message_id, sender, received), "\n".join(text_parts), tuple(attachments), ok, raw
    )


def sender_in_scope(sender: str, senders: Sequence[str]) -> bool:
    return sender.strip().lower() in {s.strip().lower() for s in senders}
