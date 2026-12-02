---

description: "Task list for F13 EMI Optimizer"
---

# Tasks: EMI Optimizer

**Input**: Design documents from `specs/015-emi-optimizer/` (plan.md, spec.md, research.md, data-model.md, contracts/openapi.yaml, quickstart.md)

**Prerequisites**: F01 foundations (tenancy, audit, money, API conventions). Upstream features are consumed through ports with owner-entered fallbacks (plan, "Dependencies on other features"), so F13 does not wait for F05/F07/F08/F10/F11/F12/F14/F19; F05's simulator contract (plan Q1) is faked in tests until F05 exists.

**Tests**: Mandatory (Constitution Principle IX, 100% line and branch). Within each story, test tasks come first and must fail before the implementation.

**Format**: `- [ ] [ID] [P?] [Story] Description with file path`. `[P]` = different files, no dependency on an incomplete task. Paths are relative to the repository root. Field citations read `data-model.md` `Entity.field`.

**Decisions**: the owner accepted the plan default for every question Q1–Q13 on 2 Dec 2026 (plan.md, "Decisions on open questions"). No task is blocked on an owner answer.

## Phase 1: Setup

- [ ] T001 Create module skeleton `backend/pfm/optimizer/{domain,application,infrastructure,api}/` with `__init__.py`, app registration in settings, and empty `backend/tests/{unit,property,integration,acceptance}/optimizer/` packages
- [ ] T002 [P] Add import-linter contracts in the F01 import-linter config (`backend/.importlinter` unless F01 placed it elsewhere): `optimizer.domain` imports only `pfm.common`; `optimizer` imports other modules only via their `application` packages and only inside `optimizer/infrastructure/adapters/`; no module imports `optimizer` internals
- [ ] T003 [P] Add a lint rule rejecting `float`, `FloatField` and JS `number` money arithmetic in `backend/pfm/optimizer/` and `frontend/src/components/optimizer/` (extend the existing money lint config)
- [ ] T004 [P] Create frontend route stubs `frontend/src/app/optimizer/page.tsx`, `frontend/src/app/optimizer/plans/[id]/page.tsx`, `frontend/src/app/optimizer/analyses/page.tsx`, `frontend/src/app/optimizer/settings/page.tsx` and folder `frontend/src/components/optimizer/`
- [ ] T005 [P] Create synthetic fixtures `tests/fixtures/anonymised/f13/household.json` (four loans, card revolving balance, zero-interest private loan, liquidity, emergency target ₹6,54,690.00, dues ₹95,000.00) and `tests/fixtures/anonymised/f13/expected.json` with hand-computed results from the spec and quickstart.md
- [ ] T006 Implement management command `load_f13_fixtures --sample` in `backend/pfm/optimizer/infrastructure/management/commands/load_f13_fixtures.py` loading `tests/fixtures/anonymised/f13/household.json` through the fakes/fallbacks (used by quickstart.md)

## Phase 2: Foundational (blocks all stories)

