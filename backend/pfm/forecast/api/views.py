"""Forecast API (contracts/openapi.yaml). Thin views: parse, call the application, return.

Every projection response carries `label: "projection"`, the run it came from and its freshness.
Accounts the viewer cannot see never appear, and a household total is shown only to a viewer who
can see every account in it.
"""

from __future__ import annotations

import datetime as dt
from datetime import timedelta
from decimal import Decimal
from typing import Any

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from pfm.common.api.household import audit_actor, require_owner
from pfm.common.clock import get_clock
from pfm.common.idempotency import idempotent
from pfm.common.problems import NotVisible
from pfm.forecast.api import common as c
from pfm.forecast.application import accuracy as accuracy_service
from pfm.forecast.application import planning, runs
from pfm.forecast.application import scenarios as scenario_service
from pfm.forecast.application import settings as settings_service
from pfm.forecast.application.errors import NoForecastYet, RateLimited
from pfm.forecast.domain import engine
from pfm.forecast.domain import income as income_domain
from pfm.forecast.domain import model as m
from pfm.forecast.infrastructure import models

MANUAL_PER_HOUR = 6


# ---------------------------------------------------------------------------- shared shapes


def _item(i: m.Projected) -> dict[str, Any]:
    return {
        "date": i.item_date.isoformat(),
        "account_id": i.account_id,
        "direction": i.direction,
        "name": i.label,
        "amount": c.rng(i.amount, i.low_amount, i.high_amount),
        "exactness": i.exactness,
        "status": i.status,
        "source_kind": i.source_kind,
        "source_ref": i.source_ref,
        "commitment_class": i.commitment_class,
    }


def _flag(row: models.BalanceFlag) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "account_id": str(row.account_id),
        "kind": row.kind,
        "state": row.state,
        "first_breach_date": row.first_breach_date.isoformat(),
        "last_breach_date": row.last_breach_date.isoformat(),
        "shortfall": c.money(row.shortfall),
        "lowest_balance": c.money(row.lowest_balance),
        "threshold": c.money(row.threshold),
        "cause": {
            "source_ref": row.cause_source_ref,
            "name": row.cause_label,
            "amount": c.money(row.cause_amount),
        },
        "surplus_accounts": [
            {"account_id": a["account_id"], "surplus": c.money(Decimal(a["surplus"]))}
            for a in row.surplus_accounts
        ],
        "suggestion": _suggestion(row.suggestion),
        "label": "projection",
        "cleared_at": row.cleared_at.isoformat() if row.cleared_at else None,
    }


def _suggestion(plain: dict[str, Any] | None) -> dict[str, Any] | None:
    """A suggestion is guidance only: the platform never moves money (FR-012)."""
    return None if not plain else {**plain, "label": "guidance"}


def _domain_flag(f: m.Flag) -> dict[str, Any]:
    return {
        "account_id": f.account_id,
        "kind": f.kind,
        "state": "open",
        "first_breach_date": f.first_breach_date.isoformat(),
        "last_breach_date": f.last_breach_date.isoformat(),
        "shortfall": c.money(f.shortfall),
        "lowest_balance": c.money(f.lowest_balance),
        "threshold": c.money(f.threshold),
        "cause": {
            "source_ref": f.cause_source_ref,
            "name": f.cause_label,
            "amount": c.money(f.cause_amount),
        },
        "suggestion": _suggestion(m.to_plain(f.suggestion) if f.suggestion else None),
        "label": "projection",
    }


def _visible_flags(request: Request, state: str | None = "open") -> list[models.BalanceFlag]:
    visible = c.visible_accounts(request)
    rows = models.BalanceFlag.objects.order_by("first_breach_date", "account_id")
    if state:
        rows = rows.filter(state=state)
    return [r for r in rows if str(r.account_id) in visible]


def _balance_rows(
    result: m.Result, request: Request, basis: str, granularity: str | None
) -> list[m.BalanceRow]:
    visible = c.visible_accounts(request)
    total = "total_legal" if basis == "legal" else "total_responsibility"
    whole = c.sees_everything(request, result)
    rows = []
    for r in result.balances:
        if granularity and r.granularity != granularity:
            continue
        if (r.series == "account" and r.account_id in visible) or (r.series == total and whole):
            rows.append(r)
    return rows


