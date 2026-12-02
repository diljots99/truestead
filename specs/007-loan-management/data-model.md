# Data Model: Loan Management (F05)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions are those of F01 ([../001-ledger-core/data-model.md](../001-ledger-core/data-model.md)) and
F02 ([../002-account-management/data-model.md](../002-account-management/data-model.md)):

- UUID v7 ids; `tenant_id UUID NOT NULL` with an RLS policy on every tenant-owned table.
- Money is `NUMERIC(19,4)` plus `currency CHAR(3)`; rates and percentages `NUMERIC(9,6)`; weights
  `NUMERIC(12,3)`.
- `created_at` and `created_by` on every table. Tables marked **append-only** reject `UPDATE` and
  `DELETE` by trigger.
- References into other modules (ledger accounts and entries, financial accounts, documents, people)
  are UUID columns with database foreign keys added in the migration with raw SQL, so integrity holds
  without importing the other module's models (Principle VII).

**No table in this feature stores a live balance or a schedule.** Outstanding principal, accrued
interest, available limit, loan-to-value, schedules, projections and EMI status are computed on read
(research R3, R8). Stored amounts are only:

- **Facts copied from a document**: an SOA's opening and closing principal and its rows; an interest
  certificate's figures; a lender schedule's rows.
- **Terms the owner records**: sanctioned amount, EMI, rate, limits, charge rules, commitments.
- **Point-in-time evidence**: `soa_match.platform_*` and `loan_soa.platform_closing_at_import` record what
  the ledger showed at reconciliation, for the audit trail. No balance query reads them.

## Shared reference data

None new. Institutions come from F02. The InCred reader definition is F03 reader data.

## F02 and F01 extensions (public, not tables of this module)

| Where | Change |
|---|---|
| F02 `FinancialAccount.type` | adds `loan` (liability) and `loan_receivable` (asset). Holders, responsibility versions, lifecycle and the closing rule apply unchanged |
| F01 templates | adds `loan_disbursal_to_account`, `loan_disbursal_to_party`, `loan_disbursal_refinance`, `loan_receivable_advance`, `loan_capitalised_interest`; extends "Loan payment" with charge and tax lines; adds `reclassify_split` (N target lines) |
| F01 system accounts | adds `SYS-LOAN-PURCHASE-PENDING` ("Loan-funded purchases pending asset", asset); `Receivables from persons` and `Payables to persons` already exist |
| F01 categories (`category_template_v3`) | adds "Loan interest", "Loan charges" (processing fee, bounce, penal interest, prepayment, foreclosure, late fee), "Tax on loan charges" under Expenses; "Interest from private loans" under Income |
| F01 `RecurringItem` | used as is (research R5) |
| F03 reader registry | `loan_soa` and `repayment_schedule` document kinds (research R10) |

---

## Loan (`pfm.loans`)

### Loan

| Field | Type | Rules |
|---|---|---|
| id, tenant_id | UUID | |
| financial_account_id | UUID | the F02 account; unique; type `loan` or `loan_receivable` |
| kind | enum `home`, `personal`, `gold`, `vehicle`, `education`, `loan_against_property`, `credit_line`, `private_taken`, `private_given` | `private_given` pairs with `loan_receivable`, every other kind with `loan` |
| purpose | enum null `self_occupied`, `let_out`, `education`, `business`, `other` | for F14 (Q7: this closed list is accepted) |
| lender_institution_code | text null | F02 institution |
| lender_person_id | UUID null | for private loans (the other party); exactly one of the two lender fields for non-private kinds is set |
| loan_number_ciphertext, loan_number_last4, loan_number_blind | bytea, char(4), bytea | research R12; only `last4` is serialised |
| sanctioned_amount | NUMERIC(19,4) null | null = unknown |
| start_date | date null | |
| repayment_pattern | enum `emi`, `interest_only_bullet`, `drawdown`, `no_fixed_schedule` | |
| emi_day | smallint null | 1–31 (clamped to the month end) |
| repaying_financial_account_id | UUID null | F02 account the EMI leaves |
| interest_method | enum `monthly_reducing`, `daily_actual_365` | default from settings |
| emi_rounding | enum `nearest`, `up` | |
| maturity_date | date null | bullet and gold loans |
| bullet_amount | NUMERIC(19,4) null | |
| credit_limit | NUMERIC(19,4) null | credit lines |
| limit_valid_to | date null | |
| prepayment_charge_rule | jsonb | `{percent, tax_percent, free_amount_per_year, applies_when, minimum_charge}`, all nullable (unknown stays unknown) |
| foreclosure_charge_rule | jsonb | same shape |
| ltv_max_percent | NUMERIC(9,6) null | gold loans (lender limit) |
| ltv_warning_percent | NUMERIC(9,6) null | null = household default 70 |
| predecessor_loan_id | UUID null | renewal or refinance origin (also in `loan_link`) |
| recurring_item_id | UUID null | F01 recurring item (R5) |
| lifecycle | enum `active`, `closed`, `refinanced` | closed or refinanced only when ledger balance is exactly zero; refinanced is set by `record_refinance` |
| closed_on | date null | |

