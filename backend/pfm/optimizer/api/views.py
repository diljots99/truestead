"""Optimizer API (contracts/openapi.yaml). Thin views: parse, call the application, return.

Nothing here moves money. Every result carries the disclaimer and its assumptions; another
household's data is a 404 (row-level security) and an account the viewer cannot see never
contributes to a figure (the snapshot is built from what the viewer can see).
"""

from __future__ import annotations

import uuid
from typing import Any

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.common.idempotency import idempotent
from pfm.optimizer.application import analyses, evaluate, plans
from pfm.optimizer.application import requests as rq
from pfm.optimizer.application import settings as settings_app
from pfm.optimizer.application.errors import Invalid, NotFound
from pfm.optimizer.application.snapshot import today


class OptimizerView(APIView):
    permission_classes = [IsHouseholdMember]


def _id(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise NotFound("Not found.") from exc


def _flag(request: Request, name: str) -> bool:
    raw = request.query_params.get(name)
    if raw in (None, "", "false", "0"):
        return False
    if raw in ("true", "1"):
        return True
    raise Invalid(f"{name} is true or false.")


def _ids(request: Request) -> tuple[str, ...]:
    raw = request.query_params.get("source_account_ids")
    if not raw:
        return ()
    return tuple(rq.uuid_str("source_account_ids", part) for part in raw.split(",") if part)


def _amount(request: Request, name: str) -> Any:
    raw = request.query_params.get(name)
    return None if raw in (None, "") else rq.dec(name, raw)


class CapacityView(OptimizerView):
    def get(self, request: Request) -> Response:
        return Response(
            evaluate.capacity_now(request_actor(request), _ids(request), _amount(request, "amount"))
        )


class LoanCostsView(OptimizerView):
    def get(self, request: Request) -> Response:
        return Response(
            evaluate.loan_costs(
                request_actor(request),
                _flag(request, "include_legal_view"),
                _amount(request, "alternative_return"),
            )
        )


class EvaluationsView(OptimizerView):
    def post(self, request: Request) -> Response:
        return Response(evaluate.evaluate_now(request_actor(request), request.data))


class AnalysesView(OptimizerView):
    def get(self, request: Request) -> Response:
        return Response(
            analyses.list_page(request_actor(request), request.query_params.get("cursor"))
        )

    @idempotent
    def post(self, request: Request) -> Response:
        body = request.data
        if not isinstance(body, dict):
            raise Invalid("Send a JSON object.")
        unknown = sorted(set(body) - {"title", "request"})
        if unknown:
            raise Invalid("Not a field of an analysis: " + ", ".join(unknown) + ".")
        title = str(body.get("title") or "").strip()
        if not title or len(title) > 120:
            raise Invalid("Give the analysis a title of up to 120 characters.")
        out = analyses.save(
            request_actor(request), audit_actor(request), title, body.get("request")
        )
        return Response(out, status=status.HTTP_201_CREATED)


class AnalysisDetailView(OptimizerView):
    def get(self, request: Request, analysis_id: str) -> Response:
        return Response(analyses.detail(analyses.get_row(_id(analysis_id), request_actor(request))))

    def delete(self, request: Request, analysis_id: str) -> Response:
        analyses.delete(request_actor(request), audit_actor(request), _id(analysis_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class AnalysisRecomputationView(OptimizerView):
    def get(self, request: Request, analysis_id: str) -> Response:
        return Response(analyses.recompute(request_actor(request), _id(analysis_id)))


class AnalysisRestorationView(OptimizerView):
    def post(self, request: Request, analysis_id: str) -> Response:
        return Response(
            analyses.restore_deleted(request_actor(request), audit_actor(request), _id(analysis_id))
        )


class PlansView(OptimizerView):
    def get(self, request: Request) -> Response:
        return Response(
            plans.list_page(
                request_actor(request),
                audit_actor(request),
                request.query_params.get("cursor"),
                request.query_params.get("status"),
            )
        )

    @idempotent
    def post(self, request: Request) -> Response:
        out = plans.create(request_actor(request), audit_actor(request), request.data)
        return Response(out, status=status.HTTP_201_CREATED)


class PlanDetailView(OptimizerView):
    def get(self, request: Request, plan_id: str) -> Response:
        return Response(plans.detail(request_actor(request), audit_actor(request), _id(plan_id)))

    def patch(self, request: Request, plan_id: str) -> Response:
        return Response(
            plans.update(request_actor(request), audit_actor(request), _id(plan_id), request.data)
        )


class SettingsView(OptimizerView):
    def get(self, request: Request) -> Response:
        body = settings_app.as_dict(settings_app.get())
        return Response({**body, "person_id": str(request_actor(request).person_id)})

    def put(self, request: Request) -> Response:
        data = request.data
        if not isinstance(data, dict):
            raise Invalid("Send a JSON object.")
        return Response(settings_app.as_dict(settings_app.update(dict(data), audit_actor(request))))


class TaxInputsView(OptimizerView):
    def get(self, request: Request) -> Response:
        return Response(settings_app.tax_inputs(today()))

    def put(self, request: Request) -> Response:
        data = request.data
        if not isinstance(data, dict):
            raise Invalid("Send a JSON object.")
        return Response(settings_app.put_tax_input(dict(data), audit_actor(request)))
