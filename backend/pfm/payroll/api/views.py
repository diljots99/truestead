"""Payroll endpoints: upload a salary slip, list payslips, rematch salary credits."""

from __future__ import annotations

import uuid

from rest_framework import serializers
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.common.problems import Problem
from pfm.ingestion.application.errors import OwnerOnly
from pfm.payroll.application import service

MAX_UPLOAD = 5 * 1024 * 1024
DEFAULT_PAGE = 50
MAX_PAGE = 200


class PayslipsView(APIView):
    permission_classes = [IsHouseholdMember]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request: Request) -> Response:
        params = request.query_params
        raw = params.get("year")
        year = int(raw) if raw and raw.isdigit() else None
        size = params.get("page_size", "")
        limit = min(max(int(size), 1), MAX_PAGE) if size.isdigit() else DEFAULT_PAGE
        cursor = params.get("cursor", "")
        if cursor and not cursor.isdigit():
            raise serializers.ValidationError({"cursor": "Not a valid cursor."})
        start = int(cursor) if cursor else 0
        rows, more = service.payslip_page(
            year, newest_first=params.get("order") == "newest", limit=limit, offset=start
        )
        return Response(
            {
                "items": service.present_many(rows),
                "next": str(start + limit) if more else None,
                "year_totals": service.year_totals() if not cursor else [],
            }
        )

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


class PayslipDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, payslip_id: uuid.UUID) -> Response:
        return Response(service.present_many([service.get_payslip(payslip_id)])[0])


class RematchView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request) -> Response:
        if not request_actor(request).is_owner:
            raise OwnerOnly("Ask the household owner to match salary slips.")
        return Response(service.rematch_unmatched())
