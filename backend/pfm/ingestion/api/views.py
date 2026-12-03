"""The ingestion API (contracts/openapi.yaml): imports, review, duplicates, posting, overview."""

from __future__ import annotations

import json
import uuid
from typing import Any, cast

from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response as DRFResponse
from rest_framework.utils.encoders import JSONEncoder
from rest_framework.views import APIView

from pfm.accounts.application import ingestion_support as accounts_support
from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.common.idempotency import idempotent
from pfm.common.problems import NotVisible, Problem
from pfm.ingestion.api import serializers as s
from pfm.ingestion.application import (
    ai_reading,
    alerts,
    collection,
    corrections,
    intake,
    mailboxes,
    mappings,
    posting,
    queries,
    readers,
    review,
)
from pfm.ingestion.application.errors import OwnerOnly
from pfm.ingestion.infrastructure.models import Import, LineMatch, Reader

IsMember = IsHouseholdMember


class Response(DRFResponse):
    """Bodies are made JSON-plain (dates, decimals, ids as text) so a replay stores the same."""

    def __init__(self, data: Any = None, **kwargs: Any) -> None:
        super().__init__(json.loads(json.dumps(data, cls=JSONEncoder)), **kwargs)


MAX_UPLOAD = 25 * 1024 * 1024


def _import(import_id: uuid.UUID) -> Import:
    imp: Import | None = Import.objects.filter(id=import_id).first()
    if imp is None:
        raise NotVisible("No such import.")
    return imp


def _detail(import_id: uuid.UUID, code: int = 200) -> Response:
    return Response(queries.detail(_import(import_id)), status=code)


def _limit(request: Request) -> int:
    try:
        return max(1, min(int(request.query_params.get("limit", 50)), 200))
    except ValueError:
        return 50


def _money_value(item: dict[str, Any]) -> Any:
    return item["amount"]


class ImportListView(APIView):
    permission_classes = [IsMember]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request: Request) -> Response:
        q = request.query_params
        return Response(
            queries.import_page(
                q.get("cursor"),
                _limit(request),
                state=q.get("state"),
                account_id=q.get("account_id"),
                month=q.get("month"),
                kind=q.get("kind"),
            )
        )

    def post(self, request: Request) -> Response:
        upload = request.FILES.get("file")
        if upload is None:
            raise Problem("Choose a file to upload.")
        if (upload.size or 0) > MAX_UPLOAD:
            raise Problem("That file is too large for a statement.")
        form = cast(dict[str, Any], request.data)
        account_id = form.get("account_id") or None
        result = intake.submit(
            request_actor(request),
            audit_actor(request),
            upload.read(),
            upload.name or "statement",
            issuer_hint=form.get("issuer_hint") or None,
            account_id=uuid.UUID(account_id) if account_id else None,
        )
        body = {"import": queries.summary(result.imp), "deduplicated": not result.created}
        return Response(body, status=202 if result.created else 200)


class ImportDetailView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request, import_id: uuid.UUID) -> Response:
        return _detail(import_id)


class ImportLinesView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request, import_id: uuid.UUID) -> Response:
        cursor = request.query_params.get("cursor")
        return Response(
            queries.lines_page(
                _import(import_id),
                int(cursor) if cursor else None,
                _limit(request),
                request.query_params.get("dup_status"),
            )
        )


class LineCorrectionView(APIView):
    permission_classes = [IsMember]

    def patch(self, request: Request, import_id: uuid.UUID, line_id: uuid.UUID) -> Response:
        data = s.LineCorrection(data=request.data)
        data.is_valid(raise_exception=True)
        v = dict(data.validated_data)
        reason = v.pop("reason")
        changes = {k: (_money_value(x) if isinstance(x, dict) else x) for k, x in v.items()}
        corrections.correct(
            import_id,
            changes,
            reason,
            request_actor(request),
            audit_actor(request),
            line_id=line_id,
        )
        return _detail(import_id)