def _point(r: m.BalanceRow) -> dict[str, Any]:
    return {
        "date": r.day.isoformat(),
        "granularity": r.granularity,
        "series": r.series,
        "account_id": r.account_id,
        "balance": c.rng(r.expected, r.low, r.high),
        "lowest_in_period": c.money(r.lowest_in_period),
    }


# ---------------------------------------------------------------------------- runs and overview


class OverviewView(c.ForecastView):
    def get(self, request: Request) -> Response:
        _, result, prov = c.load(request)
        whole = c.sees_everything(request, result)
        flags = _visible_flags(request)
        warnings = [
            w
            for w in result.warnings
            if w.account_id is None or w.account_id in c.visible_accounts(request)
        ]
        return Response(
            {
                **prov,
                "horizons": (
                    [
                        {
                            "key": h.key,
                            "date": h.day.isoformat(),
                            **c.rng(h.expected, h.low, h.high),
                        }
                        for h in result.headline
                    ]
                    if whole
                    else []
                ),
                "open_flags": len(flags),
                "flags": [_flag(f) for f in flags],
                "warnings": [m.to_plain(w) for w in warnings],
            }
        )


class RunsView(c.ForecastView):
    def get(self, request: Request) -> Response:
        rows = list(models.ForecastRun.objects.exclude(role="checkpoint").order_by("-computed_at"))
        chunk, more = c.page(rows, request)
        return Response({"results": [_run(r) for r in chunk], "next": more})

    @idempotent
    def post(self, request: Request) -> Response:
        require_owner(request)
        since = get_clock().now() - timedelta(hours=1)
        if models.ForecastRun.objects.filter(trigger="manual", computed_at__gte=since).count() >= (
            MANUAL_PER_HOUR
        ):
            raise RateLimited("You can refresh the forecast up to 6 times an hour. Try later.")
        run = runs.compute("manual")
        code = status.HTTP_202_ACCEPTED if run.role != "failed" else status.HTTP_200_OK
        return Response(_run(run), status=code)


def _run(run: models.ForecastRun) -> dict[str, Any]:
    return {
        "id": str(run.id),
        "role": run.role,
        "trigger": run.trigger,
        "as_of": run.as_of_date.isoformat(),
        "computed_at": run.computed_at.isoformat(),
        "engine_version": run.engine_version,
        "input_hash": run.input_hash,
        "failure_reason": run.failure_reason,
    }


class RunDetailView(c.ForecastView):
    def get(self, request: Request, run_id: str) -> Response:
        row = models.ForecastRun.objects.filter(id=c.uuid_in("runId", run_id)).first()
        if row is None:
            raise NotVisible("No such forecast run.")
        return Response(
            {
                **_run(row),
                "headline": row.headline,
                "replays": row.snapshot is None or runs.matches(row),
            }
        )


# ---------------------------------------------------------------------------- series


class AssumptionsView(c.ForecastView):
    def get(self, request: Request) -> Response:
        _, result, prov = c.load(request)
        return Response({**prov, "assumptions": [m.to_plain(a) for a in result.assumptions]})


class BalancesView(c.ForecastView):
    def get(self, request: Request) -> Response:
        _, result, prov = c.load(request)
        granularity = request.query_params.get("granularity")
        if granularity not in (None, "day", "month_end"):
            raise c.BadRequest("granularity must be day or month_end.")
        rows = _balance_rows(result, request, c.basis_of(request), granularity)
        return Response({**prov, "points": [_point(r) for r in rows]})


class ItemsView(c.ForecastView):
    def get(self, request: Request) -> Response:
        _, result, prov = c.load(request)
        visible = c.visible_accounts(request)
        q = request.query_params
        start = c.date_in("from", q.get("from"), required=False)
        end = c.date_in("to", q.get("to"), required=False)
        rows = [
            i
            for i in (*result.items, *result.unknown_items)
            if i.account_id in visible
            and (start is None or i.item_date >= start)
            and (end is None or i.item_date <= end)
            and (not q.get("account_id") or i.account_id == q["account_id"])
            and (not q.get("source_kind") or i.source_kind == q["source_kind"])
        ]
        rows.sort(key=lambda i: (i.item_date, i.account_id, i.source_ref))
        chunk, more = c.page(rows, request)
        return Response({**prov, "results": [_item(i) for i in chunk], "next": more})