- [ ] T007 Write domain value objects as frozen dataclasses in `backend/pfm/optimizer/domain/model.py` for `InputSnapshot`, `LoanState`, `EvaluationRequest`, `Result`, `CapacityResult`, `LoanCostProfile`, `StrategyResult` per data-model.md "Value objects"; unknown is `None` plus status and reason, money is `Decimal`
- [ ] T008 [P] Property test in `backend/tests/property/optimizer/test_model_json.py`: snapshot/request/result round-trip through canonical JSON of decimal strings, no JSON number used for money, byte-identical output for equal inputs (R12)
- [ ] T009 Implement canonical JSON serialisation and `inputs_hash` (SHA-256) in `backend/pfm/optimizer/domain/model.py` (loans sorted by id, ISO dates, decimal strings)
- [ ] T010 Define ports in `backend/pfm/optimizer/application/ports.py`: `LoanSimulator`, `LoanBook`, `CardBalances`, `EmergencyTarget`, `GrowthRates`, `LiquidityTiers`, `DueAmounts`, `ForecastLowPath`, `DebtHealth`, `TaxContext`, `Reminders` (R2)
- [ ] T011 Create test fakes for all ports plus a reference amortiser used only in tests in `backend/tests/unit/optimizer/fakes.py` (plan Q1)
- [ ] T012 Create migration `backend/pfm/optimizer/infrastructure/migrations/0001_initial.py` for `optimizer_tax_input`, `optimizer_settings`, `optimizer_analysis`, `optimizer_analysis_state`, `prepayment_plan`, `prepayment_plan_item` with `tenant_id NOT NULL`, RLS policy, CHECKs from data-model.md "Indexes and constraints", and the append-only trigger on `optimizer_analysis`
- [ ] T013 [P] Implement models and tenant-scoped managers in `backend/pfm/optimizer/infrastructure/models.py` (cite data-model.md `OptimizerTaxInput.marginal_rate`, `OptimizerSettings.objective_ranking`, `OptimizerAnalysis.inputs_hash`, `PrepaymentPlan.status`, `PrepaymentPlanItem.planned_amount`, `PrepaymentPlanItem.option`, `OptimizerTaxInput.person_id`, `OptimizerTaxInput.note`, `OptimizerAnalysis.as_of`, `OptimizerAnalysis.flags`, `PrepaymentPlan.remind`, `PrepaymentPlan.note`, `PrepaymentPlan.closed_at`, `PrepaymentPlanItem.loan_id`, `PrepaymentPlanItem.reminder_id`)
- [ ] T014 [P] Integration test in `backend/tests/integration/optimizer/test_schema.py`: RLS fail-closed, append-only trigger rejects update/delete of `optimizer_analysis`, CHECKs reject invalid ranking, weights not summing to 1, `planned_amount <= 0`
- [ ] T015 Implement fallback adapters in `backend/pfm/optimizer/infrastructure/fallbacks.py` returning owner-entered or `unavailable` values with status for the ports that have a fallback in plan.md "Dependencies on other features" (`CardBalances`, `EmergencyTarget`, `GrowthRates`, `LiquidityTiers`, `DueAmounts`, `ForecastLowPath`, `DebtHealth`, `TaxContext`); `LoanSimulator` and `LoanBook` have none and report "Loans are not available yet" until F05 exists (R2, Q1)
- [ ] T016 Implement the real port adapters in `backend/pfm/optimizer/infrastructure/adapters/` (`loan_book.py`, `loan_simulator.py` for F05; `card_balances.py` for F19; `emergency_target.py` for F08; `due_amounts.py` for F10; `forecast_low_path.py` for F11; `tax_context.py` for F14), each calling only the owner module's public `application` layer and selected at start-up when that module is installed, else the fallback from T014
- [ ] T017 Implement `snapshot.build()` in `backend/pfm/optimizer/application/snapshot.py`: the only code calling ports; sets `data_status`, `stale` after 3 months without a reconciled statement, passes unknowns through with reasons (R14)
- [ ] T018 [P] Unit tests for `snapshot.build()` in `backend/tests/unit/optimizer/test_snapshot.py`: stale flag at the 3-month boundary, unknown tax stays unknown, responsibility share applied, legal-view switch, and a port that raises or times out gives that figure `unavailable` with a reason while the rest of the analysis continues (Principle V, no silent failure)
- [ ] T019 Add `ENGINE_VERSION` and an `evaluate()` skeleton in `backend/pfm/optimizer/domain/engine.py` (pure; no clock, I/O or randomness)
- [ ] T020 Wire URLs, auth, tenant and object-level visibility (loans visible through `LoanBook` only) in `backend/pfm/optimizer/api/urls.py` and the root URL conf; add `disclaimer` and `assumptions` response helpers in `backend/pfm/optimizer/api/serializers.py`; money fields use F01's `Money` serializer (amount plus currency INR) and rates use plain decimal strings (contract `Money` and `Rate`)
- [ ] T021 Annotate views for drf-spectacular, export the schema, regenerate the frontend client (`openapi-typescript`/`openapi-fetch`) and add the OpenAPI diff check against `specs/015-emi-optimizer/contracts/openapi.yaml` to CI (Principle VIII)
- [ ] T022 [P] Contract test harness: schemathesis against `specs/015-emi-optimizer/contracts/openapi.yaml` in `backend/tests/contract/test_optimizer_contract.py`, including the assertion that no schema property resembles a payment link or initiation (R13, FR-016)
- [ ] T023 [P] Isolation test scaffold in `backend/tests/isolation/test_optimizer_isolation.py`: cross-household and cross-member checks parametrised over every optimizer endpoint (SC-007)
- [ ] T024 [P] Audit hooks for the events `tax_input.changed`, `settings.changed`, `analysis.saved`, `analysis.deleted`, `analysis.restored`, `plan.created`, `plan.item_edited`, `plan.status_changed` and `plan.reminders_toggled` in `backend/pfm/optimizer/application/audit.py` using `pfm.audit.application`