**Derived, never stored**: outstanding principal and its status, accrued interest, sanctioned-undisbursed,
available limit, next due date, remaining tenure, LTV.

**Audit**: create, change terms, close, reopen (a closed loan is reopened with a reason; refinanced loans are reopened only by unlinking the refinance).

### LoanTermVersion (append-only)

| Field | Type | Rules |
|---|---|---|
| loan_id, effective_from | UUID, date | unique with `supersedes_id IS NULL` per (loan, date); a correction is a new row with `supersedes_id` |
| rate_kind | enum `fixed`, `floating` | |
| fixed_rate | NUMERIC(9,6) null | percent per year |
| benchmark_name | text null | for example "repo" |
| benchmark_value | NUMERIC(9,6) null | owner-entered |
| spread | NUMERIC(9,6) null | |
| effective_rate | NUMERIC(9,6) null | fixed rate or benchmark + spread, validated; null = Unknown (no projection) |
| emi_amount | NUMERIC(19,4) null | |
| tenure_months_remaining | int null | as stated at that date; null = Unknown |
| change_kind | enum `initial`, `rate_changed_emi_kept`, `rate_changed_tenure_kept`, `moratorium`, `emi_changed`, `part_payment_effect`, `other` | FR-015 |
| moratorium_until | date null | |
| supersedes_id | UUID null | |
| note | text null | |

**Audit**: create.

### Disbursal

| Field | Type | Rules |
|---|---|---|
| loan_id | UUID | |
| disbursal_date | date | |
| amount | NUMERIC(19,4) | `> 0`; currency = loan currency |
| recipient_kind | enum `own_account`, `party`, `refinance` | `refinance` is created only by `record_refinance`, never by `POST /disbursals` (research R16, R20) |
| recipient_financial_account_id | UUID null | for `own_account` |
| recipient_person_id | UUID null | for `party` (seller, builder, dealer) |
| closes_loan_id | UUID null | for `refinance` |
| entry_id | UUID | the posted entry (template by kind, research R16) |
| soa_row_id | UUID null | when created from an SOA row |

Unique on (`loan_id`, `entry_id`). A disbursal is evidence the owner confirms; it is never inferred.

**Audit**: create.

### Repayment

One row per matched payment event for the loan (an EMI, interest-only payment, part-payment,
foreclosure, drawdown repayment or private-loan repayment).

| Field | Type | Rules |
|---|---|---|
| loan_id | UUID | |
| entry_id | UUID | the F01 entry the allocation lives on (unique per loan) |
| paid_on | date | |
| kind | enum `emi`, `interest_only`, `part_payment`, `foreclosure`, `drawdown_repayment`, `private_repayment`, `capitalisation` | |
| principal_amount, interest_amount, charges_amount | NUMERIC(19,4) | `>= 0`; sum equals the payment, enforced by domain check and the posted entry's balance |
| split_status | enum `derived`, `verified` | `verified` only when confirmed by an SOA row (or lender-figure entry confirmed by SOA) |
| payer_person_id | UUID null | null = the repaying account's owner |
| payer_untracked | bool | payer is not an owned account (research R4) |
| supersedes_id | UUID null | the repayment row this one replaces (verification or correction); unique, so a row is superseded at most once |
| expected_entry_id | UUID null | the F01 expected entry fulfilled |
| occurrence_date | date null | the original due date (differs from `paid_on` after a bounce) |
| soa_row_id | UUID null | |
| effect | enum null `emi_reduced`, `tenure_reduced`, `closed`, `unknown` | part-payments and foreclosure, owner-recorded (R15) |