class FlagsView(c.ForecastView):
    def get(self, request: Request) -> Response:
        _, _, prov = c.load(request)
        state = request.query_params.get("state", "open")
        if state not in ("open", "cleared", "all"):
            raise c.BadRequest("state must be open, cleared or all.")
        rows = _visible_flags(request, None if state == "all" else state)
        chunk, more = c.page(rows, request)
        return Response({**prov, "results": [_flag(r) for r in chunk], "next": more})


class FlagDetailView(c.ForecastView):
    def get(self, request: Request, flag_id: str) -> Response:
        row = models.BalanceFlag.objects.filter(id=c.uuid_in("flagId", flag_id)).first()
        if row is None or str(row.account_id) not in c.visible_accounts(request):
            raise NotVisible("No such flag.")
        return Response(_flag(row))


# ---------------------------------------------------------------------------- outputs


class DisposableView(c.ForecastView):
    def get(self, request: Request) -> Response:
        _, result, prov = c.load(request)
        view = request.query_params.get("view") or settings_service.get().disposable_income_view
        if view not in settings_service.VIEWS:
            raise c.BadRequest("view must be actual_month or monthly_equivalent.")
        if not c.sees_everything(request, result):
            return Response({**prov, "view": view, "months": []})
        months = [d for d in result.disposable if d.view == view]
        return Response({**prov, "view": view, "months": [_disposable(d, result) for d in months]})


def _disposable(d: m.DisposableMonth, result: m.Result) -> dict[str, Any]:
    spread = next((s for s in result.savings if s.month == d.month), None)
    low = d.disposable + (spread.savings_low - spread.savings if spread else Decimal(0))
    high = d.disposable + (spread.savings_high - spread.savings if spread else Decimal(0))
    return {
        "month": d.month,
        "income": c.rng(d.income, d.income, d.income),
        "committed": {
            "total": c.money(d.committed),
            "items": [
                {
                    "name": i.label,
                    "source_kind": i.source_kind,
                    "source_ref": i.source_ref,
                    "amount": c.money(i.amount),
                }
                for i in d.committed_items
            ],
        },
        "disposable_income": c.rng(d.disposable, low, high),
        "planned_investing": [{"name": i.label, "amount": c.money(i.amount)} for i in d.investing],
    }


class YearEndView(c.ForecastView):
    def get(self, request: Request) -> Response:
        _, result, prov = c.load(request)
        y = result.year_end
        if y is None or not c.sees_everything(request, result):
            raise NoForecastYet("No year-end figure is available for you yet.")
        total = y.total if y.total is not None else y.projected
        fy = f"{y.fy_end.year - 1}-{str(y.fy_end.year)[2:]}"
        return Response(
            {
                **prov,
                "financial_year": fy,
                "ends_on": y.fy_end.isoformat(),
                "actual_to_date": c.money(y.actual if y.actual is not None else Decimal(0)),
                "projected_remaining": c.rng(y.projected, y.projected_low, y.projected_high),
                "expected_total": c.rng(
                    total,
                    total - y.projected + y.projected_low,
                    total - y.projected + y.projected_high,
                ),
                "basis": c.basis_of(request),
            }
        )


class PositionView(c.ForecastView):
    def get(self, request: Request) -> Response:
        _, result, prov = c.load(request)
        p = result.position
        if p is None or not c.sees_everything(request, result):
            raise NoForecastYet("No six-month position is available for you yet.")
        worth = p.net_worth
        body: dict[str, Any] = {
            **prov,
            "on": p.horizon.isoformat(),
            "net_worth": c.rng(
                worth if worth is not None else p.liquid_money,
                p.net_worth_low if p.net_worth_low is not None else p.liquid_money,
                p.net_worth_high if p.net_worth_high is not None else p.liquid_money,
            ),
            "liquid_money": c.rng(p.liquid_money, p.liquid_money, p.liquid_money),
            "loan_outstanding": c.money(
                p.loan_outstanding if p.loan_outstanding is not None else Decimal(0)
            ),
            "assumptions": [m.to_plain(a) for a in result.assumptions],
        }
        return Response(body)


