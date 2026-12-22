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
from pfm.properties.application import (
    bills,
    deposits,
    late_fees,
    matching,
    meters,
    pnl,
    properties,
    rent,
    rent_receipts,
    running_costs,
    staff,
    tenancies,
    tickets,
)
from pfm.properties.application.errors import (
    AlreadyManaged,
    Conflict,
    NotFound,
    PortUnavailable,
    PropertyError,
)
from pfm.properties.domain.shares import Share
from pfm.properties.infrastructure import crypto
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


def unit_rows(p: m.ManagedProperty) -> list[dict[str, Any]]:
    return [present_unit(u) for u in m.Unit.objects.filter(property=p)]


def tenancy_rows(property_id: uuid.UUID, now: dt.date) -> list[tuple[m.Tenancy, dict[str, Any]]]:
    rows = []
    found = m.Tenancy.objects.filter(unit__property_id=property_id).select_related("unit")
    for t in found.order_by("-start_date"):
        row = present_tenancy(t)
        row["unit_name"] = t.unit.name
        row["arrears_total"] = str(rent.arrears_total(t, now))
        rows.append((t, row))
    return rows


def rent_json(t: m.Tenancy, now: dt.date) -> dict[str, Any]:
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
    return {
        "items": items,
        "arrears": {k: str(v) for k, v in rent.arrears(t, now).items()},
        "advance_held": str(rent.advance_held(t)),
    }


def deposit_json(t: m.Tenancy) -> dict[str, Any]:
    return {"held": str(deposits.held(t)), "currency": t.currency}


def bill_rows(t: m.Tenancy) -> list[dict[str, Any]]:
    return [present_bill(b) for b in m.TenantBill.objects.filter(tenancy=t).order_by("-period")]


def meter_rows(p: m.ManagedProperty) -> list[dict[str, Any]]:
    return [present_meter(x) for x in m.Meter.objects.filter(property=p)]


def ticket_rows(p: m.ManagedProperty) -> list[dict[str, Any]]:
    return [present_ticket(t) for t in m.Ticket.objects.filter(property=p)]


def receipt_rows(t: m.Tenancy) -> list[dict[str, Any]]:
    return [receipt_json(r) for r in rent_receipts.list_for(t)]


class PortfolioView(PropertiesView):
    """Everything the property screens show, in one request.

    The screens used to call six routes per property and four per tenancy, all at once.
    `?property_id=` narrows the answer to one property.
    """

    def get(self, request: Request) -> Response:
        wanted = request.query_params.get("property_id")
        found = (
            [properties.get_property(uid(wanted, "property_id"))]
            if wanted
            else list(m.ManagedProperty.objects.order_by("name"))
        )
        now = today()
        scopes = [
            {
                "property_id": str(p.id),
                "units": unit_rows(p),
                "tenancies": [
                    {
                        **row,
                        "rent": rent_json(t, now),
                        "deposit": deposit_json(t),
                        "receipts": receipt_rows(t),
                        "bills": bill_rows(t),
                    }
                    for t, row in tenancy_rows(p.id, now)
                ],
                "tickets": ticket_rows(p),
                "meters": meter_rows(p),
            }
            for p in found
        ]
        return Response({"properties": [present_property(p) for p in found], "scopes": scopes})


