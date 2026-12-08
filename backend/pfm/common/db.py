"""SQL helpers used by migrations: row-level security and privileges (research R4, R7, R8)."""

from django.db import migrations

APP_ROLE = "pfm_app"

# Tables the application role may never DELETE from (ledger facts; drafts are discarded through
# the SECURITY DEFINER function discard_draft_entry()).
NO_DELETE_TABLES = ("journal_entry", "journal_line", "document")
# Shared reference data (not tenant-owned): the application role may only read it. Seed and
# update jobs run as the owner role.
SHARED_READONLY_TABLES = (
    "institution",
    "exchange_rate",
    "document_type",
    "invest_instrument",
    "invest_published_price",
    "invest_bullion_rate",
    "invest_asset_class_map",
    "invest_purity_factor",
    "invest_post_office_rule",
    "invest_business_calendar",
    "tax_rule_set_version",
)
# Append-only tables: no UPDATE and no DELETE for the application role (also enforced by triggers).
APPEND_ONLY_TABLES = (
    "audit_record",
    "entry_status",
    "entry_link",
    "category_tag",
    "line_property_tag",
    "entry_note",
    "period_event",
    "entry_reference",
    "account_keyring",
    "holding_version",
    "holding_share",
    "statement_event",
    "transfer_match_event",
    "ingest_extraction_correction",
    "ingest_reader_version",
    "card_limit_version",
    "card_cycle_version",
    "card_line_holder",
    "card_statement_points",
    "card_summary_mismatch",
    "card_emi_instalment",
    "card_emi_mismatch",
    "card_line_classification",
    "ob_obligation_terms",
    "ob_occurrence_event",
    "ob_match_event",
    "ob_subscription_price",
    "invest_holding_instrument_version",
    "invest_holder_share",
    "invest_keyring",
    "invest_transaction_charge",
    "invest_corporate_action",
    "invest_stated_value",
    "invest_pledge_link",
    "invest_target_allocation",
    "invest_allocation_split",
    "loan_term_version",
    "loan_repayment",
    "loan_charge",
    "loan_link",
    "loan_soa_row",
    "loan_soa_match",
    "loan_pledge_history",
    "category_version",
    "report_guest_access_event",
    "fc_accuracy_record",
    "fc_accuracy_measurement",
    "optimizer_analysis",
    "report_share_link_access_event",
    "report_public_access_log",
    "nw_dashboard_share",
    "health_settings_version",
    "health_component_setting",
    "health_band_point",
    "health_snapshot",
    "health_component_result",
    "health_component_input",
    "asset_holding_version",
    "asset_holding_share",
    "asset_purchase_link",
    "asset_claim_event",
    "asset_valuation",
    "asset_expiry",
    "tax_profile",
    "tax_owner_entry",
    "tax_deduction_classification",
    "tax_estimate_snapshot",
    "tax_rule_set_approval",
    "tax_ca_verification",
    "tax_ais_item_note",
    "goal_rate_assumption",
    "goal_earmark_change",
    "goal_emergency_snapshot",
    "goal_spend_link",
    "goal_outcome",
    "property_share_set",
    "tenancy_term",
    "rent_adjustment",
    "payment_allocation",
    "late_fee_rule",
    "deposit_event",
    "property_grant",
    "meter_reading",
    "meter_change",
    "utility_billing_run",
    "ticket_invoice",
    "staff_assignment",
    "staff_advance",
    "staff_advance_recovery",
    "rent_receipt",
    "insurance_policy_event",
    "insurance_policy_value",
    "insurance_claim_event",
)


def ensure_app_role_sql() -> str:
    return f"""
    DO $$ BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
        CREATE ROLE {APP_ROLE} NOLOGIN;
      END IF;
    END $$;
    GRANT USAGE ON SCHEMA public TO {APP_ROLE};
    """


def rls_sql(table: str) -> str:
    """Enable and force RLS keyed on the session's app.tenant_id; no tenant means no rows."""
    return f"""
    ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
    ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS tenant_isolation ON {table};
    CREATE POLICY tenant_isolation ON {table}
      USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
    """


def append_only_trigger_sql(table: str) -> str:
    return f"""
    CREATE OR REPLACE FUNCTION reject_append_only_change() RETURNS trigger AS $$
    BEGIN
      RAISE EXCEPTION 'append_only: % rows cannot be changed or deleted', TG_TABLE_NAME
        USING ERRCODE = 'P0001';
    END $$ LANGUAGE plpgsql;
    DROP TRIGGER IF EXISTS {table}_append_only ON {table};
    CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table}
      FOR EACH ROW EXECUTE FUNCTION reject_append_only_change();
    """


def tenant_table_ops(table: str, append_only: bool = False) -> list[migrations.RunSQL]:
    """Operations every tenant-owned table gets in the migration that creates it."""
    ops = [
        migrations.RunSQL(ensure_app_role_sql(), migrations.RunSQL.noop),
        migrations.RunSQL(rls_sql(table), f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;"),
    ]
    if append_only:
        ops.append(
            migrations.RunSQL(
                append_only_trigger_sql(table),
                f"DROP TRIGGER IF EXISTS {table}_append_only ON {table};",
            )
        )
    return ops


def grant_app_privileges_sql() -> str:
    """Grant the app role what it needs, then take back what the ledger rules forbid."""

    def revoke(table: str, privileges: str) -> str:
        return (
            f"DO $$ BEGIN IF to_regclass('public.{table}') IS NOT NULL THEN "
            f"EXECUTE 'REVOKE {privileges} ON TABLE {table} FROM {APP_ROLE}'; END IF; END $$;"
        )

    revoke_delete = "\n".join(revoke(t, "DELETE") for t in NO_DELETE_TABLES)
    revoke_change = "\n".join(revoke(t, "UPDATE, DELETE") for t in APPEND_ONLY_TABLES)
    revoke_write = "\n".join(revoke(t, "INSERT, UPDATE, DELETE") for t in SHARED_READONLY_TABLES)
    return f"""
    {ensure_app_role_sql()}
    GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE};
    GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE};
    {revoke_delete}
    {revoke_change}
    {revoke_write}
    """
