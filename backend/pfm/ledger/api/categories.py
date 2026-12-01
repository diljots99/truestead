"""Categories API (T047): list the tree, add, rename, move or deactivate (owner only to change)."""

from __future__ import annotations

import uuid
from typing import Any

from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pfm.common.idempotency import idempotent
from pfm.common.problems import NotVisible
from pfm.ledger.api.common import IsHouseholdMember, audit_actor, request_actor, require_owner
from pfm.ledger.application import categories, categorisation
from pfm.ledger.infrastructure.models import Category


def category_dict(category: Category) -> dict[str, Any]:
    return {
        "id": str(category.id),
        "name": category.name,
        "kind": category.kind,
        "parent_id": str(category.parent_id) if category.parent_id else None,
        "is_uncategorised": category.is_uncategorised,
        "active": category.active,
    }


class CategoryCreateIn(serializers.Serializer):  # type: ignore[type-arg]
    name = serializers.CharField(max_length=120)
    kind = serializers.ChoiceField(choices=["income", "expense"])
    parent_id = serializers.UUIDField(required=False, allow_null=True)


class CategoryUpdateIn(serializers.Serializer):  # type: ignore[type-arg]
    name = serializers.CharField(max_length=120, required=False)
    parent_id = serializers.UUIDField(required=False, allow_null=True)
    active = serializers.BooleanField(required=False)


class CategoryListView(APIView):
    permission_classes = [IsHouseholdMember]

    def get(self, request: Request) -> Response:
        rows = Category.objects.order_by("kind", "name")
        return Response([category_dict(c) for c in rows])

    @idempotent
    def post(self, request: Request) -> Response:
        require_owner(request)
        body = CategoryCreateIn(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        category = categories.create_category(
            data["name"], data["kind"], data.get("parent_id"), audit_actor(request)
        )
        return Response(category_dict(category), status=status.HTTP_201_CREATED)


class CategoryDetailView(APIView):
    permission_classes = [IsHouseholdMember]

    def patch(self, request: Request, category_id: uuid.UUID) -> Response:
        require_owner(request)
        category = Category.objects.filter(id=category_id).first()
        if category is None:
            raise NotVisible("No such category.")
        body = CategoryUpdateIn(data=request.data)
        body.is_valid(raise_exception=True)
        updated = categories.update_category(
            category, dict(body.validated_data), audit_actor(request)
        )
        return Response(category_dict(updated))


class TagItemIn(serializers.Serializer):  # type: ignore[type-arg]
    entry_id = serializers.UUIDField()
    line_no = serializers.IntegerField(min_value=1)
    category_id = serializers.UUIDField()


class CategoryTagsIn(serializers.Serializer):  # type: ignore[type-arg]
    items = serializers.ListField(
        child=TagItemIn(), min_length=1, max_length=categorisation.MAX_ITEMS
    )


class CategoryTagView(APIView):
    """Assign or change categories on one or many lines, all or nothing (FR-008, FR-017)."""

    permission_classes = [IsHouseholdMember]

    @idempotent
    def post(self, request: Request) -> Response:
        body = CategoryTagsIn(data=request.data)
        body.is_valid(raise_exception=True)
        items = [categorisation.TagItem(**item) for item in body.validated_data["items"]]
        tags = categorisation.assign(items, request_actor(request), audit_actor(request))
        return Response(
            {
                "results": [
                    {
                        "line_id": str(tag.line_id),
                        "category_id": str(tag.category_id),
                        "tag_version": tag.version,
                    }
                    for tag in tags
                ]
            },
            status=status.HTTP_201_CREATED,
        )
