"""People API: who can be named on a receivable or payable (F01 read-only; F02 adds writes)."""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.identity.application import membership
from pfm.ledger.api.common import IsHouseholdMember


class PeopleListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        return Response(
            {
                "results": [
                    {"id": str(p.id), "display_name": p.display_name, "kind": p.kind}
                    for p in membership.list_people()
                ]
            }
        )
