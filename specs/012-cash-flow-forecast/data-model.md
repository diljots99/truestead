# Data Model: Cash Flow Forecasting (F11)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

The conventions are the same as F01 ([../001-ledger-core/data-model.md](../001-ledger-core/data-model.md)):

- UUID v7 ids.
- `tenant_id UUID NOT NULL` with an RLS policy on every table here (none is shared reference data).
- Money is `NUMERIC(19,4)` plus `currency CHAR(3)`; ratios and weights are `NUMERIC(9,6)`.
- `created_at` and `created_by` on every table.
- Tables marked **append-only** reject `UPDATE` and `DELETE` by trigger.
- Every change listed under "Audit" writes an audit record in the same transaction.
- References into other modules (accounts, categories, entries, recurring items, people) are UUID
  columns with database foreign keys added by raw SQL in the migration (Principle VII).

**This feature stores no ledger fact.** There are three kinds of table:

| Kind | Tables | Notes |
|---|---|---|
| **Plans and settings** (owner-entered, mutable, audited) | `forecast_setting`, `account_minimum`, `planned_item`, `scenario`, `scenario_override`, `outlier_decision`, `income_proposal`, `income_stream` | Plans are never shown as facts |
| **Derived data** (computed, replaceable, may be pruned) | `forecast_run`, `projected_item`, `projected_balance`, `spending_estimate`, `balance_flag` | Regenerable from a run's snapshot (R2, R13) |
| **Measurement evidence** (append-only) | `accuracy_record`, `accuracy_measurement` | Kept after the run snapshot is dropped |

---

## Plans and settings

### ForecastSetting (one row per tenant)

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID PK | |
| spend_history_months | int | 2–12, default 6 |
| outlier_multiple | NUMERIC(9,6) | > 1, default 3 |
| salary_window_days | int | 0–7, default 3 |
| stale_days | int | 7–120, default 35 |
| late_income_sensitivity_days | int | 1–30, default 7 |
| alert_horizon_days | int | 1–60, default 30 |
| realert_shortfall_growth | NUMERIC(19,4) | `> 0`, default 1000.0000 (INR); a flag re-alerts when its shortfall grows by more than this |
| disposable_income_view | enum `actual_month`, `monthly_equivalent` | default `monthly_equivalent` |

**Audit**: change (before and after).

### AccountMinimum (effective-dated versions)

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| account_id | UUID | liquid financial account (F02) |
| effective_from | date | |
| minimum | NUMERIC(19,4) | `>= 0`; in the account's currency |

Unique on (`account_id`, `effective_from`). The minimum valid on a day is the latest version with
`effective_from ≤ day`. No row means no minimum (threshold zero). A version is superseded by adding a
new row (history stays). **Audit**: create.

### IncomeProposal

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| account_id | UUID | credited account |
| kind | enum `salary`, `other_recurring` | |
| proposed_amount | NUMERIC(19,4) | latest credit |
| range_low, range_high | NUMERIC(19,4) | from observed credits |
| day_of_month | int | typical day |
| sample_entry_ids | UUID[] | at least 3 (F04 candidates) |
| source_candidate_ref | text | F04 candidate id, for de-duplication |
| state | enum `proposed`, `confirmed`, `dismissed` | |
| recurring_item_id | UUID null | set on confirm (F01 recurring item) |
| decided_at, decided_by | | |

```text
proposed ──confirm──▶ confirmed   (creates the F01 recurring item and an IncomeStream, atomically)
proposed ──dismiss──▶ dismissed   (not proposed again unless the pattern changes)
```

**Audit**: confirm, dismiss.

### IncomeStream

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| recurring_item_id | UUID | F01 recurring item (unique per tenant) |
| role | enum `salary`, `other_recurring` | |
| window_days | int | default from settings (±) |
| state | enum `active`, `ended` | follows the recurring item |

Amount and day are **not stored here**; they are read from the F01 recurring item (one home, Principle
I). **Audit**: create, end.

### PlannedItem

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| scenario_id | UUID null → Scenario | null = base forecast (FR-019) |
| name | text | |
| direction | enum `in`, `out` | |
| account_id | UUID | liquid account |
| amount | NUMERIC(19,4) | `> 0` |
| low_amount, high_amount | NUMERIC(19,4) null | optional range |
| currency | char(3) | the account's currency |
| source_kind | enum `owner_planned`, `owner_rent` | `owner_rent` only in the base, until F22 |
| commitment_class | enum `committed`, `investing`, `everyday`, `other` | default `other`; `owner_rent` is `other` (rent received is income) |
| expense_amount | NUMERIC(19,4) | the expense part for savings (default = amount for `out` items of class other, 0 for investing) |
| recurrence | enum `one_off`, `weekly`, `monthly`, `quarterly`, `yearly` | |
| first_date | date | within −1 to +12 months of creation |
| end_date | date null | |
| state | enum `active`, `ended` | |

