# Data Model: Credit Card Management (F19)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions are those of F01 ([../001-ledger-core/data-model.md](../001-ledger-core/data-model.md)) and
F02 ([../002-account-management/data-model.md](../002-account-management/data-model.md)):

- UUID v7 ids; `tenant_id UUID NOT NULL` with an RLS policy on every table.
- Money is `NUMERIC(19,4)` plus the account currency (INR only, OQ-10); rates `NUMERIC(20,10)`;
  reward points `BIGINT`.
- `created_at` and `created_by` on every table.
- **Append-only** tables reject `UPDATE` and `DELETE` by trigger. A correction adds a row; the newest row per key is the
  current one (a `current_*` view selects it), so an old row is never touched. `CardStatement` is
  the one exception: its `superseded_by_id` is set once, by the supersede operation, and the
  trigger allows only that column to change from null.
- References into other modules (ledger accounts, entries, lines, documents, people, F02 accounts
  and statements) are UUID columns with database foreign keys added in migration SQL, so the module
  never imports another module's models (Principle VII).

**Nothing in this feature stores a bill status, balance, utilisation, owed split, cost total or
estimate.** Stored amounts are either figures copied from a document or entered by the owner, or
point-in-time check results (mismatch flags).

---

## CardProfile

One per F02 `credit_card` account. Created from the `AccountRegistered` event.

| Field | Type | Rules |
|---|---|---|
| tenant_id, account_id | UUID | `account_id` unique; F02 `FinancialAccount` of type `credit_card` |
| variant | text null | for example "Elite"; display only |
| emi_ledger_account_id | UUID null | the per-card "EMI principal not yet billed" liability, created on the first plan (R4) |
| predecessor_profile_id | UUID null → CardProfile | set when this card replaces another (R14) |
| point_value | NUMERIC(19,4) null | owner-set rupee value per point (FR-023a); estimate only; null = none |

Network and last 4 come from F02. No number, CVV or PIN is stored (FR-028).

**Audit**: create, change point value.

## CardLimitVersion (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, profile_id | UUID | |
| effective_from | date | unique with `profile_id`; the first equals the open date (or the date the limit became known) |
| limit_amount | NUMERIC(19,4) null | `>= 0`; null = limit unknown (never 0) |
| source | enum `owner`, `statement`, `registration` | |
| document_id | UUID null | |

Current limit on a date = the latest version with `effective_from <= date`. **Audit**: every row.

## CardCycleVersion (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, profile_id | UUID | |
| effective_from | date | unique with `profile_id` |
| statement_day | smallint | 1-31; clamped to the month's last day when used |
| due_days | smallint | 1-60; days from statement date to due date |
| monthly_rate | NUMERIC(20,10) null | percent per month; null = unknown |
| gst_rate | NUMERIC(20,10) null | percent on charges; null falls back to the household default |
| status | enum `owner`, `proposed`, `confirmed` | proposals never apply until confirmed (R11) |

**Audit**: every row.

## AddOnCard

| Field | Type | Rules |
|---|---|---|
| tenant_id, profile_id | UUID | primary card |
| holder_person_id | UUID → Person | |
| last4 | char(4) | digits only |
| active | bool | |
| closed_on | date null | |

Unique on (`profile_id`, `last4`). **Audit**: create, close.

## CardLineHolder (append-only)

Attributes a posted spend or credit to the holder who made it.

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id | UUID | the F01 entry (one row per current attribution) |
| add_on_id | UUID null → AddOnCard | null = primary holder |
| person_id | UUID | the holder |
| source | enum `statement`, `owner` | |

Newest row per `entry_id` wins.

---

## CardStatement (append-only)

The statement summary (FR-001). Also the source of the bill.

