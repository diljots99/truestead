"""Suggest likely assets from posted purchases (US2, R8). The rule is pure (domain.suggest); this
module reads lines, stores one suggestion per line, and handles accept and dismiss."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.assets.application import audit as audit_log
from pfm.assets.application import core
from pfm.assets.application import settings as asset_settings
from pfm.assets.domain import reference
from pfm.assets.domain.capitalise import capitalisable_remaining
from pfm.assets.domain.suggest import suggestion_reason
from pfm.assets.infrastructure.models import AssetSuggestion
from pfm.audit.application.services import AuditActor
from pfm.common.problems import Conflict, NotVisible
from pfm.identity.application.membership import Actor
from pfm.ledger.application import assets_port
from pfm.ledger.application.events import CategoryTagged, EntriesPosted

SWEEP_DAYS = 31


def evaluate(info: assets_port.LineInfo) -> AssetSuggestion | None:
    """Create the suggestion for one purchase line when the rule says so (idempotent per line)."""
    if info.settled or info.is_pending or info.side != "D":
        return None
    existing = AssetSuggestion.objects.filter(line_id=info.line_id).first()
    if existing is not None and existing.state != "open":
        return None
    return _suggest(
        info,
        existing,
        Decimal(asset_settings.get_settings().capitalisation_threshold),
        asset_settings.durable_ids(),
        core.linked_to_line(info.line_id),
    )


def _suggest(
    info: assets_port.LineInfo,
    existing: AssetSuggestion | None,
    threshold: Decimal,
    durable: set[uuid.UUID],
    linked: Decimal,
) -> AssetSuggestion | None:
    free = capitalisable_remaining(info.amount, [linked])
    hit = reference.merchant_match(info.description)
    reason = suggestion_reason(
        amount=info.amount,
        threshold=threshold,
        category_id=info.category_id,
        durable_category_ids=durable,
        merchant_hit=hit is not None,
        capitalised=free < info.amount,
        dismissed=False,
    )
    if reason is None:
        return None
    if existing is not None:  # a category arrived after the merchant matched: sharpen the reason
        if existing.reason != reason:  # pragma: no branch
            existing.reason = reason
            existing.save()
        return None
    return AssetSuggestion.objects.create(  # type: ignore[no-any-return]
        line_id=info.line_id,
        entry_id=info.entry_id,
        amount=info.amount,
        entry_date=info.entry_date,
        merchant_text=(hit[1] if hit else info.description)[:200],
        reason=reason,
    )


def on_entries_posted(event: EntriesPosted) -> None:
    """Subscribed to the ledger's EntriesPosted event: look at the new purchase lines."""
    for info in assets_port.entry_lines(event.entry_id):
        evaluate(info)


def on_entries_posted_batch(batch: list[EntriesPosted]) -> None:
    """The same for every entry of a bulk posting: the settings and the existing suggestions and
    purchase links are read once, not once per line."""
    infos = [
        i
        for i in assets_port.entries_lines([e.entry_id for e in batch])
        if not (i.settled or i.is_pending or i.side != "D")
    ]
    if not infos:
        return
    line_ids = [i.line_id for i in infos]
    existing = {s.line_id: s for s in AssetSuggestion.objects.filter(line_id__in=line_ids)}
    threshold = Decimal(asset_settings.get_settings().capitalisation_threshold)
    durable = asset_settings.durable_ids()
    linked = core.linked_to_lines(line_ids)
    for info in infos:
        found = existing.get(info.line_id)
        if found is None or found.state == "open":
            _suggest(info, found, threshold, durable, linked.get(info.line_id, Decimal(0)))


def on_category_tagged(event: CategoryTagged) -> None:
    """A line was (re)categorised after posting: a durable category can now make it a suggestion."""
    for info in assets_port.lines_by_ids([event.line_id]).values():
        if info.account_type == "expense" and not info.settled:  # pragma: no branch
            evaluate(info)


def mark_stale() -> int:
    count = 0
    for s in AssetSuggestion.objects.filter(state="open"):
        free = capitalisable_remaining(Decimal(s.amount), [core.linked_to_line(s.line_id)])
        if assets_port.line_settled(s.line_id) or free <= 0:
            s.state = "stale"
            s.save()
            count += 1
    return count


def sweep(on: dt.date | None = None) -> int:
    """Nightly: look back a month (catches re-categorised lines and a changed threshold)."""
    on = on or core.today()
    created = 0
    system = Actor(user_id=0, role="owner", person_id=None)  # type: ignore[arg-type]
    for info in assets_port.purchase_lines(
        system, since=on - dt.timedelta(days=SWEEP_DAYS), limit=1000
    ):
        if evaluate(info) is not None:
            created += 1
    mark_stale()
    return created


def open_suggestions(actor: Actor) -> list[AssetSuggestion]:
    mark_stale()
    rows = list(AssetSuggestion.objects.filter(state="open").order_by("-entry_date", "-created_at"))
    visible = assets_port.lines_by_ids([r.line_id for r in rows])
    seen = assets_port.visible_account_ids(actor)
    return [
        r
        for r in rows
        if r.line_id in visible
        and (
            seen is None
            or visible[r.line_id].account_id in seen
            or (visible[r.line_id].account_type == "expense" and actor.is_owner)
        )
    ]


def get(actor: Actor, suggestion_id: Any) -> AssetSuggestion:
    row = AssetSuggestion.objects.filter(id=suggestion_id).first()
    if row is None:
        raise NotVisible("No such suggestion.")
    assets_port.get_line(actor, row.line_id)
    return row  # type: ignore[no-any-return]


@transaction.atomic
def dismiss(actor: Actor, audit: AuditActor, row: AssetSuggestion) -> AssetSuggestion:
    core.require_owner(actor)
    if row.state != "open":
        raise Conflict("This suggestion was already decided.")
    row.state = "dismissed"
    row.decided_at = core.now()
    row.save()
    audit_log.record(audit, "resolve", "asset_suggestion", row.id, after={"state": "dismissed"})
    return row


def prefill(row: AssetSuggestion) -> dict[str, Any]:
    hit = reference.merchant_match(row.merchant_text)
    return {
        "mode": "from_purchase",
        "name": row.merchant_text,
        "category": hit[2] if hit else "other",
        "purchase_date": row.entry_date.isoformat(),
        "purchases": [
            {
                "line_id": str(row.line_id),
                "amount": {"amount": f"{Decimal(row.amount):.2f}", "currency": "INR"},
            }
        ],
    }


def suggestion_json(row: AssetSuggestion) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "line_id": str(row.line_id),
        "entry_id": str(row.entry_id),
        "amount": {"amount": f"{Decimal(row.amount):.2f}", "currency": "INR"},
        "entry_date": row.entry_date.isoformat(),
        "merchant": row.merchant_text,
        "reason": row.reason,
        "state": row.state,
    }


def merchants() -> list[dict[str, str]]:
    return [
        {"normalised_name": n, "display_name": d, "suggested_category": c}
        for n, (d, c) in sorted(reference.durable_merchants().items())
    ]
