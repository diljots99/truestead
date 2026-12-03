"""Budgets API (contracts/openapi.yaml): budgets, overview, proposals, rollover, alerts."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.budgets.application import alerts, budgets, overview, proposals, rollover
from pfm.common.clock import household_today
from pfm.common.idempotency import idempotent
from pfm.common.problems import Problem
from pfm.ledger.api.common import IsHouseholdMember, audit_actor, request_actor


def _date(value: str | None, default: dt.date) -> dt.date:
    try:
        return dt.date.fromisoformat(value) if value else default
    except ValueError as exc:
        raise Problem("Use a date like 2026-11-01.") from exc


class BudgetListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        rows = budgets.visible(request_actor(request)).order_by("-period_start")
        q = request.query_params
        if q.get("period_kind"):
            rows = rows.filter(period_kind=q["period_kind"])
        if q.get("period_start"):
            rows = rows.filter(period_start=_date(q["period_start"], dt.date.min))
        return Response({"results": [budgets.as_json(b) for b in rows]})

    @idempotent
    def post(self, request: Request) -> Response:
        b = budgets.create(request_actor(request), dict(request.data), audit_actor(request))
        return Response(budgets.as_json(b), status=status.HTTP_201_CREATED)


class BudgetDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, budget_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        b = budgets.get_budget(actor, budget_id)
        tree = [overview.Node(c.id, c.parent_id) for c in overview.Category.objects.all()]  # type: ignore[attr-defined]
        actuals = overview.actuals_for(b)
        siblings = {
            x.category_id: x.amount
            for x in budgets.visible(actor).filter(
                scope=b.scope,
                owner_person_id=b.owner_person_id,
                period_kind=b.period_kind,
                period_start=b.period_start,
            )
        }
        return Response(overview.figures(b, tree, actuals, siblings))

    def patch(self, request: Request, budget_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        b = budgets.update(
            actor, budgets.get_budget(actor, budget_id), dict(request.data), audit_actor(request)
        )
        return Response(budgets.as_json(b))

    def delete(self, request: Request, budget_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        budgets.delete(actor, budgets.get_budget(actor, budget_id), audit_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class OverviewView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        q = request.query_params
        return Response(
            overview.overview(
                request_actor(request),
                period_kind=q.get("period_kind", "month"),
                on=_date(q.get("on"), household_today()),
                scope=q.get("scope"),
            )
        )


class TransactionsView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, budget_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        return Response(
            {"results": overview.transactions(actor, budgets.get_budget(actor, budget_id))}
        )


def _body(request: Request) -> dict[str, Any]:
    return request.data  # type: ignore[return-value]


class ProposalsView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request) -> Response:
        q = _body(request)
        target = _date(q.get("period_start"), household_today().replace(day=1))
        return Response(
            {
                "results": proposals.propose(
                    request_actor(request),
                    method=q.get("method", "copy"),
                    target_start=target,
                    scope=q.get("scope", "household"),
                )
            }
        )


class BulkView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request) -> Response:
        made = proposals.bulk_save(
            request_actor(request), list(_body(request).get("budgets", [])), audit_actor(request)
        )
        return Response(
            {"results": [budgets.as_json(b) for b in made]}, status=status.HTTP_201_CREATED
        )


class RolloverView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        return Response({"results": rollover.rules_json(request_actor(request))})

    def put(self, request: Request) -> Response:
        d = request.data
        cat = d.get("category_id")  # type: ignore[union-attr]
        rule = rollover.set_rollover(
            request_actor(request),
            scope=d.get("scope", "household"),  # type: ignore[union-attr]
            category_id=uuid.UUID(str(cat)) if cat else None,
            mode=d.get("mode", "off"),  # type: ignore[union-attr]
            today=household_today(),
            audit=audit_actor(request),
        )
        return Response(
            {"id": str(rule.id), "effective_from_period": rule.effective_from_period.isoformat()}
        )


class PeriodSummaryView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        today = household_today()
        last = _date(
            request.query_params.get("period_start"),
            (today.replace(day=1) - dt.timedelta(days=1)).replace(day=1),
        )
        return Response(
            rollover.period_summary(request_actor(request), period_start=last, today=today)
        )


class AcknowledgeView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request) -> Response:
        rollover.acknowledge(
            request_actor(request), _date(_body(request).get("period_start"), household_today())
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AlertListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        return Response({"results": alerts.list_alerts(request_actor(request))})


class AlertSeenView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, alert_id: uuid.UUID) -> Response:
        alerts.mark_seen(request_actor(request), alert_id)
        return Response(status=status.HTTP_204_NO_CONTENT)
