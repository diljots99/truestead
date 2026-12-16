"""Payee resolution and management (research R6, FR-017)."""

from __future__ import annotations

import uuid
from typing import Any

from django.db import transaction
from django.db.models import Count, Exists, F, Max, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Coalesce

from pfm.accounts.application import upi_ids
from pfm.accounts.domain import upi_ids as upi_domain
from pfm.audit.application.services import AuditActor, record_audit
from pfm.categorisation.application.facts import EntryFacts
from pfm.categorisation.domain import counterparties as cp
from pfm.categorisation.domain import normalise as n
from pfm.categorisation.infrastructure.models import (
    EntryAssociation,
    EntryPayee,
    Payee,
    PayeeAlias,
    PayeeMerge,
)
from pfm.common.clock import get_clock
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.common.tenancy import current_tenant_id
from pfm.identity.application.membership import Actor
from pfm.ledger.application.entries import get_entry
from pfm.ledger.infrastructure.models import JournalEntry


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


OWN_ACCOUNT = "own_acct"  # fits the 10-character source column


def find_upi_id(value: str) -> Any:
    """The UPI id record for a value; an older VPA alias is copied across on first use."""
    held = upi_ids.find(value)
    if held is not None:
        return held
    alias = PayeeAlias.objects.filter(
        kind="vpa", value_normalised=upi_domain.normalise(value).upper()
    ).first()
    return upi_ids.ensure_for_payee(alias.payee_id, value) if alias else None


@transaction.atomic
def resolve(facts: EntryFacts) -> Payee | None:
    """Find the person for a payment: by UPI id, then by normalised name; create one when none
    exist; none when the UPI id is one of the owner's own accounts (R9) or nothing is usable."""
    if EntryPayee.objects.filter(entry_id=facts.entry_id).exists():
        return current_payee(facts.entry_id)
    vpa = n.normalise_vpa(facts.vpa or "")
    held = find_upi_id(vpa) if vpa else None
    if held is not None and held.account_id:
        _write(facts.entry_id, None, OWN_ACCOUNT)
        return None
    name_source = facts.payee or (
        vpa.split("@")[0] if vpa else (facts.narration if not facts.upi else "")
    )
    name = n.normalise_payee(name_source) if name_source else ""
    holder = (
        Payee.objects.filter(id=held.payee_id, merged_into__isnull=True).first() if held else None
    )
    payee = holder or (_find("name", name) if name else None)
    if payee is None and (vpa or name):
        payee = Payee.objects.create(name=(facts.payee or name_source or vpa).strip()[:200])
    if payee is not None:
        for kind, value in (("vpa", vpa), ("name", name)):
            if value:
                PayeeAlias.objects.get_or_create(
                    kind=kind, value_normalised=value, defaults={"payee": payee}
                )
        if vpa:
            upi_ids.ensure_for_payee(payee.id, vpa)
    _write(facts.entry_id, payee, "auto")
    return payee


def aliases_of(payee: Payee) -> tuple[str, ...]:
    return tuple(payee.aliases.values_list("value_normalised", flat=True))


# ---------------------------------------------------------------- management (T075, spec 024)
def _current_rows(payee_ref: Any, actor: Any = None) -> QuerySet[EntryPayee]:
    """EntryPayee rows that are the latest version of their entry and point at the payee."""
    newer = EntryPayee.objects.filter(
        entry_id=OuterRef("entry_id"), version__gt=OuterRef("version")
    )
    rows = EntryPayee.objects.filter(payee=payee_ref).filter(~Exists(newer))
    if actor is not None:
        from pfm.ledger.application.entries import visible_entries

        rows = rows.filter(entry_id__in=visible_entries(actor).values("id"))
    return rows


