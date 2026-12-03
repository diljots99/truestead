"""Notification API: the caller's own settings, alerts and delivery history (contract: /me/*)."""

from __future__ import annotations

import json
import uuid
from typing import Any

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor, require_owner
from pfm.common.api.paging import paginate
from pfm.common.clock import get_clock
from pfm.common.idempotency import idempotent
from pfm.notifications.api import serializers as s
from pfm.notifications.application import channels, health, verification
from pfm.notifications.domain.types import CHANNELS
from pfm.notifications.infrastructure.models import DeliveryAttempt, Notification


class MeView(APIView):
    permission_classes = [IsHouseholdMember]

    def member(self, request: Request) -> uuid.UUID:
        return request_actor(request).person_id


class SettingsView(MeView):
    def get(self, request: Request) -> Response:
        return Response(channels.settings_json(self.member(request)))

    def patch(self, request: Request) -> Response:
        body = s.QuietIn(data=request.data)
        body.is_valid(raise_exception=True)
        member = self.member(request)
        channels.set_quiet_hours(
            audit_actor(request),
            member,
            body.validated_data.get("quiet_start"),
            body.validated_data.get("quiet_end"),
        )
        return Response(channels.settings_json(member))


class ChannelView(MeView):
    def patch(self, request: Request, channel: str) -> Response:
        body = s.ChannelUpdateIn(data=request.data)
        body.is_valid(raise_exception=True)
        row = channels.update_channel(
            audit_actor(request), self.member(request), channel, **body.validated_data
        )
        return Response(channels.channel_json(row))


class VerificationView(MeView):
    @idempotent
    def post(self, request: Request, channel: str) -> Response:
        return Response(
            verification.start(self.member(request), channel), status=status.HTTP_202_ACCEPTED
        )

    def put(self, request: Request, channel: str) -> Response:
        body = s.CodeIn(data=request.data)
        body.is_valid(raise_exception=True)
        row = verification.complete(
            audit_actor(request), self.member(request), channel, body.validated_data["code"]
        )
        return Response(channels.channel_json(row))


class WebPushView(MeView):
    def put(self, request: Request) -> Response:
        body = s.PushIn(data=request.data)
        body.is_valid(raise_exception=True)
        channels.update_channel(
            audit_actor(request),
            self.member(request),
            "web_push",
            address=json.dumps(body.validated_data, sort_keys=True),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


def notification_json(n: Notification) -> dict[str, Any]:
    return {
        "id": str(n.id),
        "title": n.title,
        "body": n.body,
        "deep_link": n.deep_link,
        "read": n.read_at is not None,
        "created_at": n.created_at,
    }


class AlertsView(MeView):
    def get(self, request: Request) -> Response:
        rows = Notification.objects.filter(member_id=self.member(request)).order_by(
            "-created_at", "-id"
        )
        if request.query_params.get("unread") in ("true", "1"):
            rows = rows.filter(read_at__isnull=True)
        items: list[Notification]
        items, nxt = paginate(rows, request.query_params.get("cursor"))
        return Response({"items": [notification_json(n) for n in items], "next_cursor": nxt})


class AlertReadView(MeView):
    def post(self, request: Request, notification_id: uuid.UUID) -> Response:
        row = Notification.objects.filter(
            member_id=self.member(request), id=notification_id
        ).first()
        if row is None:
            from pfm.common.problems import NotVisible

            raise NotVisible("No such notification.")
        if row.read_at is None:
            row.read_at = get_clock().now()
            row.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class DeliveryHistoryView(MeView):
    def get(self, request: Request) -> Response:
        rows = (
            DeliveryAttempt.objects.filter(alert__recipient_member_id=self.member(request))
            .select_related("alert", "channel")
            .order_by("-at", "-id")
        )
        items: list[DeliveryAttempt]
        items, nxt = paginate(rows, request.query_params.get("cursor"))
        return Response(
            {
                "items": [
                    {
                        "alert_id": str(a.alert_id),
                        "alert_type": a.alert.alert_type,
                        "channel": a.channel.channel,
                        "status": a.status,
                        "attempts": a.attempt_no,
                        "at": a.at,
                        "preview": a.rendered_preview,
                    }
                    for a in items
                ],
                "next_cursor": nxt,
            }
        )


class HealthView(MeView):
    def get(self, request: Request) -> Response:
        require_owner(request)
        return Response(health.owner_view())


# kept for the URL module: the channel path converter
CHANNEL_PATTERN = "|".join(CHANNELS)
