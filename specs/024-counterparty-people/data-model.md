# 024 data model

All tables are in the `categorisation` app (tenant owned, row-level security, `Stamped`). Other
modules are referenced by plain UUID columns.

## Changes to `cat_payee`
| Column | Type | Notes |
|---|---|---|
| notes | text, default '' | free text |
| roles | jsonb list of text, default [] | lower case tags |

## New `cat_upi_id`
| Column | Type | Notes |
|---|---|---|
| id | uuid7 | |
| value | varchar(120) | trimmed, lower case |
| payee_id | FK cat_payee, null | set for a person's UPI id |
| account_id | uuid, null | financial account (plain id) |
| created_at, created_by, tenant_id | | |

Constraints: unique (tenant, value); check exactly one of payee_id, account_id; index on payee,
and on (tenant, account_id). Backfill: every `cat_payee_alias` of kind `vpa` becomes a row
(lower-cased). The alias rows are kept (legacy, still moved by merge).

## New `cat_entry_association`
| Column | Type | Notes |
|---|---|---|
| id | uuid7 | |
| entry_id | uuid | the ledger entry (never edited) |
| payee_id | FK cat_payee | |
| kind | varchar(20) | see R13 |
| amount | numeric(19,4), null | part of the entry; null = all |
| note | text | |
| deleted_at | timestamp null | soft delete |

Index (tenant, entry_id), (tenant, payee_id). Check amount > 0 when set.

## Changes to `cat_payee_merge`
`moved_upi_ids` json list, `moved_associations` json list, `roles_before` json list, defaults empty.

## Entry flag
`cat_entry_payee.source` gains the value `own_account` (payee null) for R9. No new column.

## Migration safety
Additive only (nullable or defaulted columns, new tables), reversible, no table rewrite, the
backfill is idempotent. Old code keeps working against the new schema.
