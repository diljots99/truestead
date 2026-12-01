"""Entries API (T047): plain-language transactions, manual journals, drafts and posting."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.idempotency import idempotent
from pfm.common.problems import Problem, problem_response
from pfm.identity.application.membership import Actor
from pfm.ledger.api.common import IsHouseholdMember, audit_actor, request_actor
from pfm.ledger.application import entries, journal, transactions
from pfm.ledger.application.posting import PostingContext


def context(request: Request) -> PostingContext:
    return PostingContext(actor=audit_actor(request))


class DecimalText(serializers.CharField):
    """Money amounts must be JSON strings: a JSON number would pass through floating point."""

    default_error_messages = {"not_text": 'Send the amount as text, for example "450.00".'}

    def to_internal_value(self, data: Any) -> str:
        if not isinstance(data, str):
            self.fail("not_text")
        return str(super().to_internal_value(data))


class MoneyIn(serializers.Serializer):  # type: ignore[type-arg]
    amount = DecimalText()
    currency = serializers.RegexField(r"^[A-Z]{3}$", default="INR")


class TransactionIn(serializers.Serializer):  # type: ignore[type-arg]
    kind = serializers.ChoiceField(
        choices=["income", "expense", "transfer", "card_payment", "loan_payment", "split"]
    )
    date = serializers.DateField()
    description = serializers.CharField(max_length=500, allow_blank=True, default="")
    amount = MoneyIn()
    from_account_id = serializers.UUIDField(required=False, allow_null=True)
    to_account_id = serializers.UUIDField(required=False, allow_null=True)
    category_id = serializers.UUIDField(required=False, allow_null=True)
    post = serializers.BooleanField(default=True)


class LineIn(serializers.Serializer):  # type: ignore[type-arg]
    account_id = serializers.UUIDField()
    side = serializers.ChoiceField(choices=["D", "C"])
    amount = MoneyIn()
    category_id = serializers.UUIDField(required=False, allow_null=True)
    counterparty_person_id = serializers.UUIDField(required=False, allow_null=True)
    memo = serializers.CharField(max_length=500, allow_blank=True, default="")


class JournalIn(serializers.Serializer):  # type: ignore[type-arg]
    date = serializers.DateField()
    description = serializers.CharField(max_length=500)
    reason = serializers.CharField(max_length=1000, allow_blank=True, default="")
    lines = LineIn(many=True)
    post = serializers.BooleanField(default=False)


def journal_request(data: dict[str, Any]) -> journal.JournalRequest:
    if len(data["lines"]) < 2:
        raise Problem("An entry needs at least two lines.")
    lines = tuple(
        journal.LineInput(
            account_id=ln["account_id"],
            side=ln["side"],
            amount=journal.parse_money(ln["amount"]["amount"], ln["amount"]["currency"]),
            category_id=ln.get("category_id"),
            memo=ln.get("memo", ""),
            counterparty_person_id=ln.get("counterparty_person_id"),
        )
        for ln in data["lines"]
    )
    return journal.JournalRequest(
        date=data["date"],
        description=data["description"],
        lines=lines,
        reason=data.get("reason", ""),
        post=data.get("post", False),
    )


def transaction_request(
    data: dict[str, Any], post: bool | None = None
) -> transactions.TransactionRequest:
    return transactions.TransactionRequest(
        kind=data["kind"],
        date=data["date"],
        description=data["description"],
        amount=journal.parse_money(data["amount"]["amount"], data["amount"]["currency"]),
        from_account_id=data.get("from_account_id"),
        to_account_id=data.get("to_account_id"),
        category_id=data.get("category_id"),
        post=data["post"] if post is None else post,
    )


def view(entry: Any, actor: Actor) -> dict[str, Any]:
    return entries.entry_view(entry, actor)


def refused(problem: Problem) -> Response:
    """Return (not raise) a refused post, so the idempotency layer stores the outcome."""
    return problem_response(
        problem.status, problem.code, problem.title, problem.detail, **problem.extra
    )


class TransactionView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request) -> Response:
        body = TransactionIn(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        actor = request_actor(request)
        req = transaction_request(data)
        entry = transactions.record(req, actor, context(request))
        return Response(view(entry, actor), status=status.HTTP_201_CREATED)


def _date(raw: str | None, name: str) -> dt.date | None:
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError as exc:
        raise serializers.ValidationError({name: "Use a date like 2026-11-30."}) from exc


class EntryListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        actor = request_actor(request)
        params = request.query_params
        account = params.get("account_id")
        try:
            account_id = uuid.UUID(account) if account else None
        except ValueError as exc:
            raise serializers.ValidationError({"account_id": "Not a valid id."}) from exc
        qs = entries.list_entries(
            actor,
            account_id=account_id,
            date_from=_date(params.get("from"), "from"),
            date_to=_date(params.get("to"), "to"),
            state=params.get("state") or None,
            uncategorised=params.get("uncategorised") in {"true", "1"},
        )
        limit = min(int(params.get("page_size", 50)), 200)
        return Response({"next": None, "results": [view(e, actor) for e in qs[:limit]]})

    @idempotent
    def post(self, request: Request) -> Response:
        body = JournalIn(data=request.data)
        body.is_valid(raise_exception=True)
        actor = request_actor(request)
        try:
            entry = journal.record(journal_request(body.validated_data), actor, context(request))
        except Problem as problem:
            if "draft_id" in problem.extra:
                return refused(problem)
            raise
        return Response(view(entry, actor), status=status.HTTP_201_CREATED)


class EntryDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, entry_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        return Response(view(entries.get_entry(actor, entry_id), actor))

    def patch(self, request: Request, entry_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        entry = entries.get_entry(actor, entry_id)
        body = JournalIn(data=request.data)
        body.is_valid(raise_exception=True)
        entry = journal.update_draft(
            entry, journal_request(body.validated_data), actor, context(request)
        )
        return Response(view(entry, actor))

    def delete(self, request: Request, entry_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        journal.discard(entries.get_entry(actor, entry_id), context(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class EntryPostView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, entry_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        entry = entries.get_entry(actor, entry_id)
        try:
            entry = journal.post_existing(entry, actor, context(request))
        except Problem as problem:
            if "draft_id" in problem.extra:
                return refused(problem)
            raise
        return Response(view(entry, actor))
