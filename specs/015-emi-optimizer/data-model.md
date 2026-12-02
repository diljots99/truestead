# Data Model: EMI Optimizer (F13)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions are the same as F01 ([../001-ledger-core/data-model.md](../001-ledger-core/data-model.md)):

- UUID v7 ids; `tenant_id UUID NOT NULL` with an RLS policy on every tenant-owned table.
- `created_at` and `created_by` on every table.
- Tables marked **append-only** reject `UPDATE` and `DELETE` by trigger.
- Money is `NUMERIC(19,4)` stored at currency scale; rates and percentages `NUMERIC(9,6)`.
- Every change listed under "Audit" writes an audit record in the same transaction.

**Single home**: the optimizer stores **no loan, balance, rate or tax fact of its own** (Principle I).
Upstream figures live in their owning modules. The only copies are (a) the immutable snapshot inside a
saved analysis, labelled as what was used at that time, and (b) the interim owner-entered tax input,
which has one home here until F14 takes it over.

**Currency**: every money value in snapshots, requests and results is INR; documents carry
`"currency": "INR"` once at the top level and the API serialises money as F01's `Money` object
(`amount` decimal string plus ISO 4217 `currency`). Rates and ratios are plain decimal strings.

**References to other modules** (`loan_id`, `person_id`, `account_id`, `reminder_id`) are UUID columns
with **no database foreign key**; they are validated through the ports when written.

---

## Shared reference data (not tenant-owned; read-only to the application role)

### TaxLimitSet (file `reference/tax_limits_v1.json`, interim)

| Field | Type | Rules |
|---|---|---|
| assessment_year | text | for example `2027-28` |
| regime | enum `old`, `new` | |
| head | text | `home_loan_interest_self_occupied` (first release) |
| section | text | `24(b)` |
| annual_limit | NUMERIC(19,4) | for example 2,00,000.00 |
| dataset_version | text | `tax_limits_v1` |

Owned by F13 until F14 takes over its reference data (Q11); then this file is removed and the port
returns F14's. Numbers in the file are source-cited in the file's `source` field.

---

## Tenant tables

### OptimizerTaxInput (`optimizer_tax_input`, interim until F14)

| Field | Type | Rules |
|---|---|---|
| id, tenant_id | UUID | |
| person_id | UUID | the member whose tax position this is (Q5) |
| assessment_year | text | |
| regime | enum `old`, `new` | |
| marginal_rate | NUMERIC(9,6) null | fraction, for example `0.300000`; null = unknown (tax effects not applied) |
| remaining_80c | NUMERIC(19,4) null | null = unknown |
| note | text | optional, ≤ 500 chars |

Unique `(tenant_id, person_id, assessment_year)`. Used only while the `TaxContext` port has no F14
adapter; when F14 exists the stored row is ignored and flagged "superseded by Tax planner", and `PUT /optimizer/tax-inputs` answers 409 (the contract states the same). Audit: create and
change.

### OptimizerSettings (`optimizer_settings`)

| Field | Type | Rules |
|---|---|---|
| id, tenant_id | UUID | one row per tenant |
| objective_ranking | text[5] | permutation of `interest_saved`, `emi_freed`, `loans_closed`, `debt_free_date`, `liquidity_kept` |
| objective_weights | jsonb null | decimal strings summing to `1`; overrides ranking when set |
| default_source_account_ids | uuid[] null | null = all available-now accounts |
| default_alternative_return | NUMERIC(9,6) null | after-tax fraction; null = use F08 defaults |
| rollover_assumed | bool | default true (monthly mode) |

Audit: change.

### OptimizerAnalysis (`optimizer_analysis`, **append-only**)

| Field | Type | Rules |
|---|---|---|
| id, tenant_id | UUID | |
| title | text | owner's label, ≤ 120 chars |
| mode | enum `lump_sum`, `monthly_extra` | |
| as_of | date | the date the snapshot describes |
| engine_version | text | for example `1.0.0` |
| inputs_hash | char(64) | SHA-256 of canonical JSON of `snapshot` + `request` |
| snapshot | jsonb | `InputSnapshot` (below), decimal strings only |
| request | jsonb | `EvaluationRequest` (below) |
| result | jsonb | `Result` (below) |
| flags | text[] | `stale_data`, `unknown_tax`, `over_capacity`, `forecast_unchecked`, … |

Rules:

- Append-only by trigger. Retitling is not offered in v1: the owner saves a new analysis.
- A CHECK that `inputs_hash` is 64 hex characters; a test scans `snapshot`, `request` and `result`
  for any JSON number used for money (all money is a string).
- Retention: kept until the owner deletes the analysis; delete is a soft `deleted_at` on a separate
  `optimizer_analysis_state` row (so the analysis row stays immutable): see below.

### OptimizerAnalysisState (`optimizer_analysis_state`)

| Field | Type | Rules |
|---|---|---|
| analysis_id | UUID PK | one row per analysis |
| tenant_id | UUID | |
| deleted_at | timestamptz null | the owner removed it from lists; bytes retained 30 days, then purged by a task |
| deleted_by | UUID null | |

Audit: delete and restore.

### PrepaymentPlan (`prepayment_plan`)

| Field | Type | Rules |
|---|---|---|
| id, tenant_id | UUID | |
| name | text | ≤ 120 chars |
| analysis_id | UUID | the analysis it came from (FK within the module) |
| status | enum `active`, `completed`, `abandoned` | transitions below |
| mode | enum `lump_sum`, `monthly_extra` | |
| objective_ranking | text[5] | copied from the request for display |
| monthly_extra | NUMERIC(19,4) null | for monthly mode |
| remind | bool | F10 reminders for planned monthly extras; default true when the plan has a monthly extra (FR-010b: extras MUST appear as reminders), the owner may switch off; false and ignored when there is no monthly extra |
| note | text | optional, ≤ 1000 chars |
| closed_at | timestamptz null | |

State transitions:

```text
active ──all items done──▶ completed
active ──owner abandons──▶ abandoned
completed / abandoned: no further change (copy to a new plan instead)
```

Items of an `active` plan can be edited (amounts, order, option, planned month); every edit is
audited and keeps the earlier values in the audit record.

### PrepaymentPlanItem (`prepayment_plan_item`)

| Field | Type | Rules |
|---|---|---|
| id, tenant_id, plan_id | UUID | |
| sequence | int | order within the plan, from 1 |
| loan_id | UUID | F05 loan or F19 card EMI/revolving balance id |
| loan_kind | enum `loan`, `card_emi`, `card_revolving` | |
| planned_amount | NUMERIC(19,4) | principal to prepay, > 0 |
| option | enum `reduce_tenure`, `reduce_emi`, `not_applicable` | |
| planned_month | date null | first of the month; null = as soon as possible |
| reminder_id | UUID null | F10 reminder, when `remind` is on |

