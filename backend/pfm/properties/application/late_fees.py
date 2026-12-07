# mypy: disable-error-code="no-any-return"
"""Late-fee rule versions and the nightly fee lines (US3: T080). Fees are lines on the next bill,
never posted money; a rule only changes what is billed from its start date."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from django.db import transaction

from pfm.properties.application import bills, rent
from pfm.properties.application.audit import AuditActor, audit
from pfm.properties.application.errors import Conflict, Invalid
from pfm.properties.domain import late_fee as fee_rules
from pfm.properties.infrastructure import models as m

COVERS = {"rent", "utilities", "other"}


def history(tenancy: m.Tenancy) -> list[m.LateFeeRule]:
    return list(
        m.LateFeeRule.objects.filter(tenancy=tenancy).order_by("-applies_from", "-created_at")
    )


def current(tenancy: m.Tenancy, today: dt.date) -> m.LateFeeRule | None:
    rows = m.LateFeeRule.objects.filter(tenancy=tenancy, applies_from__lte=today)
    return rows.order_by("-applies_from", "-created_at").first()


def _domain(row: m.LateFeeRule) -> fee_rules.LateFeeRule:
    return fee_rules.LateFeeRule(
        tuple(row.covers),
        row.grace_days,
        row.basis,
        row.value,
        row.applies_from,
        row.cap,
        row.active,
    )


@transaction.atomic
def set_rule(
    actor: AuditActor,
    tenancy: m.Tenancy,
    covers: list[str],
    grace_days: int,
    basis: str,
    value: Decimal,
    applies_from: dt.date,
    cap: Decimal | None = None,
    active: bool = True,
) -> m.LateFeeRule:
    if tenancy.status == "closed":
        raise Conflict("A closed tenancy cannot change its late-fee rule.")
    if not covers or not set(covers) <= COVERS:
        raise Invalid("Choose what the fee covers: rent, utilities or other.")
    if basis not in fee_rules.BASES:
        raise Invalid("Choose a fee basis from the list.")
    if value <= 0 or grace_days < 0 or (cap is not None and cap <= 0):
        raise Invalid("The fee, its cap and the grace days must be above zero.")
    if m.LateFeeRule.objects.filter(tenancy=tenancy, applies_from=applies_from).exists():
        raise Conflict("A rule already starts on that date; choose another date.")
    row = m.LateFeeRule.objects.create(
        tenancy=tenancy, covers=covers, grace_days=grace_days, basis=basis, value=value, cap=cap,
        applies_from=applies_from, active=active, created_by=str(actor.actor_id),
    )  # fmt: skip
    audit(actor, "latefee.set", "late_fee_rule", row.id, None, {"basis": basis})
    return row


def _target_bill(actor: AuditActor, tenancy: m.Tenancy, today: dt.date) -> m.TenantBill:
    """The tenancy's draft bill, or a new draft for the first free month."""
    draft = m.TenantBill.objects.filter(tenancy=tenancy, status="draft").order_by("period").first()
    if draft is not None:
        return draft
    period = today.replace(day=1)
    while (
        m.TenantBill.objects.filter(tenancy=tenancy, period=period).exclude(status="void").exists()
    ):
        period = (period + dt.timedelta(days=32)).replace(day=1)
    return bills.draft_bill(actor, tenancy, period)


def apply_nightly(actor: AuditActor, tenancy: m.Tenancy, today: dt.date) -> int:
    """Add fee lines for overdue rent to the next bill. Idempotent per rent month."""
    row = current(tenancy, today)
    if row is None or not row.active or "rent" not in row.covers:
        return 0
    rule = _domain(row)
    have = set(
        m.TenantBillLine.objects.filter(bill__tenancy=tenancy, kind="late_fee")
        .exclude(bill__status="void")
        .values_list("source_id", flat=True)
    )
    due = [
        d
        for d in rent.dues(tenancy, today)
        if d.status in ("overdue", "partly_received")
        and d.id not in have
        and fee_rules.compute_late_fee(
            rule, fee_rules.OverdueItem("rent", d.period, d.due_date, d.outstanding), today
        )
    ]
    if not due:
        return 0
    return bills.add_late_fee_lines(actor, _target_bill(actor, tenancy, today), today, rule)
