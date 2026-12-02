---

description: "Task list for F01 Ledger Core"
---

# Tasks: Ledger Core (Personal Accounting)

**Input**: Design documents from `specs/001-ledger-core/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md)

**Tests**: Required. The constitution (Principle IX) makes automated tests mandatory, test-first for
the ledger, money and matching code, with 100% line and branch coverage. In every story phase, write
the test tasks first and confirm they fail before implementing.

**Organization**: Tasks are grouped by user story (US1–US9 from spec.md) so each story can be built,
tested and demonstrated on its own after the foundation.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: the user story the task belongs to (US1–US9)
- Field constraints are cited as `data-model.md Entity.field`; the data model is the source of truth
  for them.

## Path Conventions

Web application layout from plan.md: `backend/pfm/<module>/{domain,application,infrastructure,api}/`,
`backend/tests/{unit,property,integration,contract,isolation,performance}/`, `frontend/src/`,
`frontend/tests/`, shared fixtures in `tests/fixtures/anonymised/`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: repository skeleton, tooling and CI gates

- [X] T001 Create the directory layout from plan.md "Source Code" (backend/, backend/pfm/{common,identity,audit,documents,ledger}/ with domain, application, infrastructure and api packages, backend/tests/*, frontend/, tests/fixtures/anonymised/.gitkeep)
- [X] T002 Initialise the backend project with uv: Python 3.13, Django 5.2, DRF 3.16, drf-spectacular, django-allauth[mfa], celery[redis], boto3, cryptography, psycopg[binary]; dev: pytest, pytest-django, pytest-cov, hypothesis, testcontainers[postgres], schemathesis, import-linter, ruff, mypy, django-stubs, mutmut, in backend/pyproject.toml (research.md R1)
- [X] T003 [P] Configure ruff (including a banned-API rule for `float(` in money packages), mypy strict and coverage (`--cov-branch --cov-fail-under=100`, exclusions limited to migrations, settings and generated code) in backend/pyproject.toml (research.md R5, R17)
- [X] T004 [P] Write import-linter contracts (layers point inward; other modules import only `pfm.<module>.application`; `domain` never imports Django) in .importlinter (research.md R2)
- [X] T005 [P] Create docker-compose.yml with postgres:17, redis:7, minio, api, worker and web services, plus .env.example with every required variable and no secret values
- [X] T006 Create the Django project (env-driven settings, URLs under `/api/v1`, Celery app, drf-spectacular, allauth) in backend/config/settings.py, backend/config/urls.py, backend/config/celery.py
- [X] T007 [P] Initialise the Next.js 16 app with pnpm, TypeScript strict, ESLint and Prettier, Vitest (100% thresholds; generated client excluded) and Playwright in frontend/package.json, frontend/tsconfig.json, frontend/vitest.config.ts, frontend/playwright.config.ts
- [X] T008 [P] Add an ESLint rule forbidding arithmetic operators on `MoneyString` values in frontend/eslint.config.mjs (research.md R5)
- [X] T009 [P] Add a custom check that fails when any model declares `FloatField` or `float` money annotations in backend/tools/check_no_float_money.py
- [X] T010 Create the CI workflow (ruff, mypy, tsc, eslint, all tests, both coverage gates, import-linter, OpenAPI diff against specs/001-ledger-core/contracts/openapi.yaml, migration reversibility, no-float check, dependency and secret scanning, and a nightly mutation-testing job with mutmut over backend/pfm/ledger/domain and backend/pfm/common/money.py) in .github/workflows/ci.yml
- [X] T011 [P] Add the Testcontainers PostgreSQL 17 session fixture and the Django test database settings in backend/tests/conftest.py

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: money, tenancy, identity, audit, base ledger tables with database invariants, access
checks, API conventions and the frontend shell. Every user story depends on this phase.

**⚠️ CRITICAL**: no user story work starts until this phase is complete.

### Tests first (must fail before implementation)

- [X] T012 [P] Unit tests for `Money` (construction from str/int/Decimal only, float raises TypeError, INR scale check, ROUND_HALF_UP at boundaries, currency mismatch errors) in backend/tests/unit/common/test_money.py
- [X] T013 [P] Unit tests for the largest-remainder allocator (₹100.00 in 3 parts → 33.33, 33.33, 33.34 with the last part flagged) in backend/tests/unit/ledger/test_allocator.py
- [X] T014 [P] Unit tests for entry validation (at least two lines, Σdebit = Σcredit per currency, total > 0, INR at most 2 decimals, line currency equals account currency, not future-dated against the injected clock) in backend/tests/unit/ledger/test_entry_validation.py
- [X] T015 [P] Integration tests for the database invariants: deferred balance trigger, immutability trigger (only `draft → posted` allowed), no DELETE privilege for the app role, unique reversal index, in backend/tests/integration/ledger/test_db_invariants.py
- [X] T016 [P] Integration tests for tenancy: tenant-scoped manager raises without a tenant in context; RLS blocks cross-tenant reads when the ORM filter is bypassed, in backend/tests/integration/common/test_tenancy.py
- [X] T017 [P] Integration tests for the audit chain (same-transaction write, gap-free sequence, UPDATE/DELETE rejected, verification detects a tampered row) in backend/tests/integration/audit/test_audit_chain.py
- [X] T018 [P] Integration tests for idempotency (same key and body returns the stored response; same key with a different body returns 409; expiry; and every creating POST in contracts/openapi.yaml, including links, status, attachments, categories, expected-entry confirm and skip, and period lock and unlock, requires the header) in backend/tests/integration/common/test_idempotency.py
- [X] T019 [P] Hypothesis state machine (post, reverse, correct, split actions) asserting every posted state balances per currency and reversals restore prior balances, with a `nightly` profile of ≥ 10,000 runs, in backend/tests/property/test_ledger_invariants.py

### Implementation

- [X] T020 [P] Implement `Money`, the project decimal context and rounding helpers in backend/pfm/common/money.py and backend/pfm/common/decimal_context.py (research.md R5)
- [X] T021 [P] Implement the injectable clock and household "today" (tenant time zone) in backend/pfm/common/clock.py (research.md R15)
- [X] T022 [P] Implement the tenancy context (contextvar), fail-closed `TenantScopedManager`, and middleware that sets the tenant and `SET LOCAL app.tenant_id` per transaction in backend/pfm/common/tenancy.py and backend/pfm/common/middleware.py (research.md R7)
- [X] T023 [P] Implement RFC 9457 problem-details exception handling with stable `code` values (unbalanced_entry, future_dated, period_locked, already_corrected, not_visible) in backend/pfm/common/problems.py
- [X] T024 Implement the `IdempotencyKey` model, migration and DRF decorator/mixin in backend/pfm/common/idempotency.py and backend/pfm/common/migrations/0001_initial.py (data-model.md IdempotencyKey.key, IdempotencyKey.request fingerprint, IdempotencyKey.expires at; research.md R9), with tenant_id NOT NULL and an RLS policy
- [X] T025 Implement identity models and migration: Tenant (data-model.md Tenant.time_zone, Tenant.reporting_currency, Tenant.period_locking_enabled), Membership (data-model.md Membership.tenant_id, Membership.user_id, Membership.role, Membership.person_id, Membership.active; one owner per tenant), Person (data-model.md Person.kind, Person.active), with RLS policies, in backend/pfm/identity/infrastructure/models.py and backend/pfm/identity/infrastructure/migrations/0001_initial.py
- [X] T026 Wire django-allauth with MFA (TOTP and WebAuthn), secure session cookies, CSRF, and a `requires_recent_reauth` permission in backend/pfm/identity/application/auth.py and backend/config/settings.py (research.md R10)
- [X] T027 Implement the audit module: `AuditRecord` model and migration with append-only trigger and per-tenant advisory-lock chaining (data-model.md AuditRecord.sequence, AuditRecord.channel, AuditRecord.prev_hash, AuditRecord.hash), with tenant_id NOT NULL and an RLS policy, the `record_audit()` application service with identifier masking, in backend/pfm/audit/infrastructure/models.py, backend/pfm/audit/infrastructure/migrations/0001_initial.py, backend/pfm/audit/application/services.py (research.md R8)
- [X] T028 Implement the `audit_verify_chain` management command in backend/pfm/audit/infrastructure/management/commands/audit_verify_chain.py
- [X] T029 Implement ledger base models and migration: LedgerAccount (data-model.md LedgerAccount.code, LedgerAccount.type, LedgerAccount.parent_id, LedgerAccount.currency, LedgerAccount.state, LedgerAccount.is_system, LedgerAccount.external_ref), LedgerAccountParty (data-model.md LedgerAccountParty.tenant_id, LedgerAccountParty.ledger_account_id, LedgerAccountParty.person_id, LedgerAccountParty.relation), JournalEntry (data-model.md JournalEntry.entry_date, JournalEntry.kind, JournalEntry.state, JournalEntry.posted_at, JournalEntry.posted_by, JournalEntry.source_type, JournalEntry.source_ref, JournalEntry.reverses_entry_id, JournalEntry.correction_group_id), JournalLine (data-model.md JournalLine.line_no, JournalLine.ledger_account_id, JournalLine.side, JournalLine.amount, JournalLine.currency, JournalLine.original_amount, JournalLine.original_currency, JournalLine.exchange_rate, JournalLine.counterparty_person_id), EntryStatus (data-model.md EntryStatus.status), with tenant_id and RLS on each, in backend/pfm/ledger/infrastructure/models.py and backend/pfm/ledger/infrastructure/migrations/0001_initial.py
- [X] T030 Add the database invariant migration: deferred balance constraint trigger, immutability trigger, unique partial index on `reverses_entry_id`, append-only trigger on EntryStatus, and revoke DELETE/UPDATE privileges as specified in research.md R4, in backend/pfm/ledger/infrastructure/migrations/0002_invariants.py
- [X] T031 [P] Implement the pure-Python domain: line and entry value objects, validation rules, largest-remainder allocator, and the posting-template registry interface in backend/pfm/ledger/domain/entries.py, backend/pfm/ledger/domain/allocator.py, backend/pfm/ledger/domain/templates.py (data-model.md "Posting templates")
- [X] T032 Implement ledger repositories (tenant-scoped) and the `PostingService` (validate, insert entry and lines, record `Inferred` or `Derived` EntryStatus, write audit, all in one transaction) in backend/pfm/ledger/infrastructure/repositories.py and backend/pfm/ledger/application/posting.py
- [X] T033 Implement the `AccountVisibility` port and its F01 adapter (owner sees all; members see accounts linked in LedgerAccountParty) plus server-side redaction of hidden lines as "another household account" in backend/pfm/ledger/application/visibility.py (research.md R7; spec FR-040a–b)
- [X] T034 Seed system ledger accounts (Opening balance equity, Currency exchange, Transfer in transit, Uncategorised income/expense, Receivables from persons, Payables to persons) per tenant in backend/pfm/ledger/infrastructure/migrations/0003_system_accounts.py and backend/pfm/ledger/application/bootstrap.py
- [X] T035 Implement the ledger-accounts API (list, create owner-only, get, patch rename/close/reopen; delete not offered and refused when lines exist per data-model.md LedgerAccount.state) and the account balance endpoint in backend/pfm/ledger/api/accounts.py (contracts/openapi.yaml `/ledger-accounts*`)
- [X] T036 [P] Implement the `seed_dev_household` management command (owner, one member, test credentials written to the untracked .env.dev-users, HDFC Savings and ICICI Card accounts) in backend/pfm/identity/infrastructure/management/commands/seed_dev_household.py
- [X] T037 [P] Frontend shell: generate the API client (`pnpm generate:api` from contracts/openapi.yaml), BFF fetch wrapper forwarding the session cookie, sign-in and MFA pages, money display component using decimal.js, in frontend/src/lib/api/, frontend/src/lib/bff.ts, frontend/src/app/(auth)/, frontend/src/components/Money.tsx
- [X] T038 [P] Contract-test harness running schemathesis against the live schema and checking it matches specs/001-ledger-core/contracts/openapi.yaml, plus a check that no operation initiates a payment or money movement and no payment-provider client is a dependency (FR-041), in backend/tests/contract/test_schema.py

**Checkpoint**: foundation ready. Ledger invariants hold in the database, tenancy and audit work, and
the API, auth and frontend shell run.

---

## Phase 3: User Story 1 - Record an everyday income or expense (Priority: P1) 🎯 MVP

**Goal**: record income and expenses through plain-language forms, posted as balanced entries with a
category tag and status Inferred.

**Independent Test**: opening balance ₹10,000.00, record a ₹450.00 Groceries expense and an income;
balance ₹9,550.00 before the income, Groceries ₹450.00, trial balance 0.00 (quickstart scenarios 1–3).

### Tests for User Story 1

- [X] T039 [P] [US1] Contract tests for `POST /transactions` (income, expense), `POST /entries` (manual draft, post, and an unbalanced draft refused with `unbalanced_entry`), `GET /entries/{id}`, `GET /reports/trial-balance`, `GET /reports/category-totals` in backend/tests/contract/test_transactions_us1.py
- [X] T040 [P] [US1] Integration test for US1 scenarios 1–4 (balance, unbalanced draft refused with the ₹100.00 explanation, plain view plus lines, Uncategorised included in totals) in backend/tests/integration/ledger/test_us1_record.py
- [X] T041 [P] [US1] Integration test that balance and report queries ignore EntryStatus (Inferred counts in full, FR-013a) in backend/tests/integration/ledger/test_status_counts_in_full.py

### Implementation for User Story 1

- [X] T042 [P] [US1] Add Category (data-model.md Category.name, Category.parent_id, Category.kind, Category.is_uncategorised, Category.active, Category.template_ref) and CategoryTag (data-model.md CategoryTag.tenant_id, CategoryTag.line_id, CategoryTag.version, CategoryTag.category_id, CategoryTag.source, CategoryTag.rule_id, CategoryTag.confidence) models and migration, with tenant_id NOT NULL and an RLS policy and an append-only trigger on CategoryTag, in backend/pfm/ledger/infrastructure/models.py and backend/pfm/ledger/infrastructure/migrations/0004_categories.py
- [X] T043 [P] [US1] Add the shared, versioned India starter category tree as reference data and copy it per tenant in backend/pfm/ledger/infrastructure/reference/category_template_v1.json and backend/pfm/ledger/application/bootstrap.py (FR-015)
- [X] T044 [US1] Implement the Income and Expense posting templates (with optional category tag; missing category reports as Uncategorised) in backend/pfm/ledger/domain/templates.py
- [X] T045 [US1] Implement `TransactionService.record()` for income and expense, draft or post, with idempotency and plain-language summary, and `JournalService.record()` for a manual balanced-lines entry (draft or post; refused with the difference when unbalanced) in backend/pfm/ledger/application/transactions.py and backend/pfm/ledger/application/journal.py
- [X] T046 [US1] Implement balance, trial-balance and category-totals queries (indexed aggregate on posted lines; current tag version; Uncategorised included) in backend/pfm/ledger/application/queries.py (research.md R14)
- [X] T047 [US1] Implement `POST /transactions` (income/expense), `POST /entries` (manual journal, draft or post), `GET/PATCH/DELETE /entries/{id}` (drafts only; posted → 409), `POST /entries/{id}/post`, `GET /entries`, `GET /reports/trial-balance`, `GET /reports/category-totals`, `GET/POST/PATCH /categories` in backend/pfm/ledger/api/entries.py, backend/pfm/ledger/api/reports.py, backend/pfm/ledger/api/categories.py
- [X] T048 [P] [US1] Frontend: record income/expense form, entry detail with plain view and one-click journal lines, trial balance page, uncategorised review list in frontend/src/app/record/page.tsx, frontend/src/app/entries/[id]/page.tsx, frontend/src/app/trial-balance/page.tsx, frontend/src/app/review/page.tsx
- [X] T049 [P] [US1] Vitest component tests for the record form (decimal input validation, unbalanced message) and entry view in frontend/tests/unit/record.test.tsx

**Checkpoint**: US1 works on its own. This is the MVP.

---

## Phase 4: User Story 2 - Correct a mistake by reversal, never by editing (Priority: P1)

**Goal**: corrections post a linked reversal and replacement; recategorising adds a tag version; bulk
recategorise.

**Independent Test**: correct ₹450.00 to ₹540.00; the original, reversal and replacement are linked,
only ₹540.00 counts, and the audit history shows who and why; a direct SQL edit is rejected
(quickstart scenarios 4–6).

### Tests for User Story 2

- [X] T050 [P] [US2] Contract tests for `POST /entries/{id}/corrections`, `POST /category-tags`, `GET /entries/{id}/audit` in backend/tests/contract/test_corrections_us2.py
- [X] T051 [P] [US2] Integration tests for US2 scenarios 1–4, reversing a reversal, and concurrent corrections (exactly one succeeds; the other gets 409 already_corrected) in backend/tests/integration/ledger/test_us2_corrections.py
- [X] T052 [P] [US2] Integration test for bulk recategorisation of 100 lines in one request, all-or-nothing, one audit record per line, and a single categorisation completing in under 3 seconds (SC-005) in backend/tests/integration/ledger/test_bulk_tags.py

### Implementation for User Story 2

- [X] T053 [US2] Implement the Reversal template and `CorrectionService` (row lock on the original, reversal, optional replacement, shared data-model.md JournalEntry.correction_group_id, reason required) in backend/pfm/ledger/application/corrections.py
- [X] T054 [US2] Implement `CategoryTagService` (new version per line, kind check against the line's account type, refused for lines in locked periods, bulk up to 500 items in one transaction) in backend/pfm/ledger/application/categorisation.py (data-model.md CategoryTag.version, CategoryTag.source)
- [X] T055 [US2] Implement the Reclassification template and service (moves between account types only; status `Derived`, linked via EntryLink) and the EntryLink model (data-model.md EntryLink.link_type), with tenant_id NOT NULL and an RLS policy and an append-only trigger, in backend/pfm/ledger/application/reclassification.py and backend/pfm/ledger/infrastructure/migrations/0005_entry_links.py
- [X] T056 [US2] Implement `POST /entries/{id}/corrections`, `POST /entries/{id}/reclassifications`, `POST /category-tags`, `GET /entries/{id}/audit` in backend/pfm/ledger/api/corrections.py and backend/pfm/ledger/api/categories.py
- [X] T057 [P] [US2] Frontend: correct-entry flow showing the original, reversal and replacement; tag history; bulk categorise on the review list in frontend/src/app/entries/[id]/correct/page.tsx and frontend/src/app/review/page.tsx

**Checkpoint**: US1 and US2 work independently.

---

## Phase 5: User Story 3 - Move money between own accounts (Priority: P1)

**Goal**: transfers and card payments never count as income or expense; one-sided transfers await
their counterpart.

**Independent Test**: savings-to-card ₹12,000.00 and savings-to-savings transfers leave income and
expense totals unchanged while both balances move (quickstart scenario 7).

### Tests for User Story 3

- [X] T058 [P] [US3] Integration tests for US3 scenarios 1–2, loan payment principal and interest on separate lines (FR-019), and linking a counterpart in backend/tests/integration/ledger/test_us3_transfers.py

### Implementation for User Story 3

- [X] T059 [US3] Implement the Transfer, Card bill payment and Loan payment templates (one-sided transfers post against Transfer in transit) in backend/pfm/ledger/domain/templates.py
- [X] T060 [US3] Extend `TransactionService` for `transfer`, `card_payment` and `loan_payment`, and add counterpart linking (`transfer_counterpart`, data-model.md EntryLink.link_type), and let a member record a transfer to "another household account" against Transfer in transit for the owner to link (FR-040b) in backend/pfm/ledger/application/transactions.py and backend/pfm/ledger/application/links.py
- [X] T061 [US3] Implement `POST /entries/{id}/links` and the `awaiting_counterpart` flag in entry responses in backend/pfm/ledger/api/entries.py
- [X] T062 [P] [US3] Frontend: transfer, card-payment and loan-payment (principal and interest shown separately) forms; "awaiting counterpart" badge in frontend/src/app/record/page.tsx and frontend/src/components/EntryBadges.tsx

**Checkpoint**: US1–US3 (all P1 stories) work.

---

## Phase 6: User Story 4 - Split one payment across several categories or people (Priority: P2)

**Goal**: one payment split across categories and receivables from persons, parts summing exactly.

**Independent Test**: ₹3,200.00 split into 2,500 / 500 / 200, and a ₹2,000.00 dinner with ₹1,000.00 owed by a
friend (quickstart scenario 8).

### Tests for User Story 4

- [X] T063 [P] [US4] Integration tests for US4 scenarios 1–3 and the paisa-rounding edge case in backend/tests/integration/ledger/test_us4_splits.py

### Implementation for User Story 4

- [X] T064 [US4] Implement the Split template (total line plus one line per part; receivable parts use data-model.md JournalLine.counterparty_person_id) and the unallocated-amount error in backend/pfm/ledger/domain/templates.py
- [X] T065 [US4] Extend `TransactionService` and `POST /transactions` for `split` parts in backend/pfm/ledger/application/transactions.py and backend/pfm/ledger/api/entries.py
- [X] T066 [P] [US4] Frontend: split editor showing the remaining unallocated amount and which part carries the extra paisa in frontend/src/components/SplitEditor.tsx with tests in frontend/tests/unit/split-editor.test.tsx

---

## Phase 7: User Story 5 - Set up opening balances (Priority: P2)

**Goal**: opening balances as of a start date, balanced against opening-balance equity.

**Independent Test**: ₹25,000.00 savings and ₹8,000.00 card as of 01-Apr-2026; card shown as owed;
trial balance 0.00 (quickstart scenario 9).

### Tests for User Story 5

- [X] T067 [P] [US5] Integration tests for US5 scenarios 1–2 in backend/tests/integration/ledger/test_us5_opening.py

### Implementation for User Story 5

- [X] T068 [US5] Implement the Opening balance template (asset and liability variants) and service in backend/pfm/ledger/domain/templates.py and backend/pfm/ledger/application/opening.py
- [X] T069 [US5] Implement `POST /ledger-accounts/{id}/opening-balance` and the `nature` (owned/owed) field in balances in backend/pfm/ledger/api/accounts.py
- [X] T070 [P] [US5] Frontend: opening-balance step in account setup and account page showing owned/owed in frontend/src/app/accounts/[id]/page.tsx

---

## Phase 8: User Story 6 - Recurring transactions as expectations (Priority: P2)

**Goal**: recurring items generate expected entries that never count as facts until confirmed against
an actual entry.

**Independent Test**: monthly ₹15,000.00 rent; expected entry changes no balance; confirm against
₹15,500.00 → fulfilled with a ₹500.00 difference and no second entry (quickstart scenario 10).

### Tests for User Story 6

- [X] T071 [P] [US6] Unit tests for schedule generation (each frequency, data-model.md RecurringItem.anchor_day, end date and occurrence limit) in backend/tests/unit/ledger/test_schedules.py
- [X] T072 [P] [US6] Integration tests for US6 scenarios 1–5, idempotent generation, and expected entries contributing ₹0.00 to facts (SC-009) in backend/tests/integration/ledger/test_us6_recurring.py

### Implementation for User Story 6

- [X] T073 [US6] Add RecurringItem (data-model.md RecurringItem.kind, RecurringItem.amount, RecurringItem.from_account_id, RecurringItem.to_account_id, RecurringItem.frequency, RecurringItem.interval_n, RecurringItem.anchor_day, RecurringItem.start_date, RecurringItem.end_date, RecurringItem.occurrence_limit, RecurringItem.state) and ExpectedEntry (data-model.md ExpectedEntry.occurrence_date, ExpectedEntry.expected_amount, ExpectedEntry.state, ExpectedEntry.fulfilled_entry_id, ExpectedEntry.difference) models and migration, with tenant_id NOT NULL and an RLS policy in backend/pfm/ledger/infrastructure/models.py and backend/pfm/ledger/infrastructure/migrations/0006_recurring.py
- [X] T074 [US6] Implement the pure schedule generator in backend/pfm/ledger/domain/schedules.py
- [X] T075 [US6] Implement `RecurringService` (create, change future, end, 12-month materialisation, confirm with difference, skip; upcoming rows only regenerated) in backend/pfm/ledger/application/recurring.py (research.md R11)
- [X] T076 [US6] Implement the daily Celery beat task for rolling generation in backend/pfm/ledger/infrastructure/tasks.py
- [X] T077 [US6] Implement `/recurring-items`, `/expected-entries`, `/expected-entries/{id}/confirm`, `/expected-entries/{id}/skip` in backend/pfm/ledger/api/recurring.py
- [X] T078 [P] [US6] Frontend: recurring items list and form; expected list labelled "expected" with overdue state, unknown amounts shown as Unknown, and confirm/skip actions in frontend/src/app/recurring/page.tsx

---

## Phase 9: User Story 7 - Record a manual journal entry (Priority: P3)

**Goal**: multi-line journal entries for owners with accounting knowledge, with the same rules.

**Independent Test**: a balanced three-line entry posts; an unbalanced one and a line with both sides
are refused.

### Tests for User Story 7

- [X] T079 [P] [US7] Integration tests for US7 scenarios 1–2, adjustments with a required reason (FR-021), and a currency exchange entry balanced per currency (FR-039) in backend/tests/integration/ledger/test_us7_journal.py

### Implementation for User Story 7

- [X] T080 [US7] Extend `JournalService` (created in T045) with adjustment and currency-exchange entries (rate on both legs per data-model.md JournalLine.exchange_rate) in backend/pfm/ledger/application/journal.py
- [X] T081 [US7] Extend `POST /entries` (created in T047) with the `adjustment` (reason required) and `exchange` kinds in backend/pfm/ledger/api/entries.py
- [X] T082 [P] [US7] Frontend: journal-entry editor with a running debit/credit difference in frontend/src/app/journal/page.tsx

---

## Phase 10: User Story 8 - Attach evidence and notes (Priority: P3)

**Goal**: attachments stored unaltered and de-duplicated; versioned notes; evidence can verify an
Inferred entry.

**Independent Test**: attach the same PDF twice → one document; download is byte-identical; edit a
note → financial content unchanged, change audited (quickstart scenario 11).

### Tests for User Story 8

- [X] T083 [P] [US8] Integration tests for document storage (SHA-256 de-duplication per tenant, envelope encryption round trip, content sniffing and type allow-list, 25 MB limit) against MinIO in backend/tests/integration/documents/test_documents.py
- [X] T084 [P] [US8] Integration tests for US8 scenarios 1–3 and evidence turning Inferred into Verified in backend/tests/integration/ledger/test_us8_attachments.py

### Implementation for User Story 8

- [X] T085 [US8] Implement the documents module: Document model and migration (data-model.md Document.sha256, Document.media_type, Document.size_bytes, Document.storage_key, Document.wrapped_data_key), with tenant_id NOT NULL and an RLS policy, S3 storage adapter, per-tenant key wrapping, upload service in backend/pfm/documents/infrastructure/models.py, backend/pfm/documents/infrastructure/storage.py, backend/pfm/documents/application/services.py (research.md R12)
- [X] T086 [US8] Add EntryAttachment (data-model.md EntryAttachment.tenant_id, EntryAttachment.entry_id, EntryAttachment.document_id, EntryAttachment.is_evidence) and EntryNote (data-model.md EntryNote.version) models and migration, with tenant_id NOT NULL and an RLS policy and an append-only trigger on EntryNote, in backend/pfm/ledger/infrastructure/migrations/0007_attachments_notes.py
- [X] T087 [US8] Implement attachment, note and status services (evidence adds a Verified EntryStatus row with a reason per data-model.md EntryStatus.reason) in backend/pfm/ledger/application/evidence.py
- [X] T088 [US8] Implement `POST /entries/{id}/attachments`, `PUT /entries/{id}/notes`, `POST /entries/{id}/status`, `GET /documents/{id}/content` (served as attachment) in backend/pfm/ledger/api/evidence.py and backend/pfm/documents/api/views.py
- [X] T089 [P] [US8] Frontend: attachment upload and list, note editor, status badge with history in frontend/src/components/Attachments.tsx and frontend/src/app/entries/[id]/page.tsx

---

## Phase 11: User Story 9 - Optionally lock a period (Priority: P3)

**Goal**: optional locking, off by default; locked months reject postings and tag changes;
corrections go to the earliest open month; unlocking needs re-authentication and a reason.

**Independent Test**: with locking off, a late October entry is accepted; with locking on and October
locked, it is refused; unlock requires re-auth and a reason (quickstart scenario 12).

### Tests for User Story 9

- [X] T090 [P] [US9] Integration tests for US9 scenarios 1–4, turning the setting off not unlocking months, owner-only lock, the locked-period trigger at the database level, and tag changes refused in locked months, in backend/tests/integration/ledger/test_us9_periods.py

### Implementation for User Story 9

- [X] T091 [US9] Add Period (data-model.md Period.month, Period.state, Period.reconciled_prompted_at) and PeriodEvent models, migration, with tenant_id NOT NULL and an RLS policy, an append-only trigger on PeriodEvent and the locked-period trigger, in backend/pfm/ledger/infrastructure/migrations/0008_periods.py
- [X] T092 [US9] Implement `PeriodService` (setting toggle, lock, unlock with re-auth and reason, earliest-open-month dating for corrections with data-model.md JournalEntry.reference_period_note, reconciliation prompt hook that nothing in F01 calls until F02/F03 add reconciliation, with a test that no prompt is raised) and wire it into `CorrectionService` and `CategoryTagService` in backend/pfm/ledger/application/periods.py
- [X] T093 [US9] Implement `PUT /settings/period-locking`, `GET /periods`, `POST /periods/{month}/lock`, `POST /periods/{month}/unlock` in backend/pfm/ledger/api/periods.py
- [X] T094 [P] [US9] Frontend: period-locking setting, month list with lock and unlock (with the re-auth prompt) in frontend/src/app/settings/periods/page.tsx

---

## Phase 12: Polish & Cross-Cutting Concerns

**Purpose**: access, isolation, performance and end-to-end checks across all stories

- [X] T095 [P] Isolation test suite: every endpoint refuses cross-tenant access (404), with and without the ORM filter (RLS forced) (SC-010) in backend/tests/isolation/test_cross_tenant.py
- [X] T096 [P] Member-permission test suite: a member sees and changes only linked accounts; hidden lines redacted; a member's transfer to "another household account" posts against Transfer in transit and the owner links the other side; every member action audited with their identity (FR-040a–c, SC-011) in backend/tests/isolation/test_member_access.py
- [X] T097 [P] Edge-case tests: zero-value entry, INR with more than 2 decimals, future-dated entry, foreign-currency spend keeping the original amount, deleting an account or category with entries, failure mid-way leaving nothing posted, in backend/tests/integration/ledger/test_edge_cases.py
- [X] T098 [P] Implement the `seed_volume` command (50,000 entries over two years) and performance tests for SC-001 and SC-006 in backend/pfm/ledger/infrastructure/management/commands/seed_volume.py and backend/tests/performance/test_balances.py
- [X] T099 [P] Playwright end-to-end flow: sign in → record expense → correct it → view account balance → trial balance → bulk categorise in frontend/tests/e2e/ledger.spec.ts
- [X] T100 [P] Logging allow-list (no PII or account identifiers in logs) and a test that asserts it in backend/pfm/common/logging.py and backend/tests/unit/common/test_logging.py
- [X] T101 [P] Schema test: every tenant-owned table in every module has `tenant_id NOT NULL` and an enabled, forced RLS policy (Principle XI) in backend/tests/integration/test_schema_invariants.py
- [X] T102 [P] Audit completeness test: each change listed under an "Audit" heading in data-model.md (accounts, categories, tags, recurring items, notes, attachments, links, status, corrections, period lock and setting) writes exactly one audit record with the actor (FR-010, SC-008) in backend/tests/integration/audit/test_audit_completeness.py
- [X] T103 [P] Seeded-month test: about 300 anonymised transactions across 8 accounts (fixture in tests/fixtures/anonymised/ledger_month.json) where transfers and card payments add ₹0.00 to income and expense totals (SC-007) in backend/tests/integration/ledger/test_representative_month.py
- [X] T104 [P] Append-only test for EntryLink, EntryStatus, CategoryTag, EntryNote and PeriodEvent: UPDATE and DELETE as the app role raise a database error in backend/tests/integration/ledger/test_append_only.py
- [X] T105 Run the quickstart.md validation end to end and record results in specs/001-ledger-core/checklists/quickstart-run.md
- [X] T106 Confirm both coverage gates are at 100% and list every `pragma: no cover` with its justification in specs/001-ledger-core/checklists/coverage-exceptions.md

---

## Dependencies & Execution Order

### Phase dependencies

- **Setup (Phase 1)**: no dependencies.
- **Foundational (Phase 2)**: depends on Setup; blocks every user story. T029 → T030 → T032; T031
  before T032; T022 and T025 before T029 (tenant and person references).
- **User stories (Phases 3–11)**: all depend on Phase 2.
- **Polish (Phase 12)**: after the stories you intend to ship.

### User story dependencies

- **US1 (P1)**: needs only Phase 2. Introduces Category and CategoryTag, used by US2, US4 and US6.
- **US2 (P1)**: needs US1 (corrects and recategorises US1 entries).
- **US3 (P1)**: needs Phase 2 only; adds templates to the same files as US1 (T059 after T044).
- **US4 (P2)**: needs US1 (categories) and Person from Phase 2.
- **US5 (P2)**: needs Phase 2 only.
- **US6 (P2)**: needs US1 (posted entries to confirm against).
- **US7 (P3)**: needs US1 (T045 and T047 create `JournalService` and `POST /entries`).
- **US8 (P3)**: needs Phase 2 only.
- **US9 (P3)**: needs US2 (corrections dated in open months) and US1 (tag-change refusal).

### Within each story

Tests first (failing) → models and migrations → domain → application services → API → frontend.
Tasks that edit the same file (for example backend/pfm/ledger/domain/templates.py in T044, T059, T064,
T068) run in story order, not in parallel.

---

## Parallel Examples

### Phase 2

```text
Task: "T012 Unit tests for Money in backend/tests/unit/common/test_money.py"
Task: "T013 Unit tests for the allocator in backend/tests/unit/ledger/test_allocator.py"
Task: "T015 Integration tests for database invariants in backend/tests/integration/ledger/test_db_invariants.py"
Task: "T017 Integration tests for the audit chain in backend/tests/integration/audit/test_audit_chain.py"
Task: "T020 Money in backend/pfm/common/money.py"
Task: "T021 Clock in backend/pfm/common/clock.py"
Task: "T023 Problem details in backend/pfm/common/problems.py"
```

### User Story 1

```text
Task: "T039 Contract tests in backend/tests/contract/test_transactions_us1.py"
Task: "T040 Integration test in backend/tests/integration/ledger/test_us1_record.py"
Task: "T041 Status-ignoring test in backend/tests/integration/ledger/test_status_counts_in_full.py"
Task: "T042 Category and CategoryTag models"
Task: "T043 Starter category tree"
```

### After US1

```text
US3, US5, US7 and US8 can proceed in parallel (separate services and endpoints); US2, US4 and US6
follow US1; US9 follows US2.
```

---

## Implementation Strategy

### MVP first (US1 only)

1. Phase 1: Setup.
2. Phase 2: Foundational (the database invariants and audit chain are the heart of the constitution).
3. Phase 3: US1.
4. Stop and validate with quickstart scenarios 1–3 and the gates.

### Incremental delivery

1. MVP (US1) → US2 corrections → US3 transfers: all P1 stories, a trustworthy ledger.
2. US4 splits, US5 opening balances, US6 recurring: P2, ready for daily use with real accounts.
3. US7 journals, US8 attachments, US9 locking: P3 completeness.
4. Phase 12 polish, then hand over to F02 Accounts (which fills LedgerAccountParty from holders and
   responsibility).

---

## Notes

- Every test task must fail before its implementation task starts (Principle IX).
- Commit after each task or logical group; keep migrations reversible.
- Never put real financial documents in the repository; fixtures go only in tests/fixtures/anonymised/.

---

## Phase 13: Convergence

- [ ] T107 [US2] Allow reversing a reversal: `check_correctable` must accept an entry of kind `reversal` (reverse-only, no replacement), post a reversal that restores the original effect, and keep the chain visible through `reverses`/`reversed_by` links; replace `test_reversing_a_reversal_is_refused` with a test that balances return to the original's effect, in backend/pfm/ledger/application/corrections.py and backend/tests/integration/ledger/test_us2_corrections.py per spec Edge Cases "Reversing a reversal" (contradicts)
- [ ] T108 [US6] Frontend: list recurring items on the recurring page with "Change future occurrences" and "End this series" actions using `PATCH /recurring-items/{id}`, with Vitest tests, in frontend/src/app/recurring/page.tsx, frontend/src/components/ledger/RecurringForm.tsx and frontend/tests/unit/recurring.test.tsx per FR-027, US6/AC5 (partial)
- [ ] T109 [US7] Frontend: add the `exchange` kind to the journal editor (a leg in each currency with the effective rate, balanced per currency) and an optional "charged in another currency" original amount on the expense form, with Vitest tests, in frontend/src/components/ledger/JournalEditor.tsx, frontend/src/components/ledger/RecordForm.tsx, frontend/tests/unit/journal.test.tsx and frontend/tests/unit/record.test.tsx per FR-039, FR-005 (partial)
- [ ] T110 Run the Playwright flow frontend/tests/e2e/ledger.spec.ts against the full stack (Django, Next.js, seeded development household) and drive quickstart.md scenarios 1–15 through the web app, then update specs/001-ledger-core/checklists/quickstart-run.md with the results per T099, T105 (partial)
- [ ] T111 Run the backend suite against PostgreSQL 17 (the plan's database, not the embedded 16.2) and `S3ObjectStore` against MinIO, and check migration reversibility, recording results in specs/001-ledger-core/checklists/quickstart-run.md per plan: Storage and Testing, T083 (partial)
