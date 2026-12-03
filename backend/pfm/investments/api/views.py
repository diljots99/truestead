"""Investments API (contracts/openapi.yaml). Thin views: parse, call the application, return.

There is no field anywhere for a broker or exchange credential, an order or a trade instruction:
unknown request fields are refused. Full identifiers are never in a response except from the
re-authenticated reveal endpoint.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db.models import Q
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.common.clock import household_today
from pfm.common.idempotency import idempotent
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.auth import RequiresRecentReauth
from pfm.identity.application.membership import current_tenant
from pfm.investments.application import (
    allocation,
    cash_legs,
    corporate_actions,
    discrepancies,
    holdings,
    identifiers,
    metals,
    portfolio,
    prices,
    reallocation,
    reports,
    retirement,
    returns,
    shares,
    sips,
    stated_values,
)
from pfm.investments.application import transactions as txns
from pfm.investments.infrastructure.models import (
    HoldingDiscrepancy,
    Instrument,
    InvestmentTransaction,
    MetalItem,
)


class Strict(serializers.Serializer):  # type: ignore[type-arg]
    """Unknown fields are refused, so a credential or order field sent by mistake is rejected."""

    def to_internal_value(self, data: Any) -> Any:
        unknown = sorted(set(data) - set(self.fields)) if isinstance(data, dict) else []
        if unknown:
            raise serializers.ValidationError(
                {n: "This field isn't accepted here." for n in unknown}
            )
        return super().to_internal_value(data)


class ShareIn(Strict):
    person_id = serializers.UUIDField()
    legal_pct = serializers.DecimalField(max_digits=9, decimal_places=6, coerce_to_string=False)
    responsibility_pct = serializers.DecimalField(
        max_digits=9, decimal_places=6, coerce_to_string=False, required=False, allow_null=True
    )


class HoldingIn(Strict):
    kind = serializers.CharField()
    display_name = serializers.CharField()
    effective_from = serializers.DateField()
    shares = ShareIn(many=True)
    instrument_id = serializers.UUIDField(required=False, allow_null=True)
    identifier = serializers.CharField(required=False, allow_null=True)
    identifier_kind = serializers.CharField(required=False, allow_null=True)
    currency = serializers.CharField(required=False, default="INR")
    tier = serializers.CharField(required=False, allow_null=True)
    ledger_treatment = serializers.CharField(required=False, default="ledger_started")
    foreign_asset = serializers.BooleanField(required=False, allow_null=True)
    custom_kind = serializers.CharField(required=False, allow_null=True)
    terms = serializers.DictField(required=False)


class ChargeIn(Strict):
    kind = serializers.CharField()
    amount = serializers.DecimalField(max_digits=19, decimal_places=4, coerce_to_string=False)


class TransactionIn(Strict):
    holding_id = serializers.UUIDField()
    type = serializers.CharField()
    trade_date = serializers.DateField()
    quantity = serializers.DecimalField(
        max_digits=30, decimal_places=18, coerce_to_string=False, required=False, allow_null=True
    )
    price = serializers.DecimalField(
        max_digits=24, decimal_places=8, coerce_to_string=False, required=False, allow_null=True
    )
    gross_amount = serializers.DecimalField(
        max_digits=19, decimal_places=4, coerce_to_string=False, required=False, allow_null=True
    )
    charges = ChargeIn(many=True, required=False)
    treatment = serializers.CharField(required=False, allow_null=True)
    description = serializers.CharField(required=False, allow_blank=True, default="")


class ReverseIn(Strict):
    reason = serializers.CharField()


class CorporateActionIn(Strict):
    instrument_id = serializers.UUIDField()
    kind = serializers.CharField()
    effective_date = serializers.DateField()
    ratio_num = serializers.IntegerField(min_value=1)
    ratio_den = serializers.IntegerField(min_value=1)
    new_instrument_id = serializers.UUIDField(required=False, allow_null=True)
    source_note = serializers.CharField(required=False, allow_blank=True, default="")
    rights_price = serializers.DecimalField(
        max_digits=24, decimal_places=8, coerce_to_string=False, required=False, allow_null=True
    )


class StatedValueIn(Strict):
    as_of = serializers.DateField()
    amount = serializers.DecimalField(max_digits=19, decimal_places=4, coerce_to_string=False)
    source_kind = serializers.CharField()
    basis_note = serializers.CharField(required=False, allow_null=True)


class TargetIn(Strict):
    effective_from = serializers.DateField()
    parts = serializers.DictField(child=serializers.DecimalField(max_digits=9, decimal_places=6))


class MetalItemIn(Strict):
    metal = serializers.CharField()
    description = serializers.CharField()
    weight_grams = serializers.DecimalField(max_digits=19, decimal_places=4, coerce_to_string=False)
    purity = serializers.CharField()
    purity_per_mille = serializers.IntegerField(required=False, allow_null=True)
    effective_from = serializers.DateField()
    shares = ShareIn(many=True)
    purchase_date = serializers.DateField(required=False, allow_null=True)
    cost = serializers.DecimalField(
        max_digits=19, decimal_places=4, coerce_to_string=False, required=False, allow_null=True
    )
    making_charges = serializers.DecimalField(
        max_digits=19, decimal_places=4, coerce_to_string=False, required=False, allow_null=True
    )


class PledgeIn(Strict):
    loan_id = serializers.UUIDField()
    from_date = serializers.DateField()


class ReleaseIn(Strict):
    on = serializers.DateField()


class SipIn(Strict):
    holding_id = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=19, decimal_places=4, coerce_to_string=False)
    day_of_month = serializers.IntegerField(min_value=1, max_value=31)
    start_date = serializers.DateField()


class SipStatusIn(Strict):
    status = serializers.CharField()
    on = serializers.DateField(required=False, allow_null=True)


class ResolveIn(Strict):
    status = serializers.CharField()
    note = serializers.CharField(required=False, allow_null=True, allow_blank=True)


class MatchIn(Strict):
    entry_id = serializers.UUIDField()
    line_no = serializers.IntegerField(min_value=1)


def _body(serializer: type[Strict], request: Request) -> dict[str, Any]:
    body = serializer(data=request.data)
    body.is_valid(raise_exception=True)
    return dict(body.validated_data)


def _raw_shares(rows: list[dict[str, Any]]) -> list[tuple[uuid.UUID, Decimal, Decimal | None]]:
    return [(r["person_id"], r["legal_pct"], r.get("responsibility_pct")) for r in rows]


def _today() -> dt.date:
    return household_today(current_tenant().time_zone)


def _as_of(request: Request) -> dt.date:
    raw = request.query_params.get("as_of")
    try:
        return dt.date.fromisoformat(raw) if raw else _today()
    except ValueError as exc:
        raise Problem("as_of must be a date like 2026-03-31.") from exc


def _page(rows: list[Any]) -> Response:
    return Response({"results": rows, "next_cursor": None})


def txn_json(row: InvestmentTransaction) -> dict[str, Any]:
    def text(value: Any) -> str | None:
        return None if value is None else f"{value:f}"

    return {
        "id": str(row.id),
        "holding_id": str(row.holding_id),
        "type": row.type,
        "trade_date": row.trade_date.isoformat(),
        "quantity": text(row.quantity),
        "price": text(row.price),
        "gross_amount": text(row.gross_amount),
        "net_amount": text(row.net_amount),
        "cash_leg_status": row.cash_leg_status,
        "fact_status": row.fact_status,
        "charges": txns.charges_of(row),
    }


class InvestView(APIView):
    permission_classes = [IsHouseholdMember]


# ------------------------------------------------------------------------------ holdings


class PortfolioView(InvestView):
    def get(self, request: Request) -> Response:
        view = request.query_params.get("view", "responsibility")
        return Response(
            portfolio.portfolio_summary(request_actor(request), _as_of(request), view=view)
        )


class HoldingsView(InvestView):
    def get(self, request: Request) -> Response:
        actor, day = request_actor(request), _as_of(request)
        rows = [
            portfolio.holding_json(portfolio.view_of(h, day), day)
            for h in holdings.visible_holdings(actor)
        ]
        return _page(rows)

    @idempotent
    def post(self, request: Request) -> Response:
        d = _body(HoldingIn, request)
        custom = (
            holdings.CustomSpec(d["custom_kind"], d["display_name"], d.get("terms", {}))
            if d.get("custom_kind")
            else None
        )
        spec = holdings.HoldingSpec(
            kind=d["kind"],
            display_name=d["display_name"],
            shares=_raw_shares(d["shares"]),
            effective_from=d["effective_from"],
            currency=d["currency"],
            instrument_id=d.get("instrument_id"),
            custom=custom,
            identifier=d.get("identifier"),
            identifier_kind=d.get("identifier_kind"),
            tier=d.get("tier"),
            ledger_treatment=d["ledger_treatment"],
            foreign_asset=d.get("foreign_asset"),
        )
        actor = request_actor(request)
        holding = holdings.create_holding(actor, audit_actor(request), spec)
        day = _today()
        return Response(
            portfolio.holding_json(portfolio.view_of(holding, day), day),
            status=status.HTTP_201_CREATED,
        )


class HoldingDetailView(InvestView):
    def get(self, request: Request, holding_id: uuid.UUID) -> Response:
        holding = holdings.get_holding(request_actor(request), holding_id)
        day = _as_of(request)
        return Response(portfolio.holding_json(portfolio.view_of(holding, day), day))


class LotsView(InvestView):
    def get(self, request: Request, holding_id: uuid.UUID) -> Response:
        holding = holdings.get_holding(request_actor(request), holding_id)
        return _page(portfolio.lots_json(holding, _as_of(request)))


class ValuationView(InvestView):
    def get(self, request: Request, holding_id: uuid.UUID) -> Response:
        holding = holdings.get_holding(request_actor(request), holding_id)
        day = _as_of(request)
        detail = portfolio.holding_json(portfolio.view_of(holding, day), day)
        keys = ("value", "value_status", "value_source", "value_date", "value_note", "stale")
        return Response({k: detail[k] for k in keys} | {"as_of": detail["as_of"]})


def _shares_response(holding: Any, code: int = status.HTTP_200_OK) -> Response:
    rows = [
        {
            "person_id": str(s.person_id),
            "legal_pct": f"{s.legal_pct:f}",
            "responsibility_pct": f"{s.responsibility_pct:f}",
        }
        for s in shares.shares_for(holding, _today())
    ]
    return Response({"results": rows, "next_cursor": None}, status=code)


class SharesView(InvestView):
    def get(self, request: Request, holding_id: uuid.UUID) -> Response:
        holding = holdings.get_holding(request_actor(request), holding_id)
        return _shares_response(holding)

    @idempotent
    def post(self, request: Request, holding_id: uuid.UUID) -> Response:
        class In(Strict):
            effective_from = serializers.DateField()
            shares = ShareIn(many=True)
            reason = serializers.CharField(required=False, allow_null=True)

        d = _body(In, request)
        actor = request_actor(request)
        holding = holdings.get_holding(actor, holding_id)
        shares.add_version(
            actor,
            audit_actor(request),
            holding,
            d["effective_from"],
            _raw_shares(d["shares"]),
            d.get("reason"),
        )
        return _shares_response(holding, status.HTTP_201_CREATED)


class RevealIdentifierView(APIView):
    permission_classes = [IsHouseholdMember, RequiresRecentReauth]

    def post(self, request: Request, holding_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        holding = holdings.get_holding(actor, holding_id)
        value, at = identifiers.reveal(actor, audit_actor(request), holding)
        response = Response({"identifier": value, "revealed_at": at.isoformat()})
        response["Cache-Control"] = "no-store"
        return response


class StatedValuesView(InvestView):
    @idempotent
    def post(self, request: Request, holding_id: uuid.UUID) -> Response:
        d = _body(StatedValueIn, request)
        holding = holdings.get_holding(request_actor(request), holding_id)
        row = stated_values.record(
            audit_actor(request),
            holding,
            d["as_of"],
            d["amount"],
            d["source_kind"],
            basis_note=d.get("basis_note"),
        )
        return Response(
            {"id": str(row.id), "as_of": row.as_of.isoformat(), "amount": f"{row.amount:f}"},
            status=status.HTTP_201_CREATED,
        )


# -------------------------------------------------------------------------- transactions


class TransactionsView(InvestView):
    def get(self, request: Request) -> Response:
        actor = request_actor(request)
        visible = {h.id for h in holdings.visible_holdings(actor)}
        rows = InvestmentTransaction.objects.order_by("-trade_date", "-id")
        wanted = request.query_params.get("holding_id")
        if wanted:
            rows = rows.filter(holding_id=wanted)
        return _page([txn_json(r) for r in rows[:500] if r.holding_id in visible])

    @idempotent
    def post(self, request: Request) -> Response:
        d = _body(TransactionIn, request)
        actor = request_actor(request)
        holding = holdings.get_holding(actor, d["holding_id"])
        row = txns.record(
            actor,
            audit_actor(request),
            holding,
            txns.TxnInput(
                d["type"],
                d["trade_date"],
                quantity=d.get("quantity"),
                price=d.get("price"),
                gross_amount=d.get("gross_amount"),
                charges=[txns.ChargeInput(c["kind"], c["amount"]) for c in d.get("charges", [])],
                treatment=d.get("treatment"),
                description=d["description"],
            ),
        )
        return Response(txn_json(row), status=status.HTTP_201_CREATED)


class ReverseView(InvestView):
    @idempotent
    def post(self, request: Request, transaction_id: uuid.UUID) -> Response:
        d = _body(ReverseIn, request)
        actor = request_actor(request)
        row = _visible_txn(actor, transaction_id)
        new = txns.reverse(actor, audit_actor(request), row.holding, row, d["reason"])
        return Response(txn_json(new), status=status.HTTP_201_CREATED)


def _visible_txn(actor: Any, transaction_id: uuid.UUID) -> InvestmentTransaction:
    row = InvestmentTransaction.objects.filter(id=transaction_id).first()
    if row is None:
        raise NotVisible("No such transaction.")
    holdings.get_holding(actor, row.holding_id)
    return row  # type: ignore[no-any-return]


class CorporateActionsView(InvestView):
    @idempotent
    def post(self, request: Request) -> Response:
        d = _body(CorporateActionIn, request)
        action = corporate_actions.apply(
            request_actor(request),
            audit_actor(request),
            instrument_id=d["instrument_id"],
            kind=d["kind"],
            effective_date=d["effective_date"],
            ratio_num=d["ratio_num"],
            ratio_den=d["ratio_den"],
            new_instrument_id=d.get("new_instrument_id"),
            source_note=d["source_note"],
            rights_price=d.get("rights_price"),
        )
        return Response({"id": str(action.id), "kind": action.kind}, status=status.HTTP_201_CREATED)


class ReallocationsView(InvestView):
    def get(self, request: Request) -> Response:
        holding_id = request.query_params.get("holding_id")
        if not holding_id:
            raise Problem("Say which holding with holding_id.")
        holding = holdings.get_holding(request_actor(request), uuid.UUID(holding_id))
        return Response(
            {
                "holding_id": str(holding.id),
                "changes": reallocation.proposal_json(reallocation.proposal(holding)),
            }
        )


class ReallocationApplyView(InvestView):
    @idempotent
    def post(self, request: Request, holding_id: uuid.UUID) -> Response:
        holding = holdings.get_holding(request_actor(request), holding_id)
        batch = reallocation.apply(audit_actor(request), holding)
        return Response({"batch_id": str(batch) if batch else None})


# ----------------------------------------------------------------- prices, returns, allocation


class InstrumentSearchView(InvestView):
    def get(self, request: Request) -> Response:
        text = request.query_params.get("q", "").strip()
        if len(text) < 2:
            raise Problem("Type at least two characters to search.")
        found = Instrument.objects.filter(Q(name__icontains=text) | Q(identifier__icontains=text))
        return _page(
            [
                {
                    "id": str(i.id),
                    "name": i.name,
                    "kind": i.kind,
                    "identifier_type": i.identifier_type,
                    "identifier": i.identifier,
                    "currency": i.currency,
                }
                for i in found.order_by("name")[:20]
            ]
        )


class PricesStatusView(InvestView):
    def get(self, request: Request) -> Response:
        updated = prices.calendar_last_updated()
        return Response({"calendar_last_updated": updated.isoformat() if updated else None})


class ReturnsView(InvestView):
    def get(self, request: Request) -> Response:
        q = request.query_params
        try:
            result = returns.for_scope(
                request_actor(request),
                q.get("scope", "portfolio"),
                q.get("scope_id"),
                q.get("period", "all"),
                _as_of(request),
                start=dt.date.fromisoformat(q["start"]) if q.get("start") else None,
                end=dt.date.fromisoformat(q["end"]) if q.get("end") else None,
                basis=q.get("basis", "inr"),
            )
        except returns.ReturnsError as exc:
            raise Problem(str(exc)) from exc
        return Response(result)


class AllocationView(InvestView):
    def get(self, request: Request) -> Response:
        view = request.query_params.get("view", "responsibility")
        return Response(allocation.allocation_view(request_actor(request), _as_of(request), view))


class AllocationTargetView(InvestView):
    @idempotent
    def put(self, request: Request) -> Response:
        d = _body(TargetIn, request)
        allocation.set_target(audit_actor(request), d["effective_from"], d["parts"])
        return Response(allocation.allocation_view(request_actor(request), _today()))


class RetirementView(InvestView):
    def get(self, request: Request) -> Response:
        return Response(retirement.summary(request_actor(request), _as_of(request)))


# ----------------------------------------------------------------------------- metals, SIPs


class MetalItemsView(InvestView):
    @idempotent
    def post(self, request: Request) -> Response:
        d = _body(MetalItemIn, request)
        item = metals.create_item(
            request_actor(request),
            audit_actor(request),
            metal=d["metal"],
            description=d["description"],
            weight_grams=d["weight_grams"],
            purity=d["purity"],
            holders=_raw_shares(d["shares"]),
            effective_from=d["effective_from"],
            purchase_date=d.get("purchase_date"),
            cost=d.get("cost"),
            making_charges=d.get("making_charges"),
            purity_per_mille=d.get("purity_per_mille"),
        )
        return Response({"id": str(item.id), "holding_id": str(item.holding_id)}, status=201)


def _item(actor: Any, item_id: uuid.UUID) -> MetalItem:
    item = MetalItem.objects.filter(id=item_id).first()
    if item is None:
        raise NotVisible("No such item.")
    holdings.get_holding(actor, item.holding_id)
    return item  # type: ignore[no-any-return]


class PledgeView(InvestView):
    @idempotent
    def post(self, request: Request, item_id: uuid.UUID) -> Response:
        d = _body(PledgeIn, request)
        item = _item(request_actor(request), item_id)
        row = metals.pledge(audit_actor(request), item, d["loan_id"], d["from_date"])
        return Response({"id": str(row.id)}, status=status.HTTP_201_CREATED)


class ReleaseView(InvestView):
    @idempotent
    def post(self, request: Request, item_id: uuid.UUID) -> Response:
        d = _body(ReleaseIn, request)
        item = _item(request_actor(request), item_id)
        row = metals.release(audit_actor(request), item, d["on"])
        return Response({"id": str(row.id)}, status=status.HTTP_201_CREATED)


class SipsView(InvestView):
    def get(self, request: Request) -> Response:
        return _page(sips_status(_today()))

    @idempotent
    def post(self, request: Request) -> Response:
        d = _body(SipIn, request)
        holding = holdings.get_holding(request_actor(request), d["holding_id"])
        plan = sips.create(
            audit_actor(request), holding, d["amount"], d["day_of_month"], d["start_date"]
        )
        return Response(sips.plan_json(plan, _today()), status=status.HTTP_201_CREATED)


def sips_status(day: dt.date) -> list[dict[str, Any]]:
    from pfm.investments.application import public

    return public.sip_status(day)


class SipDetailView(InvestView):
    def patch(self, request: Request, sip_id: uuid.UUID) -> Response:
        d = _body(SipStatusIn, request)
        plan = sips.get_plan(sip_id)
        holdings.get_holding(request_actor(request), plan.holding_id)
        plan = sips.set_status(audit_actor(request), plan, d["status"], d.get("on"))
        return Response(sips.plan_json(plan, _today()))


# ------------------------------------------------------------- discrepancies, cash legs, reports


class DiscrepanciesView(InvestView):
    def get(self, request: Request) -> Response:
        visible = {h.id for h in holdings.visible_holdings(request_actor(request))}
        rows = HoldingDiscrepancy.objects.filter(status="open").order_by("as_of")
        return _page(
            [
                {
                    "id": str(r.id),
                    "holding_id": str(r.holding_id),
                    "as_of": r.as_of.isoformat(),
                    "statement_quantity": f"{r.statement_quantity:f}",
                    "platform_quantity": f"{r.platform_quantity:f}",
                    "status": r.status,
                }
                for r in rows
                if r.holding_id in visible
            ]
        )


class DiscrepancyResolveView(InvestView):
    def post(self, request: Request, discrepancy_id: uuid.UUID) -> Response:
        d = _body(ResolveIn, request)
        row = discrepancies.get(discrepancy_id)
        holdings.get_holding(request_actor(request), row.holding_id)
        row = discrepancies.resolve(audit_actor(request), row, d["status"], d.get("note"))
        return Response({"id": str(row.id), "status": row.status})


class CashLegsView(InvestView):
    def get(self, request: Request) -> Response:
        rows = [
            {
                "transaction": txn_json(p.transaction),
                "auto_linkable": p.auto_linkable,
                "candidates": [
                    {"entry_id": str(c.entry_id), "line_no": c.other_line_no} for c in p.candidates
                ],
            }
            for p in cash_legs.proposals(request_actor(request))
        ]
        return _page(rows)


class CashLegMatchView(InvestView):
    @idempotent
    def post(self, request: Request, transaction_id: uuid.UUID) -> Response:
        d = _body(MatchIn, request)
        actor = request_actor(request)
        row = _visible_txn(actor, transaction_id)
        row = cash_legs.link(actor, audit_actor(request), row, d["entry_id"], d["line_no"])
        return Response(txn_json(row))


class CashLegUnmatchView(InvestView):
    @idempotent
    def post(self, request: Request, transaction_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        row = _visible_txn(actor, transaction_id)
        return Response(txn_json(cash_legs.undo(actor, audit_actor(request), row)))


class RealisedGainsView(InvestView):
    def get(self, request: Request) -> Response:
        fy = int(request.query_params.get("fy", _today().year))
        return _page(reports.realised_gains(fy))


class ForeignAssetsView(InvestView):
    def get(self, request: Request) -> Response:
        year = int(request.query_params.get("year", _today().year))
        return _page(reports.foreign_asset_statement(year))
