"""Categorisation API: rules, starter rules, settings, triage, learning and payees."""

from __future__ import annotations

import uuid
from typing import Any

from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.accounts.application import upi_ids
from pfm.accounts.application.upi_ids import get_account_for_move
from pfm.categorisation.application import (
    ai,
    associations,
    explain,
    learning,
    payees,
    rules,
    settings,
    starter,
    triage,
)
from pfm.common.idempotency import idempotent
from pfm.common.problems import Problem
from pfm.identity.application.auth import ReauthenticationRequired, recently_authenticated
from pfm.ingestion.api.assistant_views import GrantAuthentication
from pfm.ingestion.application import assistant
from pfm.ingestion.infrastructure.models import AssistantGrant
from pfm.ledger.api.common import IsHouseholdMember, audit_actor, request_actor, require_owner


def _uuid(value: Any, name: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except ValueError as exc:
        raise Problem(f"{name} must be an id.") from exc


class RuleListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        require_owner(request)
        found = rules.list_rules()
        if request.query_params.get("origin"):
            found = [r for r in found if r.origin == request.query_params["origin"]]
        if request.query_params.get("enabled") is not None:
            want = request.query_params["enabled"] == "true"
            found = [r for r in found if r.enabled == want]
        return Response({"results": [rules.as_json(r) for r in found]})

    @idempotent
    def post(self, request: Request) -> Response:
        require_owner(request)
        rule = rules.create(dict(request.data), audit_actor(request))
        return Response(rules.as_json(rule), status=status.HTTP_201_CREATED)


class RuleDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, rule_id: uuid.UUID) -> Response:
        require_owner(request)
        return Response(rules.as_json(rules.get_rule(rule_id)))

    def patch(self, request: Request, rule_id: uuid.UUID) -> Response:
        require_owner(request)
        rule = rules.update(rules.get_rule(rule_id), dict(request.data), audit_actor(request))
        return Response(rules.as_json(rule))

    def delete(self, request: Request, rule_id: uuid.UUID) -> Response:
        require_owner(request)
        rules.delete(rules.get_rule(rule_id), audit_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class RuleOrderView(APIView):
    permission_classes = [IsHouseholdMember]

    def put(self, request: Request) -> Response:
        require_owner(request)
        ids = [_uuid(i, "rule_ids") for i in request.data.get("rule_ids", [])]  # type: ignore[union-attr]
        return Response([rules.as_json(r) for r in rules.reorder(ids, audit_actor(request))])


class RuleTestView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request) -> Response:
        require_owner(request)
        return Response(explain.dry_run(dict(request.data)))


class StarterRuleListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        require_owner(request)
        return Response({"results": starter.listing()})


class StarterRuleDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def patch(self, request: Request, rule_key: str) -> Response:
        require_owner(request)
        settings.set_starter_rule(rule_key, bool(request.data.get("enabled")), audit_actor(request))  # type: ignore[union-attr]
        return Response(next(r for r in starter.listing() if r["key"] == rule_key))


class SettingsView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        return Response(settings.as_json())

    def put(self, request: Request) -> Response:
        require_owner(request)
        return Response(settings.update(dict(request.data), audit_actor(request)))


class AiProviderView(APIView):
    """Whether AI suggestions are on. The key is write-only and is never returned (R10)."""

    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        require_owner(request)
        return Response(ai.status())

    def put(self, request: Request) -> Response:
        require_owner(request)
        if not recently_authenticated(request._request):
            raise ReauthenticationRequired(
                "Re-authenticate (password, passkey or authenticator code) and try again."
            )
        data = request.data
        return Response(
            ai.save_key(
                str(data.get("provider", "")),  # type: ignore[union-attr]
                str(data.get("api_key", "")),  # type: ignore[union-attr]
                int(data.get("daily_group_cap", 200)),  # type: ignore[union-attr]
                audit_actor(request),
            )
        )

    def delete(self, request: Request) -> Response:
        require_owner(request)
        ai.revoke(audit_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class EntryCategorisationView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, entry_id: uuid.UUID) -> Response:
        return Response(explain.for_entry(request_actor(request), entry_id))


# ---------------------------------------------------------------- triage
class TriageSummaryView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        return Response(triage.summary(request_actor(request)))


class TriageItemsView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        q = request.query_params
        filters: dict[str, Any] = {"search": q.get("q", ""), "month": q.get("month", "")}
        if q.get("payee_id"):
            filters["payee_id"] = _uuid(q["payee_id"], "payee_id")
        if q.get("account_id"):
            filters["account_id"] = _uuid(q["account_id"], "account_id")
        rows = triage.items(
            request_actor(request),
            sort=q.get("sort", "date"),
            limit=min(int(q.get("limit", 30)), 100),
            offset=int(q.get("offset", 0)),
            **filters,
        )
        return Response({"results": rows})


