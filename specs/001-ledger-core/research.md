# Research: Ledger Core (F01)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-11-30

F01 is the first feature planned, so this research also fixes the foundations every later plan
reuses (repository layout, tenancy, audit, authentication, money handling, API conventions). Each
item below records the decision, why it was chosen and what else was considered. The constitution's
binding stack (Python/Django/DRF, PostgreSQL, Next.js + TypeScript, Celery + Redis, S3-compatible
storage) is taken as given and not re-litigated.

---

## R1. Versions

- **Decision**: Python 3.13; Django 5.2 LTS; Django REST Framework 3.16; drf-spectacular; PostgreSQL 17;
  Next.js 16 (App Router) with React 19 and TypeScript 5 (`strict`); Node 22 LTS; Celery 5 with
  Redis 7. Exact versions are pinned in lockfiles (`uv.lock`, `pnpm-lock.yaml`).
- **Rationale**: Django 5.2 is the current long-term-support release (security fixes into 2028), which
  suits a money system; the next LTS (6.2) is the planned upgrade point. Python 3.13 and PostgreSQL 17
  are mature, supported releases within the constitution's "3.12+" and "16+" floors.
- **Alternatives considered**: Django 6.0 (newer features, but shorter support window, forcing an
  upgrade within months); PostgreSQL 16 (fine, but 17 brings better vacuum and JSON performance at no
  cost).

## R2. Repository layout and module boundaries