**Checkpoint**: skeleton, schema, ports, snapshot and test harness ready.

## Phase 3: User Story 1 - How much can I safely prepay? (P1) MVP

**Goal**: Capacity with every part, the forecast bound, limiting date and over-capacity breach.

**Independent Test**: ₹9,50,000.00 − ₹6,54,690.00 − ₹95,000.00 = ₹2,00,310.00; a forecast dip reduces it and names the limiting date.

- [ ] T025 [P] [US1] Golden and edge unit tests in `backend/tests/unit/optimizer/test_capacity.py`: ₹2,00,310.00 case; forecast dip reduces capacity with limiting date; computed emergency target flagged `confirm_needed`; capacity ≤ 0 gives zero with `shortfall`; amount above capacity returns `breach`; forecast unchecked gives `forecast_capacity` unknown
- [ ] T026 [P] [US1] Hypothesis property test in `backend/tests/property/optimizer/test_capacity_props.py`: prepaying exactly `capacity` never takes any low-path balance below its minimum; capacity monotone in available money
- [ ] T027 [US1] Implement `capacity()` in `backend/pfm/optimizer/domain/capacity.py` (R4: tier capacity, forecast bound as min of `L_t − M_t`, limiting date, shortfall, breach; cash needed includes charge, Q2)
- [ ] T028 [US1] Implement the `GET /optimizer/capacity` use case in `backend/pfm/optimizer/application/capacity.py` and its view in `backend/pfm/optimizer/api/views.py` with `source_account_ids` and `amount` parameters
- [ ] T029 [P] [US1] API test in `backend/tests/integration/optimizer/test_capacity_api.py` for quickstart scenarios 1–5
- [ ] T030 [P] [US1] Build `CapacityBreakdown` composition (Card, Money, FactStatusBadge, Freshness line) in `frontend/src/components/optimizer/CapacityBreakdown.tsx` showing the four parts, limiting date and the "no prepayment possible" message
- [ ] T031 [US1] Compose the capacity section in `frontend/src/app/optimizer/page.tsx` using the generated API client; component test `frontend/src/components/optimizer/CapacityBreakdown.test.tsx` and Playwright check `frontend/e2e/optimizer-capacity.spec.ts` (axe light and dark, keyboard)

**Checkpoint**: US1 shippable alone (MVP).

## Phase 4: User Story 2 - See each loan's true cost (P1)

**Goal**: Cost profile per loan and card balance: nominal and effective rate, charge with GST, restrictions, eligibility, net saving per ₹1.

**Independent Test**: effective rates 5.95%, 13.5%, 15%, 9%; charge 2.36%; lock-in marked not eligible with date.

