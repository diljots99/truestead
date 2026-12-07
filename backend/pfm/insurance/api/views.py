"""Insurance endpoints (contracts/openapi.yaml). Thin: validate, call the application layer, return.

There is deliberately no endpoint to buy, renew with an insurer, or pay a premium (FR-019): the
platform records and matches payments the household made elsewhere.
"""

from __future__ import annotations

import uuid
from typing import Any, cast

from rest_framework import status
from rest_framework.request import Request

from pfm.common.api.household import audit_actor
from pfm.common.idempotency import idempotent
from pfm.insurance.api import serializers as sz
from pfm.insurance.api.base import (
    InsuranceView,
    now,
    page,
    require_reauth,
    today,
)
from pfm.insurance.api.base import JsonResponse as Response
from pfm.insurance.application import (
    access,
    claims,
    coverage,
    errors,
    events,
    grants,
    identifiers,
    policies,
    premiums,
    present,
    renewals,
    settings,
    state,
    suggestions,
    targets,
    values,
)
from pfm.insurance.application import tax as tax_app
from pfm.insurance.application.ports import get_ports
from pfm.insurance.infrastructure.models import Policy

NO_STORE = {"Cache-Control": "no-store"}


def body(serializer_class: Any, request: Request, **kw: Any) -> dict[str, Any]:
    ser = serializer_class(data=request.data, **kw)
    ser.is_valid(raise_exception=True)
    return dict(ser.validated_data)


def policy_response(request: Request, actor: Any, policy: Policy, code: int = 200) -> Response:
    vis = access.visibility_map(actor).get(policy.id)
    if vis is None:  # created or changed by someone who cannot read it back: show the card only
        return Response(present.card(policy, today()), status=code)
    return Response(present.detail(policy, vis, today()), status=code)


class PoliciesView(InsuranceView):
    def get(self, request: Request) -> Response:
        actor = self.actor(request)
        include_closed = request.query_params.get("include_closed") == "true"
        person = request.query_params.get("person_id")
        rows = policies.list_for(
            actor,
            status=request.query_params.get("status"),
            policy_type=request.query_params.get("type"),
            person_id=uuid.UUID(person) if person else None,
        )
        if not include_closed and not request.query_params.get("status"):
            rows = [
                p
                for p in rows
                if state.policy_status(p, today()) not in ("matured", "surrendered", "cancelled")
            ]
        names = {p.id: p.name for p in get_ports().people.list_people()}
        out = page([present.card(p, today(), names) for p in rows], request)
        out["totals"] = present.totals(rows, today())
        return Response(out)

    @idempotent
    def post(self, request: Request) -> Response:
        actor = self.actor(request)
        policy, warnings = policies.create(
            actor, audit_actor(request), body(sz.PolicyCreate, request)
        )
        response = policy_response(request, actor, policy, status.HTTP_201_CREATED)
        response.data["warnings"] = warnings
        return response


class PolicyView(InsuranceView):
    def get(self, request: Request, policy_id: uuid.UUID) -> Response:
        actor = self.actor(request)
        policy, vis = access.require(actor, policy_id)
        return Response(present.detail(policy, vis, today()))

    def patch(self, request: Request, policy_id: uuid.UUID) -> Response:
        actor = self.actor(request)
        policy = policies.update(
            actor, audit_actor(request), policy_id, body(sz.PolicyUpdate, request, partial=True)
        )
        return policy_response(request, actor, policy)


class PolicyVoidView(InsuranceView):
    @idempotent
    def post(self, request: Request, policy_id: uuid.UUID) -> Response:
        actor = self.actor(request)
        policy = policies.void(
            actor, audit_actor(request), policy_id, body(sz.Reason, request)["reason"]
        )
        return policy_response(request, actor, policy)


class RevealNumberView(InsuranceView):
    def post(self, request: Request, policy_id: uuid.UUID) -> Response:
        require_reauth(request)
        value, at = identifiers.reveal_number(self.actor(request), audit_actor(request), policy_id)
        return Response({"number": value, "revealed_at": at}, headers=NO_STORE)


class RevealNomineeView(InsuranceView):
    def post(self, request: Request, policy_id: uuid.UUID, nominee_id: uuid.UUID) -> Response:
        require_reauth(request)
        value, at = identifiers.reveal_nominee(
            self.actor(request), audit_actor(request), policy_id, nominee_id
        )
        return Response({"identifier": value, "revealed_at": at}, headers=NO_STORE)


class RenewView(InsuranceView):
    @idempotent
    def post(self, request: Request, policy_id: uuid.UUID) -> Response:
        actor = self.actor(request)
        new = renewals.renew(
            actor, audit_actor(request), policy_id, body(sz.RenewalIn, request), today()
        )
        return policy_response(request, actor, new, status.HTTP_201_CREATED)


class RenewalsView(InsuranceView):
    def get(self, request: Request) -> Response:
        days = int(request.query_params.get("within_days") or 60)
        return Response(renewals.upcoming(self.actor(request), today(), days))


