"""Corrections API (T056): reverse and replace, reclassify, and an entry's audit history."""

from __future__ import annotations

import uuid
from typing import Any

from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.audit.application.services import history_for
from pfm.common.idempotency import idempotent
from pfm.identity.application.membership import member_names
from pfm.ledger.api.common import IsHouseholdMember, request_actor
from pfm.ledger.api.entries import (
    JournalIn,
    TransactionIn,
    context,
    journal_request,
    transaction_request,
    view,
)
from pfm.ledger.application import corrections, entries, journal, reclassification, transactions
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.infrastructure.models import JournalLine


class CorrectionIn(serializers.Serializer):  # type: ignore[type-arg]
    reason = serializers.CharField(max_length=1000)
    replacement = serializers.DictField(required=False, allow_null=True)


class ReclassificationIn(serializers.Serializer):  # type: ignore[type-arg]
    line_no = serializers.IntegerField(min_value=1)
    to_account_id = serializers.UUIDField()
    reason = serializers.CharField(max_length=1000)


def replacement_for(
    data: dict[str, Any] | None, request: Request
) -> corrections.Replacement | None:
    """A replacement is either a plain transaction or balanced journal lines (contract oneOf)."""
    if not data:
        return None
    actor = request_actor(request)
    if "lines" in data:
        body = JournalIn(data=data)
        body.is_valid(raise_exception=True)
        jreq = journal_request(body.validated_data)

        def post_journal(ctx: PostingContext) -> Any:
            return journal.post_new(jreq, actor, ctx)

        return post_journal
    tx = TransactionIn(data=data)
    tx.is_valid(raise_exception=True)
    treq = transaction_request(tx.validated_data, post=True)

    def post_transaction(ctx: PostingContext) -> Any:
        return transactions.record(treq, actor, ctx)

    return post_transaction


class CorrectionView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, entry_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        entry = entries.get_entry(actor, entry_id)
        body = CorrectionIn(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        result = corrections.correct(
            entry,
            data["reason"],
            replacement_for(data.get("replacement"), request),
            actor,
            context(request),
        )
        return Response(
            {
                "correction_group_id": result.correction_group_id,
                "original": view(result.original, actor),
                "reversal": view(result.reversal, actor),
                "replacement": view(result.replacement, actor) if result.replacement else None,
            },
            status=status.HTTP_201_CREATED,
        )


class ReclassificationView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, entry_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        entry = entries.get_entry(actor, entry_id)
        body = ReclassificationIn(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        new_entry = reclassification.reclassify(
            entry, data["line_no"], data["to_account_id"], data["reason"], actor, context(request)
        )
        return Response(view(new_entry, actor), status=status.HTTP_201_CREATED)


class EntryAuditView(APIView):
    """Who did what to an entry and its lines, oldest first (FR-011)."""

    permission_classes = [IsHouseholdMember]
    page_size = 100

    def get(self, request: Request, entry_id: uuid.UUID) -> Response:
        entry = entries.get_entry(request_actor(request), entry_id)
        cursor = request.query_params.get("cursor", "0")
        after = int(cursor) if cursor.isdigit() else 0
        line_ids = [
            str(i) for i in JournalLine.objects.filter(entry=entry).values_list("id", flat=True)
        ]
        records = history_for(
            {"journal_entry": [str(entry.id)], "journal_line": line_ids},
            after=after,
            limit=self.page_size + 1,
        )
        more = len(records) > self.page_size
        records = records[: self.page_size]
        names = member_names([r.actor_id for r in records])
        return Response(
            {
                "next": str(records[-1].sequence) if more else None,
                "results": [
                    {
                        "sequence": r.sequence,
                        "actor": "System"
                        if r.actor_type == "system"
                        else names.get(r.actor_id, "Former member"),
                        "action": r.action,
                        "channel": r.channel,
                        "before": r.before,
                        "after": r.after,
                        "recorded_at": r.recorded_at.isoformat(),
                    }
                    for r in records
                ],
            }
        )