class StatementCorrectionView(APIView):
    permission_classes = [IsMember]

    def patch(self, request: Request, import_id: uuid.UUID) -> Response:
        data = s.StatementCorrection(data=request.data)
        data.is_valid(raise_exception=True)
        v = dict(data.validated_data)
        reason = v.pop("reason")
        changes = {k: (_money_value(x) if isinstance(x, dict) else x) for k, x in v.items()}
        is_sheet = (_import(import_id).source_ref or {}).get("input") == "sheet"
        declared = is_sheet and any(k in changes for k in ("opening_balance", "closing_balance"))
        corrections.correct(
            import_id,
            changes,
            reason,
            request_actor(request),
            audit_actor(request),
            declared_by_owner=declared,
        )
        return _detail(import_id)


class AccountChoiceView(APIView):
    permission_classes = [IsMember]

    @idempotent
    def post(self, request: Request, import_id: uuid.UUID) -> Response:
        data = s.AccountChoice(data=request.data)
        data.is_valid(raise_exception=True)
        actor, audit = request_actor(request), audit_actor(request)
        account_id = data.validated_data.get("account_id")
        create = data.validated_data.get("create")
        if account_id is None and create is None:
            raise Problem("Choose an account or create one.")
        if account_id is None:
            imp = _import(import_id)
            st = imp.statement_data
            created = accounts_support.create_from_statement(
                actor,
                audit,
                name=str(create.get("name") or ""),
                type_=str(create.get("type") or "savings"),
                institution_code=st.institution_code,
                last4=st.account_last4,
                open_date=st.period_start or st.created_at.date(),
                opening_balance=st.opening_balance,
            )
            account_id = created.id
        review.choose_account(import_id, account_id, actor, audit)
        return _detail(import_id)


class OpeningDecisionView(APIView):
    permission_classes = [IsMember]

    @idempotent
    def post(self, request: Request, import_id: uuid.UUID) -> Response:
        data = s.OpeningDecision(data=request.data)
        data.is_valid(raise_exception=True)
        reason = "opening_gap" if _has_gap(import_id) else "opening_balance_needed"
        review.confirm(import_id, reason, request_actor(request), audit_actor(request))
        return _detail(import_id)


def _has_gap(import_id: uuid.UUID) -> bool:
    return _import(import_id).review_items.filter(reason="opening_gap", state="open").exists()


class ReplaceDocumentView(APIView):
    """The complete document for an import that failed or is in review (US2 scenario 3)."""

    permission_classes = [IsMember]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request: Request, import_id: uuid.UUID) -> Response:
        if not request_actor(request).is_owner:
            raise OwnerOnly("Ask the household owner to replace a document.")
        old = _import(import_id)
        upload = request.FILES.get("file")
        if upload is None:
            raise Problem("Choose the complete file.")
        if old.state in ("posted", "posting"):
            raise Problem("This import is posted. Undo it first.")
        result = intake.submit(
            request_actor(request),
            audit_actor(request),
            upload.read(),
            upload.name or "statement",
            supersedes=old.id,
            account_id=old.account_id,
        )
        body = {"import": queries.summary(result.imp), "deduplicated": not result.created}
        return Response(body, status=202)


class RerunView(APIView):
    permission_classes = [IsMember]

    @idempotent
    def post(self, request: Request, import_id: uuid.UUID) -> Response:
        if not request_actor(request).is_owner:
            raise OwnerOnly("Ask the household owner to re-read imports.")
        posting.rerun(import_id, audit_actor(request))
        return _detail(import_id, 202)


class UnlockView(APIView):
    permission_classes = [IsMember]

    def post(self, request: Request, import_id: uuid.UUID) -> Response:
        data = s.UnlockBody(data=request.data)
        data.is_valid(raise_exception=True)
        review.unlock(
            import_id,
            data.validated_data["password"],
            data.validated_data.get("remember"),
            request_actor(request),
            audit_actor(request),
        )
        return _detail(import_id)