- [ ] T032 [P] [US2] Unit tests `backend/tests/unit/optimizer/test_tax_effect.py`: old regime 8.50% × (1 − 0.30) = 5.95%; interest above the limit gets no benefit on the marginal part; new regime equals nominal; unknown marginal rate applies no tax effect and says so
- [ ] T033 [P] [US2] Unit tests `backend/tests/unit/optimizer/test_cost.py`: 2% + 18% GST = 2.36% netted from saving; lock-in, minimum amount and max-per-year ineligibility with `eligible_from`; zero-interest loan 0% and last; card revolving listed; joint loan with unknown share shows nominal with a note; all loans ineligible gives "no eligible loan" with the date the first becomes eligible; an amount below every loan's minimum is shown as not usable for prepayment
- [ ] T034 [US2] Implement per-financial-year tax effect in `backend/pfm/optimizer/domain/tax_effect.py` (R5), reading limits from `TaxContext`; cite data-model.md `TaxLimitSet.annual_limit`, `TaxLimitSet.regime`, `TaxLimitSet.head` and `OptimizerTaxInput.marginal_rate`
- [ ] T035 [US2] Add interim limits file `backend/pfm/optimizer/domain/reference/tax_limits_v1.json` (24(b), assessment year 2027-28, source-cited) and its loader (Q11)
- [ ] T036 [US2] Implement the `LoanCostProfile` builder, eligibility and net saving per ₹1 in `backend/pfm/optimizer/domain/cost.py`, calling `LoanSimulator` for amortisation (R3); no amortisation formula in this module
- [ ] T037 [US2] Implement the `TaxContext` fallback reading `optimizer_tax_input` and the `GET/PUT /optimizer/tax-inputs` use cases in `backend/pfm/optimizer/application/settings.py` (cite data-model.md `OptimizerTaxInput.regime`, `OptimizerTaxInput.remaining_80c`, `OptimizerTaxInput.assessment_year`, `OptimizerTaxInput.person_id`, `OptimizerTaxInput.note`); answers 409 when F14 supersedes, as the contract and data-model.md state; audit changes
- [ ] T038 [US2] Implement 80C handling in `backend/pfm/optimizer/domain/tax_effect.py`: shown only when remaining 80C is known, otherwise status unknown (FR-005)
- [ ] T039 [US2] Implement the `GET /optimizer/loan-costs` use case in `backend/pfm/optimizer/application/costs.py` and its view, including `include_legal_view` and stale flags
- [ ] T040 [P] [US2] API and acceptance tests `backend/tests/integration/optimizer/test_loan_costs_api.py` for quickstart scenarios 6–9 and 21–22
- [ ] T041 [P] [US2] Build `LoanCostTable` (Table, Badge, FactStatusBadge, Money) in `frontend/src/components/optimizer/LoanCostTable.tsx` with "Unknown: …" reasons and eligibility text; test file alongside
- [ ] T042 [P] [US2] Build the tax-input form in `frontend/src/app/optimizer/settings/page.tsx` (React Hook Form + Zod; marginal rate entered as percent, stored as a fraction by the API)

## Phase 5: User Story 3 - Which loan first? Compare strategies (P1)

**Goal**: Allocate an amount under avalanche, snowball, owner order and mixed strategies; score on five objectives; ranking; proposal with trade-offs; live adjustment.

**Independent Test**: ₹2,00,000 over four loans: avalanche order, parity with F05, best per objective marked, changing the ranking changes the proposal, identical results on rerun.

