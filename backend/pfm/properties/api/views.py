"""Owner API for properties, units, shares, tenancies, rent and deposits (contracts/openapi.yaml).

Thin: parse, call a service, present. Money is a decimal string; identifiers are always masked.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from rest_framework import status as http
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, audit_actor, require_owner
from pfm.common.clock import household_today
from pfm.common.problems import Problem
from pfm.identity.application.membership import current_tenant
from pfm.properties.application import deposits, matching, properties, rent, tenancies
from pfm.properties.application.errors import (
    AlreadyManaged,
    Conflict,
    NotFound,
    PortUnavailable,
    PropertyError,
)
from pfm.properties.domain.shares import Share
from pfm.properties.infrastructure import models as m


class Missing(Problem):
    status = 404
    code = "not_found"


class Clash(Problem):
    status = 409
    code = "conflict"


class Unavailable(Problem):
    status = 503
    code = "port_unavailable"


def _translate(exc: PropertyError) -> Problem:
    if isinstance(exc, NotFound):
        return Missing(exc.message)
    if isinstance(exc, (AlreadyManaged, Conflict)):
        return Clash(exc.message, code=exc.code)
    if isinstance(exc, PortUnavailable):
        return Unavailable(exc.message)
    return Problem(exc.message)


def dec(raw: Any, name: str) -> Decimal:
    try:
        return Decimal(str(raw["amount"] if isinstance(raw, dict) else raw))
    except (InvalidOperation, KeyError, TypeError) as exc:
        raise Problem(f"{name} must be an amount.") from exc


def day(raw: Any, name: str) -> dt.date:
    try:
        return dt.date.fromisoformat(str(raw))
    except ValueError as exc:
        raise Problem(f"{name} must be a date like 2026-12-01.") from exc


def uid(raw: Any, name: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(raw))
    except ValueError as exc:
        raise Problem(f"{name} must be an id.") from exc


def body(request: Request) -> dict[str, Any]:
    if not isinstance(request.data, dict):
        raise Problem("Send a JSON object.")
    return request.data


def today() -> dt.date:
    return household_today(current_tenant().time_zone)


class PropertiesView(APIView):
    permission_classes = [IsHouseholdMember]

    def initial(self, request: Request, *a: Any, **kw: Any) -> None:
        super().initial(request, *a, **kw)
        require_owner(request)

    def handle_exception(self, exc: Exception) -> Response:
        if isinstance(exc, PropertyError):
            exc = _translate(exc)
        return super().handle_exception(exc)

    def finalize_response(
        self, request: Request, response: Response, *a: Any, **kw: Any
    ) -> Response:
        response = super().finalize_response(request, response, *a, **kw)
        response["Cache-Control"] = "private, no-store"
        return response


def present_property(p: m.ManagedProperty) -> dict[str, Any]:
    return {
        "id": str(p.id),
        "asset_id": str(p.asset_id),
        "name": p.name,
        "use": p.use,
        "person_in_charge_id": str(p.person_in_charge_id),
        "settings": p.settings,
    }


def present_unit(u: m.Unit) -> dict[str, Any]:
    return {
        "id": str(u.id),
        "name": u.name,
        "type": u.type,
        "area_sqft": None if u.area_sqft is None else str(u.area_sqft),
        "asking_rent": None if u.asking_rent is None else str(u.asking_rent),
        "status": u.status,
    }


def present_tenancy(t: m.Tenancy) -> dict[str, Any]:
    return {
        "id": str(t.id),
        "unit_id": str(t.unit_id),
        "status": t.status,
        "start_date": str(t.start_date),
        "end_date": None if t.end_date is None else str(t.end_date),
        "tenant": tenancies.masked_party(t.primary_tenant),
    }


class PropertyListView(PropertiesView):
    def get(self, request: Request) -> Response:
        rows = m.ManagedProperty.objects.order_by("name")
        return Response({"items": [present_property(p) for p in rows]})

    def post(self, request: Request) -> Response:
        d = body(request)
        p = properties.enable_management(
            audit_actor(request),
            uid(d.get("asset_id"), "asset_id"),
            str(d.get("use", "")),
            uid(d.get("person_in_charge_id"), "person_in_charge_id"),
        )
        return Response(present_property(p), status=http.HTTP_201_CREATED)


class PropertyDetailView(PropertiesView):
    def get(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        out = present_property(p)
        out["occupancy"] = {str(k): v for k, v in properties.occupancy(p, today()).items()}
        return Response(out)

    def patch(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        changes = {k: v for k, v in body(request).items() if k in ("use", "settings")}
        return Response(
            present_property(properties.update_property(audit_actor(request), p, changes))
        )


class UnitsView(PropertiesView):
    def get(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        return Response({"items": [present_unit(u) for u in m.Unit.objects.filter(property=p)]})

    def post(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        d = body(request)
        rent_in = d.get("asking_rent")
        u = properties.add_unit(
            audit_actor(request),
            p,
            str(d.get("name", "")),
            str(d.get("type", "")),
            asking_rent=None if rent_in is None else dec(rent_in, "asking_rent"),
        )
        return Response(present_unit(u), status=http.HTTP_201_CREATED)


class SharesView(PropertiesView):
    def get(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        out = {}
        for kind in ("income", "expense"):
            shares, basis = properties.shares_in_force(p, kind, today())
            out[kind] = {
                "basis": basis,
                "shares": [
                    {"person_id": str(s.person_id), "percent": str(s.percent)} for s in shares
                ],
            }
        return Response(out)

    def put(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        d = body(request)
        shares = [
            Share(uid(s.get("person_id"), "person_id"), dec(s.get("percent"), "percent"))
            for s in d.get("shares", [])
        ]
        properties.set_shares(
            audit_actor(request),
            p,
            str(d.get("kind", "")),
            day(d.get("effective_from"), "effective_from"),
            shares,
            str(d.get("reason", "")),
        )
        return Response(status=http.HTTP_204_NO_CONTENT)


class TenancyCreateView(PropertiesView):
    def post(self, request: Request, property_id: uuid.UUID) -> Response:
        properties.get_property(property_id)
        d = body(request)
        party = d.get("tenant", {})
        t = d.get("term", {})
        data = tenancies.TenancyInput(
            unit_id=uid(d.get("unit_id"), "unit_id"),
            party=tenancies.PartyInput(
                uid(party.get("person_id"), "person_id"),
                str(party.get("name", "")),
                phone=party.get("phone"),
                pan=party.get("pan"),
                id_number=party.get("id_number"),
                vpas=tuple(party.get("vpas", [])),
            ),
            start_date=day(d.get("start_date"), "start_date"),
            end_date=day(d["end_date"], "end_date") if d.get("end_date") else None,
            collection_account_id=uid(d.get("collection_account_id"), "collection_account_id"),
            collecting_person_id=uid(d.get("collecting_person_id"), "collecting_person_id"),
            term=tenancies.TermInput(
                day(t.get("effective_from", d.get("start_date")), "effective_from"),
                dec(t.get("base_rent"), "base_rent"),
                int(t.get("due_day", 1)),
                str(t.get("escalation_kind", "none")),
                None
                if t.get("escalation_value") is None
                else dec(t["escalation_value"], "escalation_value"),
                t.get("escalation_interval_months"),
            ),
            deposit_amount=dec(d.get("deposit_amount", "0"), "deposit_amount"),
            shared=bool(d.get("shared", False)),
        )
        created = tenancies.create_tenancy(audit_actor(request), data, today())
        return Response(present_tenancy(created), status=http.HTTP_201_CREATED)


class TenancyView(PropertiesView):
    def get(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        t = tenancies.get_tenancy(tenancy_id)
        return Response(present_tenancy(t))


class RentView(PropertiesView):
    def get(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        t = tenancies.get_tenancy(tenancy_id)
        now = today()
        items = [
            {
                "id": str(d.id),
                "period": str(d.period),
                "due_date": str(d.due_date),
                "amount": str(d.amount),
                "received": str(d.received),
                "status": d.status,
                "label": "Expected" if d.status == "expected" else d.status,
            }
            for d in rent.dues(t, now)
        ]
        return Response(
            {
                "items": items,
                "arrears": {k: str(v) for k, v in rent.arrears(t, now).items()},
                "advance_held": str(rent.advance_held(t)),
            }
        )


class MatchView(PropertiesView):
    def post(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        rows = matching.match_credit(
            audit_actor(request),
            tenancy_id,
            uid(body(request).get("entry_id"), "entry_id"),
            "owner",
            today(),
        )
        return Response({"allocations": len(rows)}, status=http.HTTP_201_CREATED)


class UnmatchView(PropertiesView):
    def post(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        n = matching.reverse_match(
            audit_actor(request), uid(body(request).get("entry_id"), "entry_id")
        )
        return Response({"reversed": n})


class DepositView(PropertiesView):
    def get(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        t = tenancies.get_tenancy(tenancy_id)
        return Response({"held": str(deposits.held(t)), "currency": t.currency})

    def post(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        t = tenancies.get_tenancy(tenancy_id)
        d = body(request)
        deposits.receive_deposit(
            audit_actor(request),
            t,
            dec(d.get("amount"), "amount"),
            day(d.get("on"), "on"),
            uid(d["entry_id"], "entry_id") if d.get("entry_id") else None,
        )
        return Response({"held": str(deposits.held(t))}, status=http.HTTP_201_CREATED)


class MoveOutView(PropertiesView):
    def post(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        t = tenancies.get_tenancy(tenancy_id)
        d = body(request)
        deds = [
            {"kind": str(x.get("kind")), "amount": str(dec(x.get("amount"), "amount"))}
            for x in d.get("deductions", [])
        ]
        deposits.start_move_out(
            audit_actor(request),
            t,
            day(d.get("moved_out_on"), "moved_out_on"),
            str(d.get("inspection_notes", "")),
            deds,
        )
        return Response(status=http.HTTP_201_CREATED)


class SettleView(PropertiesView):
    def post(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        t = tenancies.get_tenancy(tenancy_id)
        acct = body(request).get("refund_account_id")
        r = deposits.settle(
            audit_actor(request), t, today(), uid(acct, "refund_account_id") if acct else None
        )
        return Response({"refund": str(r.refund), "shortfall": str(r.shortfall)})
