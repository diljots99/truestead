"""Payee resolution and management (research R6, FR-017)."""

from __future__ import annotations

import uuid
from typing import Any

from django.db import transaction
from django.db.models import Max

from pfm.audit.application.services import AuditActor, record_audit
from pfm.categorisation.application.facts import EntryFacts
from pfm.categorisation.domain import normalise as n
from pfm.categorisation.infrastructure.models import EntryPayee, Payee, PayeeAlias, PayeeMerge
from pfm.common.clock import get_clock
from pfm.common.problems import Conflict, NotVisible


def current_payee(entry_id: uuid.UUID) -> Payee | None:
    row = EntryPayee.objects.filter(entry_id=entry_id).order_by("-version").first()
    return row.payee if row and row.payee_id else None


def current_payees(entry_ids: list[uuid.UUID]) -> dict[uuid.UUID, Payee | None]:
    """The current payee of many entries in one query (the latest version wins)."""
    latest: dict[uuid.UUID, EntryPayee] = {}
    for row in (
        EntryPayee.objects.filter(entry_id__in=entry_ids)
        .select_related("payee")
        .order_by("version")
    ):
        latest[row.entry_id] = row
    return {i: (latest[i].payee if i in latest and latest[i].payee_id else None) for i in entry_ids}


def _write(entry_id: uuid.UUID, payee: Payee | None, source: str) -> None:
    latest = EntryPayee.objects.filter(entry_id=entry_id).aggregate(v=Max("version"))["v"] or 0
    EntryPayee.objects.create(entry_id=entry_id, payee=payee, version=latest + 1, source=source)


def _find(kind: str, value: str) -> Payee | None:
    alias = (
        PayeeAlias.objects.filter(kind=kind, value_normalised=value).select_related("payee").first()
    )
    return alias.payee if alias else None


@transaction.atomic
def resolve(facts: EntryFacts) -> Payee | None:
    """Look up by VPA then by normalised name; create when none exist; null when unusable."""
    if EntryPayee.objects.filter(entry_id=facts.entry_id).exists():
        return current_payee(facts.entry_id)
    vpa = n.normalise_vpa(facts.vpa or "")
    name_source = facts.payee or (
        vpa.split("@")[0] if vpa else (facts.narration if not facts.upi else "")
    )
    name = n.normalise_payee(name_source) if name_source else ""
    payee = (_find("vpa", vpa) if vpa else None) or (_find("name", name) if name else None)
    if payee is None and (vpa or name):
        payee = Payee.objects.create(name=(facts.payee or name_source or vpa).strip()[:200])
    if payee is not None:
        for kind, value in (("vpa", vpa), ("name", name)):
            if value:
                PayeeAlias.objects.get_or_create(
                    kind=kind, value_normalised=value, defaults={"payee": payee}
                )
    _write(facts.entry_id, payee, "auto")
    return payee


def aliases_of(payee: Payee) -> tuple[str, ...]:
    return tuple(payee.aliases.values_list("value_normalised", flat=True))


# ---------------------------------------------------------------- management (T075)
def _payee_json(p: Payee) -> dict[str, Any]:
    # `p.aliases.all()` reads the prefetched rows: no query per payee
    return {
        "id": str(p.id),
        "name": p.name,
        "is_person": p.is_person,
        "person_id": str(p.person_id) if p.person_id else None,
        "aliases": [a.value_normalised for a in p.aliases.all()],
    }


def list_payees() -> list[dict[str, Any]]:
    """Every live payee with its aliases: two queries however many payees there are."""
    rows = Payee.objects.filter(merged_into__isnull=True).prefetch_related("aliases")
    return [_payee_json(p) for p in rows.order_by("name")]


def payee_json(payee_id: uuid.UUID) -> dict[str, Any]:
    """One live payee in the list shape (the detail route)."""
    payee = (
        Payee.objects.filter(id=payee_id, merged_into__isnull=True)
        .prefetch_related("aliases")
        .first()
    )
    if payee is None:
        raise NotVisible("No such payee.")
    return _payee_json(payee)


def get_payee(payee_id: uuid.UUID) -> Payee:
    payee = Payee.objects.filter(id=payee_id, merged_into__isnull=True).first()
    if payee is None:
        raise NotVisible("No such payee.")
    return payee  # type: ignore[no-any-return]


@transaction.atomic
def update_payee(payee: Payee, changes: dict[str, Any], audit: AuditActor) -> Payee:
    before = {"name": payee.name, "is_person": payee.is_person}
    for field in ("name", "is_person", "person_id"):
        if field in changes:
            setattr(payee, field, changes[field])
    payee.save()
    record_audit(
        audit,
        "update",
        "payee",
        payee.id,
        before=before,
        after={"name": payee.name, "is_person": payee.is_person},
    )
    return payee


@transaction.atomic
def merge(source: Payee, target: Payee, audit: AuditActor) -> PayeeMerge:
    if source.id == target.id:
        raise Conflict("Pick two different payees.")
    aliases = list(source.aliases.values_list("id", flat=True))
    PayeeAlias.objects.filter(payee=source).update(payee=target)
    entries = list(EntryPayee.objects.filter(payee=source).values_list("id", flat=True))
    EntryPayee.objects.filter(payee=source).update(payee=target)
    source.merged_into = target
    source.save()
    record = PayeeMerge.objects.create(
        source=source,
        target=target,
        moved_aliases=[str(a) for a in aliases],
        moved_entries=[str(e) for e in entries],
    )
    record_audit(audit, "merge", "payee", target.id, after={"merged": str(source.id)})
    return record  # type: ignore[no-any-return]


@transaction.atomic
def unmerge(merge_id: uuid.UUID, audit: AuditActor) -> PayeeMerge:
    record = PayeeMerge.objects.filter(id=merge_id).first()
    if record is None:
        raise NotVisible("No such merge.")
    if record.undone_at is not None:
        raise Conflict("This merge was already undone.")
    PayeeAlias.objects.filter(id__in=record.moved_aliases).update(payee=record.source)
    EntryPayee.objects.filter(id__in=record.moved_entries).update(payee=record.source)
    source = record.source
    source.merged_into = None
    source.save()
    record.undone_at = get_clock().now()
    record.save()
    record_audit(audit, "unmerge", "payee", record.target_id, after={"restored": str(source.id)})
    return record  # type: ignore[no-any-return]
