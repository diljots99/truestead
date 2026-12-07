"""Tax endpoints (contracts/openapi.yaml). Nothing here files a return, pays tax or contacts the
tax portal (FR-021)."""

from __future__ import annotations

import uuid
from typing import Any

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from pfm.common.api.household import audit_actor
from pfm.common.clock import household_today
from pfm.common.idempotency import idempotent
from pfm.tax.api.base import (
    TaxView,
    as_of,
    body_date,
    cursor_page,
    require_reauth,
    year,
)
from pfm.tax.application import (
    access,
    advance_tax,
    ais,
    deductions,
    errors,
    estimates,
    owner_entries,
    packs,
    payments,
    planning_facts,
    profile,
    rulesets,
    whatif,
)
from pfm.tax.infrastructure.models import Pack, RuleSetDraft, RuleSetVersion


def data(request: Request) -> dict[str, Any]:
    body = request.data
    return body if isinstance(body, dict) else {}


def fy(request: Request) -> int:
    value = year(request)
    assert value is not None
    return value


class YearsView(TaxView):
    def get(self, request: Request) -> Response:
        return Response({"items": rulesets.year_statuses(household_today())})


class ProfileView(TaxView):
    def get(self, request: Request, person_id: uuid.UUID) -> Response:
        return Response(profile.get(self.actor(request), person_id))

    @idempotent
    def put(self, request: Request, person_id: uuid.UUID) -> Response:
        return Response(
            profile.save(self.actor(request), audit_actor(request), person_id, data(request))
        )


class OwnerEntriesView(TaxView):
    def get(self, request: Request, person_id: uuid.UUID) -> Response:
        rows = owner_entries.list_entries(self.actor(request), person_id, fy(request))
        page, nxt = cursor_page(rows, request)
        suggestion = owner_entries.carry_forward_suggestion(person_id, fy(request))
        return Response({"items": page, "next_cursor": nxt, "carry_forward_suggestion": suggestion})

    @idempotent
    def post(self, request: Request, person_id: uuid.UUID) -> Response:
        row = owner_entries.add(self.actor(request), audit_actor(request), person_id, data(request))
        return Response(owner_entries.to_json(row), status=status.HTTP_201_CREATED)


class EstimateView(TaxView):
    def get(self, request: Request, person_id: uuid.UUID) -> Response:
        live = estimates.live(self.actor(request), person_id, fy(request), as_of(request))
        body = dict(live.estimate)
        body.pop("carry_forward", None)
        body.pop("foreign_listing", None)
        return Response(body)


class SourcesView(TaxView):
    def get(self, request: Request, person_id: uuid.UUID, line_id: str) -> Response:
        items = estimates.drill_down(
            self.actor(request), person_id, fy(request), line_id, as_of(request)
        )
        return Response({"items": items})


class SnapshotsView(TaxView):
    def get(self, request: Request, person_id: uuid.UUID) -> Response:
        rows = estimates.list_snapshots(
            self.actor(request), person_id, year(request, required=False)
        )
        page, nxt = cursor_page(rows, request)
        return Response({"items": [estimates.snapshot_json(s) for s in page], "next_cursor": nxt})

    @idempotent
    def post(self, request: Request, person_id: uuid.UUID) -> Response:
        body = data(request)
        if not isinstance(body.get("financial_year"), int):
            raise errors.Invalid("Give the financial year, for example 2026.")
        snap = estimates.save_snapshot(
            self.actor(request),
            audit_actor(request),
            person_id,
            body["financial_year"],
            body.get("label"),
            body_date(body.get("as_of"), "as_of"),
        )
        return Response(estimates.snapshot_json(snap), status=status.HTTP_201_CREATED)


class SnapshotView(TaxView):
    def get(self, request: Request, snapshot_id: uuid.UUID) -> Response:
        return Response(
            estimates.snapshot_json(estimates.get_snapshot(self.actor(request), snapshot_id))
        )


class RefreshPreviewView(TaxView):
    def get(self, request: Request, snapshot_id: uuid.UUID) -> Response:
        snap = estimates.get_snapshot(self.actor(request), snapshot_id)
        return Response(estimates.refresh_preview(self.actor(request), snap))


