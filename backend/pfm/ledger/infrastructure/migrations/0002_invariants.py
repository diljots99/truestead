"""Database-enforced ledger invariants (research R4): balance, immutability, reversal-once,
append-only status history, row-level security, and draft discarding without DELETE rights."""

from django.db import migrations

from pfm.common.db import tenant_table_ops

BALANCE_SQL = """
CREATE OR REPLACE FUNCTION check_entry_balanced() RETURNS trigger AS $$
DECLARE
  v_entry uuid;
  v_state text;
  v_lines int;
  v_total numeric;
  v_bad record;
BEGIN
  IF TG_TABLE_NAME = 'journal_line' THEN
    v_entry := COALESCE(NEW.entry_id, OLD.entry_id);
  ELSE
    v_entry := NEW.id;
  END IF;
  SELECT state INTO v_state FROM journal_entry WHERE id = v_entry;
  IF v_state IS DISTINCT FROM 'posted' THEN
    RETURN NULL;
  END IF;
  SELECT count(*), COALESCE(sum(amount), 0) INTO v_lines, v_total
    FROM journal_line WHERE entry_id = v_entry;
  IF v_lines < 2 THEN
    RAISE EXCEPTION 'unbalanced_entry: posted entry % has % line(s); at least two are required',
      v_entry, v_lines USING ERRCODE = 'P0001';
  END IF;
  IF v_total <= 0 THEN
    RAISE EXCEPTION 'unbalanced_entry: posted entry % has a zero total', v_entry
      USING ERRCODE = 'P0001';
  END IF;
  SELECT currency,
         sum(CASE WHEN side = 'D' THEN amount ELSE 0 END) AS debits,
         sum(CASE WHEN side = 'C' THEN amount ELSE 0 END) AS credits
    INTO v_bad
    FROM journal_line WHERE entry_id = v_entry
    GROUP BY currency
    HAVING sum(CASE WHEN side = 'D' THEN amount ELSE -amount END) <> 0
    LIMIT 1;
  IF FOUND THEN
    RAISE EXCEPTION 'unbalanced_entry: posted entry % does not balance in % (debits %, credits %)',
      v_entry, v_bad.currency, v_bad.debits, v_bad.credits USING ERRCODE = 'P0001';
  END IF;
  RETURN NULL;
END $$ LANGUAGE plpgsql;

CREATE CONSTRAINT TRIGGER journal_line_balanced
  AFTER INSERT OR UPDATE ON journal_line
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION check_entry_balanced();

CREATE CONSTRAINT TRIGGER journal_entry_balanced
  AFTER INSERT OR UPDATE ON journal_entry
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION check_entry_balanced();
"""

IMMUTABLE_SQL = """
CREATE OR REPLACE FUNCTION guard_posted_entry() RETURNS trigger AS $$
BEGIN
  IF OLD.state = 'posted' THEN
    RAISE EXCEPTION 'posted_immutable: posted entry % cannot be changed or deleted; correct it by reversal',
      OLD.id USING ERRCODE = 'P0001';
  END IF;
  IF TG_OP = 'DELETE' THEN
    RETURN OLD;
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER journal_entry_immutable BEFORE UPDATE OR DELETE ON journal_entry
  FOR EACH ROW EXECUTE FUNCTION guard_posted_entry();

CREATE OR REPLACE FUNCTION guard_posted_line() RETURNS trigger AS $$
DECLARE
  v_state text;
BEGIN
  SELECT state INTO v_state FROM journal_entry
    WHERE id = CASE WHEN TG_OP = 'DELETE' THEN OLD.entry_id ELSE NEW.entry_id END;
  IF v_state = 'posted' THEN
    RAISE EXCEPTION 'posted_immutable: lines of a posted entry cannot be added, changed or deleted'
      USING ERRCODE = 'P0001';
  END IF;
  IF TG_OP = 'UPDATE' AND OLD.entry_id <> NEW.entry_id THEN
    SELECT state INTO v_state FROM journal_entry WHERE id = OLD.entry_id;
    IF v_state = 'posted' THEN
      RAISE EXCEPTION 'posted_immutable: a line cannot be moved out of a posted entry'
        USING ERRCODE = 'P0001';
    END IF;
  END IF;
  IF TG_OP = 'DELETE' THEN
    RETURN OLD;
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER journal_line_immutable BEFORE INSERT OR UPDATE OR DELETE ON journal_line
  FOR EACH ROW EXECUTE FUNCTION guard_posted_line();
"""

# The application role has no DELETE on journal tables. Discarding a draft goes through this
# function, which can only ever delete drafts (it runs with the owner's rights).
DISCARD_SQL = """
CREATE OR REPLACE FUNCTION discard_draft_entry(p_entry uuid) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
  v_tenant uuid := NULLIF(current_setting('app.tenant_id', true), '')::uuid;
  v_state text;
BEGIN
  SELECT state INTO v_state FROM journal_entry WHERE id = p_entry AND tenant_id = v_tenant;
  IF v_state IS NULL THEN
    RETURN false;
  END IF;
  IF v_state <> 'draft' THEN
    RAISE EXCEPTION 'posted_immutable: only drafts can be discarded' USING ERRCODE = 'P0001';
  END IF;
  DELETE FROM journal_line WHERE entry_id = p_entry AND tenant_id = v_tenant;
  DELETE FROM journal_entry WHERE id = p_entry AND tenant_id = v_tenant;
  RETURN true;
END $$;

CREATE OR REPLACE FUNCTION replace_draft_lines(p_entry uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
  v_tenant uuid := NULLIF(current_setting('app.tenant_id', true), '')::uuid;
  v_state text;
BEGIN
  SELECT state INTO v_state FROM journal_entry WHERE id = p_entry AND tenant_id = v_tenant;
  IF v_state IS DISTINCT FROM 'draft' THEN
    RAISE EXCEPTION 'posted_immutable: only a draft''s lines can be replaced' USING ERRCODE = 'P0001';
  END IF;
  DELETE FROM journal_line WHERE entry_id = p_entry AND tenant_id = v_tenant;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("ledger", "0001_initial")]

    operations = [
        *tenant_table_ops("ledger_account"),
        *tenant_table_ops("ledger_account_party"),
        *tenant_table_ops("journal_entry"),
        *tenant_table_ops("journal_line"),
        *tenant_table_ops("entry_status", append_only=True),
        migrations.RunSQL(
            BALANCE_SQL,
            "DROP TRIGGER journal_line_balanced ON journal_line;"
            "DROP TRIGGER journal_entry_balanced ON journal_entry;"
            "DROP FUNCTION check_entry_balanced();",
        ),
        migrations.RunSQL(
            IMMUTABLE_SQL,
            "DROP TRIGGER journal_entry_immutable ON journal_entry;"
            "DROP TRIGGER journal_line_immutable ON journal_line;"
            "DROP FUNCTION guard_posted_entry(); DROP FUNCTION guard_posted_line();",
        ),
        migrations.RunSQL(DISCARD_SQL, "DROP FUNCTION discard_draft_entry(uuid);"
                                       "DROP FUNCTION replace_draft_lines(uuid);"),
    ]
