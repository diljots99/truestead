---

description: "Task list for F14 Tax Planner"
---

# Tasks: Tax Planner

**Input**: Design documents from `specs/016-tax-planner/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory. The engine, money and rule code is
written test-first, and the coverage gate is 100% line and branch. In every phase, write the test
tasks first and confirm they fail before you implement.

**Organization**: Tasks are grouped by user story (US1–US8 from spec.md). US8 (versioned rules) is a
P2 story, but an estimate cannot exist without an approved rule set, so the minimum rule-set
machinery sits in Phase 2 and the full workflow in Phase 10.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US8).
- Field constraints are cited as `data-model.md Entity.field`. The data model is the source of truth
  for them.
- **No tax figure** (slab, rate, limit, date) is written in code, tests or fixtures from a real year.
  Fixtures use the invented rule set in `tests/fixtures/anonymised/f14/`.
- Every test, build and long command is started with an explicit timeout set from an estimate
  (constitution, Bounded run time); report estimate and actual.

## Path Conventions

Backend `backend/pfm/tax/` (layers `domain`, `application`, `infrastructure`, `api`), tests under
`backend/tests/`, frontend `frontend/src/`. Open questions OQ-1 to OQ-13 in research.md are not
guessed: tasks that depend on one say so.

---

## Phase 1: Setup

- [ ] T001 Create the `tax` module skeleton with `domain/`, `application/`, `infrastructure/` and `api/` packages in `backend/pfm/tax/` and register it in `backend/config/settings`
- [ ] T002 [P] Add import-linter contracts in `.importlinter`: `tax.domain` imports no Django or I/O; `tax` imports other modules only through their `application` packages; `tax` imports no network client or AI provider (FR-023)
- [ ] T003 [P] Add `jsonschema`, `openpyxl` and `reportlab` to `backend/pyproject.toml` and lock them
- [ ] T004 [P] Create the test directories `backend/tests/{unit,property,oracle,integration,acceptance}/tax/` and `frontend/tests/` entries, and register them in the coverage config (100% line and branch)
- [ ] T005 [P] Create the invented-numbers synthetic rule set, with sources and worked examples, in `tests/fixtures/anonymised/f14/rule_set_synthetic.json` (no real year's rates)
- [ ] T006 [P] Create the anonymised Form 16, AIS, 26AS and challan fixtures with a planted AIS difference set in `tests/fixtures/anonymised/f14/`
- [ ] T007 [P] Add the `/tax` route group and nav entry skeleton in `frontend/src/app/tax/` using Truestead tokens (read `DESIGN_RULES.md`)

---

## Phase 2: Foundational (blocks every story)

**Rule sets, tax profile, ports, engine skeleton, tenancy.**

- [ ] T008 Write migration for shared `tax_rule_set_version` per `data-model.md TaxRuleSetVersion` (all fields, unique assessment_year+version, immutability trigger, read-only grant, publish function) in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T009 Write migration for tenant tables `tax_profile`, `tax_rule_set_draft`, `tax_rule_set_approval`, `tax_ca_verification` per `data-model.md` (`TaxProfile.pan_encrypted`, `TaxProfile.residential_status`, `TaxProfile.interest_basis`, `TaxRuleSetApproval.kind`, append-only triggers, RLS) in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T010 [P] Write failing integration tests for RLS, append-only triggers and shared-table read-only grants in `backend/tests/integration/tax/test_rls_and_triggers.py`
- [ ] T011 [P] Write the rule-set JSON Schema (rule kinds from the data-model "Rule-set document" section, `sources` required for every rule id) in `backend/pfm/tax/domain/rules/schema.json`
- [ ] T012 [P] Write failing unit tests for rule-set parsing and schema rejection in `backend/tests/unit/tax/test_rule_model.py`
- [ ] T013 Implement typed rule-set objects parsed from validated JSON (Decimal only) in `backend/pfm/tax/domain/rules/model.py`
- [ ] T014 [P] Implement the Django models and tenant-scoped repositories for the T008–T009 tables in `backend/pfm/tax/infrastructure/models.py`
- [ ] T015 [P] Define the read ports and their DTOs (`LedgerFacts`, `DepositFacts`, `LoanFacts`, `InvestmentFacts`, `TaxDocuments`, `Obligations`, `Forecast`, `PersonDirectory`) with status and `source_refs` in `backend/pfm/tax/application/ports.py` (see OQ-3)
- [ ] T016 [P] Implement in-memory fake adapters for every port in `backend/tests/unit/tax/fakes.py`
- [ ] T017 Implement the tax-profile service with field-encrypted PAN, masked output and effective-dated versions (`TaxProfile.valid_from`) in `backend/pfm/tax/application/profile.py`
- [ ] T018 Implement the minimal rule-set service: load a version, resolve the owner-approved version for a year, refuse when none (problem type `no-approved-rule-set`) in `backend/pfm/tax/application/rulesets.py`
- [ ] T019 [P] Add `tax_load_rule_set` management command (submit, check, record approval in test mode only) in `backend/pfm/tax/infrastructure/management/commands/tax_load_rule_set.py`
- [ ] T020 [P] Implement profile and years endpoints (`/tax/years`, `/tax/people/{personId}/profile`) with serializers, problem details and idempotency in `backend/pfm/tax/api/`
- [ ] T021 [P] Write failing contract and isolation tests for the T020 endpoints in `backend/tests/contract/test_tax_foundation.py` and `backend/tests/isolation/test_tax_foundation.py`
- [ ] T022 Implement the audit-record writers for tax events (approval, snapshot, import, classification, export, refresh) in `backend/pfm/tax/application/events.py`
- [ ] T023 [P] Implement the independent test-only oracle calculator from worked examples, sharing no code with `domain/`, in `backend/tests/oracle/tax/oracle.py` (research R12)

**Checkpoint**: A rule set can be loaded and approved in test mode, profiles read and write, and the
engine has fakes to compute against.

---

## Phase 3: User Story 1 — Compare old and new regime (P1) 🎯 MVP

**Goal**: Both regimes side by side for a member and year, with sections, sources, the lower regime
marked, actual vs projected, and drill-down.

**Independent Test**: With seeded salary, interest, a home loan and 80C/80D payments, both columns
equal the oracle to the rupee; every line names its section and source count.

### Tests for US1 (write first)

- [ ] T024 [P] [US1] Failing unit tests for slab tax, rebate with marginal relief, surcharge bands and cess from the synthetic rule set in `backend/tests/unit/tax/test_slabs.py`
- [ ] T025 [P] [US1] Failing unit tests for the engine and regime comparison, including "not available" old-only deductions in the new regime, in `backend/tests/unit/tax/test_engine.py`
- [ ] T026 [P] [US1] Failing Hypothesis tests: monotonic tax in income, new regime unaffected by old-only items, determinism, in `backend/tests/property/tax/test_engine_properties.py`
- [ ] T027 [P] [US1] Failing oracle-equality acceptance test over seeded profiles (SC-001) in `backend/tests/acceptance/tax/test_sc001_oracle.py`
- [ ] T028 [P] [US1] Failing contract and isolation tests for `/tax/people/{personId}/estimate` and the sources drill-down in `backend/tests/contract/test_tax_estimate.py` and `backend/tests/isolation/test_tax_estimate.py`

### Implementation for US1

- [ ] T029 [P] [US1] Implement slab, rebate, surcharge, cess and named rounding steps in `backend/pfm/tax/domain/slabs.py`
- [ ] T030 [P] [US1] Implement the regime-comparison logic (lower regime and rupee difference) in `backend/pfm/tax/domain/compare.py`
- [ ] T031 [US1] Implement `compute(facts, rules, regime)` returning the computation with lines, sections applied and statuses in `backend/pfm/tax/domain/engine.py` (depends on T029 and the heads and deductions modules of US2 and US3; stub heads with the facts DTO until then)
- [ ] T032 [US1] Implement the live estimate service: resolve rule set, assemble facts, compute both regimes, split actual to date and projected from the `Forecast` and recurring facts, attach the estimate label and approval state, in `backend/pfm/tax/application/estimates.py`
- [ ] T033 [US1] Implement the drill-down service returning source refs per line in `backend/pfm/tax/application/estimates.py`
- [ ] T034 [US1] Implement `GET /tax/people/{personId}/estimate` and `.../estimate/lines/{lineId}/sources` per `contracts/openapi.yaml` in `backend/pfm/tax/api/views.py`
- [ ] T035 [P] [US1] Build `RegimeComparison`, `LineWithSection` and `EstimateLabel` (all states per the design system, no colour-only meaning) in `frontend/src/components/tax/`
- [ ] T036 [US1] Build the planner landing page with year and person switchers, the comparison, the "no approved rule set" explanation and the drill-down panel in `frontend/src/app/tax/page.tsx`
- [ ] T037 [P] [US1] Frontend component tests and a Playwright test with axe for the comparison (money shown from API strings only) in `frontend/tests/`
- [ ] T038 [US1] Time-to-comparison check: assert SC-005 (under 15 s) and engine budget (under 3 s) in `backend/tests/acceptance/tax/test_sc005_timing.py`

**Checkpoint**: The comparison works end to end on seeded facts.

---

## Phase 4: User Story 2 — Income gathered from facts (P1)

**Goal**: Each income head assembled from recorded facts with sources and provisional labels.

**Independent Test**: For a member with salary, FD interest, dividends, a fund redemption with gains
and SGB interest, each head equals the recorded facts and gains are classified by the rule set.

### Tests for US2 (write first)

- [ ] T039 [P] [US2] Failing unit tests for the salary, house-property and other-sources heads, including company reimbursement exclusion and director remuneration as salary, in `backend/tests/unit/tax/test_heads.py`
- [ ] T040 [P] [US2] Failing unit tests for holding-period classification, rule-in-force-on-sale-date, loss set-off order and carry-forward in `backend/tests/unit/tax/test_gains.py`
- [ ] T041 [P] [US2] Failing integration tests for provisional salary without a Form 16 and owner-entered labelling in `backend/tests/integration/tax/test_income_facts.py`
- [ ] T042 [P] [US2] Failing golden-file tests for the built-in Form 16 reader output against `tests/fixtures/anonymised/f14/` in `backend/tests/unit/tax/test_form16_reader_contract.py` (reader location: OQ-1)

### Implementation for US2

- [ ] T043 [US2] Write migration for `tax_owner_entry` per `data-model.md OwnerEntry` (`OwnerEntry.kind`, `OwnerEntry.amount`, `OwnerEntry.landlord_pan_encrypted`, `OwnerEntry.supersedes_id`, append-only) in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T044 [P] [US2] Implement heads (salary incl. job change and standard deduction once, house property, other sources on receipt or accrual basis, business as owner-entered) in `backend/pfm/tax/domain/heads.py`
- [ ] T045 [P] [US2] Implement capital-gains classification and set-off in `backend/pfm/tax/domain/gains.py`
- [ ] T046 [US2] Implement the facts assembler combining ports, `OwnerEntry` and parsed Form 16, with statuses and provisional labels, in `backend/pfm/tax/application/facts.py`
- [ ] T047 [P] [US2] Implement the owner-entries service and endpoints (`/tax/people/{personId}/owner-entries`) with masked landlord PAN in `backend/pfm/tax/application/owner_entries.py` and `backend/pfm/tax/api/views.py`
- [ ] T048 [P] [US2] Implement the interest-certificate cross-check flag (FR-006) and joint-share "needs confirmation" flag (OQ-5) in `backend/pfm/tax/application/facts.py`
- [ ] T049 [P] [US2] Implement the clubbing flag detector (flag only) in `backend/pfm/tax/domain/clubbing.py` and the foreign income and asset flags in `backend/pfm/tax/domain/heads.py`
- [ ] T050 [P] [US2] Implement the real port adapters against the loans, investments and accounts public interfaces in `backend/pfm/tax/infrastructure/ports_impl/` (blocked on OQ-3; keep fakes until those modules expose interfaces)
- [ ] T051 [US2] Build the owner-entries form and the income-by-head view with status badges in `frontend/src/app/tax/income/` and `frontend/src/components/tax/`

**Checkpoint**: US1 now shows real heads. Together with US3 this completes the MVP.

---

## Phase 5: User Story 3 — Deductions and remaining room (P1)

**Goal**: Deductions by section with limit, allowed, excess and room; unclassified payments held for
confirmation.

**Independent Test**: With EPF, PPF, a life premium and home-loan principal, the section total caps at
the rule-set limit and the room is correct.

### Tests for US3 (write first)

- [ ] T052 [P] [US3] Failing unit tests for section limits, group limits, regime availability, age variants and room in `backend/tests/unit/tax/test_deductions.py`
- [ ] T053 [P] [US3] Failing integration tests for confirm and reject of "possibly eligible" items (latest decision wins) in `backend/tests/integration/tax/test_deduction_classification.py`
- [ ] T054 [P] [US3] Failing contract and isolation tests for `/deductions` and `/deductions/classify` in `backend/tests/contract/test_tax_deductions.py`

### Implementation for US3

- [ ] T055 [US3] Write migration for `tax_deduction_classification` per `data-model.md DeductionClassification` (`DeductionClassification.decision`, `DeductionClassification.section`, `DeductionClassification.source_key`, append-only) in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T056 [US3] Implement deduction computation in `backend/pfm/tax/domain/deductions.py`
- [ ] T057 [US3] Implement the deductions service (assemble, classify, possibly-eligible list) in `backend/pfm/tax/application/deductions.py`
- [ ] T058 [US3] Implement the deductions endpoints per `contracts/openapi.yaml` in `backend/pfm/tax/api/views.py`
- [ ] T059 [US3] Implement the `planning-facts` service and endpoint (regime, marginal rate, room per section) in `backend/pfm/tax/application/planning_facts.py` for the EMI optimizer (FR-012)
- [ ] T060 [P] [US3] Build `DeductionRoomBar` (with text alternative) and the deductions page with the confirm and reject flow in `frontend/src/components/tax/` and `frontend/src/app/tax/deductions/`
- [ ] T061 [P] [US3] Frontend component tests and Playwright with axe for the deductions page in `frontend/tests/`

**Checkpoint (MVP)**: US1 + US2 + US3 give the full both-regime estimate with deductions.

---

## Phase 6: User Story 4 — Tax already paid and what is still due (P1)

**Goal**: TDS by source, advance tax and self-assessment, remaining liability or refund, the
advance-tax schedule and instalment obligations.

**Independent Test**: With salary and FD TDS and one advance-tax payment, paid total, remaining and
per-instalment shortfall match the rule set's schedule.

### Tests for US4 (write first)

- [ ] T062 [P] [US4] Failing unit tests for the advance-tax schedule, threshold, shortfall and optional interest estimate in `backend/tests/unit/tax/test_advance_tax.py`
- [ ] T063 [P] [US4] Failing integration tests for TDS de-duplication across Form 16, AIS and port sources and for paid-only-when-ledger-matched in `backend/tests/integration/tax/test_payments.py`
- [ ] T064 [P] [US4] Failing integration tests for idempotent obligation sync (SC-006, no duplicates on re-run) in `backend/tests/integration/tax/test_obligation_sync.py`
- [ ] T065 [P] [US4] Failing contract and isolation tests for `/paid`, `/payments` and `/advance-tax` in `backend/tests/contract/test_tax_payments.py`

### Implementation for US4

- [ ] T066 [US4] Write migration for `tax_payment` and `tax_advance_instalment` per `data-model.md TaxPayment` and `AdvanceTaxInstalment` (`TaxPayment.kind`, `TaxPayment.ledger_entry_ref`, `TaxPayment.challan_document_id`, `AdvanceTaxInstalment.cumulative_percent`, `AdvanceTaxInstalment.expected_amount`) in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T067 [P] [US4] Implement the schedule, shortfall and interest estimate in `backend/pfm/tax/domain/advance_tax.py` (interest in v1 or later: OQ-6)
- [ ] T068 [US4] Implement the payments service (TDS totals by source, payment classification, challan link to the vault, remaining or refund) in `backend/pfm/tax/application/payments.py`
- [ ] T069 [US4] Implement the advance-tax service and obligation sync through the `Obligations` port, idempotent per instalment, in `backend/pfm/tax/application/advance_tax.py` and the Celery task in `backend/pfm/tax/infrastructure/tasks.py`
- [ ] T070 [US4] Implement the `/paid`, `/payments` and `/advance-tax` endpoints in `backend/pfm/tax/api/views.py`
- [ ] T071 [P] [US4] Build the tax-paid page and `AdvanceTaxTable` with shortfall and refund states in `frontend/src/app/tax/paid/`, `frontend/src/app/tax/advance/` and `frontend/src/components/tax/`
- [ ] T072 [P] [US4] Frontend component tests and Playwright with axe in `frontend/tests/`

---

## Phase 7: User Story 5 — Reconcile with AIS and 26AS (P2)

**Goal**: Import AIS or 26AS from the vault, match each item, list differences and platform-only
items, and record explanations.

**Independent Test**: Import the fixture AIS; both planted mismatches are listed with amounts and
suggestions, and matched items are marked (SC-004).

### Tests for US5 (write first)

- [ ] T073 [P] [US5] Failing unit tests for matching, differing, missing and platform-only classification in `backend/tests/unit/tax/test_reconcile.py`
- [ ] T074 [P] [US5] Failing golden-file tests for the built-in AIS and 26AS readers, including tie-out failure to `needs_review`, in `backend/tests/unit/tax/test_ais_reader_contract.py` (OQ-1)
- [ ] T075 [P] [US5] Failing acceptance test for 100% of planted mismatches listed (SC-004) in `backend/tests/acceptance/tax/test_sc004_ais.py`
- [ ] T076 [P] [US5] Failing contract and isolation tests for the AIS endpoints in `backend/tests/contract/test_tax_ais.py`

### Implementation for US5

- [ ] T077 [US5] Write migration for `tax_ais_import`, `tax_ais_item`, `tax_ais_item_note` per `data-model.md AisImport`, `AisItem`, `AisItemNote` (`AisImport.status`, `AisItem.match_status`, `AisItem.source_ref_hash`, `AisItemNote.state`, append-only notes) in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T078 [P] [US5] Implement the reconciler in `backend/pfm/tax/domain/reconcile.py`
- [ ] T079 [US5] Implement the AIS service (import by vault document, hash-unique, recompute, explain, reopen, link) in `backend/pfm/tax/application/ais.py`
- [ ] T080 [P] [US5] Implement the AIS, 26AS and Form 16 built-in readers and register them with the ingestion reader framework in the module chosen under OQ-1 (default `backend/pfm/ingestion/readers/tax/`), emitting the DTOs defined in `backend/pfm/tax/application/ports.py`
- [ ] T081 [US5] Register vault link targets `tax_ais_import` and `tax_summary_pack` in `backend/pfm/tax/infrastructure/apps.py`
- [ ] T082 [US5] Implement the AIS endpoints per `contracts/openapi.yaml` in `backend/pfm/tax/api/views.py`
- [ ] T083 [P] [US5] Build `AisMatchList` and the AIS page (filters, explain dialog, reopen) in `frontend/src/app/tax/ais/` and `frontend/src/components/tax/`
- [ ] T084 [P] [US5] Frontend component tests and Playwright with axe in `frontend/tests/`

---

## Phase 8: User Story 6 — What if I invest or claim more? (P2)

**Goal**: Stateless scenarios showing the arithmetic effect on both regimes, never changing records.

**Independent Test**: Adding ₹50,000.00 to an 80C-type section changes old-regime tax by the oracle
amount, leaves the new regime unchanged and leaves the base estimate and all tables untouched.

### Tests for US6 (write first)

- [ ] T085 [P] [US6] Failing unit tests for hypothetical items, excess-over-limit "no benefit" and lower-regime change in `backend/tests/unit/tax/test_whatif.py`
- [ ] T086 [P] [US6] Failing contract test asserting no table changes (row counts and hashes) after `/what-ifs` in `backend/tests/contract/test_tax_whatif_no_writes.py`
- [ ] T087 [P] [US6] Failing Hypothesis test: a what-if never raises old-regime tax when adding a deduction in `backend/tests/property/tax/test_whatif_properties.py`

### Implementation for US6

- [ ] T088 [US6] Implement what-if in `backend/pfm/tax/domain/whatif.py` and `backend/pfm/tax/application/whatif.py` with the scenario label and no suggestion wording
- [ ] T089 [US6] Implement `POST /tax/people/{personId}/what-ifs` in `backend/pfm/tax/api/views.py`
- [ ] T090 [P] [US6] Build `WhatIfPanel` and the what-if page in `frontend/src/components/tax/` and `frontend/src/app/tax/what-if/`
- [ ] T091 [P] [US6] Frontend component tests and Playwright with axe in `frontend/tests/`

---

## Phase 9: User Story 7 — Summary pack for the chartered accountant (P2)

**Goal**: Excel and PDF pack with every section, re-authentication, audit and vault storage.

**Independent Test**: Export for the previous year; all sections present, figures equal the on-screen
estimate, export audited, PAN masked.

### Tests for US7 (write first)

- [ ] T092 [P] [US7] Failing integration tests for pack content parity with the estimate (SC-007) and PAN masking in `backend/tests/integration/tax/test_pack.py`
- [ ] T093 [P] [US7] Failing integration tests for re-auth required, audit written and vault document stored in `backend/tests/integration/tax/test_pack_security.py`
- [ ] T094 [P] [US7] Failing contract and isolation tests for the pack endpoints in `backend/tests/contract/test_tax_packs.py`

### Implementation for US7

- [ ] T095 [US7] Write migration for `tax_estimate_snapshot` and `tax_summary_pack` per `data-model.md TaxEstimateSnapshot` and `SummaryPack` (`TaxEstimateSnapshot.inputs`, `TaxEstimateSnapshot.result_hash`, `TaxEstimateSnapshot.engine_version`, `SummaryPack.pan_mode`, `SummaryPack.status`, immutable snapshot) in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T096 [US7] Implement snapshot save and list (OQ-7: manual save only) in `backend/pfm/tax/application/estimates.py` and the `/snapshots` endpoints in `backend/pfm/tax/api/views.py`
- [ ] T097 [P] [US7] Implement the `PackModel` DTO builder in `backend/pfm/tax/application/packs.py`
- [ ] T098 [P] [US7] Implement the Excel and PDF renderers in `backend/pfm/tax/infrastructure/xlsx_pack.py` and `backend/pfm/tax/infrastructure/pdf_pack.py`
- [ ] T099 [US7] Implement the Celery pack build, vault storage, audit and re-auth check, and the `/packs` endpoints, in `backend/pfm/tax/infrastructure/tasks.py` and `backend/pfm/tax/api/views.py`
- [ ] T100 [P] [US7] Build the pack page (request, status, download via vault) in `frontend/src/app/tax/pack/` and frontend tests in `frontend/tests/`

---

## Phase 10: User Story 8 — Versioned tax rules (P2)

**Goal**: Draft, check, approve, verify, diff and refresh rule sets; reproducible past estimates.

**Independent Test**: Compute a year, publish a corrected version; the old snapshot keeps its version
and reproduces identically while a new computation uses the new version.

### Tests for US8 (write first)

- [ ] T101 [P] [US8] Failing unit tests for the worked-example runner and missing-source detection in `backend/tests/unit/tax/test_examples.py`
- [ ] T102 [P] [US8] Failing integration tests for draft → check → owner approval with re-auth, hash-bound approval, revoke, and CA verification label in `backend/tests/integration/tax/test_ruleset_workflow.py`
- [ ] T103 [P] [US8] Failing acceptance test for reproducing every stored snapshot after a new rule-set version (SC-003) in `backend/tests/acceptance/tax/test_sc003_reproduce.py`
- [ ] T104 [P] [US8] Failing tests for the rule-in-force-on-date behaviour for a mid-year change in `backend/tests/unit/tax/test_effective_dates.py`
- [ ] T105 [P] [US8] Failing contract and isolation tests for the rule-set endpoints in `backend/tests/contract/test_tax_rulesets.py`

### Implementation for US8

- [ ] T106 [P] [US8] Implement the worked-example runner in `backend/pfm/tax/domain/rules/examples.py`
- [ ] T107 [US8] Implement draft submit, check, withdraw, approve, revoke and CA verification in `backend/pfm/tax/application/rulesets.py` (publish only through the database function; OQ-2, OQ-10)
- [ ] T108 [P] [US8] Implement the rule-set diff in `backend/pfm/tax/application/rulesets.py`
- [ ] T109 [US8] Implement snapshot refresh preview and refresh creating a new snapshot in `backend/pfm/tax/application/estimates.py`
- [ ] T110 [US8] Implement the rule-set, draft, diff, approve, revoke and CA-verification endpoints in `backend/pfm/tax/api/views.py`
- [ ] T111 [P] [US8] Implement the nightly snapshot reproduction check (compare `result_hash`) in `backend/pfm/tax/infrastructure/tasks.py`
- [ ] T112 [P] [US8] Build `RuleSetReview` (diff, sources, check report, the note that passing examples is not legal correctness) and the rules page in `frontend/src/components/tax/` and `frontend/src/app/tax/rules/`
- [ ] T113 [P] [US8] Frontend component tests and Playwright with axe in `frontend/tests/`

---

## Phase 11: Polish and cross-cutting

- [ ] T114 [P] Run the cross-household isolation suite over every tax endpoint (SC-008) in `backend/tests/isolation/test_tax_all_endpoints.py`
- [ ] T115 [P] Verify no PAN, landlord PAN or amounts appear in logs, audit before/after values or notification payloads in `backend/tests/integration/tax/test_no_pii_leak.py`
- [ ] T116 [P] Verify the estimate label, assessment year, regime, sections and rule-set version appear on every tax view (SC-002) in `backend/tests/acceptance/tax/test_sc002_labels.py`
- [ ] T117 [P] Run the OpenAPI drift check between the generated schema and `specs/016-tax-planner/contracts/openapi.yaml` and regenerate the TypeScript client
- [ ] T118 Run coverage at 100% line and branch for `backend/pfm/tax/` and the frontend thresholds; fix gaps with tests, not pragmas
- [ ] T119 [P] Walk through every scenario of `quickstart.md` and record results
- [ ] T120 [P] Record the manual acceptance items (CA verification for one year, source-link spot check) and the resolution of each open question OQ-1 to OQ-13 in the feature hand-over notes
- [ ] T121 [P] Update `docs/architecture.md` with the tax module, its ports and the shared rule-set table

---

## Dependencies and order

- Phase 1 → Phase 2 → everything else.
- **US1** needs Phase 2 and the engine stubs; it is finished once **US2** (heads) and **US3**
  (deductions) land, so build US1, US2 and US3 together as the MVP slice, in that order of test-first
  work.
- **US4** needs the estimate (US1) for liability; **US5** needs US2's facts for matching.
- **US6** needs US1 and US3. **US7** needs US1 (and US5's data for the reconciliation section; it
  renders "no AIS imported" if absent). **US8**'s full workflow needs Phase 2's minimal rule-set
  service; the refresh and reproduction tasks need US7's snapshots (T095, T096).
- Phase 11 last.

## Parallel examples

- Phase 2: T010, T011, T012, T015, T016 and T023 can start together.
- US1 tests T024–T028 together; T029 and T030 together.
- US2: T044, T045, T047, T049 and T050 in parallel after T043.
- After US1 is done, US4, US5 and US6 can run in parallel on different files.
- Frontend tasks marked [P] in each story can run in parallel with the backend endpoint task once the
  contract is fixed.

## Implementation strategy

1. **MVP**: Phases 1–2, then US1, US2 and US3 (T001–T061). This delivers the two-regime comparison with
   facts and deductions, using an owner-approved rule set loaded through the management command.
2. Add US4 (tax paid and advance tax), then US8's workflow so the owner can approve rule sets through
   the UI, then US5, US6 and US7.
3. Do not start the adapter tasks that depend on loans, investments, obligations or forecast
   (T050, T069's real adapter) until those modules expose public interfaces (OQ-3); the fakes keep
   everything testable meanwhile.
4. Open questions are decided by the owner before the task that depends on them (OQ-1 before T080,
   OQ-2 and OQ-10 before T107, OQ-6 before T067, OQ-7 before T096).