# ---------------------------------------------------------------------------- income


class IncomeStatusView(c.ForecastView):
    def get(self, request: Request) -> Response:
        run, result, prov = c.load(request)
        visible = c.visible_accounts(request)
        rows = [
            i
            for i in result.items
            if i.direction == "in" and (i.is_salary or i.source_kind == "recurring")
        ]
        expected = [
            {
                "name": i.label,
                "account_id": i.account_id,
                "expected_date": i.item_date.isoformat(),
                "amount": c.rng(i.amount, i.low_amount, i.high_amount),
                "status": "late" if i.status in ("late", "overdue") else "expected",
                "source_kind": i.source_kind,
                "owner_entered": i.source_kind == "owner_planned",
            }
            for i in rows
            if i.account_id in visible
        ]
        effects = []
        late = [i for i in income_domain.late_income(result) if i.account_id in visible]
        snapshot, params = runs.snapshot_of(run)
        delayed = income_domain.delayed_snapshot(snapshot, params) if late else None
        if delayed is not None:
            sens = income_domain.sensitivity(result, engine.build_forecast(delayed, params))
            arrival = snapshot.as_of + dt.timedelta(days=params.late_income_sensitivity_days)
            effects.append(
                {
                    "income_name": ", ".join(sens["late_items"]),
                    "assumed_arrival": arrival.isoformat(),
                    "balance_difference_by_horizon": [
                        {"key": h["key"], "difference": c.money(h["difference"])}
                        for h in sens["horizons"]
                    ],
                    "new_flags": [_domain_flag(f) for f in sens["new_flags"]],
                }
            )
        return Response({**prov, "expected": expected, "late_effects": effects})


def _proposal_out(row: models.IncomeProposal) -> dict[str, Any]:
    j = planning.proposal_json(row)
    for key in ("proposed_amount", "range_low", "range_high"):
        j[key] = c.money(Decimal(j[key]))
    return j


class ProposalsView(c.ForecastView):
    def get(self, request: Request) -> Response:
        rows = planning.sync_proposals()
        return Response({"results": [_proposal_out(r) for r in rows]})


def _confirm_body(body: dict[str, Any]) -> dict[str, Any]:
    out = dict(body)
    if "amount" in out:
        out["amount"] = c.amount_in(out["amount"])
    return out


class ProposalConfirmView(c.ForecastView):
    @idempotent
    def post(self, request: Request, proposal_id: str) -> Response:
        require_owner(request)
        body = c.check_fields(request.data or {}, {"amount", "day_of_month", "role"})
        row = planning.confirm_proposal(
            c.uuid_in("id", proposal_id), audit_actor(request), _confirm_body(body)
        )
        return Response(_proposal_out(row))


class ProposalDismissView(c.ForecastView):
    @idempotent
    def post(self, request: Request, proposal_id: str) -> Response:
        require_owner(request)
        row = planning.dismiss_proposal(c.uuid_in("id", proposal_id), audit_actor(request))
        return Response(_proposal_out(row))


# ---------------------------------------------------------------------------- spending


class SpendingView(c.ForecastView):
    def get(self, request: Request) -> Response:
        _, result, prov = c.load(request)
        if not c.sees_everything(request, result):
            return Response({**prov, "estimates": [], "outliers": [], "months_used": 0})
        estimates = [
            {
                "category_id": s.category_id,
                "funding": s.funding,
                "months_used": s.months_used,
                "typical_monthly": c.money(s.typical_monthly),
                "low_monthly": c.money(s.low_monthly),
                "high_monthly": c.money(s.high_monthly),
            }
            for s in result.spending
        ]
        snapshot, params = runs.snapshot_of(runs.current())
        by_id = {e.entry_id: e for e in snapshot.spend_entries}
        outliers = []
        for s in result.spending:
            for flagged, included in (
                (s.outlier_entry_ids, False),
                (s.included_outlier_entry_ids, True),
            ):
                for entry_id in flagged:
                    e = by_id[entry_id]
                    outliers.append(
                        {
                            "entry_id": entry_id,
                            "date": e.date.isoformat(),
                            "category_id": e.category_id,
                            "amount": c.money(e.amount),
                            "included": included,
                        }
                    )
        return Response(
            {
                **prov,
                "method": (
                    f"Median of the last {params.spend_history_months} complete months per "
                    f"category, one-off items above {params.outlier_multiple} times the category "
                    "median left out"
                ),
                "months_used": max((s.months_used for s in result.spending), default=0),
                "estimates": estimates,
                "outliers": outliers,
            }
        )