def _payee_json(
    p: Payee,
    *,
    entry_count: int | None = None,
    last_seen: Any = None,
    balance: dict[str, Any] | None = None,
    upi: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    # aliases are prefetched and `upi` was read for the whole page: no query per payee
    aliases = list(p.aliases.all())
    return {
        "id": str(p.id),
        "name": p.name,
        "is_person": p.is_person,
        "person_id": str(p.person_id) if p.person_id else None,
        "aliases": [a.value_normalised for a in aliases],
        "name_variants": [a.value_normalised for a in aliases if a.kind == "name"],
        "upi_ids": upi or [],
        "notes": p.notes,
        "roles": list(p.roles or []),
        "entry_count": entry_count,
        "last_seen": last_seen.isoformat() if last_seen else None,
        "balance": balance,
    }


def list_payees() -> list[dict[str, Any]]:
    """Every live payee with its aliases and UPI ids: three queries however many there are."""
    rows = list(Payee.objects.filter(merged_into__isnull=True).prefetch_related("aliases"))
    held = upi_ids.for_payees([p.id for p in rows])
    return [_payee_json(p, upi=held.get(p.id)) for p in sorted(rows, key=lambda p: p.name)]


ORDERINGS = {
    "name": (F("name").asc(), F("id").asc()),
    "-name": (F("name").desc(), F("id").asc()),
    "entries": (F("entry_count").asc(), F("id").asc()),
    "-entries": (F("entry_count").desc(), F("id").asc()),
    "last_seen": (F("last_seen").asc(nulls_last=True), F("id").asc()),
    "-last_seen": (F("last_seen").desc(nulls_last=True), F("id").asc()),
}
MAX_PAGE_SIZE = 200


def list_page(
    actor: Any,
    *,
    page: int = 1,
    page_size: int = 50,
    search: str = "",
    role: str = "",
    ordering: str = "-entries",
    only_with_entries: bool = False,
) -> dict[str, Any]:
    """One page of people with entry count, last seen and balance: a fixed number of queries
    (the page, its aliases, its UPI ids, its association rows and their entries) (R8)."""
    from django.db.models import DateField

    page_size = max(1, min(page_size, MAX_PAGE_SIZE))
    page = max(1, page)
    current = _current_rows(OuterRef("pk"), actor)
    count_sq = current.values("payee").annotate(c=Count("id")).values("c")
    date_sq = (
        current.annotate(
            d=Subquery(
                JournalEntry.objects.filter(pk=OuterRef("entry_id")).values("entry_date")[:1]
            )
        )
        .values("payee")
        .annotate(m=Max("d"))
        .values("m")
    )
    qs = Payee.objects.filter(merged_into__isnull=True).annotate(
        entry_count=Coalesce(Subquery(count_sq), 0),
        last_seen=Subquery(date_sq, output_field=DateField()),
    )
    if search.strip():
        term = search.strip()
        qs = qs.filter(
            Q(name__icontains=term)
            | Exists(
                PayeeAlias.objects.filter(payee=OuterRef("pk"), value_normalised__icontains=term)
            )
            | Q(id__in=upi_ids.payee_ids_with_value_like(term))
        )
    wanted = cp.normalise_roles([role])
    if wanted:
        qs = qs.filter(roles__contains=wanted)
    if only_with_entries:
        qs = qs.filter(entry_count__gt=0)
    order = ORDERINGS.get(ordering)
    if order is None:
        raise Problem("Sort by name, entries or last_seen (add a minus sign to reverse).")
    qs = qs.order_by(*order)
    total = qs.count()
    rows = list(qs.prefetch_related("aliases")[(page - 1) * page_size : page * page_size])
    balances = balances_for([p.id for p in rows])
    held = upi_ids.for_payees([p.id for p in rows])
    return {
        "count": total,
        "page": page,
        "page_size": page_size,
        "results": [
            _payee_json(
                p,
                entry_count=p.entry_count,
                last_seen=p.last_seen,
                balance=balances.get(p.id),
                upi=held.get(p.id),
            )
            for p in rows
        ],
    }


def payee_json(payee_id: uuid.UUID) -> dict[str, Any]:
    """One live payee in the list shape (the detail route)."""
    payee = (
        Payee.objects.filter(id=payee_id, merged_into__isnull=True)
        .prefetch_related("aliases")
        .first()
    )
    if payee is None:
        raise NotVisible("No such payee.")
    count = _current_rows(payee.id).count()
    return _payee_json(
        payee,
        entry_count=count,
        last_seen=_last_seen(payee.id),
        balance=balances_for([payee.id]).get(payee.id),
        upi=upi_ids.for_payees([payee.id]).get(payee.id),
    )


def _last_seen(payee_id: uuid.UUID) -> Any:
    ids = _current_rows(payee_id).values("entry_id")
    return JournalEntry.objects.filter(id__in=ids).aggregate(d=Max("entry_date"))["d"]


def balances_for(payee_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, Any]]:
    """The balance with each person who has any balance-moving association (R14): two queries
    (their rows, then the entries behind them)."""
    from pfm.categorisation.application import associations

    return associations.balances(payee_ids)


def get_payee(payee_id: uuid.UUID) -> Payee:
    payee = Payee.objects.filter(id=payee_id, merged_into__isnull=True).first()
    if payee is None:
        raise NotVisible("No such payee.")
    return payee  # type: ignore[no-any-return]