Limits: 200 active planned items per household. **Audit**: create, change, end.

### Scenario and ScenarioOverride

**Scenario**

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| name | text | unique per tenant among active |
| note | text null | |
| state | enum `active`, `archived` | |

Limit 20 active scenarios.

**ScenarioOverride** (changes to *existing* source items; added items are `PlannedItem` with the
scenario id)

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| scenario_id | UUID | |
| kind | enum `pause_source`, `change_amount`, `shift_date`, `change_income` | |
| source_ref | text | stable series key, for example `sip:<id>`, `emi:<loan>`, `obligation:<id>`, `recurring:<id>` |
| from_date, to_date | date, date null | range the change covers |
| new_amount | NUMERIC(19,4) null | for `change_amount` and `change_income` |
| shift_days | int null | for `shift_date` |

Limit 50 overrides plus planned items per scenario. **Audit**: create, change, archive, delete.

### OutlierDecision

| Field | Type | Rules |
|---|---|---|
| entry_id | UUID | the ledger entry listed as an outlier (F01) |
| include | bool | true = count it in everyday spending |
| decided_at, decided_by | | |

Unique on (`entry_id`). **Audit**: change.

---

## Derived data

### ForecastRun

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| scope | enum `base` | scenarios are computed on read and have no stored run |
| role | enum `current`, `superseded`, `checkpoint`, `failed` | |
| trigger | enum `event`, `nightly`, `manual`, `checkpoint` | |
| as_of_date | date | day 0 |
| computed_at | timestamptz | |
| engine_version | text | |
| input_hash | char(64) | SHA-256 of the canonical snapshot (R2) |
| snapshot | jsonb null | kept for `current` and `checkpoint`; dropped after retention (R13) |
| assumptions | jsonb | structured list rendered by the UI (see below) |
| headline | jsonb | horizons (30, 60, 90 days, 6 and 12 months): expected, low, high; flag count; warnings |
| failure_reason | text null | when `role = failed` |
| duration_ms | int | |

Partial unique index: one `current` per tenant. A `failed` run never replaces `current`.

**Assumptions entry** (inside `assumptions`): `{ key, kind (starting_balance, income, obligation,
spending_method, held_constant, excluded, not_tracked, warning), text, value (Money or text),
source_ref, as_of }`. Every input that affected a figure is an entry (FR-007).

### ProjectedItem

| Field | Type | Rules |
|---|---|---|
| run_id | UUID | |
| item_date | date | |
| account_id | UUID | |
| direction | enum `in`, `out` | |
| amount, low_amount, high_amount | NUMERIC(19,4) | `low_amount ≤ amount ≤ high_amount` always describes the item's own amount range, for inflows and outflows alike. The engine, not this table, decides which end is the cautious one for the balance low line (an outflow's high amount lowers the balance; research.md R6) |
| currency | char(3) | the account's currency |
| exactness | enum `exact`, `estimated` | |
| status | enum `expected`, `late`, `overdue` | late for income, overdue for obligations |
| source_kind | enum `recurring`, `emi`, `card_bill`, `card_emi`, `obligation`, `sip`, `deposit_maturity`, `owner_planned`, `owner_rent`, `variable_spend` | |
| source_ref | text | stable key, opens the source |
| label | text | plain-language name |
| commitment_class | enum `committed`, `investing`, `everyday`, `other` | |
| expense_amount | NUMERIC(19,4) | accrual expense part (R3) |

Indexes: (`run_id`, `item_date`), (`run_id`, `account_id`, `item_date`). Variable-spend rows are one
per account per day, with the category breakdown in the run's `spending_estimate` rows.

### ProjectedBalance

| Field | Type | Rules |
|---|---|---|
| run_id | UUID | |
| account_id | UUID null | set for `series = account`; null for the two household total series (`total_responsibility`, `total_legal`) |
| series | enum `account`, `total_responsibility`, `total_legal` | |
| day | date | one row per day for 6 months; the last day of each month for months 7–12 (`granularity = month_end`) |
| granularity | enum `day`, `month_end` | |
| expected, low, high | NUMERIC(19,4) | in the account's currency; totals in INR |
| lowest_in_period | NUMERIC(19,4) null | for `month_end` rows: the lowest expected balance inside the month (Q6) |

Index (`run_id`, `series`, `account_id`, `day`). Total rows in INR use the rate held constant (R14); if a
rate is missing the foreign account is excluded and the run's assumptions say so.

### SpendingEstimate

| Field | Type | Rules |
|---|---|---|
| run_id | UUID | |
| category_id | UUID | |
| funding | enum `liquid`, `card` | |
| months_used | int | 0–12 |
| typical_monthly | NUMERIC(19,4) | median of monthly totals after outliers |
| low_monthly, high_monthly | NUMERIC(19,4) | min and max of the same monthly totals |
| outlier_entry_ids | UUID[] | removed (not overridden by the owner) |
| included_outlier_entry_ids | UUID[] | outliers the owner chose to include |

