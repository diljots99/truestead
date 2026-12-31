"""Row-level security, append-only guards and raw-SQL foreign keys into other modules (R4)."""

from django.db import migrations

from pfm.common.db import tenant_table_ops

FOREIGN_KEYS = """
ALTER TABLE invest_holding ADD CONSTRAINT invest_holding_ledger_fk
  FOREIGN KEY (ledger_account_id) REFERENCES ledger_account(id) ON DELETE RESTRICT;
ALTER TABLE invest_holding ADD CONSTRAINT invest_holding_instrument_fk
  FOREIGN KEY (instrument_id) REFERENCES invest_instrument(id) ON DELETE RESTRICT;
ALTER TABLE invest_holding_instrument_version ADD CONSTRAINT invest_hiv_instrument_fk
  FOREIGN KEY (instrument_id) REFERENCES invest_instrument(id) ON DELETE RESTRICT;
ALTER TABLE invest_holder_share ADD CONSTRAINT invest_holder_share_person_fk
  FOREIGN KEY (person_id) REFERENCES person(id) ON DELETE RESTRICT;
ALTER TABLE invest_transaction ADD CONSTRAINT invest_txn_entry_fk
  FOREIGN KEY (journal_entry_id) REFERENCES journal_entry(id) ON DELETE RESTRICT;
ALTER TABLE invest_transaction ADD CONSTRAINT invest_txn_counterpart_fk
  FOREIGN KEY (counterpart_entry_id) REFERENCES journal_entry(id) ON DELETE RESTRICT;
ALTER TABLE invest_transaction ADD CONSTRAINT invest_txn_document_fk
  FOREIGN KEY (source_document_id) REFERENCES document(id) ON DELETE RESTRICT;
ALTER TABLE invest_corporate_action ADD CONSTRAINT invest_action_instrument_fk
  FOREIGN KEY (instrument_id) REFERENCES invest_instrument(id) ON DELETE RESTRICT;
ALTER TABLE invest_stated_value ADD CONSTRAINT invest_stated_document_fk
  FOREIGN KEY (document_id) REFERENCES document(id) ON DELETE RESTRICT;
ALTER TABLE invest_metal_item ADD CONSTRAINT invest_metal_document_fk
  FOREIGN KEY (invoice_document_id) REFERENCES document(id) ON DELETE RESTRICT;
ALTER TABLE invest_discrepancy ADD CONSTRAINT invest_discrepancy_document_fk
  FOREIGN KEY (source_document_id) REFERENCES document(id) ON DELETE RESTRICT;
"""

REVERSE_FOREIGN_KEYS = """
ALTER TABLE invest_holding DROP CONSTRAINT IF EXISTS invest_holding_ledger_fk;
ALTER TABLE invest_holding DROP CONSTRAINT IF EXISTS invest_holding_instrument_fk;
ALTER TABLE invest_holding_instrument_version DROP CONSTRAINT IF EXISTS invest_hiv_instrument_fk;
ALTER TABLE invest_holder_share DROP CONSTRAINT IF EXISTS invest_holder_share_person_fk;
ALTER TABLE invest_transaction DROP CONSTRAINT IF EXISTS invest_txn_entry_fk;
ALTER TABLE invest_transaction DROP CONSTRAINT IF EXISTS invest_txn_counterpart_fk;
ALTER TABLE invest_transaction DROP CONSTRAINT IF EXISTS invest_txn_document_fk;
ALTER TABLE invest_corporate_action DROP CONSTRAINT IF EXISTS invest_action_instrument_fk;
ALTER TABLE invest_stated_value DROP CONSTRAINT IF EXISTS invest_stated_document_fk;
ALTER TABLE invest_metal_item DROP CONSTRAINT IF EXISTS invest_metal_document_fk;
ALTER TABLE invest_discrepancy DROP CONSTRAINT IF EXISTS invest_discrepancy_document_fk;
"""

# invest_transaction is append-only except three columns that the cash-leg match and the posting
# step set once: journal_entry_id (null to a value), cash_leg_status and counterpart_entry_id.
TRANSACTION_GUARD = """
CREATE OR REPLACE FUNCTION invest_transaction_guard() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'append_only: invest_transaction rows cannot be deleted' USING ERRCODE = 'P0001';
  END IF;
  IF (to_jsonb(NEW) - 'journal_entry_id' - 'cash_leg_status' - 'counterpart_entry_id')
     IS DISTINCT FROM
     (to_jsonb(OLD) - 'journal_entry_id' - 'cash_leg_status' - 'counterpart_entry_id')
     OR (OLD.journal_entry_id IS NOT NULL AND NEW.journal_entry_id IS DISTINCT FROM OLD.journal_entry_id)
  THEN
    RAISE EXCEPTION 'append_only: only the posting and cash-leg columns of invest_transaction may be set'
      USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS invest_transaction_append_only ON invest_transaction;
CREATE TRIGGER invest_transaction_append_only BEFORE UPDATE OR DELETE ON invest_transaction
  FOR EACH ROW EXECUTE FUNCTION invest_transaction_guard();
"""

# invest_lot_allocation: only superseded_by_batch may be set, once (a re-allocation, R5).
ALLOCATION_GUARD = """
CREATE OR REPLACE FUNCTION invest_lot_allocation_guard() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'append_only: invest_lot_allocation rows cannot be deleted' USING ERRCODE = 'P0001';
  END IF;
  IF OLD.superseded_by_batch IS NOT NULL
     OR (to_jsonb(NEW) - 'superseded_by_batch') IS DISTINCT FROM (to_jsonb(OLD) - 'superseded_by_batch')
  THEN
    RAISE EXCEPTION 'append_only: only superseded_by_batch may be set, once, on a lot allocation'
      USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS invest_lot_allocation_append_only ON invest_lot_allocation;
CREATE TRIGGER invest_lot_allocation_append_only BEFORE UPDATE OR DELETE ON invest_lot_allocation
  FOR EACH ROW EXECUTE FUNCTION invest_lot_allocation_guard();
"""

PLAIN = (
    "invest_custom_instrument",
    "invest_holding",
    "invest_metal_item",
    "invest_retirement_account",
    "invest_sip_plan",
    "invest_discrepancy",
    "invest_settings",
)
APPEND_ONLY = (
    "invest_holding_instrument_version",
    "invest_holder_share",
    "invest_keyring",
    "invest_transaction_charge",
    "invest_corporate_action",
    "invest_stated_value",
    "invest_pledge_link",
    "invest_target_allocation",
    "invest_allocation_split",
)


class Migration(migrations.Migration):
    dependencies = [
        ("investments", "0001_initial"),
        ("ledger", "0015_f06_investment_accounts_categories"),
        ("identity", "0004_person_f02"),
        ("documents", "0001_documents"),
    ]

    operations = [
        migrations.RunSQL(FOREIGN_KEYS, REVERSE_FOREIGN_KEYS),
        migrations.RunSQL(TRANSACTION_GUARD, "DROP TRIGGER IF EXISTS invest_transaction_append_only ON invest_transaction;"),
        migrations.RunSQL(ALLOCATION_GUARD, "DROP TRIGGER IF EXISTS invest_lot_allocation_append_only ON invest_lot_allocation;"),
        *tenant_table_ops("invest_transaction"),
        *tenant_table_ops("invest_lot_allocation"),
        *[op for table in PLAIN for op in tenant_table_ops(table)],
        *[op for table in APPEND_ONLY for op in tenant_table_ops(table, append_only=True)],
    ]
