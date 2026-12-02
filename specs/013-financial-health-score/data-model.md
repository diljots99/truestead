# Data Model: Financial Health Score (F013)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions are the same as F01 ([../001-ledger-core/data-model.md](../001-ledger-core/data-model.md)):

- UUID v7 ids.
- `tenant_id UUID NOT NULL` with an RLS policy on every table.
- Money is `NUMERIC(19,4)` plus `currency CHAR(3)` (always `INR` for scoring).
- `created_at` and `created_by` on every table.
- Tables marked **append-only** reject `UPDATE` and `DELETE` by trigger.
- Every change listed under "Audit" writes an audit record in the same transaction.

References into other modules (people, accounts, goals, insurance policies) are UUID columns with
database foreign keys added in raw SQL in the migration (Principle VII).

**No table here stores a live balance.** Snapshot input rows are *point-in-time evidence* of what a
provider returned for an as-of date, used for reproducibility and explanation. No total, balance or
report reads them as current values (Principle I).

Scoring is defined once, in the pure domain layer. Ratios are `NUMERIC(14,6)` fractions (0.25 = 25%);
scores and weights are `NUMERIC(9,4)` and `NUMERIC(7,4)` percentages.

---

## Component keys

`savings`, `debt`, `liquidity`, `investments` (main, default weight 25 each);
`credit_utilisation`, `insurance_cover`, `credit_score`, `goal_progress` (optional, default weight 0).

Defaults (code constants, versioned `defaults_v1`), as `(threshold → score)` points:

| Component | Unit of threshold | Points |
|---|---|---|
| savings | ratio | 0→0, 0.10→50, 0.20→75, 0.30→100 |
| debt | ratio | 0.20→100, 0.30→75, 0.40→50, 0.60→0 |
| liquidity | months | 0→0, 1→20, 3→60, 6→100 |
| investments | ratio | 0→0, 0.10→30, 0.25→60, 0.50→100 |
| credit_utilisation | ratio | 0.10→100, 0.30→70, 0.50→40, 0.90→0 |
| insurance_cover | ratio | 0→0, 0.50→50, 1.00→100 |
| credit_score | points (300–900) | 600→0, 650→40, 700→60, 750→80, 800→100 |
| goal_progress | ratio | 0→0, 0.50→50, 1.00→100 |

Outside the first and last point the score clamps to that point's score.

---

## SettingsVersion (append-only)

One row per saved weights-and-bands configuration for a household.

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| tenant_id | UUID | |
| version_no | integer | 1, 2, 3 … per tenant; unique (`tenant_id`, `version_no`) |
| effective_from | timestamptz | when saved; versions are ordered by it |
| origin | text | `defaults` (lazy first version), `edited`, `reset_to_defaults` |
| note | text null | optional owner note |
| created_at, created_by | | |

**Rules**: the first version is created lazily from `defaults_v1`. The current version is the
highest `version_no`. Never updated or deleted. **Audit**: `health.settings.saved`,
`health.settings.reset` with before and after.

## ComponentSetting (append-only)

| Column | Type | Notes |
|---|---|---|
| id, tenant_id | UUID | |
| version_id | UUID | FK to SettingsVersion |
| component_key | text | one of the eight keys; unique (`version_id`, `component_key`) |
| weight_pct | NUMERIC(7,4) | 0–100 |

**Rules** (validated in the domain and by a deferred constraint trigger): all eight keys present per
version; `Σ weight_pct = 100.0000` per version; at least one main component with weight > 0.

## BandPoint (append-only)

| Column | Type | Notes |
|---|---|---|
| id, tenant_id | UUID | |
| version_id | UUID | |
| component_key | text | |
| position | smallint | 1-based order |
| threshold | NUMERIC(14,6) | metric value at this point |
| score | NUMERIC(9,4) | 0–100 |

**Rules**: unique (`version_id`, `component_key`, `position`); thresholds strictly increasing in
`position`; scores within 0–100; monotonic in the component's direction (higher-is-better for
savings, liquidity, investments, insurance cover, credit score and goal progress; lower-is-better for
debt and utilisation, where score is non-increasing as threshold rises); at least two points. Checked
in the domain; the database checks the range and uniqueness.

---

## Snapshot (append-only)

A computed score for one `(scope, basis, as_of, settings_version)`.

| Column | Type | Notes |
|---|---|---|
| id, tenant_id | UUID | |
| scope_kind | text | `household` or `member` |
| scope_person_id | UUID null | the member for `member` scope; null for household |
| basis | text | `responsibility` or `legal` |
| as_of | date | always a month-end; month-to-date scores are computed on read and never persisted |
| settings_version_id | UUID | version used |
| status | text | `complete` (known weight 100), `partial` (50 ≤ known < 100), `none` (< 50) |
| known_weight_pct | NUMERIC(7,4) | share of weight with known components |
| score | NUMERIC(9,4) null | unrounded; null when status `none` |
| score_display | smallint null | `ROUND_HALF_UP(score)` |
| facts_hash | char(64) | SHA-256 of ordered input rows and window months |
| computed_at | timestamptz | |

