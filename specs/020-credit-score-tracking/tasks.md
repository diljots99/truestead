---

description: "Task list for F20 Credit Score Tracking"
---

# Tasks: Credit Score Tracking

**Input**: Design documents from `specs/020-credit-score-tracking/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory and the gate is 100% line and branch
coverage. Matching, the reading check, flag derivation, suggestion arithmetic and masking are written
test-first: in every phase write the test tasks first and confirm they fail before implementing.

**Organization**: Tasks are grouped by user story (US1–US6 from spec.md) so each story can be built,
tested and demonstrated on its own once the foundation is in place.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US6).
- Field constraints are cited as `data-model.md Entity.field`; the data model is the source of truth.

## Path Conventions

- Backend module: `backend/pfm/credit/{domain,application,infrastructure,api}/`
- Backend tests: `backend/tests/{unit,property,integration,contract,isolation,acceptance}/credit/`
- Frontend: `frontend/src/app/credit/`, `frontend/src/components/credit/`, `frontend/tests/`
- Fixtures: `tests/fixtures/anonymised/f20/` (synthetic only; never a real report)

## Before you start: prerequisites and fakes

F01, F02 and F09 are required. F03, F05, F10 and F19 are **not** needed to build F20: ports with fakes
stand in (plan.md assumptions A1–A6). Real adapters are registered by those features when they land.

---

## Phase 1: Setup

- [x] T001 Create the `pfm.credit` module skeleton with `domain`, `application`, `infrastructure`, `api` packages and register it in `backend/config/settings` app list (settings change only)
- [x] T002 Add import-linter contracts in `.importlinter`: `credit` may import only `pfm.common`, `pfm.audit.application`, `pfm.identity.application`, `pfm.documents.application`; no module imports `credit` internals except `credit.application.summaries`
- [ ] T003 [P] Add F20 variable names (blind-index key reuse, `CREDIT_AI_READING_ENABLED`, `CREDIT_USE_FAKE_PROVIDERS`) to `.env.example` (names only)
- [x] T004 [P] Create test package skeletons `backend/tests/{unit,property,integration,acceptance}/credit/` and `frontend/tests/credit/`
- [ ] T005 [P] Add the six shared reference datasets with `dataset_version` in `backend/pfm/credit/domain/reference/`: `lender_aliases_v1.json`, `credit_type_map_v1.json`, `adverse_status_map_v1.json`, `bureau_scales_v1.json`, `credit_suggestion_templates_v1.json` (R7, R9, R16; data-model.md "Shared reference data")

---

## Phase 2: Foundational (blocks every story)

**Ports, access rule, tables and fakes that every story uses.**

- [x] T006 [P] Write failing tests for `can_view_member` (owner yes; member only for own `Person`; Person without login owner-only; no other actor) in `backend/tests/unit/credit/test_access.py`
- [x] T007 Implement `can_view_member` and a `visible_member_ids(actor)` helper in `backend/pfm/credit/application/access.py` (R4)
- [x] T008 [P] Define ports `ReportReading`, `PlatformCreditAccounts`, `Reminders`, `BureauFeed` and their DTOs in `backend/pfm/credit/application/ports.py` (R3, R6, R11, R19)
- [x] T009 [P] Implement null and fake adapters (fake candidate pool, outstanding-as-of, payment status, statement date, reminders, report reader) in `backend/pfm/credit/infrastructure/adapters/` for dev and tests
- [x] T010 [P] Implement the report schema `ReadResult` (score block, personal details, accounts with payment-month strips, enquiries, summary counts) in `backend/pfm/credit/domain/schema.py`
- [x] T011 Create migration `0001` for `BureauReport`, `ReportPersonalDetail`, `ReportAccount`, `ReportPaymentMonth`, `ReportEnquiry` with `tenant_id`, RLS, check constraints and the update trigger on printed columns in `backend/pfm/credit/infrastructure/migrations/0001_reports.py`; cite data-model.md `BureauReport.bureau`, `BureauReport.report_date`, `BureauReport.score`, `BureauReport.score_status`, `BureauReport.state`, `BureauReport.report_ref_hash`, `ReportAccount.ownership`, `ReportAccount.number_last4`, `ReportAccount.match_state`, `ReportAccount.status_class`, `ReportPaymentMonth.month`, `ReportPaymentMonth.days_past_due`, `ReportPaymentMonth.class`, `ReportEnquiry.enquiry_date`
- [x] T012 Create migration `0002` for `EnquiryMark`, `AccountLink`, `CrossCheckFlag`, `Dispute`, `Suggestion`, `LenderAlias`, `CreditSetting`, `CreditMemberSetting` with RLS, the exactly-one-subject check on `Dispute` and unique indexes in `backend/pfm/credit/infrastructure/migrations/0002_decisions.py`; cite data-model.md `CrossCheckFlag.kind`, `CrossCheckFlag.state`, `Dispute.status`, `Dispute.flag_id`, `Dispute.enquiry_id`, `Dispute.report_account_id`, `Dispute.bureau`, `Dispute.notes`, `Suggestion.state`, `CreditSetting.utilisation_threshold`, `CreditSetting.dispute_review_interval_days`, `CreditSetting.rule_switches`, `CreditSetting.non_reporting_kinds`, `AccountLink.decision`, `EnquiryMark.enquiry_key`
- [x] T013 Implement Django models and tenant-scoped repositories for all tables in `backend/pfm/credit/infrastructure/models.py` and `repositories.py`
- [x] T014 [P] Implement field-level encryption helpers and keyed-hash functions (tradeline key, enquiry key, report ref hash) using the F02 per-tenant keys in `backend/pfm/credit/infrastructure/crypto.py` (R8, R13, R14)
- [x] T015 Register the vault link targets `credit_report` and `credit_dispute` (visibility = `can_view_member`) and the `credit_report` document type request in `backend/pfm/credit/infrastructure/apps.py` (R2, assumption A1). Depends on F09's registry hook; until it exists, register against the in-repo fake registry in `backend/pfm/credit/infrastructure/adapters/fake_link_registry.py` (add it here) so tests run, and switch to F09's registry when it lands
- [x] T016 [P] Create the DRF app skeleton, URL router under `/api/v1/credit`, problem-details handling and the 404-not-403 access wrapper in `backend/pfm/credit/api/urls.py` and `api/base.py`
- [x] T017 [P] Add tenant-isolation and role test harness (owner, member with login, member without login, other household) in `backend/tests/isolation/credit/conftest.py`
- [ ] T018 [P] Create the synthetic report generator (four bureaus, password-protected, no-score, changed layout, planted count mismatch) in `backend/pfm/credit/infrastructure/management/commands/load_f20_fixtures.py` writing to `tests/fixtures/anonymised/f20/`, also seed the platform records (loans, cards, institutions) that match the synthetic reports except for the planted differences, and extend `seed_dev_household` with members Self, Spouse and Mother
- [ ] T019 [P] Add the generated frontend API client types for the credit contract (`pnpm generate:api`) and the `/credit` navigation entry in `frontend/src/app/credit/layout.tsx`
- [ ] T110 **Owner action:** supply one anonymised real-layout report per bureau (CIBIL, Experian, Equifax, CRIF High Mark), with personal identifiers redacted by the owner before it enters the repository, stored under `tests/fixtures/anonymised/f20/real-layout/` with the expected score, account count and enquiry count in a sidecar JSON. Required before T028 and T021; a bureau with no real sample ships its reader marked "synthetic only" and the report screen says so (Principle V)

**Checkpoint**: tables, access rule, ports with fakes and fixtures exist; user stories can start.

---

## Phase 3: User Story 1 - Upload a bureau report and see my score (P1) 🎯 MVP

**Goal**: A report stored in the vault is read into score, details, accounts, payment history and
enquiries, passes the reading check or goes to review (recording nothing), and is shown with masked
personal details.

**Independent test**: Quickstart scenarios 1, 2, 3, 12 and the personal-details part of 13.

### Tests for US1 (write first)

- [x] T020 [P] [US1] Write failing property and unit tests for `reading_check` (a dropped account or enquiry is always caught; totals compared as exact decimals; no-score allowed) in `backend/tests/{unit,property}/credit/test_reading_check.py`
- [ ] T021 [P] [US1] Write failing golden-file tests for the four built-in readers against the synthetic reports **and the owner-supplied anonymised real-layout reports from T110** (scores, accounts, enquiries read exactly; SC-001) in `backend/tests/integration/credit/test_golden_readers.py`
- [x] T022 [P] [US1] Write failing tests for personal-detail masking and reveal (masked everywhere; reveal needs re-auth; audit without values) in `backend/tests/{unit,integration}/credit/test_personal_details.py`
- [x] T023 [P] [US1] Write failing integration tests for create, duplicate (byte and report-number), needs-review-records-nothing, reassign and state transitions in `backend/tests/integration/credit/test_reports.py`
- [ ] T024 [P] [US1] Write failing contract tests for `/credit/reports*` and `/credit/overview` against `contracts/openapi.yaml` in `backend/tests/contract/test_credit_reports_contract.py`
- [x] T025 [P] [US1] Write isolation tests for every report endpoint and the link target (cross-household, cross-member, no-login member) in `backend/tests/isolation/credit/test_reports_isolation.py`

### Implementation for US1

- [x] T026 [P] [US1] Implement `reading_check` in `backend/pfm/credit/domain/reading_check.py` (R5)
- [x] T027 [P] [US1] Implement personal-detail masks and `mask_for_external` in `backend/pfm/credit/domain/masking.py` (R12, R13)
- [ ] T028 [P] [US1] Implement (after T110 supplies real-layout samples) the four built-in report readers as declarative definitions with sample reports in `backend/pfm/credit/infrastructure/readers/{cibil,experian,equifax,crif}.yaml`, registered through the `ReportReading` adapter (R3, assumption A2; if F03 cannot host the kind, implement the fallback `backend/pfm/credit/domain/layouts.py`)
- [x] T029 [US1] Implement report orchestration (create from document id, read, check, record in one transaction, duplicate detection, needs-review, rerun, reassign with identity check, supersede) in `backend/pfm/credit/application/reports.py`; cite data-model.md `BureauReport.state`, `BureauReport.report_ref_hash`, `BureauReport.identity_check`, `ReportAccount.status_class` (R2, R14, R15)
- [x] T030 [US1] Implement personal-detail storage, masked listing and re-auth-gated reveal in `backend/pfm/credit/application/details.py`; cite data-model.md `ReportPersonalDetail.kind`, `ReportPersonalDetail.masked`
- [x] T031 [US1] Implement the Celery task that reads a report asynchronously and the rerun task in `backend/pfm/credit/infrastructure/tasks.py`
- [x] T032 [US1] Implement report, overview, personal-details and reveal endpoints with serializers in `backend/pfm/credit/api/reports.py` and `api/serializers.py`; reveal responses set `Cache-Control: no-store`
- [x] T033 [US1] Write audit records for import, state change, reassign, supersede and reveal in `backend/pfm/credit/application/reports.py` and `details.py` (FR-015)
- [ ] T034 [P] [US1] Build the reports list and upload entry (vault dropzone then assign member) in `frontend/src/app/credit/reports/page.tsx`
- [ ] T035 [P] [US1] Build the report detail page (score or "no score — insufficient history", bureau, date, member, masked details with re-auth reveal, review-queue view of failed comparisons) in `frontend/src/app/credit/reports/[id]/page.tsx` using Card, Badge, MaskedNumber, Freshness line, Alert
- [x] T036 [P] [US1] Build the overview page (per member latest score per bureau, age, next refresh due) in `frontend/src/app/credit/page.tsx`
- [ ] T037 [US1] Add Vitest and Playwright (with axe, light and dark) tests for US1 routes in `frontend/tests/credit/us1.spec.ts`
- [x] T111 [US1] Implement the external-use path: masked preview of exactly what would be sent (`mask_for_external`), owner confirmation, audit record with sample hash, destination and masking version, disabled by default, in `backend/pfm/credit/application/external_use.py` and `backend/pfm/credit/api/external.py` per `POST /credit/reports/{id}/external-preview` and `POST /credit/reports/{id}/external-submissions` in the contract (FR-002a, R12)
- [ ] T112 [P] [US1] Write failing contract and unit tests for the external-use endpoints (no identifier survives masking for generated reports; submission without preview refused; audit written) in `backend/tests/contract/test_credit_external_contract.py` and `backend/tests/property/credit/test_masking.py`
- [x] T113 [US1] Implement email intake: `create_from_collected(document_id, member_id, bureau)` in `backend/pfm/credit/application/reports.py` setting `source = email`, called by F03's mailbox collection for watched senders, with an integration test using the fake collector in `backend/tests/integration/credit/test_email_intake.py` (FR-001, assumption A6)
- [ ] T114 [US1] Implement the credit side of assistant-built readers and AI reading: accept report samples (masked via T111) in the `ReportReading` port adapter, save household readers only when all attached samples pass `reading_check`, and the owner-enabled AI-reading adapter (off unless `CREDIT_AI_READING_ENABLED`) whose output must pass the same check, in `backend/pfm/credit/infrastructure/adapters/report_reading.py` with tests in `backend/tests/integration/credit/test_reader_fix.py` (FR-002a, R3)
- [ ] T038 [US1] Add the acceptance test for SC-001 and SC-006 (all four bureaus read exactly, including the T110 real-layout reports; no unmasked identifier in any view, export, log or audit) in `backend/tests/acceptance/credit/test_us1.py`

**Checkpoint**: reports can be imported, read, checked and viewed. This is the MVP.

---

## Phase 4: User Story 2 - Find accounts I did not know about (P1)

**Goal**: Every report account is matched, possibly matched or unknown against platform records, with
owner decisions that persist; unknown accounts are flagged prominently.

**Independent test**: Quickstart scenarios 4, 5 and 6.

### Tests for US2 (write first)

- [x] T039 [P] [US2] Write failing property tests for `match_account` (account built from a candidate always matches it; no candidate never matches; tie never `matched`; permutation-invariant) in `backend/tests/property/credit/test_matching.py`
- [x] T040 [P] [US2] Write failing unit tests for lender normalisation and alias resolution (shared and household layers, precedence) in `backend/tests/unit/credit/test_lenders.py`
- [x] T041 [P] [US2] Write failing tests for tradeline key stability and carried decisions in `backend/tests/{unit,property}/credit/test_tradeline.py`
- [x] T042 [P] [US2] Write failing integration tests for cross-check, provider-coverage notice, not-on-report listing (expected vs missing), matching by legal holder when responsibility is held by a family member (R-060 edge case), and link, not-mine, expected-absent, prefill in `backend/tests/integration/credit/test_crosscheck.py`
- [ ] T043 [P] [US2] Write failing contract and isolation tests for `/credit/reports/{id}/accounts` and `/credit/report-accounts/*` in `backend/tests/contract/test_credit_accounts_contract.py` and `backend/tests/isolation/credit/test_accounts_isolation.py`

### Implementation for US2

- [x] T044 [P] [US2] Implement lender normalisation and alias resolution in `backend/pfm/credit/domain/lenders.py` (R7)
- [x] T045 [P] [US2] Implement tradeline and enquiry key inputs in `backend/pfm/credit/domain/tradeline.py` (R8)
- [x] T046 [US2] Implement `match_account` with stored evidence in `backend/pfm/credit/domain/matching.py` (R6)
- [x] T047 [US2] Implement the cross-check service (candidate pool fetch, match, persist, carry decisions, not-on-report classification, provider list) in `backend/pfm/credit/application/crosscheck.py`; cite data-model.md `ReportAccount.match_state`, `ReportAccount.match_decision_source`, `AccountLink.decision`, `AccountLink.active`
- [x] T048 [US2] Implement link, not-mine (with dispute created in the same transaction), expected-absent, candidate listing, prefill and `accounts.link` for owning features in `backend/pfm/credit/application/accounts.py`; cite data-model.md `AccountLink.platform_record_ref`, `LenderAlias.alias_norm`; write an audit record for every link, not-mine, expected-absent and alias confirmation (FR-015; R8, R18)
- [x] T049 [US2] Implement the `unknown_account`, `possible_match_unconfirmed` and `missing_from_report` flags in `backend/pfm/credit/domain/flags.py` and a minimal `derive_flags` persistence in `backend/pfm/credit/application/flags.py` (full set in US3; T049, T061, T062 and T077 all edit `domain/flags.py` and `application/flags.py`, so do them in that order, not in parallel)
- [x] T050 [US2] Run cross-check automatically after a report is recorded (extend `reports.py` and the task in `tasks.py`) so the unknown-account count is stored before the report is first opened (SC-004, R22)
- [x] T051 [US2] Implement the accounts, candidates, link, not-mine, expected-absent and prefill endpoints in `backend/pfm/credit/api/accounts.py`; add the unknown count, possible-match count and providers to the report detail response; include the `guarantee_obligations` list (guarantor accounts, kept out of the member's debt) in the accounts view (spec US2 #5)
- [ ] T052 [P] [US2] Build the accounts view (matched, possible, unknown first; not-on-report list; provider-coverage notice) in `frontend/src/components/credit/AccountMatchRow.tsx` and `frontend/src/app/credit/reports/[id]/accounts`
- [ ] T053 [P] [US2] Build the link, add-as-record (opens the owning form with the prefill), and not-mine dialogs in `frontend/src/components/credit/AccountActions.tsx`
- [ ] T054 [US2] Add Vitest component tests (100% thresholds) and Playwright and axe tests for US2 flows in `frontend/tests/credit/us2.spec.ts`
- [ ] T115 [US2] Add a bounded, timed test: from opening a recorded report to the unknown-account count shown in under 15 seconds on the seeded data; state the estimate and the actual time in the test output (SC-004; bounded run time) in `backend/tests/acceptance/credit/test_us2_timing.py`
- [ ] T116 [US2] Implement the same-account-across-bureaus comparison (accounts from other bureaus' latest reports linked to the same platform record, with differing fields) in `backend/pfm/credit/application/crosscheck.py` and `GET /credit/report-accounts/{accountId}/bureau-comparison` in `backend/pfm/credit/api/accounts.py`, with unit, contract and isolation tests (spec edge case; R24)
- [ ] T117 [P] [US2] Show the bureau comparison on the report-account detail in `frontend/src/components/credit/BureauComparison.tsx` with a component test
- [ ] T055 [US2] Add the acceptance test for SC-002 and SC-004 (100% of unknown accounts flagged; zero wrong silent matches; count visible on open) in `backend/tests/acceptance/credit/test_us2.py`

**Checkpoint**: the open Union Bank question is answerable from an uploaded report.

---

## Phase 5: User Story 3 - Spot problems on the report (P1)

**Goal**: Late payments, adverse statuses, overdue amounts, balance differences, closed-but-open
accounts and guarantor accounts are flagged with platform comparison; rule-based suggestions show facts.

**Independent test**: Quickstart scenarios 7 and 8.

### Tests for US3 (write first)

- [x] T056 [P] [US3] Write failing property tests for flag idempotency (derive twice = same flags; owner state kept; condition gone → cleared, not deleted) in `backend/tests/property/credit/test_flags.py`
- [x] T057 [P] [US3] Write failing unit tests for each flag rule (late with platform agrees, disagrees and unknown; adverse map; balance difference with unknown platform balance not zero; closed-reported-open delay; guarantor note) in `backend/tests/unit/credit/test_flag_rules.py`
- [x] T058 [P] [US3] Write failing property and unit tests for utilisation and payment-to-threshold (brings utilisation to or below threshold; one paisa less does not; ceiling at the paisa) in `backend/tests/{unit,property}/credit/test_utilisation.py`
- [x] T059 [P] [US3] Write failing tests for suggestion rules and templates, including banned-content scans (no prediction, no product or lender copied from anywhere but the report) and facts-hash dismissal in `backend/tests/unit/credit/test_suggestions.py`
- [ ] T060 [P] [US3] Write failing contract and isolation tests for `/credit/flags*`, `/credit/suggestions*` and `/credit/settings` in `backend/tests/contract/test_credit_flags_contract.py` and `backend/tests/isolation/credit/test_flags_isolation.py`

### Implementation for US3

- [x] T061 [US3] Implement the remaining flag rules in `backend/pfm/credit/domain/flags.py` (late payment, adverse status, overdue, balance difference, closed reported open, guarantor or joint) (R9)
- [x] T062 [US3] Extend `derive_flags` persistence with upsert, owner-state preservation and `cleared` handling in `backend/pfm/credit/application/flags.py`; cite data-model.md `CrossCheckFlag.subject_key`, `CrossCheckFlag.state`, `CrossCheckFlag.severity`, `CrossCheckFlag.cleared_reason`
- [x] T063 [P] [US3] Implement utilisation and payment-to-threshold (Decimal, no float) in `backend/pfm/credit/domain/utilisation.py` (R16)
- [x] T064 [US3] Implement suggestion rules, fixed template rendering and facts hash in `backend/pfm/credit/domain/suggestions.py`; cite data-model.md `Suggestion.facts`, `Suggestion.facts_hash`, `Suggestion.state` (R16)
- [x] T065 [US3] Implement the suggestions service (generate per report, dismissal audited, re-open on changed facts) in `backend/pfm/credit/application/suggestions.py`; dismissals write an audit record (FR-017a)
- [x] T066 [US3] Implement settings and lender-alias management in `backend/pfm/credit/application/settings.py`; cite data-model.md `CreditSetting.utilisation_threshold`, `CreditSetting.balance_difference_tolerance`, `CreditSetting.closed_open_delay_days`, `CreditSetting.integration_enabled`, `CreditMemberSetting.refresh_interval_months`; every setting and alias change writes an audit record (FR-015)
- [x] T067 [US3] Implement recheck (`POST /credit/reports/{id}/recheck`) and the Celery task that rechecks when a platform record changes (event handler) in `backend/pfm/credit/application/crosscheck.py` and `infrastructure/tasks.py`
- [x] T068 [US3] Implement flag, suggestion, settings and lender-alias endpoints in `backend/pfm/credit/api/flags.py`, `suggestions.py`, `settings.py`
- [ ] T069 [P] [US3] Build the flag list with kind-specific fact rows and the platform comparison (`PlatformCompare`) in `frontend/src/components/credit/FlagList.tsx` and `PlatformCompare.tsx`; amounts through Money, unknown platform balance shown as unknown
- [x] T070 [P] [US3] Build the suggestions page and `SuggestionCard` (facts, rule and version shown; dismiss only; no action buttons) in `frontend/src/app/credit/suggestions/page.tsx`
- [ ] T071 [P] [US3] Build the credit settings page (thresholds, rule switches, tolerances, refresh interval, household aliases) in `frontend/src/app/settings/credit/page.tsx`
- [ ] T072 [US3] Add Vitest component tests (100% thresholds) and Playwright and axe tests for US3 flows in `frontend/tests/credit/us3.spec.ts`
- [ ] T073 [US3] Add the acceptance test for SC-003 and SC-008 (100% planted problems flagged; suggestion amounts equal hand computation; no prediction or product text) in `backend/tests/acceptance/credit/test_us3.py`

---

## Phase 6: User Story 4 - Review enquiries (P2)

**Goal**: Enquiries are listed, marked recognised or not, markings persist across reports, and
unrecognised ones are flagged.

**Independent test**: Quickstart scenario 9.

- [x] T074 [P] [US4] Write failing tests for marking, carry-over to later reports and the `unrecognised_enquiry` flag in `backend/tests/{unit,integration}/credit/test_enquiries.py`
- [ ] T075 [P] [US4] Write failing contract and isolation tests for `/credit/enquiries*` in `backend/tests/contract/test_credit_enquiries_contract.py` and `backend/tests/isolation/credit/test_enquiries_isolation.py`
- [x] T076 [US4] Implement enquiry listing, marking and carrying `EnquiryMark` into new reports in `backend/pfm/credit/application/enquiries.py`; cite data-model.md `EnquiryMark.recognised`, `EnquiryMark.enquiry_key`, `ReportEnquiry.recognised`, `ReportEnquiry.enquiry_key`; audit every mark and change (FR-015)
- [x] T077 [US4] Add the `unrecognised_enquiry` rule to `backend/pfm/credit/domain/flags.py` and the dispute-unrecognised-enquiry suggestion in `domain/suggestions.py`
- [x] T078 [US4] Implement the enquiry endpoints in `backend/pfm/credit/api/enquiries.py`
- [ ] T079 [P] [US4] Build the enquiries page and per-report enquiry list with the mark control in `frontend/src/app/credit/enquiries/page.tsx`
- [ ] T080 [US4] Add Vitest component tests (100% thresholds) and Playwright and axe tests in `frontend/tests/credit/us4.spec.ts`

---

## Phase 7: User Story 5 - Score history per bureau and what changed (P2)

**Goal**: Per-bureau score series (never combined) and factual differences between consecutive reports.

**Independent test**: Quickstart scenario 10.

- [x] T081 [P] [US5] Write failing property tests for `diff_reports` (diff(a, a) empty; opened and closed are mirror images; no cause field in the output schema) in `backend/tests/{unit,property}/credit/test_differences.py`
- [x] T082 [P] [US5] Write failing integration tests for history (separate series, "no score" point is null not zero, out-of-order upload slots by date, refresh-overdue note) in `backend/tests/integration/credit/test_history.py`
- [ ] T083 [P] [US5] Write failing contract tests for `/credit/history` and `/credit/differences` in `backend/tests/contract/test_credit_history_contract.py`
- [x] T084 [US5] Implement `diff_reports` in `backend/pfm/credit/domain/differences.py` (R10)
- [x] T085 [US5] Implement history and differences services, including the previous-report lookup per member and bureau, in `backend/pfm/credit/application/history.py`
- [x] T086 [US5] Implement the history and differences endpoints in `backend/pfm/credit/api/history.py`
- [x] T087 [US5] Build the new `ScoreHistoryChart` component (one series per bureau on its own scale, keyboard-navigable points, data-table alternative, every state) in `frontend/src/components/credit/ScoreHistoryChart.tsx`, and add it to `design-system/components.md` with its written reason (Principle XII)
- [ ] T088 [P] [US5] Build the history page with the differences list in `frontend/src/app/credit/history/page.tsx`
- [ ] T089 [US5] Add Vitest component tests (100% thresholds) and Playwright and axe tests in `frontend/tests/credit/us5.spec.ts`

---

## Phase 8: User Story 6 - Track disputes and refresh reminders (P3)

**Goal**: Disputes are recorded with documents and suggested resolution; refresh and dispute-review
reminders are scheduled through F10.

**Independent test**: Quickstart scenario 11.

- [x] T090 [P] [US6] Write failing unit tests for the corrected-item rules per subject kind and for exactly-one-subject validation in `backend/tests/unit/credit/test_disputes.py`
- [x] T091 [P] [US6] Write failing integration tests for dispute create, status change, suggested resolution after a corrected later report, document links and reminder scheduling and rescheduling in `backend/tests/integration/credit/test_disputes_reminders.py`
- [ ] T092 [P] [US6] Write failing contract and isolation tests for `/credit/disputes*` in `backend/tests/contract/test_credit_disputes_contract.py` and `backend/tests/isolation/credit/test_disputes_isolation.py`
- [x] T093 [US6] Implement the corrected-item rules in `backend/pfm/credit/domain/disputes.py` (R17)
- [x] T094 [US6] Implement dispute service (create, update, confirm suggested resolution, link documents through F09, mark reviewed) in `backend/pfm/credit/application/disputes.py`; cite data-model.md `Dispute.status`, `Dispute.resolved_on`, `Dispute.reference`, `Dispute.last_reviewed_on`, `Dispute.resolution_suggested_by_report_id`; audit create, status change and confirmation of a suggested resolution (FR-015)
- [x] T095 [US6] Set `resolution_suggested_by_report_id` during cross-check of a newer same-bureau report in `backend/pfm/credit/application/crosscheck.py`
- [ ] T096 [US6] Implement reminder scheduling (`credit_report_refresh`, `credit_dispute_review`, minimal text with no score or account detail) through the `Reminders` port in `backend/pfm/credit/application/reminders.py` and the Celery tasks in `infrastructure/tasks.py`; expose next due dates on the overview
- [x] T097 [US6] Implement the dispute endpoints in `backend/pfm/credit/api/disputes.py`
- [ ] T098 [P] [US6] Build the disputes page and dispute detail with documents and the confirm-resolution action in `frontend/src/app/credit/disputes/page.tsx`
- [ ] T099 [US6] Add Vitest component tests (100% thresholds) and Playwright and axe tests in `frontend/tests/credit/us6.spec.ts`

---

## Phase 9: Polish and cross-cutting

- [x] T100 Implement the owner-only `credit.application.summaries` (latest score, open flag counts) used by other modules and its isolation tests in `backend/pfm/credit/application/summaries.py` and `backend/tests/isolation/credit/test_summaries.py` (FR-016; OQ-4 resolved: the F21 assistant and F13 get no credit data)
- [ ] T101 (moved: now T111 in Phase 3, because reader building and AI reading need masking from US1 on)
- [ ] T102 Implement deletion handling (owner decision on OQ-9, 2 Dec 2026: score, date and bureau points remain unless the owner picks "delete all data from this report"): F09 impact preview lists dependent credit rows, report marked superseded, "delete all data from this report" purge in `backend/pfm/credit/application/reports.py` (data-model.md "Retention and deletion")
- [x] T103 [P] Add the no-bureau-access guard: static check forbidding HTTP clients in `pfm.credit` outside the two owner-enabled adapters, a schema test rejecting credential-like field names, and the egress-blocked acceptance run in `backend/tests/acceptance/credit/test_no_bureau_access.py` (SC-005)
- [x] T104 [P] Add a schema test that no model or response has a field predicting a score or naming a product, and that no grant endpoint exists for credit data (FR-016, FR-017) in `backend/tests/contract/test_credit_schema_rules.py`
- [ ] T105 [P] Add the cross-household and cross-member isolation sweep over every endpoint, vault link target, reminder and summary function (SC-007) in `backend/tests/isolation/credit/test_sweep.py`
- [x] T106 [P] Add audit-coverage tests: every import, cross-check decision, enquiry mark, dispute, dismissal and setting change writes a record (FR-015) in `backend/tests/integration/credit/test_audit.py`
- [ ] T107 Run the full quickstart (scenarios 1–15) against the seeded data and record estimated and actual run times in `specs/020-credit-score-tracking/quickstart.md` notes
- [ ] T108 Verify 100% line and branch coverage on the backend and 100% lines, branches, functions and statements on the frontend (Vitest/v8), import-linter, ruff, mypy, OpenAPI contract diff and the pre-ship UI checklist from `DESIGN_RULES.md` for all credit routes in light and dark mode
- [x] T118 [P] Add a credit-side test that no assistant or health-score reader can obtain credit data (the summaries function refuses non-owners and no assistant tool is registered for it) in `backend/tests/isolation/credit/test_no_assistant_access.py` (OQ-4)
- [ ] T109 [P] Update `docs/architecture.md` (credit module, privacy rule, ports) and the F09, F03, F02, F05, F10, F19 and F21 task lists with the cross-feature changes (including the F21 exclusion of credit data) listed in plan.md "Changes to other modules and docs"

---

## Dependencies and execution order

- **Phase 1** → **Phase 2** (blocks everything) → user stories.
- **US1** (MVP) first. **US2** needs US1's recorded reports. **US3** needs US2's cross-check and flags.
  **US4** needs US1 (and the flag module from US2). **US5** needs US1 only (can run in parallel with US2 to US4).
  **US6** needs US2 and US3 (disputes link flags) and US4 for enquiry disputes.
- Within a story: tests (failing) → domain → application → API → frontend → acceptance.
- **Phase 9** after the stories it touches; T100, T103 to T106 can start once US3 is done. T110 (owner action) must finish before T021 and T028; T111 to T114 follow T027 and T029; T116 follows T047.

## Parallel opportunities

- Phase 2: T006, T008, T009, T010, T014 to T019 touch different files.
- US1: T020 to T025 (tests) together; T026, T027, T028 together; T034 to T036 together.
- After US1: US2 and US5 can proceed in parallel (different files).
- US3: T056 to T060 together; T063 with T061; T069 to T071 together.

## Implementation strategy

1. **MVP = Phases 1, 2 and 3 (US1)**: reports imported, read, checked and viewable with masked details.
2. **Increment 1 = US2**: the unknown-account cross-check (the feature's main value, answers the Union Bank question).
3. **Increment 2 = US3**: problem flags and suggestions. US1 to US3 are the three P1 stories and together are the first release.
4. **Increment 3 = US4 and US5**, then **US6**, then Phase 9.
5. Keep F03, F05, F10 and F19 behind ports with fakes until they land; do not block F20 on them (plan.md A1 to A6; OQ-3 resolved: ship order follows the catalogue, with the provider-coverage notice).