class TriageDecisionsView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request) -> Response:
        actor, audit = request_actor(request), audit_actor(request)
        from django.db import transaction

        results = []
        with transaction.atomic():
            for item in request.data.get("decisions", []):  # type: ignore[union-attr]
                category = item.get("category_id")
                results.append(
                    triage.decide(
                        actor,
                        audit,
                        _uuid(item.get("line_id"), "line_id"),
                        action=item.get("action", "set"),
                        category_id=_uuid(category, "category_id") if category else None,
                    )
                )
        return Response({"results": results})


class BulkPreviewView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request) -> Response:
        d = request.data
        return Response(
            triage.bulk_preview(
                request_actor(request),
                payee_id=_uuid(d.get("payee_id"), "payee_id"),  # type: ignore[union-attr]
                category_id=_uuid(d.get("category_id"), "category_id"),  # type: ignore[union-attr]
            )
        )


class BulkApplyView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request) -> Response:
        token = _uuid(request.data.get("preview_id"), "preview_id")  # type: ignore[union-attr]
        return Response(triage.bulk_apply(request_actor(request), audit_actor(request), token))


# ---------------------------------------------------------------- learning
def proposal_json(p: Any) -> dict[str, Any]:
    return {
        "id": str(p.id),
        "state": p.state,
        "source": p.source,
        "name": p.name,
        "conditions": p.conditions,
        "category_id": str(p.category_id),
        "conflict_flag": p.conflict_flag,
        "alternatives": p.alternatives,
        "expires_at": p.expires_at.isoformat(),
    }


class IsMemberOrGrant(BasePermission):
    """A signed-in household member, or an assistant holding a grant (Q9)."""

    def has_permission(self, request: Request, view: Any) -> bool:
        if isinstance(request.auth, AssistantGrant):
            return True
        return IsHouseholdMember().has_permission(request, view)


class ProposalListView(APIView):
    authentication_classes = [SessionAuthentication, GrantAuthentication]
    permission_classes = [IsMemberOrGrant]

    def finalize_response(self, request: Request, response: Any, *args: Any, **kwargs: Any) -> Any:
        from pfm.common import tenancy

        token = getattr(request, "_ts_tenant_token", None)
        if token is not None:
            tenancy.deactivate_tenant(token)
        return super().finalize_response(request, response, *args, **kwargs)

    def get(self, request: Request) -> Response:
        require_owner(request)
        state = request.query_params.get("state", "pending")
        return Response({"results": [proposal_json(p) for p in learning.list_proposals(state)]})

    def post(self, request: Request) -> Response:
        """An assistant proposes a rule (propose scope, Q9); only the owner accepts."""
        if isinstance(request.auth, AssistantGrant):
            assistant.require(request.auth, "categorisation.propose", "propose_rule")
            audit = assistant.acting(request.auth)
        else:
            require_owner(request)
            audit = audit_actor(request)
        p = learning.create_assistant_proposal(dict(request.data), audit)
        return Response(proposal_json(p), status=status.HTTP_201_CREATED)


class ProposalAcceptView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, proposal_id: uuid.UUID) -> Response:
        require_owner(request)
        rule = learning.accept(
            learning.get_proposal(proposal_id), dict(request.data), audit_actor(request)
        )
        return Response(rules.as_json(rule), status=status.HTTP_201_CREATED)


class ProposalDismissView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, proposal_id: uuid.UUID) -> Response:
        require_owner(request)
        learning.dismiss(learning.get_proposal(proposal_id), audit_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class ApplyPreviewView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, rule_id: uuid.UUID) -> Response:
        require_owner(request)
        preview = learning.apply_preview(rules.get_rule(rule_id))
        return Response(
            {
                "token": str(preview.id),
                "count": len(preview.line_ids),
                "locked": preview.locked_count,  # type: ignore[attr-defined]
                "expires_at": preview.expires_at.isoformat(),
            }
        )


class ApplyView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, rule_id: uuid.UUID) -> Response:
        require_owner(request)
        done = learning.apply(
            rules.get_rule(rule_id),
            str(_uuid(request.data.get("preview_id"), "preview_id")),  # type: ignore[union-attr]
            request_actor(request),
            audit_actor(request),
        )
        return Response({"changed": done})


# ---------------------------------------------------------------- payees
def _body(request: Request) -> dict[str, Any]:
    data = request.data
    if not isinstance(data, dict):
        raise Problem("Send a JSON object.")
    return dict(data)


def _int(request: Request, name: str, default: int) -> int:
    raw = request.query_params.get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise Problem(f"{name} must be a whole number.") from exc


class PayeeListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        q = request.query_params
        if "page" not in q and "page_size" not in q and not q:  # the original, unpaged shape
            return Response({"results": payees.list_payees()})
        return Response(
            payees.list_page(
                request_actor(request),
                page=_int(request, "page", 1),
                page_size=_int(request, "page_size", 50),
                search=q.get("search", ""),
                role=q.get("role", ""),
                ordering=q.get("ordering", "-entries"),
                only_with_entries=q.get("only_with_entries") == "true",
            )
        )


class PayeeSeedView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request) -> Response:
        require_owner(request)
        try:
            limit = int(_body(request).get("limit", 500))
        except (TypeError, ValueError) as exc:
            raise Problem("limit must be a whole number.") from exc
        return Response(payees.seed_from_entries(audit_actor(request), limit=limit))


class PayeeDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, payee_id: uuid.UUID) -> Response:
        return Response(payees.payee_json(payee_id))

    def patch(self, request: Request, payee_id: uuid.UUID) -> Response:
        require_owner(request)
        payee = payees.update_payee(
            payees.get_payee(payee_id), dict(request.data), audit_actor(request)
        )
        return Response(payees.payee_json(payee.id))


class PayeeEntriesView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, payee_id: uuid.UUID) -> Response:
        return Response(
            payees.entries_of(
                request_actor(request),
                payee_id,
                page=_int(request, "page", 1),
                page_size=_int(request, "page_size", 50),
            )
        )


class PayeeBalanceView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, payee_id: uuid.UUID) -> Response:
        payees.get_payee(payee_id)
        return Response(associations.balance_detail(payee_id))


class PayeeUpiIdsView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, payee_id: uuid.UUID) -> Response:
        require_owner(request)
        upi = upi_ids.add_to_payee(
            payees.get_payee(payee_id).id,
            str(_body(request).get("value", "")),
            audit_actor(request),
        )
        return Response(upi_ids.as_json(upi), status=status.HTTP_201_CREATED)


class UpiIdDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def patch(self, request: Request, upi_id: uuid.UUID) -> Response:
        """Move a UPI id to a person (`payee_id`) or an own account (`account_id`)."""
        require_owner(request)
        data = _body(request)
        target = (
            payees.get_payee(_uuid(data["payee_id"], "payee_id")) if data.get("payee_id") else None
        )
        account = (
            get_account_for_move(request_actor(request), _uuid(data["account_id"], "account_id"))
            if data.get("account_id")
            else None
        )
        upi = upi_ids.move(
            upi_ids.get(upi_id),
            audit_actor(request),
            payee_id=target.id if target else None,
            account=account,
        )
        return Response(upi_ids.as_json(upi))

    def delete(self, request: Request, upi_id: uuid.UUID) -> Response:
        require_owner(request)
        upi_ids.remove(upi_ids.get(upi_id), audit_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class UpiIdRescanView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, upi_id: uuid.UUID) -> Response:
        require_owner(request)
        return Response(payees.rescan_upi_id(upi_ids.get(upi_id), audit_actor(request)))


class EntryPayeeView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, entry_id: uuid.UUID) -> Response:
        return Response(payees.of_entry(request_actor(request), entry_id))

    def put(self, request: Request, entry_id: uuid.UUID) -> Response:
        require_owner(request)
        data = _body(request)
        payee_id = _uuid(data["payee_id"], "payee_id") if data.get("payee_id") else None
        return Response(
            payees.link_entry(
                request_actor(request),
                entry_id,
                payee_id,
                str(data.get("name") or ""),
                audit_actor(request),
            )
        )


class EntryAssociationsView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, entry_id: uuid.UUID) -> Response:
        return Response({"results": associations.for_entry(request_actor(request), entry_id)})

    @idempotent
    def post(self, request: Request, entry_id: uuid.UUID) -> Response:
        require_owner(request)
        assoc = associations.create(
            request_actor(request), entry_id, _body(request), audit_actor(request)
        )
        return Response(associations.as_json(assoc), status=status.HTTP_201_CREATED)


class AssociationDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def patch(self, request: Request, association_id: uuid.UUID) -> Response:
        require_owner(request)
        assoc = associations.update(
            request_actor(request),
            associations.get(association_id),
            _body(request),
            audit_actor(request),
        )
        return Response(associations.as_json(assoc))

    def delete(self, request: Request, association_id: uuid.UUID) -> Response:
        require_owner(request)
        associations.remove(
            request_actor(request), associations.get(association_id), audit_actor(request)
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PayeeMergeView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, payee_id: uuid.UUID) -> Response:
        require_owner(request)
        target = payees.get_payee(_uuid(request.data.get("into_payee_id"), "into_payee_id"))  # type: ignore[union-attr]
        record = payees.merge(payees.get_payee(payee_id), target, audit_actor(request))
        return Response({"merge_id": str(record.id)}, status=status.HTTP_201_CREATED)


class PayeeUnmergeView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, merge_id: uuid.UUID) -> Response:
        require_owner(request)
        payees.unmerge(merge_id, audit_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)
