"""Turn request-shaped dictionaries into service data, with plain-language errors.

The API, the assistant's pending changes and importers all arrive here, so one set of rules
validates every path (FR-004d: the assistant uses the same validation as the UI).
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from pfm.common.problems import Problem
from pfm.obligations.application.dto import ObligationData, TermsData


def _fail(field: str, message: str) -> Problem:
    return Problem(message, code="validation_error", errors={field: [message]})


def decimal_of(value: Any, field: str) -> Decimal | None:
    if value is None:
        return None
    try:
        out = Decimal(str(value))
    except InvalidOperation as exc:
        raise _fail(field, "Enter a number.") from exc
    if not out.is_finite():
        raise _fail(field, "Enter a number.")
    return out


def money_of(value: Any, field: str) -> tuple[Decimal | None, str]:
    if value is None:
        return None, "INR"
    if not isinstance(value, dict) or "amount" not in value:
        raise _fail(field, "Send an amount and a currency.")
    return decimal_of(value["amount"], field), str(value.get("currency") or "INR")


def date_of(value: Any, field: str) -> dt.date | None:
    if value is None or isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError as exc:
        raise _fail(field, "Enter a date like 2026-12-31.") from exc


def uuid_of(value: Any, field: str) -> uuid.UUID | None:
    if value is None or isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except ValueError as exc:
        raise _fail(field, "That id is not valid.") from exc


def terms_from(d: dict[str, Any]) -> TermsData:
    amount, currency = money_of(d.get("amount"), "terms.amount")
    estimate, _ = money_of(d.get("estimate"), "terms.estimate")
    anchor = date_of(d.get("anchor_date"), "terms.anchor_date")
    person = uuid_of(d.get("responsible_person_id"), "terms.responsible_person_id")
    if anchor is None or person is None or not d.get("schedule_kind"):
        raise _fail("terms", "Say when it is due and who is responsible.")
    return TermsData(
        effective_from=date_of(d.get("effective_from"), "terms.effective_from") or anchor,
        schedule_kind=str(d["schedule_kind"]),
        anchor_date=anchor,
        responsible_person_id=person,
        payment_method=str(d.get("payment_method") or "manual"),
        amount=amount,
        estimate=estimate,
        currency=currency,
        interval_n=d.get("interval_n"),
        paying_account_id=uuid_of(d.get("paying_account_id"), "terms.paying_account_id"),
        reminder_offsets=d.get("reminder_offsets"),
        amount_is_fixed=bool(d.get("amount_is_fixed", False)),
    )


def obligation_from(d: dict[str, Any]) -> ObligationData:
    if not d.get("kind") or not d.get("payee_label") or not isinstance(d.get("terms"), dict):
        raise _fail("payee_label", "Say what it is, who it is paid to and when it is due.")
    linked = d.get("linked") or {}
    return ObligationData(
        kind=str(d["kind"]),
        payee_label=str(d["payee_label"]),
        terms=terms_from(d["terms"]),
        payee_counterparty=d.get("payee_counterparty"),
        category_id=uuid_of(d.get("category_id"), "category_id"),
        linked_type=linked.get("type"),
        linked_id=uuid_of(linked.get("id"), "linked.id"),
        property_label=d.get("property_label"),
        notify_owner_when_overdue=bool(d.get("notify_owner_when_overdue", True)),
        watched_sender=d.get("watched_sender"),
        consumer_number=d.get("consumer_number"),
        confirm_duplicate=bool(d.get("confirm_duplicate", False)),
    )
