"""Deposits API: /deposits* (contracts/openapi.yaml)."""

from __future__ import annotations

import uuid
from typing import Any

from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.accounts.api.common import MoneyField, PercentField, ShareIn, StrictSerializer, raw_shares
from pfm.accounts.application import deposits
from pfm.accounts.domain import deposits as rules
from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.common.idempotency import idempotent
from pfm.ledger.application.posting import PostingContext

NUMBER_PATTERN = r"^[0-9A-Za-z -]{4,34}$"


class TermsIn(StrictSerializer):
    principal = MoneyField(required=False, allow_null=True)
    instalment = MoneyField(required=False, allow_null=True)
    rate_pct = PercentField()
    compounding = serializers.ChoiceField(choices=rules.COMPOUNDINGS, default="quarterly")
    payout = serializers.ChoiceField(choices=rules.PAYOUTS, default="cumulative")
    start_date = serializers.DateField()
    tenure_months = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    tenure_days = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    maturity_date = serializers.DateField(required=False, allow_null=True)
    linked_account_id = serializers.UUIDField()
    auto_renew = serializers.ChoiceField(choices=rules.AUTO_RENEW, default="none")


class CreateIn(StrictSerializer):
    kind = serializers.ChoiceField(choices=["fd", "rd"])
    nickname = serializers.CharField(min_length=1, max_length=80)
    institution_code = serializers.CharField(required=False, allow_null=True)
    custom_institution_id = serializers.UUIDField(required=False, allow_null=True)
    account_number = serializers.RegexField(NUMBER_PATTERN, required=False, allow_null=True)
    holders = ShareIn(many=True, allow_empty=False)
    terms = TermsIn()
    existing = serializers.BooleanField(default=False)
    existing_balance = MoneyField(required=False, allow_null=True)


class RenewalIn(StrictSerializer):
    date = serializers.DateField()
    terms = TermsIn()
    nickname = serializers.CharField(required=False, allow_null=True, max_length=80)


class InterestIn(StrictSerializer):
    date = serializers.DateField()
    gross_interest = MoneyField()
    tds = MoneyField(required=False, allow_null=True)


class MaturityIn(StrictSerializer):
    date = serializers.DateField()
    payout = MoneyField()
    tds = MoneyField(required=False, allow_null=True)
    premature = serializers.BooleanField()
    payout_account_id = serializers.UUIDField(required=False, allow_null=True)


def terms_input(d: dict[str, Any]) -> deposits.TermsInput:
    return deposits.TermsInput(
        rate_pct=d["rate_pct"],
        start_date=d["start_date"],
        linked_account_id=d["linked_account_id"],
        principal=d.get("principal"),
        instalment=d.get("instalment"),
        compounding=d["compounding"],
        payout=d["payout"],
        tenure_months=d.get("tenure_months"),
        tenure_days=d.get("tenure_days"),
        maturity_date=d.get("maturity_date"),
        auto_renew=d["auto_renew"],
    )


class DepositCreateView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request) -> Response:
        body = CreateIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        actor = request_actor(request)
        terms = deposits.open_deposit(
            actor,
            audit_actor(request),
            deposits.OpenRequest(
                kind=d["kind"],
                nickname=d["nickname"],
                holders=raw_shares(d["holders"]),
                terms=terms_input(d["terms"]),
                institution_code=d.get("institution_code"),
                custom_institution_id=d.get("custom_institution_id"),
                account_number=d.get("account_number"),
                existing=d["existing"],
                existing_balance=d.get("existing_balance"),
            ),
            PostingContext(actor=audit_actor(request)),
        )
        return Response(deposits.deposit_json(actor, terms), status=status.HTTP_201_CREATED)


class DepositDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        return Response(deposits.deposit_json(actor, deposits.get_terms(actor, account_id)))


class InterestCreditView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        body = InterestIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        actor = request_actor(request)
        ids = deposits.interest_credit(
            actor,
            audit_actor(request),
            deposits.get_terms(actor, account_id),
            on=d["date"],
            gross=d["gross_interest"],
            tds=d.get("tds"),
        )
        return Response({"entry_ids": [str(i) for i in ids]}, status=status.HTTP_201_CREATED)


class MaturityView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        body = MaturityIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        actor = request_actor(request)
        ids = deposits.mature(
            actor,
            audit_actor(request),
            deposits.get_terms(actor, account_id),
            on=d["date"],
            payout=d["payout"],
            tds=d.get("tds"),
            premature=d["premature"],
            payout_account_id=d.get("payout_account_id"),
            ctx=PostingContext(actor=audit_actor(request)),
        )
        return Response({"entry_ids": [str(i) for i in ids]}, status=status.HTTP_201_CREATED)


class RenewalView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        body = RenewalIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        actor = request_actor(request)
        successor = deposits.renew(
            actor,
            audit_actor(request),
            deposits.get_terms(actor, account_id),
            on=d["date"],
            terms=terms_input(d["terms"]),
            nickname=d.get("nickname"),
            ctx=PostingContext(actor=audit_actor(request)),
        )
        return Response(deposits.deposit_json(actor, successor), status=status.HTTP_201_CREATED)
