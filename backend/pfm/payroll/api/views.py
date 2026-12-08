"""Payroll endpoints: upload a salary slip, list payslips, rematch salary credits."""

from __future__ import annotations

from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.common.problems import Problem
from pfm.ingestion.application.errors import OwnerOnly
from pfm.payroll.application import service

MAX_UPLOAD = 5 * 1024 * 1024


class PayslipsView(APIView):
    permission_classes = [IsHouseholdMember]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request: Request) -> Response:
        raw = request.query_params.get("year")
        year = int(raw) if raw and raw.isdigit() else None
        return Response({"items": [service.present(r) for r in service.list_payslips(year)]})

    def post(self, request: Request) -> Response:
        if not request_actor(request).is_owner:
            raise OwnerOnly("Ask the household owner to add salary slips.")
        upload = request.FILES.get("file")
        if upload is None:
            raise Problem("Choose a file to upload.")
        if (upload.size or 0) > MAX_UPLOAD:
            raise Problem("That file is too large for a salary slip.")
        body = service.upload(
            request_actor(request),
            audit_actor(request),
            upload.read(),
            upload.name or "salary-slip",
        )
        return Response(body, status=202)


class RematchView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request) -> Response:
        if not request_actor(request).is_owner:
            raise OwnerOnly("Ask the household owner to match salary slips.")
        return Response(service.rematch_unmatched())