class ConfirmView(APIView):
    permission_classes = [IsMember]

    def post(self, request: Request, import_id: uuid.UUID, reason: str) -> Response:
        review.confirm(import_id, reason, request_actor(request), audit_actor(request))
        return _detail(import_id)


class MatchesView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request, import_id: uuid.UUID) -> Response:
        return Response(queries.matches(_import(import_id)))


class MatchesBulkView(APIView):
    permission_classes = [IsMember]

    @idempotent
    def post(self, request: Request, import_id: uuid.UUID) -> Response:
        data = s.BulkDecisions(data=request.data)
        data.is_valid(raise_exception=True)
        actor, audit = request_actor(request), audit_actor(request)
        for item in data.validated_data["decisions"]:
            match_id = uuid.UUID(str(item.get("match_id")))
            if not LineMatch.objects.filter(id=match_id, import_obj_id=import_id).exists():
                raise NotVisible("No such proposal.")
            review.decide_match(import_id, match_id, str(item.get("decision")), actor, audit)
        return _detail(import_id)


class PostView(APIView):
    permission_classes = [IsMember]

    @idempotent
    def post(self, request: Request, import_id: uuid.UUID) -> Response:
        if not request_actor(request).is_owner:
            raise OwnerOnly("Ask the household owner to post imports.")
        posting.post_import(import_id, request_actor(request), audit_actor(request))
        return _detail(import_id)


class UndoView(APIView):
    permission_classes = [IsMember]

    @idempotent
    def post(self, request: Request, import_id: uuid.UUID) -> Response:
        data = s.UndoBody(data=request.data)
        data.is_valid(raise_exception=True)
        if not request_actor(request).is_owner:
            raise OwnerOnly("Ask the household owner to undo imports.")
        posting.undo_import(
            import_id, request_actor(request), audit_actor(request), data.validated_data["reason"]
        )
        return _detail(import_id)


class ReviewQueueView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request) -> Response:
        return Response(queries.review_queue(request.query_params.get("cursor"), _limit(request)))


class PostedTodayView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request) -> Response:
        return Response(queries.posted_today())


class OverviewView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request) -> Response:
        month = request.query_params.get("month", "")
        parts = month.split("-")
        if len(parts) != 2 or not all(p.isdigit() for p in parts) or not 1 <= int(parts[1]) <= 12:
            raise Problem("Month is like 2026-10.")
        return Response(queries.month_overview(month))


class ImportSettingsView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        accounts_support.get(account_id)
        return Response(queries.settings_for(account_id))

    def put(self, request: Request, account_id: uuid.UUID) -> Response:
        data = s.ImportSettings(data=request.data)
        data.is_valid(raise_exception=True)
        if not request_actor(request).is_owner:
            raise OwnerOnly("Ask the household owner to change import settings.")
        v = data.validated_data
        return Response(
            queries.set_settings(
                account_id,
                v["auto_post"],
                v.get("default_issuer_hint"),
                audit_actor(request).actor_id,
            )
        )


class MappingView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request, import_id: uuid.UUID) -> Response:
        return Response(mappings.preview(_import(import_id)))

    @idempotent
    def post(self, request: Request, import_id: uuid.UUID) -> Response:
        data = s.ColumnMapping(data=request.data)
        data.is_valid(raise_exception=True)
        v = dict(data.validated_data)
        for name in ("declared_opening", "declared_closing"):
            if name in v:
                v[name] = {"amount": str(v[name]["amount"]), "currency": v[name]["currency"]}
        mappings.save_mapping(import_id, v, request_actor(request), audit_actor(request))
        return _detail(import_id)


# ------------------------------------------------------------------ mailboxes, alerts, readers, AI