def of_entry(actor: Actor, entry_id: uuid.UUID) -> dict[str, Any]:
    """Who an entry is linked to; both fields are None when it is not linked."""
    get_entry(actor, entry_id)
    payee = current_payee(entry_id)
    return {
        "payee_id": str(payee.id) if payee else None,
        "payee_name": payee.name if payee else None,
    }


@transaction.atomic
def link_entry(
    actor: Actor, entry_id: uuid.UUID, payee_id: uuid.UUID | None, name: str, audit: AuditActor
) -> dict[str, Any]:
    """The owner says who an entry was with. A name adds that payee (or reuses the same name);
    neither an id nor a name removes the link. Earlier links stay as earlier versions."""
    get_entry(actor, entry_id)
    before = current_payee(entry_id)
    payee = get_payee(payee_id) if payee_id else None
    name = " ".join(name.split())[:200]
    if payee is None and name:
        payee = Payee.objects.filter(name__iexact=name, merged_into__isnull=True).first()
        if payee is None:
            payee = Payee.objects.create(name=name)
            record_audit(audit, "create", "payee", payee.id, after={"name": name})
    _write(entry_id, payee, "owner")
    record_audit(
        audit,
        "update",
        "entry_payee",
        entry_id,
        before={"payee_id": str(before.id) if before else None},
        after={"payee_id": str(payee.id) if payee else None},
    )
    return of_entry(actor, entry_id)