- [ ] T043 [P] [US3] Unit tests `backend/tests/unit/optimizer/test_allocate.py`: fill-to-close then carry over; minimum prepayment skip; per-year maximum; permitted options; unallocated reported; charge included in cash needed; all-ineligible and below-every-minimum amounts allocate nothing and report why
- [ ] T044 [P] [US3] Unit tests `backend/tests/unit/optimizer/test_strategies.py`: avalanche order by net saving per ₹1 with tie-breaks (Q3); snowball by outstanding; owner order; mixed k-smallest-then-avalanche; permutations only for ≤ 6 loans and the result says so otherwise
- [ ] T045 [P] [US3] Unit tests `backend/tests/unit/optimizer/test_scoring.py`: min-max normalisation, rank-order centroid weights 0.457/0.257/0.157/0.090/0.040 (Q10), direct weights must sum to 1, tie-break order, "gives up" statements, default ranking
- [ ] T046 [P] [US3] Property tests `backend/tests/property/optimizer/test_engine_props.py`: allocations plus unallocated equal amount; no allocation exceeds a closing amount or restriction; deterministic across runs and processes; single-loan results equal `LoanSimulator`; proposal never worse than any named strategy under the same weights
- [ ] T047 [US3] Implement `allocate()` in `backend/pfm/optimizer/domain/allocate.py` (R6)
- [ ] T048 [US3] Implement the candidate generator in `backend/pfm/optimizer/domain/strategies.py` with memoisation by `(loan, amount, option)` (R7)
- [ ] T049 [US3] Implement objectives, normalisation, rank-to-weight, proposal, best-by-objective and "gives up" in `backend/pfm/optimizer/domain/scoring.py` (R8); liquidity-kept per Q9
- [ ] T050 [US3] Complete `evaluate()` for lump sum in `backend/pfm/optimizer/domain/engine.py` assembling capacity, costs, strategies, proposal, trade-offs and assumptions (liquidity, charges, tax, opportunity cost, rate change, source)
- [ ] T051 [US3] Implement `POST /optimizer/evaluations` in `backend/pfm/optimizer/application/evaluate.py` and its view, including `allocation_override` and `owner_order` (FR-010b)
- [ ] T052 [US3] Implement settings use cases and `GET/PUT /optimizer/settings` in `backend/pfm/optimizer/application/settings.py` (cite data-model.md `OptimizerSettings.objective_ranking`, `OptimizerSettings.objective_weights`, `OptimizerSettings.default_source_account_ids`, `OptimizerSettings.rollover_assumed`)
- [ ] T053 [P] [US3] Golden acceptance tests `backend/tests/acceptance/optimizer/test_strategies_golden.py` using `tests/fixtures/anonymised/f13/expected.json` (SC-001, SC-002), plus a performance test with 10 loans against the 300 ms and 1.5 s budgets with an explicit timeout set from a small-size measurement
- [ ] T054 [P] [US3] Build `ObjectiveRanking` (ordered list, up/down IconButtons, weights switch, `aria-live` updates) in `frontend/src/components/optimizer/ObjectiveRanking.tsx`
- [ ] T055 [P] [US3] Build `StrategyCompare` (side by side, best-per-objective by icon and word, "Suggested" label) in `frontend/src/components/optimizer/StrategyCompare.tsx`
- [ ] T056 [P] [US3] Build `AllocationEditor` (Table, Input per loan, option Select, debounced 300 ms evaluation) in `frontend/src/components/optimizer/AllocationEditor.tsx`
- [ ] T057 [P] [US3] Build `TradeOffList` and `AssumptionsPanel` (Alert, list, disclaimer, no payment control) in `frontend/src/components/optimizer/TradeOffList.tsx` and `frontend/src/components/optimizer/AssumptionsPanel.tsx`
- [ ] T058 [US3] Compose the strategies, ranking, adjust and trade-offs sections in `frontend/src/app/optimizer/page.tsx`; Playwright test `frontend/e2e/optimizer-strategies.spec.ts` (rank change, move ₹50,000, keyboard-only, axe light and dark) the 30-second SC-005 check, and a first-meaningful-screen time under 2 s with 10 loans (plan performance goal)

## Phase 6: User Story 4 - Reduce EMI or reduce tenure? (P2)

**Goal**: Both options per allocated loan with effect on disposable income (F11) and debt component (F12).

**Independent Test**: reduce-tenure shows larger interest saved and new end date; reduce-EMI shows new EMI and disposable-income increase; a disallowed option is hidden with a note.

