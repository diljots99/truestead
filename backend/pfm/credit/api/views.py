"""Credit endpoints (contracts/openapi.yaml). Thin: validate, call the application layer, return.

There is no grant endpoint, no endpoint that files a dispute with a bureau, and none that changes a
platform record (FR-004, FR-016, Principle VI).
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from rest_framework import status
from rest_framework.request import Request

from pfm.common.api.household import audit_actor
from pfm.common.idempotency import idempotent
from pfm.credit.api import serializers as sz
from pfm.credit.api.base import CreditView, page, require_reauth
from pfm.credit.api.base import JsonResponse as Response
from pfm.credit.application import (
    accounts,
    crosscheck,
    details,
    disputes,
    enquiries,
    external_use,
    flags,
    history,
    present,
    reports,
    settings,
    suggestions,
)

NO_STORE = {"Cache-Control": "no-store"}


def body(serializer_class: Any, request: Request, **kw: Any) -> dict[str, Any]:
    ser = serializer_class(data=request.data, **kw)
    ser.is_valid(raise_exception=True)
    return dict(ser.validated_data)


def _uuid(request: Request, name: str) -> uuid.UUID | None:
    raw = request.query_params.get(name)
    return uuid.UUID(raw) if raw else None


def _date(request: Request, name: str) -> dt.date | None:
    raw = request.query_params.get(name)
    return dt.date.fromisoformat(raw) if raw else None


class OverviewView(CreditView):
    def get(self, request: Request) -> Response:
        return Response(present.overview(self.actor(request)))


class ReportsView(CreditView):
    def get(self, request: Request) -> Response:
        rows = reports.list_for(
            self.actor(request),
            member_id=_uuid(request, "member_id"),
            bureau=request.query_params.get("bureau"),
            state=request.query_params.get("state"),
        )
        return Response(page([present.report(r) for r in rows], request))

    @idempotent
    def post(self, request: Request) -> Response:
        data = body(sz.ReportCreate, request)
        row = reports.create(
            self.actor(request),
            audit_actor(request),
            data["document_id"],
            data["member_id"],
            data.get("bureau"),
        )
        return Response(present.report(row), status=status.HTTP_202_ACCEPTED)


class ReportView(CreditView):
    def get(self, request: Request, report_id: uuid.UUID) -> Response:
        return Response(present.report_detail(reports.get(self.actor(request), report_id)))


class ReassignView(CreditView):
    @idempotent
    def post(self, request: Request, report_id: uuid.UUID) -> Response:
        row = reports.reassign(
            self.actor(request),
            audit_actor(request),
            report_id,
            body(sz.Reassign, request)["member_id"],
        )
        return Response(present.report(row))


class RerunView(CreditView):
    @idempotent
    def post(self, request: Request, report_id: uuid.UUID) -> Response:
        row = reports.rerun(self.actor(request), audit_actor(request), report_id)
        return Response(present.report(row), status=status.HTTP_202_ACCEPTED)


class RecheckView(CreditView):
    def post(self, request: Request, report_id: uuid.UUID) -> Response:
        report = reports.get(self.actor(request), report_id)
        result = crosscheck.run(report, audit_actor(request))
        return Response(
            {
                "flags_created": result.flags_created,
                "flags_cleared": result.flags_cleared,
                "flags_unchanged": result.flags_unchanged,
            }
        )


class PersonalDetailsView(CreditView):
    def get(self, request: Request, report_id: uuid.UUID) -> Response:
        return Response(details.masked(self.actor(request), report_id))


class RevealView(CreditView):
    def post(self, request: Request, report_id: uuid.UUID) -> Response:
        require_reauth(request)
        rows = details.reveal(
            self.actor(request),
            audit_actor(request),
            report_id,
            body(sz.RevealIn, request)["kinds"],
        )
        return Response(rows, headers=NO_STORE)


class ExternalPreviewView(CreditView):
    @idempotent
    def post(self, request: Request, report_id: uuid.UUID) -> Response:
        data = body(sz.ExternalPreviewIn, request)
        return Response(external_use.preview(self.actor(request), report_id, data["destination"]))


class ExternalSubmissionsView(CreditView):
    @idempotent
    def post(self, request: Request, report_id: uuid.UUID) -> Response:
        data = body(sz.ExternalSubmitIn, request)
        new_id = external_use.submit(
            self.actor(request), audit_actor(request), report_id, data["sample_hash"]
        )
        return Response({"submission_id": new_id}, status=status.HTTP_202_ACCEPTED)


class ReportAccountsView(CreditView):
    def get(self, request: Request, report_id: uuid.UUID) -> Response:
        actor = self.actor(request)
        report = reports.get(actor, report_id)
        data = accounts.view(actor, report, request.query_params.get("match_state"))
        return Response(
            {
                "accounts": [present.account(a) for a in data["accounts"]],
                "guarantee_obligations": [
                    present.account(a) for a in data["guarantee_obligations"]
                ],
                "not_on_report": data["not_on_report"],
            }
        )


class AccountView(CreditView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        acct = accounts.get(self.actor(request), account_id)
        return Response(present.account_detail(acct, present.platform_comparison(acct)))


class BureauComparisonView(CreditView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        data = accounts.bureau_comparison(self.actor(request), account_id)
        data["entries"] = [
            {
                **e,
                "current_balance": present.money(e["current_balance"]),
                "credit_limit": present.money(e["credit_limit"]),
            }
            for e in data["entries"]
        ]
        return Response(data)


class CandidatesView(CreditView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        rows = accounts.candidates(self.actor(request), account_id)
        return Response(
            [
                {
                    "record": {"kind": c.kind, "id": c.id},
                    "display_name": c.display_name,
                    "last4": c.last4,
                    "open_date": c.open_date,
                    "sanctioned_amount_or_limit": present.money(c.amount),
                    "status": "closed" if c.closed else "open",
                }
                for c in rows
            ]
        )


class LinkView(CreditView):
    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        data = body(sz.LinkIn, request)
        ref = {"kind": data["record"]["kind"], "id": str(data["record"]["id"])}
        acct = accounts.link(
            self.actor(request),
            audit_actor(request),
            account_id,
            ref,
            data["remember_lender_alias"],
        )
        return Response(present.account_detail(acct, present.platform_comparison(acct)))


class NotMineView(CreditView):
    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        row = accounts.not_mine(
            self.actor(request), audit_actor(request), account_id, body(sz.DisputeFields, request)
        )
        return Response(present.dispute(row), status=status.HTTP_201_CREATED)


class ExpectedAbsentView(CreditView):
    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        acct = accounts.expected_absent(self.actor(request), audit_actor(request), account_id)
        return Response(present.account_detail(acct, present.platform_comparison(acct)))


class PrefillView(CreditView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        return Response(accounts.prefill(self.actor(request), account_id))


class ReportEnquiriesView(CreditView):
    def get(self, request: Request, report_id: uuid.UUID) -> Response:
        return Response(
            [present.enquiry(e) for e in enquiries.for_report(self.actor(request), report_id)]
        )


class EnquiriesView(CreditView):
    def get(self, request: Request) -> Response:
        rows = enquiries.list_for(
            self.actor(request), _uuid(request, "member_id"), request.query_params.get("recognised")
        )
        return Response(page([present.enquiry(e) for e in rows], request))


class EnquiryMarkView(CreditView):
    def put(self, request: Request, enquiry_id: uuid.UUID) -> Response:
        row = enquiries.mark(
            self.actor(request),
            audit_actor(request),
            enquiry_id,
            body(sz.MarkIn, request)["recognised"],
        )
        return Response(present.enquiry(row))


class FlagsView(CreditView):
    def get(self, request: Request) -> Response:
        rows = flags.list_for(
            self.actor(request),
            member_id=_uuid(request, "member_id"),
            report_id=_uuid(request, "report_id"),
            kind=request.query_params.get("kind"),
            state=request.query_params.get("state"),
        )
        return Response(page([present.flag(f) for f in rows], request))


class FlagView(CreditView):
    def get(self, request: Request, flag_id: uuid.UUID) -> Response:
        return Response(present.flag(flags.get(self.actor(request), flag_id)))

    def patch(self, request: Request, flag_id: uuid.UUID) -> Response:
        data = body(sz.FlagPatch, request)
        row = flags.set_state(
            self.actor(request), audit_actor(request), flag_id, data["state"], data.get("reason")
        )
        return Response(present.flag(row))


class HistoryView(CreditView):
    def get(self, request: Request) -> Response:
        series = history.history(
            self.actor(request),
            _uuid(request, "member_id"),
            _date(request, "from"),
            _date(request, "to"),
        )
        return Response(
            {
                "series": [
                    {
                        "member_id": s["member_id"],
                        "bureau": s["bureau"],
                        "scale_min": s["scale_min"],
                        "scale_max": s["scale_max"],
                        "latest_report_age_days": s["latest_report_age_days"],
                        "refresh_overdue": s["refresh_overdue"],
                        "points": [
                            {
                                "report_id": r.id,
                                "report_date": r.report_date,
                                "score": present.score(r),
                            }
                            for r in s["points"]
                        ],
                    }
                    for s in series
                ]
            }
        )


class DifferencesView(CreditView):
    def get(self, request: Request) -> Response:
        newer = _uuid(request, "newer_report_id")
        if newer is None:
            return Response({"title": "newer_report_id is required", "status": 422}, status=422)
        data = history.differences(self.actor(request), newer)
        data["items"] = [
            {
                "kind": i.kind,
                "description": i.description,
                "report_account_id": i.account_id,
                "before": i.before,
                "after": i.after,
            }
            for i in data["items"]
        ]
        return Response(data)


class DisputesView(CreditView):
    def get(self, request: Request) -> Response:
        rows = disputes.list_for(
            self.actor(request), request.query_params.get("status"), _uuid(request, "member_id")
        )
        return Response(page([present.dispute(d) for d in rows], request))

    @idempotent
    def post(self, request: Request) -> Response:
        row = disputes.create(
            self.actor(request), audit_actor(request), body(sz.DisputeCreate, request)
        )
        return Response(present.dispute(row), status=status.HTTP_201_CREATED)


class DisputeView(CreditView):
    def get(self, request: Request, dispute_id: uuid.UUID) -> Response:
        return Response(present.dispute(disputes.get(self.actor(request), dispute_id)))

    def patch(self, request: Request, dispute_id: uuid.UUID) -> Response:
        row = disputes.update(
            self.actor(request),
            audit_actor(request),
            dispute_id,
            body(sz.DisputeUpdate, request, partial=True),
        )
        return Response(present.dispute(row))


class SuggestionsView(CreditView):
    def get(self, request: Request) -> Response:
        rows = suggestions.list_for(
            self.actor(request),
            member_id=_uuid(request, "member_id"),
            state=request.query_params.get("state"),
        )
        return Response(page([present.suggestion(s) for s in rows], request))


class SuggestionView(CreditView):
    def patch(self, request: Request, suggestion_id: uuid.UUID) -> Response:
        row = suggestions.set_state(
            self.actor(request),
            audit_actor(request),
            suggestion_id,
            body(sz.SuggestionPatch, request)["state"],
        )
        return Response(present.suggestion(row))


class SettingsView(CreditView):
    def get(self, request: Request) -> Response:
        return Response(present.settings_view())

    def put(self, request: Request) -> Response:
        settings.update(
            self.actor(request),
            audit_actor(request),
            body(sz.SettingsUpdate, request, partial=True),
        )
        return Response(present.settings_view())


class AliasesView(CreditView):
    def get(self, request: Request) -> Response:
        return Response(
            [
                {"id": a.id, "alias": a.alias_norm, "institution_code": a.institution_code}
                for a in settings.list_aliases()
            ]
        )


class AliasView(CreditView):
    def delete(self, request: Request, alias_id: uuid.UUID) -> Response:
        settings.delete_alias(self.actor(request), audit_actor(request), alias_id)
        return Response(status=status.HTTP_204_NO_CONTENT)
