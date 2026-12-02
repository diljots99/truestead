"""Link endpoints: a document's links, link and unlink, and a record's documents (US2)."""

from __future__ import annotations

import json
import uuid

from rest_framework import serializers, status
from rest_framework.parsers import JSONParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.utils.encoders import JSONEncoder
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.common.idempotency import idempotent
from pfm.common.problems import Conflict, NotVisible
from pfm.documents.api.serializers import StrictSerializer
from pfm.documents.application import access, links, readmodel, targets
from pfm.documents.infrastructure.models import DocumentDetail


class AlreadyLinked(Conflict):
    code = "already_linked"
    title = "That document is already linked there"


class LocatorIn(StrictSerializer):
    page = serializers.IntegerField(required=False, min_value=1)
    row = serializers.IntegerField(required=False, min_value=1)
    reference = serializers.CharField(required=False, max_length=200)


class LinkCreateIn(StrictSerializer):
    target_type = serializers.CharField(max_length=40)
    target_id = serializers.UUIDField()
    locator = LocatorIn(required=False, allow_null=True)
    is_evidence = serializers.BooleanField(required=False, default=False)


class DocumentLinksView(APIView):
    permission_classes = [IsHouseholdMember]
    parser_classes = [JSONParser]

    def get(self, request: Request, document_id: uuid.UUID) -> Response:
        access.require_visible(request_actor(request), document_id)
        return Response(links.links_for_document(document_id))

    @idempotent
    def post(self, request: Request, document_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        access.require_visible(actor, document_id)
        body = LinkCreateIn(data=request.data)
        body.is_valid(raise_exception=True)
        v = body.validated_data
        result = links.link(
            audit_actor(request),
            document_id,
            v["target_type"],
            v["target_id"],
            locator=dict(v["locator"]) if v.get("locator") else None,
            is_evidence=v["is_evidence"],
            actor=actor,
        )
        if not result.created:
            raise AlreadyLinked("This document is already linked there.")
        row = next(
            r for r in links.links_for_document(document_id) if r["id"] == str(result.link.id)
        )
        # stored by the idempotency layer, so it must be plain JSON (dates as text)
        plain = json.loads(json.dumps(row, cls=JSONEncoder))
        return Response(plain, status=status.HTTP_201_CREATED)


class DocumentLinkView(APIView):
    permission_classes = [IsHouseholdMember]

    def delete(self, request: Request, link_id: uuid.UUID) -> Response:
        row = links.get_link(link_id)
        access.require_visible(request_actor(request), row.document_id)
        links.unlink(audit_actor(request), link_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RecordDocumentsView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, target_type: str, target_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        target = targets.get(target_type)
        if not target.exists(target_id) or target_id not in target.visible_to(actor, [target_id]):
            raise NotVisible("No such record.")
        labels = target.labels([target_id])
        out = []
        for row in links.for_target(target_type, target_id):
            document = None
            if row["state"] == "active":
                doc = access.require_visible(actor, uuid.UUID(row["document_id"]))
                document = readmodel.summary(
                    doc, DocumentDetail.objects.filter(document=doc).first()
                )
            out.append(
                {
                    "link": {
                        "id": row["link_id"],
                        "document_id": row["document_id"],
                        "target_type": target_type,
                        "target_id": str(target_id),
                        "label": labels.get(target_id, ""),
                        "locator": row["locator"],
                        "is_evidence": row["is_evidence"],
                        "state": row["state"],
                        "marker": row["marker"],
                        "created_at": row["created_at"],
                    },
                    "document": document,
                }
            )
        return Response(out)