class RefreshView(TaxView):
    @idempotent
    def post(self, request: Request, snapshot_id: uuid.UUID) -> Response:
        snap = estimates.get_snapshot(self.actor(request), snapshot_id)
        new = estimates.refresh(self.actor(request), audit_actor(request), snap)
        return Response(estimates.snapshot_json(new), status=status.HTTP_201_CREATED)


class DeductionsView(TaxView):
    def get(self, request: Request, person_id: uuid.UUID) -> Response:
        return Response(
            deductions.sections(self.actor(request), person_id, fy(request), as_of(request))
        )


class ClassifyView(TaxView):
    @idempotent
    def post(self, request: Request, person_id: uuid.UUID) -> Response:
        return Response(
            deductions.classify(
                self.actor(request), audit_actor(request), person_id, fy(request), data(request)
            )
        )


class PaidView(TaxView):
    def get(self, request: Request, person_id: uuid.UUID) -> Response:
        live = estimates.live(self.actor(request), person_id, fy(request), as_of(request))
        lower = live.estimate["comparison"]["lower_regime"]
        liability = (live.old if lower == "old" else live.new).total_tax
        lines = payments.paid_lines(person_id, fy(request), live.assembly.tds)
        return Response(payments.paid_json(lines, liability, lower))


class PaymentsView(TaxView):
    @idempotent
    def post(self, request: Request, person_id: uuid.UUID) -> Response:
        row, amount = payments.classify(
            self.actor(request), audit_actor(request), person_id, fy(request), data(request)
        )
        return Response(payments.payment_json(row, amount), status=status.HTTP_201_CREATED)


class AdvanceTaxView(TaxView):
    def get(self, request: Request, person_id: uuid.UUID) -> Response:
        return Response(
            advance_tax.schedule_json(self.actor(request), person_id, fy(request), as_of(request))
        )

    @idempotent
    def post(self, request: Request, person_id: uuid.UUID) -> Response:
        return Response(
            advance_tax.sync_obligations(
                self.actor(request), person_id, fy(request), as_of(request)
            )
        )


class AisImportsView(TaxView):
    def get(self, request: Request, person_id: uuid.UUID) -> Response:
        rows = ais.list_imports(self.actor(request), person_id, year(request, required=False))
        page, nxt = cursor_page(rows, request)
        return Response({"items": [ais.import_json(i) for i in page], "next_cursor": nxt})

    @idempotent
    def post(self, request: Request, person_id: uuid.UUID) -> Response:
        body = data(request)
        try:
            doc, kind, year_ = (
                uuid.UUID(str(body["document_id"])),
                body["kind"],
                int(body["financial_year"]),
            )
        except (KeyError, ValueError, TypeError) as exc:
            raise errors.Invalid(
                "Give the document, whether it is AIS or 26AS, and the year."
            ) from exc
        imp = ais.import_document(
            self.actor(request), audit_actor(request), person_id, doc, kind, year_
        )
        return Response(ais.import_json(imp), status=status.HTTP_201_CREATED)


class ReconciliationView(TaxView):
    def get(self, request: Request, import_id: uuid.UUID) -> Response:
        imp = ais.get_import(self.actor(request), import_id)
        return Response(
            ais.reconciliation(self.actor(request), imp, request.query_params.get("status"))
        )


class AisNoteView(TaxView):
    @idempotent
    def post(self, request: Request, item_id: uuid.UUID) -> Response:
        item = ais.add_note(self.actor(request), audit_actor(request), item_id, data(request))
        return Response(ais.item_json(item))


class WhatIfView(TaxView):
    def post(self, request: Request, person_id: uuid.UUID) -> Response:
        return Response(
            whatif.run(self.actor(request), person_id, fy(request), data(request), as_of(request))
        )


class PacksView(TaxView):
    def get(self, request: Request, person_id: uuid.UUID) -> Response:
        access.require_view(self.actor(request), person_id)
        rows = list(Pack.objects.filter(person_id=person_id).order_by("-created_at", "-id"))
        page, nxt = cursor_page(rows, request)
        return Response({"items": [packs.pack_json(p) for p in page], "next_cursor": nxt})

    @idempotent
    def post(self, request: Request, person_id: uuid.UUID) -> Response:
        from pfm.tax.infrastructure import tasks

        require_reauth(request)
        body = data(request)
        if not isinstance(body.get("financial_year"), int):
            raise errors.Invalid("Give the financial year, for example 2026.")
        actor = self.actor(request)
        pack = packs.request(actor, audit_actor(request), person_id, body["financial_year"], body)
        from pfm.common.tenancy import current_tenant_id

        tasks.build_pack.delay(str(current_tenant_id()), str(pack.id), actor.user_id)
        pack.refresh_from_db()
        return Response(packs.pack_json(pack), status=status.HTTP_202_ACCEPTED)


