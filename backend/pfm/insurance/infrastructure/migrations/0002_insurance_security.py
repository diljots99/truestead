"""Row-level security, append-only triggers, the nominee-share and payment triggers and the
foreign keys into other modules' tables (data-model.md). Raw SQL keeps the modules apart."""

from django.db import migrations

from pfm.common.db import tenant_table_ops

TABLES = (
    "insurance_policy", "insurance_policy_insured", "insurance_policy_nominee",
    "insurance_policy_rider", "insurance_policy_sub_limit", "insurance_policy_waiting_period",
    "insurance_policy_asset", "insurance_policy_document", "insurance_settings",
    "insurance_premium_schedule", "insurance_premium_due", "insurance_premium_payment",
    "insurance_claim", "insurance_claim_expense_link", "insurance_preventive_checkup",
    "insurance_coverage_rule", "insurance_coverage_target", "insurance_access_grant",
    "insurance_access_grant_area", "insurance_suggestion",
)
APPEND_ONLY = ("insurance_policy_event", "insurance_policy_value", "insurance_claim_event")

NOMINEES_SQL = """
CREATE OR REPLACE FUNCTION insurance_check_nominee_shares() RETURNS trigger AS $$
DECLARE pid uuid; total numeric; n integer;
BEGIN
  pid := COALESCE(NEW.policy_id, OLD.policy_id);
  SELECT COALESCE(SUM(share_percent), 0), COUNT(*) INTO total, n
    FROM insurance_policy_nominee WHERE policy_id = pid;
  IF n > 0 AND total <> 100 THEN
    RAISE EXCEPTION 'nominee_shares: nominee shares must add up to exactly 100'
      USING ERRCODE = 'P0001';
  END IF;
  RETURN NULL;
END $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS insurance_nominee_shares ON insurance_policy_nominee;
CREATE CONSTRAINT TRIGGER insurance_nominee_shares
  AFTER INSERT OR UPDATE OR DELETE ON insurance_policy_nominee
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION insurance_check_nominee_shares();
"""
NOMINEES_REVERSE = """
DROP TRIGGER IF EXISTS insurance_nominee_shares ON insurance_policy_nominee;
DROP FUNCTION IF EXISTS insurance_check_nominee_shares();
"""
EVENTS_SQL = """
CREATE OR REPLACE FUNCTION insurance_event_not_after_close() RETURNS trigger AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM insurance_policy_event
              WHERE policy_id = NEW.policy_id
                AND kind IN ('matured', 'surrendered', 'cancelled', 'free_look_cancelled')) THEN
    RAISE EXCEPTION 'policy_closed: this policy is closed, so no later event can be recorded'
      USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS insurance_event_terminal ON insurance_policy_event;
CREATE TRIGGER insurance_event_terminal BEFORE INSERT ON insurance_policy_event
  FOR EACH ROW EXECUTE FUNCTION insurance_event_not_after_close();
"""
EVENTS_REVERSE = """
DROP TRIGGER IF EXISTS insurance_event_terminal ON insurance_policy_event;
DROP FUNCTION IF EXISTS insurance_event_not_after_close();
"""
PAYMENT_SQL = """
CREATE OR REPLACE FUNCTION insurance_payment_entry_posted() RETURNS trigger AS $$
BEGIN
  IF NEW.entry_id IS NOT NULL AND NOT EXISTS (
       SELECT 1 FROM journal_entry WHERE id = NEW.entry_id AND state = 'posted') THEN
    RAISE EXCEPTION 'entry_not_posted: a premium is paid only by a posted ledger entry'
      USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS insurance_payment_posted ON insurance_premium_payment;
CREATE TRIGGER insurance_payment_posted BEFORE INSERT ON insurance_premium_payment
  FOR EACH ROW EXECUTE FUNCTION insurance_payment_entry_posted();
"""
PAYMENT_REVERSE = """
DROP TRIGGER IF EXISTS insurance_payment_posted ON insurance_premium_payment;
DROP FUNCTION IF EXISTS insurance_payment_entry_posted();
"""
FOREIGN_KEYS = [
    ("insurance_policy", "proposer_person_id", "person"),
    ("insurance_policy", "ledger_account_id", "ledger_account"),
    ("insurance_policy_insured", "person_id", "person"),
    ("insurance_policy_document", "document_id", "document"),
    ("insurance_premium_payment", "entry_id", "journal_entry"),
    ("insurance_premium_payment", "payer_person_id", "person"),
    ("insurance_policy_event", "entry_id", "journal_entry"),
    ("insurance_policy_event", "notice_document_id", "document"),
    ("insurance_policy_value", "document_id", "document"),
    ("insurance_claim", "receivable_posted_entry_id", "journal_entry"),
    ("insurance_claim_event", "settlement_entry_id", "journal_entry"),
    ("insurance_claim_event", "writeback_entry_id", "journal_entry"),
    ("insurance_claim_event", "document_id", "document"),
    ("insurance_claim_expense_link", "entry_id", "journal_entry"),
    ("insurance_preventive_checkup", "person_id", "person"),
    ("insurance_preventive_checkup", "entry_id", "journal_entry"),
]


def fk_ops():  # type: ignore[no-untyped-def]
    ops = []
    for table, column, target in FOREIGN_KEYS:
        name = f"{table}_{column}_fk"[:60]
        ops.append(
            migrations.RunSQL(
                f"ALTER TABLE {table} ADD CONSTRAINT {name} FOREIGN KEY ({column}) "
                f"REFERENCES {target}(id) ON DELETE RESTRICT;",
                f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {name};",
            )
        )
    return ops


class Migration(migrations.Migration):
    dependencies = [
        ("insurance", "0001_insurance_core"),
        ("ledger", "0018_insurance_reference"),
        ("identity", "0005_reporting_f11"),
        ("documents", "0001_documents"),
    ]

    operations = [
        *[op for t in TABLES for op in tenant_table_ops(t)],
        *[op for t in APPEND_ONLY for op in tenant_table_ops(t, append_only=True)],
        migrations.RunSQL(NOMINEES_SQL, NOMINEES_REVERSE),
        migrations.RunSQL(EVENTS_SQL, EVENTS_REVERSE),
        migrations.RunSQL(PAYMENT_SQL, PAYMENT_REVERSE),
        *fk_ops(),
    ]
