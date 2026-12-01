"""Recurring items and expected entries API (T077). Owner only: they describe the household plan."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.clock import household_today
from pfm.common.idempotency import idempotent
from pfm.common.money import Money
from pfm.identity.application.membership import current_tenant
from pfm.ledger.api.common import IsHouseholdMember, audit_actor, request_actor
from pfm.ledger.api.entries import MoneyIn
from pfm.ledger.application import entries, journal, recurring
from pfm.ledger.infrastructure.models import ExpectedEntry, RecurringItem

FREQUENCIES = [c for c, _ in RecurringItem.Frequency.choices]


class RecurringIn(serializers.Serializer):  # type: ignore[type-arg]
    name = serializers.CharField(max_length=200)
    kind = serializers.ChoiceField(choices=[c for c, _ in RecurringItem.Kind.choices])
    amount = MoneyIn(required=False, allow_null=True)
    currency = serializers.RegexField(r"^[A-Z]{3}$", default="INR")
    from_account_id = serializers.UUIDField(required=False, allow_null=True)
    to_account_id = serializers.UUIDField(required=False, allow_null=True)
    category_id = serializers.UUIDField(required=False, allow_null=True)
    frequency = serializers.ChoiceField(choices=FREQUENCIES)
    interval_n = serializers.IntegerField(required=False, allow_null=True)
    anchor_day = serializers.IntegerField(required=False, allow_null=True)
    start_date = serializers.DateField()
    end_date = serializers.DateField(required=False, allow_null=True)
    occurrence_limit = serializers.IntegerField(required=False, allow_null=True)


class RecurringPatch(serializers.Serializer):  # type: ignore[type-arg]
    name = serializers.CharField(max_length=200, required=False)
    amount = MoneyIn(required=False, allow_null=True)
    from_account_id = serializers.UUIDField(required=False, allow_null=True)
    to_account_id = serializers.UUIDField(required=False, allow_null=True)
    category_id = serializers.UUIDField(required=False, allow_null=True)
    frequency = serializers.ChoiceField(choices=FREQUENCIES, required=False)
    interval_n = serializers.IntegerField(required=False, allow_null=True)
    anchor_day = serializers.IntegerField(required=False, allow_null=True)
    end_date = serializers.DateField(required=False, allow_null=True)
    occurrence_limit = serializers.IntegerField(required=False, allow_null=True)
    state = serializers.ChoiceField(choices=["ended"], required=False)


def _money(amount: Any, currency: str) -> dict[str, str] | None:
    if amount is None:
        return None
    return {"amount": Money(amount, currency).as_string(), "currency": currency}


def item_view(item: RecurringItem) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "name": item.name,
        "kind": item.kind,
        "amount": _money(item.amount, item.currency),
        "currency": item.currency,
        "from_account_id": str(item.from_account_id) if item.from_account_id else None,
        "to_account_id": str(item.to_account_id) if item.to_account_id else None,
        "category_id": str(item.category_id) if item.category_id else None,
        "frequency": item.frequency,
        "interval_n": item.interval_n,
        "anchor_day": item.anchor_day,
        "start_date": item.start_date.isoformat(),
        "end_date": item.end_date.isoformat() if item.end_date else None,
        "occurrence_limit": item.occurrence_limit,
        "state": item.state,
    }


def expected_view(expected: ExpectedEntry, today: dt.date) -> dict[str, Any]:
    currency = expected.recurring_item.currency
    return {
        "id": str(expected.id),
        "recurring_item_id": str(expected.recurring_item_id),
        "name": expected.recurring_item.name,
        "occurrence_date": expected.occurrence_date.isoformat(),
        "expected_amount": _money(expected.expected_amount, currency),
        "state": recurring.display_state(expected, today),
        "fulfilled_entry_id": str(expected.fulfilled_entry_id)
        if expected.fulfilled_entry_id
        else None,
        "difference": _money(expected.difference, currency),
        "label": "expected",
    }


def request_from(data: dict[str, Any]) -> recurring.RecurringRequest:
    amount = data.get("amount")
    return recurring.RecurringRequest(
        name=data["name"],
        kind=data["kind"],
        currency=data["currency"],
        frequency=data["frequency"],
        start_date=data["start_date"],
        amount=journal.parse_money(amount["amount"], amount["currency"]) if amount else None,
        from_account_id=data.get("from_account_id"),
        to_account_id=data.get("to_account_id"),
        category_id=data.get("category_id"),
        interval_n=data.get("interval_n"),
        anchor_day=data.get("anchor_day"),
        end_date=data.get("end_date"),
        occurrence_limit=data.get("occurrence_limit"),
    )


def _today() -> dt.date:
    return household_today(current_tenant().time_zone)


class RecurringListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        return Response([item_view(i) for i in recurring.list_items(request_actor(request))])

    @idempotent
    def post(self, request: Request) -> Response:
        body = RecurringIn(data=request.data)
        body.is_valid(raise_exception=True)
        item = recurring.create(
            request_from(body.validated_data), request_actor(request), audit_actor(request)
        )
        return Response(item_view(item), status=status.HTTP_201_CREATED)


class RecurringDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def patch(self, request: Request, item_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        body = RecurringPatch(data=request.data)
        body.is_valid(raise_exception=True)
        data = dict(body.validated_data)
        item = recurring.get_item(actor, item_id)
        if data.pop("state", None) == "ended":
            item = recurring.end(item, actor, audit_actor(request))
        if data:
            if "amount" in data:
                amount = data["amount"]
                data["amount"] = (
                    journal.parse_money(amount["amount"], amount["currency"]) if amount else None
                )
            item = recurring.change(item, data, actor, audit_actor(request))
        return Response(item_view(item))


class ExpectedListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        params = request.query_params
        state = params.get("state") or None
        if state and state not in {"upcoming", "overdue", "fulfilled", "skipped"}:
            raise serializers.ValidationError(
                {"state": "Use upcoming, overdue, fulfilled or skipped."}
            )
        rows = recurring.list_expected(
            request_actor(request),
            state=state,
            date_from=_parse(params.get("from"), "from"),
            date_to=_parse(params.get("to"), "to"),
        )
        today = _today()
        return Response([expected_view(r, today) for r in rows])


def _parse(raw: str | None, name: str) -> dt.date | None:
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError as exc:
        raise serializers.ValidationError({name: "Use a date like 2026-11-30."}) from exc


class ConfirmIn(serializers.Serializer):  # type: ignore[type-arg]
    entry_id = serializers.UUIDField()


class ExpectedConfirmView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, expected_id: uuid.UUID) -> Response:
        body = ConfirmIn(data=request.data)
        body.is_valid(raise_exception=True)
        actor = request_actor(request)
        entry = entries.get_entry(actor, body.validated_data["entry_id"])
        expected = recurring.confirm(expected_id, entry, actor, audit_actor(request))
        return Response(expected_view(expected, _today()))


class ExpectedSkipView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, expected_id: uuid.UUID) -> Response:
        expected = recurring.skip(expected_id, request_actor(request), audit_actor(request))
        return Response(expected_view(expected, _today()))
