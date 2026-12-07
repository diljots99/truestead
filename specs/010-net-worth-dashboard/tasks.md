---

description: "Task list for F07 Net Worth Dashboard"
---

# Tasks: Net Worth Dashboard (F07)

**Input**: Design documents from `specs/010-net-worth-dashboard/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory; the arithmetic is written
test-first and the coverage gate is 100% line and branch. In every phase, write the test tasks first
and confirm they fail before you implement.

**Organization**: Tasks are grouped by user story (US1–US8 from spec.md). Stories US1–US5 are P1, US6
and US7 are P2, US8 is P3.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US8).
- Field constraints are cited as `data-model.md Entity.field`. The data model is the source of truth.

## Path Conventions

- Backend: `backend/pfm/networth/{domain,application,infrastructure,api}/`, shared ports in
  `backend/pfm/common/`
- Backend tests: `backend/tests/{unit,property,integration,contract,isolation,acceptance,performance}/networth/`
- Frontend: `frontend/src/` and `frontend/tests/`
- Fixtures: `tests/fixtures/anonymised/f07/`

## Before you start: prerequisites from earlier features

- F01 and F02 are implemented far enough to post entries, hold shares and report statement coverage
  (F02 stories US1, US2 and the coverage map).
- Cards, loans, investments, obligations and forecast are **not** required: tests use fake
  contributors. Real ones register later (plan, "Extensions to earlier features").
- Open questions: Q2–Q9 are resolved (owner decision 2 Dec 2026: accept plan default). Q1 (member
  attribution of income and expense) is still open and uses its stated default; a different answer
  reopens only the member-view income, expense and savings tasks (T015, T011, T058).

---

## Phase 1: Setup

- [X] T001 Create the `backend/pfm/networth/` package with `domain/`, `application/`, `infrastructure/`, `api/` and register it in Django settings and URL routes (`/api/v1/dashboard`)
- [X] T002 [P] Extend `.importlinter` so `pfm.networth` may import only `pfm.common` and the `identity`, `audit` and `ledger` application layers, and so no source module imports `pfm.networth`
- [X] T003 [P] Create fixture directory `tests/fixtures/anonymised/f07/` with a README describing the households, hand-computed totals and the back-dated correction (no real data)
- [ ] T004 [P] Copy `contracts/openapi.yaml` into the schema-drift CI check (alongside the F01 and F02 contracts) and generate the frontend client with `pnpm generate:api`
- [X] T097 [P] Write a hand-over note in `docs/` and add a task line to the specs of the module that will own salary-slip parsing and EPF/NPS contribution records (candidates: F03 ingestion directory 004, F06 investments directory 009) to register a `PayrollContributionSource` (Q2 accepted default); until then contributions are Unknown and the dashboard says so
- [X] T096 [P] Chart library spike (Q6, resolved: the spike decides): compare candidates against the 100% coverage gate, token-only styling and a built-in table view; record the choice and reasons in `research.md` R19 before any chart task starts

---

## Phase 2: Foundational (blocks every user story)

**Goal**: the contributor port, the registry, the ledger read port, the tables and the shared domain
rules every story uses.

- [X] T005 [P] Write failing unit tests for `ValuedItem` invariants (null value iff reason; shares sum to value; liability value positive; cost only on investment kinds) in `backend/tests/unit/networth/test_valued_item.py`
- [X] T006 Implement `ValuedItem`, `SourceRef`, `ShareAmount`, kinds enum and unknown-reason enum in `backend/pfm/common/networth_contract.py`, citing `data-model.md ValuedItem.value_inr`, `ValuedItem.unknown_reason`, `ValuedItem.shares`, `ValuedItem.cost_inr`, `ValuedItem.kind`, `ValuedItem.fact_status`, `ValuedItem.held_in_other_name`, `ValuedItem.native_value`, `ValuedItem.fx_rate`, `ValuedItem.fx_rate_date`, `ValuedItem.missing_months`
- [X] T007 [P] Implement the `NetWorthContributor`, `AccountShareResolver`, `ObligationSource`, `PayrollContributionSource`, `InvestmentFlowSource` and `ForecastHeadlineSource` protocols and their DTOs (`Due`, `PayrollMonth`, `ChangeRef`, `CoverageDeclaration`, `ForecastHeadline`) in `backend/pfm/common/networth_contract.py`
- [X] T008 [P] Write failing tests for the registry (register, duplicate refused, absent source returns none) in `backend/tests/unit/networth/test_registry.py`
- [X] T009 Implement `backend/pfm/common/registry.py` and call its registration from each module's `AppConfig.ready()` pattern
- [X] T010 [P] Write failing integration tests for the ledger `reporting_port` (grouped period totals by month and responsibility/legal basis, `balances_as_of_many`, `entries_changed_since`) on real PostgreSQL in `backend/tests/integration/networth/test_reporting_port.py`
- [X] T011 Implement `backend/pfm/ledger/application/reporting_port.py` (read-only, tenant-scoped, one grouped query per call; `period_totals` groups by month, category group and cash-side ledger account and knows no shares, per research R10; share attribution happens in `networth` through `AccountShareResolver`)
- [X] T012 [P] Write failing integration tests for `DashboardShare` and `DashboardViewMark` (RLS, append-only trigger, one active grant per pair, unique view mark) plus a schema-scan test that no `networth` table has a money or amount column (FR-024) in `backend/tests/integration/networth/test_tables.py`
- [X] T013 Implement models and migration with RLS, append-only trigger and constraint trigger in `backend/pfm/networth/infrastructure/models.py` and `migrations/0001_initial.py`, citing `data-model.md DashboardShare.event`, `DashboardShare.grantee_person_id`, `DashboardViewMark.view_key`
- [X] T014 [P] Implement the accounts contributor for bank, cash, wallet and deposit accounts (items with shares as of the date, freshness fields including `missing_months`, coverage declaration, and the `AccountShareResolver` implementation; foreign-currency items carry native value, rate and date, and a missing rate gives an Unknown item with reason `no_exchange_rate`) in `backend/pfm/accounts/application/networth_adapter.py`, with integration tests including the foreign-currency cases in `backend/tests/integration/accounts/test_networth_adapter.py`
- [X] T015 [P] Implement scope and basis resolution (owner chooses; member forced to own scope, 403 `not_visible`) in `backend/pfm/networth/domain/scope.py` with unit tests, citing `data-model.md DashboardView.scope` and `DashboardView.basis`
- [X] T016 [P] Create fake contributors and sources (items, share resolver, dues, payroll, flows, forecast) for tests in `backend/tests/fakes/networth.py` (added to the plan's source tree)
- [X] T017 [P] Add the DRF base view with `Cache-Control: private, no-store`, tenant context and the `REPEATABLE READ` read-only transaction helper in `backend/pfm/networth/api/base.py`

**Checkpoint**: contributors can register and the dashboard can read consistent, tenant-scoped data.

---

## Phase 3: User Story 1 — assets, liabilities, net worth (P1) 🎯 MVP

**Goal**: totals and breakdown by type, as of a date, with drill-down.

**Independent test**: seed the spec's worked amounts; assets ₹14,90,000.00, liabilities ₹34,03,000.00,
net worth −₹19,13,000.00; each line opens its items and transactions (quickstart scenario 1).

- [X] T018 [P] [US1] Write failing property tests: net worth = assets − liabilities; per-person shares sum to totals on both bases; legal and responsibility views both recompute in `backend/tests/property/networth/test_balance_sheet.py`
- [X] T019 [P] [US1] Write failing unit test for the worked example in the spec (acceptance scenario 1) in `backend/tests/unit/networth/test_balance_sheet_example.py`
- [X] T020 [P] [US1] Write failing contract tests for `/dashboard/balance-sheet` and `/dashboard/lines/{lineKey}` against `contracts/openapi.yaml` in `backend/tests/contract/test_networth_balance_sheet.py`
- [X] T021 [P] [US1] Implement the kind-to-line table and `BalanceSheet`/`BalanceSheetLine` aggregation (two levels, cost beside value, oldest and newest valuation date) in `backend/pfm/networth/domain/balance_sheet.py`
- [X] T022 [US1] Implement the `balance_sheet` and `line_items` application services (call contributors, apply scope and basis, mark `held_in_other_name`) in `backend/pfm/networth/application/balance_sheet.py`
- [X] T023 [US1] Implement `GET /dashboard/balance-sheet` and `GET /dashboard/lines/{lineKey}` views, serializers and routes in `backend/pfm/networth/api/balance_sheet.py`
- [X] T024 [P] [US1] Write failing isolation tests (other tenant 404; member requesting household 403; member sees only own share) in `backend/tests/isolation/networth/test_balance_sheet_isolation.py`
- [X] T025 [P] [US1] Build `FigureCard`, a minimal home screen with the "What you own", "What you owe" and "Net worth" cards (US7 later adds the remaining tiles), and the balance-sheet page with line drill-down (Card, Table, Money, Tabs) in `frontend/src/components/dashboard/FigureCard.tsx`, `frontend/src/app/page.tsx` and `frontend/src/app/net-worth/page.tsx`, with component tests
- [X] T026 [P] [US1] Add the scope, basis and "As of" controls (Select, date picker) to the topbar in `frontend/src/components/dashboard/DashboardControls.tsx`
- [ ] T027 [US1] Playwright test for scenario 1 (including negative net worth, basis switch, member scope, and phone and desktop viewports for FR-023) in `frontend/tests/e2e/dashboard-balance-sheet.spec.ts`

**Checkpoint**: MVP — the owner sees what they own, what they owe and net worth.

---

## Phase 4: User Story 2 — unknowns listed, never zero (P1)

**Goal**: unknown items are excluded from totals, counted and explained.

**Independent test**: scenario 2 — three unknown items appear with reasons; totals say they exclude
them; resolving one moves it into the totals.

- [X] T028 [P] [US2] Write failing property test: no null-valued item ever enters a total; `excludes_*` equals the count of unknown items; plus unit tests for a stale price (valued at latest and flagged; none → unknown) and a member with no records ("nothing recorded", not zero net worth) in `backend/tests/property/networth/test_unknowns.py`
- [X] T029 [P] [US2] Write failing contract test for `/dashboard/unknowns` in `backend/tests/contract/test_networth_unknowns.py`
- [X] T030 [US2] Implement unknown handling (exclusion, `excludes_assets`/`excludes_liabilities`, `complete`, reason messages and fix links, `source_unavailable` for a failing contributor) in `backend/pfm/networth/domain/unknowns.py`, citing `data-model.md ValuedItem.unknown_reason`
- [X] T031 [US2] Implement `GET /dashboard/unknowns` and include `unknown_items` in the balance sheet in `backend/pfm/networth/api/unknowns.py`
- [X] T032 [P] [US2] Build `UnknownPanel` ("Not counted yet", with "everything is valued" empty state) and the "excludes N items" wording on totals in `frontend/src/components/dashboard/UnknownPanel.tsx`, with component tests
- [ ] T033 [US2] Playwright test for scenario 2 in `frontend/tests/e2e/dashboard-unknowns.spec.ts`

---

## Phase 5: User Story 3 — how current and how proven (P1)

**Goal**: status split per headline, stale accounts, "complete to" date.

**Independent test**: scenario 3.

- [X] T034 [P] [US3] Write failing unit and property tests for the status split (absolute values, assets and liabilities separately, `estimated` flag, unknown counted by item) in `backend/tests/unit/networth/test_status_split.py`
- [X] T035 [P] [US3] Write failing unit tests for freshness (35-day rule, missing month, "complete to" last month-end, accounts without statements not stale) in `backend/tests/unit/networth/test_freshness.py`
- [X] T036 [P] [US3] Write failing contract test for `/dashboard/freshness` in `backend/tests/contract/test_networth_freshness.py`
- [X] T037 [US3] Implement the status split in `backend/pfm/networth/domain/status_split.py` and attach it to balance-sheet lines and totals
- [X] T038 [US3] Implement freshness in `backend/pfm/networth/domain/freshness.py` using `ValuedItem.last_reconciled_through` and `ValuedItem.missing_months` and the per-tenant staleness setting (default 35 days), citing `data-model.md ValuedItem.last_reconciled_through`, `ValuedItem.missing_months` and `Freshness.stale_after_days`
- [X] T039 [US3] Implement `GET /dashboard/freshness` and add the staleness threshold to tenant settings in `backend/pfm/networth/api/freshness.py`, citing `data-model.md Freshness.stale_after_days` and `Freshness.complete_to`
- [X] T040 [P] [US3] Build `StatusMixBar` (all states per plan) in `frontend/src/components/dashboard/StatusMixBar.tsx` and wire the Freshness line and stale-accounts list with component tests
- [ ] T041 [US3] Playwright test for scenario 3 in `frontend/tests/e2e/dashboard-freshness.spec.ts`

---

## Phase 6: User Story 4 — available money (P1)

**Goal**: three tiers and "available after dues".

**Independent test**: scenario 4.

- [X] T042 [P] [US4] Write failing table-driven unit tests for the kind-to-tier rules (pledged gold, SGB before and after maturity, liquid funds, EPF/PPF/NPS) in `backend/tests/unit/networth/test_liquidity_tiers.py`
- [X] T043 [P] [US4] Write failing unit tests for available-after-dues (known dues only, unknown-amount dues named, billed card dues included, unbilled as note, 30-day window) in `backend/tests/unit/networth/test_available_after_dues.py`
- [X] T044 [P] [US4] Write failing contract test for `/dashboard/liquidity` in `backend/tests/contract/test_networth_liquidity.py`
- [X] T045 [US4] Implement tiers in `backend/pfm/networth/domain/liquidity.py`, citing `data-model.md ValuedItem.kind`, `ValuedItem.pledged`, `ValuedItem.maturity_date`
- [X] T046 [US4] Implement the `liquidity` application service (calls `ObligationSource.dues`, responsibility-share counting of someone else's account) in `backend/pfm/networth/application/liquidity.py`
- [X] T047 [US4] Implement `GET /dashboard/liquidity` in `backend/pfm/networth/api/liquidity.py`
- [X] T048 [P] [US4] Build the "Available now" card and liquidity page with dues list (Card, Table, Alert) in `frontend/src/app/net-worth/liquidity/page.tsx` with component tests
- [ ] T049 [US4] Playwright test for scenario 4 in `frontend/tests/e2e/dashboard-liquidity.spec.ts`

---

## Phase 7: User Story 5 — how much am I saving (P1)

**Goal**: monthly income, expenses, savings rate, where savings went, EPF/NPS handling.

**Independent test**: scenarios 5 and 6.

- [X] T050 [P] [US5] Write failing property tests: transfers, card payments, loan principal and investment purchases never reach income or expense (generated entries) in `backend/tests/property/networth/test_no_double_counting.py`
- [X] T051 [P] [US5] Write failing unit tests for the savings arithmetic (30.0% example, zero or negative income not applicable, month-to-date, rounding at 4 places `ROUND_HALF_UP`) in `backend/tests/unit/networth/test_savings.py`
- [X] T052 [P] [US5] Write failing unit tests for payroll contributions (EPF/NPS counted, EPS separate, missing month Unknown and named, take-home-only rate) in `backend/tests/unit/networth/test_payroll.py`
- [X] T053 [P] [US5] Write failing unit tests for "where it went" and difference causes (never plugged into another line) in `backend/tests/unit/networth/test_where_it_went.py`
- [X] T054 [P] [US5] Write failing contract tests for `/dashboard/cash-flow` and `/dashboard/cash-flow/{month}` in `backend/tests/contract/test_networth_cash_flow.py`
- [X] T055 [US5] Implement the single savings-rate function and cash-flow arithmetic in `backend/pfm/networth/domain/cash_flow.py`, citing `data-model.md PeriodCashFlow.savings_rate` and `PeriodCashFlow.savings_rate_take_home_only`
- [X] T056 [US5] Implement payroll contribution handling in `backend/pfm/networth/domain/payroll.py`, citing `data-model.md PeriodCashFlow.contributions` and `PeriodCashFlow.unknown_contribution_months`
- [X] T057 [US5] Implement "where it went" and difference causes in `backend/pfm/networth/domain/where_it_went.py`
- [X] T058 [US5] Implement the `cash_flow` application service (ledger `period_totals`, `AccountShareResolver` attribution and the shared allocator, `InvestmentFlowSource`, uncategorised total and triage link) in `backend/pfm/networth/application/cash_flow.py`
- [X] T059 [US5] Implement `GET /dashboard/cash-flow` and `GET /dashboard/cash-flow/{month}` (range limit 120 months) in `backend/pfm/networth/api/cash_flow.py`
- [X] T060 [P] [US5] Build the savings card, 12-month trend table and month-detail page in `frontend/src/app/cash-flow/` with component tests
- [X] T061 [P] [US5] Build `TrendChart` (all states, mandatory Table view, direct labels, no dual axis) in `frontend/src/components/dashboard/TrendChart.tsx`; use the library chosen in T096
- [ ] T062 [US5] Playwright test for scenarios 5 and 6 in `frontend/tests/e2e/dashboard-cash-flow.spec.ts`

---

## Phase 8: User Story 6 — history and what changed (P2)

**Goal**: month, quarter and year points; exact change explanation; incomplete periods.

**Independent test**: scenario 7.

- [X] T063 [P] [US6] Write failing property test: for any generated month the explanation parts sum to the change and `check` is zero in `backend/tests/property/networth/test_change_explanation.py`
- [X] T064 [P] [US6] Write failing unit tests for history (point equals a fresh as-of computation, quarter and year use last month-end, account starting later marks earlier months incomplete, a date before any fact shows "nothing recorded") in `backend/tests/unit/networth/test_history.py`
- [X] T065 [P] [US6] Write failing contract tests for `/dashboard/history` and `/dashboard/history/explanation` in `backend/tests/contract/test_networth_history.py`
- [X] T066 [US6] Implement history in `backend/pfm/networth/domain/history.py` (batch `positions(as_of_dates)`, incompleteness)
- [X] T067 [US6] Implement the change explanation (remainder as "other", itemised causes) in `backend/pfm/networth/domain/change_explanation.py`, citing `data-model.md ChangeExplanation.check` and `ChangeExplanation.other_changes`
- [X] T068 [US6] Implement the `history` application service and `GET /dashboard/history`, `GET /dashboard/history/explanation` in `backend/pfm/networth/application/history.py` and `backend/pfm/networth/api/history.py`
- [X] T069 [P] [US6] Build the history page with `TrendChart`, granularity switch and explanation Drawer in `frontend/src/app/net-worth/history/page.tsx`
- [ ] T070 [US6] Playwright test for scenario 7 in `frontend/tests/e2e/dashboard-history.spec.ts`

---

## Phase 9: User Story 7 — any past date (P2)

**Goal**: reproducible past-date views with change flags and locked-period marking.

**Independent test**: scenario 8.

- [X] T071 [P] [US7] Write failing property test: equal parameters and no new facts give equal bodies apart from `generated_at`; shares resolve as of the date in `backend/tests/property/networth/test_reproducibility.py`
- [X] T072 [P] [US7] Write failing integration tests for `changed_since` across ledger and contributors and for view-mark upsert in `backend/tests/integration/networth/test_changed_since.py`
- [X] T073 [P] [US7] Write failing contract test for `GET /dashboard` including `as_of`, `mark_viewed`, 422 `future_as_of` in `backend/tests/contract/test_networth_dashboard.py`
- [X] T074 [US7] Implement view marks and the changed-since-viewed lookup in `backend/pfm/networth/application/view_marks.py`, citing `data-model.md DashboardViewMark.view_key` and `DashboardViewMark.viewed_at`
- [X] T075 [US7] Implement the composed dashboard service (contributors called sequentially in one read-only `REPEATABLE READ` transaction on one connection, per research R18, with an integration test that a posting interleaved mid-read is not seen, hides forecast on past dates, sets `locked_through`, `not_yet_tracked` from registry gaps) in `backend/pfm/networth/application/dashboard.py`
- [X] T076 [US7] Implement `GET /dashboard` in `backend/pfm/networth/api/dashboard.py`
- [X] T077 [P] [US7] Extend the home screen from T025 to the full `design-system/patterns.md` template 1 (available now, saved this month, history chart, unknowns, needs attention), the past-date banner, locked label, "changed since last viewed" note and "Not yet tracked" footer in `frontend/src/app/page.tsx`
- [ ] T078 [US7] Playwright test for scenarios 8 and 12 in `frontend/tests/e2e/dashboard-past-date.spec.ts`

---

## Phase 10: User Story 8 — the six-month question (P3)

**Goal**: forecast tile as a labelled projection, or "not yet available".

**Independent test**: scenario 9.

- [X] T079 [P] [US8] Write failing unit and contract tests for the forecast tile (none registered; registered; hidden on past dates; never in totals) in `backend/tests/unit/networth/test_forecast_tile.py` and `backend/tests/contract/test_networth_forecast.py`
- [X] T080 [US8] Implement the forecast tile service and `GET /dashboard/forecast-tile` in `backend/pfm/networth/application/forecast.py` and `backend/pfm/networth/api/forecast.py`, citing `data-model.md ForecastTile.reason`
- [X] T081 [P] [US8] Build `ProjectionFrame` (all states) and the "In six months" tile in `frontend/src/components/dashboard/ProjectionFrame.tsx`
- [ ] T082 [US8] Playwright test for scenario 9 in `frontend/tests/e2e/dashboard-forecast.spec.ts`

---

## Phase 11: Members and sharing (cross-story, FR-011a)

**Goal**: member views and shared headline totals (FR-011a). FR-011a has no user story of its own in `spec.md`; these tasks carry `[US1]` because they extend US1's scope behaviour, and they run after US1 (they do not depend on US2–US8). They are placed late only to keep the P1 stories first.

**Independent test**: scenario 10.

- [X] T083 [P] [US1] Write failing contract tests for `/dashboard/shares`, `/dashboard/shares/{shareId}/withdraw`, `/dashboard/shared-with-me` (`SharedHeadline` has no items or links) in `backend/tests/contract/test_networth_sharing.py`
- [X] T084 [P] [US1] Write failing isolation tests (withdrawn share unreadable at once, non-owner cannot grant, no drill-down in shared response, cross-tenant 404) in `backend/tests/isolation/networth/test_sharing_isolation.py`
- [X] T085 [US1] Implement sharing services (grant by the owner only, withdraw, list, shared headline from household scope on owner's basis, citing `data-model.md DashboardShare.grantor_person_id`, `DashboardShare.grantee_person_id` and `DashboardShare.event`) with audit records `dashboard.share_granted` and `dashboard.share_withdrawn` in `backend/pfm/networth/application/sharing.py`
- [X] T086 [US1] Implement the sharing endpoints in `backend/pfm/networth/api/sharing.py`
- [X] T087 [P] [US1] Build the owner sharing settings page and the "shared with me" cards in `frontend/src/app/settings/sharing/page.tsx`
- [ ] T088 [US1] Playwright test for scenario 10 in `frontend/tests/e2e/dashboard-sharing.spec.ts`

---

## Phase 12: Polish and cross-cutting

- [X] T089 [P] Build the 5-year, about 20,000-line benchmark fixture and the SC-007 performance test (10 runs, p95: dashboard under 3 s, past date under 5 s) in `backend/tests/performance/networth/test_dashboard_speed.py`; if missed, implement the derived cache from research R3
- [X] T090 [P] Add the nightly Celery job deleting view marks older than 24 months in `backend/pfm/networth/infrastructure/tasks.py` with tests
- [X] T091 [P] Add per-user rate limiting for dashboard endpoints and a schema scan test that no response carries a full account number in `backend/tests/contract/test_networth_no_identifiers.py`
- [X] T092 [P] Add a SC-001 usability check script and a note in `docs/` describing the 10-second, 5-participant test (manual)
- [ ] T093 [P] Run axe in light and dark mode, and phone and desktop viewports (FR-023), on every new screen; assert every projection renders inside `ProjectionFrame` with the "Estimate" label (SC-008); tick the `DESIGN_RULES.md` pre-ship checklist in `frontend/tests/e2e/dashboard-a11y.spec.ts`
- [ ] T094 Verify the 100% line and branch coverage gate and import-linter contracts for `pfm.networth`; run all quickstart scenarios (1–12)
- [X] T095 Update `docs/roadmap.md` status for F07, record the answer to Q1 in `plan.md` when the owner gives it, and list the F01 and F02 changes (`reporting_port`, accounts adapter, share resolver) in the PR description as cross-feature changes

---

## Dependencies and order

- Phase 1 (including T096, which must finish before T061) → Phase 2 → all stories. Phase 11 (sharing) needs US1.
- US1 is the MVP. US2 and US3 extend the balance sheet (both need US1's aggregation). US4 needs
  Phase 2 only plus the ObligationSource port. US5 needs the ledger port only. US6 needs US1 and US5.
  US7 composes US1–US5 into `GET /dashboard`. US8 needs US7's composition.
- Within a story: tests, then domain, then application, then API, then frontend, then Playwright.

## Parallel examples

- Phase 2: T005, T008, T010, T012, T014, T015, T016, T017 touch different files.
- After Phase 2: US1, US4 and US5 can proceed in parallel by different people.
- Within US5: T050–T054 (tests) in parallel, then T060 and T061 (frontend) in parallel.

## Implementation strategy

- **MVP**: Phases 1, 2 and 3 (US1): a minimal home screen and the balance sheet with drill-down. Add US2 and US3 next, since
  the spec treats unknowns and verification as part of trusting the numbers (all three are P1).
- **Increment 2**: US4 and US5 (available money and savings), still P1.
- **Increment 3**: US7 (home screen composition and past dates), then US6.
- **Last**: US8 (forecast tile), sharing (Phase 11), polish.

## Format validation

All tasks use `- [ ] Txxx [P?] [USn?] description with file path`. Setup, Foundational and Polish
tasks carry no story label.

## Cross-feature note from F13 (EMI optimizer)

F13 (`specs/015-emi-optimizer`, Q7) wants liquidity tier amounts, notice days, penalties and the asset-type breakdown from this feature's public interface.
