---

description: "Task list for F19 Credit Card Management"
---

# Tasks: Credit Card Management

**Input**: Design documents from `specs/006-credit-cards/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[contracts/module-ports.md](contracts/module-ports.md), [quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory. The summary identity, payment
application, EMI maths and utilisation are written test-first, and the coverage gate is 100% line and
branch. In every phase, write the test tasks first and confirm they fail before you implement.

**Organization**: Tasks are grouped by user story (US1-US7 from spec.md). Story priorities: US1-US3
are P1, US4-US5 are P2, US6-US7 are P3.

**Task IDs** are stable labels, not strict execution order: tasks T109-T117 were added after review and sit in the phase where they run, so read each phase top to bottom and follow the Dependencies section.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1-US7).
- Field constraints are cited as `data-model.md Entity.field`. The data model is the source of truth.

## Path Conventions

- Backend module: `backend/pfm/cards/{domain,application,infrastructure,api}/`
- Backend tests: `backend/tests/{unit,property,integration,contract,isolation,acceptance}/`
- Frontend: `frontend/src/app/cards/`, `frontend/src/components/cards/`, `frontend/tests/`
- Fixtures: `tests/fixtures/anonymised/f19/`

## Before you start: prerequisites from other features

| Needed | From | First phase that needs it |
|---|---|---|
| Posting templates, `EntryLink`, `EntryReference`, `lines_for_account`, `balance_as_of`, child liability account creation | F01 (`specs/001-ledger-core/tasks.md`) and F02 | Phase 2 |
| F02 `AccountRegistered` event, `set_additional_viewers`, `CloseBlocker` call, transfer link events, matched-transfer read | F02 amendments (contracts/module-ports.md), built here as T109; decisions OQ-1 and OQ-5 accepted 2 Dec 2026 | Phase 2, US7 |
| F02 events for a transfer being linked or unlinked (bill status refresh, T047) | F02 amendment (contracts/module-ports.md) | US2 |
| F03 parsers for slice, OneCard and SBI Card that emit `CardSummary` (FR-004) | F03 tasks (tracked by T115) | US1 |
| F03 calling `check_summary` and `record_statement` | F03 plan (decision OQ-3 accepted; tracked by T115); until then the acceptance harness calls them directly | US1 |

---

## Phase 1: Setup (Shared Infrastructure)

- [X] T001 Create the `cards` module skeleton `backend/pfm/cards/{domain,application,infrastructure,api}/__init__.py` and register it in Django settings
- [X] T002 Add import-linter contracts for `pfm.cards` (uses only `ledger.application`, `accounts.application`, `identity.application`, `audit.application`, `documents.application`; domain imports nothing outside `pfm.common`) in `backend/importlinter.ini`
- [X] T003 [P] Create fixture directory and README with the anonymisation rule in `tests/fixtures/anonymised/f19/README.md`
- [X] T004 [P] Add the `cards` test folders and shared factories in `backend/tests/unit/cards/conftest.py`
- [X] T005 [P] Scaffold frontend routes and component folders `frontend/src/app/cards/`, `frontend/src/app/dues/`, `frontend/src/components/cards/`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: profile, limits, settings, ledger templates and shared rules that every story uses.

**Warning**: No user story work can begin until this phase is complete.

- [X] T109 Amend F02 as decided in OQ-1 and OQ-5: publish `AccountRegistered` and `TransferLinked`/`TransferUnlinked` events, add `set_additional_viewers` (party source `add_on_viewer`), call registered `CloseBlocker`s before closing, and route the F02 limit edit to the F19 limits endpoint (F02's `credit_limit` stays the limit at registration) in `backend/pfm/accounts/application/`, `backend/pfm/accounts/api/`; add tests in `backend/tests/integration/accounts/test_f02_card_ports.py`

### Tests first

- [X] T006 [P] Integration test: RLS and append-only triggers on every new table in `backend/tests/integration/cards/test_rls_append_only.py`
- [X] T007 [P] Integration test: `AccountRegistered` creates `CardProfile` and the first limit version in `backend/tests/integration/cards/test_account_registered.py`
- [X] T008 [P] Property test: `emi_conversion` and `emi_instalment` templates keep every posted state balanced and total owed unchanged in `backend/tests/property/cards/test_emi_templates.py`

### Implementation

- [X] T009 Add `CloseBlocker` port (register, `blocking_reasons`) in `backend/pfm/common/close_blockers.py`
- [X] T010 [P] Add `emi_conversion` and `emi_instalment` posting templates in `backend/pfm/ledger/domain/templates.py` (research R4)
- [X] T011 [P] Add ledger application function to create a child liability account in `backend/pfm/ledger/application/accounts_port.py`
- [X] T012 Create models and migration for `CardProfile` (`data-model.md CardProfile.account_id`, `CardProfile.variant`, `CardProfile.point_value`, `CardProfile.emi_ledger_account_id`, `CardProfile.predecessor_profile_id`), `CardLimitVersion` (`data-model.md CardLimitVersion.effective_from`, `CardLimitVersion.limit_amount`, `CardLimitVersion.source`, `CardLimitVersion.document_id`) and `CardSettings` (`data-model.md CardSettings.utilisation_threshold`, `CardSettings.default_gst_rate`) with RLS, foreign keys in SQL and append-only triggers in `backend/pfm/cards/infrastructure/models.py` and `backend/pfm/cards/infrastructure/migrations/0001_profile_limits.py`
- [X] T013 Implement `AccountRegistered` handler creating the profile and first limit version in `backend/pfm/cards/application/registration.py`
- [X] T014 Implement limit history (`GET`/`POST /cards/{id}/limits`, effective-dated, unknown allowed) in `backend/pfm/cards/application/limits.py`, `backend/pfm/cards/api/limits.py`
- [X] T015 [P] Implement card settings (`/card-settings`) in `backend/pfm/cards/application/settings.py`, `backend/pfm/cards/api/settings.py`
- [X] T016 Write audit records for create, limit change and settings change using the F01 audit service in `backend/pfm/cards/application/audit.py`
- [X] T017 Implement `GET /cards` and `GET /cards/{id}` skeleton and `PATCH /cards/{id}` (variant, `CardProfile.point_value`) in `backend/pfm/cards/api/cards.py`
- [X] T018 [P] Isolation tests for these endpoints and fail-closed tenant managers in `backend/tests/isolation/test_cards_foundation.py`
- [ ] T019 [P] Contract test setup running schemathesis against `contracts/openapi.yaml` in `backend/tests/contract/test_cards_contract.py`

**Checkpoint**: a card account has a profile, limit history and settings; templates exist.

---

## Phase 3: User Story 1 - See each card's bill (Priority: P1) MVP

**Goal**: record statement summaries, prove them, compare with posted lines, and list dues.

**Independent Test**: import one statement each for slice, OneCard and SBI Card; each card shows
summary fields equal to the statement, the identity balances, and the bills appear in upcoming dues
(quickstart scenarios 1-4).

### Tests first

- [X] T020 [P] [US1] Unit tests for `check_identity` and `compare_lines` in `backend/tests/unit/cards/test_summary.py`
- [X] T021 [P] [US1] Property test: any single-field change breaks the identity; exact `Decimal` equality in `backend/tests/property/cards/test_identity.py`
- [X] T022 [P] [US1] Golden-file tests for the three issuers' summaries in `backend/tests/acceptance/cards/test_golden_summaries.py` using `tests/fixtures/anonymised/f19/{slice,onecard,sbicard}_summary.json`
- [X] T023 [P] [US1] Integration test: `record_statement` idempotent on document hash, supersede keeps the old row, failing identity posts nothing in `backend/tests/integration/cards/test_record_statement.py`
- [X] T024 [P] [US1] Contract and isolation tests for statements, bills list and `/card-dues` in `backend/tests/contract/test_cards_statements.py`, `backend/tests/isolation/test_cards_statements.py`

### Implementation

- [X] T025 [P] [US1] Create anonymised golden statements (three issuers) and their expected summaries in `tests/fixtures/anonymised/f19/`
- [X] T026 [US1] Models and migration for `CardStatement` (`data-model.md CardStatement.statement_date`, `CardStatement.period_start`, `CardStatement.period_end`, `CardStatement.due_date`, `CardStatement.opening_balance`, `CardStatement.purchases`, `CardStatement.emis_billed`, `CardStatement.interest`, `CardStatement.fees`, `CardStatement.taxes`, `CardStatement.payments_credits`, `CardStatement.new_emi_conversions`, `CardStatement.total_due`, `CardStatement.minimum_due`, `CardStatement.source`, `CardStatement.document_id`, `CardStatement.source_ref`, `CardStatement.f02_statement_id`, `CardStatement.identity_result`, `CardStatement.superseded_by_id`, `CardStatement.fact_status`), with the identity check constraint, the `due_date >= statement_date` check and the one-column supersede trigger, and `SummaryMismatch` (`data-model.md SummaryMismatch.kind`, `SummaryMismatch.summary_amount`, `SummaryMismatch.lines_amount`, `SummaryMismatch.resolved_by_id`) in `backend/pfm/cards/infrastructure/migrations/0002_statements.py`
- [X] T027 [US1] Implement `check_identity`, `compare_lines` and DTOs in `backend/pfm/cards/domain/summary.py`
- [X] T028 [US1] Implement `check_summary` and `record_statement` ports (gate, store, compare, flags, supersede, audit) in `backend/pfm/cards/application/statements.py` (contracts/module-ports.md)
- [X] T117 [US1] Wire add-on holder attribution into `record_statement` so statements carry the add-on holder from the first import (`data-model.md CardLineHolder.add_on_id`, `CardLineHolder.source`) in `backend/pfm/cards/application/statements.py`
- [X] T029 [US1] Implement manual bill entry (`POST /cards/{id}/statements`, source owner, status derived, no lines posted) in `backend/pfm/cards/application/manual_bill.py`
- [X] T030 [US1] Implement statement list and detail endpoints in `backend/pfm/cards/api/statements.py`
- [X] T031 [US1] Implement the bill read model (statement fields only at this stage, status `due`) and `GET /card-dues`, `GET /cards/{id}/bills` in `backend/pfm/cards/application/bills.py`, `backend/pfm/cards/api/bills.py`
- [X] T032 [US1] Implement `upcoming_dues` and `expected_dues` ports and the `CardBillRecorded` event in `backend/pfm/cards/application/public.py`
- [X] T033 [P] [US1] Frontend: card page latest bill and statement detail with mismatch `Alert` in `frontend/src/app/cards/[id]/page.tsx`, `frontend/src/app/cards/[id]/statements/[statementId]/page.tsx`
- [X] T034 [P] [US1] Frontend: upcoming dues list and manual bill dialog in `frontend/src/app/dues/page.tsx`, `frontend/src/components/cards/ManualBillDialog.tsx`
- [X] T035 [US1] Acceptance test for quickstart scenarios 1-4 in `backend/tests/acceptance/cards/test_us1_bill.py`

**Checkpoint**: MVP: every card shows its bill; dues are listed.

---

## Phase 4: User Story 2 - Paid in full and on time (Priority: P1)

**Goal**: derive status from matched payments, warn about interest, estimate it.

**Independent Test**: quickstart scenarios 5-9.

### Tests first

- [X] T036 [P] [US2] Unit tests for `apply_payments` and status precedence in `backend/tests/unit/cards/test_bill_status.py`
- [X] T037 [P] [US2] Property tests: applied never exceeds payment or due; applied plus unapplied equals payments; oldest first in `backend/tests/property/cards/test_payment_application.py`
- [X] T038 [P] [US2] Unit tests for `estimate_interest` (22,280.00 at 3.75% = 835.50) and `actual_vs_estimate` in `backend/tests/unit/cards/test_interest.py`
- [X] T039 [P] [US2] Integration test: one-sided transfer shows `payment_not_confirmed`; linking it changes status and emits `CardBillStatusChanged` in `backend/tests/integration/cards/test_bill_payments.py`
- [X] T040 [P] [US2] Acceptance test over a year of bills: full, minimum, partial, late and unmatched payments equal hand-assessed statuses (SC-003) in `backend/tests/acceptance/cards/test_status_year.py`

### Implementation

- [X] T041 [US2] Implement `apply_payments`, status and `on_time` rules in `backend/pfm/cards/domain/bill_status.py` (research R5)
- [X] T042 [P] [US2] Implement `estimate_interest` and `actual_vs_estimate` with `ROUND_HALF_UP` in `backend/pfm/cards/domain/interest.py` (research R7)
- [X] T043 [US2] Models and migration for `CardOutsidePayment` (`data-model.md CardOutsidePayment.entry_id`, `CardOutsidePayment.payer_person_id`, `CardOutsidePayment.payer_name`, `CardOutsidePayment.treatment`, `CardOutsidePayment.confirmed`) in `backend/pfm/cards/infrastructure/migrations/0003_outside_payments.py`
- [X] T044 [US2] Implement the payments reader over `accounts.application` and `ledger.application` (matched vs unconfirmed, credits received) in `backend/pfm/cards/infrastructure/payments_reader.py`
- [X] T045 [US2] Extend the bill service with status, applications, warnings, estimate and flags in `backend/pfm/cards/application/bills.py`
- [X] T046 [US2] Implement outside payments (`POST /cards/{id}/outside-payments`, treatment gift/loan/other per OQ-6) in `backend/pfm/cards/application/outside_payments.py`, `backend/pfm/cards/api/bills.py`
- [X] T047 [US2] Publish `CardBillStatusChanged` on payment link or unlink by subscribing to the F02 transfer events in `backend/pfm/cards/application/events.py`
- [X] T048 [P] [US2] Frontend `BillStatusBadge` (icon plus label, never colour alone) and bill page with payments and estimate badge in `frontend/src/components/cards/BillStatusBadge.tsx`, `frontend/src/app/cards/[id]/bills/[statementId]/page.tsx`
- [X] T049 [US2] Acceptance test for quickstart scenarios 5-9 in `backend/tests/acceptance/cards/test_us2_status.py`

---

## Phase 5: User Story 3 - Track EMI plans to the end (Priority: P1)

**Goal**: EMI plans, instalments, remaining principal, mismatch flags, pre-closure, close refusal.

**Independent Test**: quickstart scenarios 10-12 and 17. Both EMI conversion presentations are covered (T110).

- [X] T110 [US3] Implement and test both EMI-conversion presentations (OQ-2): issuer shows a conversion credit, so `emi_conversion` posts; issuer shows none, so the plan stays memo-only until the first instalment posts, with utilisation counting plan principal as `Derived`, in `backend/pfm/cards/application/emi_posting.py`, `backend/tests/integration/cards/test_emi_conversion_modes.py`

### Tests first

- [X] T050 [P] [US3] Unit tests for the reducing-balance schedule (12 months, 15%, Rs 60,000.00; last instalment absorbs residue) in `backend/tests/unit/cards/test_emi_schedule.py`
- [X] T051 [P] [US3] Property tests: remaining principal never negative and non-increasing in `backend/tests/property/cards/test_emi_principal.py`
- [X] T052 [P] [US3] Integration test: conversion posts no expense; instalment principal is not an expense; interest and GST are costs; trial balance balanced (SC-005) in `backend/tests/integration/cards/test_emi_posting.py`
- [X] T053 [P] [US3] Integration test: issuer remaining principal differs, a mismatch row is stored and the plan is unchanged in `backend/tests/integration/cards/test_emi_mismatch.py`
- [X] T054 [P] [US3] Integration test: F02 close is refused while a plan is active in `backend/tests/integration/cards/test_close_blocker.py`
- [X] T055 [P] [US3] Contract and isolation tests for EMI endpoints in `backend/tests/contract/test_cards_emi.py`, `backend/tests/isolation/test_cards_emi.py`

### Implementation

- [X] T056 [P] [US3] Add EMI statement fixtures (conversion, three instalments, pre-closure, no-cost EMI) in `tests/fixtures/anonymised/f19/`
- [X] T057 [US3] Models and migration for `EmiPlan` (`data-model.md EmiPlan.source_entry_id`, `EmiPlan.principal`, `EmiPlan.annual_rate`, `EmiPlan.tenure_months`, `EmiPlan.instalment_amount`, `EmiPlan.processing_fee`, `EmiPlan.start_date`, `EmiPlan.origin`, `EmiPlan.conversion_posted`, `EmiPlan.state`, `EmiPlan.fact_status`), `EmiInstalment` (`data-model.md EmiInstalment.sequence`, `EmiInstalment.principal_part`, `EmiInstalment.interest_part`, `EmiInstalment.tax_part`, `EmiInstalment.issuer_remaining_principal`, `EmiInstalment.principal_entry_id`, `EmiInstalment.interest_entry_id`) and `EmiPrincipalMismatch` (`data-model.md EmiPrincipalMismatch.computed_remaining`, `EmiPrincipalMismatch.issuer_remaining`) in `backend/pfm/cards/infrastructure/migrations/0004_emi.py`
- [X] T058 [US3] Implement the schedule and remaining-principal rules in `backend/pfm/cards/domain/emi.py` (research R12)
- [X] T059 [US3] Implement EMI plan service: create, create from statement, add instalment, flag mismatch, pre-close, complete, state transitions in `backend/pfm/cards/application/emi.py`
- [X] T060 [US3] Create the per-card EMI ledger account on first plan and post `emi_conversion` / `emi_instalment` in `backend/pfm/cards/application/emi_posting.py` (research R4)
- [X] T061 [US3] Extend `record_statement` to create instalments and plans from statement lines in `backend/pfm/cards/application/statements.py`
- [X] T062 [US3] Implement EMI endpoints (`/cards/{id}/emi-plans`, detail, pre-close, `/emi-plans`) in `backend/pfm/cards/api/emi.py`
- [X] T063 [P] [US3] Implement the `list_emi_plans` port for F05 in `backend/pfm/cards/application/public.py`
- [X] T064 [US3] Register the `CloseBlocker` for active plans in `backend/pfm/cards/application/close_blocker.py`
- [X] T065 [US3] Extend the card owed split (billed, unbilled, EMI unbilled, total) in `backend/pfm/cards/application/owed.py`
- [X] T066 [P] [US3] Frontend `EmiPlanCard` and EMI plan page with both principal figures in `frontend/src/components/cards/EmiPlanCard.tsx`, `frontend/src/app/cards/[id]/emi/page.tsx`
- [X] T067 [US3] Acceptance test for quickstart scenarios 10-12 and 17 in `backend/tests/acceptance/cards/test_us3_emi.py`

---

## Phase 6: User Story 4 - Utilisation (Priority: P2)

**Independent Test**: quickstart scenario 13. Cards with EMI principal use the owed split (T065) from US3; cards without EMI plans need US1 only.

- [X] T068 [P] [US4] Unit tests for utilisation, overall, unknown-limit exclusion, and limit-by-date in `backend/tests/unit/cards/test_utilisation.py`
- [X] T069 [P] [US4] Property test: unknown iff limit unknown; never 0% for unknown in `backend/tests/property/cards/test_utilisation.py`
- [X] T070 [US4] Implement utilisation domain functions (`ROUND_HALF_UP` for display only; highlight uses `data-model.md CardSettings.utilisation_threshold`) in `backend/pfm/cards/domain/utilisation.py` (research R10)
- [X] T071 [US4] Implement `/card-utilisation` and `/cards/{id}/utilisation-trend` in `backend/pfm/cards/application/utilisation.py`, `backend/pfm/cards/api/utilisation.py`
- [X] T072 [P] [US4] Frontend `UtilisationBar` with all states and component tests in `frontend/src/components/cards/UtilisationBar.tsx`, `frontend/tests/cards/UtilisationBar.test.tsx`
- [X] T073 [P] [US4] Frontend card list utilisation and trend in `frontend/src/app/cards/page.tsx`
- [X] T074 [P] [US4] Contract and isolation tests in `backend/tests/contract/test_cards_utilisation.py`, `backend/tests/isolation/test_cards_utilisation.py`
- [X] T075 [US4] Acceptance test for scenario 13 in `backend/tests/acceptance/cards/test_us4_utilisation.py`

---

## Phase 7: User Story 5 - Cost per card (Priority: P2)

**Independent Test**: quickstart scenario 14. The rule seed comes from the anonymised FY2025-26 fixture (T078).

- [X] T076 [P] [US5] Unit tests for charge rules and cost aggregation in `backend/tests/unit/cards/test_costs.py`
- [X] T077 [P] [US5] Acceptance test: FY2025-26 fixture reproduces the Phase A total (SC-006) in `backend/tests/acceptance/cards/test_us5_costs.py`
- [X] T078 [P] [US5] Add the FY2025-26 anonymised charge fixture in `tests/fixtures/anonymised/f19/fy2025_26_charges.json`
- [X] T079 [US5] Models and migration for `CardLineClassification` (`data-model.md CardLineClassification.entry_id`, `CardLineClassification.charge_type`, `CardLineClassification.rule_id`, `CardLineClassification.confidence`) in `backend/pfm/cards/infrastructure/migrations/0005_classification.py`
- [X] T080 [US5] Seed `charge_rules_v1.json` and implement rule matching and `classify_lines` in `backend/pfm/cards/domain/charge_rules.py`, `backend/pfm/cards/infrastructure/reference/charge_rules_v1.json`
- [X] T081 [US5] Implement cost aggregation by card, type and financial year (April-March) with drill-down and unclassified bucket in `backend/pfm/cards/application/costs.py`
- [X] T082 [US5] Implement `/card-costs`, `/cards/{id}/costs/lines`, `PUT /cards/{id}/line-types/{entryId}` (audited override) in `backend/pfm/cards/api/costs.py`
- [X] T083 [US5] Wire classification into `record_statement` in `backend/pfm/cards/application/statements.py`
- [ ] T084 [P] [US5] Frontend `CardCostTable`, comparison view and override control in `frontend/src/components/cards/CardCostTable.tsx`, `frontend/src/app/cards/costs/page.tsx`
- [X] T085 [P] [US5] Contract and isolation tests in `backend/tests/contract/test_cards_costs.py`, `backend/tests/isolation/test_cards_costs.py`

---

## Phase 8: User Story 6 - Reward points (Priority: P3)

**Independent Test**: quickstart scenario 15.

- [X] T086 [P] [US6] Unit and property tests for the points chain and continuity in `backend/tests/unit/cards/test_points.py`, `backend/tests/property/cards/test_points.py`
- [X] T087 [US6] Model and migration for `CardStatementPoints` (`data-model.md CardStatementPoints.opening`, `CardStatementPoints.earned`, `CardStatementPoints.redeemed`, `CardStatementPoints.expired`, `CardStatementPoints.closing`, `CardStatementPoints.expiring_soon_points`, `CardStatementPoints.chain_ok`, `CardStatementPoints.continues_previous`, `CardStatementPoints.expiring_on`) in `backend/pfm/cards/infrastructure/migrations/0006_points.py`
- [X] T088 [US6] Implement points chain domain and storing in `record_statement` in `backend/pfm/cards/domain/points.py`, `backend/pfm/cards/application/statements.py`
- [X] T089 [US6] Implement `GET /cards/{id}/rewards` (balance, expiring within 60 days, flags) and optional point value in the cost comparison (FR-023a, labelled estimate) in `backend/pfm/cards/application/rewards.py`, `backend/pfm/cards/api/rewards.py`
- [X] T111 [US6] Acceptance test for quickstart scenario 15 in `backend/tests/acceptance/cards/test_us6_points.py`
- [X] T090 [P] [US6] Frontend `PointsChain` in `frontend/src/components/cards/PointsChain.tsx`
- [X] T091 [P] [US6] Contract and isolation tests in `backend/tests/contract/test_cards_rewards.py`, `backend/tests/isolation/test_cards_rewards.py`

---

## Phase 9: User Story 7 - Billing cycle and add-on cards (Priority: P3)

**Independent Test**: quickstart scenario 16. Needs the F02 add-on viewer port from T109.

- [X] T092 [P] [US7] Unit tests for next expected dates (day clamped to month end) and cycle proposal in `backend/tests/unit/cards/test_cycle.py`
- [X] T093 [P] [US7] Isolation and permission tests: add-on sees the whole card, edits only own lines, audited in `backend/tests/isolation/test_cards_addons.py`
- [X] T094 [US7] Models and migration for `CardCycleVersion` (`data-model.md CardCycleVersion.statement_day`, `CardCycleVersion.due_days`, `CardCycleVersion.monthly_rate`, `CardCycleVersion.gst_rate`, `CardCycleVersion.status`), `AddOnCard` (`data-model.md AddOnCard.last4`, `AddOnCard.holder_person_id`, `AddOnCard.active`, `AddOnCard.closed_on`), `CardLineHolder` (`data-model.md CardLineHolder.entry_id`, `CardLineHolder.add_on_id`, `CardLineHolder.person_id`, `CardLineHolder.source`) and `CardDispute` (`data-model.md CardDispute.entry_id`, `CardDispute.state`, `CardDispute.reversal_entry_id`, `CardDispute.note`) in `backend/pfm/cards/infrastructure/migrations/0007_cycle_addons_disputes.py`
- [X] T095 [US7] Implement cycle domain (expected dates, proposal from two or more statements) and `GET`/`POST /cards/{id}/cycle` in `backend/pfm/cards/domain/cycle.py`, `backend/pfm/cards/application/cycle.py`, `backend/pfm/cards/api/cycle.py`
- [X] T096 [US7] Implement add-on cards, holder attribution and spends-by-holder / payments-by-payer in `backend/pfm/cards/application/add_ons.py`, `backend/pfm/cards/api/add_ons.py`
- [X] T097 [US7] Call the F02 `set_additional_viewers` port when an add-on is created or closed in `backend/pfm/cards/application/add_ons.py`
- [X] T098 [US7] Implement predecessor and successor carry-over on card replacement (explicit owner action) in `backend/pfm/cards/application/continuity.py`
- [X] T099 [US7] Implement disputes (mark, link reversal, reject; disputed amount stays owed) in `backend/pfm/cards/application/disputes.py`, `backend/pfm/cards/api/disputes.py`
- [ ] T100 [P] [US7] Frontend cycle form, add-on list and per-holder split in `frontend/src/app/cards/[id]/settings/page.tsx`
- [X] T101 [P] [US7] Contract tests for cycle, add-ons and disputes in `backend/tests/contract/test_cards_cycle_addons.py`
- [X] T102 [US7] Acceptance test for scenario 16 in `backend/tests/acceptance/cards/test_us7_cycle_addons.py`

---

## Phase 10: Polish and Cross-Cutting

- [X] T103 [P] Security test: no card number, CVV or PIN field in any schema, response, export or log fixture (SC-008) in `backend/tests/integration/cards/test_no_card_secrets.py`
- [ ] T104 [P] Performance tests for the dues list, card page and cost report against the plan targets in `backend/tests/performance/test_cards.py`
- [ ] T105 [P] Playwright flows with axe, light and dark, for card page and dues in `frontend/tests/e2e/cards.spec.ts`
- [X] T106 [P] Nightly Celery task that re-evaluates bills as of today and emits `CardBillStatusChanged` events when a derived status changed (nothing is stored) in `backend/pfm/cards/infrastructure/tasks.py`
- [ ] T107 Module-boundary check, drift check of the OpenAPI schema against `contracts/openapi.yaml`, and the 100% coverage gate in CI
- [X] T112 [P] Contract test that the OpenAPI schema has no payment-initiating operation (FR-029) and integration test that point balances never enter balances, net worth or income (FR-023) in `backend/tests/contract/test_cards_no_payment.py`, `backend/tests/integration/cards/test_points_not_money.py`
- [X] T113 [P] Integration test that every bill-status change, plan change, limit change, dispute mark and manual bill entry writes an audit record (FR-030) in `backend/tests/integration/cards/test_audit_records.py`
- [X] T114 Read holders and responsibility of the card through `accounts.application` and show them on the card page (FR-025) in `backend/pfm/cards/application/holders.py`, `backend/pfm/cards/api/cards.py`
- [X] T115 Track the F03 handoff: confirm the slice, OneCard and SBI Card parsers in F03's tasks emit `CardSummary` and call `check_summary` and `record_statement` (FR-004); add the reference to `specs/004-statement-ingestion/tasks.md` when it exists
- [X] T116 [P] Follow `DESIGN_RULES.md` for every frontend task above; register `UtilisationBar` in the design-system inventory in `design-system/components.md` with its states (Principle XII)
- [ ] T108 Run every scenario in `quickstart.md` and record the results

---

## Dependencies and Execution Order

- Phase 1 then Phase 2 block everything.
- US1 (Phase 3) blocks US2, US3, US5, US6 (they extend `record_statement` and bills).
- US4's EMI-principal cases need T065 from US3. US2 and US3 are independent after US1; US4 needs US3's owed split (T065) and US2's billed amount.
- US5 needs US1 only; US6 needs US1 only; US7 needs Phase 2 and, for the add-on viewer, F02 changes.
- Polish after the stories you ship.

Parallel examples: after Phase 2, US2 and US3 can proceed together; within a story every `[P]` test
task can run together.

## Implementation Strategy

- **MVP**: Phases 1-3 (US1): every card shows its bill, the summary is proven, dues are listed.
- **Increment 2**: US2 and US3 (the other P1 stories), then US4 and US5, then US6 and US7.
- T109 (F02 amendments) comes first in Phase 2; T012 and T013 depend on it. OQ-1 to OQ-10 were decided on 2 Dec 2026 (accepted plan defaults).

## Cross-feature note from F13 (EMI optimizer)

F13 (`specs/015-emi-optimizer`, Q7) lists card EMI plans (`EmiPlanDTO`) today. Wanted: revolving balances with their charges, so the optimizer can rank them.
