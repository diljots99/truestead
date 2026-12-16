"""Obligations REST API (contract: specs/008-bills-obligations/contracts/openapi.yaml).

Views validate shape and call the application services; the rules live there so the assistant
and the importers share them.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor, require_owner
from pfm.common.api.paging import paginate
from pfm.common.idempotency import idempotent
from pfm.obligations.api import serializers as s
from pfm.obligations.application import (
    autopay_check,
    bills,
    calendar,
    coverage,
    detail,
    duplicates,
    mandates,
    match_actions,
    obligations,
    parse,
    payments,
    pending_changes,
    rules,
    subscriptions,
    upcoming,
    visibility,
)
from pfm.obligations.application import settings as ob_settings
from pfm.obligations.application.parse import decimal_of
from pfm.obligations.infrastructure.models import Obligation


def _body(serializer_class: Any, request: Request) -> dict[str, Any]:
    ser = serializer_class(data=request.data)
    ser.is_valid(raise_exception=True)
    return dict(ser.validated_data)


def _plain(value: Any) -> Any:
    """Nested serializer output to plain dicts and lists."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


class Base(APIView):
    permission_classes = [IsHouseholdMember]


def _obligation(request: Request, obligation_id: uuid.UUID) -> Obligation:
    return visibility.get_obligation(request_actor(request), obligation_id)


def _occurrence_response(request: Request, occurrence_id: uuid.UUID) -> Response:
    occ = obligations.get_occurrence(request_actor(request), occurrence_id)
    return Response(detail.occurrence_detail(occ))


class UpcomingView(Base):
    def get(self, request: Request) -> Response:
        q = request.query_params
        horizon = int(q.get("horizon_days", 30))
        if not 1 <= horizon <= 365:
            from pfm.common.problems import Problem

            raise Problem("Choose between 1 and 365 days.", code="invalid_horizon")
        filters = {
            "status": q.getlist("status"),
            "account_id": q.get("account_id"),
            "category_id": q.get("category_id"),
            "source": q.get("source"),
            "responsible_person_id": q.get("responsible_person_id"),
            "property": q.get("property"),
        }
        return Response(
            upcoming.upcoming(request_actor(request), horizon, filters, q.get("cursor"))
        )


class CalendarView(Base):
    def get(self, request: Request) -> Response:
        return Response(
            calendar.month(request_actor(request), request.query_params.get("month", ""))
        )


class ObligationsView(Base):
    def get(self, request: Request) -> Response:
        rows = visibility.visible_obligations(request_actor(request)).order_by("payee_label", "id")
        if request.query_params.get("state"):
            rows = rows.filter(state=request.query_params["state"])
        if request.query_params.get("kind"):
            rows = rows.filter(kind=request.query_params["kind"])
        items, nxt = paginate(rows, request.query_params.get("cursor"))
        return Response(
            {"items": [obligations.obligation_json(o) for o in items], "next_cursor": nxt}
        )

    @idempotent
    def post(self, request: Request) -> Response:
        data = _plain(_body(s.ObligationCreateIn, request))
        ob = obligations.create(
            request_actor(request), audit_actor(request), parse.obligation_from(data)
        )
        return Response(obligations.obligation_json(ob), status=status.HTTP_201_CREATED)


class ObligationView(Base):
    def get(self, request: Request, obligation_id: uuid.UUID) -> Response:
        return Response(obligations.obligation_json(_obligation(request, obligation_id)))

    def patch(self, request: Request, obligation_id: uuid.UUID) -> Response:
        ob = _obligation(request, obligation_id)
        fields = _plain(_body(s.ObligationUpdateIn, request))
        if "new_terms" in fields:
            fields["new_terms"] = parse.terms_from(fields["new_terms"])
        ob = obligations.update(request_actor(request), audit_actor(request), ob, fields)
        return Response(obligations.obligation_json(ob))


class ObligationEndView(Base):
    @idempotent
    def post(self, request: Request, obligation_id: uuid.UUID) -> Response:
        ob = _obligation(request, obligation_id)
        d = _body(s.EndIn, request)
        ob = obligations.end(request_actor(request), audit_actor(request), ob, d["ended_on"])
        return Response(obligations.obligation_json(ob))


