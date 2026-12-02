"""A fake provider for tests: applies the query like a server, records what was fetched."""

from __future__ import annotations

from dataclasses import dataclass, field

from pfm.ingestion.infrastructure.mail.port import (
    MailError,
    MailItem,
    MailQuery,
    MessageRef,
)


@dataclass
class FakeMailbox:
    items: list[MailItem] = field(default_factory=list)
    listed: list[MailQuery] = field(default_factory=list)
    fetched: list[str] = field(default_factory=list)
    fail: MailError | None = None

    def list_messages(self, query: MailQuery) -> list[MessageRef]:
        if self.fail:
            raise self.fail
        self.listed.append(query)
        wanted = {s.lower() for s in query.senders}
        return [
            i.ref
            for i in self.items
            if i.ref.sender.lower() in wanted and i.ref.received_at.date() >= query.since
        ]

    def fetch(self, ref: MessageRef) -> MailItem:
        self.fetched.append(ref.message_id)
        return next(i for i in self.items if i.ref.message_id == ref.message_id)
