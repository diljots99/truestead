"""Assets API. Every view is thin: parse, call the application, return (contract: openapi.yaml)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from pfm.assets.api.common import (
    AssetView,
    body,
    day,
    dec,
    need_day,
    need_dec,
    need_uid,
    principal_audit,
    uid,
)
from pfm.assets.application import (
    claims,
    core,
    covers,
    disposal,
    fundings,
    holders,
    queries,
    readings,
    register,
    reminders,
    suggestions,
    valuations,
    values,
    vehicles,
)
from pfm.assets.application import settings as asset_settings
from pfm.assets.infrastructure.models import Asset, PropertyDetails
from pfm.common.api.household import audit_actor, request_actor
from pfm.common.idempotency import idempotent
from pfm.common.problems import Problem

CREATED = status.HTTP_201_CREATED
MONEY_OK = {"amount", "currency"}


def parse_lines(raw: Any) -> list[register.PurchaseInput]:
    out = []
    for item in raw or []:
        if not isinstance(item, dict) or "line_id" not in item:
            raise Problem("Each purchase needs a line_id.")
        out.append(register.PurchaseInput(need_uid(item["line_id"]), dec(item.get("amount"))))
    return out


def parse_components(raw: Any) -> list[tuple[str, Decimal, str | None]]:
    return [(str(c.get("kind")), need_dec(c.get("amount")), c.get("note")) for c in (raw or [])]


def parse_holders(raw: Any) -> holders.RawShares | None:
    if raw is None:
        return None
    return [
        (
            need_uid(h["person_id"]),
            need_dec(h.get("legal_pct")),
            dec(h.get("responsibility_pct")),
        )
        for h in raw
    ]


def query_dict(request: Request) -> dict[str, str]:
    return {k: str(v) for k, v in request.query_params.items()}


class AssetsView(AssetView):
    def get(self, request: Request) -> Response:
        actor = request_actor(request)
        return Response(queries.list_assets(actor, query_dict(request)))

    @idempotent
    def post(self, request: Request) -> Response:
        actor, data = (
            request_actor(request),
            body(
                request,
                {
                    "suggestion_id",
                    "category",
                    "name",
                    "brand",
                    "model",
                    "serial_number",
                    "purchase_date",
                    "seller",
                    "location_note",
                    "capitalise_mode",
                    "lines",
                    "loan_disbursal_entry_id",
                    "owner_cost",
                    "cost_components",
                    "holders",
                    "acquired_for_person_id",
                    "fundings",
                    "document_ids",
                    "notes",
                    "gold_jewellery",
                    "opening_date",
                },
            ),
        )
        new = register.NewAsset(
            mode=data.get("capitalise_mode", ""),
            name=str(data.get("name", "")),
            category=str(data.get("category", "")),
            brand=data.get("brand"),
            model=data.get("model"),
            serial_number=data.get("serial_number"),
            purchase_date=day(data.get("purchase_date")),
            seller=data.get("seller"),
            location_note=data.get("location_note"),
            notes=data.get("notes"),
            purchases=parse_lines(data.get("lines")),
            opening_cost=dec(data.get("owner_cost")),
            opening_date=day(data.get("opening_date")),
            components=parse_components(data.get("cost_components")),
            holders=parse_holders(data.get("holders")),
            acquired_for_person_id=uid(data.get("acquired_for_person_id")),
            gold_jewellery=bool(data.get("gold_jewellery")),
            fundings=[
                (str(f["kind"]), need_uid(f["external_id"])) for f in data.get("fundings", [])
            ],
        )
        asset = register.register(actor, audit_actor(request), new)
        return Response(queries.asset_json(asset, actor, detail=True), status=CREATED)


class AssetDetailView(AssetView):
    def get(self, request: Request, asset_id: uuid.UUID) -> Response:
        return Response(queries.one(request_actor(request), asset_id))

    def patch(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        core.require_owner(actor)
        asset = core.get_asset(actor, asset_id)
        data = body(
            request, {"name", "brand", "model", "serial_number", "seller", "location_note", "notes"}
        )
        for name in ("name", "brand", "model", "seller", "location_note", "notes"):
            if name in data:
                setattr(asset, name, data[name])
        if "serial_number" in data:  # pragma: no branch
            register.seal_serial(asset, data["serial_number"])
        asset.save()
        from pfm.assets.application import audit as audit_log

        audit_log.record(
            audit_actor(request), "record", "asset", asset.id, after={"edited": sorted(data)}
        )
        return Response(queries.asset_json(asset, actor, detail=True))


class PurchasesView(AssetView):
    @idempotent
    def post(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        data = body(request, {"lines", "cost_components"})
        comps = parse_components(data["cost_components"]) if "cost_components" in data else None
        register.add_purchases(
            actor, audit_actor(request), asset, parse_lines(data.get("lines")), comps
        )
        return Response(queries.asset_json(asset, actor, detail=True), status=CREATED)


class HoldersView(AssetView):
    @idempotent
    def post(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        data = body(request, {"effective_from", "reason", "shares"})
        raw = parse_holders(data.get("shares")) or []
        holders.set_holders(
            actor, audit_actor(request), asset, raw, day(data.get("effective_from"))
        )
        return Response({"holders": holders.holders_json(asset)}, status=CREATED)


class FundingsView(AssetView):
    @idempotent
    def post(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        data = body(request, {"kind", "external_id"})
        row = fundings.link(
            actor,
            audit_actor(request),
            asset,
            str(data.get("kind")),
            need_uid(data.get("external_id")),
        )
        return Response(
            {"id": str(row.id), "kind": row.kind, "external_id": str(row.external_id)},
            status=CREATED,
        )


class CandidatesView(AssetView):
    def get(self, request: Request) -> Response:
        return Response(
            {
                "items": queries.purchase_candidates(
                    request_actor(request), request.query_params.get("q")
                )
            }
        )


class ReadingsView(AssetView):
    def post(self, request: Request) -> Response:
        data = body(request, {"document_id", "transaction_total"})
        return Response(
            readings.read(need_uid(data.get("document_id")), dec(data.get("transaction_total")))
        )


class SuggestionsView(AssetView):
    def get(self, request: Request) -> Response:
        rows = suggestions.open_suggestions(request_actor(request))
        return Response({"items": [suggestions.suggestion_json(r) for r in rows]})


class SuggestionDismissView(AssetView):
    def post(self, request: Request, suggestion_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        row = suggestions.dismiss(
            actor, audit_actor(request), suggestions.get(actor, suggestion_id)
        )
        return Response(suggestions.suggestion_json(row))


class SuggestionPrefillView(AssetView):
    def get(self, request: Request, suggestion_id: uuid.UUID) -> Response:
        return Response(suggestions.prefill(suggestions.get(request_actor(request), suggestion_id)))


class MerchantsView(AssetView):
    def get(self, request: Request) -> Response:
        return Response({"items": suggestions.merchants()})


class CoverageView(AssetView):
    def get(self, request: Request) -> Response:
        return Response(queries.coverage_view(request_actor(request), query_dict(request)))


def cover_data(raw: dict[str, Any]) -> dict[str, Any]:
    out = dict(raw)
    for name in ("start_date", "end_date"):
        if name in out:
            out[name] = day(out[name])
    for name in ("cost", "renewal_cost"):
        if name in out:
            out[name] = dec(out[name])
    return out


class CoversView(AssetView):
    def get(self, request: Request, asset_id: uuid.UUID) -> Response:
        asset = core.get_asset(request_actor(request), asset_id)
        return Response({"items": [covers.cover_json(c) for c in covers.covers_of(asset)]})

    @idempotent
    def post(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        data = body(
            request,
            {
                "kind",
                "provider",
                "start_date",
                "end_date",
                "coverage_notes",
                "claim_contact",
                "cost",
                "visits_included",
                "renewal_cost",
                "reminder_lead_days",
                "document_ids",
            },
        )
        cover = covers.create(actor, audit_actor(request), asset, cover_data(data))
        return Response(covers.cover_json(cover), status=CREATED)


class CoverDetailView(AssetView):
    def patch(self, request: Request, cover_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        cover = covers.get_cover(actor, cover_id)
        data = body(
            request,
            {
                "provider",
                "end_date",
                "coverage_notes",
                "claim_contact",
                "reminder_lead_days",
                "state",
                "start_date",
                "cost",
                "renewal_cost",
                "visits_included",
            },
        )
        return Response(
            covers.cover_json(covers.edit(actor, audit_actor(request), cover, cover_data(data)))
        )


class CoverRenewView(AssetView):
    @idempotent
    def post(self, request: Request, cover_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        cover = covers.get_cover(actor, cover_id)
        data = body(request, {"end_date", "cost"})
        new = covers.renew(
            actor,
            audit_actor(request),
            cover,
            need_day(data.get("end_date")),
            data.get("cost"),
        )
        return Response(covers.cover_json(new), status=CREATED)


class CoverPaymentsView(AssetView):
    @idempotent
    def post(self, request: Request, cover_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        cover = covers.get_cover(actor, cover_id)
        data = body(request, {"entry_id", "line_id"})
        row = covers.link_payment(
            actor,
            audit_actor(request),
            cover,
            uid(data.get("entry_id")) or uuid.uuid4(),
            uid(data.get("line_id")),
        )
        return Response({"id": str(row.id), "entry_id": str(row.entry_id)}, status=CREATED)


class CoverVisitsView(AssetView):
    @idempotent
    def post(self, request: Request, cover_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        cover = covers.get_cover(actor, cover_id)
        data = body(request, {"visit_date", "note", "status"})
        row = covers.log_visit(
            actor,
            audit_actor(request),
            cover,
            need_day(data.get("visit_date")),
            data.get("note"),
            data.get("status", "done"),
        )
        return Response({"id": str(row.id), "visits": covers.visits_summary(cover)}, status=CREATED)


class ClaimsView(AssetView):
    def get(self, request: Request, asset_id: uuid.UUID) -> Response:
        asset = core.get_asset(request_actor(request), asset_id)
        return Response({"items": [claims.claim_json(c) for c in claims.claims_of(asset)]})

    @idempotent
    def post(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        data = body(
            request, {"cover_id", "claim_date", "issue", "reference", "cost_borne", "cost_entry_id"}
        )
        data["claim_date"] = day(data.get("claim_date"))
        data["cost_borne"] = dec(data.get("cost_borne"))
        data["cost_entry_id"] = uid(data.get("cost_entry_id"))
        data["cover_id"] = uid(data.get("cover_id"))
        return Response(
            claims.claim_json(claims.create(actor, audit_actor(request), asset, data)),
            status=CREATED,
        )


class ClaimEventsView(AssetView):
    @idempotent
    def post(self, request: Request, claim_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        claim = claims.get_claim(actor, claim_id)
        data = body(request, {"status", "note"})
        claims.add_event(
            actor, audit_actor(request), claim, str(data.get("status")), data.get("note")
        )
        claim.refresh_from_db()
        return Response(claims.claim_json(claim), status=CREATED)


class ValuationsView(AssetView):
    def get(self, request: Request, asset_id: uuid.UUID) -> Response:
        asset = core.get_asset(request_actor(request), asset_id)
        return Response(
            {
                "current": valuations.value_json(valuations.for_asset(asset)),
                "items": [
                    {
                        "id": str(v.id),
                        "value": queries.m(Decimal(v.value)),
                        "method": v.method,
                        "source": v.source,
                        "value_date": v.value_date.isoformat(),
                        "status": v.status,
                    }
                    for v in valuations.history(asset)
                ],
            }
        )

    @idempotent
    def post(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        data = body(request, {"value", "method", "source", "value_date", "document_id"})
        row = valuations.add_valuation(
            actor,
            audit_actor(request),
            asset,
            need_dec(data.get("value")),
            str(data.get("method")),
            str(data.get("source", "")),
            need_day(data.get("value_date")),
            uid(data.get("document_id")),
        )
        return Response(
            {"id": str(row.id), "current": valuations.value_json(valuations.for_asset(asset))},
            status=CREATED,
        )


class BriefView(AssetView):
    def get(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        return Response(
            valuations.research_brief(
                actor, principal_audit(request), core.get_asset(actor, asset_id)
            )
        )


def proposal_json(p: Any) -> dict[str, Any]:
    return {
        "id": str(p.id),
        "asset_id": str(p.asset_id),
        "proposed_value": queries.m(Decimal(p.proposed_value)),
        "method_note": p.method_note,
        "source": p.source,
        "source_date": p.source_date.isoformat(),
        "state": p.state,
        "submitted_by_principal": p.submitted_by_principal,
    }


class ProposalsView(AssetView):
    def get(self, request: Request, asset_id: uuid.UUID) -> Response:
        asset = core.get_asset(request_actor(request), asset_id)
        return Response(
            {"items": [proposal_json(p) for p in asset.proposals.order_by("-created_at")]}
        )

    @idempotent
    def post(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        data = body(request, {"proposed_value", "method_note", "source", "source_date"})
        audit = principal_audit(request)
        row = valuations.submit_proposal(
            audit,
            asset,
            need_dec(data.get("proposed_value")),
            str(data.get("method_note", "")),
            str(data.get("source", "")),
            need_day(data.get("source_date")),
            audit.actor_type,
        )
        return Response(proposal_json(row), status=CREATED)


class ProposalAcceptView(AssetView):
    def post(self, request: Request, proposal_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        row = valuations.get_proposal(actor, proposal_id)
        valuations.accept(actor, principal_audit(request), row)
        row.refresh_from_db()
        return Response(proposal_json(row))


class ProposalRejectView(AssetView):
    def post(self, request: Request, proposal_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        row = valuations.get_proposal(actor, proposal_id)
        valuations.reject(actor, principal_audit(request), row)
        row.refresh_from_db()
        return Response(proposal_json(row))


class VehicleView(AssetView):
    def put(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        data = body(
            request,
            {
                "registration_number",
                "registration_state_code",
                "fuel_type",
                "variant",
                "manufacture_year",
                "odometer_km",
                "odometer_date",
                "insurance_policy_id",
            },
        )
        if "odometer_date" in data:
            data["odometer_date"] = day(data["odometer_date"])
        if "insurance_policy_id" in data:
            data["insurance_policy_id"] = uid(data["insurance_policy_id"])
        return Response(
            vehicles.vehicle_json(vehicles.put_vehicle(actor, audit_actor(request), asset, data))
        )


class PropertyView(AssetView):
    def get(self, request: Request, asset_id: uuid.UUID) -> Response:
        asset = core.get_asset(request_actor(request), asset_id)
        if asset.category != "property":
            raise Problem("Property details belong to a property.", code="wrong_category")
        row = PropertyDetails.objects.filter(asset=asset).first()
        return Response(vehicles.property_json(row or PropertyDetails()))

    def put(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        data = body(
            request,
            {
                "property_type",
                "address",
                "city",
                "locality",
                "pin_code",
                "area_sqft",
                "insurance_policy_id",
                "registry_ref",
                "property_tax_ref",
                "possession_person_ids",
            },
        )
        if "insurance_policy_id" in data:
            data["insurance_policy_id"] = uid(data["insurance_policy_id"])
        return Response(
            vehicles.property_json(vehicles.put_property(actor, audit_actor(request), asset, data))
        )


class PropertySealedView(AssetView):
    def get(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        response = Response(vehicles.reveal_property(actor, audit_actor(request), asset))
        response["Cache-Control"] = "private, no-store"
        return response


class ExpiriesView(AssetView):
    def get(self, request: Request, asset_id: uuid.UUID) -> Response:
        asset = core.get_asset(request_actor(request), asset_id)
        today = core.today()
        return Response(
            {"items": [vehicles.expiry_json(e, today) for e in vehicles.current_expiries(asset)]}
        )

    @idempotent
    def post(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        data = body(
            request, {"kind", "due_date", "reminder_lead_days", "supersedes_id", "document_id"}
        )
        row = vehicles.add_expiry(
            actor,
            audit_actor(request),
            asset,
            str(data.get("kind")),
            need_day(data.get("due_date")),
            data.get("reminder_lead_days"),
            uid(data.get("supersedes_id")),
            uid(data.get("document_id")),
        )
        return Response(vehicles.expiry_json(row, core.today()), status=CREATED)


def disposal_data(data: dict[str, Any]) -> dict[str, Any]:
    out = dict(data)
    out["disposal_date"] = day(data.get("disposal_date"))
    out["proceeds"] = dec(data.get("proceeds"))
    for name in ("proceeds_line_id", "recipient_person_id", "replacement_asset_id"):
        out[name] = uid(data.get(name))
    return out


DISPOSAL_FIELDS = {
    "type",
    "disposal_date",
    "proceeds",
    "proceeds_line_id",
    "recipient_person_id",
    "recipient_text",
    "replacement_asset_id",
    "insurance_claim_note",
}


class DisposalPreviewView(AssetView):
    def post(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        return Response(
            disposal.preview(actor, asset, disposal_data(body(request, DISPOSAL_FIELDS)))
        )


class DisposalView(AssetView):
    @idempotent
    def post(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        row = disposal.dispose(
            actor, audit_actor(request), asset, disposal_data(body(request, DISPOSAL_FIELDS))
        )
        return Response(disposal.disposal_json(row), status=CREATED)

    def delete(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        return Response(
            disposal.disposal_json(disposal.reverse_disposal(actor, audit_actor(request), asset))
        )


class DisposalProceedsView(AssetView):
    @idempotent
    def post(self, request: Request, asset_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        asset = core.get_asset(actor, asset_id)
        data = body(request, {"proceeds_line_id"})
        row = disposal.complete_proceeds(
            actor, audit_actor(request), asset, need_uid(data.get("proceeds_line_id"))
        )
        return Response(disposal.disposal_json(row))


class SettingsView(AssetView):
    def get(self, request: Request) -> Response:
        request_actor(request)
        return Response(asset_settings.settings_json(asset_settings.get_settings()))

    def patch(self, request: Request) -> Response:
        actor = request_actor(request)
        data = body(
            request,
            {
                "capitalisation_threshold",
                "durable_category_ids",
                "warranty_lead_days",
                "amc_lead_days",
                "expiry_lead_days",
                "expiring_window_days",
                "valuation_stale_months",
                "depreciation_rates",
            },
        )
        row = asset_settings.update(actor, audit_actor(request), data)
        return Response(asset_settings.settings_json(row))


class RemindersView(AssetView):
    def get(self, request: Request) -> Response:
        today = core.today()
        start = day(request.query_params.get("from")) or today
        end = day(request.query_params.get("to")) or start.replace(year=start.year + 1)
        return Response({"items": reminders.upcoming(start, end)})


class ValuesView(AssetView):
    def get(self, request: Request) -> Response:
        actor = request_actor(request)
        return Response(
            values.values(
                actor,
                day(request.query_params.get("as_of")),
                request.query_params.get("basis", "responsibility"),
            )
        )


_ = Asset
