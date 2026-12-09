"""Entries API (T047): plain-language transactions, manual journals, drafts and posting."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.idempotency import idempotent
from pfm.common.money import Money
from pfm.common.problems import Problem, problem_response
from pfm.identity.application.membership import Actor
from pfm.ledger.api.common import IsHouseholdMember, audit_actor, request_actor
from pfm.ledger.application import entries, journal, links, transactions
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


class SplitPartIn(serializers.Serializer):  # type: ignore[type-arg]
    amount = MoneyIn()
    category_id = serializers.UUIDField(required=False, allow_null=True)
    owed_by_person_id = serializers.UUIDField(required=False, allow_null=True)
    memo = serializers.CharField(max_length=500, allow_blank=True, default="")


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
    interest_amount = MoneyIn(required=False, allow_null=True)
    original_amount = MoneyIn(required=False, allow_null=True)
    parts = SplitPartIn(many=True, required=False)
    reference = serializers.CharField(
        max_length=64, required=False, allow_null=True, allow_blank=True
    )


class LineIn(serializers.Serializer):  # type: ignore[type-arg]
    account_id = serializers.UUIDField()
    side = serializers.ChoiceField(choices=["D", "C"])
    amount = MoneyIn()
    category_id = serializers.UUIDField(required=False, allow_null=True)
    counterparty_person_id = serializers.UUIDField(required=False, allow_null=True)
    exchange_rate = serializers.RegexField(
        r"^[0-9]+(\.[0-9]{1,10})?$", required=False, allow_null=True
    )
    original_amount = MoneyIn(required=False, allow_null=True)
    memo = serializers.CharField(max_length=500, allow_blank=True, default="")

    def to_internal_value(self, data: Any) -> Any:
        """A line is one side with one amount: a line carrying both is refused (US7 scenario 2)."""
        unknown = sorted(set(data) - set(self.fields)) if isinstance(data, dict) else []
        if unknown:
            raise serializers.ValidationError(
                {
                    "line": "A line has one side and one amount. Put a debit and a credit on "
                    f"separate lines. Not understood: {', '.join(unknown)}."
                }
            )
        return super().to_internal_value(data)


class JournalIn(serializers.Serializer):  # type: ignore[type-arg]
    date = serializers.DateField()
    description = serializers.CharField(max_length=500)
    reason = serializers.CharField(max_length=1000, allow_blank=True, default="")
    kind = serializers.ChoiceField(choices=["journal", "adjustment", "exchange"], default="journal")
    lines = LineIn(many=True)
    post = serializers.BooleanField(default=False)


def _original(raw: dict[str, str] | None) -> Money | None:
    """A foreign-currency amount kept as reference only (FR-039). It never enters the balance."""
    if not raw:
        return None
    return journal.parse_money(raw["amount"], raw["currency"])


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
            exchange_rate=Decimal(ln["exchange_rate"]) if ln.get("exchange_rate") else None,
            original_amount=_original(ln.get("original_amount")),
        )
        for ln in data["lines"]
    )
    return journal.JournalRequest(
        date=data["date"],
        description=data["description"],
        lines=lines,
        reason=data.get("reason", ""),
        post=data.get("post", False),
        kind=data.get("kind", "journal"),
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
        interest_amount=journal.parse_money(
            data["interest_amount"]["amount"], data["interest_amount"]["currency"]
        )
        if data.get("interest_amount")
        else None,
        original_amount=_original(data.get("original_amount")),
        reference=data.get("reference"),
        parts=tuple(
            transactions.SplitPart(
                amount=journal.parse_money(p["amount"]["amount"], p["amount"]["currency"]),
                category_id=p.get("category_id"),
                owed_by_person_id=p.get("owed_by_person_id"),
                memo=p.get("memo", ""),
            )
            for p in data.get("parts", [])
        ),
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


class SplitPreviewIn(serializers.Serializer):  # type: ignore[type-arg]
    amount = DecimalText()
    currency = serializers.RegexField(r"^[A-Z]{3}$", default="INR")
    count = serializers.IntegerField(min_value=2, max_value=50)


class SplitPreviewView(APIView):
    """Share an amount equally so the parts add up, and say which part has the extra paisa."""

    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        query = SplitPreviewIn(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        data = query.validated_data
        total = journal.parse_money(data["amount"], data["currency"])
        parts, adjusted = transactions.even_parts(total, data["count"])
        return Response(
            {
                "parts": [{"amount": p.as_string(), "currency": p.currency} for p in parts],
                "adjusted_index": adjusted,
            }
        )


def _date(raw: str | None, name: str) -> dt.date | None:
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError as exc:
        raise serializers.ValidationError({name: "Use a date like 2026-11-30."}) from exc


def _cursor(raw: str | None) -> int:
    """The next-page cursor is the offset to start from; anything else is refused."""
    if not raw:
        return 0
    if not raw.isdigit():
        raise serializers.ValidationError({"cursor": "Not a valid cursor."})
    return int(raw)


def _uuid(raw: str | None, name: str) -> uuid.UUID | None:
    if not raw:
        return None
    try:
        return uuid.UUID(raw)
    except ValueError as exc:
        raise serializers.ValidationError({name: "Not a valid id."}) from exc


def _amount(raw: str | None, name: str) -> Decimal | None:
    if not raw:
        return None
    try:
        value = Decimal(raw)
    except ArithmeticError as exc:  # InvalidOperation
        raise serializers.ValidationError({name: "Use an amount like 450.00."}) from exc
    if not value.is_finite() or value < 0 or value >= MAX_AMOUNT:
        raise serializers.ValidationError({name: "Use an amount like 450.00."})
    return value


MAX_AMOUNT = Decimal(10) ** 15  # the money columns hold 15 digits before the point
VIEWS = {"all", "categorised", "uncategorised", "transfer"}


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
        view = params.get("view") or "all"
        if view not in VIEWS:
            raise serializers.ValidationError(
                {"view": "Use all, categorised, uncategorised or transfer."}
            )
        order = params.get("order")
        qs = entries.list_entries(
            actor,
            category_id=_uuid(params.get("category_id"), "category_id"),
            view=view,
            amount_min=_amount(params.get("amount_min"), "amount_min"),
            amount_max=_amount(params.get("amount_max"), "amount_max"),
            sort=order if order in {"largest", "smallest"} else None,
            account_id=account_id,
            date_from=_date(params.get("from"), "from"),
            date_to=_date(params.get("to"), "to"),
            state=params.get("state") or None,
            uncategorised=params.get("uncategorised") in {"true", "1"},
            search=(params.get("q") or "").strip() or None,
            oldest_first=order == "oldest",
        )
        limit = min(int(params.get("page_size", 50)), 200)
        start = _cursor(params.get("cursor"))
        page = list(qs[start : start + limit + 1])
        more = len(page) > limit
        return Response(
            {
                "next": str(start + limit) if more else None,
                "results": entries.entry_views(page[:limit], actor),
            }
        )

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


class LinkIn(serializers.Serializer):  # type: ignore[type-arg]
    to_entry_id = serializers.UUIDField()
    link_type = serializers.ChoiceField(choices=["transfer_counterpart"])


class EntryLinkView(APIView):
    """Link the two sides of a transfer (FR-020)."""

    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, entry_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        entry = entries.get_entry(actor, entry_id)
        body = LinkIn(data=request.data)
        body.is_valid(raise_exception=True)
        other = entries.get_entry(actor, body.validated_data["to_entry_id"])
        links.link_counterpart(entry, other, actor, audit_actor(request))
        return Response(view(entry, actor), status=status.HTTP_201_CREATED)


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
