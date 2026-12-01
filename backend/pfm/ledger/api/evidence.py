"""Attachments, notes and status API (T088)."""

from __future__ import annotations

import uuid
from typing import Any

from rest_framework import serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.idempotency import idempotent
from pfm.ledger.api.common import IsHouseholdMember, audit_actor, request_actor
from pfm.ledger.application import entries, evidence


class AttachmentIn(serializers.Serializer):  # type: ignore[type-arg]
    file = serializers.FileField()
    is_evidence = serializers.BooleanField(default=False)


class NoteIn(serializers.Serializer):  # type: ignore[type-arg]
    text = serializers.CharField(allow_blank=True, max_length=10000, trim_whitespace=False)


class StatusIn(serializers.Serializer):  # type: ignore[type-arg]
    status = serializers.ChoiceField(choices=["Verified", "Derived", "Inferred", "Unknown"])
    reason = serializers.CharField(max_length=1000)
    evidence_ref = serializers.DictField(required=False, allow_null=True)


class AttachmentView(APIView):
    permission_classes = [IsHouseholdMember]
    parser_classes = [MultiPartParser, FormParser]

    @idempotent
    def post(self, request: Request, entry_id: uuid.UUID) -> Response:
        entry = entries.get_entry(request_actor(request), entry_id)
        body = AttachmentIn(data=request.data)
        body.is_valid(raise_exception=True)
        upload = body.validated_data["file"]
        result = evidence.attach(
            entry,
            upload.read(),
            upload.name or "",
            body.validated_data["is_evidence"],
            audit_actor(request),
        )
        return Response(
            {
                "document_id": str(result.document.id),
                "sha256": result.document.sha256,
                "media_type": result.document.media_type,
                "size_bytes": result.document.size_bytes,
                "original_filename": result.document.original_filename,
                "is_evidence": result.attachment.is_evidence,
                "deduplicated": result.deduplicated,
            },
            status=status.HTTP_201_CREATED,
        )


class NoteView(APIView):
    permission_classes = [IsHouseholdMember]
    parser_classes = [JSONParser]

    def put(self, request: Request, entry_id: uuid.UUID) -> Response:
        entry = entries.get_entry(request_actor(request), entry_id)
        body = NoteIn(data=request.data)
        body.is_valid(raise_exception=True)
        note = evidence.set_note(entry, body.validated_data["text"], audit_actor(request))
        return Response({"version": note.version, "text": note.text or None})


class EntryStatusView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, entry_id: uuid.UUID) -> Response:
        entry = entries.get_entry(request_actor(request), entry_id)
        body = StatusIn(data=request.data)
        body.is_valid(raise_exception=True)
        data: dict[str, Any] = body.validated_data
        row = evidence.set_status(
            entry, data["status"], data["reason"], data.get("evidence_ref"), audit_actor(request)
        )
        return Response(
            {
                "status": row.status,
                "reason": row.reason,
                "recorded_at": row.recorded_at.isoformat(),
            },
            status=status.HTTP_201_CREATED,
        )
