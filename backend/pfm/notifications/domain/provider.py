"""What a channel provider receives and returns. Pure data: adapters live in infrastructure."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Protocol

from pfm.notifications.domain.templates import Message


@dataclass(frozen=True)
class SendContext:
    member_id: uuid.UUID
    address: str | None
    message: Message
    alert_ids: tuple[uuid.UUID, ...]
    now: dt.datetime
    purpose: str = "alert"  # or "verification"


@dataclass(frozen=True)
class SendResult:
    ok: bool
    error_class: str | None = None


class ChannelProvider(Protocol):
    def send(self, ctx: SendContext) -> SendResult: ...