class MailboxListView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request) -> Response:
        return Response(mailboxes.list_mailboxes())

    def post(self, request: Request) -> Response:
        data = s.MailboxCreate(data=request.data)
        data.is_valid(raise_exception=True)
        v = dict(data.validated_data)
        return Response(
            mailboxes.connect(request_actor(request), audit_actor(request), **v), status=201
        )


class MailboxView(APIView):
    permission_classes = [IsMember]

    def patch(self, request: Request, mailbox_id: uuid.UUID) -> Response:
        data = s.MailboxUpdate(data=request.data)
        data.is_valid(raise_exception=True)
        return Response(
            mailboxes.update_scope(
                request_actor(request), audit_actor(request), mailbox_id, **data.validated_data
            )
        )

    def delete(self, request: Request, mailbox_id: uuid.UUID) -> Response:
        mailboxes.disconnect(request_actor(request), audit_actor(request), mailbox_id)
        return Response(status=204)


class MailboxCollectView(APIView):
    permission_classes = [IsMember]

    def post(self, request: Request, mailbox_id: uuid.UUID) -> Response:
        if not request_actor(request).is_owner:
            raise OwnerOnly("Ask the household owner to collect mail.")
        made = collection.collect_and_process(
            mailbox_id, audit_actor(request), request_actor(request)
        )
        return Response({"imports": [str(i.id) for i in made]}, status=202)


class DiscrepancyListView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request) -> Response:
        return Response(alerts.discrepancies())


class DiscrepancyResolveView(APIView):
    permission_classes = [IsMember]

    def post(self, request: Request, line_id: uuid.UUID) -> Response:
        data = s.DiscrepancyResolution(data=request.data)
        data.is_valid(raise_exception=True)
        alerts.resolve_discrepancy(
            line_id,
            data.validated_data["resolution"],
            request_actor(request),
            audit_actor(request),
            move_to_account=data.validated_data.get("account_id"),
        )
        return Response(alerts.discrepancies())


class ReaderListView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request) -> Response:
        out = [
            {
                "id": None,
                "kind": "builtin",
                "key": r.key,
                "name": r.definition["name"],
                "institution_code": r.definition.get("institution_code"),
                "statement_type": r.definition["statement_type"],
                "status": "active",
                "current_version": r.version,
            }
            for r in readers.builtins()
        ]
        out += [
            {
                "id": str(r.id),
                "kind": r.kind,
                "key": r.key,
                "name": r.name,
                "institution_code": r.institution_code,
                "statement_type": r.statement_type,
                "status": r.status,
                "current_version": r.current_version,
            }
            for r in Reader.objects.order_by("key")
        ]
        return Response(out)


class ReaderDetailView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request, reader_id: uuid.UUID) -> Response:
        from pfm.ingestion.application import assistant

        reader = Reader.objects.filter(id=reader_id).first()
        if reader is None:
            raise NotVisible("No such reader.")
        return Response(assistant.reader_json(reader, full=True))

    def patch(self, request: Request, reader_id: uuid.UUID) -> Response:
        if not request_actor(request).is_owner:
            raise OwnerOnly("Ask the household owner to change readers.")
        if cast(dict[str, Any], request.data).get("status") != "retired":
            raise Problem("A reader can be retired here; fixes come through your assistant.")
        reader = readers.retire(reader_id, audit_actor(request))
        return Response({"id": str(reader.id), "status": reader.status})


class AiReadingView(APIView):
    permission_classes = [IsMember]

    def get(self, request: Request) -> Response:
        return Response(ai_reading.settings_json())

    def put(self, request: Request) -> Response:
        data = s.AiReadingBody(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        return Response(
            ai_reading.configure(
                request_actor(request),
                audit_actor(request),
                enabled_=v["enabled"],
                provider=v["provider"],
                model=v["model"],
                api_key=v.get("api_key"),
                base_url=v.get("base_url"),
            )
        )

    def delete(self, request: Request) -> Response:
        ai_reading.remove(request_actor(request), audit_actor(request))
        return Response(status=204)
