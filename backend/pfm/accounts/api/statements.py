"""Statements API: /statements* (contracts/openapi.yaml)."""

from __future__ import annotations

import uuid
from typing import Any

from rest_framework import serializers, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.accounts.api.common import MoneyField, StrictSerializer
from pfm.accounts.application import clearing, reconcile, statements
from pfm.accounts.application.reconcile import NotBalanced
from pfm.accounts.infrastructure.models import Statement
from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.common.idempotency import idempotent
from pfm.common.problems import problem_response
from pfm.ledger.application.posting import PostingContext

STATES = Statement.State.values


class StatementCreateIn(StrictSerializer):
    account_id = serializers.UUIDField()
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    opening_balance = MoneyField()
    closing_balance = MoneyField()
    document_id = serializers.UUIDField(required=False, allow_null=True)
    supersedes_id = serializers.UUIDField(required=False, allow_null=True)


class MarkItemIn(StrictSerializer):
    journal_line_id = serializers.UUIDField()
    mark = serializers.ChoiceField(choices=["cleared", "explained", "none"])
    reason = serializers.CharField(required=False, allow_null=True, allow_blank=True)


class MarksIn(StrictSerializer):
    items = serializers.ListField(child=MarkItemIn(), allow_empty=False, max_length=500)


class MissingEntryIn(StrictSerializer):
    kind = serializers.ChoiceField(choices=["expense", "income"])
    date = serializers.DateField()
    description = serializers.CharField(max_length=500, allow_blank=True, default="")
    amount = MoneyField()
    category_id = serializers.UUIDField(required=False, allow_null=True)
    post = serializers.BooleanField(required=False)


class ReconcileIn(StrictSerializer):
    post_opening_balance = serializers.BooleanField(default=False)


class UnreconcileIn(StrictSerializer):
    reason = serializers.CharField(min_length=3)


def detail(actor: Any, statement: Statement, account: Any) -> dict[str, Any]:
    return {
        **statements.statement_json(statement),
        "summary": reconcile.summary_for(account, statement),
        "events": statements.events_json(statement),
    }


class StatementListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        state = request.query_params.get("state") or None
        if state and state not in STATES:
            raise serializers.ValidationError(
                {"state": "Use received, reconciled, broken or superseded."}
            )
        account_id = request.query_params.get("account_id")
        try:
            wanted = uuid.UUID(account_id) if account_id else None
        except ValueError as exc:
            raise serializers.ValidationError({"account_id": "Not a valid id."}) from exc
        rows = statements.list_statements(request_actor(request), account_id=wanted, state=state)
        return Response(
            {"next_cursor": None, "results": [statements.statement_json(s) for s in rows]}
        )

    @idempotent
    def post(self, request: Request) -> Response:
        body = StatementCreateIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        created = statements.create(
            request_actor(request),
            audit_actor(request),
            statements.StatementInput(
                account_id=d["account_id"],
                period_start=d["period_start"],
                period_end=d["period_end"],
                opening_balance=d["opening_balance"],
                closing_balance=d["closing_balance"],
                document_id=d.get("document_id"),
                supersedes_id=d.get("supersedes_id"),
            ),
        )
        return Response(statements.statement_json(created), status=status.HTTP_201_CREATED)


class StatementDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, statement_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        statement, account = statements.get_statement(actor, statement_id)
        return Response(detail(actor, statement, account))


class StatementDocumentView(APIView):
    permission_classes = [IsHouseholdMember]
    parser_classes = [MultiPartParser, FormParser]

    @idempotent
    def post(self, request: Request, statement_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        statement, _ = statements.get_statement(actor, statement_id)
        upload = request.FILES.get("file")
        if upload is None:
            raise serializers.ValidationError({"file": "Choose a file to attach."})
        updated = statements.attach_document(
            actor, audit_actor(request), statement, upload.read(), upload.name or ""
        )
        return Response(statements.statement_json(updated), status=status.HTTP_201_CREATED)


class StatementLinesView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, statement_id: uuid.UUID) -> Response:
        statement, account = statements.get_statement(request_actor(request), statement_id)
        return Response({"next_cursor": None, "results": reconcile.lines_for(account, statement)})


class ClearedMarksView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, statement_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        statement, account = statements.get_statement(actor, statement_id)
        body = MarksIn(data=request.data)
        body.is_valid(raise_exception=True)
        clearing.apply(
            actor,
            audit_actor(request),
            statement,
            account,
            [
                clearing.MarkItem(i["journal_line_id"], i["mark"], i.get("reason"))
                for i in body.validated_data["items"]
            ],
        )
        return Response(reconcile.summary_for(account, statement))


class MissingEntryView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, statement_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        statement, account = statements.get_statement(actor, statement_id)
        body = MissingEntryIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        reconcile.post_missing_entry(
            actor,
            audit_actor(request),
            statement,
            account,
            reconcile.MissingEntry(
                d["kind"], d["date"], d["description"], d["amount"], d.get("category_id")
            ),
        )
        return Response(reconcile.summary_for(account, statement), status=status.HTTP_201_CREATED)


class ReconcileView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, statement_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        audit = audit_actor(request)
        statement, account = statements.get_statement(actor, statement_id)
        body = ReconcileIn(data=request.data or {})
        body.is_valid(raise_exception=True)
        try:
            reconcile.reconcile(
                actor,
                audit,
                PostingContext(actor=audit),
                statement,
                account,
                post_opening_balance=body.validated_data["post_opening_balance"],
            )
        except NotBalanced as refusal:
            # returned, not raised, so the idempotency layer stores the same answer for a retry
            return problem_response(
                refusal.status, refusal.code, refusal.title, refusal.detail, **refusal.extra
            )
        fresh, _ = statements.get_statement(actor, statement_id)
        return Response(detail(actor, fresh, account))


class UnreconcileView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, statement_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        statement, account = statements.get_statement(actor, statement_id)
        body = UnreconcileIn(data=request.data)
        body.is_valid(raise_exception=True)
        updated = reconcile.unreconcile(
            actor, audit_actor(request), statement, body.validated_data["reason"]
        )
        return Response(detail(actor, updated, account))
