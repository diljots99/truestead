"""Request serializers for the vault API. Unknown fields are refused (FR-028)."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers


class StrictSerializer(serializers.Serializer):  # type: ignore[type-arg]
    def to_internal_value(self, data: Any) -> Any:
        unknown = set(getattr(data, "keys", lambda: [])()) - set(self.fields)
        if unknown:
            raise serializers.ValidationError(
                {name: "This field isn't accepted here." for name in sorted(unknown)}
            )
        return super().to_internal_value(data)


class UploadIn(StrictSerializer):
    file = serializers.FileField()
    doc_type = serializers.CharField(required=False, max_length=40)
    document_date = serializers.DateField(required=False)
    issuer_name = serializers.CharField(required=False, max_length=200)
    tags = serializers.ListField(child=serializers.CharField(max_length=40), required=False)
    notes = serializers.CharField(required=False, max_length=2000, allow_blank=True)


class DetailUpdateIn(StrictSerializer):
    details_version = serializers.IntegerField()
    doc_type = serializers.CharField(allow_null=True, required=False, max_length=40)
    document_date = serializers.DateField(allow_null=True, required=False)
    issuer_name = serializers.CharField(allow_null=True, required=False, max_length=200)
    is_sensitive = serializers.BooleanField(required=False)
    expires_on = serializers.DateField(allow_null=True, required=False)
    renew_by = serializers.DateField(allow_null=True, required=False)
    tags = serializers.ListField(
        child=serializers.CharField(max_length=40), required=False, max_length=20
    )
    notes = serializers.CharField(required=False, max_length=2000, allow_blank=True)
    supersedes_id = serializers.UUIDField(allow_null=True, required=False)
    accept_suggestions = serializers.ListField(
        child=serializers.ChoiceField(
            choices=["doc_type", "document_date", "issuer", "expires_on"]
        ),
        required=False,
    )


class ListQuery(StrictSerializer):
    cursor = serializers.CharField(required=False)
    q = serializers.CharField(required=False, max_length=200, allow_blank=True)
    doc_type = serializers.CharField(required=False)
    issuer = serializers.CharField(required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    linked_to_type = serializers.CharField(required=False)
    linked_to_id = serializers.UUIDField(required=False)
    person_id = serializers.UUIDField(required=False)
    tag = serializers.CharField(required=False)
    is_sensitive = serializers.BooleanField(required=False)
    is_locked = serializers.BooleanField(required=False)
    needs_details = serializers.BooleanField(required=False)
    extraction_status = serializers.ChoiceField(
        choices=["pending", "done", "partial", "failed", "no_text", "locked"], required=False
    )
    expiring_before = serializers.DateField(required=False)
    include_superseded = serializers.BooleanField(required=False)
    lifecycle = serializers.ChoiceField(choices=["active", "quarantined"], required=False)
    page_size = serializers.IntegerField(required=False, min_value=1, max_value=200)


class RememberIn(StrictSerializer):
    issuer_name = serializers.CharField(max_length=200)
    doc_type = serializers.CharField(max_length=40)
    label = serializers.CharField(max_length=40)  # type: ignore[assignment]


class UnlockIn(StrictSerializer):
    password = serializers.CharField(
        min_length=1, max_length=256, write_only=True, trim_whitespace=False
    )
    remember = RememberIn(required=False)
