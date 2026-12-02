# Data Model: Credit Score Tracking (F20)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions are those of F01 ([../001-ledger-core/data-model.md](../001-ledger-core/data-model.md)) and
F02 ([../002-account-management/data-model.md](../002-account-management/data-model.md)):

- UUID v7 ids; `tenant_id UUID NOT NULL` with an RLS policy on every tenant-owned table;
  `created_at` and `created_by` on every table.
- Money is `NUMERIC(19,4)` plus `currency CHAR(3)` (always `INR` for bureau data; the column is kept so
  the money rules hold uniformly). Rates and ratios are `NUMERIC(9,6)`. Scores are `SMALLINT`.
- References into other modules (documents, people, platform credit records, reminders) are UUID
  columns with raw-SQL foreign keys added in the migration, so the module imports no foreign model
  (Principle VII).
- Every change listed under "Audit" writes an audit record in the same transaction.
- **Access**: every table below is credit data. Row visibility is `can_view_member(actor, member_id)`
  (member and household owner only; no grants), applied by the application layer on every query.
- **No table stores a platform balance.** Report figures (balances, limits, overdue) are **facts copied
  from a document** and carry the report as provenance; no balance, net-worth or total query reads
  them as the platform's current balance (Principle I). Comparison with the platform is computed on
  read or stored as a flag with its inputs.
- **Unknown is null**, never zero: unknown score, limit, balance, close date and days past due are
  null with a `*_unknown_reason` where the report explains why.

---

## Shared reference data (not tenant-owned; read-only to the application role)

