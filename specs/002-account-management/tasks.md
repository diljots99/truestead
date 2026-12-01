---

description: "Task list for F02 Accounts & Reconciliation"
---

# Tasks: Accounts & Reconciliation (Account Management)

**Input**: Design documents from `specs/002-account-management/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory. Matching, money, shares and
reconciliation code is written test-first, and the coverage gate is 100% line and branch. In every
phase, write the test tasks first and confirm they fail before you implement.

**Organization**: Tasks are grouped by user story (US1–US7 from spec.md), so each story can be
built, tested and demonstrated on its own once the foundation is in place. Foreign-currency support
(FR-005a–FR-005c) spans US1 and US3, so it has its own phase (Phase 10), and its tasks carry the
story they extend.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US7).
- Field constraints are cited as `data-model.md Entity.field`. The data model is the source of truth
  for them.

## Path Conventions

The F01 web-application layout from plan.md:

- Backend modules: `backend/pfm/<module>/{domain,application,infrastructure,api}/`
- Backend tests:
  `backend/tests/{unit,property,integration,contract,isolation,acceptance,performance}/`
- Frontend: `frontend/src/` and `frontend/tests/`
- Shared fixtures: `tests/fixtures/anonymised/f02/`

## Before you start: F01 prerequisites

F02 builds on F01 behaviour that is not implemented yet. Finish these F01 tasks
(`specs/001-ledger-core/tasks.md`) before starting the F02 phase that needs them:

| F01 tasks | What F02 needs | First F02 phase that needs it |
|---|---|---|
| T050–T057 (US2) | Reclassification, EntryLink | Phase 2 (T018) |
| T058–T062 (US3) | Transfer and card-payment templates, counterpart links | Phase 5 (US3) |
| T067–T070 (US5) | Opening-balance template and service | Phase 3 (US1) |
| T071–T078 (US6) | RecurringItem and expected entries | Phase 7 (US5) |
| T079–T082 (US7) | Adjustments, the currency-exchange entry | Phase 8 (US6), Phase 9 (US7), Phase 10 |
| T083–T089 (US8) | Documents module: the per-tenant key wrapping that account-number encryption uses, and statement files | Phase 2 (T023) |
| T090–T094 (US9) | Periods and earliest-open-month dating | Phase 4 (US2) |

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: the `accounts` module skeleton, the new dependency, boundary contracts and CI wiring.

- [X] T001 Create the `pfm.accounts` package with `domain`, `application`, `infrastructure` (with `migrations/`, `reference/`, `management/commands/`) and `api` sub-packages, an `AppConfig` in backend/pfm/accounts/infrastructure/apps.py, and register it in INSTALLED_APPS in backend/config/settings.py (plan.md "Source Code"; research.md R1)
- [X] T002 [P] Add `defusedxml` to the backend dependencies in backend/pyproject.toml and refresh backend/uv.lock (research.md R5)
- [X] T003 [P] Extend the import-linter contracts in .importlinter (research.md R2):
  - add `pfm.accounts` to the layers containers and to the domain-pure sources;
  - forbid `pfm.accounts` from importing the `domain`, `infrastructure` or `api` layers of `pfm.ledger`, `pfm.identity`, `pfm.audit` or `pfm.documents`, so it can reach them only through their `application` layer (Principle VII);
  - forbid `pfm.ledger`, `pfm.identity` and `pfm.documents` from importing `pfm.accounts` at all.
- [X] T004 [P] Add the F02 variable names, with no values, to .env.example: the blind-index key setting, `ECB_DAILY_URL`, `ECB_HISTORY_URL`, `REVEAL_RATE_LIMIT_PER_HOUR` (research.md R4, R5)
- [X] T005 [P] Extend the CI OpenAPI diff in .github/workflows/ci.yml so the generated schema is compared with specs/001-ledger-core/contracts/openapi.yaml and specs/002-account-management/contracts/openapi.yaml together. Bundle the relative `$ref`s first.
- [X] T006 [P] Create tests/fixtures/anonymised/f02/README.md describing the fixtures F02 adds: the representative month, the ECB sample file, and the deliberately removed statements and ambiguous transfers. Test values only, no real data (CLAUDE.md).
- [X] T007 Start the accounts migrations in backend/pfm/accounts/infrastructure/migrations/0001_extensions.py (research.md R6). **Deviation:** no `btree_gist` extension, because the local no-Docker PostgreSQL does not ship it; statement overlap is guarded by a trigger with a per-account advisory lock instead (T048)
- [X] T008 [P] Update the frontend client generation so `pnpm generate:api` builds from the bundled F01 + F02 schema, in frontend/package.json, and regenerate frontend/src/lib/api/schema.d.ts

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: the domain-event dispatcher, the ledger extensions F02 calls, people, institutions,
the financial-account table with encrypted numbers, and the API and frontend wiring. Every user
story depends on this phase.

**⚠️ CRITICAL**: no user story work starts until this phase is complete. T018 needs F01 US2
(EntryLink). T023 needs F01 US8 (the documents module's key wrapping).

### Tests first (must fail before implementation)

- [X] T009 [P] Unit tests for the synchronous event dispatcher in backend/tests/unit/common/test_events.py:
  - handlers run in registration order;
  - a handler exception propagates to the caller;
  - there is no global tenant state.
- [X] T010 [P] Integration tests in backend/tests/integration/ledger/test_entries_posted_event.py:
  - `EntriesPosted` is published on post and on reversal, carrying the ledger account ids and entry dates;
  - a failing handler rolls back the posting;
  - nothing is published for drafts.
- [X] T011 [P] Integration tests for the ledger port in backend/tests/integration/ledger/test_accounts_port.py:
  - `create_backing_account` creates an asset or liability account with `external_ref`;
  - `set_parties` replaces the LedgerAccountParty rows;
  - batched `balances` equals the per-account `account_balance` for every account;
  - `lines_in_range` returns only posted lines.
- [X] T012 [P] Unit tests for account-number crypto in backend/tests/unit/accounts/test_number_crypto.py:
  - AES-256-GCM round trip;
  - a ciphertext bound to another tenant or account fails to decrypt;
  - a tampered tag fails;
  - the blind index is stable within a tenant and differs across tenants;
  - `last4` must match the number.
- [X] T013 [P] Integration tests in backend/tests/integration/accounts/test_account_schema.py:
  - RLS on `financial_account`, `credit_card_details` and `custom_institution`;
  - `institution` is read-only to the app role;
  - the check constraint allows exactly one of institution or custom institution, except for cash wallets;
  - the database stores no plaintext account number.

### Implementation

- [X] T014 [P] In `pfm.common`, the shared kernel every module may import (research.md R2, R3):
  - implement the synchronous in-transaction domain-event dispatcher (register and publish; handlers registered from `apps.py` composition roots) in backend/pfm/common/events.py;
  - move the largest-remainder allocator from backend/pfm/ledger/domain/allocator.py to backend/pfm/common/allocation.py, leaving `pfm.ledger.domain.allocator` as a re-export so F01 code and backend/tests/unit/ledger/test_allocator.py keep passing unchanged.
- [X] T015 Define the `EntriesPosted` event in backend/pfm/ledger/application/events.py. Publish it from `post_draft` in backend/pfm/ledger/application/posting.py, inside the posting transaction, for every post and reversal (research.md R2).
- [X] T016 Add the system accounts `SYS-TDS` (asset) and `SYS-FX-RESULT` (equity) in backend/pfm/ledger/domain/system_accounts.py, with a data migration that adds them to existing tenants in backend/pfm/ledger/infrastructure/migrations/0010_f02_system_accounts.py (data-model.md "New system accounts"). Add both accounts to the `is_system` list in specs/001-ledger-core/data-model.md LedgerAccount, so the F01 data model still describes the real schema.
- [X] T017 Add the new categories in backend/pfm/ledger/infrastructure/reference/category_template_v2.json: Deposit interest, Unrecorded income, Transfer fees, Premature closure penalty, Currency exchange charges, Unrecorded spending. Add an add-only data migration for existing tenants in backend/pfm/ledger/infrastructure/migrations/0011_category_template_v2.py, and point `bootstrap.py` at v2 (data-model.md "New starter-tree categories"). Note the v2 template in specs/001-ledger-core/data-model.md Category.
- [X] T018 Add EntryReference (data-model.md EntryReference.kind, EntryReference.value, EntryReference.source) with tenant_id NOT NULL, an RLS policy, an append-only trigger and the (`tenant_id`, `value`) index. Add EntryLink.unlinks_link_id (data-model.md EntryLink.unlinks_link_id). Both go in backend/pfm/ledger/infrastructure/models.py and backend/pfm/ledger/infrastructure/migrations/0012_entry_references_unlinks.py. Add EntryReference, `EntryLink.unlinks_link_id` and the `EntriesPosted` event to specs/001-ledger-core/data-model.md, so the F01 data model still describes the real schema.
- [X] T019 Implement the ledger's public port for F02 in backend/pfm/ledger/application/accounts_port.py (research.md R2):
  - `create_backing_account`
  - `set_parties`
  - `balances(ids, as_of)`, a single grouped aggregate
  - `lines_in_range`
  - `close_account`, `reopen_account`
  - `add_reference`, `references_for`
- [X] T020 [P] Extend Person with data-model.md Person.relationship and data-model.md Person.in_household, in backend/pfm/identity/infrastructure/models.py and backend/pfm/identity/infrastructure/migrations/0002_person_f02.py
- [X] T021 Implement the people service (list, create, update, deactivate; no delete) in backend/pfm/identity/application/people.py. Implement `GET/POST /people` and `PATCH /people/{personId}` (owner-only writes, idempotent create, audited) in backend/pfm/identity/api/people.py (contracts/openapi.yaml `/people*`; FR-010).
- [X] T022 [P] Add the shared Institution reference table (data-model.md Institution.code, Institution.short_name, Institution.kind, Institution.ifsc_prefix, Institution.active, Institution.dataset_version) with SELECT-only privileges for the app role. Seed it from backend/pfm/accounts/infrastructure/reference/institutions_v1.json with a data migration. Add CustomInstitution (data-model.md CustomInstitution.name), tenant-owned with RLS. Files: backend/pfm/accounts/infrastructure/models.py and backend/pfm/accounts/infrastructure/migrations/0002_institutions.py (research.md R14).
- [X] T023 Implement account-number encryption in backend/pfm/accounts/infrastructure/crypto.py (research.md R4):
  - AES-256-GCM with associated data = tenant ‖ account;
  - HMAC-SHA256 blind index;
  - per-tenant data and index keys wrapped by the per-tenant key-encryption key, through the documents module's application key-wrapping function;
  - number normalisation.
- [X] T024 Add FinancialAccount and CreditCardDetails, tenant_id NOT NULL with RLS policies, the institution check constraint, the number-fields check constraint (ciphertext, index and key version all null or all set; `last4` set whenever they are) and the (`tenant_id`, `number_index`) index, in backend/pfm/accounts/infrastructure/models.py and backend/pfm/accounts/infrastructure/migrations/0003_financial_accounts.py. Fields:
  - data-model.md FinancialAccount.type, FinancialAccount.institution_code, FinancialAccount.custom_institution_id, FinancialAccount.nickname, FinancialAccount.currency, FinancialAccount.ledger_account_id
  - data-model.md FinancialAccount.last4, FinancialAccount.number_ciphertext, FinancialAccount.number_index, FinancialAccount.key_version
  - data-model.md FinancialAccount.open_date, FinancialAccount.close_date, FinancialAccount.opening_balance_known, FinancialAccount.state, FinancialAccount.successor_id, FinancialAccount.statements_expected, FinancialAccount.notes
  - data-model.md CreditCardDetails.credit_limit, CreditCardDetails.network
- [X] T025 Implement tenant-scoped repositories for institutions and financial accounts in backend/pfm/accounts/infrastructure/repositories.py
- [X] T026 Create the accounts API router mounted under `/api/v1` and implement `GET /institutions` (shared plus custom, search by `q` and `kind`) in backend/pfm/accounts/api/urls.py, backend/pfm/accounts/api/institutions.py and backend/config/urls.py (contracts/openapi.yaml `/institutions`)
- [X] T027 [P] Frontend: add the Accounts, Coverage, Transfers and People navigation entries using design-system tokens and components (DESIGN_RULES.md) in frontend/src/components/layout/AppShell.tsx

**Checkpoint**: the ledger publishes `EntriesPosted`, the accounts module can create backing ledger
accounts, people and institutions exist, and account numbers can be stored encrypted.

---

## Phase 3: User Story 1 - Register my accounts with holders and responsibility (Priority: P1) 🎯 MVP

**Goal**: register any account type with a nickname, institution, masked number, opening balance
(or unknown), legal holders and economic responsibility. See "my" figures on the responsibility
basis by default, with a legal view and a "held in someone else's name" marker.

**Independent Test**: create a sole account, a 50/50 joint account and a parent's account that the
owner is 100% responsible for, and check balances, owner shares in both views and the marker
(quickstart scenario 1).

**Needs**: Phase 2 and F01 US5 (opening balances).

### Tests for User Story 1

- [X] T028 [P] [US1] Unit tests for the share domain in backend/tests/unit/accounts/test_shares.py:
  - both sums equal 100 exactly, and the error names the missing or excess percentage;
  - responsibility defaults to legal;
  - `shares_on(D)` picks the latest version with `effective_from ≤ D`;
  - `held_by_others` is set when the viewer has no legal share;
  - a person outside the household is excluded from "my" figures.
- [X] T029 [P] [US1] Hypothesis property in backend/tests/property/accounts/test_share_allocation.py: for random share sets and balances, the allocated amounts sum exactly to the balance, and each is within one paisa of balance × pct / 100 (SC-006).
- [X] T030 [P] [US1] Contract tests for `/financial-accounts` (list, create, get, patch), `/financial-accounts/duplicate-check`, `/financial-accounts/{id}/balance`, `/financial-accounts/{id}/opening-balance`, `/financial-accounts/{id}/holdings`, `/financial-accounts/{id}/reveal-number` and `/people` in backend/tests/contract/test_accounts_us1.py
- [X] T031 [P] [US1] Integration tests in backend/tests/integration/accounts/test_us1_register.py:
  - US1 scenarios 1–4;
  - an unknown opening balance shows `balance: null` with status Unknown and is excluded from totals with `incomplete: true`;
  - a credit card shows the amount owed, or the amount owed to the owner when overpaid;
  - the duplicate warning;
  - an effective-dated holder change uses the old shares for past dates;
  - party links follow the current version, and a member sees the account only after becoming a holder.
- [X] T032 [P] [US1] Integration tests for the reveal endpoint in backend/tests/integration/accounts/test_reveal_number.py:
  - `401` without a recent re-auth;
  - `403` for a member who is not a legal holder;
  - `200` with `Cache-Control: no-store` and one `account_number.revealed` audit record;
  - `429` on the sixth reveal in an hour;
  - no other response contains the full number (US1 scenario 5, FR-035).

### Implementation for User Story 1

- [X] T033 [US1] Add HoldingVersion (data-model.md HoldingVersion.effective_from, HoldingVersion.reason) and HoldingShare (data-model.md HoldingShare.person_id, HoldingShare.legal_pct, HoldingShare.responsibility_pct), with tenant_id NOT NULL, RLS, append-only triggers, a unique (`version_id`, `person_id`) constraint and a deferred constraint trigger checking that both sums equal 100. Files: backend/pfm/accounts/infrastructure/models.py and backend/pfm/accounts/infrastructure/migrations/0004_holdings.py.
- [X] T034 [P] [US1] Implement the pure share domain in backend/pfm/accounts/domain/shares.py (research.md R3):
  - share-set validation with a missing or excess message;
  - the responsibility default;
  - version selection by date;
  - allocation using the largest-remainder allocator from `pfm.common.allocation` (moved there in T014). The accounts domain never imports `pfm.ledger.domain`;
  - `held_by_others`.
- [X] T035 [US1] Implement `HoldingService` in backend/pfm/accounts/application/holdings.py:
  - add a version; the first version must start on data-model.md FinancialAccount.open_date;
  - rebuild party links through `accounts_port.set_parties` from the current version;
  - write an audit record with the before and after share sets.
- [X] T036 [US1] Implement `AccountRegistrationService` in backend/pfm/accounts/application/registration.py. In one transaction it:
  - creates the backing ledger account (liability for cards, asset otherwise);
  - encrypts the number, and accepts `last4` alone when no full number is given;
  - creates a custom institution when needed;
  - writes the card details;
  - creates the first holding version;
  - posts the opening balance through the F01 opening-balance service, or sets data-model.md FinancialAccount.opening_balance_known to false;
  - applies the type default for data-model.md FinancialAccount.statements_expected;
  - adds the `possible_duplicate` warning (research.md R13);
  - writes the audit record.
- [X] T037 [US1] Implement `BalanceService` in backend/pfm/accounts/application/balances.py (research.md R12):
  - balance as of a date from `accounts_port.balances`, Unknown when the opening balance is unknown;
  - nature: owned, owed or owed_to_me;
  - the allocation and "my share" for `basis=responsibility|legal`;
  - list totals with `incomplete` and the excluded accounts.

  Leave a hook for INR values; T106 fills it.
- [X] T038 [US1] Implement `AccountNumberService.reveal()` in backend/pfm/accounts/application/numbers.py:
  - owner or a current legal holder only;
  - a per-user hourly rate limit taken from settings;
  - writes the `account_number.revealed` audit record;
  - never logs the number.
- [X] T039 [US1] Implement these endpoints with `additionalProperties: false` request validation in backend/pfm/accounts/api/accounts.py and backend/pfm/accounts/api/holdings.py (contracts/openapi.yaml):
  - `GET/POST /financial-accounts` (the default list excludes closed and replaced accounts)
  - `GET/PATCH /financial-accounts/{id}`
  - `POST /financial-accounts/duplicate-check`
  - `GET /financial-accounts/{id}/balance`
  - `POST /financial-accounts/{id}/opening-balance`
  - `GET/POST /financial-accounts/{id}/holdings`
  - `POST /financial-accounts/{id}/reveal-number`, using `RequiresRecentReauth` and `Cache-Control: no-store`
- [X] T040 [P] [US1] Frontend: add two new components and specify every state for each in design-system/components.md (research.md R16; Principle XII):
  - `ShareEditor`: person, legal % and responsibility % rows, a live "adds up to 100%" check, and an effective date;
  - `MaskedNumber`: `••1234` with a reveal action that triggers re-auth. It implements every state listed for it in research.md R16, including revealed with a countdown, disabled, rate-limited error and empty.

  Files: frontend/src/components/accounts/ShareEditor.tsx and frontend/src/components/accounts/MaskedNumber.tsx.
- [X] T041 [US1] Frontend pages, all built from design-system components:
  - frontend/src/app/accounts/page.tsx: accounts grouped by type, total and "my share", a responsibility/legal toggle, and a "Held in someone else's name" badge with icon and text. Each account is shown with `AccountCard` (frontend/src/components/accounts/AccountCard.tsx), a feature composition of Card, Money, Badge and MaskedNumber (research.md R16);
  - frontend/src/app/accounts/new/page.tsx: three steps (what and where, holders, opening balance or "I don't know"), with a duplicate warning dialog;
  - frontend/src/app/accounts/[id]/page.tsx: balance with a link to its entries, holders over time, and the masked number;
  - frontend/src/app/people/page.tsx.
- [X] T042 [P] [US1] Vitest tests for ShareEditor (sum feedback, defaulting responsibility, keyboard use), MaskedNumber (every R16 state), the registration form (an unknown balance shows "Unknown", never ₹0.00), the accounts list and AccountCard (basis toggle, "Held in someone else's name" badge with text, an unknown balance shown as "Unknown") and the people page in frontend/tests/unit/accounts/register.test.tsx and frontend/tests/unit/accounts/people.test.tsx

**Checkpoint**: US1 works on its own. Accounts, holders and "my" figures are the MVP.

---

## Phase 4: User Story 2 - Reconcile an account to its statement (Priority: P1)

**Goal**: record statements, tick off ledger lines, reconcile only when the balances agree and every
line is marked, post missing entries from the statement, and flag breaks, chain gaps and overlaps.

**Independent Test**: one account, one month. Enter the closing balance, tick the lines, add a
missing bank fee, and confirm the statement becomes reconciled only at a ₹0.00 difference
(quickstart scenario 2).

**Needs**: US1 and F01 US8 and US9.

### Tests for User Story 2

- [X] T043 [P] [US2] Unit tests for the reconciliation rules in backend/tests/unit/accounts/test_reconciliation.py:
  - reconcile preconditions: closing = ledger balance on `period_end` and every in-period line marked;
  - likely causes: unmarked lines, lines near either boundary, an amount equal to the difference;
  - the chain gap and date gap computation;
  - balance sign by account nature.
- [X] T044 [P] [US2] Hypothesis property in backend/tests/property/accounts/test_break_detection.py: for random reconciled statements and random postings and reversals, every reconciled statement with `period_end ≥ entry_date` becomes broken and names the causing entry, and no other statement changes state (FR-016, SC-005).
- [X] T045 [P] [US2] Contract tests for these endpoints in backend/tests/contract/test_statements_us2.py:
  - `/statements` (list, create)
  - `/statements/{id}`
  - `/statements/{id}/document` (multipart; requires an Idempotency-Key)
  - `/statements/{id}/lines`
  - `/statements/{id}/cleared-marks`
  - `/statements/{id}/missing-entry`
  - `/statements/{id}/reconcile`
  - `/statements/{id}/unreconcile`

  Assert that `/statements/{id}/reconcile` requires an Idempotency-Key, because with `post_opening_balance` it posts an entry (Principle VIII). A repeat with the same key returns the stored response and posts nothing new.
- [X] T046 [P] [US2] Integration tests in backend/tests/integration/accounts/test_us2_reconcile.py:
  - US2 scenarios 1–5;
  - a line outside the period is refused (`line_outside_period`), with the entry's date and the statement's period in the message (spec edge case);
  - attaching the statement file stores it through the documents module, sets data-model.md Statement.document_id, de-duplicates a re-upload, and is refused once the statement is reconciled (FR-011);
  - an explained reversal pair;
  - bulk marking of 500 lines in one transaction;
  - cleared entries gain a `Verified` EntryStatus;
  - the first statement with an unknown opening balance posts the opening balance and makes the balance known;
  - a missing entry dated in a locked month is posted in the earliest open month, with the statement as its source.
- [X] T047 [P] [US2] Integration tests in backend/tests/integration/accounts/test_statement_overlap.py:
  - two concurrent overlapping inserts: exactly one succeeds, and the other gets `409 statement_overlap`;
  - `supersedes_id` replaces the old statement atomically;
  - the nightly drift check flags a reconciled statement whose ledger balance changed outside the event path.

### Implementation for User Story 2

- [X] T048 [US2] Add these models with tenant_id NOT NULL and RLS on each, in backend/pfm/accounts/infrastructure/models.py and backend/pfm/accounts/infrastructure/migrations/0005_statements.py:
  - Statement (data-model.md Statement.period_start, Statement.period_end, Statement.opening_balance, Statement.closing_balance, Statement.currency, Statement.document_id, Statement.state, Statement.supersedes_id, Statement.chain_gap_amount, Statement.date_gap_days, Statement.source), with the btree_gist exclusion constraint on non-superseded periods;
  - StatementEvent (data-model.md StatementEvent.action, StatementEvent.cause_entry_id, StatementEvent.difference, StatementEvent.reason), append-only;
  - ClearedMark (data-model.md ClearedMark.journal_line_id, ClearedMark.kind, ClearedMark.reason), with the partial unique index on `journal_line_id` among live statements;
  - raw-SQL foreign keys to journal lines, entries and documents.
- [X] T049 [P] [US2] Implement the pure reconciliation domain in backend/pfm/accounts/domain/reconciliation.py (research.md R6):
  - preconditions;
  - the difference;
  - likely-cause ranking;
  - chain and date gap computation;
  - the statement state machine from data-model.md Statement.
- [X] T050 [US2] Implement `StatementService` in backend/pfm/accounts/application/statements.py:
  - create, with the currency check and chain and date gap flags;
  - map the overlap exclusion violation to `409 statement_overlap`, naming the conflicting statement;
  - supersede in the same transaction;
  - attach the statement file through the documents module's application upload service and set data-model.md Statement.document_id (refused once reconciled);
  - audit every change.
- [X] T051 [US2] Implement `ClearingService` in backend/pfm/accounts/application/clearing.py:
  - mark, explain (reason required) and unmark, up to 500 lines in one transaction;
  - the line must be on the account's ledger account, posted and in the period;
  - unmarking is refused on reconciled statements;
  - one audit record per line.
- [X] T052 [US2] Implement `ReconcileService` in backend/pfm/accounts/application/reconcile.py:
  - reconcile, with the optional opening-balance post for the first statement;
  - add `Verified` EntryStatus rows ("statement line") through the ledger application;
  - unreconcile with a reason;
  - `post_missing_entry` through the F01 TransactionService, with `source_type = document` and earliest-open-month dating, then clear the new line;
  - audit every action.
- [X] T053 [US2] Implement the `EntriesPosted` handler that flags every affected reconciled statement as `broken` with the causing entry, inside the posting transaction. Write it in backend/pfm/accounts/application/break_detection.py and register it in backend/pfm/accounts/infrastructure/apps.py.
- [X] T054 [US2] Implement the nightly Celery beat task that recomputes every reconciled statement's ledger balance and flags drift, in backend/pfm/accounts/infrastructure/tasks.py, registered in backend/config/celery.py.
- [X] T055 [US2] Implement the `/statements*` endpoints from contracts/openapi.yaml in backend/pfm/accounts/api/statements.py. `ReconcileRefusal` carries the summary.
- [X] T056 [P] [US2] Frontend: the reconcile page and `ReconcilePanel` in frontend/src/app/accounts/[id]/reconcile/[statementId]/page.tsx and frontend/src/components/accounts/ReconcilePanel.tsx:
  - the statement summary and live difference;
  - the period's lines with bulk tick and explain;
  - likely causes;
  - "Add missing entry";
  - an overlap dialog offering supersede;
  - broken and chain-gap alerts using the Alert pattern.

  Add a statements list and an "Add statement" form on frontend/src/app/accounts/[id]/page.tsx. The form includes an optional statement file upload (PDF or image, up to 25 MB), and a statement's file can also be attached later from the reconcile page.
- [X] T057 [P] [US2] Vitest tests for ReconcilePanel (the difference comes from the API with no client-side money arithmetic, bulk tick, and the reconcile button disabled until reconcile is allowed) and for the statement file upload (type and size errors shown as text; upload hidden once reconciled) in frontend/tests/unit/accounts/reconcile.test.tsx

**Checkpoint**: statements can be reconciled, breaks are flagged in the same transaction as the
posting, and overlaps are refused.

---

## Phase 5: User Story 3 - Recognise transfers between my own accounts (Priority: P1)

**Goal**: propose links between an outflow and an inflow across tracked accounts, showing the
reasons. Auto-link only sure matches. Confirm, bulk-confirm, link manually and unlink, with
categorisation corrected by reclassification and fee differences posted.

**Independent Test**: a ₹10,000 outflow on 05-Nov and inflow on 06-Nov, recorded separately, are
proposed. Confirming links them, and the month's income and expense each fall by ₹10,000
(quickstart scenario 3).

**Needs**: US1 and F01 US2 and US3.

### Tests for User Story 3

- [X] T058 [P] [US3] Unit tests for the pairing rule in backend/tests/unit/accounts/test_matching.py (research.md R8):
  - direction by account nature;
  - the date window;
  - an equal amount, and the fee tolerance as the lower of the amount and percentage limits;
  - the reason codes;
  - competing candidates are reported;
  - auto-link only for a sole candidate on both sides with the same amount, same currency and same reference;
  - accounts that are not tracked are never candidates.
- [X] T059 [P] [US3] Unit tests for reference extraction and normalisation in backend/tests/unit/accounts/test_references.py:
  - UPI RRN, UTR, IMPS and cheque numbers (cheque only with "chq" or "cheque");
  - non-matching narrations produce nothing.
- [X] T060 [P] [US3] Hypothesis property in backend/tests/property/accounts/test_auto_link_safety.py: for random candidate sets, a pair is auto-linked if and only if every auto-link condition holds. Ambiguous sets are never auto-linked (SC-002: 0 incorrect auto-links).
- [X] T061 [P] [US3] Contract tests for these endpoints and the optional `reference` field on F01 `POST /transactions` in backend/tests/contract/test_transfers_us3.py:
  - `/transfer-proposals`, `/transfer-proposals/refresh`, `/transfer-proposals/bulk-confirm`
  - `/transfer-proposals/{id}/confirm`, `/transfer-proposals/{id}/dismiss`
  - `/transfer-matches` (list, manual link), `/transfer-matches/{id}/review`, `/transfer-matches/{id}/unlink`
  - `/settings/accounts`
  - `/outside-transfers`, `/outside-transfers/{entryId}/classify` (requires an Idempotency-Key)

  Assert that `/transfer-matches/{id}/unlink` requires an Idempotency-Key, because it posts the fee reversal (Principle VIII). A repeat with the same key reverses nothing twice.
- [X] T062 [P] [US3] Integration tests in backend/tests/integration/accounts/test_us3_transfers.py:
  - US3 scenarios 1–7;
  - a fee difference posts a "Transfer fees" expense;
  - unlinking reverses the fee entry and keeps the reclassifications;
  - matching runs are idempotent;
  - a dismissed pair is never proposed again;
  - confirming one pair marks the competing proposals stale;
  - an ATM withdrawal into a cash wallet and a card bill payment are proposed as transfers (FR-025);
  - US3 scenario 6: money sent to an untracked account appears under outside transfers, not as a proposal. Classifying it posts an F01 reclassification (no edit, audited): a gift or expense goes to the chosen expense category, and a loan given goes to Receivables from persons with the person. Received money is handled the same way (gift received or income to an income category, loan received to Payables to persons). Classification is refused with `409 open_proposal_exists` while a proposal is open on that entry. A loan received succeeds even though both accounts are liabilities, because both are system accounts;
  - SC-003: confirmed transfers add ₹0.00 to income and expense totals.

### Implementation for User Story 3

- [X] T063 [US3] Add these models with tenant_id NOT NULL and RLS in backend/pfm/accounts/infrastructure/models.py and backend/pfm/accounts/infrastructure/migrations/0006_transfers.py:
  - AccountSettings (data-model.md AccountSettings.transfer_window_days, AccountSettings.fee_tolerance_amount, AccountSettings.fee_tolerance_pct, AccountSettings.fx_tolerance_pct), one row per tenant;
  - TransferProposal (data-model.md TransferProposal.outflow_line_id, TransferProposal.inflow_line_id, TransferProposal.outflow_account_id, TransferProposal.inflow_account_id, TransferProposal.kind, TransferProposal.fee_difference, TransferProposal.implied_rate, TransferProposal.reasons, TransferProposal.state), unique on the line pair;
  - TransferMatch (data-model.md TransferMatch.outflow_entry_id, TransferMatch.inflow_entry_id, TransferMatch.entry_link_id, TransferMatch.method, TransferMatch.kind, TransferMatch.proposal_id, TransferMatch.fee_entry_id, TransferMatch.reclassification_entry_ids, TransferMatch.realised_fx_entry_id, TransferMatch.reviewed_at, TransferMatch.state);
  - TransferMatchEvent (data-model.md TransferMatchEvent.action, TransferMatchEvent.unlink_entry_link_id, TransferMatchEvent.fee_reversal_entry_id), append-only.
- [X] T064 [US3] Add the `fee` posting template in backend/pfm/ledger/domain/templates.py. Add unlink support to F01 counterpart links in backend/pfm/ledger/application/links.py: append an EntryLink row with data-model.md EntryLink.unlinks_link_id, and a "current link" query (data-model.md "Posting templates used"). Add the `fee` template to the "Posting templates" table in specs/001-ledger-core/data-model.md.
- [X] T065 [US3] Add an optional `reference` to F01 `POST /transactions`, stored as an owner-sourced EntryReference. Update specs/001-ledger-core/contracts/openapi.yaml `TransactionCreate`, backend/pfm/ledger/application/transactions.py and backend/pfm/ledger/api/entries.py.
- [X] T066 [P] [US3] Implement the pure matching domain in backend/pfm/accounts/domain/matching.py (pairing, reasons, competing sets, the auto-link decision) and reference extraction and normalisation in backend/pfm/accounts/domain/references.py (research.md R8)
- [X] T067 [US3] Implement `SettingsService` and `GET/PUT /settings/accounts` (owner-only, audited) in backend/pfm/accounts/application/settings.py and backend/pfm/accounts/api/settings.py (research.md R18)
- [X] T068 [US3] Implement `TransferMatchingService` in backend/pfm/accounts/application/transfers.py:
  - load candidates through `accounts_port`;
  - create proposals idempotently;
  - auto-link under the R8 rule;
  - skip dismissed pairs;
  - mark proposals stale when either line is linked elsewhere.
- [X] T069 [US3] Implement `TransferLinkService` in backend/pfm/accounts/application/linking.py. Each of confirm, bulk confirm (≤ 200, each atomic, per-item outcome), manual link, review, unlink (reason required) and dismiss runs in its own transaction. Linking:
  - reclassifies income or expense sides to Transfer in transit through the F01 reclassification service;
  - posts the fee difference with the `fee` template;
  - creates the ledger link and the TransferMatch;
  - writes the audit record.
  Unlink reverses the fee entry and appends the unlink rows.
- [X] T070 [US3] Implement `OutsideTransferService` in backend/pfm/accounts/application/outside_transfers.py (research.md R8, "Money to or from untracked accounts"):
  - list one-sided transfers on tracked accounts that have no open proposal and no link;
  - classify them as gift_given, expense, gift_received, income, loan_given or loan_received through the F01 reclassification service, moving the Transfer-in-transit side to the chosen category or to Receivables or Payables from persons, with the counterparty person;
  - refuse while a proposal is open on the entry;
  - write the audit record.

  Narrow the F01 same-type rule in backend/pfm/ledger/application/reclassification.py: a move between two accounts of the same type is allowed only when both are system accounts. This is needed for loan_received (Transfer in transit → Payables to persons, both liabilities; research.md R8). Record the exception in specs/001-ledger-core/research.md R6. Extend F01's corrections tests so a same-type move between non-system accounts is still refused.

  Also implement `GET /outside-transfers` and `POST /outside-transfers/{entryId}/classify` in backend/pfm/accounts/api/outside_transfers.py.
- [X] T071 [US3] Register an `EntriesPosted` handler that extracts references into EntryReference and queues the matching Celery task with `on_commit`. Add a nightly sweep task. Files: backend/pfm/accounts/application/transfer_events.py, backend/pfm/accounts/infrastructure/tasks.py and backend/pfm/accounts/infrastructure/apps.py.
- [X] T072 [US3] Implement the `/transfer-proposals*` and `/transfer-matches*` endpoints from contracts/openapi.yaml in backend/pfm/accounts/api/transfers.py
- [X] T073 [P] [US3] Frontend: a transfers page with tabs for Proposals (reasons, competing proposals, bulk confirm), Auto-linked for review (keep or unlink), Outside transfers (choose gift, loan, expense or income, with a category or person) and Linked, plus a manual link dialog, in frontend/src/app/transfers/page.tsx. Add an optional reference field to frontend/src/components/ledger/RecordForm.tsx.
- [X] T074 [P] [US3] Frontend: an owner-only matching settings page (matching window in days, fee tolerance as an amount and a percentage, currency-exchange tolerance), using design-system Form layout and Input, with each setting explained in plain language, in frontend/src/app/settings/accounts/page.tsx
- [X] T075 [P] [US3] Vitest tests in frontend/tests/unit/accounts/transfers.test.tsx and frontend/tests/unit/accounts/settings.test.tsx:
  - transfers page: reasons render as text, competing proposals are flagged, bulk confirm shows per-item outcomes;
  - outside-transfer classification: a category is required for gift, expense or income, and a person for a loan;
  - settings page: validation of the range 0–10 days, and members see the settings read-only.

**Checkpoint**: every P1 story is complete. Transfers no longer double-count income or spending.

---

## Phase 6: User Story 4 - See which statement months are missing (Priority: P2)

**Goal**: a month-by-month coverage map per account, and one list of every gap across accounts,
oldest first.

**Independent Test**: an account opened in April 2026 with reconciled statements for April–June and
August shows July, September and October as missing, and March as not applicable (quickstart
scenario 4).

**Needs**: US2 (statements).

### Tests for User Story 4

- [ ] T076 [P] [US4] Unit tests for coverage classification in backend/tests/unit/accounts/test_coverage.py (research.md R7):
  - every state;
  - a cycle from 15-Oct to 14-Nov produces partial months with uncovered ranges;
  - not applicable before opening and after closing;
  - the current month is not yet due;
  - an account with statements not expected shows no gaps;
  - superseded statements are ignored.
- [ ] T077 [P] [US4] Hypothesis property in backend/tests/property/accounts/test_coverage_no_false_gaps.py: for random statement layouts, every month without covered days is reported missing or partial, and no fully covered month is (SC-004).
- [ ] T078 [P] [US4] Contract and integration tests for `/financial-accounts/{id}/coverage` and `/coverage` (US4 scenarios 1–3, with the clock fixed at 2026-11-20) in backend/tests/integration/accounts/test_us4_coverage.py

### Implementation for User Story 4

- [ ] T079 [P] [US4] Implement the pure coverage classifier (merge day ranges by state, classify each month) in backend/pfm/accounts/domain/coverage.py
- [ ] T080 [US4] Implement `CoverageService` (per account; across all accounts, oldest first, cursor-paginated; cash counts attached for cash wallets; honours data-model.md FinancialAccount.statements_expected) in backend/pfm/accounts/application/coverage.py
- [ ] T081 [US4] Implement `GET /financial-accounts/{id}/coverage` and `GET /coverage` in backend/pfm/accounts/api/coverage.py
- [ ] T082 [P] [US4] Frontend: the `CoverageMap` component, a month grid with an icon plus a label for each state and never colour alone. Specify every state in design-system/components.md. Files: frontend/src/components/accounts/CoverageMap.tsx, the all-gaps page frontend/src/app/coverage/page.tsx, and a coverage strip on frontend/src/app/accounts/[id]/page.tsx (research.md R16).
- [ ] T083 [P] [US4] Vitest tests for CoverageMap (every state has an icon and a text label; it is usable with the keyboard and a screen reader) and the all-gaps page (oldest first, each gap links to its account) in frontend/tests/unit/accounts/coverage-map.test.tsx and frontend/tests/unit/accounts/coverage-page.test.tsx

**Checkpoint**: missing statements are visible for every account.

---

## Phase 7: User Story 5 - Track fixed and recurring deposits (Priority: P2)

**Goal**: FDs and RDs with their terms. Funding and maturity are transfers, interest is income with
TDS recorded separately, the maturity value is a labelled projection, and premature closure and
renewal are supported.

**Independent Test**: create a ₹1,00,000 FD funded from savings, record a quarterly interest
credit, then record maturity into savings, checking the balances at each step (quickstart
scenario 5).

**Needs**: US1, US3 (transfers) and F01 US6 (recurring items).

### Tests for User Story 5

- [ ] T084 [P] [US5] Unit tests for the projections in backend/tests/unit/accounts/test_deposit_projection.py:
  - FD compound interest for whole periods plus simple interest on the remaining days at actual/365, for every compounding option;
  - RD with quarterly compounding;
  - results checked against published bank-calculator examples, recorded as test values;
  - full precision, rounded to paisa only for display.
- [ ] T085 [P] [US5] Contract tests for `/deposits`, `/deposits/{id}`, `/deposits/{id}/interest-credits`, `/deposits/{id}/maturity` and `/deposits/{id}/renewal` in backend/tests/contract/test_deposits_us5.py
- [ ] T086 [P] [US5] Integration tests in backend/tests/integration/accounts/test_us5_deposits.py:
  - US5 scenarios 1–6;
  - a cumulative FD credits interest to itself;
  - maturity payout above the balance posts final interest;
  - an existing FD registered with an opening balance instead of a funding transfer;
  - funding and maturity add ₹0.00 to income and expense totals.

### Implementation for User Story 5

- [ ] T087 [US5] Add DepositTerms with tenant_id NOT NULL and RLS in backend/pfm/accounts/infrastructure/models.py and backend/pfm/accounts/infrastructure/migrations/0007_deposits.py. Fields:
  - data-model.md DepositTerms.kind, DepositTerms.principal, DepositTerms.instalment, DepositTerms.instalment_frequency, DepositTerms.rate_pct
  - data-model.md DepositTerms.compounding, DepositTerms.payout, DepositTerms.start_date, DepositTerms.tenure_months, DepositTerms.tenure_days, DepositTerms.maturity_date
  - data-model.md DepositTerms.linked_account_id, DepositTerms.auto_renew, DepositTerms.predecessor_id, DepositTerms.recurring_item_id
- [ ] T088 [US5] Add the `interest_credit` posting template (net to the receiving account, TDS to `SYS-TDS`, gross to interest income with a category) in backend/pfm/ledger/domain/templates.py, exposed through backend/pfm/ledger/application/accounts_port.py. Add it to the "Posting templates" table in specs/001-ledger-core/data-model.md.
- [ ] T089 [P] [US5] Implement the pure deposit domain in backend/pfm/accounts/domain/deposits.py (research.md R9):
  - maturity date derivation;
  - FD and RD projections with a method description;
  - closure arithmetic (final interest or penalty from the actual payout).
- [ ] T090 [US5] Implement `DepositService` in backend/pfm/accounts/application/deposits.py. Every multi-step operation is one transaction, audited:
  - open an FD: register the account, then a funding transfer or, for an existing FD, an opening balance;
  - open an RD: register the account and create an F01 RecurringItem transfer from the linked account;
  - interest credit;
  - maturity or premature closure: final interest or a penalty fee, a payout transfer, then close;
  - renewal: create the successor, transfer, close the old deposit.
- [ ] T091 [US5] Implement the `/deposits*` endpoints from contracts/openapi.yaml, with a projection labelled "Projection" that states its rate, compounding and method, in backend/pfm/accounts/api/deposits.py
- [ ] T092 [P] [US5] Frontend: deposit creation within /accounts/new for FD and RD, and a deposit detail section showing the actual balance, interest credited, TDS, and a projection card labelled "Projection" with its assumptions. Add interest, maturity and renewal dialogs. Files: frontend/src/components/accounts/DepositTerms.tsx and frontend/src/app/accounts/[id]/page.tsx.
- [ ] T093 [P] [US5] Vitest tests for the deposit form and detail (FD and RD fields; the "Projection" label states its rate, compounding and method; actual balance shown apart from the projection; interest, maturity and renewal dialogs) in frontend/tests/unit/accounts/deposits.test.tsx

**Checkpoint**: deposits are tracked as facts, with projections kept separate.

---

## Phase 8: User Story 6 - Keep cash wallets honest (Priority: P3)

**Goal**: record cash counts, propose and post a categorised adjustment for any difference, and
show the count as the wallet's reconciliation.

**Independent Test**: a wallet holds ₹3,000.00. A count of ₹2,650.00 posts a ₹350.00 adjustment
(quickstart scenario 6).

**Needs**: US1 and F01 US7 (adjustments).

### Tests for User Story 6

- [ ] T094 [P] [US6] Contract and integration tests in backend/tests/integration/accounts/test_us6_cash.py:
  - `/cash-counts` and `/cash-counts/{id}/settle`;
  - US6 scenarios 1–2;
  - a surplus posts as income;
  - a later posting dated on or before the count marks the count outdated;
  - counts are allowed only on cash wallets;
  - settling a count adds a `Verified` status with reason "cash count" to the adjustment and to the wallet's entries since the previous settled count, and changes no balance;
  - the wallet's balance after a count comes only from ledger lines and never reads data-model.md CashCount.ledger_balance or StatementEvent.difference (point-in-time evidence, Principle I).

### Implementation for User Story 6

- [ ] T095 [US6] Add CashCount (data-model.md CashCount.counted_on, CashCount.counted_amount, CashCount.ledger_balance, CashCount.difference, CashCount.adjustment_entry_id, CashCount.state) with tenant_id NOT NULL and RLS, in backend/pfm/accounts/infrastructure/models.py and backend/pfm/accounts/infrastructure/migrations/0008_cash_counts.py
- [ ] T096 [US6] Add the `cash_adjustment` posting template (a shortfall is an expense, a surplus is income; a category is required) in backend/pfm/ledger/domain/templates.py, exposed through backend/pfm/ledger/application/accounts_port.py. Add it to the "Posting templates" table in specs/001-ledger-core/data-model.md.
- [ ] T097 [US6] Implement `CashCountService` in backend/pfm/accounts/application/cash.py:
  - record, computing the ledger balance snapshot and the difference;
  - settle by posting the adjustment, then add a `Verified` EntryStatus row (reason "cash count") to the adjustment entry and to every cash-wallet entry dated since the previous settled count (research.md R10), and write the audit record;
  - an `EntriesPosted` handler that marks counts outdated, registered in backend/pfm/accounts/infrastructure/apps.py.
- [ ] T098 [US6] Implement the `/cash-counts*` endpoints in backend/pfm/accounts/api/cash.py
- [ ] T099 [P] [US6] Frontend: a cash-count page showing the counted amount, the computed difference from the API, a category choice and a confirm step, in frontend/src/app/accounts/[id]/cash-count/page.tsx
- [ ] T100 [P] [US6] Vitest tests for the cash-count page (the difference and shortfall or surplus come from the API; settling requires a category; an outdated count is labelled with text) in frontend/tests/unit/accounts/cash-count.test.tsx

**Checkpoint**: cash wallets reconcile through counts.

---

## Phase 9: User Story 7 - Manage the account lifecycle (Priority: P3)

**Goal**: dormant, close (only at a zero balance, or with a final transfer or write-off), replace
with a successor, and reopen with a reason, keeping the full history.

**Independent Test**: close a ₹0.00 account, try to close a non-zero one, and link an upgraded card
to its predecessor (quickstart scenario 7).

**Needs**: US1, US3 (final transfer) and F01 US7 (write-off adjustment).

### Tests for User Story 7

- [ ] T101 [P] [US7] Unit tests for the lifecycle state machine (every allowed and refused transition; a reason is required for reopen and dormant) in backend/tests/unit/accounts/test_lifecycle.py
- [ ] T102 [P] [US7] Contract and integration tests in backend/tests/integration/accounts/test_us7_lifecycle.py:
  - `/financial-accounts/{id}/lifecycle`;
  - US7 scenarios 1–4;
  - closing with `final_transfer_to_account_id` or `write_off_category_id` is atomic;
  - posting to a closed account is refused;
  - the first movement moves `open` to `active`;
  - closed accounts still appear in coverage and history up to their close date.

### Implementation for User Story 7

- [ ] T103 [US7] Add AccountLifecycleEvent (data-model.md AccountLifecycleEvent.from_state, AccountLifecycleEvent.to_state, AccountLifecycleEvent.effective_date, AccountLifecycleEvent.reason, AccountLifecycleEvent.successor_id, AccountLifecycleEvent.final_entry_id), append-only with tenant_id NOT NULL and RLS, in backend/pfm/accounts/infrastructure/models.py and backend/pfm/accounts/infrastructure/migrations/0009_lifecycle.py
- [ ] T104 [P] [US7] Implement the pure lifecycle state machine in backend/pfm/accounts/domain/lifecycle.py (research.md R11; data-model.md FinancialAccount.state, FinancialAccount.successor_id, FinancialAccount.close_date)
- [ ] T105 [US7] Implement `LifecycleService` in backend/pfm/accounts/application/lifecycle.py:
  - close: zero-balance check on the date with no later entries, otherwise `409 balance_not_zero` with offers;
  - an optional final transfer or write-off in the same transaction;
  - close and reopen the ledger account through `accounts_port`;
  - replace with a successor;
  - reopen with a reason;
  - an `EntriesPosted` handler for `open → active`;
  - an audit record for every change.

  Also implement `GET/POST /financial-accounts/{id}/lifecycle` in backend/pfm/accounts/api/lifecycle.py.
- [ ] T106 [P] [US7] Frontend: lifecycle actions on the account page (dormant, close with a final-transfer or write-off choice, replace, reopen with a reason), predecessor and successor links, and a "Show closed" filter on the list, in frontend/src/app/accounts/[id]/page.tsx and frontend/src/app/accounts/page.tsx
- [ ] T107 [P] [US7] Vitest tests for the lifecycle actions (close is refused with the balance_not_zero offers shown; reopen requires a reason; the "Show closed" filter; predecessor and successor links) in frontend/tests/unit/accounts/lifecycle.test.tsx

**Checkpoint**: every account state is representable and history stays complete.

---

## Phase 10: Foreign-currency accounts (FR-005a–FR-005c; extends US1 and US3)

**Goal**: accounts in any currency. INR values use a dated, sourced ECB rate, or are Unknown when no
rate exists. Revaluation is shown separately. Exchanges are matched as one currency exchange, and
realised gains and losses stay out of income and spending.

**Independent Test**: quickstart scenario 8.

**Needs**: US1, US3 and F01 US7 (the exchange entry).

**Not part of the MVP**: these tasks are labelled US1 or US3 because they extend those stories,
but they are built after the P1–P3 stories. In the MVP (Phases 1–3), a foreign-currency account
can be registered and shows its balance in its own currency, but its INR value shows as Unknown
until this phase is done.

### Tests

- [ ] T108 [P] [US1] Unit tests in backend/tests/unit/accounts/test_fx.py:
  - the cross rate via EUR at full precision;
  - rate-for-date with a look-back of up to 4 days;
  - Unknown beyond that;
  - the household-rate fallback only for currencies with no ECB rate;
  - the revaluation formula;
  - the weighted-average INR cost and the realised gain or loss.
- [ ] T109 [P] [US1] Integration tests in backend/tests/integration/accounts/test_ecb_rates.py:
  - parse the stored sample tests/fixtures/anonymised/f02/ecb-sample.xml with defusedxml;
  - an entity-expansion payload is rejected;
  - a day-on-day move above 10% is quarantined;
  - re-loading is idempotent;
  - the fetch request carries no tenant data;
  - the app role cannot write `exchange_rate`.
- [ ] T110 [P] [US3] Integration tests in backend/tests/integration/accounts/test_fx_accounts.py:
  - quickstart scenario 8, steps 1–4;
  - the INR value is Unknown when no rate exists and totals are incomplete;
  - an exchange proposal falls within the fx tolerance;
  - confirming links one exchange and posts charges as a fee;
  - exchanging back posts `realised_fx` to `SYS-FX-RESULT`;
  - income and expense stay at ₹0.00 (SC-008a).

### Implementation

- [ ] T111 [US1] Add these tables in backend/pfm/accounts/infrastructure/models.py and backend/pfm/accounts/infrastructure/migrations/0010_exchange_rates.py:
  - ExchangeRate (data-model.md ExchangeRate.currency, ExchangeRate.rate_date, ExchangeRate.inr_per_unit, ExchangeRate.source, ExchangeRate.source_payload_ref, ExchangeRate.fetched_at, ExchangeRate.superseded_by_id, ExchangeRate.quarantined), shared reference data with SELECT-only privileges for the app role and the partial unique index;
  - HouseholdRate (data-model.md HouseholdRate.currency, HouseholdRate.rate_date, HouseholdRate.inr_per_unit, HouseholdRate.note), tenant-owned with RLS.
- [ ] T112 [P] [US1] Implement the pure FX domain (cross rate, rate selection, revaluation, weighted-average cost) in backend/pfm/accounts/domain/fx.py (research.md R5)
- [ ] T113 [US1] Implement the ECB client and parser in backend/pfm/accounts/infrastructure/ecb.py:
  - TLS to the configured host only, with defusedxml;
  - schema and range checks, with quarantine;
  - a daily Celery beat task in backend/pfm/accounts/infrastructure/tasks.py;
  - the `load_exchange_rates` command (`--sample`, `--history`) in backend/pfm/accounts/infrastructure/management/commands/load_exchange_rates.py.
- [ ] T114 [US1] Implement `RateService` (the rate for a date with its source and rate date; household rates refused with `409 ecb_rate_exists` when an ECB rate exists) in backend/pfm/accounts/application/rates.py. Implement `GET /exchange-rates` and `POST /household-rates` in backend/pfm/accounts/api/rates.py.
- [ ] T115 [US1] Fill the INR hook in `BalanceService`: INR value and "my" INR value with the rate view, Unknown when no rate, and `incomplete` totals. Add a revaluation read model for a period. Files: backend/pfm/accounts/application/balances.py and backend/pfm/accounts/application/revaluation.py.
- [ ] T116 [US3] Add the `realised_fx` posting template (between `SYS-FX` in INR and `SYS-FX-RESULT`, `Derived`) in backend/pfm/ledger/domain/templates.py, exposed through accounts_port, and add it to the "Posting templates" table in specs/001-ledger-core/data-model.md. Extend matching and linking with `currency_exchange` proposals: implied rate within data-model.md AccountSettings.fx_tolerance_pct, linking as an F01 exchange, charges as a fee, and `realised_fx` at the weighted-average cost when selling foreign currency. Files: backend/pfm/accounts/domain/matching.py and backend/pfm/accounts/application/linking.py.
- [ ] T117 [P] [US1] Frontend: show the INR value with its rate date and "ECB" or "Your rate" source, show "Unknown" when there is no rate, add a household-rate entry dialog, and show the effective rate on exchange proposals. Files: frontend/src/components/accounts/InrValue.tsx, frontend/src/app/accounts/page.tsx and frontend/src/app/transfers/page.tsx.
- [ ] T118 [P] [US1] Vitest tests for InrValue and the household-rate dialog (the rate date and source are shown as text; no rate shows "Unknown", never ₹0.00; the INR figure comes from the API with no client-side money arithmetic) in frontend/tests/unit/accounts/inr-value.test.tsx

**Checkpoint**: foreign-currency accounts reconcile in their own currency and never distort income
or spending.

---

## Phase 11: Polish & Cross-Cutting Concerns

**Purpose**: isolation, secrets, audit completeness, the representative month, performance and
end-to-end checks across all stories.

- [ ] T119 [P] Extend the isolation suite: every F02 endpoint refuses cross-tenant access with `404`, with and without the ORM filter (RLS forced) (SC-009, FR-037), in backend/tests/isolation/test_cross_tenant_accounts.py
- [ ] T120 [P] Member-access tests in backend/tests/isolation/test_member_access_accounts.py:
  - a member sees only accounts where they are a current holder or responsible party;
  - other lines are redacted as "another household account";
  - only the owner changes holdings, settings and lifecycle;
  - a legal holder may reveal a number, and other members may not.
- [ ] T121 [P] Schema-scan test in backend/tests/contract/test_no_secret_fields.py (FR-036, SC-007):
  - no request or response property is named like password, pin, cvv or otp;
  - no response schema exposes `account_number` except `reveal-number`;
  - serializers reject unknown fields.
- [ ] T122 [P] Extend the logging allow-list and audit masking to F02 identifiers, and test that no full number appears in the logs or audit before/after values, in backend/pfm/common/logging.py and backend/tests/unit/common/test_logging_accounts.py
- [ ] T123 [P] Audit-completeness test in backend/tests/integration/audit/test_audit_completeness_accounts.py: every change listed under an "Audit" heading in data-model.md (people, accounts, number set and reveal, holdings, card details, deposits, statements, marks, cash counts, proposals, matches, outside-transfer classifications, statement file attachments, lifecycle, household rates, settings) writes exactly one audit record with the actor (FR-018, FR-023).
- [ ] T124 [P] Append-only and schema-invariant tests in backend/tests/integration/accounts/test_append_only.py, extending backend/tests/integration/test_schema_invariants.py:
  - HoldingVersion, HoldingShare, StatementEvent, TransferMatchEvent, AccountLifecycleEvent and EntryReference reject UPDATE and DELETE;
  - every accounts table has `tenant_id NOT NULL` and forced RLS;
  - no float columns.
- [ ] T125 Build the representative-month fixture in tests/fixtures/anonymised/f02/representative_month.json: 8 accounts, about 300 entries, statements, references, deliberately removed statements, ambiguous transfers and a USD account. Test values only.
- [ ] T126 Acceptance tests over the fixture in backend/tests/acceptance/accounts/test_representative_month.py:
  - SC-002: at least 95% of true transfers auto-linked or proposed, 0 wrong auto-links;
  - SC-003: ₹0.00 transfers in totals;
  - SC-004: 100% of missing months found, 0 false gaps;
  - SC-005: reconciled means equal, and every break is flagged;
  - SC-006: shares exact to the paisa;
  - SC-008a.
- [ ] T127 [P] Performance tests in backend/tests/performance/test_accounts_performance.py (plan.md "Performance Goals"):
  - the account list with 30 accounts in under 1 s;
  - coverage for all accounts over 5 years in under 1 s;
  - transfer suggestions for a 300-transaction month in under 2 s;
  - auto-matching within 10 s of posting.
- [ ] T128 [P] Playwright end-to-end flow, with axe in light and dark mode on every page visited, in frontend/tests/e2e/accounts.spec.ts: sign in → register a joint account → add a statement → reconcile with a missing fee → confirm a transfer proposal → view coverage.
- [ ] T129 Run the DESIGN_RULES.md pre-ship checklist for every F02 screen and record the results in specs/002-account-management/checklists/ui-preship.md
- [ ] T130 Run the usability sessions (SC-001 month-end reconciliation under 15 minutes; SC-008 registration under 2 minutes, 5 participants, 90% succeed on the first attempt) and record them in specs/002-account-management/checklists/usability.md
- [ ] T131 Run the quickstart.md validation end to end and record the results in specs/002-account-management/checklists/quickstart-run.md
- [ ] T132 Confirm both coverage gates are at 100% and list every `pragma: no cover` with its justification in specs/002-account-management/checklists/coverage-exceptions.md

---

## Dependencies & Execution Order

### Phase dependencies

- **F01 prerequisites**: see the table at the top. Phase 2 needs F01 US2 (T018) and F01 US8
  (T023).
- **Setup (Phase 1)**: no dependencies within F02. T007 runs before any accounts migration.
- **Foundational (Phase 2)**:
  - depends on Setup and blocks every user story;
  - T014 → T015 (dispatcher before the event);
  - T019 needs T015, T016 and T018;
  - T022 → T024 (institution foreign key);
  - T023 → T024;
  - T020 before T033 (HoldingShare references Person).
- **User stories (Phases 3–9)**: all depend on Phase 2.
- **Foreign currency (Phase 10)**: after US1 and US3.
- **Polish (Phase 11)**: after the stories you intend to ship. T125 comes before T126.

### User story dependencies

| Story | Depends on |
|---|---|
| US1 (P1) | Phase 2 and F01 US5. Creates the accounts every other story uses |
| US2 (P1) | US1, F01 US8 and F01 US9 |
| US3 (P1) | US1, F01 US2 and F01 US3. Can run in parallel with US2 |
| US4 (P2) | US2 (statements) |
| US5 (P2) | US1, US3 (transfer linking for funding and maturity) and F01 US6 |
| US6 (P3) | US1 and F01 US7. Uses US3 only for the ATM-withdrawal proposal check |
| US7 (P3) | US1, US3 (final transfer) and F01 US7 |

### Within each story

1. Tests first, confirmed failing.
2. Models and migrations.
3. Domain.
4. Application services.
5. API.
6. Frontend.

Tasks that edit the same file run in phase order, not in parallel:

- backend/pfm/ledger/domain/templates.py: T064, T088, T096, T116
- backend/pfm/accounts/infrastructure/models.py: every model task
- backend/pfm/accounts/infrastructure/apps.py: T053, T071, T097, T105
- backend/pfm/accounts/infrastructure/tasks.py: T054, T071, T113
- frontend/src/app/accounts/[id]/page.tsx: T041, T056, T082, T092, T106

---

## Parallel Examples

### Phase 2

```text
Task: "T009 Event dispatcher unit tests in backend/tests/unit/common/test_events.py"
Task: "T012 Number crypto unit tests in backend/tests/unit/accounts/test_number_crypto.py"
Task: "T013 Account schema integration tests in backend/tests/integration/accounts/test_account_schema.py"
Task: "T014 Event dispatcher in backend/pfm/common/events.py"
Task: "T020 Person extension in backend/pfm/identity/infrastructure/models.py"
Task: "T022 Institutions reference data"
```

### User Story 1

```text
Task: "T028 Share domain unit tests"
Task: "T029 Share allocation property"
Task: "T030 Contract tests in backend/tests/contract/test_accounts_us1.py"
Task: "T031 US1 integration tests"
Task: "T032 Reveal endpoint tests"
Task: "T034 Share domain in backend/pfm/accounts/domain/shares.py"
Task: "T040 ShareEditor and MaskedNumber components"
```

### User Story 2 and User Story 3 together (after US1)

```text
Developer A: T043–T057 (statements, reconciliation, break detection)
Developer B: T058–T075 (matching, linking, transfers UI)
Shared file to coordinate: backend/pfm/accounts/infrastructure/models.py (T048 vs T063), apps.py (T053 vs T071)
```

### After the P1 stories

```text
US4 (after US2), US5 and US7 (after US3) and US6 can proceed in parallel; Phase 10 after US1 and US3.
```

---

## Implementation Strategy

### MVP first (US1 only)

1. Finish the F01 prerequisites that Phase 2 and US1 need (F01 US2, US5 and US8).
2. Phase 1: Setup.
3. Phase 2: Foundational.
4. Phase 3: US1.
5. Stop and validate with quickstart scenario 1 and the gates.

### Incremental delivery

1. MVP (US1) → US2 reconciliation → US3 transfers. These are all the P1 stories: balances proven
   against statements, with no double counting.
2. US4 coverage and US5 deposits: the P2 stories, enough for the monthly close.
3. US6 cash and US7 lifecycle: the P3 stories, for completeness.
4. Phase 10 foreign currency, then Phase 11 polish. After that, F03 (statement ingestion) can feed
   the same reconciliation.

---

## Notes

- Every test task must fail before its implementation task starts (Principle IX).
- Commit after each task or logical group, and keep migrations reversible.
- Never put real statements, account numbers or names in the repository. Fixtures go only in
  tests/fixtures/anonymised/.
- UI tasks follow DESIGN_RULES.md: tokens only, components first, icon plus label for status.
