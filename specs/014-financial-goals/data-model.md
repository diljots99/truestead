# Data Model: Financial Goals (F14)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

The conventions are the same as F01 ([../001-ledger-core/data-model.md](../001-ledger-core/data-model.md))
and F02 ([../002-account-management/data-model.md](../002-account-management/data-model.md)):

- UUID v7 ids; `tenant_id UUID NOT NULL` with an RLS policy on every table below.
- Money is `NUMERIC(19,4)` plus `currency CHAR(3)`; rates are `NUMERIC(9,6)` (annual, as a fraction:
  `0.100000` is 10%).
- `created_at` and `created_by` on every table.
- Tables marked **append-only** reject `UPDATE` and `DELETE` by trigger.
- Every change listed under "Audit" writes an audit record in the same transaction.
- References into other modules (accounts, holdings, people, ledger entries) are UUID columns with a
  database foreign key added in raw SQL in the migration, so the module never imports another module's
  models (Principle VII).

**No table in this feature stores a balance, progress figure, contribution, projection or free balance.**
Those are computed on read. The stored amounts are of three kinds, none of which is read as a current
balance:

- **The owner's own inputs**: target amount, planned monthly contribution, earmark amounts, rates.
- **Point-in-time evidence**: emergency-fund snapshots and the archived goal outcome.
- **Facts copied from a ledger entry at link time**: the amount of a spend link.

---

