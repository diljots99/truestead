---

description: "Task list for F05 Loan Management"
---

# Tasks: Loan Management

**Input**: Design documents from `specs/007-loan-management/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory. Amortisation, allocation, split
posting and reconciliation code is written test-first, and the coverage gate is 100% line and branch.
In every phase, write the test tasks first and confirm they fail before you implement.

**Organization**: Tasks are grouped by user story (US1–US8 from spec.md), so each story can be built,
tested and demonstrated on its own once the foundation is in place. Tax records (FR-027) span stories
and have their own phase near the end.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US8).
- Field constraints are cited as `data-model.md Entity.field`. The data model is the source of truth
  for them.
- Research decisions are cited as `R<n>` (research.md).

## Path Conventions

The F01/F02 web-application layout from plan.md:

- Backend modules: `backend/pfm/<module>/{domain,application,infrastructure,api}/`
- Backend tests: `backend/tests/{unit,property,integration,contract,isolation,acceptance,performance}/`
- Frontend: `frontend/src/` and `frontend/tests/`
- Shared fixtures: `tests/fixtures/anonymised/f05/` (anonymised only; no real statements)

## Before you start: prerequisites from other features

| Needs | What F05 needs | First F05 phase that needs it |
|---|---|---|
| F01 US2 (reclassification, EntryLink) | Basis for `reclassify_split` | Phase 2 |
| F01 US5 (opening balances) | Opening-outstanding posting | Phase 3 (US1) |
| F01 US6 (recurring items) | EMI recurring items | Phase 4 (US2) |
| F01 US9 (periods) | Earliest-open-month rule for SOA corrections | Phase 5 (US3) |
| F02 financial accounts, holdings, lifecycle, `EntriesPosted`, key service | Loans are F02 accounts; number encryption; break detection | Phase 2 |
| F09 documents vault and link-target registry | SOA originals, pledge receipts, certificates | Phase 5 (US3) |
| F03, F06, F10, F15, F19 | Not blocking: registries, ports and events with null adapters (plan "Dependencies"); the interfaces they provide are in [contracts/ports.md](contracts/ports.md) | Phases 5, 9 |

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: the `loans` module skeleton, boundary contracts, fixtures and CI wiring.

- [X] T001 Create the `backend/pfm/loans/{domain,application,infrastructure,api}/` package skeleton and register the app in `backend/pfm/settings/base.py` and `backend/pfm/urls.py`
- [X] T002 Extend the import-linter contracts in `.importlinter` (repository root) so `pfm.loans` may import only `ledger.application`, `accounts.application`, `documents.application`, `identity.application`, `audit.application` and `common`, and so no module imports `pfm.loans` internals (R1)
- [X] T003 [P] Create the anonymised fixture folder `tests/fixtures/anonymised/f05/` with a README listing the planned fixtures (InCred SOA, a second-lender SOA, lender schedule spreadsheet, gold-rate series, interest certificate) and the numeric vectors from quickstart.md
- [X] T004 [P] Add the F05 variables (names only) to `.env.example` if any are needed, and a `seed_dev_loans` management command stub in `backend/pfm/loans/infrastructure/management/commands/seed_dev_loans.py`
- [X] T005 [P] Add the `loans` module to the CI coverage and mypy configuration in `backend/pyproject.toml`, keeping the 100% line and branch gate

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: ledger and accounts extensions, the amortisation engine and the core tables. No story can start before these.

### Ledger and accounts extensions

- [X] T006 [P] Write failing unit and property tests for the loan posting templates (disbursal to account, to party, refinance, loan payment with charges and tax, receivable advance and repayment, capitalised interest) in `backend/tests/unit/ledger/test_loan_templates.py` and `backend/tests/property/ledger/test_loan_templates_balance.py`
- [X] T007 Add the loan posting templates named in data-model.md "Posting templates (additions)" to `backend/pfm/ledger/domain/templates.py`; each is one named template and balances (R4, R16)
- [X] T008 [P] Add the system account `SYS-LOAN-PURCHASE-PENDING` in `backend/pfm/ledger/domain/system_accounts.py` with its migration in `backend/pfm/ledger/infrastructure/migrations/`; before merging, check whether a sibling plan claims the same name; the first merged keeps it (plan Q14)
- [X] T009 [P] Create `category_template_v3.json` in `backend/pfm/ledger/infrastructure/reference/` adding "Loan interest", "Loan charges" (processing fee, bounce, penal interest, prepayment, foreclosure, late fee), "Tax on loan charges" and "Interest from private loans", with the version migration (R21); before merging, check whether a sibling plan claims `category_template_v3`; the first merged keeps the name and the other renames (plan Q14)
- [X] T010 [P] Write failing integration tests for `reclassify_split` (N target lines, atomic, linked to the original, Derived, locked-period earliest-open-month, payer-untracked variant) in `backend/tests/integration/ledger/test_reclassify_split.py`
- [X] T011 Implement `reclassify_split` in `backend/pfm/ledger/application/reclassify.py` and expose it in the ledger public interface (R4)
- [X] T012 [P] Add the F02 account types `loan` (liability) and `loan_receivable` (asset) to the type enum and validation in `backend/pfm/accounts/domain/` and `backend/pfm/accounts/infrastructure/` with a backward-compatible migration, and update `specs/002-account-management/contracts/openapi.yaml` `FinancialAccountType` (R2). The owner accepted this extension (plan Q1), and the F02 contract is amended in the same change

### Domain core (plain Python, test-first)

- [X] T013 [P] Write the independent oracle amortisation implementation (naive loop with `Fraction`) in `backend/tests/support/amortisation_oracle.py` (R27, SC-003)
- [X] T014 [P] Write failing unit and property tests for the amortisation engine (both interest methods, EMI closed form, rounding boundaries, final-row residual, rate-change versions, moratorium, part-payment events, Unknown inputs yielding no schedule) in `backend/tests/unit/loans/test_amortisation.py` and `backend/tests/property/loans/test_amortisation_oracle.py`
- [X] T015 Implement the amortisation engine in `backend/pfm/loans/domain/amortisation.py` using `Decimal` only; cite `data-model.md Loan.interest_method`, `Loan.emi_rounding` and `LoanTermVersion.effective_rate` (R8)
- [X] T016 [P] Write failing tests for the status and allocation rules (outstanding status Verified/Derived/Unknown, EMI status upcoming/paid/bounced/overdue, split allocation sum-to-payment, private interest-first allocation) in `backend/tests/unit/loans/test_status_allocation.py`
- [X] T017 Implement `backend/pfm/loans/domain/status.py` and `backend/pfm/loans/domain/allocation.py` per R3, R4 and R19, citing `data-model.md Repayment.principal_amount`, `Repayment.interest_amount` and `Repayment.charges_amount`
- [X] T018 [P] Implement value objects and money helpers (rates, percent, charge rule) in `backend/pfm/loans/domain/values.py`, citing `data-model.md Loan.prepayment_charge_rule` and `Loan.foreclosure_charge_rule`

### Core tables, security, API plumbing

- [X] T019 Create the core models and migration for `Loan`, `LoanTermVersion`, `Disbursal`, `Repayment`, `LoanCharge`, `LoanSettings`, `LenderScheduleRow` and `InterestCertificate` (needed by US3, US5 and the tax phase, so they live here) in `backend/pfm/loans/infrastructure/models.py` and `migrations/0001_initial.py`, with `tenant_id`, RLS, append-only triggers and the checks listed in data-model.md "Database invariants"; cite `data-model.md Loan.kind`, `Loan.repayment_pattern`, `Loan.lifecycle`, `LoanTermVersion.change_kind`, `Disbursal.recipient_kind`, `Repayment.split_status`, `Repayment.supersedes_id`, `LoanCharge.kind`, `LoanCharge.repayment_id`, `Disbursal.soa_row_id`, `Loan.maturity_date`, `Loan.bullet_amount`, `LenderScheduleRow.superseded_by_id`, `InterestCertificate.difference_interest`, `InterestCertificate.flagged`; `Repayment` is append-only, so verifying or correcting a split inserts a superseding row
- [X] T020 [P] Write failing integration tests for RLS, append-only triggers and fail-closed tenant scoping on the F05 tables in `backend/tests/integration/loans/test_rls_triggers.py`
- [X] T021 [P] Implement loan-number encryption, `last4`, blind index and the audited re-auth reveal using the F02 key service in `backend/pfm/loans/application/numbers.py`; cite `data-model.md Loan.loan_number_ciphertext`, `Loan.loan_number_last4`, `Loan.loan_number_blind` (R12)
- [X] T022 [P] Add loan audit vocabulary (create, change terms, close, reopen, record, correct, verify, import, reconcile, break, link, unlink) in `backend/pfm/loans/application/audit.py`
- [X] T023 [P] Add the common DRF plumbing (serializers for Money and OptionalMoney, problem-details mapping, Idempotency-Key handling reuse) in `backend/pfm/loans/api/common.py`
- [X] T024 [P] Implement `LoanSettings` read and update in `backend/pfm/loans/application/settings.py` and `backend/pfm/loans/api/settings_views.py` for `/loan-settings`; cite `data-model.md LoanSettings.soa_match_window_days`, `LoanSettings.rate_change_tolerance_pp`, `LoanSettings.ltv_warning_default_percent`, `LoanSettings.default_interest_method`, `LoanSettings.default_emi_rounding`, `LoanSettings.reminder_lead_days_instalment`, `LoanSettings.reminder_lead_days_target`
- [X] T025 Define the application ports in `backend/pfm/loans/application/ports.py` (`GoldValuation`, `CardEmiSource`, `ReaderKinds`, `AlertPublisher`) with null adapters in `backend/pfm/loans/infrastructure/adapters.py` (R17, R23, R10)
- [X] T026 [P] Generate the OpenAPI schema with drf-spectacular and wire the contract-diff test against `specs/007-loan-management/contracts/openapi.yaml` in `backend/tests/contract/test_loans_contract.py`
- [X] T128 Define the domain-event payload shapes (`LoanOverdue`, `LoanAlertRaised`, interest-due and commitment reminders) in `backend/pfm/loans/application/events.py` with a test in `backend/tests/unit/loans/test_event_payloads.py`: payloads carry loan id, kind and date only, no loan number and no amount unless the household has opted in (Principle X; F10 delivers)

**Checkpoint**: foundation ready, user stories can start.

---

## Phase 3: User Story 1 - Record a loan and see what is outstanding (Priority: P1) 🎯 MVP

**Goal**: add a loan with terms, holders and a verified or unknown outstanding; see all loans with totals.

**Independent Test**: add a home loan with ₹32,40,000.00 outstanding as of a date; the loan shows it Verified, the terms and next EMI date, the ledger balances; a loan with no outstanding shows Unknown; a gold loan in the mother's name counts as the owner's debt and is badged.

### Tests for User Story 1

- [X] T027 [P] [US1] Write failing integration tests for loan creation (backing F02 account, opening-balance entry, Unknown when omitted, holders versions, loan-number last4 only) in `backend/tests/integration/loans/test_create_loan.py`
- [X] T028 [P] [US1] Write failing acceptance tests for quickstart scenarios 1, 2, 3 and the loans-list totals (Unknown excluded and counted, card EMI marked) in `backend/tests/acceptance/loans/test_us1_register.py`
- [X] T029 [P] [US1] Write failing isolation tests for every US1 endpoint (cross-tenant and cross-member) in `backend/tests/isolation/test_loans_register.py`

### Implementation for User Story 1

- [X] T030 [US1] Implement `register_loan` in `backend/pfm/loans/application/register.py`: creates the F02 financial account (type by kind), holders and responsibility shares via `accounts.application`, the initial term version, the opening-outstanding posting via the F01 opening-balance template, and links the source document; cite `data-model.md Loan.financial_account_id`, `Loan.kind`, `Loan.sanctioned_amount`, `Loan.start_date`, `Loan.lender_institution_code`, `Loan.lender_person_id`
- [X] T031 [US1] Implement the derived-figures read model (outstanding with status and as-of, accrued interest, sanctioned-undisbursed, next due, remaining tenure, available limit) in `backend/pfm/loans/application/read_models.py` using `domain/status.py` (R3)
- [X] T032 [US1] Implement the loans list and totals service (basis responsibility or legal, unknown count, card EMI merge via `CardEmiSource`) in `backend/pfm/loans/application/loan_list.py` (R23, R24)
- [X] T033 [US1] Implement own-account disbursal recording (`Disbursal` with `loan_disbursal_to_account`, partly disbursed loans) in `backend/pfm/loans/application/disbursals.py`; cite `data-model.md Disbursal.amount`, `Disbursal.disbursal_date`, `Disbursal.recipient_kind`
- [X] T034 [US1] Implement `PATCH /loans/{id}`, `reveal-number` and the loan lifecycle `close` (refused unless balance is exactly zero) and `reopen` (with a reason, audited) in `backend/pfm/loans/application/lifecycle.py`; cite `data-model.md Loan.lifecycle` and `Loan.closed_on`
- [X] T035 [US1] Implement DRF serializers and views for `/loans`, `/loans/{id}`, `/loans/totals`, `/loans/{id}/reveal-number`, `/loans/{id}/close`, `/loans/{id}/disbursals` in `backend/pfm/loans/api/loans.py` and `backend/pfm/loans/api/urls.py`
- [X] T036 [P] [US1] Build the loans list page with totals bar, status badges and "Held in someone else's name" in `frontend/src/app/loans/page.tsx` and `frontend/src/components/loans/LoanCard.tsx` (inventory components only)
- [X] T037 [P] [US1] Build the three-step add-loan form in `frontend/src/app/loans/new/page.tsx` (what and who, terms, opening outstanding; plain-language copy; "Unknown" never ₹0.00)
- [X] T038 [P] [US1] Build the loan overview page shell with Tabs in `frontend/src/app/loans/[id]/page.tsx`
- [ ] T039 [P] [US1] Write Vitest component tests and a Playwright flow (add loan, see totals, light and dark axe) in `frontend/tests/loans/register.test.tsx` and `frontend/tests/e2e/loans-register.spec.ts`
- [X] T040 [US1] Implement `seed_dev_loans` (home loan, personal loan, gold loan in Mother's name, credit line, friend loan) in `backend/pfm/loans/infrastructure/management/commands/seed_dev_loans.py`

**Checkpoint**: loans can be recorded and listed; MVP value demonstrable.

---

## Phase 4: User Story 2 - Split every EMI into principal and interest (Priority: P1)

**Goal**: match each EMI debit to the loan, split it, reduce outstanding by principal, record interest and charges as expense, and show EMI status.

**Independent Test**: record three EMIs of ₹32,500.00; each splits (first ₹22,950.00 interest, ₹9,550.00 principal), outstanding falls by principal, only interest is expense; a bounced then represented EMI and an unmatched overdue EMI show the right status.

### Tests for User Story 2

- [X] T041 [P] [US2] Write failing property tests: principal never debits an expense account, split parts sum to the payment, outstanding falls by exactly the principal (SC-002) in `backend/tests/property/loans/test_repayment_split.py`
- [X] T042 [P] [US2] Write failing integration tests for repayment matching via `reclassify_split`, direct loan-payment posting, untracked payer, bounce then represent, overdue and recurring-item sync in `backend/tests/integration/loans/test_repayments.py`
- [X] T043 [P] [US2] Write failing acceptance tests for quickstart scenarios 4, 8 and 9 in `backend/tests/acceptance/loans/test_us2_emi.py`
- [X] T044 [P] [US2] Write failing isolation tests for the US2 endpoints in `backend/tests/isolation/test_loans_repayments.py`

### Implementation for User Story 2

- [X] T045 [US2] Implement the EMI recurring-item sync (create, change on term version, end) via the F01 recurring service in `backend/pfm/loans/application/emi_schedule.py`; cite `data-model.md Loan.recurring_item_id`, `Loan.emi_day`, `Loan.repaying_financial_account_id` (R5)
- [X] T046 [US2] Implement `record_repayment` (match existing bank entry or post new; schedule-derived split marked Derived, lender figure accepted as given; payer and untracked-payer variant) in `backend/pfm/loans/application/repayments.py`; cite `data-model.md Repayment.kind`, `Repayment.paid_on`, `Repayment.occurrence_date`, `Repayment.payer_person_id`, `Repayment.payer_untracked`, `Repayment.expected_entry_id`
- [X] T047 [US2] Implement `correct_split` via `reclassify_split` with a superseding repayment row in `backend/pfm/loans/application/repayments.py`; cite `data-model.md Repayment.split_status`
- [X] T048 [US2] Implement charges recording (processing fee, bounce, penal, late fee, tax on charge) and the loan cost summary in `backend/pfm/loans/application/charges.py`; cite `data-model.md LoanCharge.kind`, `LoanCharge.amount`, `LoanCharge.tax_amount` (R21)
- [X] T049 [US2] Implement the expected-EMI status view (upcoming, paid, bounced, overdue) in `backend/pfm/loans/application/expected_emis.py` and publish `LoanOverdue` events through `AlertPublisher` (F10 consumer), with payloads shaped by T128 (R4)
- [X] T050 [US2] Implement DRF views for `/loans/{id}/repayments`, `/repayments/{id}/correct-split`, `/expected-emis`, `/charges` in `backend/pfm/loans/api/repayments.py`
- [X] T051 [P] [US2] Build the Payments tab (repayments with split, status badges with text and icon, record payment dialog, charges) in `frontend/src/components/loans/PaymentsTab.tsx` and `frontend/src/app/loans/[id]/payments/page.tsx`
- [ ] T052 [P] [US2] Write Vitest and Playwright tests for recording an EMI and viewing status in `frontend/tests/loans/payments.test.tsx` and `frontend/tests/e2e/loans-emi.spec.ts`
- [X] T123 [P] [US2] Write failing tests and implement pre-EMI interest (interest only on the disbursed amount, recorded as interest expense with no principal reduction, repayment kind `interest_only`) in `backend/tests/integration/loans/test_pre_emi.py` and `backend/pfm/loans/application/repayments.py`

**Checkpoint**: US1 and US2 together deliver the core principal-is-not-expense rule.

---

## Phase 5: User Story 3 - Prove the outstanding against the lender's statement (Priority: P1)

**Goal**: import an SOA, pass the gate, match rows, correct differences by reclassification, and mark the loan reconciled.

**Independent Test**: import an SOA with 12 EMIs and one rate change; gate passes, rows match, outstanding equals closing principal, a planted difference is flagged and corrected on confirmation; a failing SOA goes to review and changes nothing.

### Tests for User Story 3

- [X] T053 [P] [US3] Write failing unit and property tests for the SOA gate (opening + disbursals − principal ± capitalised ± adjustments = closing) and the row matcher (window, amounts, reference) in `backend/tests/unit/loans/test_soa_gate_match.py` and `backend/tests/property/loans/test_soa_reconcile.py`
- [ ] T054 [P] [US3] Write failing golden-file tests for the InCred SOA reader using anonymised fixtures in `backend/tests/integration/loans/test_incred_reader.py`
- [X] T055 [P] [US3] Write failing integration tests for SOA import (manual, spreadsheet), overlap refusal, reconcile, break detection on a back-dated posting and the unmatched-row decision in `backend/tests/integration/loans/test_soa.py`
- [X] T056 [P] [US3] Write failing acceptance tests for quickstart scenarios 5, 6, 7 and 21 in `backend/tests/acceptance/loans/test_us3_soa.py`
- [X] T057 [P] [US3] Write failing isolation tests for the SOA endpoints in `backend/tests/isolation/test_loans_soa.py`

### Implementation for User Story 3

- [X] T058 [US3] Create the models and migration for `LoanSoa`, `LoanSoaRow`, `SoaMatch` with the period exclusion constraint (`btree_gist`) and append-only triggers in `backend/pfm/loans/infrastructure/models_soa.py` and `migrations/0002_soa.py`; cite `data-model.md LoanSoa.state`, `LoanSoa.gate_result`, `LoanSoa.period_start`, `LoanSoa.period_end`, `LoanSoaRow.row_kind`, `SoaMatch.state`, `SoaMatch.reasons`, `LoanSoa.platform_closing_at_import`
- [X] T059 [US3] Implement the SOA gate and matcher in `backend/pfm/loans/domain/soa.py` (pure Python) with the likely-causes logic (R11)
- [X] T060 [US3] Implement the `loan_soa` document kind adapter for the F03 reader registry (register in `apps.py`, gate, apply, review item on failure) in `backend/pfm/loans/application/soa_kind.py`, with the null fallback when F03 is absent (R10, plan Q5)
- [ ] T061 [US3] Implement the built-in InCred SOA reader definition as F03 reader data in `backend/pfm/loans/infrastructure/readers/incred_soa_v1.json` and register it, with anonymised fixtures in `tests/fixtures/anonymised/f05/`
- [X] T062 [US3] Implement SOA import for spreadsheet mapping and manual summary (original to the F09 vault first, then gate, then `LoanSoa` and rows); a statement covering several loans is split by the loan-number blind index into one `LoanSoa` per loan, each reconciled separately in `backend/pfm/loans/application/soa_import.py`
- [X] T063 [US3] Implement match proposal, confirmation (apply corrections with `reclassify_split`, mark splits Verified by inserting a superseding `Repayment` row, never updating one, bulk confirm), row resolution ("how was this paid?") and reconciled state in `backend/pfm/loans/application/soa_reconcile.py`; cite `data-model.md SoaMatch.difference_kind`, `SoaMatch.resolution_entry_id`, `Repayment.soa_row_id`
- [X] T064 [US3] Implement break detection by subscribing to the `EntriesPosted` event in `backend/pfm/loans/application/soa_breaks.py` and a nightly re-verification task in `backend/pfm/loans/infrastructure/tasks.py` (R11)
- [X] T065 [US3] Register the loan link target in the F09 link-target registry so SOAs, schedules, sanction letters and certificates link to loans, in `backend/pfm/loans/apps.py`
- [X] T066 [US3] Implement DRF views for `/loans/{id}/soas`, `/soas/{id}`, `matches/propose`, `matches/confirm`, `rows/{id}/resolve` in `backend/pfm/loans/api/soas.py`
- [X] T067 [P] [US3] Build the Statements tab and the reconcile screen (`SoaReconcilePanel`: Card, Table with Checkbox, Money, Alert) in `frontend/src/components/loans/SoaReconcilePanel.tsx` and `frontend/src/app/loans/[id]/soa/[soaId]/page.tsx`
- [ ] T068 [P] [US3] Write Vitest and Playwright tests for import, review of differences and reconcile in `frontend/tests/loans/soa.test.tsx` and `frontend/tests/e2e/loans-soa.spec.ts`

**Checkpoint**: P1 stories complete; loan figures are provable.

---

## Phase 6: User Story 4 - Track floating-rate changes (Priority: P2)

**Goal**: record rate, EMI and tenure changes with effective dates; keep past facts; recompute the future.

**Independent Test**: record a rate change with "tenure extended"; rate history, unchanged EMI, later projected end date and unchanged past EMIs are shown; an SOA whose implied rate differs raises a flag.

### Tests for User Story 4

- [X] T069 [P] [US4] Write failing unit and integration tests for term versions (effective date lookup, supersede, benchmark plus spread, moratorium with capitalised interest, recurring-item resync) in `backend/tests/unit/loans/test_terms.py` and `backend/tests/integration/loans/test_terms.py`
- [X] T070 [P] [US4] Write failing tests for the implied-rate comparison and tolerance (FR-014) in `backend/tests/unit/loans/test_implied_rate.py`
- [X] T071 [P] [US4] Write failing acceptance and isolation tests for quickstart scenario 15 and the `/terms` endpoints in `backend/tests/acceptance/loans/test_us4_rates.py` and `backend/tests/isolation/test_loans_terms.py`

### Implementation for User Story 4

- [X] T072 [US4] Implement term version recording and lookup in `backend/pfm/loans/application/terms.py`; cite `data-model.md LoanTermVersion.effective_from`, `LoanTermVersion.rate_kind`, `LoanTermVersion.fixed_rate`, `LoanTermVersion.benchmark_name`, `LoanTermVersion.spread`, `LoanTermVersion.emi_amount`, `LoanTermVersion.tenure_months_remaining`, `LoanTermVersion.supersedes_id`; resync the EMI recurring item after each change (R5, R7)
- [X] T073 [US4] Implement the moratorium and capitalised-interest posting (only when an SOA row shows it) in `backend/pfm/loans/application/capitalisation.py`; cite `data-model.md LoanTermVersion.moratorium_until`
- [X] T074 [US4] Implement the implied-rate calculation and the possible-unrecorded-rate-change flag in `backend/pfm/loans/domain/implied_rate.py` and wire it into SOA reconcile (`LoanSoa.implied_rate`, `LoanSoa.rate_change_flag`)
- [X] T075 [US4] Implement DRF views for `/loans/{id}/terms` in `backend/pfm/loans/api/terms.py`
- [X] T076 [P] [US4] Build the Rates tab (history, record a change form, benchmark and spread display) in `frontend/src/components/loans/RatesTab.tsx` with tests in `frontend/tests/loans/rates.test.tsx`

---

## Phase 7: User Story 5 - Schedule ahead and outstanding on a future date (Priority: P2)

**Goal**: past rows as facts, future rows as labelled projections, totals on a chosen date, lender schedule alongside.

**Independent Test**: for a loan with a verified outstanding, the projected schedule and outstanding six months ahead match the independent computation and are labelled projection with assumptions; a loan missing rate or tenure shows no projection and says why.

### Tests for User Story 5

- [X] T077 [P] [US5] Write failing integration tests for the schedule (fact rows vs projection rows), projection assumptions, Unknown-input refusal, totals on a future date including card EMIs and the lender-schedule comparison in `backend/tests/integration/loans/test_schedule.py`
- [X] T078 [P] [US5] Write failing acceptance and performance tests for quickstart scenario 12 and the schedule and totals budgets in `backend/tests/acceptance/loans/test_us5_projection.py` and `backend/tests/performance/test_loans_projection.py`

### Implementation for User Story 5

- [X] T079 [US5] Implement the schedule and projection service (facts from repayments, future from the engine, assumptions list, `projection_available` and reason) in `backend/pfm/loans/application/schedule.py` (R8, R9)
- [X] T080 [US5] Extend the totals service for future dates (sum of per-loan projections plus card EMI projections, labelled projection, Unknown excluded and counted) in `backend/pfm/loans/application/loan_list.py` (R24)
- [X] T081 [US5] Implement lender-schedule attach (spreadsheet or typed rows) and the difference highlighting in `backend/pfm/loans/application/lender_schedule.py`; cite `data-model.md LenderScheduleRow.due_date` and `LenderScheduleRow.emi`
- [X] T082 [US5] Implement DRF views for `/loans/{id}/schedule`, `/projection`, `/lender-schedule` in `backend/pfm/loans/api/schedule.py`
- [X] T083 [P] [US5] Build the Schedule tab (`ScheduleTable` with Fact/Projection badge, `ProjectionBanner` Alert with assumptions) and the date picker on the totals bar in `frontend/src/components/loans/ScheduleTable.tsx` and `frontend/src/components/loans/ProjectionBanner.tsx`
- [ ] T084 [P] [US5] Write Vitest and Playwright tests for the schedule, projection labels and the "owe today and on 31 March" timing check (SC-005) in `frontend/tests/loans/schedule.test.tsx` and `frontend/tests/e2e/loans-projection.spec.ts`

---

## Phase 8: User Story 6 - Part-payment and foreclosure calculators (Priority: P2)

**Goal**: both part-payment options and a foreclosure estimate, with assumptions, creating nothing.

**Independent Test**: a ₹2,00,000.00 part-payment on a ₹4,80,000.00 loan at 13.5% and a foreclosure quote match the independent computation, are labelled projection or estimate, and create no ledger rows.

### Tests for User Story 6

- [X] T085 [P] [US6] Write failing unit and property tests for both options (tenure never later, EMI never higher), charge rule and tax, foreclosure parts, and oracle equality in `backend/tests/unit/loans/test_calculators.py` and `backend/tests/property/loans/test_calculators.py`
- [X] T086 [P] [US6] Write failing integration tests that a calculator call creates zero ledger, repayment or audit-change rows, and acceptance tests for quickstart scenarios 13 and 14 in `backend/tests/integration/loans/test_calculators_no_write.py` and `backend/tests/acceptance/loans/test_us6_calculators.py`

### Implementation for User Story 6

- [X] T087 [US6] Implement the part-payment and foreclosure calculators in `backend/pfm/loans/domain/calculators.py` using the amortisation engine and charge rules; cite `data-model.md Loan.prepayment_charge_rule` and `Loan.foreclosure_charge_rule` (R13, R14)
- [X] T088 [US6] Implement the calculator application service and DRF views for `/calculators/part-payment` and `/calculators/foreclosure` (no idempotency key, no writes, `inputs_unknown` problem) in `backend/pfm/loans/application/calculators.py` and `backend/pfm/loans/api/calculators.py`
- [X] T089 [US6] Implement recording of an actual part-payment or foreclosure effect (`/loans/{id}/prepayment-effect`, term version, closure when balance is zero) in `backend/pfm/loans/application/prepayment_effect.py`; cite `data-model.md Repayment.effect` (R15)
- [X] T090 [P] [US6] Build the calculators page (`CalculatorForm`, results with assumptions, "Projection" and "Estimate. Confirm the exact amount with the lender." labels) in `frontend/src/app/loans/calculators/page.tsx` and `frontend/src/components/loans/CalculatorForm.tsx` with tests in `frontend/tests/loans/calculators.test.tsx`

---

## Phase 9: User Story 7 - Gold loans, credit lines and private loans (Priority: P2)

**Goal**: pledges and loan-to-value alerts for gold loans, credit lines with available limit, and private loans given or taken with optional terms, commitments and guidance.

**Independent Test**: a ₹1,50,000.00 gold loan against 40 g of 22 carat shows LTV 52.4% and the trigger rates; a ₹50,000.00 loan to a friend is a receivable; a "within 2 years" loan shows about ₹5,000.00 a month as guidance.

### Tests for User Story 7

- [X] T091 [P] [US7] Write failing unit tests for LTV, trigger rates (spec vector 52.4% and about ₹5,357 per gram), alert hysteresis and Unknown when no rate in `backend/tests/unit/loans/test_ltv.py`
- [X] T092 [P] [US7] Write failing unit and property tests for private-loan interest accrual (simple, compound), interest-first allocation, commitment suggestion and progress states in `backend/tests/unit/loans/test_private_loans.py` and `backend/tests/property/loans/test_private_loans.py`
- [X] T093 [P] [US7] Write failing integration tests for pledges and renewal (pledge history), credit-line limit and drawdowns, private loan given and taken postings, and gold-rate alert events in `backend/tests/integration/loans/test_gold_credit_private.py`
- [X] T094 [P] [US7] Write failing acceptance and isolation tests for quickstart scenarios 3, 10, 11, 16, 17, 18 in `backend/tests/acceptance/loans/test_us7_special_loans.py` and `backend/tests/isolation/test_loans_special.py`

### Implementation for User Story 7

- [X] T095 [US7] Create the models and migration for `Pledge`, `PledgeHistory`, `LoanAlertState`, `PrivateLoanTerms` in `backend/pfm/loans/infrastructure/models_special.py` and `migrations/0003_special.py`; cite `data-model.md Pledge.pledge_ref`, `Pledge.receipt_document_id`, `Pledge.weight_grams`, `Pledge.purity`, `Pledge.state`, `LoanAlertState.kind`, `LoanAlertState.armed`, `PrivateLoanTerms.commitment_kind`, `PrivateLoanTerms.interest_kind`, `PrivateLoanTerms.interest_due`
- [X] T096 [US7] Implement pledges, `POST /loans/{id}/pledges/{pledgeId}/release` (sets `Pledge.state` released and `released_on`) and renewal, and the public `pledges.list_active()` read DTO for F06, in `backend/pfm/loans/application/pledges.py` (R17)
- [X] T097 [US7] Implement LTV and trigger-rate computation in `backend/pfm/loans/domain/ltv.py` and the `/loans/{id}/ltv` service using the `GoldValuation` port in `backend/pfm/loans/application/ltv.py`; cite `data-model.md Loan.ltv_max_percent` and `Loan.ltv_warning_percent`
- [X] T098 [US7] Implement gold-rate alert evaluation (handler for `GoldRatePublished`, daily Celery fallback, `LoanAlertRaised` events, hysteresis) in `backend/pfm/loans/infrastructure/tasks.py` and `backend/pfm/loans/application/alerts.py`
- [X] T099 [US7] Implement credit-line fields (limit, available limit, drawdown over-limit warning) in `backend/pfm/loans/application/credit_lines.py`; cite `data-model.md Loan.credit_limit` and `Loan.limit_valid_to` (R18)
- [X] T100 [US7] Implement private-loan postings (receivable advance and repayment, borrowed liability, interest income or expense) and terms in `backend/pfm/loans/application/private_loans.py`; cite `data-model.md PrivateLoanTerms.interest_rate`, `PrivateLoanTerms.commitment_text`, `PrivateLoanTerms.target_date`, `PrivateLoanTerms.instalment_amount`, `PrivateLoanTerms.reminder_lead_days` (R19)
- [X] T101 [US7] Implement commitment guidance, interest-due and the F01 amount-varies recurring item for periodic interest in `backend/pfm/loans/domain/guidance.py` and `backend/pfm/loans/application/guidance.py`; publish reminders as events for F10
- [X] T102 [US7] Implement DRF views for `/loans/{id}/pledges`, `/ltv`, `/private-terms`, `/commitment-guidance`, `/interest-due` in `backend/pfm/loans/api/special.py`
- [X] T103 [P] [US7] Build `LtvPanel`, the Commitment panel and the credit-line limit display in `frontend/src/components/loans/LtvPanel.tsx` and `frontend/src/components/loans/CommitmentPanel.tsx` with tests in `frontend/tests/loans/special.test.tsx`
- [X] T121 [US7] Implement the interest-only and bullet repayment pattern (interest payments leave principal unchanged, maturity date and bullet amount, no EMI recurring item) in `backend/pfm/loans/application/bullet_loans.py`; cite `data-model.md Loan.repayment_pattern`, `Loan.maturity_date` and `Loan.bullet_amount` (FR-022)
- [X] T122 [P] [US7] Write tests for it (scenario: interest paid monthly, outstanding unchanged, bullet at maturity; also covers US7 scenario 2) in `backend/tests/integration/loans/test_bullet_loans.py`

---

## Phase 10: User Story 8 - Refinancing and loan history (Priority: P3)

**Goal**: link a new loan to the one it replaced atomically, and keep full history.

**Independent Test**: refinance a personal loan (₹1,20,000.00) into a ₹2,00,000.00 loan with ₹80,000.00 to savings; the old loan closes at zero, the new starts at ₹2,00,000.00, they are linked, and nothing counts as income or spending except fees. A direct-to-seller disbursal is not money received.

### Tests for User Story 8

- [X] T104 [P] [US8] Write failing property and integration tests for the refinance posting neutrality (SC-008), renewal keeping the pledge, balance transfer, and disbursal to a party in `backend/tests/property/loans/test_refinance.py` and `backend/tests/integration/loans/test_refinance.py`
- [X] T105 [P] [US8] Write failing acceptance and isolation tests for quickstart scenarios 19 and 20 in `backend/tests/acceptance/loans/test_us8_refinance.py` and `backend/tests/isolation/test_loans_refinance.py`

### Implementation for User Story 8

- [X] T106 [US8] Create the `LoanLink` model and migration in `backend/pfm/loans/infrastructure/models_links.py` and `migrations/0004_links.py`; cite `data-model.md LoanLink.kind` and `LoanLink.unlinks_link_id`
- [X] T107 [US8] Implement `record_refinance` (one atomic posting, fees, closing the old loan when zero) and `renew` in `backend/pfm/loans/application/refinance.py` (R20); cite `data-model.md Disbursal.closes_loan_id`
- [X] T108 [US8] Implement disbursal to a party (builder, dealer) using `SYS-LOAN-PURCHASE-PENDING` and the history read model in `backend/pfm/loans/application/disbursals.py` and `backend/pfm/loans/application/history.py` (R16)
- [X] T109 [US8] Implement DRF views for `/loans/{id}/refinance`, `/renew`, `/history` in `backend/pfm/loans/api/refinance.py`
- [X] T110 [P] [US8] Build the refinance dialog and the loan history page in `frontend/src/app/loans/[id]/history/page.tsx` and `frontend/src/components/loans/RefinanceDialog.tsx` with tests in `frontend/tests/loans/refinance.test.tsx`

---

## Phase 11: Tax records (FR-027)

**Purpose**: figures for F14, spanning several stories.

- [X] T111 [P] Write failing integration and acceptance tests for the tax summary and certificate difference (quickstart scenario 22) in `backend/tests/integration/loans/test_tax_summary.py`
- [X] T112 Implement the tax summary (interest paid, principal repaid, purpose, holders in force, flag) and interest-certificate storage in `backend/pfm/loans/application/tax.py` and `backend/pfm/loans/api/tax.py`; cite `data-model.md InterestCertificate.financial_year`, `InterestCertificate.interest_amount`, `Loan.purpose`
- [X] T113 [P] Build the certificate attach and tax view in the Documents tab in `frontend/src/components/loans/DocumentsTab.tsx` with tests in `frontend/tests/loans/documents.test.tsx`

---

## Phase 12: Polish & Cross-Cutting Concerns

- [X] T114 [P] Run the full cross-tenant and cross-member isolation sweep over every F05 endpoint and fix gaps in `backend/tests/isolation/test_loans_all_endpoints.py` (SC-009)
- [X] T115 [P] Add the contract test that no schema field is named password, PIN, CVV or OTP and no full loan number is serialised outside `reveal-number`, and that no route exists to pay, prepay or foreclose a loan (FR-028), in `backend/tests/contract/test_loans_no_secrets.py`
- [X] T116 [P] Add log and audit masking tests for loan numbers in `backend/tests/integration/loans/test_masking.py`
- [ ] T117 [P] Run the Playwright axe scan in light and dark mode over all `/loans` pages and fix violations, and the token lint for raw colour and spacing in `frontend/tests/e2e/loans-a11y.spec.ts`
- [ ] T118 Run `quickstart.md` scenarios 1–24 end to end on the anonymised fixtures, record measured timings against the performance budgets, and record the estimate against the actual run time in the PR (constitution, Bounded run time)
- [X] T119 [P] Confirm 100% line and branch coverage for `pfm.loans` and the extended ledger and accounts code, listing any `pragma: no cover` with its justification in the PR
- [X] T120 [P] Update `docs/` references (feature catalogue status, architecture module list) if the plan's module list changed, and confirm the plan's open questions Q1–Q14 are still recorded as resolved (owner decision 2 Dec 2026) in `specs/007-loan-management/plan.md`
- [X] T124 [P] Add performance tests with measured budgets: loans list under 1 s, calculators under 500 ms, SOA reconciliation proposals under 2 s, in `backend/tests/performance/test_loans_budgets.py`
- [ ] T125 [P] Add a Playwright timed flow for SC-007 (import and reconcile one annual SOA that passes the gate in under 5 minutes of owner time) in `frontend/tests/e2e/loans-soa-timing.spec.ts`
- [X] T126 [P] Add audit assertions for every F05 change operation (terms, rate, split correction, reconciliation, refinancing link, closure, reopen; FR-029) in `backend/tests/integration/loans/test_audit_records.py`
- [X] T129 [P] Write contract tests for the F05 ports and events against [contracts/ports.md](contracts/ports.md) (`ReaderKinds`, `GoldValuation`, `CardEmiSource`, `AlertPublisher` events, pledge read DTO) using the null adapters in `backend/tests/contract/test_loans_ports.py`, so F03, F06, F10, F15 and F19 can adopt them later

---

## Dependencies & Execution Order

- **Phase 1** then **Phase 2** (blocking). Within Phase 2: T128 after T025; T006→T007; T010→T011; T013, T014→T015; T016→T017; T019 before T020 and everything storing loan data; T025 before US3, US7.
- **US1 (Phase 3)** needs Phase 2 and is the MVP.
- **US2 (Phase 4)** needs US1.
- **US3 (Phase 5)** needs US2 (repayments to match); F03 reader work is optional until F03 exists.
- **US4 (Phase 6)** needs US1 and US2; its flag wires into US3.
- **US5 (Phase 7)** needs US1 and US4 (term versions); can start after US2 with fixed terms. The lender-schedule model is created in Phase 2 (T019), so US5 does not depend on US3.
- **US6 (Phase 8)** needs the amortisation engine (Phase 2) and US1; independent of US3 to US5.
- **US7 (Phase 9)** needs US1 and US2; gold alerts need the F06 adapter only for real rates.
- **US8 (Phase 10)** needs US1, US2 and the F02 closing rule; renewal needs US7 pledges.
- **Phase 11** needs US2 and US3. **Phase 12** is last.

### Parallel opportunities

- Setup tasks T003–T005; Phase 2 test tasks T006, T010, T013, T014, T016, T020, T026; extension tasks T008, T009, T012.
- After US2, US4, US6 and US7 can proceed in parallel by different people; frontend tasks marked [P] run beside backend work once the contract is stable.

## Implementation Strategy

- **MVP (User Story 1 only)**: Phases 1, 2 and 3. Delivers the loan register, opening outstanding with status, totals and the loans list. Add US2 straight after, since the principal-is-not-expense rule is the core promise.
- **Incremental delivery**: US1 → US2 → US3 (all P1, the provable core) → US4, US5, US6, US7 (P2, any order after US2) → US8 (P3) → tax records → polish.
- Every phase ends with its tests green at 100% coverage before the next begins.

## Cross-feature note from F13 (EMI optimizer)

F13 (EMI optimizer, `specs/015-emi-optimizer`) added the pure multi-prepayment simulator to this feature: `backend/pfm/loans/domain/simulation.py` and `backend/pfm/loans/application/simulator.py` (`simulate_state`, `state_for`, `charge_for`), with a parity test against `calculators.part_payment`. Still wanted here: lock-in, minimum prepayment, per-year maximum and permitted-option fields on the loan (F13 reads them as empty today), and a fix so `reduce_emi` on a loan with a stated EMI lowers the EMI (it currently equals `reduce_tenure`). F13's contract fake `backend/tests/unit/optimizer/fakes.py` stays as the pure-domain test double.
