"""Guest access (FR-016b): a named outsider sees chosen stored exports, read-only, until an expiry.

A guest is a household membership with the `guest` role. They reach only `/api/v1/guest/*`; nothing
else in the API accepts them. The grant lists periods and report types, and every export linked to
it must fit inside both.
"""

from __future__ import annotations

import datetime as dt
import secrets
import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.membership import Actor, Membership, Person
from pfm.reporting.application import export
from pfm.reporting.application.share_links import hash_ip, sha
from pfm.reporting.domain import sharing_rules as rules
from pfm.reporting.infrastructure.models import (
    GuestAccessEvent,
    GuestGrant,
    GuestGrantExport,
    ReportExport,
)


class BadGrant(Problem):
    code = "invalid_grant"
    title = "The guest access isn't valid"


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}"


def grant_summary(grant: GuestGrant) -> dict[str, Any]:
    last = grant.events.order_by("-at").first()
    return {
        "id": str(grant.id),
        "email_masked": mask_email(grant.invited_email),
        "status": rules.grant_status(grant.status, grant.expires_at, get_clock().now()),
        "expires_at": grant.expires_at.isoformat(),
        "periods": grant.periods,
        "pack_kinds": grant.pack_kinds,
        "export_ids": [str(g.export_id) for g in grant.exports.all()],
        "last_access_at": last.at.isoformat() if last else None,
    }


@transaction.atomic
def invite(
    actor: Actor,
    *,
    email: str,
    expires_at: dt.datetime,
    periods: list[dict[str, str]],
    pack_kinds: list[str],
    export_ids: list[uuid.UUID],
    audit: AuditActor,
) -> tuple[GuestGrant, str]:
    """Owner only. Returns the grant and the one-time invitation token."""
    now = get_clock().now()
    if expires_at <= now:
        raise BadGrant("Guest access must expire in the future.")
    if not periods or not pack_kinds:
        raise BadGrant("Choose at least one period and one report type.")
    token = secrets.token_urlsafe(32)
    grant = GuestGrant.objects.create(
        invited_email=email.strip().lower(),
        invited_email_index=sha("email:" + email.strip().lower()),
        invitation_hash=sha(token),
        expires_at=expires_at,
        periods=periods,
        pack_kinds=pack_kinds,
        granted_by=str(actor.user_id),
    )
    record_audit(
        audit, "guest_invite", "guest_grant", grant.id, after={"expires_at": expires_at.isoformat()}
    )
    for export_id in export_ids:
        link_export(actor, grant.id, export_id, audit)
    return grant, token


def list_grants() -> list[GuestGrant]:
    return list(GuestGrant.objects.order_by("-created_at"))


def _grant(grant_id: uuid.UUID) -> GuestGrant:
    grant = GuestGrant.objects.filter(id=grant_id).first()
    if grant is None:
        raise NotVisible("No such guest access.")
    return grant  # type: ignore[no-any-return]


def _periods(grant: GuestGrant) -> list[tuple[dt.date, dt.date]]:
    return [
        (dt.date.fromisoformat(p["start"]), dt.date.fromisoformat(p["end"])) for p in grant.periods
    ]


@transaction.atomic
def link_export(
    actor: Actor, grant_id: uuid.UUID, export_id: uuid.UUID, audit: AuditActor
) -> GuestGrantExport:
    grant = _grant(grant_id)
    row = export.get(actor, export_id)
    if row.status != ReportExport.Status.SUCCEEDED:
        raise BadGrant("Only a finished export can be shared.")
    period = row.report.params["period"]
    kind = row.report.params["type"]
    fits = rules.export_fits_grant(
        dt.date.fromisoformat(period["start"]),
        dt.date.fromisoformat(period["end"]),
        kind,
        _periods(grant),
        list(grant.pack_kinds),
    )
    if not fits:
        raise BadGrant("That export is outside the periods or report types this guest may see.")
    link, _ = GuestGrantExport.objects.get_or_create(grant=grant, export=row)
    record_audit(audit, "guest_link_export", "guest_grant", grant.id, after={"export": str(row.id)})
    return link  # type: ignore[no-any-return]


@transaction.atomic
def unlink_export(
    actor: Actor, grant_id: uuid.UUID, export_id: uuid.UUID, audit: AuditActor
) -> None:
    _grant(grant_id)
    GuestGrantExport.objects.filter(grant_id=grant_id, export_id=export_id).delete()
    record_audit(
        audit, "guest_unlink_export", "guest_grant", grant_id, after={"export": str(export_id)}
    )


@transaction.atomic
def revoke(actor: Actor, grant_id: uuid.UUID, audit: AuditActor) -> GuestGrant:
    grant = _grant(grant_id)
    if grant.status != GuestGrant.Status.REVOKED:
        grant.status = GuestGrant.Status.REVOKED
        grant.revoked_by = str(actor.user_id)
        grant.revoked_at = get_clock().now()
        grant.save(update_fields=["status", "revoked_by", "revoked_at"])
        if grant.guest_user_id is not None:
            Membership.objects.filter(
                user_id=grant.guest_user_id, role=Membership.Role.GUEST
            ).update(active=False)
        record_audit(audit, "guest_revoke", "guest_grant", grant.id)
    return grant