class UnitsView(PropertiesView):
    def get(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        return Response({"items": unit_rows(p)})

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
    def get(self, request: Request, property_id: uuid.UUID) -> Response:
        properties.get_property(property_id)
        return Response({"items": [row for _, row in tenancy_rows(property_id, today())]})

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
        return Response(rent_json(t, today()))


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


class LateFeeRuleView(PropertiesView):
    def get(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        t = tenancies.get_tenancy(tenancy_id)
        return Response([late_fee_json(r) for r in late_fees.history(t)])

    def put(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        t = tenancies.get_tenancy(tenancy_id)
        d = body(request)
        row = late_fees.set_rule(
            audit_actor(request),
            t,
            list(d.get("covers") or []),
            int(d.get("grace_days", 0)),
            str(d.get("basis", "")),
            dec(d.get("value"), "value"),
            day(d.get("applies_from"), "applies_from"),
            dec(d["cap"], "cap") if d.get("cap") else None,
            bool(d.get("active", True)),
        )
        return Response(late_fee_json(row), status=http.HTTP_201_CREATED)


def late_fee_json(r: Any) -> dict[str, Any]:
    return {
        "id": str(r.id),
        "covers": r.covers,
        "grace_days": r.grace_days,
        "basis": r.basis,
        "value": str(r.value),
        "cap": None if r.cap is None else str(r.cap),
        "applies_from": str(r.applies_from),
        "active": r.active,
    }


class DepositView(PropertiesView):
    def get(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        t = tenancies.get_tenancy(tenancy_id)
        return Response(deposit_json(t))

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


# ---- meters, bills, tickets, staff, P&L (T108, T116 to T141, T157)


def _unit_id(raw: Any) -> uuid.UUID | None:
    return uid(raw, "unit_id") if raw else None


METER_DETAILS = meters.DETAIL_FIELDS


def present_meter(x: m.Meter) -> dict[str, Any]:
    return {
        "id": str(x.id),
        "kind": x.kind,
        "utility": x.utility,
        "unit_id": str(x.unit_id) if x.unit_id else None,
        "identifier": crypto.mask(x.identifier_last4),
        "active": x.active,
        "provider": x.provider,
        "office": x.office,
        "name_on_bill": x.name_on_bill,
        "tariff_category": x.tariff_category,
        "sanctioned_load_kw": None if x.sanctioned_load_kw is None else str(x.sanctioned_load_kw),
        "connected_on": None if x.connected_on is None else str(x.connected_on),
        "meter_number": crypto.mask(x.meter_number_last4),
        "previous_identifier": crypto.mask(x.previous_identifier_last4),
        "note": x.note,
    }


class MetersView(PropertiesView):
    def get(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        return Response({"items": meter_rows(p)})

    def post(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        d = body(request)
        x = meters.add_meter(
            audit_actor(request),
            p,
            str(d.get("kind", "")),
            str(d.get("utility", "")),
            _unit_id(d.get("unit_id")),
            d.get("identifier"),
            details={k: v for k, v in d.items() if k in METER_DETAILS},
        )
        return Response({"id": str(x.id)}, status=http.HTTP_201_CREATED)


class MeterView(PropertiesView):
    def patch(self, request: Request, meter_id: uuid.UUID) -> Response:
        meter = meters.get_meter(meter_id)
        d = body(request)
        active = d.get("active")
        if active is not None and not isinstance(active, bool):
            raise Problem("Active must be true or false.")
        x = meters.update_meter(
            audit_actor(request),
            meter,
            {k: v for k, v in d.items() if k in METER_DETAILS},
            active,
        )
        return Response(present_meter(x))


def present_running_cost(x: m.RunningCost) -> dict[str, Any]:
    return {
        "id": str(x.id),
        "unit_id": str(x.unit_id) if x.unit_id else None,
        "kind": x.kind,
        "provider": x.provider,
        "reference": crypto.mask(x.reference_last4),
        "monthly_amount": None if x.monthly_amount is None else str(x.monthly_amount),
        "payer": x.payer,
        "active": x.active,
        "note": x.note,
    }


RUNNING_COST_FIELDS = {"kind", "provider", "reference", "monthly_amount", "payer", "note", "active"}


class RunningCostsView(PropertiesView):
    def get(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        rows = m.RunningCost.objects.filter(property=p).order_by("kind", "created_at")
        return Response({"items": [present_running_cost(x) for x in rows]})

    def post(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        d = body(request)
        data = {k: v for k, v in d.items() if k in RUNNING_COST_FIELDS}
        data["unit_id"] = _unit_id(d.get("unit_id"))
        x = running_costs.add_running_cost(audit_actor(request), p, data)
        return Response(present_running_cost(x), status=http.HTTP_201_CREATED)


class RunningCostView(PropertiesView):
    def patch(self, request: Request, cost_id: uuid.UUID) -> Response:
        row = running_costs.get_running_cost(cost_id)
        d = {k: v for k, v in body(request).items() if k in RUNNING_COST_FIELDS}
        return Response(
            present_running_cost(running_costs.update_running_cost(audit_actor(request), row, d))
        )


class ReadingsView(PropertiesView):
    def post(self, request: Request, meter_id: uuid.UUID) -> Response:
        meter = meters.get_meter(meter_id)
        d = body(request)
        r = meters.record_reading(
            audit_actor(request),
            meter,
            day(d.get("reading_date"), "reading_date"),
            dec(d.get("value"), "value"),
        )
        return Response({"id": str(r.id)}, status=http.HTTP_201_CREATED)


class UtilityBillingView(PropertiesView):
    def post(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        d = body(request)
        run = meters.run_billing(
            audit_actor(request),
            p,
            str(d.get("utility", "")),
            day(d.get("period_start"), "period_start"),
            day(d.get("period_end"), "period_end"),
            flat_rate=dec(d["flat_rate"], "flat_rate") if d.get("flat_rate") else None,
            main_bill_total=dec(d["main_bill_total"], "main_bill_total")
            if d.get("main_bill_total")
            else None,
            dry_run=bool(d.get("dry_run", False)),
        )
        return Response(
            {"rate": str(run.rate), "rate_source": run.rate_source, "lines": run.lines},
            status=http.HTTP_200_OK if d.get("dry_run") else http.HTTP_201_CREATED,
        )


def present_bill(b: m.TenantBill) -> dict[str, Any]:
    return {
        "id": str(b.id),
        "number": b.number,
        "status": b.status,
        "period": str(b.period),
        "total": str(b.total),
        "lines": [
            {
                "kind": x.kind,
                "amount": str(x.amount),
                "description": x.description,
                "computation": x.computation,
            }
            for x in bills.lines_of(b)
        ],
    }


class BillsView(PropertiesView):
    def get(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        t = tenancies.get_tenancy(tenancy_id)
        return Response({"items": bill_rows(t)})

    def post(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        t = tenancies.get_tenancy(tenancy_id)
        b = bills.draft_bill(audit_actor(request), t, day(body(request).get("period"), "period"))
        return Response(present_bill(b), status=http.HTTP_201_CREATED)


class BillIssueView(PropertiesView):
    def post(self, request: Request, bill_id: uuid.UUID) -> Response:
        b = bills.issue(audit_actor(request), bills.get_bill(bill_id), today())
        return Response(present_bill(b))


class BillVoidView(PropertiesView):
    def post(self, request: Request, bill_id: uuid.UUID) -> Response:
        b = bills.void(
            audit_actor(request), bills.get_bill(bill_id), str(body(request).get("reason", ""))
        )
        return Response(present_bill(b))


def present_ticket(t: m.Ticket) -> dict[str, Any]:
    return {
        "id": str(t.id),
        "issue": t.issue,
        "status": t.status,
        "priority": t.priority,
        "cost_bearer": t.cost_bearer,
        "history": t.history,
    }


class TicketsView(PropertiesView):
    def get(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        return Response({"items": ticket_rows(p)})

    def post(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        d = body(request)
        t = tickets.open_ticket(
            audit_actor(request),
            p,
            str(d.get("issue", "")),
            today(),
            str(d.get("priority", "normal")),
            _unit_id(d.get("unit_id")),
            str(d.get("cost_bearer", "owner")),
        )
        return Response(present_ticket(t), status=http.HTTP_201_CREATED)


class TicketDetailView(PropertiesView):
    def get(self, request: Request, ticket_id: uuid.UUID) -> Response:
        return Response(present_ticket(tickets.get_ticket(ticket_id)))


class TicketTransitionView(PropertiesView):
    def post(self, request: Request, ticket_id: uuid.UUID) -> Response:
        d = body(request)
        t = tickets.transition(
            audit_actor(request),
            tickets.get_ticket(ticket_id),
            str(d.get("to", "")),
            today(),
            d.get("note"),
        )
        return Response(present_ticket(t))


class StaffListView(PropertiesView):
    def get(self, request: Request) -> Response:
        items = [
            {
                "id": str(s.id),
                "name": s.name,
                "role": s.role,
                "status": s.status,
                "id_number": crypto.mask(s.id_last4),
                "pay_amount": str(s.pay_amount),
            }
            for s in m.StaffMember.objects.all()
        ]
        return Response({"items": items})

    def post(self, request: Request) -> Response:
        d = body(request)
        s = staff.add_staff(
            audit_actor(request),
            current_tenant().id,
            str(d.get("name", "")),
            str(d.get("role", "")),
            dec(d.get("pay_amount", "0"), "pay_amount"),
            str(d.get("pay_frequency", "monthly")),
            d.get("pay_day"),
            d.get("contact"),
            d.get("id_number"),
        )
        return Response({"id": str(s.id)}, status=http.HTTP_201_CREATED)


class VendorsView(PropertiesView):
    def get(self, request: Request) -> Response:
        items = [
            {
                "id": str(v.id),
                "name": v.name,
                "services": v.services,
                "contact": crypto.mask(v.contact_last4),
            }
            for v in m.Vendor.objects.all()
        ]
        return Response({"items": items})

    def post(self, request: Request) -> Response:
        d = body(request)
        v = staff.add_vendor(
            audit_actor(request),
            current_tenant().id,
            str(d.get("name", "")),
            list(d.get("services", [])),
            d.get("contact"),
        )
        return Response({"id": str(v.id)}, status=http.HTTP_201_CREATED)


class PnlView(PropertiesView):
    def get(self, request: Request, property_id: uuid.UUID) -> Response:
        p = properties.get_property(property_id)
        q = request.query_params
        start, end = pnl.financial_year(today())
        if q.get("from"):
            start = day(q["from"], "from")
        if q.get("to"):
            end = day(q["to"], "to")
        res = pnl.compute(p, start, end, q.get("view", "total"))
        x = res.pnl

        def pct(v: Decimal | None) -> str | None:
            return None if v is None else str(v)

        return Response(
            {
                "label": "Calculation",
                "period": {"from": str(start), "to": str(end)},
                "rental_income": str(x.rental_income),
                "expenses": {k: str(v) for k, v in x.expenses.items()},
                "noi": str(x.noi),
                "loan_interest": str(x.loan_interest),
                "after_interest": str(x.after_interest),
                "gross_yield": pct(x.gross_yield),
                "net_yield": pct(x.net_yield),
                "vacancy_loss": None if x.vacancy_loss is None else str(x.vacancy_loss),
                "unknown": {"yield": x.gross_yield is None, "vacancy_loss": x.vacancy_loss is None},
                "valuation": {
                    "source": res.valuation_source,
                    "as_of": None if res.valuation_as_of is None else str(res.valuation_as_of),
                },
                "by_person": {str(k): str(v.rental_income) for k, v in res.by_person.items()},
            }
        )


def receipt_json(r: Any) -> dict[str, Any]:
    return {
        "document_id": str(r.document_id),
        "number": str(r.number),
        "from": str(r.period_from),
        "to": str(r.period_to),
        "amount": str(r.amount),
    }


class RentReceiptsView(PropertiesView):
    def get(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        t = tenancies.get_tenancy(tenancy_id)
        return Response(receipt_rows(t))

    def post(self, request: Request, tenancy_id: uuid.UUID) -> Response:
        t = tenancies.get_tenancy(tenancy_id)
        d = body(request)
        row = rent_receipts.generate(
            audit_actor(request),
            t,
            day(d.get("from"), "from"),
            day(d.get("to"), "to"),
            today(),
            bool(d.get("include_landlord_pan", False)),
        )
        return Response(receipt_json(row), status=http.HTTP_201_CREATED)