class OutlierDecisionView(c.ForecastView):
    @idempotent
    def put(self, request: Request, entry_id: str) -> Response:
        require_owner(request)
        body = c.check_fields(request.data, {"include"}, {"include"})
        if not isinstance(body["include"], bool):
            raise c.BadRequest("include must be true or false.")
        row = planning.decide_outlier(
            c.uuid_in("entryId", entry_id), body["include"], audit_actor(request)
        )
        return Response({"entry_id": str(row.entry_id), "include": row.include})


# ---------------------------------------------------------------------------- minimums


def _minimum(row: models.AccountMinimum) -> dict[str, Any]:
    return {
        "account_id": str(row.account_id),
        "minimum": c.money(row.minimum),
        "effective_from": row.effective_from.isoformat(),
    }


class MinimumsView(c.ForecastView):
    def get(self, request: Request) -> Response:
        visible = c.visible_accounts(request)
        rows = [r for r in planning.list_minimums() if str(r.account_id) in visible]
        return Response({"results": [_minimum(r) for r in rows]})


class MinimumDetailView(c.ForecastView):
    @idempotent
    def put(self, request: Request, account_id: str) -> Response:
        require_owner(request)
        body = c.check_fields(request.data, {"minimum", "effective_from"}, {"minimum"})
        effective = c.date_in("effective_from", body.get("effective_from"), required=False)
        row = planning.set_minimum(
            c.uuid_in("accountId", account_id),
            c.amount_in(body["minimum"]),
            effective or get_clock().now().date(),
            audit_actor(request),
        )
        return Response(_minimum(row))


# ---------------------------------------------------------------------------- planned items

PLANNED_FIELDS = {
    "name", "direction", "account_id", "amount", "low_amount", "high_amount", "source_kind",
    "commitment_class", "recurrence", "first_date", "end_date", "state",
}  # fmt: skip


def _planned_body(body: dict[str, Any]) -> dict[str, Any]:
    data = dict(body)
    for key in ("amount", "low_amount", "high_amount"):
        if key in data:
            data[key] = c.amount_in(data[key])
    if "first_date" in data:
        data["first_date"] = c.date_in("first_date", data["first_date"])
    if "end_date" in data:
        data["end_date"] = c.date_in("end_date", data["end_date"], required=False)
    return data


def _planned_out(row: models.PlannedItem) -> dict[str, Any]:
    j = planning.planned_json(row)
    for key in ("amount", "low_amount", "high_amount", "expense_amount"):
        j[key] = c.money(j[key]) if j[key] is not None else None
    j["label"] = "projection"
    return j


class PlannedItemsView(c.ForecastView):
    def get(self, request: Request) -> Response:
        visible = c.visible_accounts(request)
        rows = [
            r
            for r in models.PlannedItem.objects.filter(scenario__isnull=True).order_by("first_date")
            if str(r.account_id) in visible
        ]
        chunk, more = c.page(rows, request)
        return Response({"results": [_planned_out(r) for r in chunk], "next": more})

    @idempotent
    def post(self, request: Request) -> Response:
        require_owner(request)
        body = c.check_fields(
            request.data,
            PLANNED_FIELDS,
            {"name", "direction", "account_id", "amount", "recurrence", "first_date"},
        )
        row = planning.create_planned(_planned_body(body), audit_actor(request))
        return Response(_planned_out(row), status=status.HTTP_201_CREATED)


