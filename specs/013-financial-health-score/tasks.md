---

description: "Task list for F013 Financial Health Score"
---

# Tasks: Financial Health Score

**Input**: Design documents from `specs/013-financial-health-score/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory. Scoring code is written
test-first, and the coverage gate is 100% line and branch. In every phase, write the test tasks first
and confirm they fail before you implement.

**Organization**: Tasks are grouped by user story (US1–US5 from spec.md). US1 and US2 are both P1 and
US2 extends US1's scoring service, so build US1 first.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US5).
- Field constraints are cited as `data-model.md Entity.field`. The data model is the source of truth
  for them.

## Path Conventions

- Backend module: `backend/pfm/health/{domain,application,infrastructure,api}/`
- Backend tests: `backend/tests/{unit,property,integration,contract,isolation,acceptance}/health/`
- Frontend: `frontend/src/app/health-score/`, `frontend/src/components/health/`, `frontend/tests/`
- Fixtures: `tests/fixtures/anonymised/f13/`

## Before you start: other-feature prerequisites

Only F02 (`002`) exists as code. F013 must be ordered after the net worth dashboard (`010`). Every
other provider (`005`, `006`, `007`, `009`, `014`, `018`, `020`) is reached through a port that is
bound to a stub returning `Unknown(reason="provider_not_available")` until the provider ships (plan,
"Dependencies"). Tasks below build against ports and fakes, so none of them waits on a provider except
T075 and T076 (real-dashboard validation). Plan decisions Q1–Q13 and Q15 are resolved (owner decision 2 Dec 2026); Q14 (re-recording a changed
past month) is still open, and the plan default (not offered) applies.

**Cross-feature dependency (decided, Q2)**: the owner's marking of essential categories (FR-003) is
built in categorisation (`005`), which must expose the marking and the 6-month essential-spend
average through its public application interface. `005`'s spec and plan need an amendment saying so;
that amendment belongs to `005`, not to this task list. Goals (`014`) reads the same definition. Until
`005` ships, the `EssentialSpendPort` stub reports "no categories marked" and liquidity uses all
expenses (T026, T075).

---

## Phase 1: Setup

- [ ] T001 Create the `pfm.health` module skeleton with `domain/`, `application/`, `infrastructure/`, `api/` packages in `backend/pfm/health/` and register the app in Django settings
- [ ] T002 [P] Add import-linter contracts for `pfm.health` (may import other modules' `application` only; no models, no other layers) in `backend/pyproject.toml`
- [ ] T003 [P] Add the health-score frontend route and component folders `frontend/src/app/health-score/` and `frontend/src/components/health/` with placeholder pages
- [ ] T004 [P] Create anonymised fixtures for the spec's worked examples (scenarios `spec-worked-example`, `investments-unknown`, `three-unknown`, `zero-income`, `stale-account`, `twelve-months`) in `tests/fixtures/anonymised/f13/`

---

## Phase 2: Foundational (blocks all user stories)

- [ ] T005 [P] Define component keys, default weights and default band points as versioned constants (`defaults_v1`, per the data-model "Component keys" table) in `backend/pfm/health/domain/defaults.py`
- [ ] T006 [P] Define domain types (`Metric`, `Unknown` with reason codes, `ComponentOutcome`, `BandPoint`, `Band`, `Weights`, `Scope`, `Basis`) with no float anywhere in `backend/pfm/health/domain/types.py`
- [ ] T007 Write failing property tests for band mapping: score within 0–100, monotonic in the metric, clamped outside the end points, exact on a threshold (higher band applies), per research R3, in `backend/tests/property/health/test_bands.py`
- [ ] T008 Implement piecewise-linear band mapping in `Decimal` in `backend/pfm/health/domain/bands.py` and validate bands (strictly increasing thresholds, scores 0–100, monotonic direction, at least two points) citing `data-model.md BandPoint.threshold`, `BandPoint.score`, `BandPoint.position`
- [ ] T009 [P] Declare the input ports and DTOs (`CashFlowPort`, `LiquidityPort`, `AssetPort`, `DebtPort`, `EssentialSpendPort`, `FreshnessPort`, `CardUtilisationPort`, `InsurancePort`, `CreditScorePort`, `GoalsPort`) in `backend/pfm/health/application/ports.py`
- [ ] T010 [P] Implement in-memory fake ports driven by the F13 fixtures in `backend/tests/unit/health/fakes.py`
- [ ] T011 Create migrations and models for `SettingsVersion`, `ComponentSetting` and `BandPoint` (citing `data-model.md SettingsVersion.version_no`, `SettingsVersion.origin`, `ComponentSetting.component_key`, `ComponentSetting.weight_pct`, `BandPoint.threshold`), with `tenant_id NOT NULL`, RLS, append-only triggers and the deferred Σweight = 100 constraint, in `backend/pfm/health/infrastructure/models.py` and `backend/pfm/health/infrastructure/migrations/`
- [ ] T012 Create migrations and models for `Snapshot`, `ComponentResult` and `ComponentInput` (citing `data-model.md Snapshot.status`, `Snapshot.facts_hash`, `ComponentResult.status`, `ComponentResult.metric_unit`, `ComponentResult.notes`, `ComponentInput.value_unit`, `ComponentResult.unknown_reason`, `ComponentResult.component_score`, `ComponentInput.value`, `ComponentInput.fact_status`), with RLS, append-only triggers and the "unknown ⇒ score null, known ⇒ score set" constraint, in `backend/pfm/health/infrastructure/models.py` and `backend/pfm/health/infrastructure/migrations/`
- [ ] T013 [P] Write integration tests on real PostgreSQL for RLS, append-only triggers, the weights-total constraint and the unknown/score constraint in `backend/tests/integration/health/test_schema.py`
- [ ] T014 Implement tenant-scoped repositories for settings versions and snapshots (unscoped queries fail closed) in `backend/pfm/health/infrastructure/repositories.py`
- [ ] T015 Implement the lazy first settings version from `defaults_v1` in `backend/pfm/health/application/settings.py`
- [ ] T016 Implement scope and basis resolution through the dashboard's visibility rules (member sees own scope only; 403 otherwise) in `backend/pfm/health/application/scope.py`
- [ ] T017 [P] Add the stub adapters returning `Unknown(provider_not_available)` for every provider that is not built yet, and bind real adapters where providers exist, in `backend/pfm/health/infrastructure/adapters/`
- [ ] T018 [P] Add the health URL routes and DRF problem-details wiring, and generate the OpenAPI schema check against `contracts/openapi.yaml` in `backend/pfm/health/api/urls.py`
- [ ] T019 [P] Add the contract test harness (schemathesis for `contracts/openapi.yaml`) and the cross-tenant and cross-member isolation test harness for health endpoints in `backend/tests/contract/test_health_contract.py` and `backend/tests/isolation/test_health_isolation.py`

**Checkpoint**: foundation ready; user stories can start.

---

## Phase 3: User Story 1 - See my score and what it is made of (P1) 🎯 MVP

**Goal**: One score from four components, each with inputs, metric, band score, weight and contribution.

**Independent test**: With the `spec-worked-example` fixture, savings 87.5, debt 81.8, liquidity 63.3,
investments 100, score 83, contributions sum to the total, and each component opens its inputs.

### Tests for US1 (write first; confirm they fail)

- [ ] T020 [P] [US1] Unit tests for the four metric calculations (savings 25%, DSR 27.3%, liquidity 3.24 months, investment share 72.9%; sum-over-sum 3-month window; no EMIs gives 0%; negative savings scores 0; no essential categories uses all expenses and notes it); spec edge cases: pledged gold counts as an investment but not as available money, retirement schemes count as investments, bonus-month smoothing by the 3-month window, uncovered asset types noted, a member scope in `backend/tests/unit/health/test_metrics.py`
- [ ] T021 [P] [US1] Unit tests for the weighted total, rounding (components to 1 decimal, total whole number from unrounded values) and contribution reconciliation in `backend/tests/unit/health/test_scoring.py`
- [ ] T022 [P] [US1] Acceptance test for spec scenarios 1–6 of US1 against the fake ports in `backend/tests/acceptance/health/test_us1_score.py`
- [ ] T023 [P] [US1] Contract tests for `GET /health-score`, `/health-score/summary` and `/health-score/components/{componentKey}` in `backend/tests/contract/test_health_score_endpoints.py`
- [ ] T024 [P] [US1] Isolation tests for the same three endpoints (cross-tenant, member requesting household scope) in `backend/tests/isolation/test_health_score_isolation.py`

### Implementation for US1

- [ ] T025 [P] [US1] Implement the savings and debt metric functions with 3-month sum-over-sum windows ending at the last completed month (research R4) in `backend/pfm/health/domain/metrics.py`
- [ ] T026 [P] [US1] Implement the liquidity and investment-share metric functions, including essential-spend fallback and uncovered asset types as notes, in `backend/pfm/health/domain/metrics.py`
- [ ] T027 [US1] Implement the scoring service (metric → band score → weighted contribution → total and display rounding) in `backend/pfm/health/domain/scoring.py`
- [ ] T028 [US1] Implement the `compute_score` application service: read ports for scope, basis and as-of; build component inputs with source, as-of date, fact status and `held_by_other`; return the result with the settings used, in `backend/pfm/health/application/compute_score.py`
- [ ] T029 [US1] Implement the weakest-component selection and the fixed guidance label (FR-017) in `backend/pfm/health/domain/summary.py`
- [ ] T030 [US1] Implement the DRF serializers and views for `GET /health-score`, `/health-score/summary` and `/health-score/components/{componentKey}` in `backend/pfm/health/api/score.py`
- [ ] T031 [P] [US1] Frontend: `ScoreGauge` component with all eight states, number and band label in text, tokens only, in `frontend/src/components/health/ScoreGauge.tsx`
- [ ] T032 [P] [US1] Frontend: `ComponentCard` composed from Card, Money and Badge in `frontend/src/components/health/ComponentCard.tsx`
- [ ] T033 [US1] Frontend: overview page (gauge, weakest component first, component cards, guidance label, settings used) in `frontend/src/app/health-score/page.tsx`
- [ ] T034 [US1] Frontend: component detail page with inputs table, source links, as-of dates and band curve in `frontend/src/app/health-score/[component]/page.tsx`
- [ ] T035 [P] [US1] Frontend component tests and Playwright axe checks (light and dark) for the overview and detail pages in `frontend/tests/health-score/overview.test.tsx` and `frontend/tests/e2e/health-score-overview.spec.ts`

**Checkpoint**: US1 delivers a working, explainable score (MVP).

---

## Phase 4: User Story 2 - Unknown inputs are unknown, not zero (P1)

**Goal**: Unknown components are shown as unknown with a reason; partial and no-score states; stale labels.

**Independent test**: `investments-unknown` gives 78 partial at 75% known; `three-unknown` gives no score;
`zero-income` makes savings and debt unknown; `stale-account` names accounts.

### Tests for US2

- [ ] T036 [P] [US2] Property tests: an unknown component never yields a zero score; partial scaling preserves relative weights; no score when known weight is below 50% (exactly 50% shows), in `backend/tests/property/health/test_partial.py`
- [ ] T037 [P] [US2] Acceptance tests for US2 scenarios 1–4 (partial 78, no score, stale accounts named, zero income not applicable) in `backend/tests/acceptance/health/test_us2_unknown.py`

### Implementation for US2

- [ ] T038 [US2] Implement unknown handling in the scoring service: `Unknown` reason codes, effective weights scaled to known weight, completeness label, status `complete`/`partial`/`none` (citing `data-model.md Snapshot.status`, `ComponentResult.unknown_reason`, `ComponentResult.effective_weight_pct`) in `backend/pfm/health/domain/scoring.py`
- [ ] T039 [P] [US2] Map zero income, missing valuations, unknown EMIs and missing providers to reason codes and plain-language messages in `backend/pfm/health/domain/unknown_reasons.py`
- [ ] T040 [US2] Implement stale-input marking from `FreshnessPort` (35-day rule, accounts named, score unchanged; citing `data-model.md ComponentResult.stale_accounts`) in `backend/pfm/health/application/compute_score.py`
- [ ] T041 [US2] Implement the optional components' metrics and unknown rules (metrics only; weights are set in US3; utilisation, insurance cover, credit score with 12-month flag, goal progress; research R4, Q5, Q6, Q10, Q11) in `backend/pfm/health/domain/metrics_optional.py`
- [ ] T042 [P] [US2] Frontend: unknown, partial and no-score states with reasons and stale labels in `frontend/src/components/health/ComponentCard.tsx` and `frontend/src/app/health-score/page.tsx`
- [ ] T043 [P] [US2] Frontend component tests and axe checks for the unknown, partial and none states in `frontend/tests/health-score/unknown.test.tsx`

**Checkpoint**: US1 and US2 together satisfy SC-001 and SC-002.

---

## Phase 5: User Story 3 - Change the weights and bands (P2)

**Goal**: Owner edits weights and bands, resets to defaults; changes are versioned and audited.

**Independent test**: Save new weights, refuse a total of 99, change a band, reset; the score recomputes
from the same inputs each time.

### Tests for US3

- [ ] T044 [P] [US3] Unit and property tests: weights must total exactly 100; band validity rules (Q12); reset restores `defaults_v1` as a new version, in `backend/tests/unit/health/test_settings.py`
- [ ] T045 [P] [US3] Contract and isolation tests for `GET/PUT /health-score/settings`, `POST /health-score/settings/reset` and `GET /health-score/settings/versions` (idempotency key, `If-Match`, owner-only writes) in `backend/tests/contract/test_health_settings_endpoints.py` and `backend/tests/isolation/test_health_settings_isolation.py`
- [ ] T046 [P] [US3] Acceptance tests for US3 scenarios 1–5 (including the optional utilisation weight) in `backend/tests/acceptance/health/test_us3_settings.py`

### Implementation for US3

- [ ] T047 [US3] Implement save, reset and list-versions services, validating weights (citing `data-model.md ComponentSetting.weight_pct`) and bands (citing `data-model.md BandPoint.threshold`, `BandPoint.score`), with the audit records `health.settings.saved` and `health.settings.reset`, in `backend/pfm/health/application/settings.py`
- [ ] T048 [US3] Implement the settings DRF views with `Idempotency-Key`, `If-Match` and the weight-difference problem detail in `backend/pfm/health/api/settings.py`
- [ ] T049 [P] [US3] Frontend: `BandEditor` composed from Table, Input and Alert, with a running 100% weight total, in `frontend/src/components/health/BandEditor.tsx`
- [ ] T050 [US3] Frontend: settings page (weights, bands, reset, version history) in `frontend/src/app/health-score/settings/page.tsx`
- [ ] T051 [P] [US3] Frontend component tests and Playwright axe checks for settings in `frontend/tests/health-score/settings.test.tsx` and `frontend/tests/e2e/health-score-settings.spec.ts`

**Checkpoint**: settings versioning is in place, which US4 depends on.

---

## Phase 6: User Story 4 - See the trend and why it moved (P2)

**Goal**: Month-end history, change explanations that sum exactly, reproducibility, changed-facts flag.

**Independent test**: `twelve-months` gives 12 points equal to fresh computations; each explanation sums
exactly to its change; a back-dated fact flags `facts_changed`.

### Tests for US4

- [ ] T052 [P] [US4] Property tests: change attribution sums exactly to the displayed change (largest remainder); recomputation with equal inputs is identical; facts hash is order-stable, in `backend/tests/property/health/test_history.py`
- [ ] T053 [P] [US4] Integration tests on PostgreSQL for snapshot uniqueness, facts-hash comparison and the month-end job in `backend/tests/integration/health/test_snapshots.py`
- [ ] T054 [P] [US4] Acceptance and contract tests for US4 scenarios 1–4 and the `/health-score/history` endpoints in `backend/tests/acceptance/health/test_us4_history.py` and `backend/tests/contract/test_health_history_endpoints.py`

### Implementation for US4

- [ ] T055 [US4] Implement the facts hash and snapshot persistence (citing `data-model.md Snapshot.facts_hash`, `Snapshot.settings_version_id`, `Snapshot.as_of` (month-ends only; month-to-date is never persisted), `ComponentInput.position`) in `backend/pfm/health/application/snapshots.py`
- [ ] T056 [US4] Implement history with `at_time` and `current` views (current recomputes from stored inputs), the single-month recomputation with `facts_changed` and changed inputs in `backend/pfm/health/application/history.py` A changed month is returned fresh and flagged, never stored (plan Q14).
- [ ] T057 [US4] Implement change explanation using `pfm.common.allocation` largest-remainder, main input changes and the settings-changed line (research R6) in `backend/pfm/health/domain/attribution.py` and `backend/pfm/health/application/explain_change.py`
- [ ] T058 [US4] Add the month-end Celery task (household and each member, responsibility basis; Q8) in `backend/pfm/health/infrastructure/tasks.py`
- [ ] T059 [US4] Implement the history DRF views (`/health-score/history`, `/history/{month}`, `/history/{month}/explanation`) in `backend/pfm/health/api/history.py`
- [ ] T060 [P] [US4] Frontend: `ChangeExplanation` drawer in `frontend/src/components/health/ChangeExplanation.tsx`
- [ ] T061 [US4] Frontend: history page with the design-system line chart, list, settings-view toggle and changed-facts notice in `frontend/src/app/health-score/history/page.tsx`
- [ ] T062 [P] [US4] Frontend component tests and Playwright axe checks for history in `frontend/tests/health-score/history.test.tsx` and `frontend/tests/e2e/health-score-history.spec.ts`

**Checkpoint**: SC-003 and SC-004 verified.

---

## Phase 7: User Story 5 - Know the gap to the next band (P3)

**Goal**: Arithmetic, action-free gap statements per component.

**Independent test**: Liquidity gap ₹3,00,690.00; debt gap ₹13,115.00; no gap at 100; deny-list test passes.

### Tests for US5

- [ ] T063 [P] [US5] Unit and property tests: each gap equals the arithmetic difference to the next threshold; none at the top score; every template and generated string passes the no-action deny-list (SC-006), in `backend/tests/unit/health/test_gaps.py`
- [ ] T064 [P] [US5] Acceptance tests for US5 scenarios 1–3 in `backend/tests/acceptance/health/test_us5_gaps.py`

### Implementation for US5

- [ ] T065 [US5] Implement gap calculation for all eight components (research R9, Q13) in `backend/pfm/health/domain/gaps.py`
- [ ] T066 [US5] Add the fixed-template gap statements in plain language in `backend/pfm/health/domain/gap_templates.py` and include `gap` in component results from `backend/pfm/health/application/compute_score.py`
- [ ] T067 [P] [US5] Frontend: `GapLine` in `frontend/src/components/health/GapLine.tsx`, shown on the overview and detail pages, with component tests in `frontend/tests/health-score/gap.test.tsx`

---

## Phase 8: Polish and cross-cutting

- [ ] T068 Implement the `seed_health_fixture` management command (scenarios from T004) used by the quickstart in `backend/pfm/health/infrastructure/management/commands/seed_health_fixture.py`
- [ ] T069 Run quickstart scenarios 1–12 against fakes and record results, estimate and actual run time (constitution, bounded run time) in `specs/013-financial-health-score/validation-results.md`
- [ ] T070 [P] Verify the 100% line and branch gate for `pfm.health` and the health frontend files; justify any `pragma: no cover` inline, in `backend/pyproject.toml`
- [ ] T071 [P] Run import-linter and the OpenAPI contract diff for `contracts/openapi.yaml`
- [ ] T072 [P] Add a log-scrubbing test (no input amounts in logs or problem details) and a test that the module makes no outbound network calls (FR-018) in `backend/tests/integration/health/test_logging_and_egress.py`
- [ ] T073 [P] Add performance tests for the plan's targets (current score under 1 s, 12-month history under 500 ms, settings save and recompute under 1 s) on the representative fixture, with the timeout estimated from a small first run, in `backend/tests/performance/health/test_health_performance.py`
- [ ] T074 Run the SC-005 usability check (at least 5 participants name the weakest component and why within 30 seconds; 90% succeed) and record results in `specs/013-financial-health-score/validation-results.md`
- [ ] T075 Run the full quickstart with the real net worth dashboard bound (after `010` ships), and bind each real provider adapter as its feature lands (`EssentialSpendPort` to `005` first), in `backend/pfm/health/infrastructure/adapters/`
- [ ] T076 [P] Expose the `health.application` summary for the dashboard tile (the tile itself is rendered by `010`) and confirm `010` consumes it, in `backend/pfm/health/application/summary.py`

---

## Dependencies and order

- Phase 1 → Phase 2 → stories. US1 first (MVP); US2 extends US1's scoring service; US3 needs only
  Phase 2 (T015 creates the first settings version lazily, so US4 can use it before US3 adds
  editing); US5 needs US1.
- Story order: US1 → US2 → US3 → US4 → US5 (US3 and US5 can run in parallel after US1/US2).
- Within a story: tests, then domain, then application, then API, then frontend.

## Parallel examples

- Phase 2: T005, T006, T009, T010 in parallel; T013 and T019 after models.
- US1: T020–T024 tests together; T025 and T026 together; T031 and T032 together.
- US3 and US5 can proceed in parallel by different people after US2.

## Implementation strategy

1. **MVP**: Phases 1–3 (US1): a working, explainable score from fakes or real providers.
2. Add US2 (unknown, partial, stale) before showing the score to anyone: it is also P1, and a score
   that treats unknowns as zero would break Principle VI.
3. Then US3 (settings), US4 (history), US5 (gaps), and Polish.