## Goal

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| name | text | 1–80 chars, unique among the tenant's non-archived goals of the same scope and owner |
| type | enum `emergency_fund`, `wedding`, `vacation`, `home_down_payment`, `vehicle`, `education`, `custom` | |
| scope | enum `household`, `personal` | |
| owner_person_id | UUID null | the member a personal goal belongs to; null for household goals |
| shared | bool | household goals only: true lets members see progress (FR-001a). Only the owner may set it. Default false |
| target_kind | enum `fixed`, `inflation_adjusted`, `emergency_computed` | emergency funds use `emergency_computed` |
| target_amount | NUMERIC(19,4) null | `fixed`: the target. `inflation_adjusted`: the amount in today's money. Null for `emergency_computed` unless an override is set (then stored in `goal_emergency_fund.override_target`). `> 0` |
| currency | char(3) | always `INR` in v1 (OQ-9) |
| inflation_rate | NUMERIC(9,6) null | `inflation_adjusted` only; `0 ≤ rate ≤ 1`. Null means no inflation assumed (US5 scenario 2) |
| inflation_base_date | date null | the date "today's money" refers to (the date the goal's target was set or edited); used with `target_date` |
| target_date | date null | optional for the emergency fund only (FR-001); a check constraint requires it when `type <> 'emergency_fund'` and when `target_kind = 'inflation_adjusted'` |
| priority | int | rank, 1 is highest; ties broken by `created_at` then `id` (OQ-10) |
| planned_monthly | NUMERIC(19,4) null | the owner's planned monthly contribution; `≥ 0` |
| status | enum `active`, `achieved`, `spent`, `abandoned` | see state transitions |
| achieved_on | date null | set when status becomes `achieved`; kept afterwards |
| closed_on | date null | set when status becomes `spent` or `abandoned` |
| notes | text null | |
| version | int | optimistic concurrency (`If-Match` on PATCH) |

Constraints: `scope = 'personal'` ⇔ `owner_person_id IS NOT NULL`; `shared` false for personal goals;
`target_kind = 'fixed'` or `'inflation_adjusted'` requires `target_amount`; `inflation_adjusted`
requires `target_date`; `type = 'emergency_fund'` ⇔ `target_kind = 'emergency_computed'`; a partial
unique index allows at most one active emergency fund per `(tenant_id, scope, owner_person_id)` (OQ-5).

**Audit**: create, edit (before and after), share change, reprioritise, status change, achievement.

### State transitions

```text
active ──(progress ≥ target; system)──────────▶ achieved ──(record spent)──▶ spent   (archived)
  │                                               │
  └────────────(owner closes)─────────────────────┴──(owner closes)──────▶ abandoned (archived)
active ──(record spent)──▶ spent   (allowed: spending before reaching the target)
```

`achieved`, `spent` and `abandoned` are never left except as shown. An achieved goal stays achieved when
the market later falls (spec edge case). There is no reopen in v1.

---

## GoalEmergencyFund

One row per emergency-fund goal (1:1 with `Goal`).

| Field | Type | Rules |
|---|---|---|
| goal_id | UUID PK | |
| months_multiple | smallint | 1–36, default from tenant settings (6) |
| override_target | NUMERIC(19,4) null | fixed target chosen by the owner (US2 scenario 5); the computed figure stays visible |

---

## GoalSource

A whole account or holding linked to a goal.

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| goal_id | UUID | |
| source_kind | enum `account`, `holding` | |
| source_id | UUID | the F02 financial account or F06 holding |
| linked_by | UUID | person who linked it |
| linked_on | date | the start of counting; the balance on this date is the starting point, not a contribution (R6) |
| ended_on | date null | set when unlinked, closed, sold, ineligible or the goal is archived |
| end_reason | enum null `unlinked`, `account_closed`, `holding_sold`, `goal_spent`, `goal_abandoned` | |
| ineligible_since | date null | emergency fund only: set when the source's tier leaves the eligible set (OQ-6); cleared if it returns |

Unique partial index: `(tenant_id, source_kind, source_id) WHERE ended_on IS NULL` (at most one active
full link, FR-002).

**Rules**:
- An account with an active `GoalSource` cannot have an active earmark and vice versa (OQ-2; application
  lock plus constraint trigger).
- For `scope = 'personal'`, the linker must be `owner_person_id` and must hold or bear a share of the
  source. For `household` goals the linker must hold or bear it.
- Emergency-fund goals accept only sources in the F07 tiers `available_now` or `accessible_with_notice`
  at link time (FR-008).
- A source is never deleted; ending it keeps the history.

**Audit**: link, unlink, automatic end (closed account, sold holding), eligibility change.

---

## Earmark

An amount of an account's balance reserved for a goal. Holds nothing but identity; the amount lives in
the change history.

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| goal_id | UUID | |
| account_id | UUID | F02 financial account |
| member_person_id | UUID | the member whose share of the account backs the earmark (OQ-7) |
| currency | char(3) | the account's currency |
| created_on | date | |
| ended_on | date null | set by release or goal archive |

Unique partial index: `(goal_id, account_id, member_person_id) WHERE ended_on IS NULL`.

### EarmarkChange — append-only

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| earmark_id | UUID | |
| effective_on | date | the date of the change (no back-dating) |
| amount_after | NUMERIC(19,4) | `≥ 0`; `0` ends the earmark |
| delta | NUMERIC(19,4) | `amount_after − previous amount_after` (first row: equals `amount_after`) |
| reason | enum `set`, `increase`, `decrease`, `released` | |
| note | text null | |

**Derived**: current earmark amount = `amount_after` of the latest change. Monthly earmark contribution =
sum of `delta` with `effective_on` in the month, excluding the creating row's own opening (the first
change counts as an increase, because an earmark is the owner stating money was set aside).

**Rules**: an earmark moves no money and posts no ledger entry (FR-003, FR-021); a test asserts it.

**Audit**: create, increase, decrease, release.

---

## GoalRateAssumption — append-only, per tenant

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| asset_type | enum `equity`, `hybrid`, `debt`, `gold_silver`, `retirement`, `crypto`, `cash_savings` | |
| annual_rate | NUMERIC(9,6) | `−0.5 ≤ rate ≤ 1` |
| effective_from | date | latest row with `effective_from ≤ as_of` applies |

Seeded per tenant: equity 0.100000, hybrid 0.085000, debt 0.070000, gold_silver 0.060000, retirement
0.000000, crypto 0.000000, cash_savings 0.000000. Changes add rows; rows are never edited.

**Audit**: every change.

## GoalRateOverride

Per-goal override of one asset type's rate.

| Field | Type | Rules |
|---|---|---|
| goal_id | UUID | |
| asset_type | enum as above | |
| annual_rate | NUMERIC(9,6) | same range |

