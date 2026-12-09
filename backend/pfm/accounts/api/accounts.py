"""Financial accounts API: /financial-accounts* (contracts/openapi.yaml)."""

from __future__ import annotations

import uuid
from typing import Any

from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.accounts.api.common import (
    MoneyField,
    ShareIn,
    StrictSerializer,
    query_basis,
    query_date,
    raw_shares,
)
from pfm.accounts.application import accounts, holdings, numbers, registration, upi_ids
from pfm.accounts.infrastructure.models import CreditCardDetails, FinancialAccount
from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.common.idempotency import idempotent
from pfm.common.problems import Problem
from pfm.identity.application.auth import RequiresRecentReauth
from pfm.ledger.application.posting import PostingContext

TYPES = FinancialAccount.Type.values
NETWORKS = CreditCardDetails.Network.values
NUMBER_PATTERN = r"^[0-9A-Za-z -]{4,34}$"


class CreateIn(StrictSerializer):
    type = serializers.ChoiceField(choices=TYPES)
    institution_code = serializers.CharField(required=False, allow_null=True)
    custom_institution_id = serializers.UUIDField(required=False, allow_null=True)
    new_institution_name = serializers.CharField(required=False, allow_null=True, max_length=120)
    nickname = serializers.CharField(min_length=1, max_length=80)
    currency = serializers.RegexField(r"^[A-Z]{3}$", default="INR")
    account_number = serializers.RegexField(NUMBER_PATTERN, required=False, allow_null=True)
    last4 = serializers.RegexField(r"^[0-9]{4}$", required=False, allow_null=True)
    open_date = serializers.DateField()
    opening_balance = MoneyField(required=False, allow_null=True)
    opening_balance_date = serializers.DateField(required=False, allow_null=True)
    holders = ShareIn(many=True, allow_empty=False)
    credit_limit = MoneyField(required=False, allow_null=True)
    card_network = serializers.ChoiceField(choices=NETWORKS, required=False, allow_null=True)
    statements_expected = serializers.BooleanField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_null=True, allow_blank=True)


class UpdateIn(StrictSerializer):
    nickname = serializers.CharField(min_length=1, max_length=80, required=False)
    notes = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    statements_expected = serializers.BooleanField(required=False)
    account_number = serializers.RegexField(NUMBER_PATTERN, required=False, allow_null=True)
    credit_limit = MoneyField(required=False)


class OpeningIn(StrictSerializer):
    amount = MoneyField(required=False)
    date = serializers.DateField(required=False)
    unknown = serializers.BooleanField(required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs.get("unknown"):
            if "amount" in attrs or "date" in attrs:
                raise serializers.ValidationError("Send an amount and date, or unknown, not both.")
            return attrs
        if "amount" not in attrs or "date" not in attrs:
            raise serializers.ValidationError("Send the amount and the date, or unknown: true.")
        return attrs


class DuplicateIn(StrictSerializer):
    type = serializers.ChoiceField(choices=TYPES)
    institution_code = serializers.CharField(required=False, allow_null=True)
    custom_institution_id = serializers.UUIDField(required=False, allow_null=True)
    account_number = serializers.RegexField(NUMBER_PATTERN, required=False, allow_null=True)
    last4 = serializers.RegexField(r"^[0-9]{4}$", required=False, allow_null=True)


def _states(request: Request) -> list[str] | None:
    given = request.query_params.getlist("state")
    return given or None


class AccountListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        return Response(
            accounts.list_accounts(
                request_actor(request),
                as_of=query_date(request.query_params.get("as_of"), "as_of"),
                basis=query_basis(request.query_params.get("basis")),
                type_=request.query_params.get("type") or None,
                states=_states(request),
            )
        )

    @idempotent
    def post(self, request: Request) -> Response:
        body = CreateIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        actor = request_actor(request)
        audit = audit_actor(request)
        result = registration.register(
            actor,
            audit,
            registration.Registration(
                type=d["type"],
                nickname=d["nickname"],
                currency=d["currency"],
                open_date=d["open_date"],
                holders=raw_shares(d["holders"]),
                institution_code=d.get("institution_code"),
                custom_institution_id=d.get("custom_institution_id"),
                new_institution_name=d.get("new_institution_name"),
                account_number=d.get("account_number"),
                last4=d.get("last4"),
                opening_balance=d.get("opening_balance"),
                opening_balance_date=d.get("opening_balance_date"),
                credit_limit=d.get("credit_limit"),
                card_network=d.get("card_network"),
                statements_expected=d.get("statements_expected"),
                notes=d.get("notes"),
            ),
            PostingContext(actor=audit),
        )
        body_out = accounts.account_detail(
            actor, result.account, as_of=None, basis="responsibility", warnings=result.warnings
        )
        return Response(body_out, status=status.HTTP_201_CREATED)


class DuplicateCheckView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request) -> Response:
        body = DuplicateIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        return Response(
            accounts.duplicate_check(
                type_=d["type"],
                institution_code=d.get("institution_code"),
                custom_institution_id=d.get("custom_institution_id"),
                account_number=d.get("account_number"),
                last4=d.get("last4"),
            )
        )


class AccountDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        account = accounts.get_account(actor, account_id)
        return Response(
            accounts.account_detail(
                actor,
                account,
                as_of=query_date(request.query_params.get("as_of"), "as_of"),
                basis=query_basis(request.query_params.get("basis")),
            )
        )

    def patch(self, request: Request, account_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        account = accounts.get_account(actor, account_id)
        body = UpdateIn(data=request.data)
        body.is_valid(raise_exception=True)
        account = accounts.update_account(
            actor, audit_actor(request), account, dict(body.validated_data)
        )
        return Response(accounts.account_detail(actor, account, as_of=None, basis="responsibility"))


class BalanceView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        account = accounts.get_account(actor, account_id)
        return Response(
            accounts.balance_view(
                actor,
                account,
                as_of=query_date(request.query_params.get("as_of"), "as_of"),
                basis=query_basis(request.query_params.get("basis")),
            )
        )


def _whole_number(raw: str | None, name: str, default: int) -> int:
    if not raw:
        return default
    if not raw.isdigit():
        raise Problem(f"{name} must be a whole number.")
    return int(raw)


class TransactionsView(APIView):
    """An account's posted lines with the balance after each: paged, filtered and sorted by date."""

    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        account = accounts.get_account(actor, account_id)
        params = request.query_params
        return Response(
            accounts.transactions_view(
                actor,
                account,
                date_from=query_date(params.get("from"), "from"),
                date_to=query_date(params.get("to"), "to"),
                search=(params.get("q") or "").strip() or None,
                oldest_first=params.get("order") == "oldest",
                offset=_whole_number(params.get("cursor"), "cursor", 0),
                limit=min(max(_whole_number(params.get("page_size"), "page_size", 50), 1), 200),
            )
        )


class OpeningBalanceView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        audit = audit_actor(request)
        account = accounts.get_account(actor, account_id)
        body = OpeningIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        account = accounts.set_opening_balance(
            actor,
            audit,
            PostingContext(actor=audit),
            account,
            amount=d.get("amount"),
            date=d.get("date"),
            unknown=bool(d.get("unknown")),
        )
        return Response(
            accounts.account_detail(actor, account, as_of=None, basis="responsibility"),
            status=status.HTTP_201_CREATED,
        )


class RevealNumberView(APIView):
    permission_classes = [IsHouseholdMember, RequiresRecentReauth]

    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        account = accounts.get_account(actor, account_id)
        number, at = numbers.reveal(actor, audit_actor(request), account)
        response = Response({"account_number": number, "revealed_at": at.isoformat()})
        response["Cache-Control"] = "no-store"
        return response


class HoldingsView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        from pfm.accounts.infrastructure import repositories

        account = accounts.get_account(request_actor(request), account_id)
        names = holdings.person_names()
        return Response(
            [holdings.version_view(v, names) for v in repositories.versions(account.id)]
        )

    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        account = accounts.get_account(actor, account_id)
        body = HoldingCreateIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        version = holdings.add_version(
            actor,
            audit_actor(request),
            account,
            d["effective_from"],
            raw_shares(d["shares"]),
            d.get("reason"),
        )
        return Response(
            holdings.version_view(version, holdings.person_names()), status=status.HTTP_201_CREATED
        )


class HoldingCreateIn(StrictSerializer):
    effective_from = serializers.DateField()
    reason = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    shares = ShareIn(many=True, allow_empty=False)


class UpiIdIn(StrictSerializer):
    value = serializers.CharField(max_length=120)


class AccountUpiIdsView(APIView):
    """The UPI ids of one account (spec 024): any number, owner-only edits."""

    permission_classes = [IsHouseholdMember]

    def get(self, request: Request, account_id: uuid.UUID) -> Response:
        return Response({"results": upi_ids.list_for(request_actor(request), account_id)})

    @idempotent
    def post(self, request: Request, account_id: uuid.UUID) -> Response:
        body = UpiIdIn(data=request.data)
        body.is_valid(raise_exception=True)
        created = upi_ids.add_to_account(
            request_actor(request),
            audit_actor(request),
            account_id,
            body.validated_data["value"],
        )
        return Response(created, status=status.HTTP_201_CREATED)


class AccountUpiIdDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def delete(self, request: Request, account_id: uuid.UUID, upi_id: uuid.UUID) -> Response:
        upi_ids.remove_from_account(
            request_actor(request), audit_actor(request), account_id, upi_id
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
