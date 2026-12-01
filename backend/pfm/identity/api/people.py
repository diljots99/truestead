"""People API (F02 FR-010): list, add and change the people who hold, bear or owe."""

from __future__ import annotations

import uuid
from typing import Any

from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.api.household import IsHouseholdMember, audit_actor, request_actor
from pfm.common.idempotency import idempotent
from pfm.identity.application import people
from pfm.identity.infrastructure.models import Person

RELATIONSHIPS = [value for value, _ in Person.Relationship.choices]


class StrictSerializer(serializers.Serializer):  # type: ignore[type-arg]
    """Refuses fields it does not know, so nothing unexpected is silently accepted (FR-036)."""

    def to_internal_value(self, data: Any) -> Any:
        unknown = sorted(set(data) - set(self.fields)) if isinstance(data, dict) else []
        if unknown:
            raise serializers.ValidationError(
                {name: "This field isn't accepted here." for name in unknown}
            )
        return super().to_internal_value(data)


class PersonCreateIn(StrictSerializer):
    display_name = serializers.CharField(min_length=1, max_length=120)
    relationship = serializers.ChoiceField(choices=RELATIONSHIPS, required=False, allow_null=True)
    in_household = serializers.BooleanField(default=True)


class PersonUpdateIn(StrictSerializer):
    display_name = serializers.CharField(min_length=1, max_length=120, required=False)
    relationship = serializers.ChoiceField(choices=RELATIONSHIPS, required=False, allow_null=True)
    in_household = serializers.BooleanField(required=False)
    active = serializers.BooleanField(required=False)


def person_view(person: Person, platform_users: set[uuid.UUID]) -> dict[str, Any]:
    return {
        "id": str(person.id),
        "display_name": person.display_name,
        "relationship": person.relationship,
        "in_household": person.in_household,
        "is_platform_user": person.id in platform_users,
        "active": person.active,
    }


class PeopleView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        users = people.platform_user_ids()
        only_active = request.query_params.get("active") in {"true", "1"}
        rows = people.list_people(include_inactive=not only_active)
        return Response({"next_cursor": None, "results": [person_view(p, users) for p in rows]})

    @idempotent
    def post(self, request: Request) -> Response:
        body = PersonCreateIn(data=request.data)
        body.is_valid(raise_exception=True)
        person = people.create(request_actor(request), audit_actor(request), **body.validated_data)
        return Response(
            person_view(person, people.platform_user_ids()), status=status.HTTP_201_CREATED
        )


class PersonView(APIView):
    permission_classes = [IsHouseholdMember]

    def patch(self, request: Request, person_id: uuid.UUID) -> Response:
        body = PersonUpdateIn(data=request.data)
        body.is_valid(raise_exception=True)
        person = people.update(
            request_actor(request), audit_actor(request), person_id, dict(body.validated_data)
        )
        return Response(person_view(person, people.platform_user_ids()))
