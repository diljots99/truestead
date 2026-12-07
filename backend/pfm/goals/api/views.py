"""Goals endpoints (contracts/openapi.yaml). Thin: parse, call a service, present."""

from __future__ import annotations

import uuid
from typing import Any

from rest_framework import status as http
from rest_framework.request import Request
from rest_framework.response import Response

from pfm.common.api.paging import paginate
from pfm.common.idempotency import idempotent
from pfm.common.problems import Problem
from pfm.goals.api.base import GoalsView, PreconditionRequired, body, money_in, parse_date
from pfm.goals.application import present
from pfm.goals.application.errors import GoalNotFound
from pfm.goals.application.services import (
    assumptions,
    completion,
    contributions,
    earmarks,
    emergency_fund,
    figures,
    projections,
    sources,
)
from pfm.goals.application.services import goals as goal_service
from pfm.goals.application.services import overview as overview_service
from pfm.goals.domain import policy
from pfm.goals.domain.types import ASSET_TYPES
from pfm.goals.infrastructure import models as m

CREATE_FIELDS = {
    "name", "type", "scope", "target_kind", "target_amount", "inflation_rate", "target_date",
    "priority", "planned_monthly", "emergency_months", "notes", "shared", "override_target",
}  # fmt: skip
UPDATE_FIELDS = {
    "name", "target_amount", "inflation_rate", "target_date", "planned_monthly", "shared", "notes",
}  # fmt: skip


def _uuid(raw: Any, name: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(raw))
    except ValueError as exc:
        raise Problem(f"{name} must be an id.") from exc


def _goal_payload(view: GoalsView, request: Request, goal: m.Goal) -> dict[str, Any]:
    caller = view.caller(request)
    as_of = view.as_of(request)
    fig = figures.figures_for([goal], as_of, view.basis(request))[goal.id]
    return present.goal_json(goal, fig, goal_service.access_of(caller, goal), as_of)


class GoalListView(GoalsView):
    def get(self, request: Request) -> Response:
        caller = self.caller(request)
        as_of, basis = self.as_of(request), self.basis(request)
        statuses = request.query_params.getlist("status") or None
        goals = goal_service.visible_goals(caller, statuses)
        scope = request.query_params.get("scope")
        if scope:
            goals = [g for g in goals if g.scope == scope]
        page: list[m.Goal]
        page, cursor = paginate(goals, request.query_params.get("cursor"))
        figs = figures.figures_for(page, as_of, basis)
        items = [
            present.goal_json(g, figs[g.id], goal_service.access_of(caller, g), as_of) for g in page
        ]
        return Response({"items": items, "next_cursor": cursor})

    @idempotent
    def post(self, request: Request) -> Response:
        data = body(request, CREATE_FIELDS)
        for key in ("target_amount", "planned_monthly", "override_target"):
            if key in data:
                data[key] = money_in(data[key])
        if "emergency_months" in data:
            data["months_multiple"] = data.pop("emergency_months")
        data.pop("target_kind", None)
        goal = goal_service.create_goal(self.caller(request), data)
        return Response(_goal_payload(self, request, goal), status=http.HTTP_201_CREATED)


class GoalDetailView(GoalsView):
    def get(self, request: Request, goal_id: uuid.UUID) -> Response:
        caller = self.caller(request)
        goal = goal_service.get_goal(caller, goal_id, allow_own_only=True)
        as_of = self.as_of(request)
        access = goal_service.access_of(caller, goal)
        fig = None
        if access is policy.Access.FULL:
            fig = figures.figures_for([goal], as_of, self.basis(request))[goal.id]
        response = Response(present.goal_json(goal, fig, access, as_of))
        response["ETag"] = f'"{goal.version}"'
        return response

    def patch(self, request: Request, goal_id: uuid.UUID) -> Response:
        header = request.headers.get("If-Match", "").strip().strip('"')
        if not header:
            raise PreconditionRequired("Send the If-Match header from when you loaded the goal.")
        try:
            version = int(header)
        except ValueError as exc:
            raise Problem("If-Match must be the goal's version.") from exc
        data = body(request, UPDATE_FIELDS)
        for key in ("target_amount", "planned_monthly"):
            if data.get(key) is not None:
                data[key] = money_in(data[key])
        goal = goal_service.update_goal(self.caller(request), goal_id, version, data)
        response = Response(_goal_payload(self, request, goal))
        response["ETag"] = f'"{goal.version}"'
        return response


class ProgressView(GoalsView):
    def get(self, request: Request, goal_id: uuid.UUID) -> Response:
        caller = self.caller(request)
        goal = goal_service.get_goal(caller, goal_id)
        as_of, basis = self.as_of(request), self.basis(request)
        fig = figures.figures_for([goal], as_of, basis)[goal.id]
        target = fig.target.effective
        below = bool(
            goal.status == "achieved" and target is not None and fig.progress.total < target
        )
        return Response(present.progress_json(goal, fig, basis, below))