@transaction.atomic
def update_payee(payee: Payee, changes: dict[str, Any], audit: AuditActor) -> Payee:
    before = {"name": payee.name, "is_person": payee.is_person, "notes": payee.notes}
    before["roles"] = list(payee.roles or [])
    if "name" in changes:
        name = str(changes["name"]).strip()
        if not name:
            raise Problem("A person needs a name.")
        payee.name = name[:200]
    for field in ("is_person", "person_id"):
        if field in changes:
            setattr(payee, field, changes[field])
    if "notes" in changes:
        payee.notes = str(changes["notes"] or "")[:4000]
    if "roles" in changes:
        roles = changes["roles"]
        if not isinstance(roles, list):
            raise Problem("Roles must be a list of words.")
        cleaned = cp.normalise_roles(roles)
        problem = cp.roles_problem(cleaned)
        if problem:
            raise Problem(problem)
        payee.roles = cleaned
    payee.save()
    record_audit(
        audit,
        "update",
        "payee",
        payee.id,
        before=before,
        after={
            "name": payee.name,
            "is_person": payee.is_person,
            "notes": payee.notes,
            "roles": list(payee.roles or []),
        },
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
    moved_upi = upi_ids.reassign_payee(source.id, target.id)
    moved_assoc = list(EntryAssociation.objects.filter(payee=source).values_list("id", flat=True))
    EntryAssociation.objects.filter(payee=source).update(payee=target)
    roles_before = list(target.roles or [])
    target.roles = cp.normalise_roles([*roles_before, *(source.roles or [])])[: cp.MAX_ROLES]
    target.save()
    source.merged_into = target
    source.save()
    record = PayeeMerge.objects.create(
        source=source,
        target=target,
        moved_aliases=[str(a) for a in aliases],
        moved_entries=[str(e) for e in entries],
        moved_upi_ids=[str(u) for u in moved_upi],
        moved_associations=[str(a) for a in moved_assoc],
        roles_before=roles_before,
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
    target = record.target
    left = upi_ids.restore_payee(record.moved_upi_ids, target.id, record.source_id)
    EntryAssociation.objects.filter(id__in=record.moved_associations).update(payee=record.source)
    # Take back only the roles the merge added; roles the owner added since stay.
    added = set(record.source.roles or []) - set(record.roles_before)
    target.roles = [r for r in (target.roles or []) if r not in added]
    target.save()
    source = record.source
    source.merged_into = None
    source.save()
    record.undone_at = get_clock().now()
    record.save()
    record_audit(
        audit,
        "unmerge",
        "payee",
        record.target_id,
        after={"restored": str(source.id), "upi_ids_left_in_place": left},
    )
    return record  # type: ignore[no-any-return]


# ---------------------------------------------------------------- detection (R9, R11)
def _entries_with_upi_id(value: str) -> list[uuid.UUID]:
    from pfm.ingestion.infrastructure.models import ExtractedLine

    return list(
        ExtractedLine.objects.filter(
            upi__vpa__iexact=value, import_obj__state="posted", entry_id__isnull=False
        )
        .exclude(dup_status__in=["matched_manual", "matched_alert"])
        .values_list("entry_id", flat=True)
    )


HAND_SET = ("owner", "merge")


@transaction.atomic
def rescan_upi_id(upi: Any, audit: AuditActor) -> dict[str, int]:
    """Re-read the entries that carry one UPI id so each points at the right holder (R3, R9).

    An entry whose holder is an account has no person (flagged `own_account`); an entry whose
    holder is a person is attached to that person. Entries already right are left alone, and the
    narration is never touched.
    """
    ids = _entries_with_upi_id(upi.value)
    want = None if upi.account_id else Payee.objects.filter(id=upi.payee_id).first()
    source = OWN_ACCOUNT if upi.account_id else "upi_id"
    want_id = want.id if want else None
    latest: dict[uuid.UUID, EntryPayee] = {}
    for row in EntryPayee.objects.filter(entry_id__in=ids).order_by("version"):
        latest[row.entry_id] = row
    stale = []
    for i in ids:
        row = latest.get(i)
        have = row.payee_id if row else None
        if have == want_id:
            continue
        # A person the owner chose by hand is theirs to change, unless the id is an own account's.
        if have is not None and row.source in HAND_SET and not upi.account_id:  # type: ignore[union-attr]
            continue
        stale.append(i)
    versions = dict(
        EntryPayee.objects.filter(entry_id__in=stale)
        .values_list("entry_id")
        .annotate(v=Max("version"))
    )
    EntryPayee.objects.bulk_create(
        EntryPayee(
            tenant_id=current_tenant_id(),
            entry_id=i,
            payee=want,
            version=versions.get(i, 0) + 1,
            source=source,
        )
        for i in stale
    )
    record_audit(
        audit, "rescan", "upi_id", upi.id, after={"entries": len(ids), "changed": len(stale)}
    )
    return {"entries": len(ids), "changed": len(stale)}


def seed_from_entries(audit: AuditActor, *, limit: int = 500) -> dict[str, int]:
    """Give a person to UPI entries that have none, grouped by UPI id (R11). Idempotent: run it
    again until `remaining` is 0. Nothing already decided is changed."""
    from pfm.categorisation.application.facts import get_provider
    from pfm.ingestion.infrastructure.models import ExtractedLine

    limit = max(1, min(limit, 2000))
    have = EntryPayee.objects.values("entry_id")
    waiting = (
        ExtractedLine.objects.filter(
            upi_status="parsed", import_obj__state="posted", entry_id__isnull=False
        )
        .exclude(dup_status__in=["matched_manual", "matched_alert"])
        .exclude(entry_id__in=have)
        .values_list("entry_id", flat=True)
        .distinct()
    )
    batch = list(waiting[:limit])
    people_before = Payee.objects.count()
    for facts in get_provider().facts(batch).values():
        resolve(facts)
    created = Payee.objects.count() - people_before
    remaining = waiting.count()
    record_audit(
        audit, "seed", "payee", uuid.UUID(int=0), after={"read": len(batch), "created": created}
    )
    return {"read": len(batch), "people_created": created, "remaining": remaining}


def entries_of(
    actor: Any, payee_id: uuid.UUID, *, page: int = 1, page_size: int = 50
) -> dict[str, Any]:
    """The entries read as this person, newest first, with their parts (R16): a fixed number of
    queries (the page of entries, their totals and directions, their associations)."""
    from pfm.categorisation.application import associations
    from pfm.categorisation.application.entry_facts import entry_info

    get_payee(payee_id)
    page_size = max(1, min(page_size, MAX_PAGE_SIZE))
    page = max(1, page)
    ids = _current_rows(payee_id, actor).values("entry_id")
    qs = JournalEntry.objects.filter(id__in=ids).order_by("-entry_date", "-id")
    total = qs.count()
    entries = list(qs[(page - 1) * page_size : page * page_size])
    info = entry_info([e.id for e in entries])
    parts: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for a in EntryAssociation.objects.filter(
        entry_id__in=[e.id for e in entries], deleted_at__isnull=True
    ).select_related("payee"):
        parts.setdefault(a.entry_id, []).append(associations.as_json(a))
    return {
        "count": total,
        "page": page,
        "page_size": page_size,
        "results": [
            {
                "entry_id": str(e.id),
                "date": e.entry_date.isoformat(),
                "narration": e.description,
                "amount": str(info[e.id].total),
                "currency": info[e.id].currency,
                "direction": info[e.id].direction,
                "associations": parts.get(e.id, []),
            }
            for e in entries
        ],
    }
