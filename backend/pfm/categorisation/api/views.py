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

from pfm.categorisation.application import (
    ai,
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
class PayeeListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        return Response({"results": payees.list_payees()})


class PayeeDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, payee_id: uuid.UUID) -> Response:
        payee = payees.get_payee(payee_id)
        return Response(next(p for p in payees.list_payees() if p["id"] == str(payee.id)))

    def patch(self, request: Request, payee_id: uuid.UUID) -> Response:
        require_owner(request)
        payee = payees.update_payee(
            payees.get_payee(payee_id), dict(request.data), audit_actor(request)
        )
        return Response({"id": str(payee.id), "name": payee.name, "is_person": payee.is_person})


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
