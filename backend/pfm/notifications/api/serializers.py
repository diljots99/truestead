from __future__ import annotations

from rest_framework import serializers

from pfm.notifications.domain.types import ALERT_TYPES


class ChannelUpdateIn(serializers.Serializer):  # type: ignore[type-arg]
    enabled = serializers.BooleanField(required=False)
    address = serializers.CharField(required=False, write_only=True, max_length=2000)
    include_amounts = serializers.BooleanField(required=False)
    alert_types = serializers.ListField(
        child=serializers.ChoiceField(choices=ALERT_TYPES), required=False
    )


class QuietIn(serializers.Serializer):  # type: ignore[type-arg]
    quiet_start = serializers.CharField(required=False)
    quiet_end = serializers.CharField(required=False)


class CodeIn(serializers.Serializer):  # type: ignore[type-arg]
    code = serializers.CharField()


class PushIn(serializers.Serializer):  # type: ignore[type-arg]
    endpoint = serializers.URLField()
    keys = serializers.DictField(child=serializers.CharField())