- [ ] T059 [P] [US4] Unit tests `backend/tests/unit/optimizer/test_options.py`: both options computed; lender-disallowed option omitted with note; F11/F12 unavailable gives `unknown` with reason
- [ ] T060 [US4] Add option policies (all tenure, all EMI, per-loan allowed) to candidate generation in `backend/pfm/optimizer/domain/strategies.py` and per-allocation `new_emi`, `new_payoff_date` in `backend/pfm/optimizer/domain/engine.py`
- [ ] T061 [US4] Implement the `DebtHealth` adapter in `backend/pfm/optimizer/infrastructure/adapters/debt_health.py` and `disposable_income_change`, `debt_component_change` in `backend/pfm/optimizer/domain/engine.py` (pure recompute call, no write)
- [ ] T062 [P] [US4] Show both options and their effects in `frontend/src/components/optimizer/AllocationEditor.tsx` with test additions; Playwright check `frontend/e2e/optimizer-options.spec.ts`

## Phase 7: User Story 5 - Opportunity cost (P2)

**Goal**: Alternative after-tax return (F08 default weighted by where the money sits, or owner override) compared with each loan's effective rate.

**Independent Test**: 5.08% gives home loan +0.87 pp; 6.50% gives −0.55 pp; source labelled; no input uses F08 defaults.

- [ ] T063 [P] [US5] Unit tests `backend/tests/unit/optimizer/test_opportunity.py`: +0.87 and −0.55 pp cases; weighted default by asset type after marginal tax (Q6); owner override label; assumption-not-forecast wording
- [ ] T064 [US5] Implement `backend/pfm/optimizer/domain/opportunity.py` and fill `alternative_difference_pp` in `backend/pfm/optimizer/domain/cost.py`
- [ ] T065 [US5] Implement `GrowthRates` and `LiquidityTiers` adapters and fallbacks in `backend/pfm/optimizer/infrastructure/adapters/growth_rates.py` and `backend/pfm/optimizer/infrastructure/fallbacks.py`; store the override in `OptimizerSettings.default_alternative_return` (cite data-model.md `OptimizerSettings.default_alternative_return`)
- [ ] T066 [P] [US5] Add the alternative-return control and comparison column to `frontend/src/components/optimizer/LoanCostTable.tsx`; component test update

## Phase 8: User Story 6 - Monthly extra payments (P3)

**Goal**: Month-by-month mode with rollover and forecast flags.

**Independent Test**: ₹10,000 monthly extra: per-strategy interest saved and debt-free date, months over the forecast surplus flagged.

- [ ] T067 [P] [US6] Unit tests `backend/tests/unit/optimizer/test_monthly.py`: rollover on and off, loan closes then EMI rolls, charges per extra payment, flagged months, months beyond the forecast "not checked"
- [ ] T068 [US6] Implement `run()` in `backend/pfm/optimizer/domain/monthly.py` (R10) and route `mode=monthly_extra` in `backend/pfm/optimizer/domain/engine.py`; permutations only for n ≤ 5
- [ ] T069 [P] [US6] Acceptance test `backend/tests/acceptance/optimizer/test_monthly_golden.py` for quickstart scenario 17 with a time budget set from a small-size measurement
- [ ] T070 [P] [US6] Add the monthly mode toggle, extra input and flagged-month list to `frontend/src/app/optimizer/page.tsx` and `frontend/src/components/optimizer/StrategyCompare.tsx`; Playwright check

## Phase 9: User Story 7 - Save, revisit, plans (P3)

**Goal**: Save analyses, recompute with diff, delete and restore; save an adjusted allocation as a plan with derived progress and optional F10 reminders.

**Independent Test**: save, record a prepayment in F05, reopen: original unchanged, current reflects the new outstanding, changed inputs listed; a plan item becomes `done`.

