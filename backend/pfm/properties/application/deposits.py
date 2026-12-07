# mypy: disable-error-code="no-any-return"
"""Security deposits and move-out settlement (US4: T093 to T096). Deposits are never income."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum

from pfm.properties.application import ports, rent
from pfm.properties.application.audit import AuditActor, audit
from pfm.properties.application.errors import Conflict, Invalid, NotFound
from pfm.properties.domain import settlement as rules
from pfm.properties.infrastructure import models as m

ZERO = Decimal("0.00")
OUT_KINDS = ("deduction", "refund", "applied_to_arrears")
DEDUCTION_KINDS = {"cost", "arrears", "recharge", "other"}


def held(tenancy: m.Tenancy) -> Decimal:
    """Received less everything released: equals the deposit sub-account balance (R7)."""
    rows = m.DepositEvent.objects.filter(tenancy=tenancy)
    inn = rows.filter(kind="received").aggregate(t=Sum("amount"))["t"] or ZERO
    out = rows.filter(kind__in=OUT_KINDS).aggregate(t=Sum("amount"))["t"] or ZERO
    return inn - out


@transaction.atomic
def receive_deposit(
    actor: AuditActor,
    tenancy: m.Tenancy,
    amount: Decimal,
    on: dt.date,
    entry_id: uuid.UUID | None = None,
) -> m.DepositEvent:
    if amount <= 0:
        raise Invalid("The deposit received must be above zero.")
    if tenancy.status == "closed":
        raise Conflict("This tenancy is closed.")
    posted = ports.ledger().post_deposit_received(tenancy.id, entry_id, amount, on)
    event = m.DepositEvent.objects.create(
        tenancy=tenancy,
        kind="received",
        amount=amount,
        entry_id=posted,
        occurred_on=on,
        created_by=str(actor.actor_id),
    )
    audit(actor, "deposit.receive", "deposit_event", event.id, None, {"amount": str(amount)})
    return event


def _get_move_out(tenancy: m.Tenancy) -> m.MoveOut:
    try:
        return m.MoveOut.objects.get(tenancy=tenancy)
    except m.MoveOut.DoesNotExist as exc:
        raise NotFound("Start the move-out first.") from exc


@transaction.atomic
def start_move_out(
    actor: AuditActor,
    tenancy: m.Tenancy,
    moved_out_on: dt.date,
    inspection_notes: str,
    deductions: list[dict[str, str]],
) -> m.MoveOut:
    if tenancy.status == "closed":
        raise Conflict("This tenancy is already closed.")
    for d in deductions:
        if d.get("kind") not in DEDUCTION_KINDS or Decimal(d["amount"]) <= 0:
            raise Invalid("Each deduction needs a kind and an amount above zero.")
    obj, _ = m.MoveOut.objects.update_or_create(
        tenancy=tenancy,
        defaults={
            "moved_out_on": moved_out_on,
            "inspection_notes": inspection_notes,
            "deductions": deductions,
            "tenant_id": tenancy.tenant_id,
            "created_by": str(actor.actor_id),
        },
    )
    audit(actor, "moveout.draft", "move_out", obj.id, None, {"on": str(moved_out_on)})
    return obj


@transaction.atomic
def settle(
    actor: AuditActor,
    tenancy: m.Tenancy,
    today: dt.date,
    refund_account_id: uuid.UUID | None = None,
) -> rules.Settlement:
    """One transaction: post, record events, close the tenancy, vacate, owe or pay the refund."""
    move = _get_move_out(m.Tenancy.objects.select_for_update().get(id=tenancy.id))
    if move.status == "settled" or tenancy.status == "closed":
        raise Conflict("This move-out is already settled.")
    deductions = [
        rules.Deduction(d["kind"], Decimal(d["amount"]), d.get("link_id")) for d in move.deductions
    ]
    try:
        result = rules.settle_deposit(held(tenancy), deductions)
    except rules.SettlementError as exc:
        raise Invalid(str(exc)) from exc
    by_kind: dict[str, Decimal] = {}
    for d in result.deductions:
        by_kind[d.kind] = by_kind.get(d.kind, ZERO) + d.amount
    unit = tenancy.unit
    entry = ports.ledger().post_deposit_settlement(
        ports.SettlementPosting(
            tenancy_id=tenancy.id,
            property_id=unit.property_id,
            unit_id=unit.id,
            released=result.released,
            cost_deductions=by_kind.get("cost", ZERO) + by_kind.get("other", ZERO),
            arrears_deductions=by_kind.get("arrears", ZERO),
            recharge_deductions=by_kind.get("recharge", ZERO),
            refund=result.refund,
            shortfall=result.shortfall,
            refund_account_id=refund_account_id,
            currency=tenancy.currency,
            on=move.moved_out_on,
        )
    )
    for d in result.deductions:
        kind = "applied_to_arrears" if d.kind == "arrears" else "deduction"
        m.DepositEvent.objects.create(
            tenancy=tenancy, kind=kind, amount=d.amount, link_type=d.kind,
            entry_id=entry, occurred_on=move.moved_out_on, created_by=str(actor.actor_id),
        )  # fmt: skip
    if result.refund > 0:
        m.DepositEvent.objects.create(
            tenancy=tenancy, kind="refund", amount=result.refund, entry_id=entry,
            occurred_on=move.moved_out_on, created_by=str(actor.actor_id),
        )  # fmt: skip
        if refund_account_id is None:
            move.refund_obligation_id = ports.obligations().create_refund_obligation(
                tenancy.id, result.refund, move.moved_out_on, tenancy.currency
            )
    if result.shortfall > 0:
        m.DepositEvent.objects.create(
            tenancy=tenancy, kind="shortfall_receivable", amount=result.shortfall, entry_id=entry,
            occurred_on=move.moved_out_on, created_by=str(actor.actor_id),
        )  # fmt: skip
    applied = by_kind.get("arrears", ZERO)
    if applied > 0:
        _apply_to_rent(actor, tenancy, entry, applied, today)
    move.status = "settled"
    move.save()
    tenancy.status = "closed"
    tenancy.moved_out_on = move.moved_out_on
    tenancy.save()
    audit(
        actor,
        "moveout.settle",
        "move_out",
        move.id,
        None,
        {"refund": str(result.refund), "shortfall": str(result.shortfall)},
    )
    return result


def _apply_to_rent(
    actor: AuditActor, tenancy: m.Tenancy, entry: uuid.UUID, amount: Decimal, today: dt.date
) -> None:
    """Applying the deposit to unpaid rent is the receipt (R2): allocate oldest first."""
    from pfm.properties.domain import allocation

    items = [
        allocation.OpenItem(str(d.id), "rent", d.period, d.due_date, d.outstanding)
        for d in rent.dues(tenancy, today)
        if d.status != "waived"
    ]
    for a in allocation.allocate_payment(amount, items).applied:
        m.PaymentAllocation.objects.create(
            tenancy=tenancy, entry_id=entry, item_type="rent_due", item_id=uuid.UUID(a.item_id),
            amount=a.amount, matched_by="owner", created_by=str(actor.actor_id),
        )  # fmt: skip