The ledger lines of `entry_id` are the single source of truth for amounts; the three amounts here are the
allocation recorded for display and reconciliation and are checked to equal the ledger lines
(integration test, invariant). **Append-only, with no exception.** Verifying a split (an SOA confirms it) and
correcting a split each insert a new row whose `supersedes_id` points at the row it replaces; the
current split of a payment is the row that no other row supersedes.

**Audit**: record, correct (reclassify), verify.

### LoanCharge

| Field | Type | Rules |
|---|---|---|
| loan_id | UUID | |
| kind | enum `processing_fee`, `bounce`, `penal_interest`, `late_fee`, `prepayment`, `foreclosure`, `other` | |
| charged_on | date | |
| amount | NUMERIC(19,4) | `> 0` |
| tax_amount | NUMERIC(19,4) | `>= 0`, posted to `Tax on loan charges` |
| entry_id | UUID | the posted fee entry |
| repayment_id | UUID null | when part of a repayment's charges |
| soa_row_id | UUID null | |

**Append-only.** **Audit**: record.

### ExpectedEmiStatus (view, not a table)

For each F01 `ExpectedEntry` of the loan's recurring item: occurrence date, expected amount,
status `upcoming | paid | bounced | overdue` (derived, research R4), `paid_on`, matched `repayment_id`.

State rule: `overdue` = state `upcoming` and `occurrence_date < today`; `paid` requires a matched entry
(SC-006).

### LoanLink (append-only)

| Field | Type | Rules |
|---|---|---|
| old_loan_id, new_loan_id | UUID | different loans, same tenant |
| kind | enum `refinance`, `balance_transfer`, `renewal`, `top_up` | |
| linked_on | date | |
| disbursal_id | UUID null | the refinance disbursal that cleared the old loan |
| unlinks_link_id | UUID null | an unlink is a new row |

**Audit**: link, unlink.

### Pledge

| Field | Type | Rules |
|---|---|---|
| loan_id | UUID | current loan |
| description | text | |
| weight_grams | NUMERIC(12,3) | `> 0` |
| purity | enum `karat` or fineness | `karat` 8–24, or `fineness_per_thousand` 1–999 |
| pledge_ref | text null | lender's reference |
| receipt_document_id | UUID null | F09 |
| state | enum `active`, `released` | |
| pledged_on, released_on | date, date null | |

### PledgeHistory (append-only)

`pledge_id`, `loan_id`, `from_date`, `to_date null`; a renewal adds a row and keeps the pledge (R17).

### LoanAlertState

| Field | Type | Rules |
|---|---|---|
| loan_id, kind | UUID, enum `ltv_warning`, `ltv_limit`, `target_date`, `commitment_behind` | unique together |
| armed | bool | false after an alert is sent; re-armed by hysteresis (R17) |
| last_ratio | NUMERIC(9,6) null | point-in-time evidence |
| last_alerted_at | timestamptz null | |

### PrivateLoanTerms (1:1 with a private loan; every field nullable)

| Field | Type | Rules |
|---|---|---|
| loan_id | UUID | |
| interest_rate | NUMERIC(9,6) null | percent per year |
| interest_kind | enum null `simple`, `compound` | |
| interest_due | enum null `monthly`, `quarterly`, `yearly`, `at_end`, `none` | |
| commitment_kind | enum null `fixed_schedule`, `target_date`, `interest_only`, `best_effort` | |
| commitment_text | text null | the owner's wording, stored verbatim |
| target_date | date null | |
| instalment_amount | NUMERIC(19,4) null | for `fixed_schedule` |
| instalment_frequency | enum null | |
| reminder_lead_days | int null | default from settings |

Null means not agreed or unknown, never zero.

### LoanSoa

| Field | Type | Rules |
|---|---|---|
| loan_id | UUID | |
| document_id | UUID null | F09 original (null for a manual summary) |
| source | enum `reader`, `spreadsheet`, `manual_summary` | |
| reader_ref, reader_version | text null | recorded per F03 FR-009b |
| period_start, period_end | date | no overlap with another non-superseded SOA of the same loan (exclusion constraint, as F02 statements) |
| opening_principal, closing_principal | NUMERIC(19,4) | facts from the document |
| gate_result | enum `passed`, `failed` | |
| state | enum `imported`, `reconciling`, `reconciled`, `broken`, `superseded` | |
| reconciled_at, broken_reason | | |
| platform_closing_at_import | NUMERIC(19,4) null | point-in-time evidence |
| implied_rate | NUMERIC(9,6) null | evidence for FR-014 |
| rate_change_flag | bool | |

