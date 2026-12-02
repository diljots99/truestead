"""The vault API (contracts/openapi.yaml): upload, list, detail, details, types, quarantine."""

from __future__ import annotations

import uuid
from typing import Any

from django.db import transaction
from django.http import HttpResponse
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.common.clock import get_clock
from pfm.common.problems import NotVisible
from pfm.documents.api import serializers as s
from pfm.documents.application import access, details, links, readmodel, search, services
from pfm.documents.application import audit as vault_audit
from pfm.documents.infrastructure.models import Document, DocumentDetail

IsMember = IsHouseholdMember


class DocumentContentView(APIView):
    """F01's download URL, kept as an alias (the original bytes, as an attachment)."""

    permission_classes = [IsMember]

    def get(self, request: Request, document_id: uuid.UUID) -> HttpResponse:
        actor = request_actor(request)
        document = access.require_visible(actor, document_id)
        response = HttpResponse(services.read(document), content_type="application/octet-stream")
        name = (document.original_filename or document.sha256).replace('"', "")
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response


def _detail_body(document: Document) -> dict[str, Any]:
    detail = DocumentDetail.objects.get(document=document)
    body = readmodel.summary(
        document, detail, readmodel.link_counts([document.id]).get(document.id, 0)
    )
    body.update(
        {
            "sha256": document.sha256,
            "filenames": list(
                document.filenames.order_by("first_seen_at").values_list("filename", flat=True)
            ),
            "source": document.source,
            "notes": detail.notes,
            "details_version": detail.details_version,
            "supersedes_id": detail.supersedes_id,
            "superseded_by_id": None,
            "versions": [],
            "extraction": {
                "status": body["extraction_status"],
                "pages_done": None,
                "pages_total": document.page_count,
                "failed_pages": [],
                "languages": [],
                "reason": None,
            },
            "suggestions": [],
            "links": links.links_for_document(document.id),
            "text_preview": None,
            "fixity": {"checked_at": document.fixity_checked_at, "ok": document.fixity_ok},
        }
    )
    return body


class DocumentListView(APIView):
    permission_classes = [IsMember]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request: Request) -> Response:
        query = s.ListQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        v = dict(query.validated_data)
        cursor = v.pop("cursor", None)
        limit = v.pop("page_size", search.PAGE_SIZE)
        page = search.list_documents(request_actor(request), search.Filters(**v), cursor, limit)
        return Response({"results": page.results, "next_cursor": page.next_cursor})

    def post(self, request: Request) -> Response:
        body = s.UploadIn(data=request.data)
        body.is_valid(raise_exception=True)
        values = dict(body.validated_data)
        upload = values.pop("file")
        result = services.store(
            upload.read(),
            upload.name or "",
            audit_actor(request),
            source="manual_upload",
            details=values or None,
        )
        document = result.document
        payload = {
            "document": _detail_body(document),
            "deduplicated": result.deduplicated,
            "filename_recorded": result.filename_recorded,
        }
        code = status.HTTP_200_OK if result.deduplicated else status.HTTP_201_CREATED
        return Response(payload, status=code)


class DocumentDetailView(APIView):
    permission_classes = [IsMember]
    parser_classes = [JSONParser]

    def get(self, request: Request, document_id: uuid.UUID) -> Response:
        document = access.require_visible(request_actor(request), document_id)
        return Response(_detail_body(document))

    def patch(self, request: Request, document_id: uuid.UUID) -> Response:
        body = s.DetailUpdateIn(data=request.data)
        body.is_valid(raise_exception=True)
        changes = dict(body.validated_data)
        version = changes.pop("details_version")
        changes.pop("accept_suggestions", None)
        changes.pop("supersedes_id", None)
        details.update_details(
            request_actor(request),
            audit_actor(request),
            document_id,
            changes,
            expected_version=version,
        )
        return Response(_detail_body(Document.objects.get(id=document_id)))


class DocumentTypesView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request) -> Response:
        return Response(
            [
                {
                    "code": t.code,
                    "label": t.label,
                    "group": t.group,
                    "sensitive_default": t.sensitive_default,
                    "has_expiry": t.has_expiry,
                }
                for t in details.types()
            ]
        )


class QuarantineDismissView(APIView):
    permission_classes = [IsMember]

    def delete(self, request: Request, document_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        document = Document.objects.filter(id=document_id, lifecycle="quarantined").first()
        if not actor.is_owner or document is None:
            raise NotVisible("No such record.")
        with transaction.atomic():
            Document.objects.filter(id=document.id).update(
                lifecycle="purged", purged_at=get_clock().now()
            )
            vault_audit.audit_document(
                audit_actor(request),
                "quarantine_dismiss",
                document,
                after={"sha256": document.sha256},
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
