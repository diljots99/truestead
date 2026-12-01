"""Document download (T088): the original bytes, served as an attachment, never inline."""

from __future__ import annotations

import uuid

from django.http import HttpResponse
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from pfm.documents.application import services
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import entries


class IsMember(BasePermission):
    def has_permission(self, request: Request, view: object) -> bool:
        return bool(request.user and request.user.is_authenticated)


class DocumentContentView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request, document_id: uuid.UUID) -> HttpResponse:
        actor = actor_for(request.user.pk)  # type: ignore[arg-type]
        document = entries.visible_document(actor, document_id)
        response = HttpResponse(services.read(document), content_type="application/octet-stream")
        name = (document.original_filename or document.sha256).replace('"', "")
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response