class PackView(TaxView):
    def get(self, request: Request, pack_id: uuid.UUID) -> Response:
        return Response(packs.pack_json(packs.get_pack(self.actor(request), pack_id)))


class RuleSetsView(TaxView):
    def get(self, request: Request) -> Response:
        qs = RuleSetVersion.objects.order_by("-assessment_year", "-version")
        wanted = year(request, required=False)
        if wanted is not None:
            qs = qs.filter(assessment_year=wanted + 1)
        page, nxt = cursor_page(list(qs), request)
        return Response({"items": [rulesets.version_json(v) for v in page], "next_cursor": nxt})


class RuleSetView(TaxView):
    def get(self, request: Request, rule_set_id: uuid.UUID) -> Response:
        return Response(rulesets.version_json(rulesets.get_version(rule_set_id), full=True))


class RuleSetDiffView(TaxView):
    def get(self, request: Request, rule_set_id: uuid.UUID) -> Response:
        version = rulesets.get_version(rule_set_id)
        against_id = request.query_params.get("against")
        against = rulesets.get_version(uuid.UUID(against_id)) if against_id else None
        return Response({"against": against_id, "changes": rulesets.diff(version, against)})


class DraftsView(TaxView):
    def get(self, request: Request) -> Response:
        access.require_owner(self.actor(request))
        rows = list(RuleSetDraft.objects.order_by("-created_at", "-id"))
        page, nxt = cursor_page(rows, request)
        return Response({"items": [rulesets.draft_json(d) for d in page], "next_cursor": nxt})

    @idempotent
    def post(self, request: Request) -> Response:
        body = data(request)
        if not isinstance(body.get("assessment_year"), int):
            raise errors.Invalid("Give the assessment year, for example 2027.")
        draft = rulesets.submit_draft(
            self.actor(request), audit_actor(request), body["assessment_year"], body.get("content")
        )
        return Response(rulesets.draft_json(draft), status=status.HTTP_201_CREATED)


class DraftCheckView(TaxView):
    def post(self, request: Request, draft_id: uuid.UUID) -> Response:
        draft = rulesets.recheck(self.actor(request), rulesets.get_draft(draft_id))
        return Response(rulesets.draft_json(draft))


class DraftApproveView(TaxView):
    @idempotent
    def post(self, request: Request, draft_id: uuid.UUID) -> Response:
        access.require_owner(self.actor(request))
        require_reauth(request)
        version = rulesets.approve(
            self.actor(request),
            audit_actor(request),
            rulesets.get_draft(draft_id),
            str(data(request).get("change_summary", "")),
        )
        return Response(rulesets.version_json(version, full=True), status=status.HTTP_201_CREATED)


class RevokeView(TaxView):
    @idempotent
    def post(self, request: Request, rule_set_id: uuid.UUID) -> Response:
        version = rulesets.revoke(
            self.actor(request), audit_actor(request), rulesets.get_version(rule_set_id)
        )
        return Response(rulesets.version_json(version))


class CaVerificationView(TaxView):
    @idempotent
    def post(self, request: Request, rule_set_id: uuid.UUID) -> Response:
        body = data(request)
        on = body_date(body.get("verified_on"), "verified_on")
        if on is None:
            raise errors.Invalid("Say when it was verified.")
        row = rulesets.verify_by_ca(
            self.actor(request),
            audit_actor(request),
            rulesets.get_version(rule_set_id),
            str(body.get("verifier_name", "")),
            on,
            body.get("note"),
        )
        return Response(rulesets.ca_json(row), status=status.HTTP_201_CREATED)


class PlanningFactsView(TaxView):
    def get(self, request: Request, person_id: uuid.UUID) -> Response:
        return Response(
            planning_facts.planning_facts(
                self.actor(request), person_id, fy(request), as_of(request)
            )
        )
