"""UPI ids held by own accounts or counterparty people (spec 024, R1 to R4).

One record per value in a household, on exactly one holder: an account (many per account) or a
person (the person is a plain id, owned by the categorisation module). Only the household owner
changes anything; every change is audited.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.db import IntegrityError, transaction

from pfm.accounts.application import accounts
from pfm.accounts.application.errors import OwnerOnly
from pfm.accounts.domain import upi_ids as d
from pfm.accounts.infrastructure.models import FinancialAccount, UpiId
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor


def as_json(upi: UpiId) -> dict[str, Any]:
    return {
        "id": str(upi.id),
        "value": upi.value,
        "payee_id": str(upi.payee_id) if upi.payee_id else None,
        "account_id": str(upi.account_id) if upi.account_id else None,
    }


def find(value: str) -> UpiId | None:
    key = d.normalise(value)
    return UpiId.objects.filter(value=key).first() if key else None


def get(upi_id: uuid.UUID) -> UpiId:
    found = UpiId.objects.filter(id=upi_id).first()
    if found is None:
        raise NotVisible("No such UPI id.")
    return found  # type: ignore[no-any-return]


def own_account_map() -> dict[str, uuid.UUID]:
    """Every UPI id of an own account, by value: one query (R10)."""
    return {
        value: account_id
        for value, account_id in UpiId.objects.filter(account__isnull=False).values_list(
            "value", "account_id"
        )
    }


def own_upi_accounts(text: str, own: dict[str, uuid.UUID]) -> frozenset[uuid.UUID]:
    """The own accounts whose UPI id appears in a narration."""
    return frozenset(own[v] for v in d.in_text(text) if v in own) if own else frozenset()


# ---------------------------------------------------------------- people (called by categorisation)
def ensure_for_payee(payee_id: uuid.UUID, value: str) -> UpiId | None:
    """Attach a value read from a narration to a person unless it is already held. No audit:
    this is the system reading statements, not an owner decision."""
    key = d.normalise(value)
    if not key or len(key) > 120:
        return None
    existing = find(key)
    if existing is not None:
        return existing
    return UpiId.objects.create(value=key, payee_id=payee_id)  # type: ignore[no-any-return]


def for_payees(payee_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[dict[str, str]]]:
    """UPI ids of many people in one query."""
    out: dict[uuid.UUID, list[dict[str, str]]] = {}
    for row in UpiId.objects.filter(payee_id__in=payee_ids).order_by("value"):
        assert row.payee_id is not None
        out.setdefault(row.payee_id, []).append({"id": str(row.id), "value": row.value})
    return out


def payee_ids_with_value_like(term: str) -> Any:
    """A queryset of person ids whose UPI id contains the text (for the people search)."""
    return UpiId.objects.filter(payee_id__isnull=False, value__icontains=d.normalise(term)).values(
        "payee_id"
    )


def reassign_payee(source_id: uuid.UUID, target_id: uuid.UUID) -> list[uuid.UUID]:
    """Hand every UPI id of one person to another (a merge). Returns the ids moved."""
    moved = list(UpiId.objects.filter(payee_id=source_id).values_list("id", flat=True))
    UpiId.objects.filter(id__in=moved).update(payee_id=target_id)
    return moved


def restore_payee(ids: list[Any], held_by: uuid.UUID, payee_id: uuid.UUID) -> int:
    """Give back the UPI ids a merge moved, but only those the target still holds; one since
    moved to an account or another person stays where it is. Returns how many were left."""
    back = UpiId.objects.filter(id__in=ids, payee_id=held_by)
    back_ids = list(back.values_list("id", flat=True))
    UpiId.objects.filter(id__in=back_ids).update(payee_id=payee_id)
    return len(ids) - len(back_ids)


def _unused(key: str) -> None:
    held = find(key)
    if held is not None:
        who = "one of your accounts" if held.account_id else "a person in your payees list"
        raise Conflict(f"{key} is already used by {who}. Move it from there instead.")


def _create(value: str, audit: AuditActor, **holder: Any) -> UpiId:
    key = d.normalise(value)
    if not d.is_valid(key):
        raise Problem("Enter a UPI id such as name@bank (letters, digits, dots and dashes).")
    _unused(key)
    try:
        with transaction.atomic():
            upi = UpiId.objects.create(value=key, created_by=audit.actor_id[:64], **holder)
    except IntegrityError as exc:  # a second request won the race
        raise Conflict(f"{key} is already in use.") from exc
    record_audit(audit, "create", "upi_id", upi.id, after=as_json(upi))
    return upi  # type: ignore[no-any-return]


@transaction.atomic
def add_to_payee(payee_id: uuid.UUID, value: str, audit: AuditActor) -> UpiId:
    return _create(value, audit, payee_id=payee_id)


@transaction.atomic
def move(
    upi: UpiId,
    audit: AuditActor,
    *,
    payee_id: uuid.UUID | None = None,
    account: FinancialAccount | None = None,
) -> UpiId:
    """Hand a UPI id to another person or to an account (R3)."""
    if (payee_id is None) == (account is None):
        raise Problem("Say whether it moves to a person or to an account, not both.")
    before = as_json(upi)
    upi.payee_id = payee_id
    upi.account = account
    upi.save()
    record_audit(audit, "move", "upi_id", upi.id, before=before, after=as_json(upi))
    return upi


@transaction.atomic
def remove(upi: UpiId, audit: AuditActor) -> None:
    record_audit(audit, "delete", "upi_id", upi.id, before=as_json(upi))
    upi.delete()


# ---------------------------------------------------------------- accounts (called by the API)
def _owner(actor: Actor, what: str) -> None:
    if not actor.is_owner:
        raise OwnerOnly(f"Ask the household owner to {what}.")


def list_for(actor: Actor, account_id: uuid.UUID) -> list[dict[str, Any]]:
    accounts.get_account(actor, account_id)
    return [as_json(u) for u in UpiId.objects.filter(account_id=account_id).order_by("value")]


@transaction.atomic
def add_to_account(
    actor: Actor, audit: AuditActor, account_id: uuid.UUID, value: str
) -> dict[str, Any]:
    _owner(actor, "add a UPI id")
    account = accounts.get_account(actor, account_id)
    return as_json(_create(value, audit, account=account))


@transaction.atomic
def remove_from_account(
    actor: Actor, audit: AuditActor, account_id: uuid.UUID, upi_id: uuid.UUID
) -> None:
    _owner(actor, "remove a UPI id")
    accounts.get_account(actor, account_id)
    upi = get(upi_id)
    if upi.account_id != account_id:
        raise NotVisible("No such UPI id on this account.")
    remove(upi, audit)


def get_account_for_move(actor: Actor, account_id: uuid.UUID) -> FinancialAccount:
    _owner(actor, "move a UPI id")
    return accounts.get_account(actor, account_id)