**Rules**: unique (`tenant_id`, `scope_kind`, `scope_person_id`, `basis`, `as_of`,
`settings_version_id`) with `scope_person_id` treated as a value for uniqueness (a partial unique
index each for household and member scope). A check constraint requires `as_of` to be a month-end
date. A recomputation with changed facts is returned fresh with `facts_changed` and is **never**
stored over, or beside, the original snapshot: the stored snapshot stays the record of what was shown
at the time, so the unique key above is never violated and no revision column is needed. (Re-recording
a changed month is not offered; plan Q14.)
Indexes: (`tenant_id`, `scope_kind`, `scope_person_id`, `basis`, `as_of`).

## ComponentResult (append-only)

| Column | Type | Notes |
|---|---|---|
| id, tenant_id | UUID | |
| snapshot_id | UUID | |
| component_key | text | unique per snapshot |
| status | text | `known`, `unknown`, `not_weighted` (weight 0) |
| unknown_reason | text null | reason code (research R5); required when `unknown` |
| unknown_message | text null | plain-language sentence |
| metric | NUMERIC(14,6) null | e.g. 0.25 savings rate; months for liquidity; null when unknown |
| metric_unit | text | `ratio`, `months`, `points`, `count` |
| component_score | NUMERIC(9,4) null | null when unknown; never 0 as a substitute |
| weight_pct | NUMERIC(7,4) | weight in the settings version |
| effective_weight_pct | NUMERIC(9,6) null | `weight ÷ known weight × 100`; null when unknown |
| contribution | NUMERIC(9,4) null | `component_score × effective_weight_pct ÷ 100` |
| is_stale | boolean | any contributing account unreconciled > 35 days |
| stale_accounts | UUID[] | account ids, named in the API from current account names |
| window_start | date null | first completed month used, where a window applies |
| window_end | date null | last completed month used |
| notes | text[] | caveats codes, e.g. `all_expenses_used`, `asset_types_not_covered`, `uncategorised_present`, `report_older_than_12_months` |

**Rules**: `status = unknown` ⇒ `component_score`, `metric`, `contribution` null and
`unknown_reason` set; `status = known` ⇒ `component_score` set (checked by constraint, supporting
SC-002).

## ComponentInput (append-only)

One row per input figure behind a component result (FR-006), with its source.

| Column | Type | Notes |
|---|---|---|
| id, tenant_id | UUID | |
| result_id | UUID | |
| input_key | text | e.g. `income_3m`, `emi_monthly`, `available_now`, `accessible_with_notice`, `essential_spend_avg`, `investments_value`, `total_assets` |
| label | text | plain-language label |
| value | NUMERIC(19,4) null | amount, count or points; null if unknown |
| value_unit | text | `inr`, `ratio`, `months`, `points`, `count` |
| fact_status | text | `Verified`, `Derived`, `Inferred`, `Unknown` |
| source_module | text | e.g. `dashboard`, `loans`, `cards` |
| source_ref | text null | drill-down reference (report key or entity id) the UI turns into a link |
| as_of | date null | date of the figure; or window end |
| held_by_other | boolean | includes items held in someone else's name |
| position | smallint | display order, also the facts-hash order |

## ChangeExplanation (no table)

Computed from two snapshots on read (research R6) and returned by the API; not stored, because it is
a pure function of two stored snapshots and the settings versions.

---

## Relationships

- SettingsVersion 1 → many ComponentSetting (8) and BandPoint.
- Snapshot → many ComponentResult (8) → many ComponentInput.
- Snapshot → one SettingsVersion. Different snapshots of one date and scope may use different
  versions (viewing history with current weights recomputes from stored inputs and is not stored).
- `essential category` marking is **not** in this module (plan Q2, decided: owned by `005`): read through
  `EssentialSpendPort` from categorisation.

## Derived definitions (domain, one place)

- `score = Σ(component_score × weight) ÷ known_weight` over known, weighted components.
- `known_weight = Σ weight` of known components; `status` per thresholds above (50% boundary:
  exactly 50 is shown, as "less than half" is the spec's rule).
- `contribution_i = component_score_i × weight_i ÷ known_weight`.
- Gap formulas: research R9.

## Audit

| Event | Written when |
|---|---|
| `health.settings.saved` | a new SettingsVersion is created by edit |
| `health.settings.reset` | reset to defaults |
| `health.score.viewed` | not audited (reads of derived guidance are not financial changes) |
