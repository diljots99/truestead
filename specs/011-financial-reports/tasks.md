---

description: "Task list for F11 Financial Reports"
---

# Tasks: Financial Reports

**Input**: Design documents from `specs/011-financial-reports/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory. Statement builders are money logic, so
they are written test-first, and the coverage gate is 100% line and branch. In every phase, write the test
tasks first and confirm they fail before you implement.

**Organization**: Tasks are grouped by user story (US1–US9 from spec.md). Guest access and share links
(FR-016a, FR-016b) belong to US6 (sharing exports) and carry that label. Period resolution is foundational
because every story needs it; US5 adds the comparison and monthly layouts.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US9).
- Field constraints are cited as `data-model.md Entity.field`. The data model is the source of truth for
  them; owner decisions Q1–Q10 (accept plan defaults, 2 Dec 2026) are in plan.md.

## Path Conventions

- Backend module: `backend/pfm/reporting/{domain,application,infrastructure,api}/`
- Backend tests: `backend/tests/{unit,property,integration,contract,isolation,acceptance,performance}/reporting/`
- Frontend: `frontend/src/app/reports/`, `frontend/src/components/reports/`, `frontend/tests/`
- Fixtures: `tests/fixtures/anonymised/f11/`

## Before you start: prerequisites from other features

| Needed | From | First phase that needs it |
|---|---|---|
| Ledger queries, categories with versioned tags, periods and locking | F01 (`specs/001-ledger-core/tasks.md`: US2, US9) | Phase 2 |
| Account classification, shares as of a date, balances | F02 (`specs/002-account-management/tasks.md`) | Phase 2 |
| Vault documents (stored exports) | F03 (`specs/003-document-vault/`) | Phase 7 (US6) |
| Loan, card, investment schedules and valuations | specs 006, 007, 009 | Phase 10 (US8) and later lines; behind ports with a "not available yet" note |
| Dashboard consumes `positions` | spec 010 | Polish |

Tasks cite the owner decision they implement (Q1–Q10 in plan.md, accepted 2 Dec 2026).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: module skeleton, new dependencies, boundary contracts, CI wiring.

- [X] T001 Create the `reporting` module skeleton with `domain/`, `application/`, `infrastructure/`, `api/` packages and register the app in `backend/pfm/reporting/__init__.py` and `backend/config/settings/base.py`
- [ ] T002 Add `openpyxl`, `weasyprint` and `argon2-cffi` to `backend/pyproject.toml`; add Pango and the Noto Sans font to the backend Docker image and `docker-compose.yml` notes in `docs/local-development.md`
- [X] T003 [P] Add the import-linter contract for `reporting` (may use only `ledger.application`, `accounts.application`, `documents.application`, `identity.application`, `audit.application`) in `.importlinter`
- [X] T004 [P] Add reporting paths to the coverage config and the float/`FloatField` lint rule scope in `backend/pyproject.toml`
- [ ] T005 [P] Create fixture folders `tests/fixtures/anonymised/f11/{A,B,C}/{seed,expected}` with a `HOWTO.md` describing how expected figures are derived independently of the code
- [X] T006 [P] Add `.env.example` variable names only for share-link and report settings, including `REPORTS_REAUTH_WINDOW_SECONDS` (default 300, plan.md Technical Context), names only in `.env.example`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: classification, periods, stamping, drill descriptors, ports and the shared formatter that every story needs. No story work before this phase is done.

- [X] T007 [P] Write failing unit tests for period resolution (month, quarter, FY quarter, FY April–March, calendar year, custom, to-date flag) in `backend/tests/unit/reporting/test_periods.py`
- [X] T008 Implement `ReportClass` enum and period resolution in `backend/pfm/reporting/domain/periods.py` and `backend/pfm/reporting/domain/classes.py` per `data-model.md ReportParams.period` and research R2
- [X] T009 [P] Write failing unit tests for the Indian digit-grouping formatter and masked-number handling in `backend/tests/unit/reporting/test_formatting.py`
- [X] T010 Implement the shared money formatter (lakh/crore grouping, negatives, unknown shown as unknown) in `backend/pfm/reporting/domain/formatting.py`
- [X] T011 [P] Define report value objects (`ReportParams`, `Stamp`, `Statement`, `Section`, `Line`, `Check`, `Note`, `DrillDescriptor`) in `backend/pfm/reporting/domain/model.py` matching the Result schema in `data-model.md`; validation per `data-model.md ReportParams.type`, `ReportParams.schedule_kind`, `ReportParams.period`, `ReportParams.comparison`, `ReportParams.view`, `ReportParams.scope`
- [X] T012 [P] Define the facts ports (`LedgerFacts`, `AccountClassifier`, `Shares`, `Valuations` (each valuation carries `valuation_date` and `published_at`, a requirement placed on F06 in plan.md), `RealisedGains`, `LoanSchedules`, `CardSchedules`) as protocols with in-memory fakes in `backend/pfm/reporting/domain/ports.py` and `backend/tests/unit/reporting/fakes.py`
- [X] T013 Add the ledger application functions `category_totals_as_of`, `flows_by_leg`, `equity_postings`, `category_tree_as_of` and `lines_for_drill_down` in `backend/pfm/ledger/application/queries.py` with integration tests in `backend/tests/integration/ledger/test_report_queries.py` (tag cut-off per F01 research R6)
- [X] T014 Make F01 category-tree changes (rename, merge, move) append-only and versioned, so `category_tree_as_of(cutoff)` returns the tree as it was (Q8 decision); coordinate as an amendment in `backend/pfm/ledger/application/categories.py` with tests in `backend/tests/integration/ledger/test_category_tree_versions.py`
- [X] T015 Add `classify()` and `responsibility_shares_as_of()` to `backend/pfm/accounts/application/` with tests in `backend/tests/integration/accounts/test_report_ports.py`
- [X] T016 Implement the adapters from ports to ledger and accounts application functions in `backend/pfm/reporting/infrastructure/facts.py`
- [X] T017 Implement stamp builder, data-state rule (final only when locking on and every touched month locked; Q1) and result hashing (SHA-256 of canonical JSON) in `backend/pfm/reporting/domain/stamp.py` per `data-model.md GeneratedReport.data_state`, `GeneratedReport.to_date`, `GeneratedReport.incomplete`, `GeneratedReport.valuation_dates`, `GeneratedReport.result_hash`
- [X] T018 [P] Write failing property tests for hashing stability (key order, decimal formatting) in `backend/tests/property/reporting/test_hash.py`
- [X] T019 Create the migration for `GeneratedReport` with RLS, immutability trigger and constraints in `backend/pfm/reporting/infrastructure/migrations/0001_generated_report.py` per `data-model.md GeneratedReport.name`, `GeneratedReport.params`, `GeneratedReport.generated_by`, `GeneratedReport.checks`, `GeneratedReport.result`, `GeneratedReport.saved`, `GeneratedReport.superseded_by`, `GeneratedReport.source_index`
- [X] T020 Add the tenant-scoped repository and the audit events (save, rename, remove, regenerate) in `backend/pfm/reporting/infrastructure/repository.py`
- [X] T021 Add the API skeleton, permission classes (members within own scope; guests rejected everywhere except `/guest/*`) and URL routes in `backend/pfm/reporting/api/{urls,permissions}.py`
- [X] T022 Implement the reconciliation-check framework (`Check` result, registry, runner used by `generate`) in `backend/pfm/reporting/domain/checks.py`, with unit tests in `backend/tests/unit/reporting/test_checks.py`; later stories only register their checks
- [ ] T023 [P] Add the contract test harness (schemathesis against `contracts/openapi.yaml`), regenerate the TypeScript client with `pnpm generate:api` and fail CI when the client or schema drifts from the contract, in `backend/tests/contract/test_reporting_contract.py` and `frontend/package.json`

**Checkpoint**: periods, stamping, ports, shared formatter and the empty API are ready.

---

## Phase 3: User Story 1 - Income and expense statement (Priority: P1) 🎯 MVP

**Goal**: income and expense statement for a period, excluding transfers, card payments, principal and asset purchases, with uncategorised shown.

**Independent Test**: generate the statement for seeded household A and confirm each line equals its category's posted entries, no balance-sheet account appears, net savings = income − expenses, and drill-down lists the entries.

### Tests for User Story 1 (write first)

- [X] T024 [P] [US1] Unit tests for the income and expense builder (category tree subtotals, Uncategorised line and warning, refund making a negative expense, interest and fees lines, "no activity" message for a member with no records, `started_mid_period` note for accounts first tracked inside the period) in `backend/tests/unit/reporting/test_income_expense.py`
- [X] T025 [P] [US1] Property tests: no balance-sheet account ever reaches the statement; net savings = income − expenses; allocation loses no paisa in `backend/tests/property/reporting/test_income_expense_props.py`
- [X] T026 [P] [US1] Integration test against PostgreSQL for the ledger-backed facts (tag cut-off, scope) in `backend/tests/integration/reporting/test_income_expense_facts.py`

### Implementation for User Story 1

- [X] T027 [US1] Implement the income and expense builder in `backend/pfm/reporting/domain/income_expense.py` (research R3; realised gains line fed by the `RealisedGains` port, empty with a `port_unavailable` note until F06; emit the `no_activity` and `started_mid_period` notes)
- [ ] T028 [US1] Add the EPF/NPS lines to the income statement (employer contribution as income with an offsetting asset increase, EPS shown separately and not in net savings; Q7 decision) in `backend/pfm/reporting/domain/income_expense.py`, with tests whose net savings equals F07's definition in `backend/tests/unit/reporting/test_retirement_lines.py`
- [X] T029 [US1] Implement the responsibility and legal view and household/member scope filter in `backend/pfm/reporting/domain/views.py` (Q4 decision: account share version on the entry date)
- [X] T030 [US1] Implement drill-down resolution (descriptor to entries or valuations, paginated, with total) in `backend/pfm/reporting/application/drill_down.py`
- [X] T031 [US1] Implement the `generate` application service (params → facts → builders → checks → stamp) in `backend/pfm/reporting/application/generate.py`
- [X] T032 [US1] Implement `POST /reports/generate` and `POST /reports/drill-down` plus `GET /report-periods` in `backend/pfm/reporting/api/reports.py` per the contract
- [X] T033 [P] [US1] Build `StatementTable`, `ReportStamp`, `CheckBadge` components with all states in `frontend/src/components/reports/` with Vitest tests (research R15)
- [ ] T034 [P] [US1] Build `PeriodPicker` (month, quarter, financial year, calendar year, custom) in `frontend/src/components/reports/PeriodPicker.tsx` with tests
- [ ] T035 [US1] Build the report builder and statement view pages with drill-down drawer in `frontend/src/app/reports/` and a Playwright flow in `frontend/tests/e2e/reports-income.spec.ts`

**Checkpoint**: US1 works alone and is the MVP.

---

## Phase 4: User Story 5 - Periods and comparisons (Priority: P1)

**Goal**: comparison columns and month-by-month layouts whose totals equal the period report.

**Independent Test**: generate Q3 FY 2026-27 with a monthly layout; the three months sum to the quarter; a to-date period is stamped.

- [X] T036 [P] [US5] Unit tests for comparison columns (previous period, same period last year, change in rupees and percent, null percent on zero base) in `backend/tests/unit/reporting/test_comparisons.py`
- [X] T037 [P] [US5] Property test: monthly columns sum to the period total for any entry set (`monthly_sums` check) in `backend/tests/property/reporting/test_monthly_sums.py`
- [X] T038 [US5] Implement comparison and monthly layout in `backend/pfm/reporting/domain/columns.py` using one grouped read per statement (research R6)
- [X] T039 [US5] Register the `monthly_sums` check and add to-date stamping in `backend/pfm/reporting/domain/checks.py` and `backend/pfm/reporting/domain/stamp.py`
- [X] T040 [US5] Add comparison and layout controls to the report builder in `frontend/src/app/reports/` with component tests

---

## Phase 5: User Story 2 - Balance sheet (Priority: P1)

**Goal**: balance sheet at a date with the net-worth movement reconciling exactly.

**Independent Test**: balance sheets for two dates; assets − liabilities = net worth; the movement ties; unknown values listed and report incomplete.

- [X] T041 [P] [US2] Unit tests for the balance sheet builder (grouping by class, market vs cost basis, notes for unknown values and stale prices, items held in others' names marked) in `backend/tests/unit/reporting/test_balance_sheet.py`
- [X] T042 [P] [US2] Property tests: assets − liabilities = net worth; `net_worth_movement` ties for any posting set (research R4, no plug) in `backend/tests/property/reporting/test_balance_sheet_props.py`
- [ ] T043 [US2] Add foreign-currency handling per Q5 decision (balance sheet at report-date rate, income and expense at transaction-date rate, revaluation under other movements, rate dates in notes) in `backend/pfm/reporting/domain/currency.py` with unit tests in `backend/tests/unit/reporting/test_currency.py`
- [X] T044 [US2] Implement the balance sheet builder in `backend/pfm/reporting/domain/balance_sheet.py` (basis default `market`, per `data-model.md ReportParams.basis`; Q5 and Q6 decisions)
- [X] T045 [US2] Implement the net-worth movement (net savings, change in market value, other movements listed from equity postings) and the `net_worth_equation` and `net_worth_movement` checks in `backend/pfm/reporting/domain/net_worth_movement.py`
- [X] T046 [US2] Implement the `positions` public interface (`net_worth`, `net_savings`) in `backend/pfm/reporting/application/positions.py` and `GET /positions/net-worth` in `backend/pfm/reporting/api/positions.py` (research R12, Q2)
- [X] T047 [P] [US2] Integration test against PostgreSQL for balance and share-version facts as of a date in `backend/tests/integration/reporting/test_balance_sheet_facts.py`
- [ ] T048 [US2] Add the balance sheet and movement view with basis and view switches in `frontend/src/app/reports/` with a Playwright check in `frontend/tests/e2e/reports-balance-sheet.spec.ts`

---

## Phase 6: User Story 3 - Cash flow statement (Priority: P1)

**Goal**: cash flow whose sections total to the change in cash exactly, with failures shown.

**Independent Test**: for a quarter, day-to-day + investing + borrowing + opening-balance line = closing − opening cash; a card purchase appears in day-to-day and borrowing and not twice.

- [X] T049 [P] [US3] Unit tests for per-leg classification (income/expense, investing, borrowing, equity line, own transfers cancel, card purchase and bill payment) in `backend/tests/unit/reporting/test_cash_flow.py`
- [X] T050 [P] [US3] Property test: for any balanced entry set the sections sum to the change in cash; a deliberately removed leg yields a failing check, not a hidden one (`cash_flow_ties`) in `backend/tests/property/reporting/test_cash_flow_props.py`
- [X] T051 [US3] Implement the cash flow builder and `cash_flow_ties` check in `backend/pfm/reporting/domain/cash_flow.py` (research R5, Q10)
- [ ] T052 [US3] Add the cash flow view and failure banner in `frontend/src/app/reports/` with component tests

---

## Phase 7: User Story 6 - Export and sharing (Priority: P1)

**Goal**: Excel and PDF exports with re-authentication, audit and vault storage; guest access and share links serving the stored copies.

**Independent Test**: export the annual pack; XLSX cells equal the screen, PDF pages carry the stamp, re-auth was required, the export is audited and stored; a guest and a share link reach only what was granted and are refused after expiry or revocation.

### Tests for User Story 6 (write first)

- [X] T053 [P] [US6] Integration tests for export atomicity (kill mid-export leaves no vault document) and re-auth requirement (accepted at 299 s, refused at 301 s) in `backend/tests/integration/reporting/test_export.py`
- [X] T054 [P] [US6] Acceptance tests: XLSX read-back equals the report; PDF text has the stamp on every page; account numbers masked; formula-injection prefixing in `backend/tests/acceptance/reporting/test_export_fidelity.py`
- [X] T055 [P] [US6] Isolation matrix for guests (every route other than `/guest/*` returns 403; expiry and revocation refused) and share links (identical 404s; lock after 10 failures; download limit race) in `backend/tests/isolation/test_reporting_sharing.py`
- [X] T056 [P] [US6] Unit tests for share-link rules (default 7 days, max 30, max downloads, state derivation) and guest grant rules in `backend/tests/unit/reporting/test_sharing_rules.py`

### Implementation for User Story 6

- [X] T057 [US6] Create migrations for `ReportExport`, `GuestGrant`, `GuestGrantExport`, `GuestAccessEvent`, `ShareLink`, `ShareLinkAccessEvent`, `DownloadTicket` and the non-tenant `PublicAccessLog` (unknown-token events, no owner access) with RLS (tenant tables) and append-only triggers in `backend/pfm/reporting/infrastructure/migrations/0002_exports_sharing.py` per `data-model.md ReportExport.report_id`, `ReportExport.format`, `ReportExport.status`, `ReportExport.document_id`, `ReportExport.content_hash`, `ReportExport.failure_reason`, `ReportExport.reauthenticated_at`, `ReportExport.idempotency_key`, `GuestGrant.guest_user_id`, `GuestGrant.status`, `GuestGrant.expires_at`, `GuestGrant.periods`, `GuestGrant.pack_kinds`, `GuestGrant.invited_email`, `GuestGrantExport` (composite keys include `tenant_id`), `ShareLink.export_id`, `ShareLink.token_hash`, `ShareLink.password_hash`, `ShareLink.expires_at`, `ShareLink.max_downloads`, `ShareLink.download_count`, `ShareLink.failed_attempts`, `ShareLink.locked_until`, `ShareLink.revoked_at`, `DownloadTicket.ticket_hash`, `DownloadTicket.expires_at`, `DownloadTicket.used_at`, `GuestAccessEvent.action`, `ShareLinkAccessEvent.outcome`
- [X] T058 [P] [US6] Implement the Excel renderer (one sheet per statement and schedule, `Decimal` cells with two-decimal format, `Check` sheet, formula-injection guard; receives only masked `last4` account identifiers, never full numbers) in `backend/pfm/reporting/infrastructure/render_xlsx.py`
- [ ] T059 [P] [US6] Implement the PDF renderer (WeasyPrint, escaped templates, repeated headers, per-page stamp, embedded font; receives only masked `last4` account identifiers) in `backend/pfm/reporting/infrastructure/render_pdf.py` and `backend/pfm/reporting/infrastructure/templates/pdf/`
- [X] T060 [US6] Add the vault document kind `generated_report` in `backend/pfm/documents/application/` and the vault adapter in `backend/pfm/reporting/infrastructure/vault.py`
- [X] T061 [US6] Implement the export service and Celery task (freeze report, render, store, audit; delete temp object on failure; report failure to the owner; set `ReportExport.reauthenticated_at` and `ReportExport.idempotency_key`, status moves forward only per `data-model.md ReportExport.status`) in `backend/pfm/reporting/application/export.py` and `backend/pfm/reporting/infrastructure/tasks.py`
- [X] T062 [US6] Implement `/report-exports` endpoints (create with re-auth within `REPORTS_REAUTH_WINDOW_SECONDS` and Idempotency-Key, status, audited content download) in `backend/pfm/reporting/api/exports.py`
- [ ] T063 [US6] Extend `identity` with the `guest` role, expiry and invitation (single-use link plus MFA enrolment; Q3 decision; invitation email carries no amounts or account details, Principle X) in `backend/pfm/identity/application/guests.py` with tests; add the public invitation endpoints `/public/guest-invitations/{token}` and `/accept` in `backend/pfm/reporting/api/guest_invitations.py`
- [X] T064 [US6] Implement guest grant services and `/guest-grants` endpoints (invite, change, revoke, access log; each export must fall inside the grant's `periods` and `pack_kinds`; `status` `expired` is derived on read, no stored flag; tax summary packs from F14 are accepted in `pack_kinds` only once F14 exists, Q3) per `data-model.md GuestGrant.periods`, `GuestGrant.pack_kinds`, `GuestGrant.expires_at`, `GuestGrant.invited_email` in `backend/pfm/reporting/application/guests.py` and `backend/pfm/reporting/api/guest_grants.py`
- [X] T065 [US6] Implement the guest portal endpoints `/guest/packs` and `/guest/packs/{exportId}/content` (expiry checked per request, events audited) in `backend/pfm/reporting/api/guest_portal.py`
- [ ] T066 [US6] Implement share-link services (expiry default 7 days and maximum 30 days per `data-model.md ShareLink.expires_at`, `ShareLink.max_downloads` ≥ 1, export must be `succeeded` per `ShareLink.export_id`, 256-bit token stored as hash, Argon2 password, atomic download counter, tickets, rate limits, uniform errors, audit) in `backend/pfm/reporting/application/share_links.py`
- [X] T067 [US6] Mark share links `removed` and refuse access when their vault document is deleted (Q9 decision), with an audit event, in `backend/pfm/reporting/application/share_links.py` and a vault deletion hook
- [X] T068 [US6] Implement `/share-links` owner endpoints and the public `/public/share-links/{token}/{unlock,content}` endpoints with security headers in `backend/pfm/reporting/api/share_links.py` and `backend/pfm/reporting/api/public_share.py`
- [ ] T069 [P] [US6] Build the export dialog (format, re-auth prompt, progress, failure) and exports list in `frontend/src/app/reports/exports/` with tests
- [ ] T070 [P] [US6] Build the owner sharing screen (guests, grants, links, access logs, revoke) in `frontend/src/app/settings/sharing/` with tests
- [X] T071 [P] [US6] Build the public share page (minimal chrome, password form, download) in `frontend/src/app/s/[token]/page.tsx` and the guest home in `frontend/src/app/guest/` with tests
- [ ] T072 [US6] Playwright flow: generate → drill down → export with re-auth → share link → download in `frontend/tests/e2e/reports-export-share.spec.ts`

---

## Phase 8: User Story 4 - Trial balance (Priority: P2)

**Goal**: trial balance at a date, with optional zero-balance accounts.

**Independent Test**: month-end trial balance nets to zero; every account's balance equals its ledger balance; zero accounts appear when asked.

- [X] T073 [P] [US4] Unit and property tests for the trial balance builder and `trial_balance_nets` check in `backend/tests/unit/reporting/test_trial_balance.py` and `backend/tests/property/reporting/test_trial_balance_props.py`
- [X] T074 [US4] Implement the trial balance builder over the F01 trial-balance query with `include_zero_balances` per `data-model.md ReportParams.include_zero_balances` in `backend/pfm/reporting/domain/trial_balance.py`
- [ ] T075 [US4] Add the trial balance view with the zero-balance toggle in `frontend/src/app/reports/` with tests

---

## Phase 9: User Story 7 - Saved reports and reproducibility (Priority: P2)

**Goal**: saved reports regenerate identically for locked periods; provisional ones show what changed.

**Independent Test**: lock October, save, post later entries and a price update, regenerate: identical hash; for an unlocked month, a back-dated entry shows changed lines and causing entries.

- [X] T076 [P] [US7] Unit tests for the difference engine (changed lines, added/removed/retagged entry ids) in `backend/tests/unit/reporting/test_differences.py`
- [X] T077 [P] [US7] Acceptance test for locked-period reproducibility (including a correction posted in a later month and price updates) in `backend/tests/acceptance/reporting/test_reproducibility.py`
- [X] T078 [US7] Implement `source_index` capture and the difference engine in `backend/pfm/reporting/domain/differences.py` per `data-model.md GeneratedReport.source_index`
- [X] T079 [US7] Implement save, rename, remove and regenerate (outcomes identical, differences, integrity alert with audit; `GeneratedReport.name`, `GeneratedReport.superseded_by`) in `backend/pfm/reporting/application/saved_reports.py`
- [X] T080 [US7] Implement `/saved-reports` endpoints in `backend/pfm/reporting/api/saved_reports.py`
- [ ] T081 [US7] Build the saved reports list and the difference view in `frontend/src/app/reports/saved/` with tests

---

## Phase 10: User Story 8 - Supporting schedules (Priority: P2)

**Goal**: schedules that total to the statements.

**Independent Test**: each schedule's total equals its statement line (`schedule_ties`).

- [X] T082 [P] [US8] Unit tests for each schedule builder and the `schedule_ties` check in `backend/tests/unit/reporting/test_schedules.py`
- [X] T083 [US8] Implement the accounts, receivables and payables, and category detail schedules in `backend/pfm/reporting/domain/schedules/`
- [X] T084 [US8] Implement the loans, cards and investments schedules behind their ports, with a `port_unavailable` note until specs 006, 007 and 009 land, in `backend/pfm/reporting/domain/schedules/`
- [X] T085 [US8] Implement the annual pack assembler (all statements and schedules, one grouped read set reused) in `backend/pfm/reporting/application/pack.py`
- [ ] T086 [US8] Add schedule views and the annual pack option to the report builder in `frontend/src/app/reports/` with tests

---

## Phase 11: User Story 9 - Worked test households (Priority: P2)

**Goal**: independent proof that every line is right.

**Independent Test**: for each of A, B and C, the annual pack matches the expected CSVs to the paisa.

- [X] T087 [P] [US9] Author household A (simple salaried) seed and hand-computed expected statements in `tests/fixtures/anonymised/f11/A/`
- [ ] T088 [P] [US9] Author household B (multi-member, loans, EMI card, investments, gold, company receivables) in `tests/fixtures/anonymised/f11/B/`
- [ ] T089 [P] [US9] Author household C (edge cases: refund over spend, back-dated correction, opening balances mid-year, foreign-currency account, member with no activity, stale price) in `tests/fixtures/anonymised/f11/C/`
- [X] T090 [US9] Implement `load_worked_household` management command in `backend/pfm/reporting/infrastructure/management/commands/load_worked_household.py`
- [X] T091 [US9] Acceptance test comparing every statement and schedule line with `expected/` in `backend/tests/acceptance/reporting/test_worked_households.py`

---

## Phase 12: Polish & Cross-Cutting Concerns

- [ ] T092 [P] Performance test: 5-year fixture, income statement and balance sheet for a year each under 1 s, annual pack generated under 10 s and exported under 30 s (SC-005), plus a Playwright timing of the owner flow in `backend/tests/performance/reporting/test_pack_timing.py`
- [ ] T093 [P] Isolation tests for every report, export, guest and link endpoint across households and members (SC-008) in `backend/tests/isolation/test_reporting_isolation.py`
- [ ] T094 [P] Add the `docs/roadmap.md` and cross-feature requirement notes for F06 (`published_at`) and F14 (tax summary pack) as amendments in the F06, F14, F07 and F02 plans when those plans exist (F06 `published_at`, F14 tax pack kind, F07 uses `positions` and the Q7 EPF/NPS rule, F02 keeps the rate date used)
- [ ] T095 [P] Accessibility checks (axe, light and dark) for report screens and the public share page in `frontend/tests/e2e/reports-a11y.spec.ts`
- [X] T096 [P] Coverage and boundary review: confirm 100% line and branch, list `pragma: no cover` uses, run import-linter
- [ ] T097 Dashboard consistency test comparing `positions` with F07 figures across dates, views and scopes (SC-006) in `backend/tests/acceptance/reporting/test_dashboard_consistency.py` (skipped with a marker until F07 exists)
- [ ] T098 Run every scenario in `quickstart.md` and record results; update `docs/roadmap.md` status for spec 011

---

## Dependencies & Execution Order

- Phase 1 → Phase 2 (blocks everything) → stories.
- US1 (Phase 3) is the MVP. US5 depends on US1. US2, US3 depend on Phase 2 and share `checks.py` and `generate.py` with US1, so run them after US1. US6 depends on at least US1 (something to export); share links and guests depend on exports. US4 is independent after Phase 2. US7 depends on US6's export freeze only for exports, otherwise on US1–US3. US8 depends on US2 and US1 (statement lines to tie to). US9 depends on all builders.
- Within a story: tests first (confirm they fail), then domain, application, API, frontend.

## Parallel Examples

- Phase 2: T-numbered tests for periods, formatting and hashing run in parallel with value objects and ports.
- After Phase 2: US4 can run alongside US1 (different files).
- Phase 7: Excel and PDF renderers, and the three frontend screens, run in parallel.
- Phase 11: the three households are authored in parallel.

## Implementation Strategy

- **MVP**: Phases 1–3 (setup, foundation, US1) deliver a working income and expense statement with drill-down. Add US5 and US2 next for comparisons and net worth, then US3, then US6 so reports leave the app.
- **Incremental**: each phase ends with its independent test passing before the next begins; schedule lines depending on later features stay behind ports with visible notes, never zero.
