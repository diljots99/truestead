---

description: "Task list for F14 Financial Goals"
---

# Tasks: Financial Goals

**Input**: Design documents from `specs/014-financial-goals/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory. Money, waterfall and projection code is
written test-first, and the coverage gate is 100% line and branch. In every phase, write the test tasks
first and confirm they fail before you implement.

**Organization**: Tasks are grouped by user story (US1–US6 from spec.md) so each story can be built,
tested and demonstrated on its own once the foundation is in place.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US6).
- Field constraints are cited as `data-model.md Entity.field`. The data model is the source of truth.

## Path Conventions

The F01 web-application layout from plan.md:

- Backend module: `backend/pfm/goals/{domain,application,infrastructure,api}/`
- Backend tests: `backend/tests/{unit,property,integration,contract,isolation,acceptance,performance}/`
  with a `goals/` subfolder where the layout has one
- Frontend: `frontend/src/app/goals/`, `frontend/src/components/goals/`, `frontend/tests/`
- Shared fixtures: `tests/fixtures/anonymised/f14/`

## Before you start: upstream prerequisites

F14 reads other modules only through ports (research R2). Build against **fake adapters** first; wire the
real adapters when each provider exists. A missing provider returns Unavailable and shows as Unknown.

| Upstream | What F14 needs | First F14 phase needing the real one |
|---|---|---|
| F02 (`specs/002-account-management`) | balances, owner shares, lifecycle (`AccountClosed`), deposit terms, FX rates, holds-or-bears | Phase 3 (US1) |
| F01 ledger | `EntriesPosted` event, `lines_in_range`, posted expense entries lookup | Phase 3 (US1), Phase 6 (US4) |
| F06 (`009-investment-portfolio`) | holding values, cost, asset type, scheme rate, `HoldingSold`, purchase and sale flows | Phase 3 (US1 holdings), Phase 5 (US3) |
| F07 (`010-net-worth-dashboard`) | liquidity tiers, average monthly savings | Phase 4 (US2), Phase 8 (US6) |
| F11 (`012-cash-flow-forecast`) | monthly disposable income | Phase 8 (US6) |
| F12 (`013-financial-health-score`) | essential-spending average and fallback flag | Phase 4 (US2) |
| Loans and cards (`007`, `006`) | current monthly EMI total | Phase 4 (US2) |
| F10 (`008-bills-obligations`) | notification channels | Phase 6 (US4); in-app notice only until then |

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: the `goals` module skeleton, boundary contracts and CI wiring.

- [x] T001 Create the module skeleton `backend/pfm/goals/{domain,application,infrastructure,api}/__init__.py` and register `pfm.goals` in the Django settings and URL conf
- [x] T002 [P] Add import-linter contracts to `.importlinter`: the goals `domain` and `application` layers may import only `pfm.common`, `pfm.identity.application` and `pfm.audit.application`; only `pfm.goals.infrastructure.adapters` may additionally import the named `*.application` interfaces of `accounts`, `ledger` (read functions only), `investments`, `networth`, `forecast`, `health`, `loans`, `cards` and `bills`; no layer may import another module's models or any ledger write interface (FR-021)
- [x] T003 [P] Create the anonymised fixture package `tests/fixtures/anonymised/f14/` (README and loader): SBI savings ₹2,20,000.00, HDFC savings, FD ₹1,14,000.00, a fund holding, 8 months of flows, people Self, Spouse, Mother
- [x] T004 [P] Add the `seed_goals_fixture` management command in `backend/pfm/goals/infrastructure/management/commands/seed_goals_fixture.py` (development only)
- [x] T005 [P] Scaffold frontend folders `frontend/src/app/goals/` and `frontend/src/components/goals/` and add `goals` to the Playwright and Vitest configs
- [ ] T006 Add the F14 contract to the CI schema diff and generate the TypeScript client (`pnpm generate:api`) from `specs/014-financial-goals/contracts/openapi.yaml`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: ports, shared domain types, shared tables, policy and the projection primitives that every story needs.

**CRITICAL**: no user story work can start until this phase is complete.

### Tests first

- [x] T007 [P] Unit tests for `GoalPolicy` visibility and permission matrix (owner, creator, other member, shared and unshared) in `backend/tests/unit/goals/test_goal_policy.py`
- [x] T008 [P] Unit tests for the fake ports and the `Unavailable` to Unknown mapping in `backend/tests/unit/goals/test_ports.py`
- [x] T009 [P] Integration tests for RLS, fail-closed tenant managers and append-only triggers on the Phase 2 tables in `backend/tests/integration/goals/test_foundation_tables.py`

### Implementation

- [x] T010 [P] Define domain value types (Money wrapper, `Rate`, `Month`, `FactStatus` reuse, `Assumption`, `Unavailable`) in `backend/pfm/goals/domain/types.py`
- [x] T011 [P] Define consumer-side ports and DTOs in `backend/pfm/goals/application/ports.py`: `AccountsPort`, `HoldingsPort`, `LiquidityTierPort`, `EssentialSpendingPort`, `EmiPort`, `ContributionFlowPort`, `SavingsPort`, `EntryLookupPort`, `NotifierPort` (research R2)
- [x] T012 [P] Implement in-memory fake adapters for every port in `backend/tests/fakes/goals_ports.py`
- [x] T013 Implement `GoalPolicy` (owner, creator, shared flag, own-contribution rule, link/earmark rights, 404 on no visibility) in `backend/pfm/goals/domain/policy.py` (research R15; data-model.md Goal.scope, Goal.owner_person_id, Goal.shared)
- [x] T014 Create migration and models for `Goal`, `GoalEmergencyFund`, `GoalSettings` in `backend/pfm/goals/infrastructure/models.py` and `migrations/0001_goals.py` with RLS; cite data-model.md Goal.name, Goal.type, Goal.scope, Goal.owner_person_id, Goal.shared, Goal.target_kind, Goal.target_amount, Goal.currency, Goal.inflation_rate, Goal.inflation_base_date, Goal.target_date, Goal.priority, Goal.planned_monthly, Goal.status, Goal.version, GoalEmergencyFund.months_multiple, GoalEmergencyFund.override_target and the Goal partial unique index (one active emergency fund per scope and owner)
- [x] T015 Create migration and models for `GoalRateAssumption` (append-only trigger) and `GoalRateOverride` with the seeded defaults in `backend/pfm/goals/infrastructure/models.py` and `migrations/0002_rates.py`; cite data-model.md GoalRateAssumption.asset_type, GoalRateAssumption.annual_rate, GoalRateAssumption.effective_from, GoalRateOverride.annual_rate
- [x] T016 Implement the tenant-seeding hook that inserts default rates and `GoalSettings` defaults (data-model.md GoalSettings.default_emergency_months, GoalSettings.average_window_months, GoalSettings.min_history_months, GoalSettings.horizon_months, GoalSettings.completion_status_margin_months) in `backend/pfm/goals/infrastructure/seed.py`
- [x] T017 Implement goal and tenant-scoped repositories with fail-closed managers in `backend/pfm/goals/infrastructure/repositories.py`
- [x] T018 [P] Implement audit-record helpers for goal changes (FR-020) in `backend/pfm/goals/application/audit.py` using `pfm.audit.application`
- [x] T019 Implement the rate resolver (goal override, contractual, account rate, declared rate, household default, rate unknown) returning the rate and its origin in `backend/pfm/goals/domain/rates.py` (research R7, OQ-8)
- [x] T020 [P] Implement the `/goals/rate-assumptions` GET and PUT service and API (owner only; appends versions) in `backend/pfm/goals/application/services/assumptions.py` and `backend/pfm/goals/api/assumptions.py`
- [x] T021 [P] Set up the DRF base: Problem-details error mapping, cursor pagination, Idempotency-Key handling, 404-on-no-visibility helper in `backend/pfm/goals/api/base.py`
- [x] T022 Wire the real F02 `AccountsPort` adapter in `backend/pfm/goals/infrastructure/adapters/accounts.py`, calling only `pfm.accounts.application`

**Checkpoint**: foundation ready; user stories can start.

---

## Phase 3: User Story 1 - Create a goal backed by real money (Priority: P1) 🎯 MVP

**Goal**: create goals, link whole accounts and holdings, earmark part of a balance, and see progress as a
fact computed from real balances.

**Independent Test**: create "Wedding", link an SBI account and an HDFC earmark; progress equals the
account balance plus earmark, sources are listed, nothing is posted to the ledger.

### Tests for User Story 1 (write first)

- [x] T023 [P] [US1] Hypothesis properties for the over-earmark waterfall (counted never exceeds cover, lowest priority cut first, counted + shortfall = amount, order independent) in `backend/tests/property/goals/test_waterfall.py`
- [x] T024 [P] [US1] Unit tests for progress computation: sum to the paisa, Unknown sources excluded and listed, holding at market value with cost, share basis (responsibility and legal), foreign-currency conversion in `backend/tests/unit/goals/test_progress.py`
- [x] T025 [P] [US1] Integration tests: partial unique index on active full links, advisory-lock race between two earmarks and a link, earmark-versus-link exclusion trigger in `backend/tests/integration/goals/test_sources_earmarks.py`
- [x] T026 [P] [US1] Property test that creating, changing and releasing earmarks never changes the ledger line count (SC-001) in `backend/tests/property/goals/test_earmark_no_ledger.py`
- [x] T027 [P] [US1] Contract tests (schemathesis) for `/goals`, `/goals/{goalId}`, `/goals/{goalId}/progress`, sources, earmarks and `/financial-accounts/{accountId}/earmark-summary` in `backend/tests/contract/test_goals_us1.py`
- [x] T028 [P] [US1] Isolation and visibility-matrix tests for every US1 endpoint (cross-tenant, cross-member, unshared household goal, personal goal) in `backend/tests/isolation/test_goals_us1.py`
- [x] T029 [P] [US1] Acceptance test for quickstart scenarios 1, 2, 3 and 5 in `backend/tests/acceptance/goals/test_us1_wedding.py`

### Implementation for User Story 1

- [x] T030 [P] [US1] Create migration and models for `GoalSource` in `backend/pfm/goals/infrastructure/models.py` and `migrations/0003_sources.py`; cite data-model.md GoalSource.source_kind, GoalSource.source_id, GoalSource.linked_on, GoalSource.ended_on, GoalSource.end_reason, GoalSource.ineligible_since and its partial unique index
- [x] T031 [P] [US1] Create migration and models for `Earmark` and append-only `EarmarkChange` in `backend/pfm/goals/infrastructure/models.py` and `migrations/0004_earmarks.py`; cite data-model.md Earmark.member_person_id, Earmark.currency, Earmark.ended_on, EarmarkChange.effective_on, EarmarkChange.amount_after, EarmarkChange.delta, EarmarkChange.reason and the Earmark partial unique index
- [x] T032 [US1] Implement the pure waterfall allocator (cover per account and member, priority then created time then id) in `backend/pfm/goals/domain/waterfall.py` (research R3, OQ-7, OQ-10)
- [x] T033 [US1] Implement progress computation (counted per source, Unknown handling, percent to one decimal, no-money-linked flag) in `backend/pfm/goals/domain/progress.py`
- [x] T034 [US1] Implement the goal service: create (household owner only, personal any member), edit with `version` check (ETag/`If-Match`), priority default, uniqueness of `Goal.name`, `Goal.target_date` required for every type except `emergency_fund` (data-model.md Goal.target_date), `Goal.notes` (data-model.md Goal.notes); every create, edit and share change calls the audit helper (T018, FR-020) in `backend/pfm/goals/application/services/goals.py`
- [x] T035 [US1] Implement the source service: link and unlink with full-link exclusivity, earmark exclusion (OQ-2), advisory lock per account, holds-or-bears check, holdings whole only (OQ-1); every link, unlink and automatic end writes an audit record (T018, FR-020) in `backend/pfm/goals/application/services/sources.py`
- [x] T036 [US1] Implement the earmark service: create, change (amount 0 releases), cap by member share, append-only history, optional `EarmarkChange.note` (data-model.md EarmarkChange.note), every create, increase, decrease and release writes an audit record (T018, FR-020), no ledger access in `backend/pfm/goals/application/services/earmarks.py`
- [x] T037 [US1] Implement the progress and account earmark-summary read services (free balance, over-earmark flag and amount) in `backend/pfm/goals/application/services/progress.py`
- [x] T038 [US1] Implement DRF serializers (reject unknown fields, decimal-string money; ETag header on GET `/goals/{goalId}` carrying `Goal.version`) and views for `/goals`, `/goals/{goalId}`, `/goals/{goalId}/progress`, `/goals/{goalId}/sources`, `/goals/{goalId}/sources/{sourceId}/unlink`, `/goals/{goalId}/earmarks`, `/goals/{goalId}/earmarks/{earmarkId}/changes`, `/financial-accounts/{accountId}/earmark-summary` in `backend/pfm/goals/api/goals.py`, `sources.py`, `earmarks.py`
- [x] T040 [P] [US1] Create migration and model for `GoalSourcePrompt`; implement `/goals/prompts` GET and `/goals/prompts/{promptId}/resolve` POST; cite data-model.md GoalSourcePrompt.kind, GoalSourcePrompt.created_on, GoalSourcePrompt.resolved_on, GoalSourcePrompt.resolution, in `backend/pfm/goals/infrastructure/models.py`, `migrations/0005_prompts.py` and `backend/pfm/goals/api/prompts.py`
- [x] T039 [US1] Implement the reaction handler for `AccountClosed` (end-date the source with `end_reason` account_closed, create a `GoalSourcePrompt`; audited) in `backend/pfm/goals/application/handlers.py` and register it on the `pfm.common` dispatcher; depends on T040
- [x] T041 [P] [US1] Wire the real F06 `HoldingsPort` adapter (needs upstream F06) in `backend/pfm/goals/infrastructure/adapters/holdings.py`; keep the Unavailable fake until it exists
- [x] T042 [US1] Implement `GoalProgress` component with all eight states (default, hover, focus-visible, active, disabled, loading, error, empty) and text percentage in `frontend/src/components/goals/GoalProgress.tsx` with Vitest tests
- [x] T043 [P] [US1] Build `SourceTable`, `EarmarkDialog` and `FreeBalanceNote` as compositions of inventory components (Table, Dialog, Badge, Alert, Money, FactStatusBadge, Freshness line), not new design-system components, in `frontend/src/components/goals/`
- [x] T044 [US1] Build the goals list page and "New goal" form (React Hook Form with Zod) in `frontend/src/app/goals/page.tsx` and `frontend/src/app/goals/new/page.tsx`
- [x] T045 [US1] Build the goal detail page Progress and Sources tabs, with the Fact badge and as-of dates, in `frontend/src/app/goals/[id]/page.tsx`
- [ ] T046 [US1] Playwright e2e for quickstart scenario 1 (create, link, earmark, see progress) with axe, in `frontend/tests/e2e/goals-create.spec.ts`

**Checkpoint**: US1 works alone; the MVP is demonstrable.

---

## Phase 4: User Story 2 - Emergency fund with a computed target (Priority: P1)

**Goal**: an emergency fund whose target is computed from essential spending plus EMIs, with eligibility by
liquidity tier and a month-end snapshot with cause.

**Independent Test**: with essential ₹60,000 and EMIs ₹49,115 the target is ₹6,54,690; locked money is
refused; the override is used while the computed figure stays visible.

### Tests for User Story 2 (write first)

- [x] T047 [P] [US2] Unit and property tests for the emergency target `months × (essential + EMI)`, the all-categories fallback flag, the override, and Unknown inputs in `backend/tests/unit/goals/test_emergency_target.py`
- [x] T048 [P] [US2] Unit tests for the snapshot cause decomposition (essential delta, EMI delta, multiple delta) in `backend/tests/unit/goals/test_snapshot_cause.py`
- [x] T049 [P] [US2] Integration tests: month-start job idempotent on (goal, month), one active emergency fund per scope, tier eligibility on link and earmark in `backend/tests/integration/goals/test_emergency_fund.py`
- [x] T050 [P] [US2] Contract and isolation tests for `/goals/{goalId}/emergency-fund` and `/snapshots` in `backend/tests/contract/test_goals_us2.py` and `backend/tests/isolation/test_goals_us2.py`
- [x] T051 [P] [US2] Acceptance test for quickstart scenario 6 in `backend/tests/acceptance/goals/test_us2_emergency.py`

### Implementation for User Story 2

- [x] T052 [P] [US2] Create migration and model for append-only `EmergencyFundSnapshot` in `backend/pfm/goals/infrastructure/models.py` and `migrations/0006_snapshots.py`; cite data-model.md EmergencyFundSnapshot.month, EmergencyFundSnapshot.months_multiple, EmergencyFundSnapshot.essential_average, EmergencyFundSnapshot.essential_basis, EmergencyFundSnapshot.emi_total, EmergencyFundSnapshot.computed_target, EmergencyFundSnapshot.cause
- [x] T053 [US2] Implement the emergency-target domain service and cause decomposition in `backend/pfm/goals/domain/emergency.py` (research R8, R9)
- [x] T054 [US2] Add tier eligibility checks (available now, accessible with notice) to source and earmark link, and the `ineligible_since` flag and exclusion from progress (OQ-6), in `backend/pfm/goals/application/services/sources.py` and `domain/progress.py`
- [x] T055 [US2] Implement the emergency-fund service: create with `GoalEmergencyFund`, change `months_multiple` (1–36), set or clear `override_target` (data-model.md GoalEmergencyFund.months_multiple, GoalEmergencyFund.override_target), one per scope (OQ-5), every change audited (T018, FR-020) in `backend/pfm/goals/application/services/emergency_fund.py`
- [x] T056 [US2] Implement the Celery beat task `snapshot_emergency_funds` (first day of month, household time zone, idempotent) in `backend/pfm/goals/infrastructure/tasks.py`
- [x] T057 [US2] Implement DRF views for `/goals/{goalId}/emergency-fund` GET and PATCH and `/goals/{goalId}/emergency-fund/snapshots` in `backend/pfm/goals/api/emergency_fund.py`
- [x] T058 [P] [US2] Wire real adapters for `LiquidityTierPort`, `EssentialSpendingPort` and `EmiPort` (real providers needed: F07, F12, loans and cards) in `backend/pfm/goals/infrastructure/adapters/`
- [x] T059 [P] [US2] Build `EmergencyFundMethod` (method in words, inputs, override, comparison) and the snapshot history table in `frontend/src/components/goals/EmergencyFundMethod.tsx` and the goal detail page
- [ ] T060 [US2] Playwright e2e for quickstart scenario 6 with axe in `frontend/tests/e2e/goals-emergency.spec.ts`

**Checkpoint**: US1 and US2 work independently.

---

## Phase 5: User Story 3 - Projections: when will I get there, and what does it take? (Priority: P1)

**Goal**: labelled projections (completion date, required monthly amount, on track/ahead/behind) with
stated assumptions and a no-growth comparison.

**Independent Test**: ₹4,80,000 to go in 12 months needs ₹40,000 a month; at ₹30,000 a month the goal is
behind with completion in month 16; the emergency fund completes in month 23.

### Tests for User Story 3 (write first)

- [x] T061 [P] [US3] Hypothesis properties for the simulation (at the completion month total ≥ target and one month earlier below it; required contribution reaches the target; no-growth never earlier than with-growth for non-negative rates) in `backend/tests/property/goals/test_projection.py`
- [x] T062 [P] [US3] Unit tests for the spec worked examples (month 16, month 23, ₹40,000 required), status thresholds (FR-012 as decided in OQ-3), not projectable, beyond 50 years, not reached, overdue, planned contribution, FD maturity growth, unknown rate in `backend/tests/unit/goals/test_projection.py`
- [x] T063 [P] [US3] Unit tests for the contribution average (last 6 completed months, minimum 2, negative months kept, link month excluded) in `backend/tests/unit/goals/test_contribution_average.py`
- [x] T064 [P] [US3] Contract and isolation tests for `/goals/{goalId}/projection`, `/goals/{goalId}/return-overrides` and the `label: estimate` plus non-empty `assumptions` requirement in `backend/tests/contract/test_goals_us3.py` and `backend/tests/isolation/test_goals_us3.py`
- [x] T065 [P] [US3] Acceptance test for quickstart scenario 7 in `backend/tests/acceptance/goals/test_us3_projection.py`

### Implementation for User Story 3

- [x] T066 [US3] Implement the `Decimal` simulation engine with monthly compounding (`ln`/`exp`, precision 34, `ROUND_HALF_UP` at named boundaries), the two runs, and the 600-month horizon in `backend/pfm/goals/domain/projection.py` (research R5; data-model.md GoalSettings.horizon_months)
- [x] T067 [US3] Implement the required-contribution solver (rounded up to the paisa; no-growth variant) in `backend/pfm/goals/domain/required.py`
- [x] T068 [US3] Implement the status rule (ahead, on track, behind, overdue, unknown, none) using data-model.md GoalSettings.completion_status_margin_months in `backend/pfm/goals/domain/status.py`
- [x] T069 [US3] Implement the structured assumptions builder (contribution basis, rate and origin per source, horizon, future contributions held as cash, target basis) in `backend/pfm/goals/domain/assumptions.py`
- [x] T070 [US3] Implement the monthly contribution and growth computation per goal from `ContributionFlowPort` and earmark changes (R6, OQ-4, OQ-16), and the contribution average (last up to 6 completed months, minimum 2) on top of it, in `backend/pfm/goals/application/services/contributions.py`; US4 (T082) only exposes this through the history endpoint
- [x] T071 [US3] Implement the projection service combining progress, rates, average and planned contribution, including the emergency fund (FR-009): use its computed target or override from T055 as the effective target, in `backend/pfm/goals/application/services/projections.py`
- [x] T072 [US3] Implement `GoalRateOverride` (data-model.md GoalRateOverride.asset_type) PUT and DRF view for `/goals/{goalId}/projection` and `/goals/{goalId}/return-overrides` in `backend/pfm/goals/api/projections.py`
- [x] T073 [P] [US3] Wire real `ContributionFlowPort` adapters for accounts (ledger `lines_in_range`) and holdings (needs upstream F06) in `backend/pfm/goals/infrastructure/adapters/flows.py`
- [x] T074 [P] [US3] Build `ProjectionCard` (Estimate badge, with-assumptions and no-growth runs, required amount) and `AssumptionsList` in `frontend/src/components/goals/`, visually distinct from fact cards
- [x] T075 [US3] Add the Projection tab to the goal detail page and the return-overrides editor, and build `/goals/settings` for default rates in `frontend/src/app/goals/[id]/page.tsx` and `frontend/src/app/goals/settings/page.tsx`
- [x] T076 [US3] Performance test: one projection under 200 ms, 30-goal list under 1 s in `backend/tests/performance/test_goals_perf.py`

**Checkpoint**: P1 stories (US1–US3) are complete.

---

## Phase 6: User Story 4 - Track contributions and completion (Priority: P2)

**Goal**: contribution history, automatic achievement with a notice, and recording a goal as spent or
abandoned with an archived outcome.

**Independent Test**: add contributions over three months, reach the target, record spending; check the
history, achieved date and archived summary.

### Tests for User Story 4 (write first)

- [x] T077 [P] [US4] Unit tests for the monthly contribution history (growth separate, earmark deltas, per-member split visibility) in `backend/tests/unit/goals/test_contribution_history.py`
- [x] T078 [P] [US4] Integration tests: achievement via event and nightly sweep, no revert when value falls, atomic spent and abandon (earmarks released, sources ended, outcome written), spend entry linked to at most one goal in `backend/tests/integration/goals/test_completion.py`
- [x] T079 [P] [US4] Contract and isolation tests for `/goals/{goalId}/contributions`, `/spent`, `/abandon`, `/outcome` in `backend/tests/contract/test_goals_us4.py` and `backend/tests/isolation/test_goals_us4.py`
- [x] T080 [P] [US4] Acceptance test for quickstart scenarios 8, 9 and 15 in `backend/tests/acceptance/goals/test_us4_completion.py`

### Implementation for User Story 4

- [x] T081 [P] [US4] Create migrations and models for `GoalSpendLink` and append-only `GoalOutcome` in `backend/pfm/goals/infrastructure/models.py` and `migrations/0007_outcomes.py`; cite data-model.md GoalSpendLink.entry_id, GoalSpendLink.amount, GoalSpendLink.spent_on, GoalOutcome.kind, GoalOutcome.target_amount, GoalOutcome.saved_amount, GoalOutcome.spent_amount, GoalOutcome.closed_on, GoalOutcome.sources
- [x] T082 [US4] Expose the T070 monthly computation through the `/goals/{goalId}/contributions` view (interest and market growth separate; `by_member` rows only for the owner and, for a member, only their own rows, which a member may read even on an unshared household goal; research R15) in `backend/pfm/goals/api/contributions.py` and the history mapper in `backend/pfm/goals/application/services/contributions.py`
- [x] T083 [US4] Implement the achievement evaluator (future target for inflation-adjusted goals, OQ-13; sets achieved_on per data-model.md Goal.achieved_on and Goal.status; audit; `GoalAchieved` event) in `backend/pfm/goals/application/services/completion.py`
- [x] T084 [US4] Implement the Celery task `evaluate_goal`, the `EntriesPosted` handler that only enqueues affected goal ids, and the nightly sweep in `backend/pfm/goals/infrastructure/tasks.py` and `application/handlers.py`
- [x] T085 [US4] Implement `NotifierPort` adapter (in-app notice; minimal content for third-party channels, OQ-12) in `backend/pfm/goals/infrastructure/adapters/notifier.py`
- [x] T086 [US4] Implement the spent and abandon services in one transaction (release earmarks with a final change of 0, end sources, write spend links and outcome, set status and closed_on per data-model.md Goal.closed_on and Goal.status; write data-model.md GoalOutcome.achieved_on and GoalOutcome.archived_at; audited; OQ-14) in `backend/pfm/goals/application/services/completion.py`
- [x] T087 [US4] Implement DRF views for `/goals/{goalId}/spent`, `/goals/{goalId}/abandon`, `/goals/{goalId}/outcome` in `backend/pfm/goals/api/completion.py`
- [x] T088 [US4] Implement the `HoldingSold` handler (end source, create prompt, nothing linked automatically) in `backend/pfm/goals/application/handlers.py` (needs upstream F06 event)
- [x] T089 [P] [US4] Build `ContributionTable`, the Contributions and History tabs, "Record as spent" and "Close goal" dialogs in `frontend/src/components/goals/` and `frontend/src/app/goals/[id]/page.tsx`
- [ ] T090 [US4] Playwright e2e for quickstart scenarios 8 and 9 with axe in `frontend/tests/e2e/goals-complete.spec.ts`

**Checkpoint**: US4 works with US1–US3.

---

## Phase 7: User Story 5 - Inflation-adjusted targets (Priority: P3)

**Goal**: state a target in today's money with an inflation rate and see the future target.

**Independent Test**: ₹2,00,000 for 24 months at 6% gives ₹2,24,720.00; no inflation says so.

### Tests for User Story 5 (write first)

- [x] T091 [P] [US5] Unit and Hypothesis tests for the future target (spec example, monotonic in months and rate, exact rounding) in `backend/tests/unit/goals/test_inflation.py` and `backend/tests/property/goals/test_inflation.py`
- [x] T092 [P] [US5] Acceptance test for quickstart scenario 10 in `backend/tests/acceptance/goals/test_us5_inflation.py`

### Implementation for User Story 5

- [x] T093 [US5] Implement the future-target function (`amount × (1+i)^(months/12)`, `ROUND_HALF_UP` to the paisa) in `backend/pfm/goals/domain/inflation.py`
- [x] T094 [US5] Use the future target as the effective target for progress, status, achievement and projections for `inflation_adjusted` goals; validate data-model.md Goal.inflation_rate and Goal.inflation_base_date in `backend/pfm/goals/application/services/goals.py`
- [x] T095 [P] [US5] Add the inflation inputs and the "today's money and future amount" display (or "No inflation assumed") to the goal form and Target card in `frontend/src/app/goals/new/page.tsx` and `frontend/src/components/goals/`

**Checkpoint**: US5 works.

---

## Phase 8: User Story 6 - All goals against what I can afford (Priority: P3)

**Goal**: one view of all active goals, ordered by priority, comparing total required monthly amounts with
average savings and disposable income, as facts.

**Independent Test**: requirements of ₹40,000, ₹20,000 and ₹15,000 against ₹60,000 savings state a
₹15,000 shortfall and list goals by priority.

### Tests for User Story 6 (write first)

- [x] T096 [P] [US6] Unit tests for the overview (totals, shortfall or surplus, excluded overdue, no-target-date and not-projectable goals, Unknown savings, no recommendation text) and the reorder rule (OQ-10) in `backend/tests/unit/goals/test_overview.py`
- [x] T097 [P] [US6] Contract and isolation tests for `/goals/overview` and `/goals/reorder` in `backend/tests/contract/test_goals_us6.py` and `backend/tests/isolation/test_goals_us6.py`
- [x] T098 [P] [US6] Acceptance test for quickstart scenarios 12 and 13 in `backend/tests/acceptance/goals/test_us6_overview.py`

### Implementation for User Story 6

- [x] T099 [US6] Implement the overview service in `backend/pfm/goals/application/services/overview.py` (research R10; OQ-11)
- [x] T100 [US6] Implement the reorder service (redistribute the ranks the caller's visible goals occupy; audit) in `backend/pfm/goals/application/services/goals.py`
- [x] T101 [US6] Implement DRF views for `/goals/overview` and `/goals/reorder` in `backend/pfm/goals/api/overview.py`
- [x] T102 [P] [US6] Wire the real `SavingsPort` adapter (needs upstream F07 and F11) in `backend/pfm/goals/infrastructure/adapters/savings.py`
- [x] T103 [US6] Build the overview header and the reorderable goal list (keyboard-accessible reordering) in `frontend/src/app/goals/page.tsx` and `frontend/src/components/goals/`
- [ ] T104 [US6] Playwright e2e for the overview and reorder with axe in `frontend/tests/e2e/goals-overview.spec.ts`

**Checkpoint**: all user stories complete.

---

## Phase 9: Polish & Cross-Cutting Concerns

- [x] T105 [P] Run the quickstart scenarios 1–15 end to end against fakes and (when available) real adapters; record results in `specs/014-financial-goals/quickstart.md` notes
- [x] T106 [P] Add a contract test asserting no goals endpoint accepts or returns password, PIN, CVV or OTP fields, and no endpoint deletes a goal, source or outcome, in `backend/tests/contract/test_goals_security.py`
- [x] T107 [P] Add a boundary test that `pfm.goals` has no ledger write path and imports no other module's models (FR-021) in `backend/tests/unit/goals/test_boundaries.py`
- [ ] T108 [P] Verify all goals and emergency-fund copy against `docs/brand/brand-guidelines.md` and complete the DESIGN_RULES.md pre-ship checklist (light/dark, density, 375/1280 px, zoom, reduced motion) in `frontend/tests/e2e/goals-a11y.spec.ts`
- [x] T109 Confirm 100% line and branch coverage for `backend/pfm/goals/` and the frontend goals code; justify any `pragma: no cover` inline
- [x] T110 Re-run the plan's post-design Constitution check against the implementation and confirm the implementation matches the owner-accepted decisions recorded in `plan.md` "Resolved Questions"
- [ ] T111 Re-run the real-adapter scenarios once F06, F07, F11, F12 and EMI adapters exist; remove the Unavailable fakes from production wiring in `backend/pfm/goals/infrastructure/adapters/__init__.py`
- [x] T112 [P] Integration test that every state change writes exactly one audit record (create, edit, share, reprioritise, link, unlink, automatic end, earmark create/increase/decrease/release, emergency-fund change, rate-assumption change, achievement, spent, abandon; FR-020) in `backend/tests/integration/goals/test_audit.py`
- [ ] T113 [P] Performance and latency tests: overview under 1 s with 30 goals, and a deposit-driven achievement notice within 60 s of posting (plan Performance Goals) in `backend/tests/performance/test_goals_overview_and_achievement.py`
- [ ] T114 Run the SC-005 usability measurement (at least 5 participants create a goal with a linked account and an earmark; 90% succeed first time within 2 minutes) and record the result in `specs/014-financial-goals/quickstart.md`
- [x] T115 [P] Add a lint rule and a unit test that fail on any `float` in `backend/pfm/goals/` money, rate or projection code (Principle II, IX) in `backend/tests/unit/goals/test_no_float.py`
- [ ] T116 Raise the accepted port shapes (OQ-15, research R2) as amendments for the upstream features, recording each in that feature's own plan work, not edited here: holding values, cost, asset type, scheme rate and `HoldingSold` (009); liquidity tiers and average monthly savings (010); disposable income (012); essential-spending average with the all-categories flag (013); monthly EMI total including card EMIs (007, 006); channel hooks for goal notices (008, OQ-12); `AccountClosed` event and holds-or-bears share (002)

---

## Dependencies & Execution Order

- **Phase 1 → Phase 2 → stories.** Phase 2 blocks everything.
- Within a phase, T039 depends on T040 (prompt model); T070 (US3) builds the monthly contribution computation that T082 (US4) exposes.
- The routers for the fixed paths `/goals/overview`, `/goals/prompts`, `/goals/reorder` and `/goals/rate-assumptions` must be registered before `/goals/{goalId}`.
- **US1** (Phase 3) is the MVP and the base for all others (sources, earmarks, progress).
- **US2** depends on US1 (sources and tiers) and Phase 2 rates.
- **US3** depends on US1; US3's emergency-fund projection needs US2's target.
- **US4** depends on US1 (sources, earmark history) and US3 (contribution average).
- **US5** depends on US1 and plugs into US3 and US4 as an effective-target input.
- **US6** depends on US3 (required monthly) and US1 (priority).
- Polish after all desired stories.

## Parallel Opportunities

- Phase 1: T002–T005 together.
- Phase 2 tests T007–T009; T010–T012; T018, T020, T021.
- Within each story, all [P] test tasks run together; models T030/T031/T040 together; frontend components alongside backend services once the contract client is generated.
- After US1 is done, US2 and US3 can proceed in parallel by different people (they share only the projection's target input).

## Implementation Strategy

**MVP first**: Phases 1, 2 and 3 (US1). Stop and demonstrate: goals backed by real balances and earmarks.
**Then** US2 and US3 (the other P1 stories) to complete the owner's emergency-fund and projection needs,
**then** US4, US5, US6. Build upstream ports against fakes first; swap in real adapters as F06, F07, F11,
F12 and the EMI figures appear.

## Cross-feature note from F13 (EMI optimizer)

F13 (`specs/015-emi-optimizer`, Q8, Q13) wants the emergency target with its method and the default growth rates from this feature's public interface. Until then F13 uses a computed six-months-of-EMIs target (`ComputedEmergencyTarget`) and no growth rates (`NoGrowthRates`); replace them with `emergency_target.py` and `growth_rates.py` adapters in `backend/pfm/optimizer/infrastructure/adapters/`.
