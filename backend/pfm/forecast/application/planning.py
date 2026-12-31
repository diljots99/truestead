"""Owner-entered plans: minimum balances, planned items, income proposals, outlier decisions.

Every change is audited with before and after (Principle X). Plans are never shown as facts.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any, cast

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.forecast.application import ports as ports_mod
from pfm.forecast.application.errors import Invalid, LimitReached
from pfm.forecast.domain import calendar
from pfm.forecast.domain.model import AccountState
from pfm.forecast.infrastructure import models

MAX_PLANNED = 200
MAX_SCENARIO_CHANGES = 50
RECURRENCES = ("one_off", "weekly", "monthly", "quarterly", "yearly")
CLASSES = ("committed", "investing", "everyday", "other")


def _account(account_id: Any, today: dt.date) -> AccountState:
    wanted = str(account_id)
    for account in ports_mod.get().accounts.accounts(None, today):
        if account.id == wanted:
            return account
    raise Invalid("That account is not a liquid account you can plan for.")


def _decimal(name: str, raw: Any, *, positive: bool = True) -> Decimal:
    try:
        value = Decimal(str(raw))
    except ArithmeticError:
        raise Invalid(f"{name} must be a number.") from None
    if not value.is_finite() or (value <= 0 if positive else value < 0):
        raise Invalid(f"{name} must be {'more than' if positive else 'at least'} zero.")
    return value


# ---------------------------------------------------------------- minimum balances


def minimum_json(row: models.AccountMinimum) -> dict[str, Any]:
    return {
        "account_id": str(row.account_id),
        "effective_from": row.effective_from.isoformat(),
        "minimum": format(row.minimum, "f"),
    }


def list_minimums() -> list[models.AccountMinimum]:
    return list(models.AccountMinimum.objects.order_by("account_id", "effective_from"))


def set_minimum(
    account_id: uuid.UUID, minimum: Any, effective_from: dt.date, audit: AuditActor
) -> models.AccountMinimum:
    today = get_clock().now().date()
    _account(account_id, today)
    value = _decimal("minimum", minimum, positive=False)
    with transaction.atomic():
        row: models.AccountMinimum
        row, created = models.AccountMinimum.objects.get_or_create(
            account_id=account_id,
            effective_from=effective_from,
            defaults={"minimum": value, "created_by": audit.actor_id},
        )
        before = None if created else minimum_json(row)
        row.minimum = value
        row.save()
        record_audit(
            audit,
            "forecast.minimum.set",
            "forecast_account_minimum",
            row.id,
            before,
            minimum_json(row),
        )
    return cast("models.AccountMinimum", row)


# ---------------------------------------------------------------- planned items


def planned_json(row: models.PlannedItem) -> dict[str, Any]:
    def money(v: Decimal | None) -> str | None:
        return None if v is None else format(v, "f")

    return {
        "id": str(row.id),
        "scenario_id": str(row.scenario_id) if row.scenario_id else None,
        "name": row.name,
        "direction": row.direction,
        "account_id": str(row.account_id),
        "amount": money(row.amount),
        "low_amount": money(row.low_amount),
        "high_amount": money(row.high_amount),
        "currency": row.currency,
        "source_kind": row.source_kind,
        "commitment_class": row.commitment_class,
        "expense_amount": money(row.expense_amount),
        "recurrence": row.recurrence,
        "first_date": row.first_date.isoformat(),
        "end_date": row.end_date.isoformat() if row.end_date else None,
        "state": row.state,
    }


def _validate_planned(data: dict[str, Any], today: dt.date) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if data.get("direction") not in ("in", "out"):
        raise Invalid("direction must be in or out.")
    out["direction"] = data["direction"]
    if not str(data.get("name", "")).strip():
        raise Invalid("name is required.")
    out["name"] = str(data["name"]).strip()
    account = _account(data.get("account_id"), today)
    out["account_id"] = uuid.UUID(account.id)
    out["currency"] = account.currency
    out["amount"] = _decimal("amount", data.get("amount"))
    for key in ("low_amount", "high_amount"):
        if data.get(key) is not None:
            out[key] = _decimal(key, data[key])
    low, high = out.get("low_amount"), out.get("high_amount")
    if (low is not None and low > out["amount"]) or (high is not None and high < out["amount"]):
        raise Invalid("The low amount cannot exceed the amount, nor the high amount fall below it.")
    first = data.get("first_date")
    if not isinstance(first, dt.date) or not (
        calendar.add_months(today, -1) <= first <= calendar.add_months(today, 12)
    ):
        raise Invalid("first_date must be within one month back and twelve months ahead.")
    out["first_date"] = first
    out["end_date"] = data.get("end_date")
    recurrence = data.get("recurrence", "one_off")
    if recurrence not in RECURRENCES:
        raise Invalid("recurrence is not one of the allowed values.")
    out["recurrence"] = recurrence
    kind = data.get("source_kind", "owner_planned")
    if kind not in ("owner_planned", "owner_rent"):
        raise Invalid("source_kind must be owner_planned or owner_rent.")
    out["source_kind"] = kind
    cls = data.get("commitment_class", "other")
    if cls not in CLASSES:
        raise Invalid("commitment_class is not one of the allowed values.")
    out["commitment_class"] = cls
    expense = data.get("expense_amount")
    out["expense_amount"] = (
        _decimal("expense_amount", expense, positive=False)
        if expense is not None
        else (out["amount"] if out["direction"] == "out" and cls != "investing" else Decimal(0))
    )
    return out


def create_planned(
    data: dict[str, Any], audit: AuditActor, scenario: models.Scenario | None = None
) -> models.PlannedItem:
    today = get_clock().now().date()
    values = _validate_planned(data, today)
    if scenario is None:
        if (
            models.PlannedItem.objects.filter(scenario__isnull=True, state="active").count()
            >= MAX_PLANNED
        ):
            raise LimitReached("You can keep up to 200 active planned items.")
    else:
        if scenario_changes(scenario) >= MAX_SCENARIO_CHANGES:
            raise LimitReached("A scenario can hold up to 50 changes.")
        values["source_kind"] = "owner_planned"
    with transaction.atomic():
        row: models.PlannedItem = models.PlannedItem.objects.create(
            scenario=scenario, created_by=audit.actor_id, **values
        )
        record_audit(
            audit,
            "forecast.planned_item.created",
            "forecast_planned_item",
            row.id,
            None,
            planned_json(row),
        )
    return row


def update_planned(
    row: models.PlannedItem, data: dict[str, Any], audit: AuditActor
) -> models.PlannedItem:
    today = get_clock().now().date()
    before = planned_json(row)
    merged = {**before, **{k: v for k, v in data.items() if k != "id"}}
    merged["first_date"] = data.get("first_date", row.first_date)
    merged["end_date"] = data.get("end_date", row.end_date)
    state = data.get("state", row.state)
    if state not in ("active", "ended"):
        raise Invalid("state must be active or ended.")
    values = _validate_planned(merged, today if "first_date" in data else row.first_date)
    with transaction.atomic():
        for key, value in values.items():
            setattr(row, key, value)
        row.state = state
        row.save()
        record_audit(
            audit,
            "forecast.planned_item.changed",
            "forecast_planned_item",
            row.id,
            before,
            planned_json(row),
        )
    return row


def scenario_changes(scenario: models.Scenario) -> int:
    return scenario.planned_items.filter(state="active").count() + scenario.overrides.count()


# ---------------------------------------------------------------- income proposals


def proposal_json(row: models.IncomeProposal) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "account_id": str(row.account_id),
        "kind": row.kind,
        "proposed_amount": format(row.proposed_amount, "f"),
        "range_low": format(row.range_low, "f"),
        "range_high": format(row.range_high, "f"),
        "day_of_month": row.day_of_month,
        "state": row.state,
        "recurring_item_id": str(row.recurring_item_id) if row.recurring_item_id else None,
    }


def sync_proposals() -> list[models.IncomeProposal]:
    """Turn income candidates (at least 3 credits) into proposals. Dismissed ones stay dismissed."""
    for candidate in ports_mod.get().candidates.income_candidates():
        if len(candidate.sample_entry_ids) < 3:
            continue
        existing = models.IncomeProposal.objects.filter(source_candidate_ref=candidate.ref).first()
        if existing is not None:
            continue
        models.IncomeProposal.objects.create(
            account_id=uuid.UUID(candidate.account_id),
            kind=candidate.kind,
            proposed_amount=candidate.amount,
            range_low=candidate.range_low,
            range_high=candidate.range_high,
            day_of_month=candidate.day_of_month,
            sample_entry_ids=list(candidate.sample_entry_ids),
            source_candidate_ref=candidate.ref,
        )
    return list(models.IncomeProposal.objects.filter(state="proposed").order_by("created_at"))


def _proposal(proposal_id: uuid.UUID) -> models.IncomeProposal:
    row: models.IncomeProposal | None = models.IncomeProposal.objects.filter(id=proposal_id).first()
    if row is None:
        from pfm.common.problems import NotVisible

        raise NotVisible("No such proposal.")
    return row


def confirm_proposal(
    proposal_id: uuid.UUID, audit: AuditActor, changes: dict[str, Any] | None = None
) -> models.IncomeProposal:
    """Confirm (optionally with the owner's own amount, day or role) and create the recurring item."""  # noqa: E501
    row = _proposal(proposal_id)
    if row.state == "confirmed":
        return row  # idempotent
    if row.state != "proposed":
        raise Invalid("This proposal was dismissed.")
    before = proposal_json(row)
    changes = changes or {}
    if "amount" in changes:
        row.proposed_amount = _decimal("amount", changes["amount"])
    if "day_of_month" in changes:
        day = changes["day_of_month"]
        if isinstance(day, bool) or not isinstance(day, int) or not 1 <= day <= 31:
            raise Invalid("day_of_month must be a whole number from 1 to 31.")
        row.day_of_month = day
    if "role" in changes:
        if changes["role"] not in ("salary", "other_recurring"):
            raise Invalid("role must be salary or other_recurring.")
        row.kind = changes["role"]
    with transaction.atomic():
        item_id = ports_mod.get().ledger_write.create_recurring_income(
            "Salary" if row.kind == "salary" else "Recurring income",
            str(row.account_id),
            row.proposed_amount,
            row.day_of_month,
            get_clock().now().date(),
        )
        row.state = "confirmed"
        row.recurring_item_id = uuid.UUID(item_id)
        row.decided_at = get_clock().now()
        row.decided_by = audit.actor_id
        row.save()
        models.IncomeStream.objects.create(
            recurring_item_id=row.recurring_item_id, role=row.kind, created_by=audit.actor_id
        )
        record_audit(
            audit,
            "forecast.income_proposal.confirmed",
            "forecast_income_proposal",
            row.id,
            before,
            proposal_json(row),
        )
    return row


def dismiss_proposal(proposal_id: uuid.UUID, audit: AuditActor) -> models.IncomeProposal:
    row = _proposal(proposal_id)
    if row.state == "dismissed":
        return row
    if row.state == "confirmed":
        raise Invalid("This proposal was already confirmed.")
    before = proposal_json(row)
    row.state = "dismissed"
    row.decided_at = get_clock().now()
    row.decided_by = audit.actor_id
    row.save()
    record_audit(
        audit,
        "forecast.income_proposal.dismissed",
        "forecast_income_proposal",
        row.id,
        before,
        proposal_json(row),
    )
    return row


# ---------------------------------------------------------------- outliers


def decide_outlier(entry_id: uuid.UUID, include: bool, audit: AuditActor) -> models.OutlierDecision:
    row: models.OutlierDecision
    row, created = models.OutlierDecision.objects.get_or_create(
        entry_id=entry_id, defaults={"include": include, "decided_by": audit.actor_id}
    )
    before = None if created else {"entry_id": str(entry_id), "include": row.include}
    row.include = include
    row.decided_by = audit.actor_id
    row.decided_at = get_clock().now()
    row.save()
    record_audit(
        audit,
        "forecast.outlier.decided",
        "forecast_outlier_decision",
        row.id,
        before,
        {"entry_id": str(entry_id), "include": include},
    )
    return cast("models.OutlierDecision", row)