class PlannedItemDetailView(c.ForecastView):
    @idempotent
    def patch(self, request: Request, item_id: str) -> Response:
        require_owner(request)
        row = models.PlannedItem.objects.filter(
            id=c.uuid_in("itemId", item_id), scenario__isnull=True
        ).first()
        if row is None:
            raise NotVisible("No such planned item.")
        body = c.check_fields(request.data, PLANNED_FIELDS)
        return Response(
            _planned_out(planning.update_planned(row, _planned_body(body), audit_actor(request)))
        )


# ---------------------------------------------------------------------------- scenarios


def _scenario(row: models.Scenario) -> dict[str, Any]:
    return {**scenario_service.scenario_json(row), "label": "scenario"}


def _scenario_detail(row: models.Scenario) -> dict[str, Any]:
    run = runs.current() if models.ForecastRun.objects.filter(role="current").exists() else None
    stored = {o.id for o in row.overrides.all()}
    missing: set[str] = set()
    if run is not None and run.snapshot is not None:
        snapshot, _ = runs.snapshot_of(run)
        _, gone = scenario_service.build(row, snapshot)
        missing = set(gone)
    return {
        **_scenario(row),
        "planned_items": [_planned_out(p) for p in row.planned_items.order_by("first_date")],
        "overrides": [
            {**scenario_service.override_json(o), "applies": str(o.id) not in missing}
            for o in row.overrides.order_by("created_at")
            if o.id in stored
        ],
    }


class ScenariosView(c.ForecastView):
    def get(self, request: Request) -> Response:
        state = request.query_params.get("state", "active")
        if state not in ("active", "archived"):
            raise c.BadRequest("state must be active or archived.")
        return Response({"results": [_scenario(s) for s in scenario_service.list_scenarios(state)]})

    @idempotent
    def post(self, request: Request) -> Response:
        require_owner(request)
        body = c.check_fields(request.data, {"name", "note", "state"}, {"name"})
        row = scenario_service.create(body["name"], body.get("note"), audit_actor(request))
        return Response(_scenario(row), status=status.HTTP_201_CREATED)


class ScenarioDetailView(c.ForecastView):
    def get(self, request: Request, scenario_id: str) -> Response:
        row = scenario_service.get(c.uuid_in("scenarioId", scenario_id))
        return Response(_scenario_detail(row))

    @idempotent
    def patch(self, request: Request, scenario_id: str) -> Response:
        require_owner(request)
        row = scenario_service.get(c.uuid_in("scenarioId", scenario_id))
        body = c.check_fields(request.data, {"name", "note", "state"})
        return Response(_scenario(scenario_service.update(row, body, audit_actor(request))))


class ScenarioPlannedView(c.ForecastView):
    @idempotent
    def post(self, request: Request, scenario_id: str) -> Response:
        require_owner(request)
        scenario = scenario_service.get(c.uuid_in("scenarioId", scenario_id))
        body = c.check_fields(
            request.data,
            PLANNED_FIELDS,
            {"name", "direction", "account_id", "amount", "recurrence", "first_date"},
        )
        row = planning.create_planned(_planned_body(body), audit_actor(request), scenario)
        return Response(_planned_out(row), status=status.HTTP_201_CREATED)


class ScenarioOverridesView(c.ForecastView):
    @idempotent
    def post(self, request: Request, scenario_id: str) -> Response:
        require_owner(request)
        scenario = scenario_service.get(c.uuid_in("scenarioId", scenario_id))
        body = c.check_fields(
            request.data,
            {"kind", "source_ref", "from_date", "to_date", "new_amount", "shift_days"},
            {"kind", "source_ref"},
        )
        data = dict(body)
        data["from_date"] = c.date_in("from_date", data.get("from_date"))
        data["to_date"] = c.date_in("to_date", data.get("to_date"), required=False)
        if "new_amount" in data:
            data["new_amount"] = c.amount_in(data["new_amount"])
        row = scenario_service.add_override(scenario, data, audit_actor(request))
        return Response(
            {**scenario_service.override_json(row), "applies": True},
            status=status.HTTP_201_CREATED,
        )