| Field | Type | Rules |
|---|---|---|
| tenant_id, profile_id | UUID | |
| statement_date | date | unique with `profile_id` among non-superseded rows |
| period_start, period_end | date null | |
| due_date | date | the issuer's printed date; never shifted |
| opening_balance | NUMERIC(19,4) null | null only for owner-entered bills |
| purchases | NUMERIC(19,4) null | purchases and debits |
| emis_billed | NUMERIC(19,4) null | as printed (OQ-4) |
| interest | NUMERIC(19,4) null | revolving interest |
| fees | NUMERIC(19,4) null | |
| taxes | NUMERIC(19,4) null | GST on fees and interest |
| payments_credits | NUMERIC(19,4) null | payments, refunds and credits, as a positive number |
| new_emi_conversions | NUMERIC(19,4) null | memo; not part of the identity |
| total_due | NUMERIC(19,4) | may be zero or negative (card in credit) |
| minimum_due | NUMERIC(19,4) | `>= 0` |
| source | enum `document`, `owner` | |
| document_id | UUID null → Document | required when `source = document`; page or row reference in `source_ref` |
| source_ref | text null | |
| f02_statement_id | UUID null | the F02 reconciliation statement for the same period |
| identity_result | enum `balanced`, `not_checked` | `not_checked` only for owner entries with Unknown fields; a failing identity is never stored (the statement is refused) |
| superseded_by_id | UUID null → CardStatement | set only by the supersede operation (newest row wins) |
| fact_status | enum `verified`, `derived` | verified: document and balanced; derived: owner-entered |

Constraints: for `document` rows all summary fields are non-null and
`opening + purchases + emis_billed + interest + fees + taxes - payments_credits = total_due`
holds (check constraint). `due_date >= statement_date`.

**Audit**: record (document), manual entry, supersede.

## CardStatementPoints

| Field | Type | Rules |
|---|---|---|
| tenant_id, statement_id | UUID | one per statement; absent when the issuer prints none |
| opening, earned, redeemed, expired, closing | BIGINT null | non-negative |
| expiring_soon_points | BIGINT null | |
| expiring_on | date null | |
| chain_ok | bool | opening + earned - redeemed - expired = closing; false is a flag, not a block |
| continues_previous | bool null | opening = previous closing; null for the first statement |

Append-only with the statement (a superseded statement carries its own row).

## SummaryMismatch (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, statement_id | UUID | |
| kind | enum `purchases`, `fees`, `taxes`, `interest`, `payments_credits`, `emis_billed` | |
| summary_amount, lines_amount | NUMERIC(19,4) | point-in-time evidence |
| resolved_by_id | UUID null | set by a later superseding check row |

Flags from FR-003; never block posting.

---

## EmiPlan

| Field | Type | Rules |
|---|---|---|
| tenant_id, profile_id | UUID | |
| source_entry_id | UUID null | the purchase being converted, when known |
| principal | NUMERIC(19,4) | `> 0` |
| annual_rate | NUMERIC(20,10) null | null = unknown |
| tenure_months | smallint null | null = unknown |
| instalment_amount | NUMERIC(19,4) null | |
| processing_fee | NUMERIC(19,4) null | |
| start_date | date | |
| origin | enum `owner`, `statement` | statement-created plans are `verified` |
| conversion_posted | bool | true when the issuer showed a conversion credit and `emi_conversion` posted (R4, OQ-2) |
| state | enum `active`, `pre_closed`, `completed` | |
| fact_status | enum `verified`, `derived` | |

Mutable fields are limited to `state` (changes are audited with the cause). Terms never change;
corrections add a new plan row and mark the old one `completed` with a note via audit.

**State transitions**: `active` -> `pre_closed` (owner action or statement bills the remaining
principal) -> `completed` (remaining principal reaches zero); `active` -> `completed` (final
instalment billed). No other transitions.

**Audit**: create, state change, pre-closure, mismatch.

## EmiInstalment (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, plan_id, statement_id | UUID | unique with `plan_id` and `sequence` |
| sequence | smallint | 1.. |
| principal_part | NUMERIC(19,4) | `>= 0` |
| interest_part | NUMERIC(19,4) | `>= 0` |
| tax_part | NUMERIC(19,4) | `>= 0` |
| issuer_remaining_principal | NUMERIC(19,4) null | printed figure, when shown |
| principal_entry_id | UUID null | the `emi_instalment` ledger entry |
| interest_entry_id | UUID null | the expense line for interest |

