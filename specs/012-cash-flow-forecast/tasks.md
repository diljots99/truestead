---

description: "Task list for F11 Cash Flow Forecasting"
---

# Tasks: Cash Flow Forecasting

**Input**: Design documents from `specs/012-cash-flow-forecast/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory. The engine, flag and suggestion
code is written test-first, and the coverage gate is 100% line and branch. In every phase, write the
test tasks first and confirm they fail before you implement.

**Organization**: Tasks are grouped by user story (US1–US8 from spec.md), so each story can be built,
tested and demonstrated on its own once the foundation is in place.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US8).
- Task IDs are stable identifiers, not a strict execution order: the phase a task sits in decides when it runs.
- Field constraints are cited as `data-model.md Entity.field`. The data model is the source of truth
  for them.
- Every test, replay and performance run is started with an explicit timeout set from an estimate
  (constitution, Development Workflow); report the estimate and the actual time.

## Terminology

"Everyday spending" is the one name for the estimated typical spending. `variable_spend` is the `source_kind` of its projected items and `everyday` their commitment class (data-model.md ProjectedItem.source_kind, ProjectedItem.commitment_class).

## Path Conventions

The F01 web-application layout from plan.md:

- Backend module: `backend/pfm/forecast/{domain,application,infrastructure,api}/`
- Backend tests: `backend/tests/{unit,property,integration,contract,isolation,acceptance}/`
  (each with a `forecast/` folder where plan.md names one)
- Frontend: `frontend/src/app/forecast/`, `frontend/src/components/forecast/`, `frontend/tests/`
- Shared fixtures: `tests/fixtures/anonymised/f11/`

## Before you start: prerequisites from other features

F11 reads other modules through their `application` layers (research.md R1, "Interface requests").
Those functions are the agreed interface (owner decision 2 Dec 2026 on plan.md Q1 and Q2); the other
features' plans adopt them (T131–T132). Until a source feature is implemented, build against the port
fakes in T012 and the fixture; the real adapters (T037–T039, T085) are written when each source feature
exists.

| Source feature (spec dir) | What F11 needs | First F11 phase that needs it |
|---|---|---|
| F01 ledger (`001-ledger-core`) | Recurring series and expected entries, `create_recurring_item`, `entries_between`, `EntriesPosted` event (via F02) | Phase 2, US4 |
| F02 accounts (`002-account-management`) | Liquid accounts, balances with fact status, reconciled-through, cash counts, holding shares, deposit maturities, exchange rates | Phase 2, US1 |
| F04 categorisation (`005-categorisation-budgets`) | `spend_history`, `recurring_candidates` | US1, US4 |
| F19 cards (`006-credit-cards`) | `bills_due`, `unbilled_estimate`, `card_emi_schedule` | US1 |
| F05 loans (`007-loan-management`) | `emi_schedule`, `outstanding_projection` | US1, US5 |
| F10 obligations (`008-bills-obligations`) | `expected_obligations`, low-balance alert raise and clear | US1, US2 |
| F06 investments (`009-investment-portfolio`) | `sip_schedule`, `maturities` | US1 |
| F07 net worth (`010-net-worth-dashboard`) | `net_worth`, `savings_between` | US5 |
| Design system (`022-design-system`) | Component inventory, chart palette and table-view rules | Phase 2 (frontend), US1 |

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: the `forecast` module skeleton, boundary contracts, CI wiring and fixtures.

- [X] T001 Create the `pfm.forecast` package with `domain`, `application`, `infrastructure` (with `migrations/`, `adapters/`, `management/commands/`) and `api` sub-packages, an `AppConfig` in backend/pfm/forecast/infrastructure/apps.py, and register it in INSTALLED_APPS in backend/config/settings.py (plan.md "Source Code"; research.md R1)
- [X] T002 [P] Extend the import-linter contracts in .importlinter (research.md R1; plan.md Constitution Check VII):
  - add `pfm.forecast` to the layers containers and to the domain-pure sources;
  - forbid `pfm.forecast` from importing the `domain`, `infrastructure` or `api` layers of any other module, so it reaches them only through their `application` layer;
  - forbid every module except `pfm.networth`, `pfm.goals`, `pfm.health`, `pfm.emi_optimizer` and `pfm.assistant` from importing `pfm.forecast`, and allow those only `pfm.forecast.application.public`. These are the module names the plan assumes (F07, F08, F12, F13, F18); a later plan that names its module differently updates this contract.
- [X] T003 [P] Extend the CI OpenAPI diff in .github/workflows/ci.yml so the generated schema is compared with the F01, F02 and specs/012-cash-flow-forecast/contracts/openapi.yaml contracts together. Bundle the relative `$ref`s first.
- [X] T004 [P] Create tests/fixtures/anonymised/f11/README.md describing the fixtures F11 adds: 12 months of history for 3 liquid accounts (HDFC savings, SBI savings, cash), a monthly salary, a home-loan EMI, a personal-loan EMI, two cards, a SIP, utilities, an annual premium, two one-off outliers, a planted shortfall (an EMI due 10 days ahead with no inflow before it) and a late salary. Test values only, no real data (CLAUDE.md).
- [X] T005 [P] Add the Celery beat entries for the nightly run (02:00 IST), the Monday checkpoint and the nightly retention job in backend/config/celery.py (research.md R11, R12, R13)
- [X] T006 [P] Update the frontend client generation so `pnpm generate:api` builds from the bundled F01, F02 and F11 schema, in frontend/package.json, and regenerate frontend/src/lib/api/schema.d.ts

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: the engine's value objects and calendar, the snapshot ports and their fakes, the run store,
refresh machinery, the API skeleton and the frontend wiring. Every user story depends on this phase.

**⚠️ CRITICAL**: no user story work starts until this phase is complete.

### Tests first (must fail before implementation)

- [X] T007 [P] Unit tests for the calendar helpers in backend/tests/unit/forecast/test_calendar.py: `add_months` clamps to month end; Indian financial year start and end for any date; working-day arithmetic (Sundays and 2nd and 4th Saturdays are non-working; research.md R8; plan.md Q5); ±N-day window membership
- [X] T008 [P] Unit tests for the snapshot value objects in backend/tests/unit/forecast/test_model.py: canonical JSON is stable under key and item reordering; the SHA-256 hash changes when any input changes; money is serialised as decimal strings; floats are rejected (research.md R2)
- [X] T009 [P] Integration tests for the schema in backend/tests/integration/forecast/test_schema.py:
  - RLS on every forecast table;
  - the partial unique index allows one `current` run per tenant;
  - `accuracy_record` and `accuracy_measurement` reject UPDATE and DELETE;
  - no float or double-precision column exists in the forecast schema.
- [X] T010 [P] Integration tests for the run store in backend/tests/integration/forecast/test_run_store.py: a new run replaces `current` and marks the previous `superseded` in one transaction; a `failed` run never replaces `current`; two concurrent refreshes for one tenant are coalesced by the advisory lock (research.md R12)
- [X] T011 [P] Integration tests for refresh in backend/tests/integration/forecast/test_refresh.py: many `EntriesPosted` events within the debounce window cause one run; a failing run leaves the last good run and the API reports it stale with age and reason (Principle V; research.md R12)

### Implementation

- [X] T012 [P] Define the source ports as Protocols with DTOs, and in-memory fakes for tests, in backend/pfm/forecast/application/ports.py and backend/tests/support/forecast_fakes.py (research.md R1 interface table: accounts, ledger, categorisation, cards, loans, obligations, investments, net worth, alerts). The categorisation fake includes `recurring_candidates` (agreed interface, plan.md Q2), so US4 can be built and tested before F04 is implemented.
- [X] T013 [P] Implement the domain value objects `Snapshot`, `ExpectedItem`, `Parameters` and `Result`, with canonical serialisation and hashing, in backend/pfm/forecast/domain/model.py (research.md R2, R3). Money fields are `Decimal` only.
- [X] T014 [P] Implement the calendar helpers in backend/pfm/forecast/domain/calendar.py (T007)
- [X] T015 Write the forecast migrations with RLS on every table, in backend/pfm/forecast/infrastructure/migrations/0001_initial.py: ForecastSetting, AccountMinimum, ForecastRun, ProjectedItem, ProjectedBalance, SpendingEstimate, BalanceFlag, AccuracyRecord and AccuracyMeasurement (data-model.md; the other plan tables arrive with their stories).
  - ForecastSetting: data-model.md ForecastSetting.spend_history_months, ForecastSetting.outlier_multiple, ForecastSetting.salary_window_days, ForecastSetting.stale_days, ForecastSetting.late_income_sensitivity_days, ForecastSetting.alert_horizon_days, ForecastSetting.realert_shortfall_growth, ForecastSetting.disposable_income_view
  - ForecastRun: data-model.md ForecastRun.scope, ForecastRun.role, ForecastRun.trigger, ForecastRun.as_of_date, ForecastRun.engine_version, ForecastRun.input_hash, ForecastRun.snapshot, ForecastRun.assumptions, ForecastRun.headline, ForecastRun.failure_reason
  - ProjectedItem: data-model.md ProjectedItem.amount, ProjectedItem.low_amount, ProjectedItem.high_amount (`low_amount ≤ amount ≤ high_amount`, as data-model.md states), ProjectedItem.exactness, ProjectedItem.status, ProjectedItem.source_kind, ProjectedItem.commitment_class, ProjectedItem.expense_amount
  - ProjectedBalance: data-model.md ProjectedBalance.series, ProjectedBalance.granularity, ProjectedBalance.account_id, ProjectedBalance.expected, ProjectedBalance.low, ProjectedBalance.high, ProjectedBalance.lowest_in_period
  - BalanceFlag: data-model.md BalanceFlag.kind, BalanceFlag.state, BalanceFlag.shortfall, BalanceFlag.suggestion, BalanceFlag.cause_label, BalanceFlag.cause_amount (the unique index on open flags)
  - SpendingEstimate: data-model.md SpendingEstimate.funding, SpendingEstimate.months_used, SpendingEstimate.typical_monthly, SpendingEstimate.low_monthly, SpendingEstimate.high_monthly, SpendingEstimate.outlier_entry_ids, SpendingEstimate.included_outlier_entry_ids
  - AccuracyRecord and AccuracyMeasurement: data-model.md AccuracyRecord.due_on, AccuracyRecord.account_ids, AccuracyRecord.projected_low, AccuracyRecord.projected_high, AccuracyMeasurement.status, AccuracyMeasurement.reason (append-only triggers)
  - AccountMinimum: data-model.md AccountMinimum.minimum, AccountMinimum.effective_from
- [X] T016 Implement tenant-scoped repositories for runs, items, balances, flags and settings in backend/pfm/forecast/infrastructure/repositories.py
- [X] T017 Implement the settings service with defaults and audit on change in backend/pfm/forecast/application/settings.py, and `GET/PUT /forecast/settings` in backend/pfm/forecast/api/settings.py (contracts/openapi.yaml `/forecast/settings`; data-model.md ForecastSetting.spend_history_months, ForecastSetting.outlier_multiple, ForecastSetting.realert_shortfall_growth and the other ForecastSetting fields)
- [X] T018 Implement the snapshot builder in backend/pfm/forecast/application/snapshot.py: one call per port per run; unavailable source modules are recorded as "not yet tracked", never as zero (research.md R4)
- [X] T019 Implement the run service in backend/pfm/forecast/application/runs.py: compute, store, supersede, replay (`replay(run)` rebuilds the result from the stored snapshot and must equal the stored result), and the `failed` path (research.md R2, R12)
- [X] T020 Implement refresh in backend/pfm/forecast/infrastructure/tasks.py: handlers for `EntriesPosted` and the source change events (`LoanScheduleChanged`, `ObligationChanged`, `CardBillChanged`, `InvestmentScheduleChanged`, proposed in research.md R1; each source feature publishes its own) mark the tenant dirty; `refresh_forecast` runs 15 s after the first dirty mark using a tenant-scoped Redis debounce key and a PostgreSQL advisory lock; plus the nightly task (research.md R12)
- [X] T021 Implement the retention job in backend/pfm/forecast/infrastructure/tasks.py: delete superseded non-checkpoint runs after 7 days; drop checkpoint snapshots after 13 months while keeping the accuracy records (research.md R13)
- [X] T022 Create the forecast API router under `/api/v1/forecast`, the visibility filter that reduces series, items and flags to the accounts the caller may see (plan.md Q13), the provenance serializer (`label`, `run_id`, `as_of`, `computed_at`, `assumptions_url`, `status`), and `POST /forecast/runs` with `GET /forecast/runs/{runId}` (rate limit 6 per hour per household, coalescing) in backend/pfm/forecast/api/urls.py, backend/pfm/forecast/api/common.py, backend/pfm/forecast/api/runs.py and backend/config/urls.py (contracts/openapi.yaml `/forecast/runs*`; research.md R16)
- [X] T122 [P] Build the fixture data generator and files in backend/tests/support/f11_fixture.py (create `backend/tests/support/` with an `__init__.py`; create `backend/tests/acceptance/forecast/` with an `__init__.py`) and tests/fixtures/anonymised/f11/ as T004 describes: 12 months of history, planted shortfall, late salary, outliers, card bill. Acceptance, replay and adapter tests in every story use it.
- [X] T023 [P] Frontend: add the Forecast navigation entry with its sub-pages (Overview, Items, Disposable income, Scenarios, Accuracy, Assumptions, Settings) using design-system tokens and components (DESIGN_RULES.md) in frontend/src/components/layout/AppShell.tsx
- [X] T024 [P] Frontend: shared forecast pieces in frontend/src/components/forecast/: `ProjectionLabel` (Badge "Projection" plus dashed styling and an assumptions link, used on every forecast output; SC-006), `RangeText` ("₹1,92,000 to ₹2,31,000", built on the Money component with the "(estimate)" label), and `StaleRunAlert` (Alert for a failed refresh with the last good run's age). Each has Vitest tests for every state (default, loading, error, empty).

**Checkpoint**: the snapshot, run store and refresh machinery work end to end with fakes; the API skeleton,
visibility filter and settings endpoints are in place.

---

## Phase 3: User Story 1 - See my cash for the next 30, 60 and 90 days (Priority: P1) 🎯 MVP

**Goal**: day-by-day projected balances per liquid account and in total for 6 months (then month-end to
12 months), with every expected item listed with its source, headline balances and ranges at the
horizons, all labelled as projections.

**Independent Test**: with the fixture's seeded balances, a monthly salary, EMIs, card bills and three
months of spending history, the projected balance at each horizon equals starting balance + inflows −
outflows − everyday allowance, and each item lists its source (quickstart.md Scenario 1).

### Tests for User Story 1 (write first; they must fail)

- [X] T025 [P] [US1] Property tests for the engine in backend/tests/property/forecast/test_engine_properties.py (research.md R18):
  - **balance identity**: for every account and day, balance = start + Σ inflows − Σ outflows to that day (SC-001);
  - **determinism**: two runs on one snapshot are equal;
  - **ordering**: `low ≤ expected ≤ high` every day and the band width never decreases with time;
  - **no float** appears in any result.
- [X] T026 [P] [US1] Unit tests for the everyday-spending estimate in backend/tests/unit/forecast/test_spending.py (research.md R5): per-category median of monthly totals; low and high are min and max after outliers; the weekday profile sums to 1; the daily and per-account allocation sums to the monthly amount to the paisa; fewer than 6 months uses what exists (minimum 2); below 2 months gives no estimate and says so; liquid and card funding are kept apart
- [X] T027 [P] [US1] Unit tests for ranges in backend/tests/unit/forecast/test_ranges.py (research.md R6): exact items have no range; estimated items use their basis (variable bill from the last 3 occurrences, card bill estimate, income range); the band widens linearly with distance; yearly items beyond the last occurrence are estimated from it
- [X] T028 [P] [US1] Unit tests for engine item handling in backend/tests/unit/forecast/test_engine_items.py: items from every source kind land on their date and account; an item already fulfilled is not projected; an overdue obligation is projected tomorrow and marked overdue; an unknown amount is listed and excluded from totals, never zero; a loan or SIP past its end date disappears; card purchases do not reduce bank balances until the bill (edge cases; research.md R3, R4)
- [X] T029 [P] [US1] Unit tests for currency and basis in backend/tests/unit/forecast/test_currency_basis.py: a foreign-currency account is projected in its own currency; the INR total uses the held-constant rate; a missing rate excludes the account with a warning; `responsibility` and `legal` total series differ by shares and sum correctly (research.md R14)
- [X] T030 [P] [US1] Contract tests for the US1 endpoints in backend/tests/contract/test_forecast_us1_contract.py using schemathesis against specs/012-cash-flow-forecast/contracts/openapi.yaml: `/forecast`, `/forecast/balances`, `/forecast/items`, `/forecast/runs*` and `/forecast/settings`; every response schema carries `label: projection` and `assumptions_url` (SC-006)
- [X] T031 [P] [US1] Isolation tests for the US1 endpoints in backend/tests/isolation/test_forecast_us1_isolation.py: another household gets 404 or empty on every endpoint (SC-009); a restricted member sees only visible accounts and the response says it excludes hidden ones (plan.md Q13)
- [X] T032 [P] [US1] Integration tests for the real adapters in backend/tests/integration/forecast/test_adapters_us1.py, each skipped until its source feature exists: accounts balances with fact status; recurring expected entries; EMI, card-bill, obligation and SIP items map to `ExpectedItem` with the right `source_kind` and `commitment_class`

### Implementation for User Story 1

- [X] T033 [P] [US1] Implement the everyday-spending estimate in backend/pfm/forecast/domain/spending.py: median, low and high per category and funding; weekday profile; account shares; allocation through `pfm.common.allocation`; the median of an even number of months is rounded `ROUND_HALF_UP` at currency scale, the documented boundary in research.md R5 (research.md R5; data-model.md SpendingEstimate.typical_monthly, SpendingEstimate.low_monthly, SpendingEstimate.high_monthly, SpendingEstimate.funding, SpendingEstimate.months_used)
- [X] T034 [P] [US1] Implement ranges in backend/pfm/forecast/domain/ranges.py: item low and high from their basis; running-sum band; linear widening (research.md R6)
- [X] T035 [US1] Implement the engine in backend/pfm/forecast/domain/engine.py: `build_forecast(snapshot, parameters)`; total ordering of items; daily balances per account to 6 months and month-end rows for months 7–12 with the lowest balance in the period; household totals on the responsibility and legal bases; foreign-currency handling; the headline horizons (30, 60, 90 days, 6 and 12 months); the assumptions list (data-model.md ForecastRun.assumptions entry shape); warnings for unknown amounts, missing rates, no history and not-tracked sources. No Django imports.
- [X] T036 [US1] Persist engine results in backend/pfm/forecast/application/runs.py and backend/pfm/forecast/infrastructure/repositories.py: ProjectedItem rows (variable spend is one row per account per day), ProjectedBalance rows for the account, responsibility-total and legal-total series, SpendingEstimate rows, and the run `headline` jsonb (data-model.md ProjectedItem.expense_amount, ProjectedBalance.granularity, ProjectedBalance.series, SpendingEstimate.typical_monthly)
- [X] T037 [P] [US1] Write the accounts adapter in backend/pfm/forecast/infrastructure/adapters/accounts.py: liquid accounts, balances with fact status and as-of date, holding shares, deposit maturities, exchange rates (via `pfm.accounts.application` only)
- [ ] T038 [P] [US1] Write the ledger and categorisation adapters in backend/pfm/forecast/infrastructure/adapters/ledger.py and backend/pfm/forecast/infrastructure/adapters/categorisation.py: recurring series with expected entries and fulfilment, and `spend_history` split by liquid and card funding
- [ ] T039 [P] [US1] Write the cards, loans, obligations and investments adapters in backend/pfm/forecast/infrastructure/adapters/cards.py, loans.py, obligations.py and investments.py: billed and estimated card bills, EMI schedules with principal and interest parts, obligations with recent amounts, SIPs and maturities; each maps to `ExpectedItem` with commitment class and `expense_amount` (research.md R3)
- [X] T040 [US1] Implement `GET /forecast` (headline horizons with ranges, starting total with fact status and as-of date, open flags, warnings, `excludes_hidden_accounts`; `basis` parameter), `GET /forecast/balances` (cursor pages; account or household total; daily then month-end) and `GET /forecast/items` (filters by date, account, source kind, exactness) in backend/pfm/forecast/api/overview.py, backend/pfm/forecast/api/series.py and their serializers (contracts/openapi.yaml `/forecast`, `/forecast/balances`, `/forecast/items`; FR-005, FR-013); for months 7–12 return the lowest projected balance in each month so the UI can show "may go below zero" with no alert (plan.md Q6)
- [X] T041 [US1] Implement the public application functions `balance_projection(as_of, horizon)` and `flags(viewer)` in backend/pfm/forecast/application/public.py, returning DTOs with assumptions and range, for F07, F08, F12 and F13 (research.md R16)
- [X] T042 [P] [US1] Frontend: `ProjectionChart` in frontend/src/components/forecast/ProjectionChart.tsx and its test. Dashed expected line, shaded low-to-high band, zero and minimum lines, flag markers, total plus up to 4 selected accounts, no dual axis, validated palette order, direct labels and a **table view** toggle. Written reason and every state per research.md R17 (default, hover, focus-visible with keyboard-reachable points and Tooltip, active selecting a date, disabled n/a, loading Skeleton with `aria-busy`, error with Retry, empty Empty State). Tokens only (Principle XII).
- [X] T043 [P] [US1] Frontend: `HorizonCards` in frontend/src/components/forecast/HorizonCards.tsx: cards for 30, 60, 90 days, 6 months and 12 months, each with the Money "(estimate)" label and `RangeText`; Vitest tests for every state
- [X] T044 [US1] Frontend: the overview page frontend/src/app/forecast/page.tsx (header "Projection" Badge, freshness line, stale-account Alert, `HorizonCards`, `ProjectionChart`, link to assumptions, `StaleRunAlert`) a "may go below zero" note on month-end points whose lowest balance is under zero (no alert; plan.md Q6), and the items page frontend/src/app/forecast/items/page.tsx (Table: date, item, account, amount or range, source, Exact or Estimated Badge; filters). Page template per design-system/patterns.md; copy follows docs/brand/brand-guidelines.md.
- [ ] T121 [US1] Extend `seed_dev_household` with `--with-forecast-history` in backend/pfm/identity/infrastructure/management/commands/seed_dev_household.py using the T122 fixtures, and start a first forecast run after seeding (quickstart.md Setup)
- [ ] T045 [US1] Playwright e2e in frontend/tests/e2e/forecast-overview.spec.ts: open `/forecast` on the fixture; horizons, labels and ranges present; chart table view reachable by keyboard; axe with zero violations in light and dark mode

**Checkpoint**: the 30/60/90-day outlook works on its own with the fixture. This is the MVP.

---

## Phase 4: User Story 2 - Be warned before an account goes negative (Priority: P1)

**Goal**: flag each date an account would go below zero or below its owner-set minimum, with cause,
shortfall, surplus accounts, a guidance-only fix and an F10 alert that clears automatically.

**Independent Test**: an account with ₹28,000 and an EMI of ₹32,500 due in 10 days with no inflow before
it is flagged for ₹4,500, and the flag clears when a covering transfer is recorded (quickstart.md
Scenario 2).

### Tests for User Story 2 (write first; they must fail)

- [X] T046 [P] [US2] Property tests for flags and suggestions in backend/tests/property/forecast/test_flag_properties.py (research.md R18):
  - **completeness**: every day below threshold outside a salary window is covered by a flag, and no flag exists without a breach;
  - **fix validity**: applying every suggested transfer to the snapshot clears the breach it targeted and creates none in the donor;
  - suggestions applied in date order never rely on the same headroom twice.
- [X] T047 [P] [US2] Unit tests for breach runs in backend/tests/unit/forecast/test_flags.py: kind (`negative` or `below_minimum`); threshold is the higher of zero and the effective-dated minimum; cause is the outflow that crosses the threshold; shortfall; surplus accounts on the first breach date; the salary-window rule suppresses a run only when every day lies within ±3 days of an expected salary credit into that account (FR-012); total positive but one account negative still flags (spec US2 scenario 6)
- [X] T048 [P] [US2] Unit tests for suggestions in backend/tests/unit/forecast/test_suggestions.py: smallest covering amount; latest date is the breach date minus one working day and not before tomorrow; the donor must stay at or above its own threshold on its **low line** for the rest of the horizon; "no single account can cover this" with the largest headroom; text is labelled guidance (research.md R8)
- [X] T049 [P] [US2] Integration tests for the flag lifecycle in backend/tests/integration/forecast/test_flag_lifecycle.py: a flag keeps its identity across runs; the alert is raised once when the first breach is within 30 days; it re-alerts only if the shortfall grows by more than ₹1,000 or the date moves earlier; a recorded covering transfer clears the flag and the alert within one refresh (spec US2 scenario 5)
- [X] T050 [P] [US2] Contract and isolation tests in backend/tests/contract/test_forecast_us2_contract.py and backend/tests/isolation/test_forecast_us2_isolation.py: `/forecast/flags`, `/forecast/flags/{flagId}`, `/forecast/account-minimums*`; a member cannot see flags on accounts they cannot see
- [X] T051 [P] [US2] A contract test in backend/tests/contract/test_forecast_no_money_movement.py asserting that no path under `/forecast` posts to the ledger or moves money and that the only writes are those listed in the contract description (FR-023; plan.md Constitution Check VI)
- [X] T052 [P] [US2] Acceptance replay in backend/tests/acceptance/forecast/test_planted_shortfalls.py: on the fixture's planted shortfalls, including the 03-Oct-2026-style EMI bounce, 100% of account-level negatives are flagged at least 7 days ahead (SC-002)

### Implementation for User Story 2

- [X] T053 [P] [US2] Implement breach runs, cause, shortfall, surplus accounts and the salary-window rule in backend/pfm/forecast/domain/flags.py (research.md R8; FR-010, FR-012)
- [X] T054 [P] [US2] Implement the suggestion algorithm in backend/pfm/forecast/domain/suggestions.py (research.md R8; FR-010a)
- [X] T055 [US2] Integrate flags and suggestions into the engine result in backend/pfm/forecast/domain/engine.py (extends T035)
- [X] T056 [US2] Implement the minimum-balance versions in backend/pfm/forecast/application/planning.py and `GET /forecast/account-minimums`, `PUT /forecast/account-minimums/{accountId}` in backend/pfm/forecast/api/minimums.py (data-model.md AccountMinimum.minimum, AccountMinimum.effective_from, AccountMinimum.account_id; audited; the minimum must be non-negative and in the account's currency)
- [X] T057 [US2] Implement the flag lifecycle in backend/pfm/forecast/application/flags.py: open, update, clear by (account, kind, first breach date); persist BalanceFlag (data-model.md BalanceFlag.first_breach_date, BalanceFlag.last_breach_date, BalanceFlag.lowest_balance, BalanceFlag.threshold, BalanceFlag.cause_source_ref, BalanceFlag.surplus_accounts, BalanceFlag.alert_ref, BalanceFlag.alerted_shortfall)
- [ ] T058 [US2] Write the alerts adapter in backend/pfm/forecast/infrastructure/adapters/alerts.py calling F10's `raise_low_balance_alert` and `clear_low_balance_alert` with structured data only (account id, first breach date, kind, link; no message text, no account numbers); store the returned reference on the flag (research.md R15)
- [X] T059 [US2] Implement `GET /forecast/flags` (state filter, cursor) and `GET /forecast/flags/{flagId}` in backend/pfm/forecast/api/flags.py (contracts/openapi.yaml `/forecast/flags*`)
- [X] T060 [P] [US2] Frontend: `FlagCard` in frontend/src/components/forecast/FlagCard.tsx (warning icon plus "Below zero" or "Below minimum", cause, shortfall, surplus accounts, the guidance text labelled "Guidance", no action button that moves money); Vitest tests for every state
- [X] T061 [US2] Frontend: flags list in the overview and frontend/src/app/forecast/flags/page.tsx, and the minimum-balance editor in frontend/src/app/forecast/settings/page.tsx (Form layout and Input money variant; validation on blur, not while typing)
- [ ] T062 [US2] Playwright e2e in frontend/tests/e2e/forecast-flags.spec.ts: the planted flag appears with guidance; a recorded transfer clears it; axe clean in both themes

**Checkpoint**: US1 and US2 work independently; the headline warning feature is complete.

---

## Phase 5: User Story 3 - Know my monthly disposable income (Priority: P1)

**Goal**: for each coming month, expected income, committed outflows (each opening its source) and the
remainder, with annual items in both views and SIPs listed separately.

**Independent Test**: with salary ₹1,80,000 and committed outflows of ₹65,500, disposable income is
₹1,14,500 and each committed item opens its source (quickstart.md Scenario 4, steps 1–3).

### Tests for User Story 3 (write first; they must fail)

- [X] T063 [P] [US3] Unit tests for disposable income in backend/tests/unit/forecast/test_savings_disposable.py (research.md R9): income minus committed; the spec's worked example (₹1,80,000 − ₹65,500 = ₹1,14,500); an annual premium appears in its actual month and as a monthly equivalent in every month; SIPs are separate and not subtracted; the month after a loan's last EMI excludes it
- [X] T064 [P] [US3] Contract and isolation tests in backend/tests/contract/test_forecast_us3_contract.py and backend/tests/isolation/test_forecast_us3_isolation.py for `/forecast/disposable-income`
- [X] T065 [P] [US3] Acceptance test in backend/tests/acceptance/forecast/test_disposable_income.py: figures match hand-computed values from the fixture's stated inputs (SC-004)

### Implementation for User Story 3

- [X] T066 [US3] Implement monthly disposable income in backend/pfm/forecast/domain/savings.py (extends the module started in T035): committed class totals, both annual views, planned investing list
- [X] T067 [US3] Implement `GET /forecast/disposable-income` (`from_month`, `months`, `view`, `basis`; default view from the settings) in backend/pfm/forecast/api/disposable.py (contracts/openapi.yaml `/forecast/disposable-income`; FR-014)
- [X] T068 [P] [US3] Frontend: `DisposableIncomeTable` in frontend/src/components/forecast/DisposableIncomeTable.tsx with the "actual month" or "monthly equivalent" Radio, each committed item linking to its source; page frontend/src/app/forecast/disposable-income/page.tsx; Vitest tests for every state
- [ ] T069 [US3] Playwright e2e in frontend/tests/e2e/forecast-disposable.spec.ts: view switch moves the annual premium; axe clean in both themes

**Checkpoint**: US1–US3 work independently.

---

## Phase 6: User Story 4 - Expected income: salary and rent (Priority: P1)

**Goal**: salary is proposed from history and confirmed by the owner, rent is owner-entered, late income
is shown as late with its 7-day effect, and irregular income is never assumed.

**Independent Test**: from six monthly salary credits the forecast proposes the typical amount on the
typical day; delaying one credit shows "expected, not yet received" (quickstart.md Scenario 3).

### Tests for User Story 4 (write first; they must fail)

- [X] T070 [P] [US4] Unit tests for lateness and sensitivity in backend/tests/unit/forecast/test_income.py: an unfulfilled expected income past its date is `late`, projected tomorrow; the 7-day sensitivity moves it to expected date + 7 days (or today + 7 if that date has passed) and reports the balance differences and new flags; irregular income is never assumed (FR-002, FR-017; research.md R7)
- [X] T071 [P] [US4] Integration tests for proposals in backend/tests/integration/forecast/test_income_proposals.py: a candidate with at least 3 credits becomes a proposal with the latest amount, typical day and observed range; confirm creates the F01 recurring item and the income stream atomically and is idempotent; dismiss prevents re-proposal until the pattern changes
- [X] T072 [P] [US4] Contract and isolation tests in backend/tests/contract/test_forecast_us4_contract.py and backend/tests/isolation/test_forecast_us4_isolation.py for `/forecast/income-status`, `/forecast/income-proposals*` and `/forecast/planned-items*`
- [X] T073 [P] [US4] Integration tests for planned items in backend/tests/integration/forecast/test_planned_items.py: an owner-entered rent item appears in the base labelled owner-entered; limits (200 active) and date window (−1 to +12 months) are enforced; changes are audited

### Implementation for User Story 4

- [X] T074 [US4] Add the tables in backend/pfm/forecast/infrastructure/migrations/0002_income_planned.py with RLS: IncomeProposal, IncomeStream, PlannedItem.
  - IncomeProposal: data-model.md IncomeProposal.kind, IncomeProposal.account_id, IncomeProposal.proposed_amount, IncomeProposal.range_low, IncomeProposal.range_high, IncomeProposal.day_of_month, IncomeProposal.sample_entry_ids, IncomeProposal.state, IncomeProposal.recurring_item_id
  - IncomeStream: data-model.md IncomeStream.recurring_item_id, IncomeStream.role, IncomeStream.window_days, IncomeStream.state
  - PlannedItem: data-model.md PlannedItem.name, PlannedItem.direction, PlannedItem.account_id, PlannedItem.amount, PlannedItem.currency, PlannedItem.low_amount, PlannedItem.high_amount, PlannedItem.source_kind, PlannedItem.commitment_class, PlannedItem.expense_amount, PlannedItem.recurrence, PlannedItem.first_date, PlannedItem.end_date, PlannedItem.state, PlannedItem.scenario_id
- [X] T075 [P] [US4] Implement lateness and the 7-day sensitivity in backend/pfm/forecast/domain/income.py (research.md R7), computed on read from the stored snapshot
- [X] T076 [US4] Implement proposals in backend/pfm/forecast/application/planning.py: read F04 `recurring_candidates(kind="income")` (plan.md Q2), create proposals, confirm (creating the F01 recurring item through the ledger's application interface and the IncomeStream in one transaction), dismiss; audited
- [X] T077 [US4] Implement planned-item CRUD in backend/pfm/forecast/application/planning.py (base items only here; scenario items arrive in US7) and feed confirmed streams, F01 recurring income, deposit maturities and planned items into the snapshot in backend/pfm/forecast/application/snapshot.py (FR-002, FR-019)
- [X] T078 [US4] Implement `GET /forecast/income-status`, `GET /forecast/income-proposals`, `POST /forecast/income-proposals/{proposalId}/confirm` and `/dismiss` (Idempotency-Key) in backend/pfm/forecast/api/income.py, and `GET/POST /forecast/planned-items`, `PATCH /forecast/planned-items/{itemId}` in backend/pfm/forecast/api/planned.py (contracts/openapi.yaml; every creating POST requires and honours an Idempotency-Key)
- [X] T079 [US4] Frontend: `IncomeProposalCard` and `LateIncomeNotice` in frontend/src/components/forecast/ (confirm and dismiss; "expected, not yet received" with the 7-day effect); the planned-items form (rent, expected expense) in frontend/src/app/forecast/settings/page.tsx; Vitest tests for every state
- [ ] T080 [US4] Playwright e2e in frontend/tests/e2e/forecast-income.spec.ts: confirm a proposal; a late salary shows its effect; add owner-entered rent; axe clean in both themes

**Checkpoint**: US1–US4 work independently; expected income is complete.

---

## Phase 7: User Story 5 - Six-month position and year-end savings (Priority: P2)

**Goal**: projected net worth, liquid money and loan outstanding six months ahead (for F07), and expected
savings to 31 March with the actual and projected parts separate.

**Independent Test**: six-month net worth equals current net worth plus projected savings (investments
held constant, loan outstanding per F05); year-end savings equals actual to date plus projected
(quickstart.md Scenario 4, step 4).

### Tests for User Story 5 (write first; they must fail)

- [X] T081 [P] [US5] Unit tests for savings in backend/tests/unit/forecast/test_savings.py (research.md R9): accrual savings counts card spending when made and excludes loan principal, SIPs, transfers and card-bill settlements; year-end savings with ₹4,20,000.00 actual and ₹2,10,000.00 projected gives ₹6,30,000.00 with both parts separate; the range is the cumulative low and high; the spec's six-month identity holds
- [X] T082 [P] [US5] Unit tests for the Indian financial-year boundary in backend/tests/unit/forecast/test_year_end.py: on 31 March the remaining period is empty; on 1 April the new year starts; the actual part comes from the F07 port
- [X] T083 [P] [US5] Contract and isolation tests in backend/tests/contract/test_forecast_us5_contract.py and backend/tests/isolation/test_forecast_us5_isolation.py for `/forecast/year-end-savings` and `/forecast/six-month-position`; a public-interface test in backend/tests/integration/forecast/test_public_interface.py that `six_month_position()` and `year_end_savings()` carry assumptions and range
- [X] T084 [P] [US5] Acceptance test in backend/tests/acceptance/forecast/test_position_and_savings.py: six-month position, year-end savings and disposable income match hand-computed values from stated inputs (SC-004)

### Implementation for User Story 5

- [X] T085 [US5] Implement accrual savings, year-end savings and the six-month position in backend/pfm/forecast/domain/savings.py (extends T066) and the net-worth and savings read in backend/pfm/forecast/infrastructure/adapters/networth.py (F07 `net_worth`, `savings_between`; F05 `outstanding_projection`)
- [X] T086 [US5] Add `six_month_position(basis)` and `year_end_savings(basis)` to backend/pfm/forecast/application/public.py (FR-016; research.md R16)
- [X] T087 [US5] Implement `GET /forecast/year-end-savings` and `GET /forecast/six-month-position` in backend/pfm/forecast/api/outputs.py (contracts/openapi.yaml; FR-015, FR-016)
- [X] T088 [US5] Frontend: `PositionCard` in frontend/src/components/forecast/PositionCard.tsx (projected net worth, liquid money, loan outstanding, each labelled "Estimate" with range and assumptions) and `YearEndSavingsCard` (actual and projected parts separate); add both to frontend/src/app/forecast/page.tsx; Vitest tests for every state
- [ ] T089 [US5] Playwright e2e in frontend/tests/e2e/forecast-position.spec.ts: values match the fixture; axe clean in both themes

**Checkpoint**: F07 can consume the six-month position through the public interface.

---

## Phase 8: User Story 6 - Ranges and assumptions I can read (Priority: P2)

**Goal**: every forecast lists its assumptions in plain language, is reproducible, warns about stale
starting balances, and lists outliers that the owner can include.

**Independent Test**: open the assumptions, confirm each input matches its source, and recompute to get
identical figures (quickstart.md Scenario 1 step 5, Scenario 6).

### Tests for User Story 6 (write first; they must fail)

- [X] T090 [P] [US6] Unit tests for outliers and stale balances in backend/tests/unit/forecast/test_outliers_stale.py: a transaction above 3 times the category's median monthly total is removed and listed; an included outlier is counted again and changes the hash; an account with no reconciled statement covering the last 35 days (or, for cash, no count in 35 days) is named in a warning (FR-009; plan.md Q3, Q7)
- [X] T091 [P] [US6] Integration tests in backend/tests/integration/forecast/test_replay.py: `replay(run)` equals the stored result for fixture runs, and recomputing from the listed inputs gives an identical `input_hash` and figures (FR-007; research.md R2)
- [X] T092 [P] [US6] Contract and isolation tests in backend/tests/contract/test_forecast_us6_contract.py and backend/tests/isolation/test_forecast_us6_isolation.py for `/forecast/assumptions`, `/forecast/spending-estimates` and `/forecast/outliers/{entryId}/decision`

### Implementation for User Story 6

- [X] T093 [US6] Add the tables in backend/pfm/forecast/infrastructure/migrations/0003_spending.py with RLS: SpendingEstimate and OutlierDecision (data-model.md SpendingEstimate.outlier_entry_ids, SpendingEstimate.included_outlier_entry_ids, OutlierDecision.entry_id, OutlierDecision.include)
- [X] T094 [US6] Implement outlier detection and owner decisions in backend/pfm/forecast/domain/spending.py and backend/pfm/forecast/application/planning.py (extends T033; decisions audited; a change triggers a refresh)
- [X] T095 [US6] Implement stale-balance warnings in backend/pfm/forecast/domain/engine.py and the accounts adapter (extends T035 and T037): reconciled-through per account, cash count for cash and wallets, accounts named in the warning
- [X] T096 [US6] Implement the plain-language assumptions list in backend/pfm/forecast/application/runs.py: starting balances and dates, each income and obligation with its source, spending method and period, items held constant, items excluded or not tracked
- [X] T097 [US6] Implement `GET /forecast/assumptions`, `GET /forecast/spending-estimates` and `PUT /forecast/outliers/{entryId}/decision` in backend/pfm/forecast/api/assumptions.py and backend/pfm/forecast/api/spending.py (contracts/openapi.yaml)
- [X] T098 [P] [US6] Frontend: `AssumptionsList` in frontend/src/components/forecast/AssumptionsList.tsx, the assumptions page frontend/src/app/forecast/assumptions/page.tsx, and the spending and outlier page frontend/src/app/forecast/spending/page.tsx (include or exclude an outlier); Vitest tests for every state
- [ ] T099 [US6] Playwright e2e in frontend/tests/e2e/forecast-assumptions.spec.ts: assumptions match inputs; include an outlier and see the estimate change; stale-account warning shown; axe clean in both themes

**Checkpoint**: US1–US6 work independently; the forecast is explainable and reproducible.

---

## Phase 9: User Story 7 - What-if scenarios (Priority: P2)

**Goal**: named scenarios add or change items on a copy of the base, are compared with the base by date
and horizon with new flags, and never change the base.

**Independent Test**: a scenario with a one-off outflow and a paused SIP shows the differences on each
affected date and horizon, and the base is unchanged (quickstart.md Scenario 5).

### Tests for User Story 7 (write first; they must fail)

- [X] T100 [P] [US7] Property test in backend/tests/property/forecast/test_scenario_isolation.py: building any scenario leaves the base snapshot and its result unchanged (SC-007; research.md R18)
- [X] T101 [P] [US7] Unit tests for overlays in backend/tests/unit/forecast/test_scenarios.py: add one-off and recurring items; pause a source for a date range (only that scenario loses the instalments); change amount; shift date; change income; an override whose source no longer exists is ignored and reported as not applying (research.md R10)
- [X] T102 [P] [US7] Integration tests for scenarios in backend/tests/integration/forecast/test_scenario_api.py: limits (20 active scenarios, 50 changes), saved scenarios are recomputed on current data when reopened, a planned base item appears in the base while a scenario item does not
- [X] T103 [P] [US7] Contract and isolation tests in backend/tests/contract/test_forecast_us7_contract.py and backend/tests/isolation/test_forecast_us7_isolation.py for `/forecast/scenarios*`

### Implementation for User Story 7

- [X] T104 [US7] Add the tables in backend/pfm/forecast/infrastructure/migrations/0004_scenarios.py with RLS: Scenario and ScenarioOverride (data-model.md Scenario.name, Scenario.note, Scenario.state, ScenarioOverride.kind, ScenarioOverride.source_ref, ScenarioOverride.from_date, ScenarioOverride.to_date, ScenarioOverride.new_amount, ScenarioOverride.shift_days)
- [X] T105 [US7] Implement overlay application in backend/pfm/forecast/domain/scenarios.py: build a new snapshot from the base copy plus changes; never mutate the base (research.md R10)
- [X] T106 [US7] Implement scenario CRUD and comparison in backend/pfm/forecast/application/scenarios.py: computed on read from the current base snapshot; differences by day and by horizon; new and cleared flags; scenario planned items reuse `PlannedItem` with `scenario_id`
- [X] T107 [US7] Implement the scenario endpoints in backend/pfm/forecast/api/scenarios.py: `GET/POST /forecast/scenarios`, `GET/PATCH /forecast/scenarios/{scenarioId}`, `POST /forecast/scenarios/{scenarioId}/planned-items`, `POST .../overrides`, `DELETE .../overrides/{overrideId}`, `GET .../comparison` (contracts/openapi.yaml; FR-018; every creating POST requires and honours an Idempotency-Key)
- [X] T108 [P] [US7] Frontend: `ScenarioCompare` in frontend/src/components/forecast/ScenarioCompare.tsx (delta Table by horizon and date, new flags, a "Scenario, not a plan of record" label), the scenario list and editor pages frontend/src/app/forecast/scenarios/page.tsx and frontend/src/app/forecast/scenarios/[id]/page.tsx; Vitest tests for every state
- [ ] T109 [US7] Playwright e2e in frontend/tests/e2e/forecast-scenarios.spec.ts: create, compare, reload and see the base unchanged; axe clean in both themes

**Checkpoint**: US1–US7 work independently.

---

## Phase 10: User Story 8 - How accurate has the forecast been? (Priority: P3)

**Goal**: weekly checkpoints of the 30-day projection are measured against the actual balance, and the
owner sees typical error and the share within range once at least 8 comparisons exist.

**Independent Test**: replay three months of history with a forecast each week and confirm the accuracy
figures equal the computed differences (quickstart.md Scenario 7).

### Tests for User Story 8 (write first; they must fail)

- [X] T110 [P] [US8] Unit tests for accuracy statistics in backend/tests/unit/forecast/test_accuracy.py (research.md R11): error and percent error; within-range flag; median absolute error; share within range; below 8 measured records the summary says "not enough history yet"; `unmeasurable` records are excluded with their reason; zero actual gives a null percentage
- [X] T111 [P] [US8] Integration tests in backend/tests/integration/forecast/test_checkpoints.py: the Monday task stores a checkpoint run and an accuracy record due in 30 days; the due-date task writes a measurement from the ledger for the same accounts; a closed account makes the record `unmeasurable`; records are append-only
- [X] T112 [P] [US8] Unit tests for miss causes in backend/tests/unit/forecast/test_miss_causes.py: a large miss (actual outside the range) lists unplanned large outflows, expected items that did not occur and late income, from the actual entries
- [X] T113 [P] [US8] Contract and isolation tests in backend/tests/contract/test_forecast_us8_contract.py and backend/tests/isolation/test_forecast_us8_isolation.py for `/forecast/accuracy` and `/forecast/accuracy/records`
- [X] T114 [P] [US8] Acceptance replay in backend/tests/acceptance/forecast/test_backtest_replay.py: weekly checkpoints over 6 months of fixture history give at least 75% of actuals within range (SC-003) and accuracy equal to the hand-computed differences

### Implementation for User Story 8

- [X] T115 [P] [US8] Implement accuracy statistics and miss causes in backend/pfm/forecast/domain/accuracy.py
- [X] T116 [US8] Implement checkpoints and measurement in backend/pfm/forecast/application/accuracy.py and the Monday and daily measurement tasks in backend/pfm/forecast/infrastructure/tasks.py (data-model.md AccuracyRecord.made_on, AccuracyRecord.due_on, AccuracyRecord.projected_total, AccuracyMeasurement.actual_total, AccuracyMeasurement.error, AccuracyMeasurement.error_pct, AccuracyMeasurement.within_range)
- [X] T117 [US8] Implement `GET /forecast/accuracy` and `GET /forecast/accuracy/records` in backend/pfm/forecast/api/accuracy.py (contracts/openapi.yaml; FR-021)
- [X] T118 [US8] Add the management command `replay_forecast_history --weeks N` in backend/pfm/forecast/infrastructure/management/commands/replay_forecast_history.py for fixtures and tests (quickstart.md Scenario 7)
- [X] T119 [P] [US8] Frontend: `AccuracySummary` and the records Table in frontend/src/components/forecast/AccuracySummary.tsx and frontend/src/app/forecast/accuracy/page.tsx, with an Empty State "Not enough history yet" below 8 measured comparisons; Vitest tests for every state
- [ ] T120 [US8] Playwright e2e in frontend/tests/e2e/forecast-accuracy.spec.ts: empty state, then figures after the replay; axe clean in both themes

**Checkpoint**: all eight stories work independently.

---

## Phase 11: Polish & Cross-Cutting Concerns

- [X] T123 [P] Performance test in backend/tests/performance/test_forecast_performance.py: 30 accounts, 12 months, engine run under 3 s; overview read under 1 s; scenario comparison of 20 changes under 3 s; refresh within 1 minute of a statement posting (SC-005, SC-008). Start with a small size and a stated timeout, report estimate and actual (constitution, Bounded run time).
- [X] T124 [P] Security tests in backend/tests/integration/forecast/test_security.py: request schemas reject unknown fields; scenario limits and date windows; `POST /forecast/runs` rate limit and coalescing; no account numbers in any response or alert payload; a run, a scenario comparison and a checkpoint make no outbound network call (a socket guard in the test fixture fails on any connection; FR-024); plan.md threat assessment
- [X] T125 [P] Audit coverage test in backend/tests/integration/forecast/test_audit.py: settings, minimums, planned items, scenarios, proposal confirm and dismiss, and outlier decisions each write an audit record with before and after
- [X] T126 [P] Add an F11 section to docs/architecture.md (module table row for `forecast`, dependency direction, the public interface) and update docs/roadmap.md if it lists F11 status
- [ ] T130 Include forecast plans (planned items, scenarios and overrides, account minimums, outlier decisions, income streams, settings) in the household data export and the verified delete, through the identity module's export and delete application interfaces, in backend/pfm/forecast/application/data_control.py, with an integration test in backend/tests/integration/forecast/test_data_control.py (constitution Principle X, Data control). Derived runs are excluded from the export and removed on delete.
- [X] T131 Cross-feature: record the interface functions F11 reads in the plan of each source feature so its `application` layer exposes them (research.md R1): F04 `spend_history`, `recurring_candidates`; F05 `emi_schedule`, `outstanding_projection`, `LoanScheduleChanged`; F06 `sip_schedule`, `maturities`, `InvestmentScheduleChanged`; F10 `expected_obligations`, `raise_low_balance_alert`, `clear_low_balance_alert`, `ObligationChanged`; F19 `bills_due`, `unbilled_estimate`, `card_emi_schedule`, `CardBillChanged`; F02 `last_cash_count`, `last_reconciled_through`, `deposit_maturities`, `exchange_rate`. Each is a one-line amendment to that feature's plan.md and research.md, made when that feature is planned or implemented (plan.md Q1, Q2).
- [X] T132 Cross-feature: amend F07 (`specs/010-net-worth-dashboard`) so `net_worth(as_of, basis)` and `savings_between(start, end, basis)` are exposed on the accrual basis (income minus expenses, card spending when made; principal, SIPs and transfers excluded; plan.md Q8), and so its six-month tile reads `forecast.application.public.six_month_position()` (FR-016).
- [X] T133 Cross-feature: when F07 or another feature adds a general chart component, make `ProjectionChart` (T042) a thin variant of it, keeping the dashed projection line, range band and table view (plan.md Q9); and record the shared holiday calendar as a later shared reference dataset that replaces the weekend-and-Saturday rule in `domain/calendar.py` (plan.md Q5).
- [ ] T127 Run the full quickstart (specs/012-cash-flow-forecast/quickstart.md Scenarios 1–8) on the fixture and record the result and timings in the PR
- [ ] T128 Run the UI pre-ship checklist (DESIGN_RULES.md §5) on every forecast page: tokens only, every state, light and dark, comfortable and compact, 375 px and 1280 px, keyboard only, screen reader, no colour-only meaning, chart table view, axe zero violations
- [X] T129 Verify the coverage gate (100% line and branch) and CI gates across backend and frontend, list any `pragma: no cover` with its justification, and confirm that T131–T133 are done or tracked in the other features' task lists (plan.md Q1–Q14 are all resolved)

---

## Dependencies & Execution Order

### Phase dependencies

- **Phase 1 (Setup)**: no dependencies.
- **Phase 2 (Foundational)**: depends on Phase 1; blocks every story.
- **Phases 3–10 (stories)**: each depends on Phase 2 only, except as listed below.
- **Phase 11 (Polish)**: depends on the stories you ship.

### Story dependencies

- **US1** needs only Phase 2. It is the MVP.
- **US2** extends the engine result from US1 (T055 edits the engine from T035), so it follows US1.
- **US3** extends `savings.py` and reads the same items; it can start after US1.
- **US4** feeds more items into the snapshot (T077); it can start after US1 and is independent of US2 and US3, but the late-income sensitivity (T075) reuses flag detection from US2, so build T075 after T053.
- **US5** extends `savings.py` from US3 (T085 follows T066).
- **US6** extends spending and snapshot code from US1; its outlier decisions refresh the run.
- **US7** needs US1 (engine) and US4 (planned items); its overlay reuses the flag detection from US2 for new flags.
- **US8** needs US1 and, for the miss causes, ledger entries; independent of US2–US7.

### Within each story

Tests first, then domain, then application, then API, then frontend, then e2e. Migrations come before the
repositories that use them (T015 in Phase 2; T074, T093, T104 per story).

### Parallel opportunities

- Phase 1: T002–T006 are parallel after T001.
- Phase 2: T007–T011 (tests) in parallel; T012–T014 in parallel; T023 and T024 in parallel with the backend.
- US1: T025–T032 (tests) in parallel; T033 and T034 in parallel; T037–T039 (adapters) in parallel; T042 and T043 (frontend) in parallel with the backend.
- After US1: US3, US4 and US8 can proceed in parallel by different developers, then US2, US5, US6 and US7.

### Parallel example: User Story 1

```text
Together: T025 T026 T027 T028 T029 T030 T031 T032   (tests for US1)
Together: T033 T034                                  (spending, ranges)
Then:     T035 → T036 → T040 → T041                  (engine, persistence, API, public interface)
Together: T037 T038 T039 T042 T043                   (adapters, chart, cards)
Then:     T044 → T045                                (pages, e2e)
```

---

## Implementation Strategy

### MVP first (User Story 1 only)

1. Phase 1 and Phase 2.
2. Phase 3 (US1): the 90-day outlook with ranges and assumptions-ready data.
3. **Stop and validate** with quickstart Scenario 1 on the fixture. The owner can already see 30/60/90
   days, 6 and 12 months, every item with its source, and the projection labels.

### Incremental delivery

1. Add US2 (flags): the most actionable output and the one the Phase A evidence calls for.
2. Add US3 and US4 (disposable income, expected income): completes the P1 stories.
3. Add US5 and US6 (position, year-end savings, assumptions page), then US7 (scenarios), then US8
   (accuracy).
4. Phase 11 before calling F11 done.

### Notes

- Source features are built before F11 in the catalogue's build order; where one is not ready, use the
  fakes and mark the adapter test skipped (T032). The real adapters are written when the source's
  interface exists (plan.md Q1, agreed).
- Never commit real financial data; fixtures are anonymised test values only (CLAUDE.md).
- No task initiates a payment or transfer; suggestions are guidance only (Principle VI).

## Cross-feature note from F13 (EMI optimizer)

F13 (`specs/015-emi-optimizer`) reads `pfm.forecast.application.public` for the 90-day low path per account with minimum balances and the 12-month monthly surplus. Keep those two outputs in the public interface.