class ScenarioOverrideDetailView(c.ForecastView):
    def delete(self, request: Request, scenario_id: str, override_id: str) -> Response:
        require_owner(request)
        scenario = scenario_service.get(c.uuid_in("scenarioId", scenario_id))
        scenario_service.delete_override(
            scenario, c.uuid_in("overrideId", override_id), audit_actor(request)
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ScenarioComparisonView(c.ForecastView):
    def get(self, request: Request, scenario_id: str) -> Response:
        scenario = scenario_service.get(c.uuid_in("scenarioId", scenario_id))
        out = scenario_service.comparison(scenario)
        run = out["run"]
        visible = c.visible_accounts(request)
        whole = c.sees_everything(request, out["result"])
        diff = out["diff"]
        body: dict[str, Any] = {
            **c.provenance(run),
            "scenario_id": str(scenario.id),
            "base_unchanged": True,
            "label": "scenario",
            "not_applying": out["not_applying"],
            "horizons": [],
            "series": [],
            "new_flags": [_domain_flag(f) for f in diff["new_flags"] if f.account_id in visible],
            "cleared_flags": [
                _domain_flag(f) for f in diff["cleared_flags"] if f.account_id in visible
            ],
        }
        if whole:
            base_h = {h.key: h for h in runs.replay(run).headline}
            scen_h = {h.key: h for h in out["result"].headline}
            body["horizons"] = [
                {
                    "key": h["key"],
                    "base": c.rng(h["base"], base_h[h["key"]].low, base_h[h["key"]].high),
                    "scenario": c.rng(h["scenario"], scen_h[h["key"]].low, scen_h[h["key"]].high),
                    "difference": c.money(h["difference"]),
                }
                for h in diff["horizons"]
            ]
            body["series"] = [
                {
                    "day": d["day"].isoformat(),
                    "base": c.money(d["base"]),
                    "scenario": c.money(d["scenario"]),
                    "difference": c.money(d["difference"]),
                }
                for d in diff["days"]
            ]
        return Response(body)


# ---------------------------------------------------------------------------- accuracy


class AccuracyView(c.ForecastView):
    def get(self, request: Request) -> Response:
        s = accuracy_service.summary()
        enough = bool(s["enough"])
        body: dict[str, Any] = {
            "label": "projection",
            "comparisons": s["measured"],
            "enough_history": enough,
            "message": None if enough else "Not enough history yet",
        }
        if enough:
            body["typical_error"] = c.money(s["median_abs_error"])
            pct = s["median_abs_pct"]
            body["typical_error_pct"] = None if pct is None else format(pct, "f")
            body["within_range_share"] = format(s["share_within_range"], "f")
        return Response(body)


class AccuracyRecordsView(c.ForecastView):
    def get(self, request: Request) -> Response:
        rows = accuracy_service.records()
        chunk, more = c.page(rows, request)
        return Response({"results": [_record(r) for r in chunk], "next": more})


def _record(r: models.AccuracyRecord) -> dict[str, Any]:
    meas = getattr(r, "measurement", None)
    return {
        "id": str(r.id),
        "made_on": r.made_on.isoformat(),
        "due_on": r.due_on.isoformat(),
        "projected": c.rng(r.projected_total, r.projected_low, r.projected_high),
        "actual": c.money(meas.actual_total) if meas and meas.actual_total is not None else None,
        "error": c.money(meas.error) if meas and meas.error is not None else None,
        "error_pct": format(meas.error_pct, "f") if meas and meas.error_pct is not None else None,
        "within_range": meas.within_range if meas else None,
        "status": meas.status if meas else "pending",
        "reason": meas.reason if meas else None,
        "causes": accuracy_service.causes(r),
    }


# ---------------------------------------------------------------------------- settings

SETTING_FIELDS = set(settings_service.FIELDS)


class SettingsView(c.ForecastView):
    def get(self, request: Request) -> Response:
        return Response(settings_service.as_dict(settings_service.get()))

    def put(self, request: Request) -> Response:
        require_owner(request)
        body = c.check_fields(request.data, SETTING_FIELDS)
        row = settings_service.update(body, audit_actor(request))
        return Response(settings_service.as_dict(row))