## EmiPrincipalMismatch (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, plan_id, instalment_id | UUID | |
| computed_remaining, issuer_remaining | NUMERIC(19,4) | point-in-time evidence; the issuer's is Verified |

---

## CardLineClassification (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id | UUID | the F01 entry of the cost or benefit line; newest row per `entry_id` wins |
| charge_type | enum `annual_joining_fee`, `interest_revolving`, `late_fee`, `over_limit_fee`, `emi_interest`, `emi_processing_foreclosure_fee`, `cash_advance_fee`, `forex_markup`, `fuel_surcharge`, `fuel_surcharge_waiver`, `other_fee`, `tax_on_charge`, `cashback`, `reward_redemption` | benefit types are the last two |
| rule_id | text null | null when set by the owner |
| confidence | enum `high`, `medium`, `low`, `owner` | |

**Audit**: owner override.

## CardDispute

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id | UUID | the disputed card line |
| state | enum `open`, `reversed`, `rejected` | `open` -> `reversed` or `rejected`; terminal states are final |
| reversal_entry_id | UUID null | set when `reversed`; F01 `EntryLink` joins the two entries |
| note | text null | |

Only `state`, `reversal_entry_id` and `note` change after creation, each audited. A disputed amount
stays in the owed amount until `reversed` (FR-026).

## CardOutsidePayment

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id | UUID | the credit on the card |
| payer_person_id | UUID null | or `payer_name` |
| payer_name | text null | one of the two is set |
| treatment | enum `gift`, `loan`, `other` | OQ-6 |
| confirmed | bool | counts for bill status only when true |

## CardSettings (one per tenant)

| Field | Type | Rules |
|---|---|---|
| utilisation_threshold | NUMERIC(9,6) | default 30 (percent) |
| default_gst_rate | NUMERIC(20,10) | default 18 (OQ-7) |

---

## Relationships

```text
F02 FinancialAccount(credit_card) 1─1 CardProfile 1─* CardLimitVersion | CardCycleVersion | AddOnCard
CardProfile 1─* CardStatement 0..1─1 CardStatementPoints;  CardStatement 1─* SummaryMismatch
CardProfile 1─* EmiPlan 1─* EmiInstalment *─1 CardStatement;  EmiPlan 1─* EmiPrincipalMismatch
JournalEntry (F01) 0..1─1 CardLineClassification | CardLineHolder | CardDispute | CardOutsidePayment
CardProfile ─▶ predecessor CardProfile;  CardProfile 0..1─1 LedgerAccount (EMI principal)
every change ─▶ AuditRecord (F01)
```

## Posting templates (one per accounting event)

| Event | Template | Lines |
|---|---|---|
| Card purchase, fees, interest, GST, cashback | F01 `expense` / `income` (posted by F03) | D expense (category) / C card liability; cashback: D card / C income |
| Card bill payment | F01 `transfer` | D card liability / C savings |
| Opening balance | F01 `opening_balance` | per F02 |
| EMI conversion shown by issuer (R4) | `emi_conversion` (new) | D card liability / C EMI principal account |
| Billed instalment principal (R4) | `emi_instalment` (new) | D EMI principal account / C card liability |
| EMI interest, processing fee, foreclosure fee, GST on them | F01 `expense` | D expense (category) / C card liability |
| Pre-closure principal | `emi_instalment` | for the remaining principal |

## Derived read models (computed, never stored)

| Read model | Inputs |
|---|---|
| Card bill and status | `CardStatement`, card payment lines, `CardOutsidePayment`, EntryLink matches (R5) |
| Payment application | oldest-bill-first over payments dated after each statement date |
| Interest estimate and actual-vs-estimate | unpaid, `CardCycleVersion` rate, next `CardStatement.interest` |
| Owed split | card and EMI ledger balances, open-bill remaining |
| Utilisation and trend | owed, `CardLimitVersion`, statement dates |
| Cost per card | `CardLineClassification` joined to ledger lines by period |
| Points balance and expiry | latest `CardStatementPoints` |
| Spends by holder, payments by payer | `CardLineHolder`, payment source accounts |
| Upcoming dues | open bills across cards by due date |