def accept(grant: GuestGrant) -> GuestGrant:
    """Accept an invitation: create the guest's sign-in (no password; they enrol a passkey or an
    authenticator next) and a guest membership. An invitation works once."""
    from django.contrib.auth import get_user_model

    now = get_clock().now()
    if grant.status != GuestGrant.Status.INVITED or grant.expires_at <= now:
        raise NotVisible("No such invitation.")
    users = get_user_model()
    if users.objects.filter(email__iexact=grant.invited_email).exists():
        raise NotVisible("No such invitation.")
    with transaction.atomic():
        user = users.objects.create_user(username=grant.invited_email, email=grant.invited_email)
        user.set_unusable_password()
        user.save(update_fields=["password"])
        person = Person.objects.create(
            display_name="Guest", kind=Person.Kind.OTHER, in_household=False
        )
        Membership.objects.create(user=user, role=Membership.Role.GUEST, person=person)
        grant.guest_user_id = user.pk
        grant.status = GuestGrant.Status.ACTIVE
        grant.invitation_hash = None
        grant.save(update_fields=["guest_user_id", "status", "invitation_hash"])
    return grant


# ---------------------------------------------------------------------------- guest side


def grant_for_user(user_id: int) -> GuestGrant:
    grant = GuestGrant.objects.filter(
        guest_user_id=user_id, status=GuestGrant.Status.ACTIVE
    ).first()
    if grant is None or grant.expires_at <= get_clock().now():
        raise NotVisible("You don't have access to anything.")
    return grant  # type: ignore[no-any-return]


def _event(
    grant: GuestGrant,
    action: str,
    outcome: str,
    ip: str,
    agent: str,
    export_id: uuid.UUID | None = None,
) -> None:
    GuestAccessEvent.objects.create(
        grant=grant,
        at=get_clock().now(),
        action=action,
        export_id=export_id,
        ip_hash=hash_ip(ip),
        user_agent=agent[:200],
        outcome=outcome,
    )


def guest_exports(user_id: int, ip: str, agent: str) -> list[dict[str, Any]]:
    grant = grant_for_user(user_id)
    _event(grant, "list", "ok", ip, agent)
    return [
        {
            "export_id": str(g.export_id),
            "format": g.export.format,
            "report_type": g.export.report.params["type"],
            "period": g.export.report.params["period"],
            "data_state": g.export.report.data_state,
            "generated_at": g.export.report.generated_at.isoformat(),
        }
        for g in grant.exports.select_related("export__report")
    ]


def guest_download(
    user_id: int, export_id: uuid.UUID, ip: str, agent: str
) -> tuple[bytes, str, str]:
    grant = grant_for_user(user_id)
    link = grant.exports.filter(export_id=export_id).select_related("export__report").first()
    if link is None:
        _event(grant, "download", "refused", ip, agent, export_id)
        raise NotVisible("No such export.")
    try:
        result = export._read_verified(
            link.export, AuditActor("user", str(user_id), "api"), "guest_download"
        )
    except NotVisible:
        _event(grant, "download", "gone", ip, agent, export_id)
        raise
    _event(grant, "download", "ok", ip, agent, export_id)
    return result


@transaction.atomic
def update(
    actor: Actor,
    grant_id: uuid.UUID,
    *,
    expires_at: dt.datetime | None,
    periods: list[dict[str, str]] | None,
    pack_kinds: list[str] | None,
    export_ids: list[uuid.UUID] | None,
    audit: AuditActor,
) -> GuestGrant:
    grant = _grant(grant_id)
    if grant.status == GuestGrant.Status.REVOKED:
        raise BadGrant("This guest's access was switched off. Invite them again instead.")
    if expires_at is not None:
        if expires_at <= get_clock().now():
            raise BadGrant("Guest access must expire in the future.")
        grant.expires_at = expires_at
    if periods is not None:
        grant.periods = periods
    if pack_kinds is not None:
        grant.pack_kinds = pack_kinds
    grant.save(update_fields=["expires_at", "periods", "pack_kinds"])
    if export_ids is not None:
        wanted = set(export_ids)
        for gone in {g.export_id for g in grant.exports.all()} - wanted:
            unlink_export(actor, grant_id, gone, audit)
        for added in wanted:
            link_export(actor, grant_id, added, audit)
    record_audit(audit, "guest_update", "guest_grant", grant.id)
    return grant


def access_log(grant_id: uuid.UUID) -> list[dict[str, Any]]:
    grant = _grant(grant_id)
    return [
        {
            "at": e.at.isoformat(),
            "action": e.action,
            "outcome": e.outcome,
            "user_agent": e.user_agent,
            "ip_prefix": "",
        }
        for e in grant.events.order_by("-at")[:200]
    ]


def invitation(grant: GuestGrant) -> dict[str, Any]:
    from pfm.identity.application.membership import current_tenant

    return {"household_name": current_tenant().name, "expires_at": grant.expires_at.isoformat()}
