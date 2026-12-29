"""The vault API (contracts/openapi.yaml): upload, list, detail, details, types, quarantine."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

from asgiref.sync import sync_to_async
from django.core.handlers.asgi import ASGIRequest
from django.db import transaction
from django.http import HttpResponse, StreamingHttpResponse
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.utils.encoders import JSONEncoder
from rest_framework.views import APIView

from pfm.common.api.household import (
    IsHouseholdMember,
    audit_actor,
    request_actor,
    require_owner,
)
from pfm.common.clock import get_clock
from pfm.common.idempotency import idempotent
from pfm.common.problems import NotVisible
from pfm.documents.api import serializers as s
from pfm.documents.application import (
    access,
    details,
    expiry,
    export,
    extraction,
    health,
    links,
    passwords,
    readmodel,
    search,
    services,
    viewing,
)
from pfm.documents.application import audit as vault_audit
from pfm.documents.application import (
    bin as vault_bin,
)
from pfm.documents.domain import versions as version_rules
from pfm.documents.infrastructure.models import (
    Document,
    DocumentDetail,
    DocumentSuggestion,
    DocumentText,
)
from pfm.identity.application.auth import ReauthenticationRequired, recently_authenticated

IsMember = IsHouseholdMember


class DocumentDownloadView(APIView):
    """The original bytes as an attachment; audited; re-authentication for sensitive documents."""

    permission_classes = [IsMember]

    def get(self, request: Request, document_id: uuid.UUID) -> HttpResponse:
        document, data = viewing.download(
            request_actor(request), audit_actor(request), document_id, reveal_for(request)
        )
        response = HttpResponse(data, content_type="application/octet-stream")
        name = (document.original_filename or document.sha256).replace('"', "")
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response


DocumentContentView = DocumentDownloadView  # F01's URL, kept as an alias for one release


class DocumentOpenView(APIView):
    permission_classes = [IsMember]

    def post(self, request: Request, document_id: uuid.UUID) -> Response:
        session = viewing.open_document(
            request_actor(request), audit_actor(request), document_id, reveal_for(request)
        )
        return Response(
            {
                "token": session.token,
                "page_count": session.page_count,
                "media_type": session.media_type,
                "expires_at": session.expires_at,
            }
        )


class DocumentPageView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request, document_id: uuid.UUID, page: int) -> HttpResponse:
        width = request.query_params.get("width")
        data = viewing.render(
            request_actor(request),
            document_id,
            page,
            int(width) if width and width.isdigit() else None,
            request.headers.get("X-View-Token", ""),
        )
        response = HttpResponse(data, content_type="image/webp")
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


def _version_fields(document: Document) -> dict[str, Any]:
    """The whole chain through this document, oldest first, skipping binned members."""
    mapping = dict(
        DocumentDetail.objects.exclude(supersedes__isnull=True).values_list(
            "document_id", "supersedes_id"
        )
    )
    members = Document.objects.filter(lifecycle="active")
    binned = frozenset(Document.objects.exclude(lifecycle="active").values_list("id", flat=True))
    ordered = version_rules.chain_containing(document.id, mapping, binned)
    by_id = {d.id: d for d in members.filter(id__in=ordered)}
    dates = dict(
        DocumentDetail.objects.filter(document_id__in=ordered).values_list(
            "document_id", "document_date"
        )
    )
    versions = [
        {
            "id": str(i),
            "document_date": dates.get(i),
            "uploaded_at": by_id[i].created_at,
            "is_current": i == ordered[-1],
        }
        for i in ordered
        if i in by_id
    ]
    newer = version_rules.successor_of(document.id, mapping)
    return {
        "superseded_by_id": newer,
        "versions": versions,
        "is_latest_version": newer is None,
    }


def reveal_for(request: Request) -> bool:
    """Has the caller recently re-authenticated (sensitive text and snippets, R11)?"""
    return bool(recently_authenticated(request._request))


def _extraction(document: Document, status_: str) -> dict[str, Any]:
    row = DocumentText.objects.filter(document=document).first()
    return {
        "status": status_,
        "pages_done": row.pages_done if row else None,
        "pages_total": (row.pages_total if row and row.pages_total else document.page_count),
        "failed_pages": list(row.failed_pages) if row else [],
        "languages": list(row.languages) if row else [],
        "reason": row.error if row else None,
    }


def _preview(document: Document, detail: DocumentDetail, reveal: bool) -> str | None:
    if detail.is_sensitive and not reveal:
        return None
    row = DocumentText.objects.filter(document=document).first()
    if row is None or row.sealed_text is None:
        return None
    return extraction.open_text(document, row).replace("", " ")[:500]


def _detail_body(document: Document, reveal: bool = False) -> dict[str, Any]:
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
            **_version_fields(document),
            "extraction": _extraction(document, body["extraction_status"]),
            "suggestions": [
                {"field": x.field, "value": x.value, "confidence": x.confidence, "source": x.source}
                for x in DocumentSuggestion.objects.filter(document=document)
            ],
            "links": links.links_for_document(document.id),
            "text_preview": _preview(document, detail, reveal),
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
        # an absent checkbox-style field reads as False in HTML forms: keep only what was sent
        v = {k: x for k, x in query.validated_data.items() if k in request.query_params}
        cursor = v.pop("cursor", None)
        limit = v.pop("page_size", search.PAGE_SIZE)
        page = search.list_documents(
            request_actor(request), search.Filters(**v), cursor, limit, reveal_for(request)
        )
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
        return Response(_detail_body(document, reveal_for(request)))

    def patch(self, request: Request, document_id: uuid.UUID) -> Response:
        body = s.DetailUpdateIn(data=request.data)
        body.is_valid(raise_exception=True)
        changes = dict(body.validated_data)
        version = changes.pop("details_version")
        accept = changes.pop("accept_suggestions", None)
        details.update_details(
            request_actor(request),
            audit_actor(request),
            document_id,
            changes,
            expected_version=version,
            accept=accept,
        )
        return Response(_detail_body(Document.objects.get(id=document_id), reveal_for(request)))

    def delete(self, request: Request, document_id: uuid.UUID) -> Response:
        vault_bin.delete(
            request_actor(request),
            audit_actor(request),
            document_id,
            recent_reauth=reveal_for(request),
            confirm_token=request.query_params.get("confirm_impact_token"),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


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


class ExtractionRetryView(APIView):
    permission_classes = [IsMember]

    @idempotent
    def post(self, request: Request, document_id: uuid.UUID) -> Response:
        document = access.require_visible(request_actor(request), document_id)
        if document.is_locked and not passwords.password_for(document):
            raise viewing.DocumentLocked("Unlock the file first.")
        extraction.retry(document_id)
        return Response(
            {"status": "pending", "failed_pages": [], "languages": []},
            status=status.HTTP_202_ACCEPTED,
        )


class UnlockView(APIView):
    permission_classes = [IsMember]
    parser_classes = [JSONParser]

    def post(self, request: Request, document_id: uuid.UUID) -> Response:
        body = s.UnlockIn(data=request.data)
        body.is_valid(raise_exception=True)
        v = body.validated_data
        document = passwords.unlock(
            request_actor(request),
            audit_actor(request),
            document_id,
            v["password"],
            dict(v["remember"]) if v.get("remember") else None,
        )
        return Response(_detail_body(document, reveal_for(request)))


class SavedPasswordsView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request) -> Response:
        require_owner(request)
        return Response(passwords.list_saved())


class SavedPasswordView(APIView):
    permission_classes = [IsMember]

    def delete(self, request: Request, password_id: uuid.UUID) -> Response:
        require_owner(request)
        passwords.remove_saved(audit_actor(request), password_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ExpiriesView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request) -> Response:
        until = request.query_params.get("until", "")
        try:
            day = dt.date.fromisoformat(until)
        except ValueError:
            raise details.InvalidDetails("Give a date like 2026-12-31 for `until`.") from None
        return Response(expiry.upcoming(day, request_actor(request)))


class DeletionImpactView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request, document_id: uuid.UUID) -> Response:
        return Response(_plain(vault_bin.deletion_impact(request_actor(request), document_id)))


class BinListView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request) -> Response:
        rows = vault_bin.list_bin(request_actor(request))
        details_by_id = {d.document_id: d for d in DocumentDetail.objects.filter(document__in=rows)}
        return Response(
            {
                "results": [readmodel.summary(r, details_by_id.get(r.id)) for r in rows],
                "next_cursor": None,
            }
        )


class BinRestoreView(APIView):
    permission_classes = [IsMember]

    @idempotent
    def post(self, request: Request, document_id: uuid.UUID) -> Response:
        document = vault_bin.restore(request_actor(request), audit_actor(request), document_id)
        return Response(_plain(_detail_body(document, reveal_for(request))))


class BinPurgeView(APIView):
    permission_classes = [IsMember]

    def delete(self, request: Request, document_id: uuid.UUID) -> Response:
        vault_bin.purge_now(
            request_actor(request),
            audit_actor(request),
            document_id,
            recent_reauth=reveal_for(request),
            acknowledged=request.query_params.get("acknowledge_backup_retention") == "true",
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ExportRequestView(APIView):
    permission_classes = [IsMember]

    def post(self, request: Request) -> Response:
        require_owner(request)
        if not reveal_for(request):
            raise ReauthenticationRequired(
                "Re-authenticate (password, passkey or authenticator code) and try again."
            )
        return Response(_plain(export.request_export(request_actor(request), audit_actor(request))))


class ExportStreamView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request, token: str) -> StreamingHttpResponse:
        require_owner(request)
        body = export.stream(request_actor(request), audit_actor(request), token)
        # ASGI reads a plain iterator into memory before sending; an async one is sent as made.
        asgi = isinstance(request._request, ASGIRequest)
        response = StreamingHttpResponse(
            _chunks_async(body) if asgi else body, content_type="application/zip"
        )
        response["Content-Disposition"] = 'attachment; filename="truestead-documents.zip"'
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


async def _chunks_async(chunks: Iterator[bytes]) -> AsyncIterator[bytes]:
    # On the request's own thread, so it keeps its connection.
    step = sync_to_async(lambda: next(chunks, None))
    while (chunk := await step()) is not None:
        yield chunk


def _plain(value: Any) -> Any:
    """JSON-safe copy (dates as text) for responses the idempotency layer stores."""
    return json.loads(json.dumps(value, cls=JSONEncoder))


class HealthView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request) -> Response:
        require_owner(request)
        return Response(health.health())
