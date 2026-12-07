"""Prepayment plans: saved from an analysis, edited by the owner, progress derived on read
(research R11, FR-010b). Progress is never stored: it follows the prepayments recorded in F05."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common import events
from pfm.common.tenancy import current_tenant_id
from pfm.identity.application.membership import Actor
from pfm.optimizer.application import analyses, present
from pfm.optimizer.application import audit as ae
from pfm.optimizer.application import ports as ports_mod
from pfm.optimizer.application import requests as rq
from pfm.optimizer.application import snapshot as snapshot_mod
from pfm.optimizer.application.errors import Closed, Invalid, NotFound
from pfm.optimizer.application.events import PrepaymentPlanClosed, PrepaymentPlanCreated
from pfm.optimizer.domain.model import DISCLAIMER, NOT_APPLICABLE, OPTIONS, ZERO, q2
from pfm.optimizer.infrastructure.models import PrepaymentPlan, PrepaymentPlanItem

PAGE = 50
STATUSES = ("active", "completed", "abandoned")


def _clock_now() -> dt.datetime:
    from pfm.common.clock import get_clock

    return get_clock().now()


def get_row(plan_id: uuid.UUID, actor: Actor) -> PrepaymentPlan:
    row: PrepaymentPlan | None = analyses.mine(
        PrepaymentPlan.objects.filter(id=plan_id), actor
    ).first()
    if row is None:
        raise NotFound("No such plan.")
    return row


def _progress(
    actor: Actor, plan: PrepaymentPlan, items: list[PrepaymentPlanItem]
) -> dict[uuid.UUID, tuple[str, Decimal]]:
    book = ports_mod.get().loan_book
    recorded: dict[uuid.UUID, Decimal] = {}
    for item in items:
        since = item.planned_month or plan.created_at.date()
        rows = book.prepayments(actor, str(item.loan_id), since) or []
        recorded[item.id] = sum((a for _, a in rows), start=ZERO)
    anything = any(v > 0 for v in recorded.values())
    out = {}
    for item in items:
        got = recorded[item.id]
        if got >= item.planned_amount:
            status = "done"
        elif got > 0:
            status = "partly_done"
        else:
            status = "different" if anything else "not_started"
        out[item.id] = (status, got)
    return out


def refresh_status(actor: Actor, audit_actor: AuditActor, plan: PrepaymentPlan) -> PrepaymentPlan:
    """active -> completed once every item is done (the one transition derived from F05)."""
    if plan.status != "active":
        return plan
    items = list(plan.items.order_by("sequence"))
    progress = _progress(actor, plan, items)
    if items and all(s == "done" for s, _ in progress.values()):
        _close(audit_actor, plan, "completed")
    return plan


def _close(audit_actor: AuditActor, plan: PrepaymentPlan, status: str) -> None:
    before = plan.status
    plan.status, plan.closed_at = status, _clock_now()
    plan.save()
    ae.audit(
        audit_actor,
        ae.PLAN_STATUS_CHANGED,
        "prepayment_plan",
        plan.id,
        {"status": before},
        {"status": status},
    )
    events.publish(PrepaymentPlanClosed(current_tenant_id(), plan.id, status))


def to_json(actor: Actor, plan: PrepaymentPlan) -> dict[str, Any]:
    items = list(plan.items.order_by("sequence"))
    progress = _progress(actor, plan, items)
    return present.doc(
        {
            "id": str(plan.id),
            "name": plan.name,
            "analysis_id": str(plan.analysis_id),
            "status": plan.status,
            "mode": plan.mode,
            "monthly_extra": None
            if plan.monthly_extra is None
            else format(q2(plan.monthly_extra), "f"),
            "remind": plan.remind,
            "note": plan.note,
            "created_at": plan.created_at.isoformat(),
            "disclaimer": DISCLAIMER,
            "items": [
                {
                    "id": str(i.id),
                    "sequence": i.sequence,
                    "loan_id": str(i.loan_id),
                    "loan_kind": i.loan_kind,
                    "planned_amount": format(q2(i.planned_amount), "f"),
                    "option": i.option,
                    "planned_month": None
                    if i.planned_month is None
                    else i.planned_month.isoformat(),
                    "progress": {
                        "status": progress[i.id][0],
                        "recorded_amount": format(q2(progress[i.id][1]), "f"),
                    },
                }
                for i in items
            ],
        }
    )


def _items(data: Any, kinds: dict[str, str]) -> list[dict[str, Any]]:
    if not isinstance(data, list) or not data:
        raise Invalid("A plan needs at least one item.")
    out = []
    for n, raw in enumerate(data, start=1):
        if not isinstance(raw, dict) or "loan_id" not in raw or "planned_amount" not in raw:
            raise Invalid("Each item needs a loan_id and a planned_amount.")
        loan_id = rq.uuid_str("loan_id", raw["loan_id"])
        if loan_id not in kinds:
            raise Invalid("A plan item must be one of the loans in the analysis.")
        amount = q2(rq.dec("planned_amount", raw["planned_amount"]))
        if amount <= 0:
            raise Invalid("A planned amount must be more than zero.")
        option = raw.get("option") or NOT_APPLICABLE
        if option not in OPTIONS:
            raise Invalid("option is reduce_tenure, reduce_emi or not_applicable.")
        month = raw.get("planned_month")
        planned = None
        if month:
            try:
                planned = dt.date.fromisoformat(str(month)).replace(day=1)
            except ValueError as exc:
                raise Invalid("planned_month must be a date like 2027-01-01.") from exc
        out.append(
            {
                "sequence": n,
                "loan_id": uuid.UUID(loan_id),
                "loan_kind": kinds[loan_id],
                "planned_amount": amount,
                "option": option,
                "planned_month": planned,
            }
        )
    return out


def _next_month_start() -> dt.date:
    today = snapshot_mod.today()
    index = today.year * 12 + today.month
    return dt.date(index // 12, index % 12 + 1, 1)


def _start_reminder(plan: PrepaymentPlan) -> None:
    assert plan.monthly_extra is not None  # callers only ask for a reminder with a monthly extra
    reminder = ports_mod.get().reminders.create(
        plan.id, plan.name, plan.monthly_extra, _next_month_start()
    )
    plan.items.update(reminder_id=reminder)


def _stop_reminder(plan: PrepaymentPlan) -> None:
    ids = {i for i in plan.items.values_list("reminder_id", flat=True) if i}
    for reminder in ids:
        ports_mod.get().reminders.cancel(reminder)
    plan.items.update(reminder_id=None)


@transaction.atomic
def create(actor: Actor, audit_actor: AuditActor, body: Any) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise Invalid("Send a JSON object.")
    unknown = sorted(
        set(body) - {"name", "analysis_id", "items", "monthly_extra", "remind", "note"}
    )
    if unknown:
        raise Invalid("Not a field of a plan: " + ", ".join(unknown) + ".")
    name = str(body.get("name") or "").strip()
    if not name or len(name) > 120:
        raise Invalid("Give the plan a name of up to 120 characters.")
    note = str(body.get("note") or "")
    if len(note) > 1000:
        raise Invalid("The note is at most 1000 characters.")
    analysis = analyses.get_row(
        uuid.UUID(rq.uuid_str("analysis_id", body.get("analysis_id"))), actor
    )
    kinds = {ln["loan_id"]: ln["kind"] for ln in analysis.snapshot["loans"]}
    items = _items(body.get("items"), kinds)
    extra = None
    if body.get("monthly_extra") is not None:
        extra = q2(rq.dec("monthly_extra", body["monthly_extra"]))
        if extra <= 0:
            raise Invalid("The monthly extra must be more than zero.")
    remind = bool(body.get("remind", True)) and extra is not None
    plan = PrepaymentPlan.objects.create(
        name=name,
        analysis=analysis,
        mode=analysis.mode,
        objective_ranking=list(analysis.request.get("objective_ranking", [])),
        monthly_extra=extra,
        remind=remind,
        note=note,
        created_by=audit_actor.actor_id,
    )
    for item in items:
        PrepaymentPlanItem.objects.create(plan=plan, created_by=audit_actor.actor_id, **item)
    if remind:
        _start_reminder(plan)
    ae.audit(
        audit_actor,
        ae.PLAN_CREATED,
        "prepayment_plan",
        plan.id,
        None,
        {"analysis_id": str(analysis.id), "items": len(items), "remind": remind},
    )
    events.publish(PrepaymentPlanCreated(current_tenant_id(), plan.id))
    return to_json(actor, plan)


@transaction.atomic
def update(actor: Actor, audit_actor: AuditActor, plan_id: uuid.UUID, body: Any) -> dict[str, Any]:
    plan = get_row(plan_id, actor)
    if plan.status != "active":
        raise Closed("A completed or abandoned plan can't change. Copy it into a new plan instead.")
    if not isinstance(body, dict):
        raise Invalid("Send a JSON object.")
    unknown = sorted(set(body) - {"name", "items", "remind", "note", "status"})
    if unknown:
        raise Invalid("Not a field of a plan update: " + ", ".join(unknown) + ".")
    if "name" in body:
        name = str(body["name"]).strip()
        if not name or len(name) > 120:
            raise Invalid("Give the plan a name of up to 120 characters.")
        plan.name = name
    if "note" in body:
        if len(str(body["note"])) > 1000:
            raise Invalid("The note is at most 1000 characters.")
        plan.note = str(body["note"])
    if "items" in body:
        kinds = {ln["loan_id"]: ln["kind"] for ln in plan.analysis.snapshot["loans"]}
        new = _items(body["items"], kinds)
        before = [
            {
                "loan_id": str(i.loan_id),
                "planned_amount": format(i.planned_amount, "f"),
                "option": i.option,
            }
            for i in plan.items.order_by("sequence")
        ]
        plan.items.all().delete()
        for item in new:
            PrepaymentPlanItem.objects.create(plan=plan, created_by=audit_actor.actor_id, **item)
        after = [
            {
                "loan_id": str(i["loan_id"]),
                "planned_amount": format(i["planned_amount"], "f"),
                "option": i["option"],
            }
            for i in new
        ]
        ae.audit(audit_actor, ae.PLAN_ITEM_EDITED, "prepayment_plan", plan.id, before, after)
        if plan.remind:
            _start_reminder(plan)
    if "remind" in body:
        if not isinstance(body["remind"], bool):
            raise Invalid("remind must be true or false.")
        want = body["remind"] and plan.monthly_extra is not None
        if want != plan.remind:
            plan.remind = want
            _stop_reminder(plan) if not want else _start_reminder(plan)
            ae.audit(
                audit_actor,
                ae.PLAN_REMINDERS_TOGGLED,
                "prepayment_plan",
                plan.id,
                {"remind": not want},
                {"remind": want},
            )
    plan.save()
    if body.get("status") is not None:
        if body["status"] != "abandoned":
            raise Invalid("The only status the owner can set is abandoned.")
        _stop_reminder(plan)
        _close(audit_actor, plan, "abandoned")
    return to_json(actor, plan)


def list_page(
    actor: Actor, audit_actor: AuditActor, cursor: str | None, status: str | None
) -> dict[str, Any]:
    if status is not None and status not in STATUSES:
        raise Invalid("status is active, completed or abandoned.")
    try:
        start = max(0, int(cursor or 0))
    except ValueError as exc:
        raise Invalid("cursor must be a whole number.") from exc
    for plan in analyses.mine(PrepaymentPlan.objects.filter(status="active"), actor):
        refresh_status(actor, audit_actor, plan)
    qs = analyses.mine(PrepaymentPlan.objects.all(), actor).order_by("-created_at", "-id")
    if status:
        qs = qs.filter(status=status)
    rows = list(qs[start : start + PAGE + 1])
    more = str(start + PAGE) if len(rows) > PAGE else None
    return {"results": [to_json(actor, r) for r in rows[:PAGE]], "next_cursor": more}


def detail(actor: Actor, audit_actor: AuditActor, plan_id: uuid.UUID) -> dict[str, Any]:
    return to_json(actor, refresh_status(actor, audit_actor, get_row(plan_id, actor)))