**Progress is not stored.** It is derived on read from F05's recorded prepayments for `loan_id` in a
window starting at `planned_month` (or the plan's creation): `not_started` (nothing recorded),
`partly_done` (recorded < planned), `done` (recorded ≥ planned), `different` (a prepayment was
recorded to another loan and none to this one). Recorded prepayments are never copied.

---

## Value objects (JSON documents; defined here, validated by the domain model)

All money and rates are decimal strings; dates ISO 8601; unknown is `null` plus a `*_status` field
and a reason code, never `0`.

### InputSnapshot

| Field | Meaning |
|---|---|
| as_of | date the snapshot describes |
| loans[] | `LoanState`: `loan_id`, `kind` (`loan`, `card_emi`, `card_revolving`), `label` (no account numbers), `legal_holder_note`, `responsibility_share`, `outstanding_principal`, `accrued_interest`, `nominal_rate`, `rate_type` (`fixed`, `floating`), `emi`, `remaining_months`, `next_due`, `charge_rule` (rate, GST rate, fixed fee, applies_to), `restrictions` (lock-in end, minimum prepayment, max per year, used this year, permitted options, fixed-rate penalty), `tax_category` (`none`, `home_loan_self_occupied`, …), `data_status` (`current`, `stale`, `unknown`), `last_reconciled_on`, `simulator_state` (opaque F05 token with the parameters the simulator needs) |
| liquidity | `available_now`, `accessible_with_notice` (with notice days, penalty), `by_asset_type[]` (amount, F08 default growth rate), `source_account_ids`, `status` |
| emergency_target | amount, `months`, `method` (`goal` or `computed`), `confirm_needed` |
| dues_30d | amount and list of obligations (ids, dates, amounts) |
| forecast | `low_path[]` (day 0..90: date, balance, minimum), `monthly_surplus[]` (12 months), `disposable_income_monthly`, `status` (`checked`, `unchecked`) |
| tax | per person: `regime`, `marginal_rate`, `remaining_80c`, `limits[]`, `rule_version`, `source` (`f14`, `owner_entered`, `unknown`) |
| debt_health | current debt component and the inputs F12 needs to recompute; `status` |

### EvaluationRequest

| Field | Meaning |
|---|---|
| mode | `lump_sum` or `monthly_extra` |
| amount | principal to prepay (lump sum); default = largest within capacity |
| monthly_extra | amount per month (monthly mode) |
| owner_order | list of loan ids (optional) |
| allocation_override | list of `{loan_id, amount, option}` when the owner adjusts the proposal |
| objective_ranking / objective_weights | as in settings, or overrides |
| alternative_return | `{value, source: "f08_default" | "owner_override"}` |
| rollover | bool |
| include_legal_view | bool |

### Result

| Field | Meaning |
|---|---|
| capacity | `CapacityResult` (below) |
| loan_costs[] | `LoanCostProfile` |
| strategies[] | `StrategyResult` |
| best_by_objective | map objective → strategy id |
| proposal | `{strategy_id, why[], gives_up[]}` |
| trade_offs[] | liquidity and reserve, charges, tax, opportunity cost, restrictions and rate-change statements |
| assumptions[] | every assumption in plain language, each with `kind` |
| flags[] | as in the analysis |
| disclaimer | fixed guidance text |

### CapacityResult

`available_now`, `accessible_with_notice`, `emergency_target` (and `method`), `dues_30d`, `tier_capacity`,
`forecast_capacity` (or `null` when unchecked), `capacity`, `limiting_date`, `limiting_reason`
(`tier`, `forecast`, `none`), `shortfall` (≥ 0, reserve or forecast already breached), `breach`
(for an analysed amount above capacity: `reserve_shortfall`, `forecast_shortfall`,
`first_breach_date`).

### LoanCostProfile

`loan_id`, `nominal_rate`, `effective_rate` (null with reason if tax unknown, then equals nominal),
`tax_effect` (`applied`, `not_applicable`, `unknown`), `charge` (`rate`, `gst`, `effective_rate_on_amount`),
`restrictions`, `eligibility` (`eligible`, `not_eligible` with `reason` and `eligible_from`),
`closing_amount`, `net_saving_per_rupee`, `alternative_difference_pp`, `data_status`.

### StrategyResult

`id`, `name` (`avalanche`, `snowball`, `owner_order`, `mixed:<k>`, `emi_first`, `permutation:<hash>`),
`allocations[]` (`loan_id`, `amount`, `charge`, `option`, `closes_loan`, `new_payoff_date`, `new_emi`,
`interest_saved`, `tax_effect`), `unallocated`, `totals` (`interest_saved`, `charges`, `emi_freed_monthly`,
`emi_freed_from`, `loans_closed[]` with dates, `debt_free_date`, `liquidity_kept`), `normalised`
(per objective 0..1), `weighted_score`, `disposable_income_change`, `debt_component_change`,
`monthly_flags[]` (monthly mode).

---

## Indexes and constraints

- `optimizer_analysis (tenant_id, created_at DESC)` for the list; `(tenant_id, inputs_hash)` non-unique
  (the same inputs may be saved twice with different titles).
- `prepayment_plan (tenant_id, status)`.
- `prepayment_plan_item (plan_id, sequence)` unique.
- CHECKs: `planned_amount > 0`; `marginal_rate BETWEEN 0 AND 1`; objective arrays have exactly five
  distinct known values; weights sum to 1.
- RLS policy `tenant_id = current_setting('app.tenant_id')::uuid` on all tenant tables.

## Audit

| Event | Recorded |
|---|---|
| Analysis saved | analysis id, mode, `inputs_hash`, flags |
| Analysis deleted / restored | analysis id |
| Plan created, item edited, status changed | plan id, before/after item values |
| Reminder toggled | plan id, reminder ids |
| Tax input or settings changed | before/after (rates are not secret but are masked in logs) |

## Cross-module effects

- **Reads only**: F05, F19, F08, F07, F10, F11, F12, F14 through ports.
- **Writes**: none to other modules, except F10 reminders when the owner enables them on a plan.
- **Events consumed**: none (progress is derived on read, R11).
- **Events published**: `PrepaymentPlanCreated`, `PrepaymentPlanClosed` (for F10 and the assistant to
  read), with ids only.
