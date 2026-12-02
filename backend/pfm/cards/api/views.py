"""Cards API (contracts/openapi.yaml). Every view is thin: parse, call the application, return."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.accounts.application import card_port
from pfm.cards.api import serializers as s
from pfm.cards.application import (
    add_ons,
    bills,
    costs,
    cycle,
    disputes,
    emi,
    holders,
    limits,
    manual_bill,
    outside_payments,
    owed,
    profiles,
    rewards,
    statements,
    utilisation,
)
from pfm.cards.application import settings as card_settings
from pfm.cards.application.dto import PlanTerms
from pfm.cards.application.statements import current_day
from pfm.cards.infrastructure.models import EmiPlan
from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.common.idempotency import idempotent
from pfm.common.problems import NotVisible, Problem


class CardView(APIView):
    permission_classes = [IsHouseholdMember]


def _card_json(actor: Any, card: card_port.CardAccount) -> dict[str, Any]:
    profile = profiles.profile_for(card.id)
    day = current_day()
    amounts = owed.owed_as_of(profile, card, day)
    threshold = card_settings.get().utilisation_threshold
    util = utilisation_one(profile, card, day, threshold)
    latest = statements.current_statements(profile)[:1]
    return {
        "account_id": str(card.id),
        "nickname": card.nickname,
        "last4": card.last4,
        "network": card.network,
        "state": card.state,
        "variant": profile.variant,
        "predecessor_account_id": str(profile.predecessor.account_id)
        if profile.predecessor
        else None,
        "point_value": bills.money(profile.point_value, card.currency),
        "limit": bills.money(util.limit, card.currency) if util.limit is not None else None,
        "utilisation": {
            "percent": str(util.percent) if util.percent is not None else None,
            "state": util.state,
        },
        "owed": owed.owed_json(amounts, card.currency),
        "latest_bill": bills.one_bill(profile, card, latest[0].id) if latest else None,
        "holders": holders.card_holders_json(actor, card.id)["holders"],
    }


def utilisation_one(profile: Any, card: Any, day: dt.date, threshold: Any) -> Any:
    return utilisation._one(profile, card, day, threshold)[1]


def _page(rows: list[Any]) -> Response:
    return Response({"results": rows, "next_cursor": None})


class CardListView(CardView):
    def get(self, request: Request) -> Response:
        actor = request_actor(request)
        return _page([_card_json(actor, c) for c in card_port.list_cards(actor)])


class CardDetailView(CardView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        return Response(_card_json(actor, card_port.get_card(actor, account_id)))

    def patch(self, request: Request, account_id: uuid.UUID) -> Response:
        body = s.ProfileIn(data=request.data)
        body.is_valid(raise_exception=True)
        actor = request_actor(request)
        profiles.update_profile(actor, audit_actor(request), account_id, dict(body.validated_data))
        return Response(_card_json(actor, card_port.get_card(actor, account_id)))


class LimitsView(CardView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        profile, card = profiles.visible_profile(request_actor(request), account_id)
        return _page([limits.limit_json(v, card.currency) for v in limits.versions(profile)])

    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        body = s.LimitIn(data=request.data)
        body.is_valid(raise_exception=True)
        row = limits.set_limit(
            request_actor(request),
            audit_actor(request),
            account_id,
            body.validated_data["effective_from"],
            body.validated_data["limit"],
        )
        return Response(limits.limit_json(row, "INR"), status=status.HTTP_201_CREATED)


class CycleView(CardView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        profile, _ = profiles.visible_profile(request_actor(request), account_id)
        return Response(cycle.cycle_json(profile))

    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        body = s.CycleIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        cycle.set_cycle(
            request_actor(request),
            audit_actor(request),
            account_id,
            effective_from=d["effective_from"],
            statement_day=d["statement_day"],
            due_days=d["due_days"],
            monthly_rate=d.get("monthly_rate"),
            gst_rate=d.get("gst_rate"),
            confirm_proposal=d["confirm_proposal"],
        )
        profile, _ = profiles.visible_profile(request_actor(request), account_id)
        return Response(cycle.cycle_json(profile), status=status.HTTP_201_CREATED)


class StatementsView(CardView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        profile, card = profiles.visible_profile(request_actor(request), account_id)
        return _page(
            [
                statements.statement_json(st, card.currency)
                for st in statements.current_statements(profile)
            ]
        )

    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        body = s.ManualBillIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        row = manual_bill.record_manual(
            request_actor(request),
            audit_actor(request),
            account_id,
            statement_date=d["statement_date"],
            due_date=d["due_date"],
            total_due=d["total_due"],
            minimum_due=d["minimum_due"],
            period_start=d.get("period_start"),
            period_end=d.get("period_end"),
        )
        return Response(statements.statement_json(row), status=status.HTTP_201_CREATED)


class StatementDetailView(CardView):
    def get(self, request: Request, account_id: uuid.UUID, statement_id: uuid.UUID) -> Response:
        profile, card = profiles.visible_profile(request_actor(request), account_id)
        row = profile.statements.filter(id=statement_id).first()
        if row is None:
            raise NotVisible("No such statement.")
        return Response(statements.statement_json(row, card.currency))


class BillsView(CardView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        profile, card = profiles.visible_profile(request_actor(request), account_id)
        return _page(bills.bills_of(profile, card))


class BillDetailView(CardView):
    def get(self, request: Request, account_id: uuid.UUID, statement_id: uuid.UUID) -> Response:
        profile, card = profiles.visible_profile(request_actor(request), account_id)
        return Response(bills.one_bill(profile, card, statement_id))


class DuesView(CardView):
    def get(self, request: Request) -> Response:
        actor = request_actor(request)
        today = current_day()
        rows: list[dict[str, Any]] = []
        for card in card_port.list_cards(actor):
            rows += [b for b in bills.open_bills(profiles.profile_for(card.id), card, today)]
        rows.sort(key=lambda b: (b["due_date"] or "9999", b["card"]["nickname"]))
        return _page(rows)


class OutsidePaymentsView(CardView):
    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        body = s.OutsidePaymentIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        row = outside_payments.record(
            request_actor(request),
            audit_actor(request),
            account_id,
            entry_id=d["entry_id"],
            treatment=d["treatment"],
            payer_person_id=d.get("payer_person_id"),
            payer_name=d.get("payer_name"),
            confirmed=d["confirmed"],
        )
        return Response(outside_payments.outside_json(row), status=status.HTTP_201_CREATED)


class PlansView(CardView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        profile, card = profiles.visible_profile(request_actor(request), account_id)
        return _page(
            [
                emi.plan_json(p, card.currency)
                for p in EmiPlan.objects.filter(profile=profile).order_by("start_date")
            ]
        )

    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        body = s.PlanIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        plan = emi.create_owner_plan(
            request_actor(request),
            audit_actor(request),
            account_id,
            PlanTerms(
                d["principal"],
                d.get("annual_rate"),
                d.get("tenure_months"),
                d.get("instalment_amount"),
                d.get("processing_fee"),
            ),
            d["start_date"],
            d.get("source_entry_id"),
        )
        return Response(emi.plan_json(plan), status=status.HTTP_201_CREATED)


class PlanDetailView(CardView):
    def get(self, request: Request, account_id: uuid.UUID, plan_id: uuid.UUID) -> Response:
        profile, _ = profiles.visible_profile(request_actor(request), account_id)
        return Response(emi.plan_json(emi.get_plan(plan_id, profile)))


class PlanPreCloseView(CardView):
    @idempotent
    def post(self, request: Request, account_id: uuid.UUID, plan_id: uuid.UUID) -> Response:
        profile, _ = profiles.visible_profile(request_actor(request), account_id)
        plan = emi.pre_close(
            request_actor(request), audit_actor(request), emi.get_plan(plan_id, profile)
        )
        return Response(emi.plan_json(plan))


class AllPlansView(CardView):
    def get(self, request: Request) -> Response:
        actor = request_actor(request)
        state = request.query_params.get("state")
        rows: list[dict[str, Any]] = []
        for card in card_port.list_cards(actor, True):
            qs = EmiPlan.objects.filter(profile=profiles.profile_for(card.id))
            if state:
                qs = qs.filter(state=state)
            rows += [emi.plan_json(p, card.currency) for p in qs]
        return _page(rows)


class UtilisationView(CardView):
    def get(self, request: Request) -> Response:
        return Response(utilisation.utilisation_json(request_actor(request)))


class TrendView(CardView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        return Response(utilisation.trend_json(request_actor(request), account_id))


class CostsView(CardView):
    def get(self, request: Request) -> Response:
        year = request.query_params.get("financial_year")
        if year is not None and not year.isdigit():
            raise Problem("financial_year is the year the April-March year starts, like 2025.")
        return Response(
            costs.costs_json(
                request_actor(request),
                int(year) if year else None,
                s.query_date(request.query_params.get("from"), "from"),
                s.query_date(request.query_params.get("to"), "to"),
            )
        )


class CostLinesView(CardView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        start = s.query_date(request.query_params.get("from"), "from")
        end = s.query_date(request.query_params.get("to"), "to")
        if start is None or end is None:
            raise Problem("Give from and to dates.")
        return _page(
            costs.lines_json(
                request_actor(request),
                account_id,
                start,
                end,
                request.query_params.get("charge_type"),
            )
        )


class LineTypeView(CardView):
    def put(self, request: Request, account_id: uuid.UUID, entry_id: uuid.UUID) -> Response:
        body = s.LineTypeIn(data=request.data)
        body.is_valid(raise_exception=True)
        row = costs.set_line_type(
            request_actor(request),
            audit_actor(request),
            account_id,
            entry_id,
            body.validated_data["charge_type"],
        )
        return Response(
            {
                "entry_id": str(entry_id),
                "charge_type": row.charge_type,
                "confidence": row.confidence,
            }
        )


class RewardsView(CardView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        return Response(rewards.rewards_json(request_actor(request), account_id))


class AddOnsView(CardView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        return Response(add_ons.list_json(request_actor(request), account_id))

    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        body = s.AddOnIn(data=request.data)
        body.is_valid(raise_exception=True)
        row = add_ons.create(
            request_actor(request),
            audit_actor(request),
            account_id,
            holder_person_id=body.validated_data["holder_person_id"],
            last4=body.validated_data["last4"],
        )
        return Response(add_ons.add_on_json(row), status=status.HTTP_201_CREATED)


class AddOnCloseView(CardView):
    @idempotent
    def post(self, request: Request, account_id: uuid.UUID, add_on_id: uuid.UUID) -> Response:
        row = add_ons.close(request_actor(request), audit_actor(request), account_id, add_on_id)
        return Response(add_ons.add_on_json(row))


class DisputesView(CardView):
    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        return _page(disputes.list_json(request_actor(request), account_id))

    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        body = s.DisputeIn(data=request.data)
        body.is_valid(raise_exception=True)
        row = disputes.mark(
            request_actor(request),
            audit_actor(request),
            account_id,
            body.validated_data["entry_id"],
            body.validated_data.get("note"),
        )
        return Response(disputes.dispute_json(row), status=status.HTTP_201_CREATED)


class DisputeDetailView(CardView):
    def patch(self, request: Request, account_id: uuid.UUID, dispute_id: uuid.UUID) -> Response:
        body = s.DisputeResolveIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        row = disputes.resolve(
            request_actor(request),
            audit_actor(request),
            account_id,
            dispute_id,
            state=d["state"],
            reversal_entry_id=d.get("reversal_entry_id"),
            note=d.get("note"),
        )
        return Response(disputes.dispute_json(row))


class SettingsView(CardView):
    def get(self, request: Request) -> Response:
        return Response(card_settings.settings_json(card_settings.get()))

    def put(self, request: Request) -> Response:
        body = s.SettingsIn(data=request.data)
        body.is_valid(raise_exception=True)
        row = card_settings.update(
            request_actor(request),
            audit_actor(request),
            utilisation_threshold=body.validated_data["utilisation_threshold"],
            default_gst_rate=body.validated_data["default_gst_rate"],
        )
        return Response(card_settings.settings_json(row))
