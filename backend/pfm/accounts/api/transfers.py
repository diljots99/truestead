"""Transfers API: /transfer-proposals*, /transfer-matches*, /outside-transfers* (contracts)."""

from __future__ import annotations

import uuid
from typing import Any

from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.accounts.api.common import StrictSerializer
from pfm.accounts.application import linking, outside_transfers, transfers
from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.common.idempotency import idempotent


def _page(rows: list[dict[str, Any]]) -> Response:
    return Response({"next_cursor": None, "results": rows})


class ConfirmIn(StrictSerializer):
    fee_category_id = serializers.UUIDField(required=False, allow_null=True)


class BulkConfirmIn(StrictSerializer):
    proposal_ids = serializers.ListField(
        child=serializers.UUIDField(), min_length=1, max_length=200
    )


class ManualLinkIn(StrictSerializer):
    outflow_entry_id = serializers.UUIDField()
    inflow_entry_id = serializers.UUIDField()
    fee_category_id = serializers.UUIDField(required=False, allow_null=True)


class UnlinkIn(StrictSerializer):
    reason = serializers.CharField(min_length=3, max_length=1000)


class ClassifyIn(StrictSerializer):
    choice = serializers.ChoiceField(choices=sorted(outside_transfers.CHOICES))
    category_id = serializers.UUIDField(required=False, allow_null=True)
    person_id = serializers.UUIDField(required=False, allow_null=True)
    memo = serializers.CharField(required=False, allow_null=True, allow_blank=True, max_length=500)


class ProposalListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        state = request.query_params.get("state") or "open"
        return _page(transfers.list_proposals(request_actor(request), state))


class ProposalRefreshView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request) -> Response:
        request_actor(request)
        transfers.queue_matching()
        return Response({"queued": True}, status=status.HTTP_202_ACCEPTED)


class ProposalConfirmView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, proposal_id: uuid.UUID) -> Response:
        body = ConfirmIn(data=request.data or {})
        body.is_valid(raise_exception=True)
        match = linking.confirm(
            request_actor(request),
            audit_actor(request),
            proposal_id,
            body.validated_data.get("fee_category_id"),
        )
        return Response(
            transfers.match_json(request_actor(request), match), status=status.HTTP_201_CREATED
        )


class ProposalDismissView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, proposal_id: uuid.UUID) -> Response:
        proposal = transfers.dismiss(request_actor(request), audit_actor(request), proposal_id)
        return Response({"id": str(proposal.id), "state": proposal.state})


class BulkConfirmView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request) -> Response:
        body = BulkConfirmIn(data=request.data)
        body.is_valid(raise_exception=True)
        outcomes = linking.bulk_confirm(
            request_actor(request), audit_actor(request), body.validated_data["proposal_ids"]
        )
        return Response(
            [
                {
                    "proposal_id": str(o.proposal_id),
                    "outcome": o.outcome,
                    "match_id": str(o.match_id) if o.match_id else None,
                    **(
                        {
                            "problem": {
                                "type": f"about:blank#{o.problem.code}",
                                "title": o.problem.title,
                                "status": o.problem.status,
                                "code": o.problem.code,
                                "detail": o.problem.detail,
                            }
                        }
                        if o.problem
                        else {}
                    ),
                }
                for o in outcomes
            ]
        )


class MatchListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        reviewed_raw = request.query_params.get("reviewed")
        if reviewed_raw not in (None, "", "true", "false"):
            raise serializers.ValidationError({"reviewed": "Use true or false."})
        rows = transfers.list_matches(
            request_actor(request),
            method=request.query_params.get("method") or None,
            reviewed=None if not reviewed_raw else reviewed_raw == "true",
            state=request.query_params.get("state") or "linked",
        )
        return _page(rows)

    @idempotent
    def post(self, request: Request) -> Response:
        body = ManualLinkIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        actor = request_actor(request)
        match = linking.manual_link(
            actor,
            audit_actor(request),
            d["outflow_entry_id"],
            d["inflow_entry_id"],
            d.get("fee_category_id"),
        )
        return Response(transfers.match_json(actor, match), status=status.HTTP_201_CREATED)


class MatchReviewView(APIView):
    permission_classes = [IsHouseholdMember]

    def post(self, request: Request, match_id: uuid.UUID) -> Response:
        actor = request_actor(request)
        match = linking.review(actor, audit_actor(request), linking.get_match(match_id))
        return Response(transfers.match_json(actor, match))


class MatchUnlinkView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, match_id: uuid.UUID) -> Response:
        body = UnlinkIn(data=request.data)
        body.is_valid(raise_exception=True)
        actor = request_actor(request)
        match = linking.unlink(
            actor, audit_actor(request), linking.get_match(match_id), body.validated_data["reason"]
        )
        return Response(transfers.match_json(actor, match))


class OutsideTransferListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        return _page(outside_transfers.list_outside(request_actor(request)))


class OutsideTransferClassifyView(APIView):
    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request, entry_id: uuid.UUID) -> Response:
        body = ClassifyIn(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        ids = outside_transfers.classify(
            request_actor(request),
            audit_actor(request),
            entry_id,
            outside_transfers.Classification(
                d["choice"], d.get("category_id"), d.get("person_id"), d.get("memo") or ""
            ),
        )
        return Response({"entry_ids": [str(i) for i in ids]}, status=status.HTTP_201_CREATED)
