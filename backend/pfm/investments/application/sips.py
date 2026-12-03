"""SIP plans: detect from instalments, confirm, pause, end; obligations through a port (FR-027)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import NotVisible
from pfm.investments.application import ports
from pfm.investments.application.errors import InvalidHolding
from pfm.investments.domain import sip as rules
from pfm.investments.infrastructure.models import Holding, InvestmentTransaction, SipPlan


def get_plan(plan_id: uuid.UUID) -> SipPlan:
    plan: SipPlan | None = SipPlan.objects.filter(id=plan_id).first()
    if plan is None:
        raise NotVisible("No such SIP.")
    return plan


def instalments_of(holding: Holding) -> list[tuple[dt.date, Decimal]]:
    rows = InvestmentTransaction.objects.filter(holding=holding, type="sip_instalment")
    undone = set(
        InvestmentTransaction.objects.filter(type="reversal").values_list("reverses_id", flat=True)
    )
    return [(r.trade_date, r.net_amount or Decimal(0)) for r in rows if r.id not in undone]


def detect(audit: AuditActor, holding: Holding) -> SipPlan | None:
    """Propose a plan from the instalments seen; it waits for the owner's confirmation."""
    found = rules.detect(instalments_of(holding))
    if found is None or SipPlan.objects.filter(holding=holding).exclude(status="ended").exists():
        return None
    plan = SipPlan.objects.create(
        holding=holding,
        amount=found.amount,
        day_of_month=found.day_of_month,
        start_date=found.start_date,
        status="detected",
        origin="detected",
        created_by=audit.actor_id,
    )
    record_audit(
        audit, "sip_detected", "investment_sip", plan.id, after={"amount": f"{found.amount:f}"}
    )
    return plan  # type: ignore[no-any-return]


def create(
    audit: AuditActor,
    holding: Holding,
    amount: Decimal,
    day_of_month: int,
    start_date: dt.date,
    paying_account_id: uuid.UUID | None = None,
) -> SipPlan:
    if amount <= 0 or not 1 <= day_of_month <= 31:
        raise InvalidHolding("A SIP needs an amount above zero and a day from 1 to 31.")
    plan = SipPlan.objects.create(
        holding=holding,
        amount=amount,
        day_of_month=day_of_month,
        start_date=start_date,
        paying_account_id=paying_account_id,
        status="active",
        origin="owner",
        created_by=audit.actor_id,
    )
    _sync(plan)
    record_audit(audit, "sip_create", "investment_sip", plan.id, after={"amount": f"{amount:f}"})
    return plan  # type: ignore[no-any-return]


def _sync(plan: SipPlan) -> None:
    obligation = ports.obligations().sync_sip(
        ports.SipObligation(plan.id, plan.holding.display_name, plan.amount, plan.day_of_month)
    )
    if obligation is not None and plan.obligation_id != obligation:
        plan.obligation_id = obligation
        plan.save(update_fields=["obligation_id"])


def set_status(audit: AuditActor, plan: SipPlan, new: str, on: dt.date | None = None) -> SipPlan:
    try:
        plan.status = rules.transition(plan.status, new)
    except rules.SipStateError as exc:
        raise InvalidHolding(str(exc)) from exc
    if new == "ended":
        plan.end_date = on
    plan.save(update_fields=["status", "end_date"])
    if new == "active":
        _sync(plan)
    record_audit(audit, f"sip_{new}", "investment_sip", plan.id)
    return plan


def plan_json(plan: SipPlan, today: dt.date) -> dict[str, Any]:
    paid = [d for d, _ in instalments_of(plan.holding) if d >= plan.start_date]
    end = min(plan.end_date or today, today)
    made, missed = (
        rules.made_and_missed(plan.start_date, end, paid) if end >= plan.start_date else ([], [])
    )
    return {
        "id": str(plan.id),
        "holding_id": str(plan.holding_id),
        "holding_name": plan.holding.display_name,
        "amount": f"{plan.amount:f}",
        "day_of_month": plan.day_of_month,
        "status": plan.status,
        "origin": plan.origin,
        "start_date": plan.start_date.isoformat(),
        "end_date": plan.end_date.isoformat() if plan.end_date else None,
        "instalments_made": len(made),
        "months_missed": [f"{y}-{m:02d}" for y, m in missed[-6:]],
        "status_source": "obligation" if plan.obligation_id else "computed",
        "note": None if plan.obligation_id else getattr(ports.obligations(), "note", None),
    }
