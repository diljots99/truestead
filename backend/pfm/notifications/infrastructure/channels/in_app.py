"""In-app channel: always available, writes the notification the member sees in the app."""

from __future__ import annotations

from pfm.notifications.domain.provider import SendContext, SendResult
from pfm.notifications.infrastructure.models import Notification


class InAppChannel:
    def send(self, ctx: SendContext) -> SendResult:
        Notification.objects.create(
            member_id=ctx.member_id,
            alert_id=ctx.alert_ids[0] if ctx.alert_ids else None,
            title=ctx.message.title,
            body=ctx.message.body,
            deep_link=ctx.message.deep_link,
            created_at=ctx.now,
        )
        return SendResult(True)