class ProjectionView(GoalsView):
    def get(self, request: Request, goal_id: uuid.UUID) -> Response:
        result = projections.project(
            self.caller(request), goal_id, self.as_of(request), self.basis(request)
        )
        return Response(present.projection_set_json(result))


class ContributionsView(GoalsView):
    def get(self, request: Request, goal_id: uuid.UUID) -> Response:
        goal, rows, hist, own_only = contributions.for_caller(
            self.caller(request), goal_id, self.as_of(request)
        )
        return Response(present.contributions_json(goal, rows, hist, own_only))


class ReorderView(GoalsView):
    def post(self, request: Request) -> Response:
        data = body(request, {"goal_ids"})
        ids = [_uuid(i, "goal_ids") for i in data.get("goal_ids") or []]
        if not ids:
            raise Problem("List the goals in their new order.")
        goal_service.reorder(self.caller(request), ids)
        return Response(status=http.HTTP_204_NO_CONTENT)


class SourcesView(GoalsView):
    def get(self, request: Request, goal_id: uuid.UUID) -> Response:
        caller = self.caller(request)
        rows = sources.list_sources(caller, goal_id)
        if request.query_params.get("include_ended") not in ("1", "true", "True"):
            rows = [r for r in rows if r.ended_on is None]
        goal = goal_service.get_goal(caller, goal_id)
        fig = figures.figures_for([goal], self.as_of(request), self.basis(request))[goal.id]
        names = {f.source_id: f.label for f in fig.sources}
        return Response([present.goal_source_json(r, names.get(r.id)) for r in rows])

    @idempotent
    def post(self, request: Request, goal_id: uuid.UUID) -> Response:
        data = body(request, {"source_kind", "source_id"})
        source = sources.link(
            self.caller(request), goal_id, str(data.get("source_kind")),
            _uuid(data.get("source_id"), "source_id"),
        )  # fmt: skip
        return Response(present.goal_source_json(source), status=http.HTTP_201_CREATED)


class UnlinkView(GoalsView):
    def post(self, request: Request, goal_id: uuid.UUID, source_id: uuid.UUID) -> Response:
        source = sources.unlink(self.caller(request), goal_id, source_id)
        return Response(present.goal_source_json(source))


def _earmark_payload(view: GoalsView, request: Request, earmark: m.Earmark) -> dict[str, Any]:
    history = list(earmark.changes.order_by("effective_on", "created_at", "id"))
    counted = shortfall = None
    if earmark.ended_on is None:
        goal = earmark.goal
        fig = figures.figures_for([goal], view.as_of(request), view.basis(request))[goal.id]
        row = next((f for f in fig.sources if f.source_id == earmark.id), None)
        if row:  # pragma: no branch - an active earmark always has a row in its goal figures
            counted, shortfall = row.counted, row.shortfall
    return present.earmark_json(earmark, history, counted, shortfall)


class EarmarksView(GoalsView):
    def get(self, request: Request, goal_id: uuid.UUID) -> Response:
        caller = self.caller(request)
        goal = goal_service.get_goal(caller, goal_id, allow_own_only=True)
        mine_only = goal_service.access_of(caller, goal) is not policy.Access.FULL
        qs = m.Earmark.objects.filter(goal=goal, ended_on__isnull=True)
        if mine_only or (not caller.is_owner and goal.scope == "household"):
            qs = qs.filter(member_person_id=caller.person_id)
        return Response(
            [_earmark_payload(self, request, e) for e in qs.order_by("created_on", "id")]
        )

    @idempotent
    def post(self, request: Request, goal_id: uuid.UUID) -> Response:
        data = body(request, {"account_id", "amount", "note"})
        earmark = earmarks.set_earmark(
            self.caller(request), goal_id, _uuid(data.get("account_id"), "account_id"),
            money_in(data.get("amount")), data.get("note"),
        )  # fmt: skip
        return Response(_earmark_payload(self, request, earmark), status=http.HTTP_201_CREATED)


class EarmarkChangeView(GoalsView):
    @idempotent
    def post(self, request: Request, goal_id: uuid.UUID, earmark_id: uuid.UUID) -> Response:
        data = body(request, {"amount_after", "note"})
        earmark = earmarks.change_earmark(
            self.caller(request), goal_id, earmark_id, money_in(data.get("amount_after")),
            data.get("note"),
        )  # fmt: skip
        earmark.refresh_from_db()
        return Response(_earmark_payload(self, request, earmark), status=http.HTTP_201_CREATED)


