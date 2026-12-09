"""Several meanings for one payment, and the running balance with a person (spec 024, R12 to R14).

An association never edits the entry or its narration: it says which person a part of the
payment concerns and what it was. Balance-moving kinds (lent, repaid, borrowed) feed the balance.
"""

from __future__ import annotations

import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.categorisation.application.entry_facts import entry_info
from pfm.categorisation.domain import counterparties as cp
from pfm.categorisation.infrastructure.models import EntryAssociation, Payee
from pfm.common.clock import get_clock
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application.entries import get_entry


def _amount(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        amount = Decimal(str(value))
    except InvalidOperation as exc:
        raise Problem("Send the amount as a number, for example 450.00.") from exc
    if not amount.is_finite() or amount <= 0:
        raise Problem("The amount must be more than zero.")
    return amount


def live(entry_id: uuid.UUID) -> list[EntryAssociation]:
    return list(
        EntryAssociation.objects.filter(entry_id=entry_id, deleted_at__isnull=True)
        .select_related("payee")
        .order_by("created_at", "id")
    )


def _check_fit(entry_id: uuid.UUID, mine: list[Decimal | None], keep: uuid.UUID | None) -> None:
    info = entry_info([entry_id]).get(entry_id)
    if info is None:
        raise NotVisible("No such entry.")
    # Lock this entry's parts so two writers cannot both pass the check.
    list(EntryAssociation.objects.select_for_update().filter(entry_id=entry_id).values("id"))
    others = [a.amount for a in live(entry_id) if a.id != keep]
    if not cp.portions_fit(info.total, [*others, *mine]):
        raise Problem(
            "The parts add up to more than this payment, or a part meant for the whole payment "
            "has to be the only one. Change an amount and try again."
        )


def as_json(a: EntryAssociation) -> dict[str, Any]:
    return {
        "id": str(a.id),
        "entry_id": str(a.entry_id),
        "payee_id": str(a.payee_id),
        "payee_name": a.payee.name,
        "kind": a.kind,
        "amount": str(a.amount) if a.amount is not None else None,
        "note": a.note,
        "moves_balance": a.kind in cp.BALANCE_KINDS,
    }


def for_entry(actor: Actor, entry_id: uuid.UUID) -> list[dict[str, Any]]:
    get_entry(actor, entry_id)
    return [as_json(a) for a in live(entry_id)]


@transaction.atomic
def create(
    actor: Actor, entry_id: uuid.UUID, data: dict[str, Any], audit: AuditActor
) -> EntryAssociation:
    get_entry(actor, entry_id)
    kind = str(data.get("kind", ""))
    if kind not in cp.KINDS:
        raise Problem("Pick what this was: " + ", ".join(cp.KINDS) + ".")
    payee = Payee.objects.filter(id=data.get("payee_id"), merged_into__isnull=True).first()
    if payee is None:
        raise Problem("Pick the person this concerns.")
    amount = _amount(data.get("amount"))
    _check_fit(entry_id, [amount], None)
    assoc = EntryAssociation.objects.create(
        entry_id=entry_id,
        payee=payee,
        kind=kind,
        amount=amount,
        note=str(data.get("note") or "")[:1000],
        created_by=str(audit.actor_id)[:64],
    )
    record_audit(audit, "create", "entry_association", assoc.id, after=as_json(assoc))
    return assoc  # type: ignore[no-any-return]


@transaction.atomic
def update(
    actor: Actor, assoc: EntryAssociation, data: dict[str, Any], audit: AuditActor
) -> EntryAssociation:
    get_entry(actor, assoc.entry_id)
    before = as_json(assoc)
    if "kind" in data:
        if data["kind"] not in cp.KINDS:
            raise Problem("Pick what this was: " + ", ".join(cp.KINDS) + ".")
        assoc.kind = data["kind"]
    if "note" in data:
        assoc.note = str(data["note"] or "")[:1000]
    if "amount" in data:
        assoc.amount = _amount(data["amount"])
        _check_fit(assoc.entry_id, [assoc.amount], assoc.id)
    assoc.save()
    record_audit(
        audit, "update", "entry_association", assoc.id, before=before, after=as_json(assoc)
    )
    return assoc


def get(association_id: uuid.UUID) -> EntryAssociation:
    found = (
        EntryAssociation.objects.filter(id=association_id, deleted_at__isnull=True)
        .select_related("payee")
        .first()
    )
    if found is None:
        raise NotVisible("No such association.")
    return found  # type: ignore[no-any-return]


@transaction.atomic
def remove(actor: Actor, assoc: EntryAssociation, audit: AuditActor) -> None:
    get_entry(actor, assoc.entry_id)
    assoc.deleted_at = get_clock().now()
    assoc.save()
    record_audit(audit, "delete", "entry_association", assoc.id, before=as_json(assoc))


def _rows(payee_ids: list[uuid.UUID]) -> list[EntryAssociation]:
    return list(
        EntryAssociation.objects.filter(
            payee_id__in=payee_ids, deleted_at__isnull=True, kind__in=list(cp.BALANCE_KINDS)
        )
    )


def balances(payee_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, Any]]:
    """Balance per person: positive means they owe you, negative means you owe them.

    Two queries however many people: the balance-moving rows, then the entries behind them.
    More than one currency among a person's entries gives an unknown balance.
    """
    rows = _rows(payee_ids)
    if not rows:
        return {}
    info = entry_info({r.entry_id for r in rows})
    out: dict[uuid.UUID, dict[str, Any]] = {}
    currencies: dict[uuid.UUID, set[str]] = {}
    totals: dict[uuid.UUID, Decimal] = {}
    for r in rows:
        entry = info[r.entry_id]  # the ledger never deletes an entry
        amount = r.amount if r.amount is not None else entry.total
        totals[r.payee_id] = totals.get(r.payee_id, Decimal("0")) + cp.balance_delta(r.kind, amount)
        currencies.setdefault(r.payee_id, set()).add(entry.currency)
    for payee_id, total in totals.items():
        mixed = len(currencies[payee_id]) > 1
        out[payee_id] = {
            "amount": None if mixed else str(total),
            "currency": None if mixed else next(iter(currencies[payee_id])),
            "direction": "unknown" if mixed else _direction(total),
        }
    return out


def _direction(total: Decimal) -> str:
    if total > 0:
        return "they_owe_you"
    if total < 0:
        return "you_owe_them"
    return "settled"


def balance_detail(payee_id: uuid.UUID) -> dict[str, Any]:
    """Dated running total with one person (R14): two queries."""
    rows = _rows([payee_id])
    info = entry_info({r.entry_id for r in rows})
    sortable = [
        cp.BalanceRow(
            key=str(r.id),
            date=info[r.entry_id].date.isoformat(),
            kind=r.kind,
            amount=r.amount if r.amount is not None else info[r.entry_id].total,
        )
        for r in rows
    ]
    by_id = {str(r.id): r for r in rows}
    currencies = {info[r.entry_id].currency for r in rows}
    steps = cp.running_balance(sortable)
    mixed = len(currencies) > 1
    return {
        "currency": None if mixed or not currencies else next(iter(currencies)),
        "balance": None if mixed or not steps else str(steps[-1][1]),
        "direction": "unknown" if mixed else (_direction(steps[-1][1]) if steps else "settled"),
        "rows": [
            {
                "association_id": row.key,
                "entry_id": str(by_id[row.key].entry_id),
                "date": row.date,
                "kind": row.kind,
                "amount": str(row.amount),
                "narration": info[by_id[row.key].entry_id].narration,
                "running": None if mixed else str(total),
            }
            for row, total in steps
        ],
    }
