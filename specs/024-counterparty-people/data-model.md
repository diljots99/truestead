# 024 data model

Person tables are in `categorisation`, the UPI id registry in `accounts` (tenant owned, row-level
security). Other modules are referenced by plain UUID columns.

## Changes to `cat_payee`
| Column | Type | Notes |
|---|---|---|
| notes | text, default '' | free text |
| roles | jsonb list of text, default [] | lower case tags |

## New `account_upi_id` (accounts module)
The layer rules forbid accounts importing categorisation, and transfer matching (accounts) must read
own-account UPI ids, so the registry lives in accounts. A person is a plain `payee_id` column.

| Column | Type | Notes |
|---|---|---|
| id | uuid7 | |
| value | varchar(120) | trimmed, lower case |
| account_id | FK financial_account, null | set for an own account's UPI id |
| payee_id | uuid, null | the counterparty person (plain id into `cat_payee`) |
| created_at, created_by, tenant_id | | |

Constraints: unique (tenant, value); check exactly one of account_id, payee_id; index (tenant,
payee_id). Backfill (migration `categorisation.0003`): every `cat_payee_alias` of kind `vpa` becomes
a row (lower-cased), idempotent; if the migration role cannot bypass row-level security the copy is
skipped and the application copies an alias on first use. The alias rows are kept (legacy).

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
`cat_entry_payee.source` gains the value `own_acct` (payee null) for R9. No new column.

## Migration safety
Additive only (nullable or defaulted columns, new tables), reversible, no table rewrite, the
backfill is idempotent. Old code keeps working against the new schema.
