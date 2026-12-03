"""Reporting API (contracts/openapi.yaml). Thin views: parse, call the application, return.

Money is always a two-decimal string. Unknown request fields are refused. The owner-only and
re-authentication rules live here once, in small permission classes and helpers.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.http import HttpResponse
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor, require_owner
from pfm.common.clock import get_clock
from pfm.common.idempotency import idempotent
from pfm.common.problems import NotVisible, Problem
from pfm.common.tenancy import tenant_context
from pfm.identity.application.auth import ReauthenticationRequired, recently_authenticated
from pfm.identity.application.membership import Actor, Membership, actor_for
from pfm.reporting.application import (
    drill_down,
    export,
    guests,
    positions,
    reports,
    saved_reports,
    share_links,
)
from pfm.reporting.domain.model import Basis, DrillDescriptor, ParamsError, View
from pfm.reporting.domain.periods import PeriodError, named_label, resolve_named
from pfm.reporting.infrastructure.models import GuestGrant


class Strict(serializers.Serializer):  # type: ignore[type-arg]
    """Refuse fields the contract does not name."""

    def to_internal_value(self, data: Any) -> Any:
        unknown = set(getattr(data, "keys", lambda: [])()) - set(self.fields)
        if unknown:
            raise serializers.ValidationError(
                {k: "Not a field of this request." for k in sorted(unknown)}
            )
        return super().to_internal_value(data)


def _body(serializer: type[Strict], request: Request) -> dict[str, Any]:
    body = serializer(data=request.data)
    body.is_valid(raise_exception=True)
    return dict(body.validated_data)


def _client(request: Request) -> tuple[str, str]:
    ip = request.META.get("REMOTE_ADDR", "")
    return ip, request.headers.get("User-Agent", "")


class ReportView(APIView):
    permission_classes = [IsHouseholdMember]


class OwnerReportView(ReportView):
    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super().initial(request, *args, **kwargs)
        require_owner(request)


def require_reauth(request: Request) -> dt.datetime:
    """The moment of the last re-authentication, or a 401 asking for one."""
    if not recently_authenticated(request._request):
        raise ReauthenticationRequired(
            "Re-authenticate (password, passkey or authenticator code) and try again."
        )
    return get_clock().now()


def _file_response(data: bytes, filename: str, media: str) -> HttpResponse:
    response = HttpResponse(data, content_type=media)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Cache-Control"] = "private, no-store"
    return response


# ------------------------------------------------------------------------------ reports


class PeriodsView(ReportView):
    """Resolve a named period (Indian financial year aware) to concrete dates."""

    def get(self, request: Request) -> Response:
        q = request.query_params
        try:
            year, index = int(q["year"]), int(q.get("index", 1))
            period = resolve_named(q["kind"], year, index)
        except (KeyError, ValueError, PeriodError) as exc:
            raise Problem("Say the kind of period and its year, like kind=fy&year=2025.") from exc
        return Response(
            {
                "kind": period.kind.value,
                "start": period.start.isoformat(),
                "end": period.end.isoformat(),
                "label": named_label(period),
            }
        )


class GenerateView(ReportView):
    def post(self, request: Request) -> Response:
        params = reports.parse_params(dict(request.data))
        generated = reports.run(request_actor(request), params)
        return Response(generated.to_json())


class DrillDownView(ReportView):
    def post(self, request: Request) -> Response:
        data = dict(request.data)
        try:
            descriptor = DrillDescriptor.from_json(data["descriptor"])
            offset, limit = int(data.get("offset", 0)), int(data.get("limit", 50))
        except (KeyError, ValueError, TypeError) as exc:
            raise Problem("The drill-down request isn't complete.") from exc
        try:
            return Response(drill_down.resolve(request_actor(request), descriptor, offset, limit))
        except ParamsError as exc:
            raise Problem(str(exc)) from exc


def _page(rows: list[Any]) -> Response:
    return Response({"results": rows, "next": None})


def saved_json(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "name": row.name,
        "saved_at": row.generated_at.isoformat(),
        "report": {
            "params": row.params,
            "stamp": {
                "generated_at": row.generated_at.isoformat(),
                "data_state": row.data_state,
                "to_date": row.to_date,
                "incomplete": row.incomplete,
                "valuation_dates": row.valuation_dates,
                "result_hash": row.result_hash,
            },
            "checks": row.checks,
            **row.result,
        },
    }


class NameIn(Strict):
    name = serializers.CharField(min_length=1, max_length=120)


class SaveIn(Strict):
    name = serializers.CharField(min_length=1, max_length=120)
    params = serializers.DictField()


class SavedListView(ReportView):
    def get(self, request: Request) -> Response:
        rows = saved_reports.list_saved(request_actor(request))
        kind = request.query_params.get("type")
        return _page(
            [saved_reports.summary(r) for r in rows if not kind or r.params["type"] == kind]
        )

    @idempotent
    def post(self, request: Request) -> Response:
        d = _body(SaveIn, request)
        params = reports.parse_params(d["params"])
        row = saved_reports.save(request_actor(request), params, d["name"], audit_actor(request))
        return Response(saved_json(row), status=status.HTTP_201_CREATED)


class SavedDetailView(ReportView):
    def get(self, request: Request, report_id: uuid.UUID) -> Response:
        return Response(saved_json(saved_reports.get(request_actor(request), report_id)))

    def patch(self, request: Request, report_id: uuid.UUID) -> Response:
        d = _body(NameIn, request)
        row = saved_reports.rename(
            request_actor(request), report_id, d["name"], audit_actor(request)
        )
        return Response(saved_json(row))

    def delete(self, request: Request, report_id: uuid.UUID) -> Response:
        saved_reports.remove(request_actor(request), report_id, audit_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class RegenerateView(ReportView):
    def post(self, request: Request, report_id: uuid.UUID) -> Response:
        out = saved_reports.regenerate(request_actor(request), report_id, audit_actor(request))
        return Response(
            {
                "outcome": out.outcome,
                "report": out.fresh.to_json(),
                "differences": out.differences.to_json() if out.differences else [],
            }
        )


class NetWorthView(ReportView):
    def get(self, request: Request) -> Response:
        try:
            day = dt.date.fromisoformat(request.query_params["as_of"])
        except (KeyError, ValueError) as exc:
            raise Problem("as_of must be a date like 2026-03-31.") from exc
        view = request.query_params.get("view", "responsibility")
        basis = request.query_params.get("basis", "market")
        try:
            result = positions.for_actor(request_actor(request)).net_worth(
                day, view=View(view), basis=Basis(basis)
            )
        except ValueError as exc:
            raise Problem("view or basis isn't one of the choices.") from exc

        def money(value: Any) -> dict[str, str]:
            return {"amount": f"{value:.2f}", "currency": "INR"}

        return Response(
            {
                "as_of": result.as_at.isoformat(),
                "assets": money(result.assets),
                "liabilities": money(result.liabilities),
                "net_worth": money(result.net_worth),
                "view": view,
                "basis": basis,
                "incomplete": result.incomplete,
            }
        )


# ------------------------------------------------------------------------------ exports


class ExportIn(Strict):
    saved_report_id = serializers.UUIDField(required=False)
    params = serializers.DictField(required=False)
    format = serializers.ChoiceField(choices=list(export.FORMATS))


def export_json(row: Any) -> dict[str, Any]:
    params = row.report.params
    return {
        "id": str(row.id),
        "format": row.format,
        "status": row.status,
        "document_id": str(row.document_id) if row.document_id else None,
        "failure_reason": row.failure_reason,
        "report_type": params["type"],
        "period": {
            "kind": params["period"]["kind"],
            "start": params["period"]["start"],
            "end": params["period"]["end"],
        },
        "requested_at": row.requested_at.isoformat(),
    }


class ExportsView(ReportView):
    def get(self, request: Request) -> Response:
        return _page([export_json(r) for r in export.list_exports(request_actor(request))])

    @idempotent
    def post(self, request: Request) -> Response:
        d = _body(ExportIn, request)
        actor = request_actor(request)
        key = request.headers.get("Idempotency-Key", "")
        reauth_at = require_reauth(request)
        report = None
        generated = None
        if "saved_report_id" in d:
            report = saved_reports.get(actor, d["saved_report_id"])
        elif "params" in d:
            generated = reports.run(actor, reports.parse_params(d["params"]))
        else:
            raise Problem("Say which report to export: a saved_report_id or its params.")
        row = export.request(
            actor,
            report=report,
            generated=generated,
            fmt=d["format"],
            idempotency_key=key,
            reauthenticated_at=reauth_at,
            audit=audit_actor(request),
        )
        _queue(row, actor)
        row.refresh_from_db()
        return Response(export_json(row), status=status.HTTP_202_ACCEPTED)


def _queue(row: Any, actor: Actor) -> None:
    """Render in the background where a worker is configured, else straight away."""
    from django.conf import settings
    from django.db import transaction

    from pfm.common.tenancy import current_tenant_id
    from pfm.reporting.infrastructure import tasks

    if row.status != row.Status.QUEUED:
        return
    if getattr(settings, "REPORTS_RENDER_INLINE", True):
        export.run(row.id, audit_for(actor))
    else:  # pragma: no cover - needs a running worker
        tenant_id = str(current_tenant_id())
        transaction.on_commit(
            lambda: tasks.render_export.delay(tenant_id, str(row.id), str(actor.user_id))
        )


def audit_for(actor: Actor) -> Any:
    from pfm.audit.application.services import AuditActor

    return AuditActor("user", str(actor.user_id), "api")


class ExportDetailView(ReportView):
    def get(self, request: Request, export_id: uuid.UUID) -> Response:
        return Response(export_json(export.get(request_actor(request), export_id)))


class ExportContentView(ReportView):
    def get(self, request: Request, export_id: uuid.UUID) -> HttpResponse:
        require_reauth(request)
        data, name, media = export.content(request_actor(request), export_id, audit_actor(request))
        return _file_response(data, name, media)


# ------------------------------------------------------------------------------ owner sharing


class LinkIn(Strict):
    export_id = serializers.UUIDField()
    password = serializers.CharField(trim_whitespace=False, write_only=True, min_length=12)
    expires_in_days = serializers.IntegerField(required=False, min_value=1, max_value=30, default=7)
    max_downloads = serializers.IntegerField(required=False, allow_null=True, min_value=1)


class LinksView(OwnerReportView):
    def get(self, request: Request) -> Response:
        return _page(
            [share_links.summary(x) for x in share_links.list_links(request_actor(request))]
        )

    @idempotent
    def post(self, request: Request) -> Response:
        d = _body(LinkIn, request)
        require_reauth(request)
        expires = get_clock().now() + dt.timedelta(days=d["expires_in_days"])
        link, token = share_links.create(
            request_actor(request),
            d["export_id"],
            password=d["password"],
            expires_at=expires,
            max_downloads=d.get("max_downloads"),
            audit=audit_actor(request),
        )
        return Response(
            {**share_links.summary(link), "url": request.build_absolute_uri(f"/s/{token}")},
            status=status.HTTP_201_CREATED,
        )


class LinkRevokeView(OwnerReportView):
    def post(self, request: Request, link_id: uuid.UUID) -> Response:
        link = share_links.revoke(request_actor(request), link_id, audit_actor(request))
        return Response(share_links.summary(link))


class LinkEventsView(OwnerReportView):
    def get(self, request: Request, link_id: uuid.UUID) -> Response:
        return _page(share_links.events(request_actor(request), link_id))


class GrantPeriodIn(Strict):
    start = serializers.DateField()
    end = serializers.DateField()


class GuestInviteIn(Strict):
    email = serializers.EmailField()
    expires_at = serializers.DateTimeField()
    periods = GrantPeriodIn(many=True, allow_empty=False)
    pack_kinds = serializers.ListField(child=serializers.CharField(), allow_empty=False)
    export_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)


class GuestUpdateIn(Strict):
    expires_at = serializers.DateTimeField(required=False)
    periods = GrantPeriodIn(many=True, required=False)
    pack_kinds = serializers.ListField(child=serializers.CharField(), required=False)
    export_ids = serializers.ListField(child=serializers.UUIDField(), required=False)


def _periods(items: list[dict[str, Any]] | None) -> list[dict[str, str]] | None:
    if items is None:
        return None
    return [{"start": i["start"].isoformat(), "end": i["end"].isoformat()} for i in items]


class GrantsView(OwnerReportView):
    def get(self, request: Request) -> Response:
        return _page([guests.grant_summary(g) for g in guests.list_grants()])

    @idempotent
    def post(self, request: Request) -> Response:
        d = _body(GuestInviteIn, request)
        require_reauth(request)
        grant, _token = guests.invite(
            request_actor(request),
            email=d["email"],
            expires_at=d["expires_at"],
            periods=_periods(d["periods"]) or [],
            pack_kinds=d["pack_kinds"],
            export_ids=d["export_ids"],
            audit=audit_actor(request),
        )
        # The invitation link is shown to the owner once, in the response header, never stored.
        response = Response(guests.grant_summary(grant), status=status.HTTP_201_CREATED)
        response["X-Invitation-Url"] = request.build_absolute_uri(f"/guest/invitation/{_token}")
        return response


class GrantDetailView(OwnerReportView):
    def patch(self, request: Request, grant_id: uuid.UUID) -> Response:
        d = _body(GuestUpdateIn, request)
        grant = guests.update(
            request_actor(request),
            grant_id,
            expires_at=d.get("expires_at"),
            periods=_periods(d.get("periods")),
            pack_kinds=d.get("pack_kinds"),
            export_ids=d.get("export_ids"),
            audit=audit_actor(request),
        )
        return Response(guests.grant_summary(grant))


class GrantRevokeView(OwnerReportView):
    def post(self, request: Request, grant_id: uuid.UUID) -> Response:
        grant = guests.revoke(request_actor(request), grant_id, audit_actor(request))
        return Response(guests.grant_summary(grant))


class GrantLogView(OwnerReportView):
    def get(self, request: Request, grant_id: uuid.UUID) -> Response:
        return _page(guests.access_log(grant_id))


# ------------------------------------------------------------------------------ guests


class IsGuest(BasePermission):
    def has_permission(self, request: Request, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated):
            return False
        try:
            return actor_for(request.user.pk).role == Membership.Role.GUEST
        except Membership.DoesNotExist:
            return False


class GuestPacksView(APIView):
    permission_classes = [IsGuest]

    def get(self, request: Request) -> Response:
        ip, agent = _client(request)
        return Response(guests.guest_exports(int(request.user.pk or 0), ip, agent))


class GuestPackContentView(APIView):
    permission_classes = [IsGuest]

    def get(self, request: Request, export_id: uuid.UUID) -> HttpResponse:
        ip, agent = _client(request)
        return _file_response(
            *guests.guest_download(int(request.user.pk or 0), export_id, ip, agent)
        )


def _invitation(token: str) -> Any:
    tenant = share_links._tenant_for("guest_invitation_tenant", share_links.sha(token))
    if tenant is None:
        raise NotVisible("No such invitation.")
    return tenant


class PublicView(APIView):
    authentication_classes: list[Any] = []
    permission_classes = [AllowAny]


class GuestInvitationView(PublicView):
    def get(self, request: Request, token: str) -> Response:
        with tenant_context(_invitation(token)):
            grant = GuestGrant.objects.filter(invitation_hash=share_links.sha(token)).first()
            if grant is None or grant.status != GuestGrant.Status.INVITED:
                raise NotVisible("No such invitation.")
            return Response(guests.invitation(grant))


class GuestAcceptView(PublicView):
    def post(self, request: Request, token: str) -> Response:
        with tenant_context(_invitation(token)):
            grant = GuestGrant.objects.get(invitation_hash=share_links.sha(token))
            guests.accept(grant)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------------------ public links


class UnlockIn(Strict):
    password = serializers.CharField(trim_whitespace=False)


class TooManyAttempts(Problem):
    status = 429
    code = "too_many_attempts"
    title = "Too many attempts"


class WrongPassword(Problem):
    status = 401
    code = "wrong_password"
    title = "That password isn't right"


class PublicUnlockView(PublicView):
    def post(self, request: Request, token: str) -> Response:
        d = _body(UnlockIn, request)
        ip, agent = _client(request)
        out = share_links.unlock(token, d["password"], ip, agent)
        if out.outcome == "wrong_password":
            raise WrongPassword("That password isn't right. Check it and try again.")
        if out.outcome == "locked":
            raise TooManyAttempts("Too many wrong passwords. Try again in 15 minutes.")
        if out.outcome != "ok":
            raise share_links.LinkRefused("This link isn't available.")
        assert out.expires_at is not None
        return Response(
            {
                "ticket": out.ticket,
                "expires_at": out.expires_at.isoformat(),
                "file_kind": out.file_kind,
                "report_name": out.report_name,
            }
        )


class PublicContentView(PublicView):
    def get(self, request: Request, token: str) -> HttpResponse:
        ip, agent = _client(request)
        ticket = request.headers.get("X-Download-Ticket", "")
        response = _file_response(*share_links.download(token, ticket, ip, agent))
        response["X-Robots-Tag"] = "noindex"
        return response
