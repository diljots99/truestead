"""Review items: open, resolve, and keep the import's state in step (FR-031)."""

from __future__ import annotations

from typing import Any, cast

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.ingestion.domain import review as rules
from pfm.ingestion.infrastructure.models import Import, ReviewItem


def open_item(imp: Import, reason: str, detail: dict[str, Any], audit: AuditActor) -> ReviewItem:
    assert rules.is_valid(reason)
    item = ReviewItem.objects.filter(import_obj=imp, reason=reason, state="open").first()
    if item is not None:
        if item.detail != detail:
            item.detail = detail
            item.save(update_fields=["detail"])
        return cast(ReviewItem, item)
    item = ReviewItem.objects.create(
        import_obj=imp, reason=reason, detail=detail, created_by=audit.actor_id
    )
    record_audit(audit, "review_open", "ingestion_import", imp.id, after={"reason": reason})
    return cast(ReviewItem, item)


def resolve_item(imp: Import, reason: str, audit: AuditActor) -> bool:
    updated = ReviewItem.objects.filter(import_obj=imp, reason=reason, state="open").update(
        state="resolved", resolved_by=audit.actor_id, resolved_at=get_clock().now()
    )
    if updated:
        record_audit(audit, "review_resolve", "ingestion_import", imp.id, after={"reason": reason})
    return bool(updated)


def owner_resolved(imp: Import, reason: str) -> bool:
    """The owner confirmed this reason already (it is not raised again)."""
    return (
        ReviewItem.objects.filter(import_obj=imp, reason=reason, state="resolved")
        .exclude(resolved_by="system")
        .exists()
    )


def open_reasons(imp: Import) -> list[str]:
    return list(
        ReviewItem.objects.filter(import_obj=imp, state="open")
        .order_by("created_at")
        .values_list("reason", flat=True)
    )


def sync(imp: Import, desired: dict[str, dict[str, Any]], audit: AuditActor) -> list[str]:
    """Open every wanted reason, close the system-opened ones no longer wanted. Returns the open
    reasons afterwards."""
    for reason, detail in desired.items():
        if reason in rules.CONFIRMABLE and owner_resolved(imp, reason):
            continue
        open_item(imp, reason, detail, audit)
    for item in ReviewItem.objects.filter(import_obj=imp, state="open"):
        if item.reason not in desired:
            ReviewItem.objects.filter(id=item.id).update(
                state="resolved", resolved_by="system", resolved_at=get_clock().now()
            )
    return open_reasons(imp)
