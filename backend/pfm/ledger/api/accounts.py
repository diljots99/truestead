"""Ledger accounts API (contracts/openapi.yaml /ledger-accounts*, T035)."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.db import transaction
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.audit.application.services import record_audit
from pfm.common.idempotency import idempotent
from pfm.common.problems import Conflict, NotVisible
from pfm.ledger.api.common import (
    CreatedCursorPagination,
    IsHouseholdMember,
    audit_actor,
    money,
    request_actor,
    require_owner,
)
from pfm.ledger.api.entries import MoneyIn, context, view
from pfm.ledger.application import journal, opening, queries
from pfm.ledger.application.visibility import can_see, get_visibility
from pfm.ledger.infrastructure.models import LedgerAccount


class LedgerAccountSerializer(serializers.ModelSerializer):  # type: ignore[type-arg]
    parent_id = serializers.UUIDField(allow_null=True, required=False)

    class Meta:
        model = LedgerAccount
        fields = ["id", "code", "name", "type", "parent_id", "currency", "state", "is_system"]
        read_only_fields = ["id", "state", "is_system"]


class LedgerAccountCreateSerializer(serializers.Serializer):  # type: ignore[type-arg]
    code = serializers.CharField(max_length=64)
    name = serializers.CharField(max_length=200)
    type = serializers.ChoiceField(choices=LedgerAccount.Type.choices)
    parent_id = serializers.UUIDField(allow_null=True, required=False)
    currency = serializers.RegexField(r"^[A-Z]{3}$")


class LedgerAccountUpdateSerializer(serializers.Serializer):  # type: ignore[type-arg]
    name = serializers.CharField(max_length=200, required=False)
    parent_id = serializers.UUIDField(allow_null=True, required=False)
    state = serializers.ChoiceField(choices=LedgerAccount.State.choices, required=False)


def snapshot(account: LedgerAccount) -> dict[str, Any]:
    return {
        "code": account.code,
        "name": account.name,
        "type": account.type,
        "parent_id": str(account.parent_id) if account.parent_id else None,
        "state": account.state,
    }


def visible_account(request: Request, account_id: uuid.UUID) -> LedgerAccount:
    account: LedgerAccount | None = LedgerAccount.objects.filter(id=account_id).first()
    if account is None or not can_see(request_actor(request), account.id):
        raise NotVisible("No such account.")
    return account


def check_parent(parent_id: uuid.UUID | None, type_: str) -> None:
    if parent_id is None:
        return
    parent = LedgerAccount.objects.filter(id=parent_id).first()
    if parent is None or parent.type != type_:
        raise Conflict("A parent account must exist and have the same type.")


class LedgerAccountListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        qs = LedgerAccount.objects.all()
        visible = get_visibility().visible_ids(request_actor(request))
        if visible is not None:
            qs = qs.filter(id__in=visible)
        for field in ("type", "state"):
            if request.query_params.get(field):
                qs = qs.filter(**{field: request.query_params[field]})
        paginator = CreatedCursorPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(LedgerAccountSerializer(page, many=True).data)

    @idempotent
    @transaction.atomic
    def post(self, request: Request) -> Response:
        require_owner(request)
        data = LedgerAccountCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        if LedgerAccount.objects.filter(code=values["code"]).exists():
            raise Conflict(f"An account with code {values['code']} already exists.")
        check_parent(values.get("parent_id"), values["type"])
        account = LedgerAccount.objects.create(**values)
        record_audit(
            audit_actor(request), "create", "ledger_account", account.id, after=snapshot(account)
        )
        return Response(LedgerAccountSerializer(account).data, status=status.HTTP_201_CREATED)


class LedgerAccountDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        return Response(LedgerAccountSerializer(visible_account(request, account_id)).data)

    @transaction.atomic
    def patch(self, request: Request, account_id: uuid.UUID) -> Response:
        require_owner(request)
        account = visible_account(request, account_id)
        data = LedgerAccountUpdateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        before = snapshot(account)
        values = data.validated_data
        if "parent_id" in values:
            if values["parent_id"] == account.id:
                raise Conflict("An account cannot be its own parent.")
            check_parent(values["parent_id"], account.type)
        for field, value in values.items():
            setattr(account, field, value)
        account.save()
        action = {"closed": "close", "active": "reopen"}.get(values.get("state", ""), "update")
        if before["state"] == account.state and action != "update":
            action = "update"
        record_audit(
            audit_actor(request),
            action,
            "ledger_account",
            account.id,
            before=before,
            after=snapshot(account),
        )
        return Response(LedgerAccountSerializer(account).data)


class OpeningBalanceIn(serializers.Serializer):  # type: ignore[type-arg]
    as_of = serializers.DateField()
    amount = MoneyIn()


class OpeningBalanceView(APIView):
    """Set the balance an account already has when tracking starts (FR-023)."""

    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        body = OpeningBalanceIn(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        actor = request_actor(request)
        entry = opening.set_opening_balance(
            account_id,
            data["as_of"],
            journal.parse_money(data["amount"]["amount"], data["amount"]["currency"]),
            actor,
            context(request),
        )
        return Response(view(entry, actor), status=status.HTTP_201_CREATED)


class AccountBalanceView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        account = visible_account(request, account_id)
        raw = request.query_params.get("as_of")
        try:
            as_of = dt.date.fromisoformat(raw) if raw else None
        except ValueError as exc:
            raise serializers.ValidationError({"as_of": "Use a date like 2026-11-30."}) from exc
        if as_of is None:
            raise serializers.ValidationError({"as_of": "This query parameter is required."})
        balance = queries.account_balance(account, as_of)
        entries = queries.entries_for_account(account.id, as_of)[:50]
        return Response(
            {
                "account_id": str(account.id),
                "as_of": as_of.isoformat(),
                "balance": money(balance.amount, balance.currency),
                "nature": queries.nature(account, balance),
                "entries": {
                    "next": None,
                    "results": [
                        {
                            "id": str(e.id),
                            "date": e.entry_date.isoformat(),
                            "description": e.description,
                            "kind": e.kind,
                            "state": e.state,
                        }
                        for e in entries
                    ],
                },
            }
        )
