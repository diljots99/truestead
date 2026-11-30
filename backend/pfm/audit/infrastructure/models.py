"""Append-only, hash-chained audit records (research R8)."""

from django.db import models

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


class AuditRecord(TenantOwnedModel):
    class Channel(models.TextChoices):
        WEB = "web"
        API = "api"
        SYSTEM = "system"
        ASSISTANT = "assistant"

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    sequence = models.BigIntegerField()
    actor_type = models.CharField(max_length=20)  # user | system
    actor_id = models.CharField(max_length=64)
    action = models.CharField(max_length=64)
    object_type = models.CharField(max_length=64)
    object_id = models.CharField(max_length=64)
    before = models.JSONField(null=True)
    after = models.JSONField(null=True)
    channel = models.CharField(max_length=12, choices=Channel.choices)
    request_id = models.CharField(max_length=64, blank=True)
    recorded_at = models.DateTimeField()
    prev_hash = models.CharField(max_length=64)
    hash = models.CharField(max_length=64)

    class Meta:
        db_table = "audit_record"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "sequence"], name="audit_sequence_unique")
        ]
        indexes = [models.Index(fields=["tenant_id", "object_type", "object_id"])]
