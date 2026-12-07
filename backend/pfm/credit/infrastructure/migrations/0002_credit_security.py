"""Row-level security, immutability triggers and foreign keys into other modules' tables.

Report rows are facts copied from a document and are never edited: a trigger rejects any update to
the printed columns of an account or enquiry and any update at all to personal details and payment
months. Only the match decision columns of an account and the marking of an enquiry may change.
Raw SQL keeps the modules apart (Principle VII).
"""

from django.db import migrations

from pfm.common.db import tenant_table_ops

TABLES = (
    "credit_report",
    "credit_report_personal_detail",
    "credit_report_account",
    "credit_report_payment_month",
    "credit_report_enquiry",
    "credit_enquiry_mark",
    "credit_account_link",
    "credit_flag",
    "credit_dispute",
    "credit_suggestion",
    "credit_lender_alias",
    "credit_setting",
    "credit_member_setting",
)

# table -> columns that may change; every other column is immutable.
MUTABLE = {
    "credit_report_account": ("match_state", "matched_record_ref", "match_evidence", "match_decision_source"),
    "credit_report_enquiry": ("recognised",),
    "credit_report_personal_detail": (),
    "credit_report_payment_month": (),
}


def immutable_sql(table: str, columns: tuple[str, ...]) -> tuple[str, str]:
    fn = f"{table}_printed_columns"
    drops = "".join(f" - '{c}'" for c in columns)
    forward = f"""
    CREATE OR REPLACE FUNCTION {fn}() RETURNS trigger AS $$
    BEGIN
      IF (to_jsonb(NEW){drops}) IS DISTINCT FROM (to_jsonb(OLD){drops}) THEN
        RAISE EXCEPTION 'immutable: printed report data in % cannot be changed', TG_TABLE_NAME
          USING ERRCODE = 'P0001';
      END IF;
      RETURN NEW;
    END $$ LANGUAGE plpgsql;
    DROP TRIGGER IF EXISTS {table}_immutable ON {table};
    CREATE TRIGGER {table}_immutable BEFORE UPDATE ON {table}
      FOR EACH ROW EXECUTE FUNCTION {fn}();
    """
    reverse = f"DROP TRIGGER IF EXISTS {table}_immutable ON {table}; DROP FUNCTION IF EXISTS {fn}();"
    return forward, reverse


RECORDED_SQL = """
CREATE OR REPLACE FUNCTION credit_report_recorded_check() RETURNS trigger AS $$
BEGIN
  IF NEW.state = 'recorded' AND COALESCE((NEW.check_result->>'passed')::boolean, false) IS NOT TRUE THEN
    RAISE EXCEPTION 'check_not_passed: a report is recorded only after the reading check passed'
      USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS credit_report_recorded ON credit_report;
CREATE TRIGGER credit_report_recorded BEFORE INSERT OR UPDATE ON credit_report
  FOR EACH ROW EXECUTE FUNCTION credit_report_recorded_check();
"""
RECORDED_REVERSE = (
    "DROP TRIGGER IF EXISTS credit_report_recorded ON credit_report;"
    "DROP FUNCTION IF EXISTS credit_report_recorded_check();"
)

UNIQUE_REF_SQL = """
CREATE UNIQUE INDEX credit_report_ref_unique ON credit_report (tenant_id, member_id, bureau, report_ref_hash)
  WHERE state IN ('recorded', 'needs_review', 'reading') AND report_ref_hash IS NOT NULL;
"""
UNIQUE_REF_REVERSE = "DROP INDEX IF EXISTS credit_report_ref_unique;"

FOREIGN_KEYS = [
    ("credit_report", "member_id", "person"),
    ("credit_report", "document_id", "document"),
    ("credit_enquiry_mark", "member_id", "person"),
    ("credit_account_link", "member_id", "person"),
    ("credit_flag", "member_id", "person"),
    ("credit_dispute", "member_id", "person"),
    ("credit_suggestion", "member_id", "person"),
    ("credit_member_setting", "member_id", "person"),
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
        ("credit", "0001_credit_core"),
        ("identity", "0005_reporting_f11"),
        ("documents", "0006_generated_report_type"),
    ]

    operations = [
        *[op for t in TABLES for op in tenant_table_ops(t)],
        *[migrations.RunSQL(*immutable_sql(t, cols)) for t, cols in MUTABLE.items()],
        migrations.RunSQL(RECORDED_SQL, RECORDED_REVERSE),
        migrations.RunSQL(UNIQUE_REF_SQL, UNIQUE_REF_REVERSE),
        *fk_ops(),
    ]
