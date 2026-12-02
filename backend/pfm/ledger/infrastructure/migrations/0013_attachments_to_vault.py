"""Copy F01 entry attachments into the vault's link table (F09 research R4, FR-018).

Backward compatible: `entry_attachment` stays in place, read-only, for one release as the
rollback path. Re-running copies nothing twice (the link uniqueness is the guard).
"""

from django.db import migrations

COPY = """
INSERT INTO document_link
  (id, tenant_id, document_id, target_type, target_id, locator, is_evidence, state,
   created_at, created_by)
SELECT gen_random_uuid(), a.tenant_id, a.document_id, 'journal_entry', a.entry_id, NULL,
       a.is_evidence, 'active', a.created_at, a.created_by
FROM entry_attachment a
WHERE NOT EXISTS (
  SELECT 1 FROM document_link l
  WHERE l.tenant_id = a.tenant_id AND l.document_id = a.document_id
    AND l.target_type = 'journal_entry' AND l.target_id = a.entry_id AND l.locator IS NULL
)
"""
UNCOPY = """
DELETE FROM document_link l USING entry_attachment a
WHERE l.tenant_id = a.tenant_id AND l.document_id = a.document_id
  AND l.target_type = 'journal_entry' AND l.target_id = a.entry_id AND l.locator IS NULL
  AND l.created_at = a.created_at
"""


class Migration(migrations.Migration):
    dependencies = [
        ("documents", "0002_vault_document"),
        ("ledger", "0012_entry_references_unlinks"),
    ]

    operations = [migrations.RunSQL(COPY, UNCOPY)]
