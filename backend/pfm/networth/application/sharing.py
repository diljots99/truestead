"""Sharing headline totals with a member (FR-011a, R15).

The owner grants and withdraws; the grantee sees six headline figures from the household view on
the owner's basis and nothing else: no lines, items or links. Every request reads the latest share
event, so a withdrawal takes effect at once.
"""

from __future__ import annotations

import uuid
from typing import Any

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.api.household import OwnerOnly
from pfm.common.clock import get_clock
from pfm.common.problems import NotVisible
from pfm.identity.application import people
from pfm.identity.application.membership import Actor
from pfm.networth.application import balance_sheet, cash_flow, errors, liquidity, presenters
from pfm.networth.application.context import (
    ViewContext,
    money_required,
    read_transaction,
    today,
)
from pfm.networth.domain.scope import Scope
from pfm.networth.infrastructure.models import DashboardShare

Event = DashboardShare.Event


def _require_owner(actor: Actor) -> None:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to do this.")


def _latest_by_pair() -> dict[tuple[uuid.UUID, uuid.UUID], list[DashboardShare]]:
    pairs: dict[tuple[uuid.UUID, uuid.UUID], list[DashboardShare]] = {}
    rows = DashboardShare.objects.order_by("event_at", "created_at", "id")
    for row in rows:
        pairs.setdefault((row.grantor_person_id, row.grantee_person_id), []).append(row)
    return pairs


def _share_json(granted: DashboardShare, withdrawn: DashboardShare | None) -> dict[str, Any]:
    return {
        "id": str(granted.id),
        "grantee_person_id": str(granted.grantee_person_id),
        "granted_at": granted.event_at.isoformat(),
        "withdrawn_at": withdrawn.event_at.isoformat() if withdrawn else None,
        "active": withdrawn is None,
    }


def _active_grant(pair: list[DashboardShare]) -> DashboardShare | None:
    return pair[-1] if pair and pair[-1].event == Event.GRANTED else None


def list_shares(actor: Actor) -> list[dict[str, Any]]:
    _require_owner(actor)
    found = []
    for (grantor, _), rows in _latest_by_pair().items():
        grant = _active_grant(rows)
        if grantor == actor.person_id and grant:
            found.append(_share_json(grant, None))
    return sorted(found, key=lambda s: (s["granted_at"], s["id"]))


def grant(actor: Actor, grantee: uuid.UUID, audit: AuditActor) -> dict[str, Any]:
    _require_owner(actor)
    if grantee == actor.person_id:
        raise errors.CannotShareWithSelf("There's no need to share with yourself.")
    if grantee not in people.platform_user_ids():
        raise errors.NotAMember("Only people with a sign-in can be given a shared view.")
    if _active_grant(_latest_by_pair().get((actor.person_id, grantee), [])):
        raise errors.AlreadyShared("Already shared with this person.")
    row = DashboardShare.objects.create(
        grantor_person_id=actor.person_id,
        grantee_person_id=grantee,
        event=Event.GRANTED,
        event_at=get_clock().now(),
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "dashboard.share_granted",
        "dashboard_share",
        row.id,
        None,
        {"grantee_person_id": str(grantee)},
    )
    return _share_json(row, None)


def withdraw(actor: Actor, share_id: uuid.UUID, audit: AuditActor) -> dict[str, Any]:
    _require_owner(actor)
    for (grantor, grantee), rows in _latest_by_pair().items():
        grant_row = _active_grant(rows)
        if grantor == actor.person_id and grant_row and grant_row.id == share_id:
            event = DashboardShare.objects.create(
                grantor_person_id=grantor,
                grantee_person_id=grantee,
                event=Event.WITHDRAWN,
                event_at=get_clock().now(),
                created_by=audit.actor_id,
            )
            record_audit(
                audit,
                "dashboard.share_withdrawn",
                "dashboard_share",
                grant_row.id,
                {"grantee_person_id": str(grantee)},
                None,
            )
            return _share_json(grant_row, event)
    raise NotVisible("No such active share.")


def shared_with_me(actor: Actor) -> list[dict[str, Any]]:
    """Headline totals from every owner who currently shares with the caller."""
    found: list[dict[str, Any]] = []
    names = {p.id: p.display_name for p in people.list_people()}
    for (grantor, grantee), rows in sorted(_latest_by_pair().items(), key=lambda kv: str(kv[0])):
        if grantee != actor.person_id or not _active_grant(rows):
            continue
        day = today()
        ctx = ViewContext(Scope(None), "responsibility", day, day, True, grantor, actor.user_id)
        with read_transaction():
            sheet = balance_sheet.sheet(ctx)
            position = liquidity.position(ctx)
            flow = cash_flow.current_month_flow(ctx)
        found.append(
            {
                "grantor_name": names.get(grantor, "Household owner"),
                "as_of": day.isoformat(),
                "generated_at": get_clock().now().isoformat(),
                "net_worth": money_required(sheet.net_worth),
                "assets": money_required(sheet.assets_total),
                "liabilities": money_required(sheet.liabilities_total),
                "net_savings": money_required(flow.net_savings),
                "savings_rate": presenters.rate(flow.savings_rate),
                "available_after_dues": money_required(position.available_after_dues),
            }
        )
    return found