### BalanceFlag

| Field | Type | Rules |
|---|---|---|
| id | UUID | stable across runs |
| account_id | UUID | |
| kind | enum `negative`, `below_minimum` | |
| first_breach_date | date | identity with account and kind |
| last_breach_date | date | |
| shortfall | NUMERIC(19,4) | threshold minus the lowest balance in the run |
| lowest_balance | NUMERIC(19,4) | |
| threshold | NUMERIC(19,4) | zero or the minimum |
| cause_source_ref | text | the outflow that crosses the threshold |
| cause_label, cause_amount | text, NUMERIC | |
| surplus_accounts | jsonb | `[{account_id, surplus}]` on the first breach date |
| suggestion | jsonb null | `{amount, from_account_id, by_date, text, covered}`; `covered=false` with the largest headroom when none can cover it; labelled guidance |
| state | enum `open`, `cleared` | |
| opened_run_id, last_seen_run_id | UUID | |
| cleared_at | timestamptz null | |
| alert_ref | text null | F10 alert reference |
| alerted_shortfall | NUMERIC(19,4) null | shortfall at the time of the last alert (for re-alert rule, R8) |

Unique on (`account_id`, `kind`, `first_breach_date`) where `state = 'open'`.

```text
(no flag) ──run finds a breach run──▶ open ──alert (first breach ≤ 30 days)──▶ open (alerted)
open ──later run still breaches──▶ open (fields updated; re-alert if shortfall grew by more than `realert_shortfall_growth` or the date moved earlier)
open ──projection no longer breaches (for example a transfer recorded)──▶ cleared (alert cleared)
```

---

## Measurement evidence (append-only)

### AccuracyRecord

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| checkpoint_run_id | UUID | the checkpoint run (its snapshot is replayable until retention ends) |
| made_on | date | the Monday it was made |
| due_on | date | `made_on + 30` days |
| account_ids | UUID[] | accounts in the projected total |
| projected_total | NUMERIC(19,4) | INR |
| projected_low, projected_high | NUMERIC(19,4) | |
| input_hash | char(64) | copied from the run |

### AccuracyMeasurement

| Field | Type | Rules |
|---|---|---|
| record_id | UUID | one measurement per record |
| status | enum `measured`, `unmeasurable` | |
| reason | text null | for example "an account was closed" |
| actual_total | NUMERIC(19,4) null | from the ledger on `due_on`, same accounts |
| error | NUMERIC(19,4) null | actual − projected |
| error_pct | NUMERIC(9,6) null | error ÷ actual (null when actual is zero) |
| within_range | bool null | |
| measured_at | timestamptz | |

Statistics (computed on read): typical error = median of `|error|` and of `|error_pct|` over
`measured` rows; share within range = count(within) ÷ count(measured). Shown from 8 `measured` rows
(FR-021).

---

## Relationships

```text
ForecastSetting 1─1 Tenant
AccountMinimum *─1 FinancialAccount (F02)
IncomeProposal 0..1─1 RecurringItem (F01)    IncomeStream 1─1 RecurringItem
Scenario 1─* ScenarioOverride               Scenario 1─* PlannedItem   (base PlannedItem: scenario_id null)
ForecastRun 1─* ProjectedItem / ProjectedBalance / SpendingEstimate
BalanceFlag *─1 FinancialAccount            BalanceFlag *─1 ForecastRun (opened, last seen)
ForecastRun(checkpoint) 1─1 AccuracyRecord 1─0..1 AccuracyMeasurement
OutlierDecision *─1 JournalEntry (F01)
```

## Engine records (in memory, not tables)

- **Snapshot**: as-of date, accounts (id, currency, starting balance, as-of date, fact status, minimum
  versions, shares), expected items by source, spending history, outlier decisions, planned items,
  overrides (scenarios only), exchange rates, parameters. Serialised canonically to the run's `snapshot`.
- **Result**: items, per-account and total balances (expected, low, high), flags with suggestions,
  spending estimates, monthly disposable income (both views), savings by month, year-end savings parts,
  six-month position, late-income sensitivity, assumptions list, warnings.

## Validation rules (summary)

- Planned item date within −1 to +12 months; amounts `> 0`; the account must be liquid and visible to
  the author.
- A minimum is non-negative and in the account's currency.
- A scenario override's `source_ref` must exist in the current snapshot when created; if the source later
  disappears, the override is shown as "no longer applies" and ignored.
- A forecast run never writes to any table outside this module, apart from creating the F01 recurring item
  when the owner confirms an income proposal, and F10 alert calls (R7, R15).