- [ ] T071 [P] [US7] Unit tests `backend/tests/unit/optimizer/test_diff.py`: changed outstanding, rate, tax input and capacity parts listed with explanation; engine-version change labelled
- [ ] T072 [P] [US7] Unit tests `backend/tests/unit/optimizer/test_plans.py`: progress states `not_started`, `partly_done`, `done`, `different` derived from recorded prepayments; transitions active→completed or abandoned only; closed plan immutable (Q12)
- [ ] T073 [US7] Implement `backend/pfm/optimizer/domain/diff.py`
- [ ] T074 [US7] Implement analyses use cases (save with Idempotency-Key, list with cursor, get, recomputation, delete and restore, 30-day purge task) in `backend/pfm/optimizer/application/analyses.py` and `backend/pfm/optimizer/infrastructure/tasks.py` (cite data-model.md `OptimizerAnalysis.title`, `OptimizerAnalysis.mode`, `OptimizerAnalysisState.deleted_at`)
- [ ] T075 [US7] Implement plans use cases (create from analysis, edit items, abandon, derived progress via `LoanBook`) in `backend/pfm/optimizer/application/plans.py` (`remind` defaults to true when a monthly extra is set; cite data-model.md `PrepaymentPlan.name`, `PrepaymentPlan.monthly_extra`, `PrepaymentPlanItem.sequence`, `PrepaymentPlanItem.planned_month`, `PrepaymentPlanItem.loan_kind`)
- [ ] T076 [US7] Implement the `Reminders` adapter to F10 (create reminders when a plan with a monthly extra is saved and `remind` is on, which is the default per FR-010b; owner can switch off; cancel on abandon; minimal content per Principle X) in `backend/pfm/optimizer/infrastructure/adapters/reminders.py` and publish `PrepaymentPlanCreated` and `PrepaymentPlanClosed` events
- [ ] T077 [US7] Add endpoints `/optimizer/analyses`, `/optimizer/analyses/{id}`, `/optimizer/analyses/{id}/recomputation`, `/optimizer/plans`, `/optimizer/plans/{id}` in `backend/pfm/optimizer/api/views.py` and `backend/pfm/optimizer/api/urls.py`
- [ ] T078 [P] [US7] Integration tests `backend/tests/integration/optimizer/test_analyses_plans.py` for quickstart scenarios 14 and 18–20, including append-only, idempotent save and audit records
- [ ] T079 [P] [US7] Build the analyses list and reopen view (saved beside current, changed inputs) in `frontend/src/app/optimizer/analyses/page.tsx`; plan detail with per-item progress in `frontend/src/app/optimizer/plans/[id]/page.tsx`; Save analysis and Save as plan buttons in `frontend/src/app/optimizer/page.tsx` (no payment control)
- [ ] T080 [P] [US7] Playwright test `frontend/e2e/optimizer-plans.spec.ts`: save, reopen, create plan, progress display, no payment affordance anywhere (FR-016)

## Phase 10: Polish and cross-cutting