class AccountEarmarkSummaryView(GoalsView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        caller = self.caller(request)
        as_of = self.as_of(request)
        if sources.person_share("account", account_id, caller.person_id, as_of) <= 0:
            raise GoalNotFound("We couldn't find that account.")
        summary = figures.account_summary(account_id, caller.person_id, as_of, self.basis(request))
        return Response(present.account_summary_json(account_id, summary, as_of))


class EmergencyFundView(GoalsView):
    def get(self, request: Request, goal_id: uuid.UUID) -> Response:
        goal = emergency_fund.ensure_can_see(self.caller(request), goal_id)
        view = emergency_fund.view_of(goal, self.as_of(request))
        return Response(present.emergency_json(goal, view))

    def patch(self, request: Request, goal_id: uuid.UUID) -> Response:
        data = body(request, {"months_multiple", "override_target"})
        if data.get("override_target") is not None:
            data["override_target"] = money_in(data["override_target"])
        goal = emergency_fund.update(self.caller(request), goal_id, data)
        view = emergency_fund.view_of(goal, self.as_of(request))
        return Response(present.emergency_json(goal, view))


class SnapshotsView(GoalsView):
    def get(self, request: Request, goal_id: uuid.UUID) -> Response:
        rows = emergency_fund.snapshots(self.caller(request), goal_id)
        page: list[m.EmergencyFundSnapshot]
        page, cursor = paginate(rows, request.query_params.get("cursor"))
        ordered = sorted(rows, key=lambda s: s.month)
        previous = {s.id: (ordered[i - 1] if i else None) for i, s in enumerate(ordered)}
        return Response(
            {
                "items": [present.snapshot_json(s, previous[s.id]) for s in page],
                "next_cursor": cursor,
            }
        )


class ReturnOverridesView(GoalsView):
    def put(self, request: Request, goal_id: uuid.UUID) -> Response:
        if not isinstance(request.data, list):
            raise Problem("Send a list of {asset_type, annual_rate}.")
        for row in request.data:
            if not isinstance(row, dict) or set(row) - {"asset_type", "annual_rate"}:
                raise Problem("Each override is {asset_type, annual_rate}.")
        saved = projections.replace_overrides(self.caller(request), goal_id, list(request.data))
        return Response(
            [{"asset_type": o.asset_type, "annual_rate": f"{o.annual_rate:f}"} for o in saved]
        )


class SpentView(GoalsView):
    @idempotent
    def post(self, request: Request, goal_id: uuid.UUID) -> Response:
        data = body(request, {"spent_on", "entries"})
        entries = []
        for row in data.get("entries") or []:
            if not isinstance(row, dict) or set(row) - {"entry_id", "amount"}:
                raise Problem("Each entry is {entry_id, amount}.")
            entries.append(
                {"entry_id": row.get("entry_id"), "amount": money_in(row.get("amount"))}
                if row.get("amount") is not None
                else {"entry_id": row.get("entry_id")}
            )
        outcome = completion.spent(
            self.caller(request),
            goal_id,
            parse_date(str(data.get("spent_on")), "spent_on"),
            entries,
        )
        return Response(present.outcome_json(outcome))


class AbandonView(GoalsView):
    @idempotent
    def post(self, request: Request, goal_id: uuid.UUID) -> Response:
        return Response(present.outcome_json(completion.abandon(self.caller(request), goal_id)))


class OutcomeView(GoalsView):
    def get(self, request: Request, goal_id: uuid.UUID) -> Response:
        return Response(present.outcome_json(completion.outcome_of(self.caller(request), goal_id)))


class PromptsView(GoalsView):
    def get(self, request: Request) -> Response:
        rows = sources.prompts(self.caller(request))
        return Response([present.prompt_json(r) for r in rows])


class PromptResolveView(GoalsView):
    def post(self, request: Request, prompt_id: uuid.UUID) -> Response:
        data = body(request, {"resolution"})
        row = sources.resolve_prompt(self.caller(request), prompt_id, str(data.get("resolution")))
        return Response(present.prompt_json(row))


class OverviewView(GoalsView):
    def get(self, request: Request) -> Response:
        result = overview_service.build(
            self.caller(request), self.as_of(request), self.basis(request)
        )
        return Response(present.overview_json(result))


def _settings_json(as_of: Any) -> dict[str, Any]:
    cfg = assumptions.settings()
    return {
        "rates": [
            {"asset_type": r["asset_type"], "annual_rate": r["annual_rate"]}
            for r in assumptions.rates_view(as_of)
        ],
        "default_emergency_months": cfg.default_emergency_months,
        "average_window_months": cfg.average_window_months,
        "min_history_months": cfg.min_history_months,
        "note": "These are planning assumptions, not forecasts of market returns.",
    }


class RateAssumptionsView(GoalsView):
    def get(self, request: Request) -> Response:
        return Response(_settings_json(self.as_of(request)))

    def put(self, request: Request) -> Response:
        data = body(
            request,
            {"rates", "default_emergency_months", "average_window_months", "min_history_months"},
        )
        caller = self.caller(request)
        rates = data.get("rates")
        if rates is not None:
            rows = {}
            for row in rates:
                if not isinstance(row, dict) or set(row) - {"asset_type", "annual_rate"}:
                    raise Problem("Each rate is {asset_type, annual_rate}.")
                if row.get("asset_type") not in ASSET_TYPES:
                    raise Problem("That is not an asset type.")
                rows[row["asset_type"]] = row.get("annual_rate")
            assumptions.update_rates(caller, rows, None)
        settings_values = {k: v for k, v in data.items() if k != "rates"}
        if settings_values:
            assumptions.update_settings(caller, settings_values)
        return Response(_settings_json(self.as_of(request)))
