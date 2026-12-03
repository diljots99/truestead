"""Password-protected share links (FR-016a, research R9, R10).

Only a SHA-256 hash of the 256-bit token is stored, and the password is hashed. A link points at
one stored export; every wrong guess looks the same. Downloads go through a five-minute, single-use
ticket and an atomic counter, so a download limit cannot be beaten by racing requests.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import secrets
import uuid
from dataclasses import dataclass
from typing import Any

from django.contrib.auth.hashers import check_password, make_password
from django.db import connection, transaction
from django.db.models import F

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.common.problems import NotVisible, Problem
from pfm.common.tenancy import tenant_context
from pfm.identity.application.membership import Actor
from pfm.reporting.application import export
from pfm.reporting.domain import sharing_rules as rules
from pfm.reporting.infrastructure import vault
from pfm.reporting.infrastructure.models import (
    DownloadTicket,
    PublicAccessLog,
    ReportExport,
    ShareLink,
    ShareLinkAccessEvent,
)


class LinkRefused(Problem):
    """One answer for every wrong, expired, revoked or locked link, so nothing leaks."""

    status = 404
    code = "link_unavailable"
    title = "This link isn't available"


class BadLink(Problem):
    code = "invalid_link"
    title = "The link settings aren't valid"


def sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def hash_ip(ip: str) -> str:
    return sha("ip:" + ip)


def _state(link: ShareLink) -> rules.LinkState:
    return rules.LinkState(
        revoked=link.revoked_at is not None,
        removed=link.removed,
        expires_at=link.expires_at,
        max_downloads=link.max_downloads,
        download_count=link.download_count,
    )


def status_of(link: ShareLink) -> str:
    return rules.link_status(_state(link), get_clock().now())


def summary(link: ShareLink) -> dict[str, Any]:
    return {
        "id": str(link.id),
        "export_id": str(link.export_id),
        "state": status_of(link),
        "expires_at": link.expires_at.isoformat(),
        "max_downloads": link.max_downloads,
        "download_count": link.download_count,
        "created_at": link.created_at.isoformat(),
    }


@transaction.atomic
def create(
    actor: Actor,
    export_id: uuid.UUID,
    *,
    password: str,
    expires_at: dt.datetime | None,
    max_downloads: int | None,
    audit: AuditActor,
) -> tuple[ShareLink, str]:
    """Owner only. Returns the link and the one-time URL token, shown once and never stored."""
    row = export.get(actor, export_id)
    if row.status != ReportExport.Status.SUCCEEDED:
        raise BadLink("Only a finished export can be shared.")
    now = get_clock().now()
    try:
        rules.check_password(password)
        expiry = rules.link_expiry(now, expires_at)
        limit = rules.check_max_downloads(max_downloads)
    except rules.RuleError as exc:
        raise BadLink(str(exc)) from exc
    token = secrets.token_urlsafe(32)
    link = ShareLink.objects.create(
        export=row,
        token_hash=sha(token),
        password_hash=make_password(password),
        expires_at=expiry,
        max_downloads=limit,
        created_by=str(actor.user_id),
    )
    record_audit(
        audit,
        "link_create",
        "share_link",
        link.id,
        after={"export": str(row.id), "expires_at": expiry.isoformat(), "max_downloads": limit},
    )
    return link, token


def list_links(actor: Actor) -> list[ShareLink]:
    qs = ShareLink.objects.filter(removed=False).order_by("-created_at")
    return list(qs if actor.is_owner else qs.filter(created_by=str(actor.user_id)))


def _own(actor: Actor, link_id: uuid.UUID) -> ShareLink:
    link = ShareLink.objects.filter(id=link_id, removed=False).first()
    if link is None or (not actor.is_owner and link.created_by != str(actor.user_id)):
        raise NotVisible("No such link.")
    return link  # type: ignore[no-any-return]


@transaction.atomic
def revoke(actor: Actor, link_id: uuid.UUID, audit: AuditActor) -> ShareLink:
    link = _own(actor, link_id)
    if link.revoked_at is None:
        link.revoked_at = get_clock().now()
        link.revoked_by = str(actor.user_id)
        link.save(update_fields=["revoked_at", "revoked_by"])
        record_audit(audit, "link_revoke", "share_link", link.id)
    return link


def events(actor: Actor, link_id: uuid.UUID) -> list[dict[str, Any]]:
    link = _own(actor, link_id)
    return [
        {
            "at": e.at.isoformat(),
            "action": "access",
            "outcome": e.outcome,
            "user_agent": e.user_agent,
        }
        for e in link.events.order_by("-at")[:200]
    ]


# ---------------------------------------------------------------------------- public side


def _tenant_for(function: str, value_hash: str) -> uuid.UUID | None:
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT {function}(%s)", [value_hash])
        row = cursor.fetchone()
    return row[0] if row and row[0] else None


def _log_unknown(endpoint: str, token: str, ip: str, agent: str, outcome: str) -> None:
    PublicAccessLog.objects.create(
        at=get_clock().now(),
        endpoint=endpoint,
        token_prefix_hash=sha(token)[:6],
        ip_hash=hash_ip(ip),
        user_agent=agent[:200],
        outcome=outcome,
    )


def _event(link: ShareLink, outcome: str, ip: str, agent: str) -> None:
    ShareLinkAccessEvent.objects.create(
        link=link,
        at=get_clock().now(),
        outcome=outcome,
        ip_hash=hash_ip(ip),
        user_agent=agent[:200],
    )


def _usable(link: ShareLink) -> bool:
    now = get_clock().now()
    return status_of(link) == "active" and (link.locked_until is None or link.locked_until <= now)


def _document_gone(link: ShareLink) -> bool:
    """Decision Q9: a file the owner moved to the bin stops being served at once."""
    export_row = link.export
    return export_row.document_id is None or not vault.is_available(export_row.document_id)


@dataclass(frozen=True)
class Unlocked:
    outcome: str  # ok | wrong_password | locked | unavailable
    ticket: str = ""
    expires_at: dt.datetime | None = None
    file_kind: str = ""
    report_name: str = ""


def unlock(token: str, password: str, ip: str, agent: str) -> Unlocked:
    """Check the password and hand back a single-use download ticket (or why not)."""
    token_hash = sha(token)
    tenant = _tenant_for("share_link_tenant", token_hash)
    if tenant is None:
        _log_unknown("unlock", token, ip, agent, "unknown")
        return Unlocked("unavailable")
    with tenant_context(tenant), transaction.atomic():
        link = (
            ShareLink.objects.select_for_update()
            .select_related("export__report")
            .get(token_hash=token_hash)
        )
        now = get_clock().now()
        if link.locked_until is not None and link.locked_until > now:
            _event(link, "locked", ip, agent)
            return Unlocked("locked")
        if status_of(link) != "active" or _document_gone(link):
            _event(link, "refused", ip, agent)
            return Unlocked("unavailable")
        if not check_password(password, link.password_hash):
            link.failed_attempts += 1
            if link.failed_attempts >= rules.MAX_FAILED_ATTEMPTS:
                link.failed_attempts = 0
                link.locked_until = now + dt.timedelta(minutes=rules.LOCK_MINUTES)
            link.save(update_fields=["failed_attempts", "locked_until"])
            _event(link, "bad_password", ip, agent)
            return Unlocked("wrong_password")
        link.failed_attempts = 0
        link.save(update_fields=["failed_attempts"])
        ticket = secrets.token_urlsafe(32)
        expires = now + dt.timedelta(minutes=rules.TICKET_MINUTES)
        DownloadTicket.objects.create(link=link, ticket_hash=sha(ticket), expires_at=expires)
        _event(link, "unlocked", ip, agent)
        name = link.export.report.name or link.export.report.params["type"].replace("_", " ")
        return Unlocked("ok", ticket, expires, link.export.format, name)


def download(token: str, ticket: str, ip: str, agent: str) -> tuple[bytes, str, str]:
    """Spend a ticket and one download. The counter moves in a single guarded UPDATE."""
    ticket_hash = sha(ticket)
    tenant = _tenant_for("download_ticket_tenant", ticket_hash)
    if tenant is None:
        _log_unknown("download", ticket, ip, agent, "unknown")
        raise LinkRefused("This link isn't available.")
    now = get_clock().now()
    with tenant_context(tenant):
        with transaction.atomic():
            spent = DownloadTicket.objects.filter(
                ticket_hash=ticket_hash, used_at__isnull=True, expires_at__gt=now
            ).update(used_at=now)
            if not spent:
                raise LinkRefused("This link isn't available.")
            link = ShareLink.objects.select_related("export").get(tickets__ticket_hash=ticket_hash)
            if link.token_hash != sha(token):
                raise LinkRefused("This link isn't available.")
            if not _usable(link) or _document_gone(link):
                _event(link, "refused", ip, agent)
                raise LinkRefused("This link isn't available.")
            from django.db.models import Q

            counted = ShareLink.objects.filter(
                Q(max_downloads__isnull=True) | Q(download_count__lt=F("max_downloads")), id=link.id
            ).update(download_count=F("download_count") + 1)
            if not counted:  # pragma: no cover - another download took the last allowance first
                raise LinkRefused("This link isn't available.")
            _event(link, "downloaded", ip, agent)
        audit = AuditActor("system", "public-link", "api")
        return export._read_verified(link.export, audit, "link_download")