```text
imported --gate failed--> (F03 review queue, nothing posted; no LoanSoa row is created)
imported --rows matched, differences confirmed--> reconciling
reconciling --closing principal = ledger balance--> reconciled
reconciled --posting at or before period_end on loan account--> broken
broken --re-reconcile--> reconciling
```

**Audit**: import, reconcile, break, supersede.

### LoanSoaRow (append-only)

`soa_id`, `row_no`, `row_date`, `row_kind` (`emi`, `disbursal`, `charge`, `rate_change`, `capitalisation`,
`adjustment`, `interest_only`), `principal`, `interest`, `charges`, `tax`, `total`, `reference`,
`page_ref` (provenance: page, row), `document_locator`.

### SoaMatch (append-only)

| Field | Type | Rules |
|---|---|---|
| soa_row_id | UUID | |
| entry_id | UUID null | null = unmatched, raised to the owner |
| state | enum `proposed`, `confirmed`, `rejected`, `paid_otherwise` | |
| reasons | jsonb | why proposed (date, amount, reference) |
| platform_principal, platform_interest, platform_charges | NUMERIC(19,4) null | evidence |
| difference_kind | enum null `none`, `principal`, `interest`, `charges`, `missing_entry` | |
| resolution_entry_id | UUID null | the reclassification or new entry that resolved it |
| decided_by, decided_at | | |

**Audit**: propose, confirm, reject, resolve.

### LenderScheduleRow

`loan_id`, `document_id`, `due_date`, `emi`, `principal`, `interest`, `closing`; superseded by a newer
lender schedule by `superseded_by_id`.

### InterestCertificate

`loan_id`, `financial_year` (for example `2026-27`), `interest_amount`, `principal_amount null`,
`document_id`, `difference_interest` (point-in-time evidence against recorded facts), `flag`.

### LoanSettings (per tenant, 1 row)

`soa_match_window_days` (3), `rate_change_tolerance_pp` (0.05), `ltv_warning_default_percent` (70),
`default_interest_method`, `default_emi_rounding`, `reminder_lead_days_instalment` (7),
`reminder_lead_days_target` (30).

---

## Not tables

- **Projection** and **Calculator scenario**: computed responses with stated assumptions; never stored.
- **Card EMI row**: an F19 DTO merged into the list on read (research R23).
- **Tax summary**: computed from repayments and charges per financial year.

## Posting templates (additions, one per accounting event)

| Template | Lines (side → account) |
|---|---|
| Loan disbursal to account | D owner's bank account / C loan liability |
| Loan disbursal to party | D `SYS-LOAN-PURCHASE-PENDING` / C loan liability |
| Loan disbursal, refinance | D old loan liability (cleared) + D bank account (top-up) + D fees expense / C new loan liability (gross) + C bank (fees paid) |
| Loan payment | D loan liability (principal) + D interest expense + D charges expense + D tax on charges / C bank account, or C `Payables to persons` when the payer is untracked |
| Loan receivable advance | D `loan_receivable` asset / C bank account |
| Loan receivable repayment | D bank account / C `loan_receivable` asset (principal) + C interest income |
| Capitalised interest | D interest expense / C loan liability |
| Reclassify split | C the old line's account / D each target line; `Derived`; linked to the original |

## Database invariants (added)

- RLS on every table; fail-closed tenant manager.
- `LoanTermVersion`, `Repayment` (amounts), `LoanCharge`, `LoanLink`, `LoanSoaRow`, `SoaMatch`,
  `PledgeHistory`: append-only triggers.
- Exclusion constraint (`btree_gist`) on `LoanSoa (loan_id, daterange(period_start, period_end,'[]'))`
  where `state <> 'superseded'`.
- Check: `principal_amount + interest_amount + charges_amount > 0` and each `>= 0`.
- Check: a loan with `lifecycle IN ('closed','refinanced')` has a zero ledger balance, enforced in the
  application close operation and verified by a nightly job that flags any drift.
- Deferred check that `loan.kind = private_given` links to a `loan_receivable` financial account.
