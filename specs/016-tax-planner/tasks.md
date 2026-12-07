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

**Organization**: Tasks are grouped by user story (US1–US8 from spec.md). The pure domain rules (heads,
gains, exemptions, deductions) and the minimum rule-set machinery are in Phase 2, because an estimate
cannot exist without them; this keeps US1 buildable and testable on its own. US8 (P2) adds the full
rule-set workflow in Phase 10.

**Numbering note**: the spec's F-numbers are feature-catalogue numbers. Loans = `007-loan-management`,
Investments = `009-investment-portfolio`, Vault = `003-document-vault`, Statement ingestion =
`004-statement-ingestion`, Obligations = `008-bills-obligations`, Forecast =
`012-cash-flow-forecast`, EMI optimizer = `015-emi-optimizer`.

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
`backend/tests/`, frontend `frontend/src/`. Open questions OQ-1 to OQ-14 were all resolved by the owner on 2 Dec 2026
(accept plan defaults; see research.md). Tasks follow those decisions and none is gated on an open question.

---

## Phase 1: Setup

- [ ] T001 Create the `tax` module skeleton with `domain/`, `application/`, `infrastructure/` and `api/` packages in `backend/pfm/tax/` and register it in `backend/config/settings`
- [ ] T002 [P] Add import-linter contracts in `.importlinter`: `tax.domain` imports no Django or I/O; `tax` imports other modules only through their `application` packages; `tax` imports no network client or AI provider (FR-023)
- [ ] T003 [P] Add `jsonschema`, `openpyxl` and `reportlab` to `backend/pyproject.toml` and lock them
- [ ] T004 [P] Create the test directories `backend/tests/{unit,property,oracle,integration,acceptance,regression}/tax/` and `frontend/tests/` entries, and register them in the coverage config (100% line and branch)
- [ ] T005 [P] Create the invented-numbers synthetic rule set, with sources, worked examples and a `foreign_reporting` block, in `tests/fixtures/anonymised/f14/rule_set_synthetic.json` (no real year's rates)
- [ ] T006 [P] Create the anonymised Form 16, salary slip, AIS, 26AS and challan fixtures (one password-protected AIS, one with totals that do not tie out, one with planted differences) in `tests/fixtures/anonymised/f14/`
- [ ] T007 [P] Add the `/tax` route group and nav entry skeleton in `frontend/src/app/tax/` using Truestead tokens (read `DESIGN_RULES.md`)

---

## Phase 2: Foundational (blocks every story)

**Rule sets, profile, ports, pure domain rules, access control, snapshots table, tenancy.**

### Rule-set storage and model

- [ ] T008 Write migration for shared `tax_rule_set_version` per `data-model.md` fields `TaxRuleSetVersion.assessment_year`, `TaxRuleSetVersion.version`, `TaxRuleSetVersion.content`, `TaxRuleSetVersion.content_hash`, `TaxRuleSetVersion.supersedes_id`, `TaxRuleSetVersion.change_summary`, `TaxRuleSetVersion.published_at`, `TaxRuleSetVersion.published_by_ref` (unique assessment_year+version, immutability trigger, read-only grant, publish function executable only by the dedicated publisher database role, OQ-10) in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T009 Write migration for tenant tables `tax_profile`, `tax_rule_set_draft`, `tax_rule_set_approval`, `tax_ca_verification` per `data-model.md`: `TaxProfile.person_id`, `TaxProfile.date_of_birth`, `TaxProfile.residential_status`, `TaxProfile.pan_encrypted`, `TaxProfile.pan_last4`, `TaxProfile.interest_basis`, `TaxProfile.valid_from`; `TaxRuleSetDraft.assessment_year`, `TaxRuleSetDraft.content`, `TaxRuleSetDraft.submitted_by`, `TaxRuleSetDraft.status`, `TaxRuleSetDraft.check_report`, `TaxRuleSetDraft.content_hash`, `TaxRuleSetDraft.published_version_id`; `TaxRuleSetApproval.rule_set_version_id`, `TaxRuleSetApproval.content_hash`, `TaxRuleSetApproval.approved_by`, `TaxRuleSetApproval.approved_at`, `TaxRuleSetApproval.revoked_at`, `TaxRuleSetApproval.kind`; `CaVerification.rule_set_version_id`, `CaVerification.verifier_name`, `CaVerification.verified_on`, `CaVerification.note`, `CaVerification.recorded_by` (append-only triggers, RLS) in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T010 Write migration for `tax_estimate_snapshot` per `data-model.md`: `TaxEstimateSnapshot.person_id`, `TaxEstimateSnapshot.financial_year`, `TaxEstimateSnapshot.label`, `TaxEstimateSnapshot.rule_set_version_id`, `TaxEstimateSnapshot.rule_set_hash`, `TaxEstimateSnapshot.rule_set_approval_state`, `TaxEstimateSnapshot.engine_version`, `TaxEstimateSnapshot.inputs`, `TaxEstimateSnapshot.result`, `TaxEstimateSnapshot.basis_date`, `TaxEstimateSnapshot.supersedes_id`, `TaxEstimateSnapshot.result_hash` (immutable trigger, RLS) in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T011 [P] Write failing integration tests for RLS, append-only triggers, snapshot immutability and shared-table read-only grants in `backend/tests/integration/tax/test_rls_and_triggers.py`
- [ ] T012 [P] Write the rule-set JSON Schema (rule kinds from the data-model "Rule-set document" section, including `exemptions` and `foreign_reporting`, with `sources` required for every rule id) in `backend/pfm/tax/domain/rules/schema.json`
- [ ] T013 [P] Write failing unit tests for rule-set parsing and schema rejection in `backend/tests/unit/tax/test_rule_model.py`
- [ ] T014 Implement typed rule-set objects parsed from validated JSON (Decimal only) in `backend/pfm/tax/domain/rules/model.py`
- [ ] T015 [P] Implement the Django models and tenant-scoped repositories for the migration tables above in `backend/pfm/tax/infrastructure/models.py`

### Ports, documents and fakes

- [ ] T016 [P] Define the read ports and their DTOs (`LedgerFacts`, `DepositFacts`, `LoanFacts`, `InvestmentFacts`, `TaxDocuments`, `Obligations`, `Forecast`, `PersonDirectory`) with status and `source_refs`, including foreign holdings and foreign-currency accounts with values and dates, in `backend/pfm/tax/application/ports.py` (OQ-3 resolved: tax defines the ports; the other plans provide matching interfaces)
- [ ] T017 [P] Cross-feature amendment: ask the plans of `specs/007-loan-management`, `specs/009-investment-portfolio`, `specs/008-bills-obligations` and `specs/012-cash-flow-forecast` to expose the public application interfaces the tax ports need (loans: interest and principal paid and lender certificates; investments: realised gains with lots and holding periods, dividends, EPF/PPF/NPS, SGB interest, foreign holdings; obligations: register and update expected tax obligations idempotently with type `tax_advance`; forecast: projected income), and record the agreed names in `specs/016-tax-planner/research.md` R5 (OQ-3). Done in those features' own sessions, not edited from here
- [ ] T018 [P] Implement in-memory fake adapters for every port in `backend/tests/unit/tax/fakes.py`
- [ ] T019 [P] Write failing unit tests for the document tie-out validator (a parsed Form 16, salary slip, challan, AIS or 26AS is accepted only when its own totals tie out; otherwise `needs_review`, nothing used) in `backend/tests/unit/tax/test_document_tieout.py`
- [ ] T020 Implement the parsed-document DTOs (Form 16 Part A and B, salary slip, challan, AIS, 26AS) and the tie-out validator in `backend/pfm/tax/domain/documents.py`. These are the formats every reader must emit: built-in readers, household readers built by the owner's assistant (F03 rules), and the optional AI reader using the owner's own key (FR-015a). Readers themselves live in ingestion (OQ-1)
- [ ] T021 [P] Cross-feature amendment: ask `specs/004-statement-ingestion` (plan and tasks) to host the built-in Form 16, AIS, 26AS, tax-challan and salary-slip readers, the household-reader path and the optional AI reader, all emitting the DTOs of `T020` and failing closed on tie-out (OQ-1, research R16). Done in that feature's own session, not edited from here
- [ ] T022 Implement manual entry of parsed-document figures (Form 16, salary slip, challan, AIS or 26AS totals) when no reader applies, labelled owner-entered, validated by the same tie-out rule, in `backend/pfm/tax/application/documents.py` (FR-015a "manual entry always available")

### Pure domain rules (used by every story)

- [ ] T023 [P] Write failing unit tests for the salary, house-property and other-sources heads, including job change with the standard deduction applied once, company reimbursement exclusion and director remuneration as salary, in `backend/tests/unit/tax/test_heads.py`
- [ ] T024 [P] Write failing unit tests for holding-period classification, rule-in-force-on-sale-date, loss set-off order and carry-forward in `backend/tests/unit/tax/test_gains.py`
- [ ] T025 [P] Write failing unit tests for exemptions by section taken from a Form 16 figure or an owner-entered figure, and for "formula-driven exemption not supported, flagged for the CA" (OQ-4) in `backend/tests/unit/tax/test_exemptions.py`
- [ ] T026 [P] Write failing unit tests for section limits, group limits, regime availability, age variants and room in `backend/tests/unit/tax/test_deductions.py`
- [ ] T027 [P] Write failing unit tests for the foreign holdings and accounts listing (values and dates as the rule set's `foreign_reporting` block requires; no tax computed) in `backend/tests/unit/tax/test_foreign.py`
- [ ] T028 [P] Implement heads (salary, house property, other sources on receipt or accrual basis, business as owner-entered; company reimbursements excluded, director remuneration as salary) in `backend/pfm/tax/domain/heads.py`
- [ ] T029 [P] Implement capital-gains classification and set-off in `backend/pfm/tax/domain/gains.py`
- [ ] T030 [P] Implement exemption evaluation in `backend/pfm/tax/domain/exemptions.py`
- [ ] T031 [P] Implement deduction computation in `backend/pfm/tax/domain/deductions.py`
- [ ] T032 [P] Implement the foreign holdings and accounts listing and the foreign-income flag in `backend/pfm/tax/domain/foreign.py`
- [ ] T033 [P] Implement the clubbing flag detector (flag only) in `backend/pfm/tax/domain/clubbing.py`

### Profile, rule-set resolution, access, audit

- [ ] T034 [P] Write failing unit tests for the profile service (masked PAN, effective-dated versions) and rule-set resolution (`no-approved-rule-set`), and non-resident or other residential status giving no estimate and a "flagged for your CA" message (OQ-12) in `backend/tests/unit/tax/test_profile_and_resolution.py`
- [ ] T035 [P] Write failing isolation tests for member-vs-owner object-level access (a member sees only their own estimate, owner entries, AIS items and packs; the owner sees all; OQ-8) in `backend/tests/isolation/test_tax_member_visibility.py`
- [ ] T036 [P] Write failing contract and isolation tests for the years and profile endpoints in `backend/tests/contract/test_tax_foundation.py` and `backend/tests/isolation/test_tax_foundation.py`
- [ ] T037 Implement the tax-profile service with field-encrypted PAN, masked output and effective-dated versions (`TaxProfile.valid_from`) in `backend/pfm/tax/application/profile.py`
- [ ] T038 Implement the minimal rule-set service: load a version, resolve the owner-approved version for a year, refuse when none (problem type `no-approved-rule-set`), and refuse with problem type `residential-status-not-supported` when the profile is not a resident individual (OQ-12) in `backend/pfm/tax/application/rulesets.py`
- [ ] T039 Implement the object-level visibility service (owner role vs member role through the `PersonDirectory` port) and apply it to every tax application service in `backend/pfm/tax/application/access.py`
- [ ] T040 Implement the audit-record writers for tax events (approval, snapshot, import, classification, export, refresh) in `backend/pfm/tax/application/auditing.py`
- [ ] T041 [P] Add `tax_load_rule_set` management command (submit, check, record approval in test mode only) in `backend/pfm/tax/infrastructure/management/commands/tax_load_rule_set.py`
- [ ] T042 [P] Implement profile and years endpoints (`/tax/years`, `/tax/people/{personId}/profile`) with serializers, problem details and idempotency in `backend/pfm/tax/api/`
- [ ] T043 [P] Implement the independent test-only oracle calculator from worked examples, sharing no code with `domain/`, in `backend/tests/oracle/tax/oracle.py` (research R12)

**Checkpoint**: A rule set can be loaded and approved in test mode, profiles read and write, the pure
domain rules exist, and the engine has fakes to compute against.

---

## Phase 3: User Story 1 — Compare old and new regime (P1) 🎯 MVP

**Goal**: Both regimes side by side for a member and year, with sections, sources, the lower regime
marked, actual vs projected, and drill-down.

**Independent Test**: With seeded salary, interest, a home loan and 80C/80D payments, both columns
equal the oracle to the rupee; every line names its section and source count.

### Tests for US1 (write first)

- [ ] T044 [P] [US1] Failing unit tests for slab tax, rebate with marginal relief, surcharge bands and cess from the synthetic rule set in `backend/tests/unit/tax/test_slabs.py`
- [ ] T045 [P] [US1] Failing unit tests for the engine and regime comparison, including "not available" old-only deductions in the new regime, in `backend/tests/unit/tax/test_engine.py`
- [ ] T046 [P] [US1] Failing Hypothesis tests: monotonic tax in income, new regime unaffected by old-only items, determinism, in `backend/tests/property/tax/test_engine_properties.py`
- [ ] T047 [P] [US1] Failing oracle-equality acceptance test over seeded profiles (SC-001) in `backend/tests/acceptance/tax/test_sc001_oracle.py`
- [ ] T048 [P] [US1] Failing unit and integration tests for the actual-to-date vs projected split (from the `Forecast` fake and recurring facts) and the projection label (FR-003) in `backend/tests/unit/tax/test_actual_projected.py`
- [ ] T049 [P] [US1] Failing contract and isolation tests for `/tax/people/{personId}/estimate`, the sources drill-down and `/snapshots` in `backend/tests/contract/test_tax_estimate.py` and `backend/tests/isolation/test_tax_estimate.py`
- [ ] T050 [P] [US1] Failing integration tests for snapshot save, listing, immutability and exact reproduction from stored inputs in `backend/tests/integration/tax/test_snapshots.py`

### Implementation for US1

- [ ] T051 [P] [US1] Implement slab, rebate, surcharge, cess and named rounding steps in `backend/pfm/tax/domain/slabs.py`
- [ ] T052 [P] [US1] Implement the regime-comparison logic (lower regime and rupee difference) in `backend/pfm/tax/domain/compare.py`
- [ ] T053 [US1] Implement `compute(facts, rules, regime)` returning the computation with lines, sections applied and statuses in `backend/pfm/tax/domain/engine.py`, composing the Phase 2 heads, gains, exemptions and deductions
- [ ] T054 [US1] Implement the live estimate service: resolve rule set, assemble facts (through `T055`), compute both regimes, split actual to date and projected, attach the estimate label and approval state, in `backend/pfm/tax/application/estimates.py`
- [ ] T055 [US1] Implement the minimal facts assembler reading the ports and parsed documents into the engine's input DTO in `backend/pfm/tax/application/facts.py` (US2 extends it with owner entries and flags)
- [ ] T056 [US1] Implement the drill-down service returning source refs per line in `backend/pfm/tax/application/estimates.py`
- [ ] T057 [US1] Implement snapshot save and list (manual save only; no automatic snapshots, OQ-7) in `backend/pfm/tax/application/estimates.py`
- [ ] T058 [US1] Implement `GET /tax/people/{personId}/estimate`, `.../estimate/lines/{lineId}/sources` and the `/snapshots` endpoints per `contracts/openapi.yaml` in `backend/pfm/tax/api/views.py`
- [ ] T059 [P] [US1] Build `RegimeComparison`, `LineWithSection` and `EstimateLabel` from the inventory components (Table, Money, FactStatusBadge, Badge, Alert, Card), with all states and no colour-only meaning, in `frontend/src/components/tax/`
- [ ] T060 [US1] Build the planner landing page with year and person switchers (current and previous year first, then any other year that has an approved rule set, OQ-9), the comparison, the "no approved rule set" explanation and the drill-down panel in `frontend/src/app/tax/page.tsx`
- [ ] T061 [US1] Add a year-end banner to the planner that, once the financial year has ended and no snapshot is saved, prompts the owner to save one (manual only, no automatic snapshots, OQ-7) in `frontend/src/app/tax/page.tsx`, with a component test in `frontend/tests/`
- [ ] T062 [P] [US1] Frontend component tests and a Playwright test with axe for the comparison (money shown from API strings only) in `frontend/tests/`
- [ ] T063 [US1] Time-to-comparison check: assert SC-005 (under 15 s) and the engine budget (under 3 s) in `backend/tests/acceptance/tax/test_sc005_timing.py`

**Checkpoint**: The comparison works end to end on seeded facts.

---

## Phase 4: User Story 2 — Income gathered from facts (P1)

**Goal**: Each income head assembled from recorded facts with sources, owner entries and provisional
labels.

**Independent Test**: For a member with salary, FD interest, dividends, a fund redemption with gains
and SGB interest, each head equals the recorded facts and gains are classified by the rule set.

### Tests for US2 (write first)

- [ ] T064 [P] [US2] Failing integration tests for provisional salary without a Form 16, owner-entered labelling, company reimbursement exclusion and the certificate-difference and joint-share flags in `backend/tests/integration/tax/test_income_facts.py`
- [ ] T065 [P] [US2] Failing golden-file tests for the built-in Form 16 reader output against `tests/fixtures/anonymised/f14/` in `backend/tests/unit/tax/test_form16_reader_contract.py` 
- [ ] T066 [P] [US2] Failing contract and isolation tests for the owner-entries endpoints in `backend/tests/contract/test_tax_owner_entries.py`
- [ ] T067 [P] [US2] Failing integration test for the loss carry-forward suggestion: the latest saved previous-year snapshot's closing carry-forward is offered as a prefilled owner entry that is applied only after the owner confirms (OQ-11) in `backend/tests/integration/tax/test_carry_forward_suggestion.py`

### Implementation for US2

- [ ] T068 [US2] Write migration for `tax_owner_entry` per `data-model.md`: `OwnerEntry.person_id`, `OwnerEntry.financial_year`, `OwnerEntry.kind`, `OwnerEntry.label`, `OwnerEntry.amount`, `OwnerEntry.attrs`, `OwnerEntry.landlord_pan_encrypted`, `OwnerEntry.supersedes_id`, `OwnerEntry.deleted` (append-only) in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T069 [US2] Extend the facts assembler with owner entries, parsed Form 16s, statuses, provisional labels, and exemption inputs, in `backend/pfm/tax/application/facts.py`
- [ ] T070 [P] [US2] Implement the owner-entries service and endpoints (`/tax/people/{personId}/owner-entries`) with masked landlord PAN in `backend/pfm/tax/application/owner_entries.py` and `backend/pfm/tax/api/views.py`
- [ ] T071 [P] [US2] Implement the carry-forward suggestion (never applied automatically) in `backend/pfm/tax/application/owner_entries.py` and a suggestion banner in `frontend/src/app/tax/income/` (OQ-11)
- [ ] T072 [P] [US2] Implement the interest-certificate cross-check flag (FR-006), the joint-share "needs confirmation" flag (excluded until the owner confirms the shares, OQ-5), the clubbing flags and the foreign listing in `backend/pfm/tax/application/facts.py`
- [ ] T073 [P] [US2] Implement the built-in Form 16 reader (Part A and B) and register it with the ingestion reader framework in `backend/pfm/ingestion/readers/tax/form16.py` (OQ-1: ingestion owns the readers), emitting the `T020` DTOs
- [ ] T074 [P] [US2] Implement the real port adapters against the loans, investments and accounts public interfaces in `backend/pfm/tax/infrastructure/ports_impl/` against the interfaces agreed in the cross-feature amendment task above (OQ-3); tests keep using the fakes
- [ ] T075 [US2] Build the owner-entries form and the income-by-head view with status badges, and the foreign holdings listing, in `frontend/src/app/tax/income/` and `frontend/src/components/tax/`

**Checkpoint**: US1 now shows real heads. Together with US3 this completes the MVP.

---

## Phase 5: User Story 3 — Deductions and remaining room (P1)

**Goal**: Deductions by section with limit, allowed, excess and room; unclassified payments held for
confirmation.

**Independent Test**: With EPF, PPF, a life premium and home-loan principal, the section total caps at
the rule-set limit and the room is correct.

### Tests for US3 (write first)

- [ ] T076 [P] [US3] Failing integration tests for confirm and reject of "possibly eligible" items (latest decision wins) in `backend/tests/integration/tax/test_deduction_classification.py`
- [ ] T077 [P] [US3] Failing contract and isolation tests for `/deductions`, `/deductions/classify` and `/planning-facts` in `backend/tests/contract/test_tax_deductions.py`

### Implementation for US3

- [ ] T078 [US3] Write migration for `tax_deduction_classification` per `data-model.md`: `DeductionClassification.person_id`, `DeductionClassification.financial_year`, `DeductionClassification.source_ref`, `DeductionClassification.source_key`, `DeductionClassification.decision`, `DeductionClassification.section`, `DeductionClassification.note` (append-only) in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T079 [US3] Implement the deductions service (assemble, classify, possibly-eligible list) in `backend/pfm/tax/application/deductions.py`
- [ ] T080 [US3] Implement the deductions endpoints per `contracts/openapi.yaml` in `backend/pfm/tax/api/views.py`
- [ ] T081 [US3] Implement the `planning-facts` service and endpoint (regime, marginal rate, room per section) in `backend/pfm/tax/application/planning_facts.py` for the EMI optimizer (FR-012)
- [ ] T082 [P] [US3] Build `DeductionRoomBar` (text alternative, no colour-only meaning) and the deductions page with the confirm and reject flow in `frontend/src/components/tax/` and `frontend/src/app/tax/deductions/`
- [ ] T083 [P] [US3] Frontend component tests and Playwright with axe for the deductions page in `frontend/tests/`

**Checkpoint (MVP)**: US1 + US2 + US3 give the full both-regime estimate with deductions.

---

## Phase 6: User Story 4 — Tax already paid and what is still due (P1)

**Goal**: TDS by source, advance tax and self-assessment, remaining liability or refund, the
advance-tax schedule and instalment obligations.

**Independent Test**: With salary and FD TDS and one advance-tax payment, paid total, remaining and
per-instalment shortfall match the rule set's schedule.

### Tests for US4 (write first)

- [ ] T084 [P] [US4] Failing unit tests for the advance-tax schedule, threshold, shortfall and optional interest estimate in `backend/tests/unit/tax/test_advance_tax.py`
- [ ] T085 [P] [US4] Failing integration tests for TDS de-duplication across Form 16, AIS and port sources and for paid-only-when-ledger-matched in `backend/tests/integration/tax/test_payments.py`
- [ ] T086 [P] [US4] Failing integration tests for idempotent obligation sync (SC-006, no duplicates on re-run) in `backend/tests/integration/tax/test_obligation_sync.py`
- [ ] T087 [P] [US4] Failing golden-file tests for the challan reader output and its tie-out in `backend/tests/unit/tax/test_challan_reader_contract.py`
- [ ] T088 [P] [US4] Failing contract and isolation tests for `/paid`, `/payments` and `/advance-tax` in `backend/tests/contract/test_tax_payments.py`

### Implementation for US4

- [ ] T089 [US4] Write migration for `tax_payment` and `tax_advance_instalment` per `data-model.md`: `TaxPayment.person_id`, `TaxPayment.financial_year`, `TaxPayment.kind`, `TaxPayment.ledger_entry_ref`, `TaxPayment.challan_document_id`, `TaxPayment.instalment_id`; `AdvanceTaxInstalment.person_id`, `AdvanceTaxInstalment.financial_year`, `AdvanceTaxInstalment.sequence`, `AdvanceTaxInstalment.due_date`, `AdvanceTaxInstalment.cumulative_percent`, `AdvanceTaxInstalment.expected_amount`, `AdvanceTaxInstalment.obligation_ref`, `AdvanceTaxInstalment.rule_set_version_id` in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T090 [P] [US4] Implement the schedule, shortfall and interest estimate in `backend/pfm/tax/domain/advance_tax.py` (interest is a rule kind shown only when the rule set defines one, OQ-6)
- [ ] T091 [US4] Implement the payments service (TDS totals by source, payment classification, challan link to the vault, remaining or refund) in `backend/pfm/tax/application/payments.py`
- [ ] T092 [US4] Implement the advance-tax service and obligation sync through the `Obligations` port, idempotent per instalment, in `backend/pfm/tax/application/advance_tax.py` and the Celery task in `backend/pfm/tax/infrastructure/tasks.py`
- [ ] T093 [P] [US4] Implement the built-in tax-payment challan reader and the household-reader hook (reader built by the owner's assistant, deterministic, versioned, saved only when totals tie out) per F03 rules in `backend/pfm/ingestion/readers/tax/`, emitting the `T020` DTOs
- [ ] T094 [US4] Implement the `/paid`, `/payments` and `/advance-tax` endpoints in `backend/pfm/tax/api/views.py`
- [ ] T095 [P] [US4] Build the tax-paid page and `AdvanceTaxTable` with shortfall and refund states in `frontend/src/app/tax/paid/`, `frontend/src/app/tax/advance/` and `frontend/src/components/tax/`
- [ ] T096 [P] [US4] Frontend component tests and Playwright with axe in `frontend/tests/`

---

## Phase 7: User Story 5 — Reconcile with AIS and 26AS (P2)

**Goal**: Import AIS or 26AS from the vault, match each item, list differences and platform-only
items, and record explanations.

**Independent Test**: Import the fixture AIS; both planted mismatches are listed with amounts and
suggestions, and matched items are marked (SC-004).

### Tests for US5 (write first)

- [ ] T097 [P] [US5] Failing unit tests for matching, differing, missing and platform-only classification in `backend/tests/unit/tax/test_reconcile.py`
- [ ] T098 [P] [US5] Failing golden-file tests for the built-in AIS and 26AS readers, including tie-out failure to `needs_review` and the password-protected fixture unlocked through the vault flow, in `backend/tests/unit/tax/test_ais_reader_contract.py`
- [ ] T099 [P] [US5] Failing acceptance test for 100% of planted mismatches listed (SC-004) in `backend/tests/acceptance/tax/test_sc004_ais.py`
- [ ] T100 [P] [US5] Failing contract and isolation tests for the AIS endpoints in `backend/tests/contract/test_tax_ais.py`

### Implementation for US5

- [ ] T101 [US5] Write migration for `tax_ais_import`, `tax_ais_item`, `tax_ais_item_note` per `data-model.md`: `AisImport.person_id`, `AisImport.financial_year`, `AisImport.document_id`, `AisImport.kind`, `AisImport.reader`, `AisImport.status`, `AisImport.read_at`; `AisItem.import_id`, `AisItem.category`, `AisItem.source_name`, `AisItem.source_ref_hash`, `AisItem.period_from`, `AisItem.period_to`, `AisItem.reported_amount`, `AisItem.reported_tds`, `AisItem.match_status`, `AisItem.matched_fact_ref`, `AisItem.platform_amount`, `AisItem.suggestion`; `AisItemNote.item_id`, `AisItemNote.state`, `AisItemNote.note`, `AisItemNote.linked_fact_ref` (append-only notes) in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T102 [P] [US5] Implement the reconciler in `backend/pfm/tax/domain/reconcile.py`
- [ ] T103 [US5] Implement the AIS service (import by vault document, hash-unique, recompute, explain, reopen, link) in `backend/pfm/tax/application/ais.py`
- [ ] T104 [P] [US5] Implement the built-in AIS and 26AS readers and register them with the ingestion reader framework in `backend/pfm/ingestion/readers/tax/`, emitting the `T020` DTOs
- [ ] T105 [US5] Register vault link targets `tax_ais_import` and `tax_summary_pack` in `backend/pfm/tax/infrastructure/apps.py`
- [ ] T106 [US5] Implement the AIS endpoints per `contracts/openapi.yaml` in `backend/pfm/tax/api/views.py`
- [ ] T107 [P] [US5] Build `AisMatchList` and the AIS page (filters, explain dialog, reopen) in `frontend/src/app/tax/ais/` and `frontend/src/components/tax/`
- [ ] T108 [P] [US5] Frontend component tests and Playwright with axe in `frontend/tests/`

---

## Phase 8: User Story 6 — What if I invest or claim more? (P2)

**Goal**: Stateless scenarios showing the arithmetic effect on both regimes, never changing records.

**Independent Test**: Adding ₹50,000.00 to an 80C-type section changes old-regime tax by the oracle
amount, leaves the new regime unchanged and leaves the base estimate and all tables untouched.

### Tests for US6 (write first)

- [ ] T109 [P] [US6] Failing unit tests for hypothetical items, excess-over-limit "no benefit" and lower-regime change in `backend/tests/unit/tax/test_whatif.py`
- [ ] T110 [P] [US6] Failing contract test asserting no table changes (row counts and hashes) after `/what-ifs` in `backend/tests/contract/test_tax_whatif_no_writes.py`
- [ ] T111 [P] [US6] Failing Hypothesis test: a what-if never raises old-regime tax when adding a deduction in `backend/tests/property/tax/test_whatif_properties.py`
- [ ] T112 [P] [US6] Failing timing test: what-if recomputation under 1 s (plan performance goal) in `backend/tests/acceptance/tax/test_whatif_timing.py`

### Implementation for US6

- [ ] T113 [US6] Implement what-if in `backend/pfm/tax/domain/whatif.py` and `backend/pfm/tax/application/whatif.py` with the scenario label and no suggestion wording
- [ ] T114 [US6] Implement `POST /tax/people/{personId}/what-ifs` in `backend/pfm/tax/api/views.py`
- [ ] T115 [P] [US6] Build `WhatIfPanel` and the what-if page in `frontend/src/components/tax/` and `frontend/src/app/tax/what-if/`
- [ ] T116 [P] [US6] Frontend component tests and Playwright with axe in `frontend/tests/`

---

## Phase 9: User Story 7 — Summary pack for the chartered accountant (P2)

**Goal**: Excel and PDF pack with every section, re-authentication, audit and vault storage.

**Independent Test**: Export for the previous year; all sections present, figures equal the on-screen
estimate, export audited, PAN masked.

### Tests for US7 (write first)

- [ ] T117 [P] [US7] Failing integration tests for pack content parity with the estimate (SC-007) including unexplained AIS mismatches, PAN masking, and a build time under 1 minute in `backend/tests/integration/tax/test_pack.py`
- [ ] T118 [P] [US7] Failing integration tests for re-auth required (401 `reauthentication_required`), audit written and vault document stored in `backend/tests/integration/tax/test_pack_security.py`
- [ ] T119 [P] [US7] Failing contract and isolation tests for the pack endpoints in `backend/tests/contract/test_tax_packs.py`

### Implementation for US7

- [ ] T120 [US7] Write migration for `tax_summary_pack` per `data-model.md`: `SummaryPack.person_id`, `SummaryPack.financial_year`, `SummaryPack.snapshot_id`, `SummaryPack.basis_date`, `SummaryPack.pan_mode`, `SummaryPack.status`, `SummaryPack.xlsx_document_id`, `SummaryPack.pdf_document_id`, `SummaryPack.requested_by`, `SummaryPack.built_at` in `backend/pfm/tax/infrastructure/migrations/`
- [ ] T121 [P] [US7] Implement the `PackModel` DTO builder in `backend/pfm/tax/application/packs.py`
- [ ] T122 [P] [US7] Implement the Excel and PDF renderers in `backend/pfm/tax/infrastructure/xlsx_pack.py` and `backend/pfm/tax/infrastructure/pdf_pack.py`
- [ ] T123 [US7] Implement the Celery pack build, vault storage, audit and recent-re-auth check, and the `/packs` endpoints, in `backend/pfm/tax/infrastructure/tasks.py` and `backend/pfm/tax/api/views.py`
- [ ] T124 [P] [US7] Build the pack page (request, status, download via vault) in `frontend/src/app/tax/pack/` and frontend tests in `frontend/tests/`

---

## Phase 10: User Story 8 — Versioned tax rules (P2)

**Goal**: Draft, check, approve, verify, diff and refresh rule sets; reproducible past estimates.

**Independent Test**: Compute a year, publish a corrected version; the old snapshot keeps its version
and reproduces identically while a new computation uses the new version.

### Tests for US8 (write first)

- [ ] T125 [P] [US8] Failing unit tests for the worked-example runner and missing-source detection in `backend/tests/unit/tax/test_examples.py`
- [ ] T126 [P] [US8] Failing integration tests for draft → check → owner approval with re-auth, hash-bound approval, revoke, and the CA-verified label in `backend/tests/integration/tax/test_ruleset_workflow.py`
- [ ] T127 [P] [US8] Failing acceptance test for reproducing every stored snapshot after a new rule-set version (SC-003) in `backend/tests/acceptance/tax/test_sc003_reproduce.py`
- [ ] T128 [P] [US8] Failing tests for the rule-in-force-on-date behaviour for a mid-year change in `backend/tests/unit/tax/test_effective_dates.py`
- [ ] T129 [P] [US8] Failing regression test: stored fixtures per `engine_version` (inputs, rule set, expected result) must still reproduce; an engine change that alters any of them fails until a deliberate migration note is added (research R8) in `backend/tests/regression/tax/test_engine_versions.py`
- [ ] T130 [P] [US8] Failing contract and isolation tests for the rule-set endpoints in `backend/tests/contract/test_tax_rulesets.py`

### Implementation for US8

- [ ] T131 [P] [US8] Implement the worked-example runner in `backend/pfm/tax/domain/rules/examples.py`
- [ ] T132 [US8] Implement draft submit, check, withdraw, approve, revoke and CA verification in `backend/pfm/tax/application/rulesets.py` (publish only through the database function; drafts arrive through `POST /tax/rule-set-drafts` and publishing runs under the dedicated publisher role through this service, OQ-2 and OQ-10)
- [ ] T133 [P] [US8] Implement the rule-set diff in `backend/pfm/tax/application/rulesets.py`
- [ ] T134 [US8] Implement snapshot refresh preview and refresh creating a new snapshot in `backend/pfm/tax/application/estimates.py`
- [ ] T135 [US8] Implement the rule-set, draft, diff, approve, revoke and CA-verification endpoints in `backend/pfm/tax/api/views.py`
- [ ] T136 [P] [US8] Implement the nightly snapshot reproduction check (compare `TaxEstimateSnapshot.result_hash`) in `backend/pfm/tax/infrastructure/tasks.py`
- [ ] T137 [P] [US8] Build `RuleSetReview` as a composition of Dialog, Table and Alert (diff, sources, check report, the note that passing examples is not legal correctness) and the rules page in `frontend/src/components/tax/` and `frontend/src/app/tax/rules/`
- [ ] T138 [P] [US8] Frontend component tests and Playwright with axe in `frontend/tests/`

---

## Phase 11: Polish and cross-cutting

- [ ] T139 [P] Run the cross-household and cross-member isolation suites over every tax endpoint (SC-008) in `backend/tests/isolation/test_tax_all_endpoints.py`
- [ ] T140 [P] Verify no PAN, landlord PAN or amounts appear in logs, audit before/after values or notification payloads in `backend/tests/integration/tax/test_no_pii_leak.py`
- [ ] T141 [P] Verify the estimate label, assessment year, regime, sections and rule-set version appear on every tax view (SC-002) in `backend/tests/acceptance/tax/test_sc002_labels.py`
- [ ] T142 [P] Add a contract test over the generated route list asserting that no endpoint files a return, pays tax or contacts the tax portal (FR-021) in `backend/tests/contract/test_tax_no_filing.py`
- [ ] T143 [P] Run the OpenAPI drift check between the generated schema and `specs/016-tax-planner/contracts/openapi.yaml` and regenerate the TypeScript client
- [ ] T144 Run coverage at 100% line and branch for `backend/pfm/tax/` and the frontend thresholds; fix gaps with tests, not pragmas
- [ ] T145 [P] Walk through every scenario of `quickstart.md` and record results
- [ ] T146 [P] Record the manual acceptance items (CA verification of one year is a recommended manual step, not a release gate, OQ-14; source-link spot check) and the resolution of each open question OQ-1 to OQ-14 in the feature hand-over notes
- [ ] T147 [P] Update `docs/architecture.md` with the tax module, its ports and the shared rule-set table

---

## Dependencies and order

- Phase 1 → Phase 2 → everything else. Phase 2 holds the pure domain rules, the access service, the
  document DTOs and the snapshot table, so US1 depends only on Phases 1–2.
- **US1** delivers the estimate and snapshot save; **US2** and **US3** add facts assembly, owner
  entries, classification and their screens on top. Build US1, US2 and US3 together as the MVP.
- **US4** needs the estimate (US1) for liability; **US5** needs US2's facts for matching.
- **US6** needs US1 and US3. **US7** needs US1 snapshots; it renders "no AIS imported" if US5 is not
  built. **US8**'s full workflow needs Phase 2's minimal rule-set service and US1's snapshots.
- Phase 11 last.

## Parallel examples

- Phase 2: `T011`, `T012`, `T013`, `T016`, `T018`, `T019`, the domain-rule test tasks and `T043` can start together.
- US1 tests together; `T051` and `T052` together.
- After US1 is done, US4, US5 and US6 can run in parallel on different files.
- Frontend tasks marked [P] in each story can run in parallel with the backend endpoint task once the
  contract is fixed.

## Implementation strategy

1. **MVP**: Phases 1–2, then US1, US2 and US3 (through `T083`). This delivers the two-regime
   comparison with facts and deductions, using an owner-approved rule set loaded through the
   management command.
2. Add US4 (tax paid and advance tax), then US8's workflow so the owner can approve rule sets through
   the UI, then US5, US6 and US7.
3. The real adapters for loans, investments, obligations and forecast (`T074` and the real obligations
   adapter in `T092`) follow the interfaces agreed through the cross-feature amendment task (OQ-3).
   Until those modules ship them, the fakes keep everything testable.
4. All open questions were resolved on 2 Dec 2026 by accepting the plan defaults (see research.md);
   nothing is waiting on an owner decision.

## Cross-feature note from F13 (EMI optimizer)

F13 (`specs/015-emi-optimizer`, Q4, Q5, Q11): this feature takes over `backend/pfm/optimizer/domain/reference/tax_limits_v1.json` and supplies regime, marginal rate (no cess unless the owner sets one), per-person values and remaining 80C through F13's `TaxContext` port. When it lands: set `TaxContext.owns_inputs = True` (F13's `PUT /optimizer/tax-inputs` then answers 409 and stored rows are ignored), then delete the limits file and the interim `optimizer_tax_input` table use.