class PremiumsView(InsuranceView):
    def get(self, request: Request, policy_id: uuid.UUID) -> Response:
        return Response(premiums.list_dues(self.actor(request), policy_id, today()))

    @idempotent
    def post(self, request: Request, policy_id: uuid.UUID) -> Response:
        """Set the premium schedule and generate its dues."""
        actor = self.actor(request)
        policy, _ = access.require(actor, policy_id, "premiums", write=True)
        data = body(sz.PremiumIn, request)
        premiums.set_schedule(
            policy,
            amount=data["amount"],
            frequency=data["frequency"],
            first_due_date=data["first_due_date"],
            payer=data.get("default_payer_person_id"),
            payee_hint=data.get("payee_hint"),
            change_reason=data.get("change_reason"),
        )
        return Response(
            premiums.list_dues(actor, policy_id, today()), status=status.HTTP_201_CREATED
        )


class DueProposalsView(InsuranceView):
    def get(self, request: Request, due_id: uuid.UUID) -> Response:
        return Response(premiums.proposals(self.actor(request), due_id))


class DuePaymentsView(InsuranceView):
    @idempotent
    def post(self, request: Request, due_id: uuid.UUID) -> Response:
        data = body(sz.MatchIn, request)
        payment = premiums.match(
            self.actor(request),
            audit_actor(request),
            due_id,
            entry_id=data["entry_id"],
            amount=data.get("amount"),
            payer_person_id=data.get("payer_person_id"),
        )
        return Response(premiums.due_json(payment.due, today()), status=status.HTTP_201_CREATED)


class DueView(InsuranceView):
    def patch(self, request: Request, due_id: uuid.UUID) -> Response:
        due = premiums.set_skipped(
            self.actor(request),
            audit_actor(request),
            due_id,
            body(sz.DuePatch, request, partial=True).get("skipped_reason"),
        )
        return Response(premiums.due_json(due, today()))


class PaymentVoidView(InsuranceView):
    @idempotent
    def post(self, request: Request, payment_id: uuid.UUID) -> Response:
        payment = premiums.void_payment(
            self.actor(request),
            audit_actor(request),
            payment_id,
            body(sz.Reason, request)["reason"],
            now(),
        )
        return Response(premiums.due_json(payment.due, today()))


class EventsView(InsuranceView):
    def get(self, request: Request, policy_id: uuid.UUID) -> Response:
        return Response(events.list_events(self.actor(request), policy_id))

    @idempotent
    def post(self, request: Request, policy_id: uuid.UUID) -> Response:
        event, extra = events.record(
            self.actor(request), audit_actor(request), policy_id, body(sz.EventIn, request), today()
        )
        return Response({**events.event_json(event), **extra}, status=status.HTTP_201_CREATED)


class ValuesView(InsuranceView):
    def get(self, request: Request, policy_id: uuid.UUID) -> Response:
        return Response(values.get(self.actor(request), policy_id, today()))

    @idempotent
    def post(self, request: Request, policy_id: uuid.UUID) -> Response:
        actor = self.actor(request)
        values.add(actor, audit_actor(request), policy_id, body(sz.ValueIn, request), today())
        return Response(values.get(actor, policy_id, today()), status=status.HTTP_201_CREATED)


class ClaimsView(InsuranceView):
    def get(self, request: Request) -> Response:
        pid = request.query_params.get("policy_id")
        return Response(
            page(claims.list_claims(self.actor(request), uuid.UUID(pid) if pid else None), request)
        )

    @idempotent
    def post(self, request: Request) -> Response:
        claim = claims.log(self.actor(request), audit_actor(request), body(sz.ClaimIn, request))
        return Response(claims.claim_json(claim), status=status.HTTP_201_CREATED)


class ClaimView(InsuranceView):
    def get(self, request: Request, claim_id: uuid.UUID) -> Response:
        actor = self.actor(request)
        data = claims.get(actor, claim_id)
        policy = Policy.objects.get(id=data["policy_id"])
        return Response({**data, "remaining_cover": claims.remaining_cover(policy, today())})


class ClaimEventsView(InsuranceView):
    @idempotent
    def post(self, request: Request, claim_id: uuid.UUID) -> Response:
        actor = self.actor(request)
        claims.add_event(actor, audit_actor(request), claim_id, body(sz.ClaimEventIn, request))
        return Response(claims.get(actor, claim_id), status=status.HTTP_201_CREATED)


class ClaimExpensesView(InsuranceView):
    @idempotent
    def post(self, request: Request, claim_id: uuid.UUID) -> Response:
        actor = self.actor(request)
        data = body(sz.ExpenseLink, request)
        claims.link_expense(actor, audit_actor(request), claim_id, data["entry_id"], data["amount"])
        return Response(claims.get(actor, claim_id), status=status.HTTP_201_CREATED)


class CoverageView(InsuranceView):
    def get(self, request: Request) -> Response:
        return Response(coverage.view(self.actor(request), today()))


class RulesView(InsuranceView):
    def get(self, request: Request) -> Response:
        return Response(targets.list_rules(self.actor(request)))