Primary key `(goal_id, asset_type)`. Edits are audited with before and after.

## GoalSettings — one row per tenant

| Field | Type | Rules |
|---|---|---|
| default_emergency_months | smallint | default 6 |
| average_window_months | smallint | default 6 (OQ-16) |
| min_history_months | smallint | default 2 |
| horizon_months | int | default 600 |
| completion_status_margin_months | smallint | default 1 (OQ-3) |

---

## EmergencyFundSnapshot — append-only

Point-in-time evidence for FR-007; never read as a current figure.

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| goal_id | UUID | |
| month | date | first day of the month the snapshot closes |
| months_multiple | smallint | |
| essential_average | NUMERIC(19,4) | average monthly essential spending used |
| essential_basis | enum `essential_categories`, `all_expense_categories` | states the F12 fallback |
| emi_total | NUMERIC(19,4) | monthly EMIs including card EMIs |
| computed_target | NUMERIC(19,4) | `months_multiple × (essential_average + emi_total)` |
| cause | jsonb | `{essential_delta, emi_delta, multiple_delta}` against the previous snapshot; empty for the first |

Unique `(goal_id, month)`. Written idempotently by the month-start job (R9).

---

## GoalSpendLink

Links a posted ledger expense entry to a goal that was spent.

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| goal_id | UUID | |
| entry_id | UUID | F01 posted journal entry (expense); an entry may link to at most one goal (unique on `(tenant_id, entry_id)`) |
| amount | NUMERIC(19,4) | the amount counted as spent from that entry; `> 0`, at most the entry's expense total (copied at link time) |
| spent_on | date | |

Rows are created only by the `spent` operation and never edited.

---

## GoalOutcome — append-only

The archived summary (US4). One row per `spent` or `abandoned` goal.

| Field | Type | Rules |
|---|---|---|
| goal_id | UUID PK | |
| kind | enum `spent`, `abandoned` | |
| target_amount | NUMERIC(19,4) | the effective target at close (fixed, future or computed) |
| saved_amount | NUMERIC(19,4) | counted progress at close |
| spent_amount | NUMERIC(19,4) null | sum of spend links; null when abandoned |
| achieved_on | date null | |
| closed_on | date | |
| sources | jsonb | sources and earmarks the goal had at close, with names, last 4 digits and counted amounts |
| archived_at | timestamp | |

Point-in-time evidence: no current-balance query reads it. **Audit**: written in the same transaction as
the status change and the release of sources and earmarks.

---

## GoalSourcePrompt

Open question to the owner when a linked holding is sold or an account closes (spec edge cases).

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| goal_id | UUID | |
| ended_source_id | UUID | the `GoalSource` that ended |
| kind | enum `holding_sold`, `account_closed` | |
| created_on | date | |
| resolved_on | date null | |
| resolution | enum null `linked_account`, `earmarked`, `dismissed` | no money is moved or linked automatically |

---

## Derived figures (computed on read, never stored)

| Figure | Computed from |
|---|---|
| Counted amount per source | ports (R3) at the basis; earmark capped by the waterfall |
| Goal progress, percent | sum of counted amounts ÷ effective target; Unknown sources excluded and listed |
| Free (unearmarked) balance and over-earmark flag | account cover − Σ active earmark amounts (R3) |
| Effective target | fixed, `future_target` (R5), computed emergency target (R8) or override |
| Average contribution | last up to 6 completed months of flows (R6) |
| Projection (two runs), required monthly contribution, status | R5 |
| Monthly contributions and growth per goal | flows from ports plus earmark changes (R6) |
| Overview totals and gap | R10 |

## Ports consumed (not tables)

See research R2. Each is read-only; a missing adapter returns Unavailable, shown as Unknown.

## Domain events

- Consumed: `AccountClosed` (F02), `HoldingSold` (F06), `EntriesPosted` (F01 via the dispatcher).
- Published: `GoalAchieved`, `GoalClosed` (spent or abandoned), for F10 notifications and the F18 assistant (spec 021)
  reads. Handlers only enqueue Celery tasks; no rules in handlers.