class ObligationOccurrencesView(Base):
    def get(self, request: Request, obligation_id: uuid.UUID) -> Response:
        from pfm.common.clock import household_today
        from pfm.obligations.application import read_model

        rows = obligations.list_for_obligation(request_actor(request), obligation_id)
        items, nxt = paginate(rows, request.query_params.get("cursor"))
        return Response(
            {"items": read_model.summaries(items, household_today()), "next_cursor": nxt}
        )


class ObligationDuplicatesView(Base):
    def get(self, request: Request, obligation_id: uuid.UUID) -> Response:
        return Response(duplicates.candidates_for(request_actor(request), obligation_id))


class DuplicateMergeView(Base):
    @idempotent
    def post(self, request: Request, candidate_id: uuid.UUID) -> Response:
        ob = duplicates.merge(request_actor(request), audit_actor(request), candidate_id)
        return Response(obligations.obligation_json(ob))


class DuplicateDismissView(Base):
    def post(self, request: Request, candidate_id: uuid.UUID) -> Response:
        duplicates.dismiss(request_actor(request), candidate_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class OccurrenceView(Base):
    def get(self, request: Request, occurrence_id: uuid.UUID) -> Response:
        return _occurrence_response(request, occurrence_id)


def bill_data(d: dict[str, Any]) -> bills.BillData:
    def money(name: str) -> Decimal | None:
        value = d.get(name)
        return None if value is None else decimal_of(value["amount"], name)

    due = money("amount_due")
    assert due is not None
    return bills.BillData(
        amount_due=due,
        due_date=d.get("due_date"),
        document_id=d.get("document_id"),
        bill_number=d.get("bill_number"),
        consumer_number=d.get("consumer_number"),
        period_start=d.get("period_start"),
        period_end=d.get("period_end"),
        units_used=decimal_of(d.get("units_used"), "units_used"),
        reading_previous=decimal_of(d.get("reading_previous"), "reading_previous"),
        reading_current=decimal_of(d.get("reading_current"), "reading_current"),
        previous_balance=money("previous_balance"),
        current_charges=money("current_charges"),
        taxes=money("taxes"),
        rebates=money("rebates"),
        late_fees=money("late_fees"),
        amount_after_due=money("amount_after_due"),
        extras=d.get("extras") or {},
        components=[
            (c["label"], decimal_of(c["amount"]["amount"], "components") or Decimal(0), c["kind"])
            for c in d.get("components", [])
        ],
    )


class OccurrenceBillView(Base):
    def put(self, request: Request, occurrence_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        occ = obligations.get_occurrence(actor, occurrence_id)
        data = bill_data(_plain(_body(s.BillIn, request)))
        bills.record(actor, audit_actor(request), occ, data)
        return _occurrence_response(request, occurrence_id)


class OccurrenceSkipView(Base):
    @idempotent
    def post(self, request: Request, occurrence_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        obligations.skip(
            actor, audit_actor(request), obligations.get_occurrence(actor, occurrence_id)
        )
        return _occurrence_response(request, occurrence_id)


class OccurrenceWaiveView(Base):
    @idempotent
    def post(self, request: Request, occurrence_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        d = _body(s.WaiveIn, request)
        obligations.waive(
            actor,
            audit_actor(request),
            obligations.get_occurrence(actor, occurrence_id),
            d["outcome"],
            d["reason"],
        )
        return _occurrence_response(request, occurrence_id)


class OccurrenceRestoreView(Base):
    @idempotent
    def post(self, request: Request, occurrence_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        obligations.restore(
            actor, audit_actor(request), obligations.get_occurrence(actor, occurrence_id)
        )
        return _occurrence_response(request, occurrence_id)


class OccurrenceMatchesView(Base):
    @idempotent
    def post(self, request: Request, occurrence_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        occ = obligations.get_occurrence(actor, occurrence_id)
        d = _plain(_body(s.MatchIn, request))
        amount = decimal_of(d["amount"]["amount"], "amount")
        assert amount is not None
        match = match_actions.manual_match(
            actor, audit_actor(request), occ, d["entry_id"], d["line_id"], amount
        )
        return Response(match_actions.match_json(match), status=status.HTTP_201_CREATED)


class MatchView(Base):
    def delete(self, request: Request, match_id: uuid.UUID) -> Response:
        match = match_actions.unmatch(request_actor(request), audit_actor(request), match_id)
        return Response(match_actions.match_json(match))


class MatchProposalsView(Base):
    def get(self, request: Request) -> Response:
        rows, nxt = match_actions.open_proposals(
            request_actor(request), request.query_params.get("cursor")
        )
        return Response(
            {"items": [match_actions.proposal_json(p) for p in rows], "next_cursor": nxt}
        )


class ProposalAcceptView(Base):
    @idempotent
    def post(self, request: Request, proposal_id: uuid.UUID) -> Response:
        match = match_actions.accept_proposal(
            request_actor(request), audit_actor(request), proposal_id
        )
        return Response(match_actions.match_json(match), status=status.HTTP_201_CREATED)


class ProposalRejectView(Base):
    def post(self, request: Request, proposal_id: uuid.UUID) -> Response:
        match_actions.reject_proposal(request_actor(request), proposal_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


def _new_payment(d: dict[str, Any]) -> payments.NewPayment:
    def amount_of(value: dict[str, str], field: str) -> Decimal:
        out = decimal_of(value["amount"], field)
        assert out is not None
        return out

    return payments.NewPayment(
        from_account_id=d["from_account_id"],
        date=d["date"],
        method=d["method"],
        bills=tuple(
            payments.BillAmount(b["occurrence_id"], amount_of(b["amount"], "amount"))
            for b in d["bills"]
        ),
        reference=d.get("reference", ""),
        total=amount_of(d["total"], "total") if "total" in d else None,
    )


class BillPaymentsView(Base):
    def get(self, request: Request) -> Response:
        rows, nxt = payments.list_payments(
            request_actor(request), request.query_params.get("cursor")
        )
        return Response({"items": rows, "next_cursor": nxt})

    @idempotent
    def post(self, request: Request) -> Response:
        data = _new_payment(_plain(_body(s.BillPaymentIn, request)))
        made = payments.record_payment(request_actor(request), audit_actor(request), data)
        return Response(made, status=status.HTTP_201_CREATED)


class BillPaymentView(Base):
    def get(self, request: Request, line_id: uuid.UUID) -> Response:
        return Response(payments.get_payment(request_actor(request), line_id))


class BillPaymentReverseView(Base):
    @idempotent
    def post(self, request: Request, line_id: uuid.UUID) -> Response:
        return Response(
            payments.reverse_payment(request_actor(request), audit_actor(request), line_id)
        )


class CreditsView(Base):
    def get(self, request: Request) -> Response:
        return Response(
            [
                match_actions.credit_json(c)
                for c in match_actions.list_credits(request_actor(request))
            ]
        )


class CreditAssignView(Base):
    @idempotent
    def post(self, request: Request, credit_id: uuid.UUID) -> Response:
        d = _body(s.AssignIn, request)
        credit = match_actions.assign_credit(
            request_actor(request), credit_id, d.get("occurrence_id"), d["dismiss"]
        )
        return Response(match_actions.credit_json(credit))


class CoverageCreateView(Base):
    @idempotent
    def post(self, request: Request, obligation_id: uuid.UUID) -> Response:
        ob = _obligation(request, obligation_id)
        d = _body(s.CoverageIn, request)
        cov = coverage.create(
            request_actor(request),
            audit_actor(request),
            ob,
            d["match_id"],
            d["first_occurrence_id"],
            d["periods_covered"],
            d.get("offer_text"),
            d.get("offer_paid_periods"),
            d.get("offer_free_periods"),
        )
        return Response(coverage.coverage_json(cov), status=status.HTTP_201_CREATED)


class CoverageView(Base):
    def delete(self, request: Request, coverage_id: uuid.UUID) -> Response:
        cov = coverage.void(request_actor(request), audit_actor(request), coverage_id)
        return Response(coverage.coverage_json(cov))


class MandatesView(Base):
    def get(self, request: Request, obligation_id: uuid.UUID) -> Response:
        rows = mandates.for_obligation(request_actor(request), obligation_id)
        return Response([mandates.mandate_json(m) for m in rows])

    @idempotent
    def post(self, request: Request, obligation_id: uuid.UUID) -> Response:
        ob = _obligation(request, obligation_id)
        d = _plain(_body(s.MandateIn, request))
        m = mandates.create(request_actor(request), audit_actor(request), ob, d)
        return Response(mandates.mandate_json(m), status=status.HTTP_201_CREATED)


class MandateView(Base):
    def patch(self, request: Request, mandate_id: uuid.UUID) -> Response:
        d = _plain(_body(s.MandateIn, request))
        m = mandates.update(request_actor(request), audit_actor(request), mandate_id, d)
        return Response(mandates.mandate_json(m))


class AutopayChecksView(Base):
    def get(self, request: Request) -> Response:
        return Response(autopay_check.preview(request_actor(request)))


class SubscriptionsView(Base):
    def get(self, request: Request) -> Response:
        return Response(
            subscriptions.listing(
                request_actor(request),
                request.query_params.get("status"),
                request.query_params.get("cursor"),
            )
        )

    @idempotent
    def post(self, request: Request) -> Response:
        d = _plain(_body(s.SubscriptionCreateIn, request))
        price, currency = parse.money_of(d.get("price"), "price")
        sub = subscriptions.create(
            request_actor(request),
            audit_actor(request),
            provider=d.get("provider"),
            plan=d.get("plan"),
            price=price,
            currency=currency,
            status=d["status"],
            started_on=d.get("started_on"),
            trial_ends_on=d.get("trial_ends_on"),
            payment_method_label=d.get("payment_method_label"),
            category_id=d.get("category_id"),
            terms=parse.terms_from(d["terms"]),
            proposal_id=d.get("proposal_id"),
        )
        return Response(subscriptions.sub_json(sub), status=status.HTTP_201_CREATED)


class SubscriptionView(Base):
    def get(self, request: Request, subscription_id: uuid.UUID) -> Response:
        return Response(
            subscriptions.sub_json(subscriptions.get(request_actor(request), subscription_id))
        )

    def patch(self, request: Request, subscription_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        d = _plain(_body(s.SubscriptionUpdateIn, request))
        if "price" in d:
            d["price"] = parse.money_of(d["price"], "price")[0]
        sub = subscriptions.update(
            actor, audit_actor(request), subscriptions.get(actor, subscription_id), d
        )
        return Response(subscriptions.sub_json(sub))


class SubscriptionAlertAnswerView(Base):
    @idempotent
    def post(self, request: Request, alert_id: uuid.UUID) -> Response:
        d = _plain(_body(s.AnswerIn, request))
        new_price = parse.money_of(d.get("new_price"), "new_price")[0]
        sub = subscriptions.answer_alert(
            request_actor(request), audit_actor(request), alert_id, d["answer"], new_price
        )
        return Response(subscriptions.sub_json(sub))


class SettingsView(Base):
    def get(self, request: Request) -> Response:
        return Response({"auto_match_mode": ob_settings.get_mode()})

    def patch(self, request: Request) -> Response:
        require_owner(request)
        d = _body(s.SettingsIn, request)
        return Response(
            {"auto_match_mode": ob_settings.set_mode(audit_actor(request), d["auto_match_mode"])}
        )


class ReminderRulesView(Base):
    def get(self, request: Request) -> Response:
        return Response(rules.listing())

    def put(self, request: Request) -> Response:
        require_owner(request)
        row = rules.put(audit_actor(request), _plain(_body(s.RuleIn, request)))
        return Response(rules.rule_json(row))


class PendingChangesView(Base):
    def get(self, request: Request) -> Response:
        require_owner(request)
        return Response([pending_changes.pending_json(p) for p in pending_changes.listing()])

    @idempotent
    def post(self, request: Request) -> Response:
        d = _body(s.PendingIn, request)
        row = pending_changes.propose(audit_actor(request), d["kind"], d["payload"], "connector")
        return Response(pending_changes.pending_json(row), status=status.HTTP_202_ACCEPTED)


class PendingConfirmView(Base):
    @idempotent
    def post(self, request: Request, change_id: uuid.UUID) -> Response:
        require_owner(request)
        row = pending_changes.confirm(request_actor(request), audit_actor(request), change_id)
        return Response(pending_changes.pending_json(row))


class PendingRejectView(Base):
    @idempotent
    def post(self, request: Request, change_id: uuid.UUID) -> Response:
        require_owner(request)
        row = pending_changes.reject(request_actor(request), audit_actor(request), change_id)
        return Response(pending_changes.pending_json(row))