class RuleView(InsuranceView):
    def patch(self, request: Request, rule_id: uuid.UUID) -> Response:
        rule = targets.update_rule(
            self.actor(request),
            audit_actor(request),
            rule_id,
            body(sz.RuleUpdate, request, partial=True),
        )
        return Response(coverage.rule_json(rule))


class TargetsView(InsuranceView):
    @idempotent
    def post(self, request: Request) -> Response:
        actor = self.actor(request)
        targets.create_target(actor, audit_actor(request), body(sz.TargetIn, request), now())
        return Response(coverage.view(actor, today()), status=status.HTTP_201_CREATED)


class TargetRetireView(InsuranceView):
    @idempotent
    def post(self, request: Request, target_id: uuid.UUID) -> Response:
        actor = self.actor(request)
        targets.retire(actor, audit_actor(request), target_id, now())
        return Response(coverage.view(actor, today()))


class GrantsView(InsuranceView):
    def get(self, request: Request) -> Response:
        return Response(page(grants.list_grants(self.actor(request), now()), request))

    @idempotent
    def post(self, request: Request) -> Response:
        grant = grants.create(
            self.actor(request), audit_actor(request), body(sz.GrantIn, request), now()
        )
        return Response(grants.grant_json(grant, now()), status=status.HTTP_201_CREATED)


class GrantView(InsuranceView):
    def patch(self, request: Request, grant_id: uuid.UUID) -> Response:
        grant = grants.update(
            self.actor(request),
            audit_actor(request),
            grant_id,
            body(sz.GrantPatch, request, partial=True),
            now(),
        )
        return Response(grants.grant_json(grant, now()))


class GrantRevokeView(InsuranceView):
    @idempotent
    def post(self, request: Request, grant_id: uuid.UUID) -> Response:
        grant = grants.revoke(self.actor(request), audit_actor(request), grant_id, now())
        return Response(grants.grant_json(grant, now()))


class MyAccessView(InsuranceView):
    def get(self, request: Request) -> Response:
        return Response(grants.my_access(self.actor(request), audit_actor(request), now()))


class SuggestionsView(InsuranceView):
    def get(self, request: Request) -> Response:
        return Response(suggestions.list_pending(self.actor(request)))

    @idempotent
    def post(self, request: Request) -> Response:
        data = body(sz.SuggestionIn, request)
        row = suggestions.create(
            self.actor(request),
            audit_actor(request),
            data["document_id"],
            data["document_kind"],
            data.get("policy_id"),
        )
        if row is None:
            raise errors.NotAvailable(
                "No reader could read this document. Enter the policy by hand."
            )
        return Response(suggestions.suggestion_json(row), status=status.HTTP_201_CREATED)


class SuggestionConfirmView(InsuranceView):
    @idempotent
    def post(self, request: Request, suggestion_id: uuid.UUID) -> Response:
        payload = body(sz.PolicyFields, request, partial=True)
        data = cast(dict[str, Any], request.data)
        extra: dict[str, Any] = {
            k: data[k] for k in ("policy_id", "amount", "as_of_date", "value_kind") if k in data
        }
        if "policy_type" in data:
            payload["policy_type"] = data["policy_type"]
        return Response(
            suggestions.confirm(
                self.actor(request),
                audit_actor(request),
                suggestion_id,
                {**payload, **_coerce(extra)},
                now(),
                today(),
            )
        )


def _coerce(extra: dict[str, Any]) -> dict[str, Any]:
    import datetime as dt

    out = dict(extra)
    if "policy_id" in out:
        out["policy_id"] = uuid.UUID(str(out["policy_id"]))
    if "as_of_date" in out:
        out["as_of_date"] = dt.date.fromisoformat(str(out["as_of_date"]))
    return out


class SuggestionDismissView(InsuranceView):
    @idempotent
    def post(self, request: Request, suggestion_id: uuid.UUID) -> Response:
        row = suggestions.dismiss(self.actor(request), audit_actor(request), suggestion_id, now())
        return Response(suggestions.suggestion_json(row))


class TaxPremiumsView(InsuranceView):
    def get(self, request: Request) -> Response:
        fy = request.query_params.get("financial_year")
        if not fy or not fy.isdigit():
            raise errors.Invalid("Give the financial year, for example financial_year=2026.")
        person = request.query_params.get("person_id")
        return Response(
            tax_app.premiums_for_tax(
                self.actor(request), int(fy), uuid.UUID(person) if person else None
            )
        )


class CheckupsView(InsuranceView):
    def get(self, request: Request) -> Response:
        fy = request.query_params.get("financial_year")
        return Response(tax_app.list_checkups(self.actor(request), int(fy) if fy else None))

    @idempotent
    def post(self, request: Request) -> Response:
        row = tax_app.add_checkup(
            self.actor(request), audit_actor(request), body(sz.CheckupIn, request)
        )
        return Response({"id": str(row.id)}, status=status.HTTP_201_CREATED)


class SettingsView(InsuranceView):
    def get(self, request: Request) -> Response:
        return Response(settings.to_json(settings.get()))

    def patch(self, request: Request) -> Response:
        row = settings.update(
            self.actor(request), audit_actor(request), body(sz.SettingsIn, request, partial=True)
        )
        return Response(settings.to_json(row))