- [ ] T081 Fill isolation test cases for every endpoint and role in `backend/tests/isolation/test_optimizer_isolation.py` (SC-007), including a member without loan visibility
- [ ] T082 [P] Complete contract tests in `backend/tests/contract/test_optimizer_contract.py`: every `Result` has `disclaimer` and `assumptions`; no payment-like property; every money field is the F01 `Money` object with currency; OpenAPI diff clean against `specs/015-emi-optimizer/contracts/openapi.yaml` (SC-004)
- [ ] T083 [P] Scan stored `snapshot`, `request` and `result` documents in `backend/tests/integration/optimizer/test_no_float_json.py` for numeric money values
- [ ] T084 [P] Determinism test across two processes and an `engine_version` change in `backend/tests/acceptance/optimizer/test_reproducible.py` (SC-006)
- [ ] T085 [P] Module-boundary and coverage run: `import-linter` and `pytest --cov-branch --cov-fail-under=100` for `pfm.optimizer`; Vitest 100% thresholds for `frontend/src/components/optimizer`
- [ ] T086 [P] Run the DESIGN_RULES.md pre-ship checklist on all optimizer screens (tokens only, light and dark, copy voice, unknowns as "Unknown")
- [ ] T087 [P] Boundary test in `backend/tests/integration/optimizer/test_ai_context_exclusion.py` that optimizer analyses and plans are excluded from any AI-assistant context unless the owner has opted in (FR-018, R15); record the same ask for F21 in `docs/architecture.md`
- [ ] T088 [P] Update `docs/architecture.md` with the optimizer module and ports; note cross-plan asks (F05 simulator, F14 limits file, F11 low path and monthly surplus, F10 reminder port)
- [ ] T089 Execute every scenario in `specs/015-emi-optimizer/quickstart.md` end to end and record estimated versus actual run times
- [ ] T090 Confirm in code review that each accepted default (plan.md Q1–Q13) is implemented as written: charge in cash needed (Q2), avalanche by net saving per ₹1 (Q3), no cess (Q4), per-person tax inputs (Q5), marginal tax on the whole alternative return (Q6), aggregate source accounts (Q7), 12-month revolving horizon (Q8), liquidity-kept definition (Q9), rank-order-centroid weights (Q10), F13-owned limits file (Q11), no auto re-planning (Q12), reminders on by default (Q13)
- [ ] T091 Cross-feature amendment (in the owning feature's plan and tasks when that feature is planned): F05 `specs/007-loan-management` adds a pure, month-resolved multi-prepayment `simulate(loan_state, prepayments, option, as_of)` public function that its part-payment calculator also uses (Q1); delete the contract fake in `backend/tests/unit/optimizer/fakes.py` once it lands
- [ ] T092 Cross-feature amendment: F14 `specs/016-tax-planner` takes over `reference/tax_limits_v1.json` and supplies regime, marginal rate (no cess unless the owner sets one), per-person values and remaining 80C through the `TaxContext` port; then delete `backend/pfm/optimizer/domain/reference/tax_limits_v1.json` and the interim `optimizer_tax_input` use (Q4, Q5, Q11)
- [ ] T093 Cross-feature amendment: F11 `specs/012-cash-flow-forecast` exposes the 90-day low path per account with minimum balances and the 12-month monthly surplus; F10 `specs/008-bills-obligations` exposes reminder create/cancel and 30-day dues; F07 `specs/010-net-worth-dashboard` exposes tier amounts, notice days, penalties and the asset-type breakdown; F08 `specs/014-financial-goals` exposes the emergency target with its method and default growth rates; F19 `specs/006-credit-cards` exposes card EMI and revolving balances with charges (Q7, Q8, Q13)

## Dependencies and execution order

- Phase 1 → Phase 2 → stories. Phase 2 blocks everything.
- **US1** and **US2** are independent after Phase 2 (US2 uses the `LoanSimulator` fake from T011).
- **US3** needs US1 (capacity, default amount) and US2 (cost profiles).
- **US4** and **US5** extend US3's engine and UI; independent of each other.
- **US6** needs US3's scoring and strategies.
- **US7** needs US3 (results to save); plan items use US4's option data.
- Within a story: tests first (fail), then domain, application, API, UI.

## Parallel opportunities

- Setup T002–T005; Phase 2 T008, T013–T014, T018, T022–T024.
- US1: T025 and T026 together; T030 alongside T027.
- US2: T032 and T033; T041 and T042.
- US3: T043–T046 together; T054–T057 together.
- After US3: US4, US5 and US6 can proceed in parallel (different domain files; shared merge point at T050).

## Implementation strategy

- **MVP**: Phases 1–3 (US1): capacity with its breakdown and limiting date.
- **Core value** (R-013): add US2 and US3 (all P1): which loan first, with strategies and proposal.
- Then US4, US5 (P2), then US6, US7 (P3). Each phase is independently testable and demonstrable.