| Dataset | Content | Used for |
|---|---|---|
| `lender_aliases_v1.json` | `alias_norm` → `institution_code`, with `note` (merger, brand) | R7 lender resolution |
| `credit_type_map_v1.json` | bureau, bureau account type text → platform kind (`home_loan`, `personal_loan`, `credit_card`, `credit_line`, `gold_loan`, `vehicle_loan`, `education_loan`, `consumer_loan`, `other`) and `reports_expected` flag, and `revolving` flag | R6 type match; utilisation (revolving only) |
| `adverse_status_map_v1.json` | bureau status text → `normal`, `late`, `adverse` class and label (`settled`, `written_off`, `suit_filed`, `wilful_default`, `restructured`, `doubtful`, `loss`) | R9 adverse flags |
| `bureau_scales_v1.json` | bureau → default score range, for display when the report omits it (the report's own range wins) | history chart |
| `credit_suggestion_templates_v1.json` | rule id → fixed text template and the fact names it uses | R16 |

Each file has a `dataset_version`; a report and a suggestion record the version they were evaluated
with.

---

## BureauReport

One row per imported report. The original is a vault document.

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| member_id | UUID | `Person` the report belongs to; required |
| document_id | UUID | F09 document (type `credit_report`, sensitive); unique per report |
| bureau | enum `cibil`, `experian`, `equifax`, `crif` | |
| report_date | date null | null only while `state = needs_review` |
| score | smallint null | null with `score_status` below |
| score_status | enum `scored`, `no_score_insufficient_history`, `not_read` | `no_score…` is shown as "no score — insufficient history", never zero (FR-011) |
| score_min, score_max | smallint null | the report's own scale |
| score_version_label | text null | for example the scoring model name as printed |
| state | enum `reading`, `needs_review`, `recorded`, `duplicate`, `superseded`, `failed` | transitions below |
| reader_id, reader_version | text null | the F03 reader that read it (built-in or household) |
| read_method | enum `built_in`, `household_reader`, `ai_assisted` | |
| check_result | JSONB | the reading-check comparisons (expected, found, location); never contains personal details |
| report_ref_hash | bytea null | keyed hash (R14) |
| duplicate_of_id | UUID null | when `state = duplicate` |
| source | enum `upload`, `email` | |
| received_at | timestamp | |
| recorded_at | timestamp null | when the check passed |
| identity_check | enum `match`, `mismatch`, `unverifiable` | R15 |
| summary | JSONB | the report's own summary block (counts and totals) as read, kept for the check and the review screen |

Constraints:
- Unique (`tenant_id`, `member_id`, `bureau`, `report_ref_hash`) where `state IN ('recorded','needs_review','reading')`.
- `recorded` requires `report_date IS NOT NULL` and `check_result.passed = true` (CHECK).
- `scored` requires `score BETWEEN score_min AND score_max` when both are present.

**State transitions**: `reading → recorded` (check passed); `reading → needs_review` (check failed or
layout unrecognised; nothing else written); `needs_review → recorded | failed` (after a fixed reader or
the owner's re-run); `reading → duplicate`; `recorded → superseded` only when the owner replaces a
report with a corrected one for the same bureau and date. `recorded` reports are never edited; their
children are append-only (below). **Audit**: import, state change, reassign, supersede, delete request.

## ReportPersonalDetail

| Field | Type | Rules |
|---|---|---|
| id, report_id | UUID | |
| kind | enum `name`, `pan`, `dob`, `address`, `phone`, `email`, `other_id` | |
| value_ct | bytea | field-level ciphertext with the per-tenant key (R13) |
| masked | text | computed at write time; the only form returned by lists and reads |
| position | smallint | order within the report (addresses and phones repeat) |

Append-only. **Audit**: reveal (who, kind, report; never the value).

## ReportAccount

One row per account (tradeline) on a recorded report. Append-only.

| Field | Type | Rules |
|---|---|---|
| id, report_id | UUID | |
| tradeline_key | bytea | keyed hash (R8) |
| lender_name | text | as printed |
| lender_institution_code | text null | resolved by alias; null if unresolved |
| bureau_account_type | text | as printed |
| platform_kind | enum (the kinds in `credit_type_map`) null | null when unmapped |
| ownership | enum `individual`, `joint`, `guarantor`, `authorised_user`, `unknown` | |
| number_masked | text null | as printed (bureaus mask); never a full number |
| number_last4 | text null | when printed |
| open_date, close_date | date null | |
| date_reported | date null | the bureau's "reported" date for the balance |
| sanctioned_amount, credit_limit, current_balance, overdue_amount | NUMERIC(19,4) null | |
| currency | char(3) | |
| bureau_status | text null | as printed |
| status_class | enum `normal`, `late`, `adverse`, `closed`, `unknown` | from `adverse_status_map` |
| adverse_label | text null | `settled`, `written_off`, … |
| revolving | bool | from the type map |
| match_state | enum `matched`, `possible_match`, `unknown`, `not_applicable` | `not_applicable` for `expected_absent` decisions |
| matched_record_ref | JSONB null | `{kind, id}` of the platform record |
| match_evidence | JSONB | the points that produced `match_state`, the candidates considered, the dataset versions |
| match_decision_source | enum `auto`, `owner`, `carried` | `carried` = from an earlier report's decision (R8) |

Index: (`report_id`), (`tenant_id`, `tradeline_key`). `match_state`, `matched_record_ref`,
`match_evidence` and `match_decision_source` are the only mutable columns, changed by the cross-check
service and by owner decisions (each change audited); everything printed on the report is immutable
(update trigger rejects changes to the other columns).

## ReportPaymentMonth

| Field | Type | Rules |
|---|---|---|
| id, report_account_id | UUID | |
| month | date | first day of the month |
| days_past_due | smallint null | null = not reported; 0 = on time |
| status_code | text null | as printed (for example `STD`, `SMA`, `XXX`) |
| class | enum `on_time`, `late`, `adverse`, `no_data` | |

Unique (`report_account_id`, `month`). Append-only.

## ReportEnquiry

| Field | Type | Rules |
|---|---|---|
| id, report_id | UUID | |
| enquiry_key | bytea | keyed hash over bureau, enquiry date, normalised lender, purpose, amount (for carrying marks) |
| enquiry_date | date | |
| lender_name | text | as printed |
| lender_institution_code | text null | |
| purpose | text null | |
| amount | NUMERIC(19,4) null | where shown |
| recognised | enum `unmarked`, `recognised`, `not_recognised` | the **effective** marking, copied from `EnquiryMark` when read, updated when the owner marks |

Append-only apart from `recognised`.

## EnquiryMark

The owner's decision, kept across reports (FR-009).

| Field | Type | Rules |
|---|---|---|
| id, member_id | UUID | |
| enquiry_key | bytea | unique with `member_id` |
| recognised | enum `recognised`, `not_recognised` | |
| marked_at, marked_by | | |

**Audit**: every mark and every change.

## AccountLink

The owner's decision about a tradeline, kept across reports (R8).

| Field | Type | Rules |
|---|---|---|
| id, member_id | UUID | |
| tradeline_key | bytea | unique with `member_id` where `active` |
| decision | enum `linked`, `not_mine`, `expected_absent` | |
| platform_record_ref | JSONB null | required when `linked`; `{kind, id}` |
| active | bool | superseded decisions are kept (`active = false`), never overwritten |
| decided_at, decided_by | | |

**Audit**: create, change (with the old decision).

## CrossCheckFlag

| Field | Type | Rules |
|---|---|---|
| id, report_id | UUID | |
| member_id | UUID | denormalised for the visibility rule and queries |
| kind | enum `unknown_account`, `possible_match_unconfirmed`, `late_payment`, `adverse_status`, `overdue_amount`, `balance_difference`, `closed_reported_open`, `guarantor_or_joint`, `unrecognised_enquiry`, `missing_from_report`, `identity_mismatch` | |
| subject_key | text | stable key within the report: tradeline key, `tradeline:month`, enquiry key, platform record id, or `report` |
| report_account_id, enquiry_id | UUID null | the item the flag is about |
| platform_record_ref | JSONB null | the platform record compared, if any |
| details | JSONB | the facts shown (month, days past due, amounts as decimal strings, platform status, difference, delay note flag) |
| severity | enum `attention`, `review`, `info` | fixed per kind; a column so lists sort |
| state | enum `open`, `acknowledged`, `disputed`, `resolved`, `dismissed`, `cleared` | |
| cleared_reason | text null | for `cleared` |
| first_seen_report_id | UUID | |
| state_changed_at, state_changed_by | | |

Unique (`report_id`, `kind`, `subject_key`). Flags are never deleted; recheck upserts (R9).
**Audit**: state changes, creation of `unknown_account` flags, dismissals.

## Dispute

| Field | Type | Rules |
|---|---|---|
| id, member_id | UUID | |
| flag_id, enquiry_id, report_account_id | UUID null | **exactly one** is set (CHECK) |
| bureau | enum (as BureauReport) | |
| raised_on | date | |
| reference | text null | the bureau's dispute reference |
| status | enum `open`, `resolved`, `rejected` | |
| resolved_on | date null | required when not `open` |
| resolution_suggested_by_report_id | UUID null | R17 |
| notes | text null | plain text; UI warns not to paste identifiers |
| last_reviewed_on | date | for the review reminder |

Documents (correspondence) are F09 documents linked through the link target `credit_dispute`.
**Audit**: create, status change, confirmation of a suggested resolution.

## Suggestion

| Field | Type | Rules |
|---|---|---|
| id, member_id | UUID | |
| rule_id, rule_version | text | |
| dataset_version | text | the template set used |
| report_id | UUID null | the report whose facts were used |
| facts | JSONB | list of `{name, value, source}`; sources reference a report row or platform record |
| facts_hash | bytea | to keep a dismissal while facts are unchanged |
| text | text | rendered from the fixed template |
| linked_flag_id, linked_record_ref | | |
| state | enum `shown`, `dismissed`, `done` | |
| state_changed_at, state_changed_by | | |

Unique (`member_id`, `rule_id`, `subject_key`, `facts_hash`). **Audit**: dismiss, done.
There is **no** column for a predicted score or a product (checked by a schema test).

## LenderAlias (household)

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| alias_norm | text | normalised bureau lender name; unique per tenant |
| institution_code | text | F02 institution code (shared or household institution) |
| source | enum `owner_confirmed` | |

**Audit**: create, delete.

## CreditSetting (one row per tenant) and CreditMemberSetting

| Field | Type | Rules |
|---|---|---|
| utilisation_threshold | NUMERIC(9,6) | default 0.30 |
| balance_difference_tolerance | NUMERIC(19,4) | default 1.00 |
| closed_open_delay_days | smallint | default 45 |
| dispute_review_interval_days | smallint | default 30 (owner decision, OQ-7) |
| rule_switches | JSONB | `{rule_id: bool}` |
| non_reporting_kinds | text[] | platform kinds treated as expected absent; default private loans |
| integration_enabled | bool | always false while no adapter is registered (R19); a CHECK in the application layer, tested |
| refresh_interval_months (per member) | smallint | `CreditMemberSetting`; default 3 |

**Audit**: every change.

---

## Cross-module effects

| Direction | What | How |
|---|---|---|
| credit → documents | store original, link, unlock | `documents.application` |
| documents → credit | visibility of `credit_report` and `credit_dispute` links | link-target registry; function `can_view_member` |
| credit → ingestion (F03) | read a report with a reader | port `ReportReading` |
| credit → accounts, cards, loans | candidate pool, outstanding as of a date, payment status for a month, next statement date | port `PlatformCreditAccounts`, adapters registered by each module |
| accounts, cards, loans → credit | prefill accepted, then `link` | `AccountPrefill` DTO; `credit.application.accounts.link` |
| credit → reminders (F10) | refresh and dispute-review reminders | port `Reminders` |
| credit → others | owner-only summary (latest score, open flag counts) | `credit.application.summaries` |

## Retention and deletion

Reports and children follow the vault: deleting the document (F09 bin, re-auth, impact preview) marks
the report `superseded` with reason `source_deleted`, keeps the score history points (score, date,
bureau; no identifiers) unless the owner chooses "delete all data from this report", which purges
details, accounts, enquiries, flags and suggestions for it after the vault's confirmation. The F09 impact
preview lists the dependent credit rows. Disputes keep their own record and documents.
