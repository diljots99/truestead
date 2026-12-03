"""Assistant connector endpoints (contracts/assistant-connector.md) and the owner's grant pages."""

from __future__ import annotations

import json
import uuid
from typing import Any

from rest_framework import serializers
from rest_framework.authentication import BaseAuthentication
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response as DRFResponse
from rest_framework.utils.encoders import JSONEncoder
from rest_framework.views import APIView

from pfm.common import tenancy
from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.ingestion.application import assistant, queries
from pfm.ingestion.infrastructure.models import AssistantGrant


class Response(DRFResponse):
    def __init__(self, data: Any = None, **kwargs: Any) -> None:
        super().__init__(json.loads(json.dumps(data, cls=JSONEncoder)), **kwargs)


class GrantAuthentication(BaseAuthentication):
    """`Authorization: Bearer tsa_...`. Activates the household named in the token."""

    def authenticate(self, request: Request) -> tuple[Any, AssistantGrant] | None:
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return None
        token = header[7:].strip()
        tenant_id = assistant.tenant_of(token)
        if tenant_id is None:
            return None
        request._ts_tenant_token = tenancy.activate_tenant(tenant_id)  # type: ignore[attr-defined]
        grant = assistant.authenticate(token)  # a failure is cleaned up in finalize_response
        return (_GrantUser(grant), grant)

    def authenticate_header(self, request: Request) -> str:
        return "Bearer"


class _GrantUser:
    is_authenticated = True

    def __init__(self, grant: AssistantGrant) -> None:
        self.grant = grant
        self.pk = None


class HasGrant(BasePermission):
    def has_permission(self, request: Request, view: Any) -> bool:
        return isinstance(request.auth, AssistantGrant)


class AssistantView(APIView):
    authentication_classes = [GrantAuthentication]
    permission_classes = [HasGrant]

    def finalize_response(self, request: Request, response: Any, *args: Any, **kwargs: Any) -> Any:
        token = getattr(request, "_ts_tenant_token", None)
        if token is not None:
            tenancy.deactivate_tenant(token)
        return super().finalize_response(request, response, *args, **kwargs)

    @property
    def grant(self) -> AssistantGrant:
        return self.request.auth  # type: ignore[return-value]


class SchemaView(AssistantView):
    def get(self, request: Request) -> Response:
        assistant.require(self.grant, "readers:read", "get_reader_schema")
        return Response(assistant.reader_schema_doc())


class ReviewStatementsView(AssistantView):
    def get(self, request: Request) -> Response:
        assistant.require(self.grant, "statements:read_for_review", "list_review_statements")
        return Response(assistant.review_statements())


class StatementTextView(AssistantView):
    def get(self, request: Request, import_id: uuid.UUID) -> Response:
        assistant.require(
            self.grant, "statements:read_for_review", "get_statement_layout", import_id
        )
        return Response(assistant.statement_layout(self.grant, import_id))


class ReadersView(AssistantView):
    def get(self, request: Request) -> Response:
        assistant.require(self.grant, "readers:read", "list_readers")
        return Response(assistant.list_readers())


class ReaderView(AssistantView):
    def get(self, request: Request, reader_id: uuid.UUID) -> Response:
        assistant.require(self.grant, "readers:read", "get_reader")
        return Response(assistant.get_reader(reader_id))


class _ReaderBody(serializers.Serializer):  # type: ignore[type-arg]
    reader_id = serializers.UUIDField(required=False)
    definition = serializers.DictField()
    sample_import_ids = serializers.ListField(
        child=serializers.UUIDField(), min_length=1, max_length=24
    )
    note = serializers.CharField(required=False, allow_blank=True, max_length=500)


class ValidateView(AssistantView):
    def post(self, request: Request) -> Response:
        assistant.require(self.grant, "readers:validate", "validate_reader")
        body = _ReaderBody(data=request.data)
        body.is_valid(raise_exception=True)
        return Response(assistant.validate_reader(body.validated_data))


class SubmitView(AssistantView):
    def post(self, request: Request) -> Response:
        assistant.require(self.grant, "readers:submit", "submit_reader")
        body = _ReaderBody(data=request.data)
        body.is_valid(raise_exception=True)
        return Response(assistant.submit_reader(self.grant, body.validated_data), status=201)


class RerunView(AssistantView):
    def post(self, request: Request, import_id: uuid.UUID) -> Response:
        assistant.require(self.grant, "imports:rerun", "rerun_import", import_id)
        imp = assistant.rerun_import(self.grant, import_id)
        return Response(queries.detail(imp))


# ------------------------------------------------------------------ the owner's side


class _GrantBody(serializers.Serializer):  # type: ignore[type-arg]
    client_name = serializers.CharField(max_length=80)
    scopes = serializers.ListField(child=serializers.CharField(), min_length=1)
    redaction = serializers.ChoiceField(["standard", "strict"], default="standard")
    days = serializers.IntegerField(min_value=1, max_value=90, default=30)


class GrantsView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        return Response(assistant.grants())

    def post(self, request: Request) -> Response:
        body = _GrantBody(data=request.data)
        body.is_valid(raise_exception=True)
        v = body.validated_data
        grant, token = assistant.create_grant(
            request_actor(request),
            audit_actor(request),
            client_name=v["client_name"],
            scopes=v["scopes"],
            redaction_level=v["redaction"],
            days=v["days"],
        )
        out = next(g for g in assistant.grants() if g["id"] == str(grant.id))
        return Response({**out, "token": token}, status=201)  # shown once, never returned again


class GrantView(APIView):
    permission_classes = [IsHouseholdMember]

    def delete(self, request: Request, grant_id: uuid.UUID) -> Response:
        assistant.revoke(request_actor(request), audit_actor(request), grant_id)
        return Response(status=204)


class GrantActivityView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, grant_id: uuid.UUID) -> Response:
        return Response(assistant.activity(grant_id))
