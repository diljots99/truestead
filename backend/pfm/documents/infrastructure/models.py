from django.db import models

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel


class Document(TenantOwnedModel):
    """A stored file. The bytes are never modified; the plaintext SHA-256 identifies them."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    sha256 = models.CharField(max_length=64)
    media_type = models.CharField(max_length=64)
    size_bytes = models.BigIntegerField()
    storage_key = models.TextField()
    wrapped_data_key = models.BinaryField()
    original_filename = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=64)

    class Meta:
        db_table = "document"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "sha256"], name="document_unique_per_tenant"
            )
        ]
