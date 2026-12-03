"""Channel settings: enable, address, amounts opt-in, alert types, quiet hours (FR-016..021)."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common import fieldcrypt
from pfm.common.problems import Problem
from pfm.notifications.application import audit_events as ae
from pfm.notifications.application import bootstrap
from pfm.notifications.domain.types import ALERT_TYPES, CHANNELS, COMING_SOON, IN_APP
from pfm.notifications.infrastructure.models import (
    DeliveryAttempt,
    MemberPreferences,
    NotificationChannel,
)

PURPOSE = "notification-address"


class InAppCannotBeDisabled(Problem):
    code = "in_app_cannot_be_disabled"
    title = "In-app alerts cannot be turned off"


class ChannelComingSoon(Problem):
    code = "channel_coming_soon"
    title = "This channel is coming soon"


class UnknownChannel(Problem):
    status = 404
    code = "not_found"
    title = "Not found"


class BadAddress(Problem):
    code = "invalid_address"
    title = "That address does not look right"


def hint_for(channel: str, address: str) -> str:
    if channel == "email" and "@" in address:
        name, _, domain = address.partition("@")
        return f"{name[:1]}***@{domain}"
    if channel == "web_push":
        return "This browser"
    return fieldcrypt.mask(address)


def get_channel(member_id: uuid.UUID, channel: str) -> NotificationChannel:
    if channel not in CHANNELS:
        raise UnknownChannel("No such channel.")
    bootstrap.ensure_member(member_id)
    return NotificationChannel.objects.get(member_id=member_id, channel=channel)  # type: ignore[no-any-return]


def address_of(row: NotificationChannel) -> str | None:
    return fieldcrypt.unseal(PURPOSE, bytes(row.address_enc)) if row.address_enc else None


def channel_json(row: NotificationChannel) -> dict[str, Any]:
    health = getattr(row, "channelhealth", None)
    return {
        "channel": row.channel,
        "availability": row.availability,
        "enabled": row.enabled,
        "verified": row.verified,
        "address_hint": row.address_hint,
        "include_amounts": row.include_amounts,
        "alert_types": sorted(a.alert_type for a in row.alert_types.all() if a.enabled),
        "failing": bool(health and health.notice_open),
    }


def settings_json(member_id: uuid.UUID) -> dict[str, Any]:
    bootstrap.ensure_member(member_id)
    rows = (
        NotificationChannel.objects.filter(member_id=member_id)
        .prefetch_related("alert_types")
        .select_related("channelhealth")
    )
    order = {c: i for i, c in enumerate(CHANNELS)}
    prefs = MemberPreferences.objects.get(member_id=member_id)
    return {
        "channels": [channel_json(r) for r in sorted(rows, key=lambda r: order[r.channel])],
        "quiet_start": prefs.quiet_start.strftime("%H:%M"),
        "quiet_end": prefs.quiet_end.strftime("%H:%M"),
    }


def _cancel_queued(row: NotificationChannel) -> None:
    DeliveryAttempt.objects.filter(channel=row, status="queued").update(status="cancelled")


@transaction.atomic
def update_channel(
    audit_actor: AuditActor,
    member_id: uuid.UUID,
    channel: str,
    *,
    enabled: bool | None = None,
    address: str | None = None,
    include_amounts: bool | None = None,
    alert_types: list[str] | None = None,
) -> NotificationChannel:
    row = get_channel(member_id, channel)
    if channel in COMING_SOON:
        raise ChannelComingSoon("This channel is not available yet.")
    if channel == IN_APP and enabled is False:
        raise InAppCannotBeDisabled("In-app alerts are always on, so nothing is ever missed.")
    if address is not None:
        if channel == IN_APP or not address.strip():
            raise BadAddress("Enter the address for this channel.")
        if channel == "email" and "@" not in address:
            raise BadAddress("Enter a full email address.")
        row.address_enc = fieldcrypt.seal(PURPOSE, address.strip())
        row.address_hint = hint_for(channel, address.strip())
        row.verified = False  # a new address must be proved again (FR-021)
        row.verified_at = None
        ae.audit(ae.CHANNEL_ADDRESS_CHANGED, row.id, after={"channel": channel}, actor=audit_actor)
    if enabled is not None and enabled != row.enabled:
        row.enabled = enabled
        if not enabled:
            _cancel_queued(row)  # FR-020: disabling stops anything queued
        ae.audit(
            ae.CHANNEL_ENABLED if enabled else ae.CHANNEL_DISABLED,
            row.id,
            after={"channel": channel},
            actor=audit_actor,
        )
    if include_amounts is not None and include_amounts != row.include_amounts:
        row.include_amounts = include_amounts
        ae.audit(
            ae.CHANNEL_PREFERENCE_CHANGED,
            row.id,
            after={"channel": channel, "include_amounts": include_amounts},
            actor=audit_actor,
        )
    row.save()
    if alert_types is not None:
        unknown = set(alert_types) - set(ALERT_TYPES)
        if unknown:
            raise Problem(f"Unknown alert type: {sorted(unknown)[0]}", code="unknown_alert_type")
        for entry in row.alert_types.all():
            wanted = entry.alert_type in alert_types
            if entry.enabled != wanted:
                entry.enabled = wanted
                entry.save()
        ae.audit(
            ae.CHANNEL_PREFERENCE_CHANGED,
            row.id,
            after={"channel": channel, "alert_types": sorted(alert_types)},
            actor=audit_actor,
        )
    return NotificationChannel.objects.prefetch_related("alert_types").get(id=row.id)  # type: ignore[no-any-return]


def parse_time(text: str) -> dt.time:
    try:
        return dt.time.fromisoformat(text)
    except ValueError as exc:
        raise Problem("Use a time like 22:00.", code="invalid_time") from exc


@transaction.atomic
def set_quiet_hours(
    audit_actor: AuditActor, member_id: uuid.UUID, start: str | None, end: str | None
) -> None:
    bootstrap.ensure_member(member_id)
    prefs = MemberPreferences.objects.get(member_id=member_id)
    if start is not None:
        prefs.quiet_start = parse_time(start)
    if end is not None:
        prefs.quiet_end = parse_time(end)
    prefs.save()
    ae.audit(
        ae.QUIET_HOURS_CHANGED,
        prefs.id,
        after={"quiet_start": str(prefs.quiet_start), "quiet_end": str(prefs.quiet_end)},
        actor=audit_actor,
    )