- **Decision**: One repository with `backend/` (one Django project, modules under `backend/pfm/`) and
  `frontend/` (one Next.js app). Each backend module has four layers: `domain/` (plain Python rules),
  `application/` (services, DTOs, ports, domain events: the module's public interface),
  `infrastructure/` (Django models, repositories, DB triggers via migrations), `api/` (DRF views and
  serializers). `import-linter` contracts enforce: (1) layers point inward; (2) other modules import only
  `pfm.<module>.application`; (3) `domain` never imports Django.
- **F01 modules**: `common` (money, tenancy context, idempotency, problem details, clock),
  `identity` (tenant/household, users, memberships, persons, authentication), `audit` (hash-chained
  log), `documents` (attachment storage; grows into F09 Vault), `ledger` (everything in the spec).
- **Rationale**: Matches Principle VII exactly and gives later modules (`accounts`, `ingestion`, …) a
  template to copy.
- **Alternatives considered**: separate repositories (rejected: one deployable, one team); Django apps
  without layers (rejected: business rules leak into views and models).

## R3. How a journal line represents debit or credit

- **Decision**: Each line has `side` (`D` or `C`) and `amount` (`NUMERIC(19,4)`, `CHECK amount > 0`),
  plus `currency` (ISO 4217). A line therefore cannot carry both a debit and a credit, by construction.
- **Rationale**: Satisfies FR-001 and the constitution's "no line may carry both" invariant structurally
  instead of with a two-column check; sums per side are simple filtered aggregates.
- **Alternatives considered**: `debit` and `credit` columns with a check that exactly one is non-zero
  (works, but needs a check and invites zero rows); a signed amount (rejected: sign conventions per
  account type confuse non-accountants and reviewers).

## R4. Enforcing balance, immutability and locked periods in the database

- **Decision**: Three PostgreSQL triggers, created in migrations:
  1. **Balance**: a `DEFERRABLE INITIALLY DEFERRED` constraint trigger on `journal_line` and
     `journal_entry` that, at commit, checks for each posted entry touched: Σdebit = Σcredit per
     currency, at least two lines, total > 0.
  2. **Immutability**: a `BEFORE UPDATE OR DELETE` trigger on `journal_entry` and `journal_line` that
     rejects any change to a row whose entry is posted. The only permitted update is the single
     `draft → posted` transition of `journal_entry.state` (and setting `posted_at`/`posted_by`).
     The application's database role also has no `DELETE` privilege on these tables.
  3. **Locked periods**: a `BEFORE INSERT OR UPDATE` trigger that rejects posting an entry whose
     date falls in a period with state `locked` for that tenant.
- **Everything mutable lives elsewhere**: notes, fact status, category tags and links are stored in
  separate, versioned or append-only tables (see data-model.md), so a posted entry row never needs to
  change.
- **Rationale**: Principle II and the Money & Ledger Rules require the database to enforce the
  invariants, not only the domain layer; deferred checking lets an entry and its lines be inserted in
  one transaction and checked once.
- **Alternatives considered**: application-only checks (rejected by the constitution); a `CHECK`
  constraint (cannot aggregate across rows); storing status and notes on the entry with a column-level
  whitelist in the trigger (rejected: more fragile than moving mutable data out).

## R5. Money in Python, the API and the frontend

- **Decision**: A `Money` value object (`Decimal` amount + currency) in `pfm.common.money`, built only
  from `str`/`int`/`Decimal` (a `float` raises `TypeError`). One decimal context module sets precision
  and `ROUND_HALF_UP`; INR rounds to 2 places only at named boundaries. INR inputs with more than 2
  decimals are rejected (spec edge case), not rounded. Splits that must divide an amount use a
  largest-remainder allocator that puts any leftover paisa on the last part and reports which part.
  The API serialises money as `{"amount": "450.00", "currency": "INR"}`. The frontend uses `decimal.js`
  for display and input validation only; totals always come from the API.
- **Enforcement**: a `ruff` banned-API rule for `float(` in money packages, a custom lint check that
  fails on `FloatField` in models, an ESLint rule that forbids arithmetic operators on values typed
  `MoneyString`, and Hypothesis tests that feed floats to every money constructor.
- **Rationale**: Directly implements the Money & Ledger Rules.
- **Alternatives considered**: `py-moneyed` (adds currency formatting we don't need and allows float
  construction unless wrapped); integer paise (rejected: mutual-fund units and rates need other scales,
  and the constitution mandates `NUMERIC`).

## R6. Categories as versioned tags

- **Decision**: Income and expense lines post to income and expense ledger accounts (for example
  "Household expenses"). The category is a row in `category_tag` (line, version, category, assigned by,
  source: owner/rule/import, rule id and confidence when automatic, recorded at). The current tag is
  the highest version. Category totals join lines to their current tag; "as of" totals (for locked
  periods) use the latest version recorded before the lock time. A line with no tag reports as
  "Uncategorised" (FR-016) and appears in the review list. Bulk recategorisation inserts one new
  version per line in one transaction with one audit record per line.
- **Rationale**: The F01 clarification (categories never change posted entries) and FR-008; keeps
  reclassification entries only for moves between account types.
- **Exception (added by F02, research R8)**: a reclassification between two accounts of the same
  type is allowed only when both are system accounts (`is_system`). Moving Transfer in transit to
  Payables to persons for a loan received is the case: both are liabilities. Category changes
  between income or expense accounts are still made by re-tagging, and a move between two
  non-system accounts of one type is still refused.
- **Alternatives considered**: one income/expense ledger account per category (rejected by the
  clarification: recategorising would require reversal entries); a mutable `category_id` column
  (rejected: loses history, breaks locked-period reproducibility).

## R7. Tenancy and per-member access

- **Decision**:
  - Every tenant-owned table has `tenant_id NOT NULL` from its first migration.
  - The request's tenant is held in a `contextvars` variable set by middleware after authentication.
    All repositories go through a `TenantScopedManager` whose default queryset raises
    `TenantNotSet` if no tenant is in context (fail closed).
  - PostgreSQL row-level security policies are created in the same migrations, keyed on
    `current_setting('app.tenant_id')`, which the middleware sets with `SET LOCAL` per transaction.
    RLS is enabled from day one.
  - Per-member visibility (FR-040a–c) sits behind an `AccountVisibility` port in
    `ledger.application`. F01's adapter grants the owner everything and grants a member only the
    ledger accounts linked to that member in `ledger_account_party`, a link table F02 will maintain
    from holders and responsibility shares. Until F02 exists, only the owner sees accounts unless a
    party link exists, as the spec's assumption states.
  - A member viewing an entry that touches an account they cannot see gets that line redacted as
    "another household account" by the application service, never by the frontend.
- **Rationale**: Principle XI ("unscoped queries fail closed", RLS-ready) plus the clarified access
  model. Turning RLS on now costs little and gives defence in depth for the most sensitive data.
- **Alternatives considered**: schema-per-tenant (heavy migrations, poor fit for shared reference
  data); RLS only later (constitution allows it, but the retrofit risk is higher than doing it now).

## R8. Audit log

- **Decision**: `audit` module with an append-only `audit_record` table: tenant, sequence (per tenant,
  gap-free), actor (user or system component), action, object type and id, before and after (JSON,
  with identifiers masked), channel (web, api, system, assistant), request id, timestamp,
  `prev_hash` and `hash = SHA-256(prev_hash ‖ canonical JSON of the record)`. Inserts take a per-tenant
  advisory lock so the chain is linear. A trigger rejects `UPDATE` and `DELETE`; the application role
  lacks those privileges. A verification command recomputes the chain. Audit records are written in
  the same transaction as the change they describe, so there is no change without its record.
- **Rationale**: Principle X ("append-only and tamper-evident, hash-chained") and FR-010/FR-040c.
- **Alternatives considered**: `django-simple-history` or `django-auditlog` (no hash chain, mutable
  tables); writing audit asynchronously via Celery (rejected: a crash could leave a change unaudited).

## R9. Idempotency and concurrency

- **Decision**: Every POST that creates a financial record requires an `Idempotency-Key` header. An
  `idempotency_key` table (tenant, key, request fingerprint, response status and body, created at;
  unique on tenant + key) stores the first result; a repeat with the same fingerprint returns the
  stored response, a repeat with a different body returns `409`. Keys expire after 24 hours.
  Concurrent corrections: the correction service locks the original entry row (`SELECT … FOR UPDATE`),
  and a unique partial index on `journal_entry(reverses_entry_id)` guarantees an entry is reversed at
  most once; the loser gets a clear `409` ("already corrected").
- **Rationale**: FR-036, the double-submission and concurrent-correction edge cases, Principle VIII.
- **Alternatives considered**: client-side de-duplication only (not sufficient); optimistic version
  columns on entries (entries are immutable, so a uniqueness rule is simpler).

## R10. Authentication and re-authentication

- **Decision**: `django-allauth` (accounts + MFA) with TOTP and WebAuthn passkeys, session cookies
  (`HttpOnly`, `Secure`, `SameSite=Lax`), CSRF protection, and allauth's re-authentication flow for
  sensitive actions (unlocking a period, viewing protected values, exports later). Next.js acts as a
  backend-for-frontend: browser → Next.js (same site) → Django API with the session cookie forwarded;
  no tokens in browser storage.
- **Rationale**: Principle X requires passkeys or TOTP and re-auth for sensitive actions; allauth
  covers both, maintained and widely used.
- **Alternatives considered**: JWT in browser storage (XSS exposure); a hosted identity provider
  (external dependency holding household identities; unnecessary for a single tenant).

## R11. Recurring items and expected entries

- **Decision**: Expected entries are materialised rows, generated idempotently (unique on recurring
  item + occurrence date) for a rolling 12-month horizon by a daily Celery beat task and immediately
  when a recurring item is created or changed. They live in `expected_entry`, never in the journal, so
  they cannot affect balances. Skipping or changing future occurrences rewrites only rows in state
  `upcoming`; `fulfilled` rows and posted entries are untouched. Overdue = due date passed and state
  `upcoming`.
- **Rationale**: Expected entries carry state (skipped, fulfilled with link and difference), so they
  must be stored; the 12-month horizon matches F11's clarified forecast horizon.
- **Alternatives considered**: computing occurrences on the fly (cannot hold skip/fulfil state per
  occurrence); posting expected entries to the journal with a flag (rejected: risks counting them as
  facts, contrary to FR-025).

## R12. Attachments

- **Decision**: `documents` module stores files in S3-compatible storage (MinIO in development).
  SHA-256 of the plaintext is the content fingerprint, unique per tenant (re-upload links the existing
  document). Files are envelope-encrypted: a random per-document data key (AES-256-GCM) is wrapped by a
  per-tenant key-encryption key held outside the database (environment/KMS). Accepted types for F01:
  PDF, JPEG, PNG, HEIC (sniffed by content, not extension); size limit 25 MB. An `entry_attachment`
  link table connects documents to entries. When F09 is built, the same `documents` module becomes the
  vault without changing links.
- **Rationale**: FR-029, Principle III (originals unaltered, hash first) and Principle X (envelope
  encryption).
- **Alternatives considered**: storing files in PostgreSQL (bloats backups and the database);
  server-side S3 encryption only (the storage provider would hold the keys).

## R13. Fact status and its changes

- **Decision**: `entry_status` history table (entry, status, reason, evidence reference, recorded by,
  recorded at); the current status is the latest row. Owner entries start `Inferred`; a confirming
  statement line, attachment marked as evidence, reconciliation or cash count adds a `Verified` row.
  Status never filters or weights any query (FR-013a): balance and report queries do not read it at all.
- **Rationale**: Keeps posted entries immutable while letting status change; makes "Inferred counts in
  full" a structural property, testable by asserting the balance queries ignore status.
- **Alternatives considered**: a mutable status column on the entry (conflicts with R4).

## R14. Balances and performance

- **Decision**: Balances are computed by aggregating lines: `SUM(CASE side …)` over
  `(tenant_id, ledger_account_id, entry_date)` with a covering index, restricted to posted entries.
  Trial balance aggregates by account and currency. No stored running balances in F01.
- **Rationale**: SC-006 (under 2 s on 50,000 entries) is comfortably met by an indexed aggregate at
  this scale (about 120,000 lines); stored balances would add a second home for the same fact,
  contrary to Principle I.
- **Alternatives considered**: materialised per-month balance snapshots (deferred: add only if
  measurements require, recorded in Complexity Tracking at that time).

## R15. Dates, time zone and "future"

- **Decision**: Entry dates are calendar dates (`DATE`). "Today" is evaluated in the household's time
  zone (default `Asia/Kolkata`, a tenant setting), through an injectable clock in `pfm.common`, so tests
  can fix time. Periods are calendar months keyed `YYYY-MM`.
- **Rationale**: FR-037 (refuse future-dated postings) depends on the household's "today"; an injected
  clock makes it testable.

## R16. Frontend and API client

- **Decision**: Next.js App Router with server components for reads and server actions forwarding to
  the Django API; TypeScript client generated from the OpenAPI schema with `openapi-typescript` and
  called through `openapi-fetch`; forms with React Hook Form + Zod schemas generated from OpenAPI;
  `decimal.js` for money display. F01 screens: record income/expense/transfer/split, entry detail
  (plain view + journal lines), correct entry, account balance with entries, trial balance,
  uncategorised review with bulk categorise, recurring items and expected list, period settings.
- **Rationale**: Principle VIII (frontend only uses the generated client) and V (plain language first,
  accounting one click away).

## R17. Test strategy

- **Decision**:
  - **Unit**: pytest on `domain` and `application` with in-memory fakes.
  - **Property-based**: Hypothesis state machine generating sequences of post, correct, reverse,
    split and lock actions (≥ 10,000 runs in the nightly profile, SC-002), asserting balance per
    currency, reversal restoration and float rejection.
  - **Integration**: pytest-django against PostgreSQL 17 in Testcontainers, exercising every trigger
    (balance, immutability, locked period, audit append-only, RLS).
  - **Contract**: schemathesis against the generated OpenAPI schema, plus an OpenAPI diff in CI.
  - **Isolation**: cross-tenant and cross-member tests for every endpoint (SC-010, SC-011).
  - **Boundaries**: import-linter in CI.
  - **Frontend**: Vitest + Testing Library; Playwright for record → correct → view balance → trial
    balance.
  - **Coverage**: 100% line and branch for backend and frontend, as the constitution requires.
  - **Volume**: a seeded 50,000-entry ledger fixture for SC-001 and SC-006.
- **Rationale**: Principle IX, mapped to the spec's success criteria.

## Open items carried forward (not blocking F01)

- Exchange-rate source for foreign-currency accounts (F02 plan).
- AI provider and assistant-connector mechanics (F03 plan).
- Notification channel providers (F10 plan).
