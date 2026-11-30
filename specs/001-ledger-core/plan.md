# Implementation Plan: Ledger Core (Personal Accounting)

**Branch**: `001-ledger-core` (spec directory; no git branch created) | **Date**: 2026-11-30 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-ledger-core/spec.md`

## Summary

F01 builds the book of record every other feature posts through: balanced double-entry journal
entries created from plain-language forms, posted entries that can never change (corrections by linked
reversal), categories as versioned tags on lines, splits, transfers, opening balances, recurring items
that produce expected entries (never facts), attachments and notes, optional period locking, and
per-member visibility with a full audit trail.

The approach (see [research.md](research.md)):

- A Django modular monolith with layered modules: `common`, `identity`, `audit`, `documents` and
  `ledger`.
- PostgreSQL enforces the ledger invariants with triggers: balance per currency, immutability of
  posted rows, and no postings into locked periods.
- Everything that may change (status, notes, category tags, links) lives in separate versioned or
  append-only tables.
- Tenant isolation uses fail-closed repositories plus row-level security from the first migration.
- Every change writes a hash-chained audit record in the same transaction.
- The API contract is defined first in [contracts/openapi.yaml](contracts/openapi.yaml). Next.js
  consumes it through a generated client.

Because F01 is planned first, it also establishes the repository layout, tooling and CI gates that
later plans reuse.

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend)

**Primary Dependencies**:
- Backend: Django 5.2 LTS, Django REST Framework 3.16, drf-spectacular, django-allauth (with
  MFA: TOTP and WebAuthn passkeys), Celery 5 and Redis 7 (recurring-entry generation), boto3
  (S3-compatible storage), cryptography (envelope encryption).
- Frontend: Next.js 16 (App Router), React 19, openapi-typescript and openapi-fetch, React Hook
  Form with Zod, decimal.js.

**Storage**: PostgreSQL 17 (`NUMERIC` money, triggers, row-level security); S3-compatible object
storage for attachments (MinIO in development); Redis as the Celery broker

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (state-machine
invariants), Testcontainers-Postgres, schemathesis (contract), import-linter (boundaries); Vitest
with Testing Library and Playwright (frontend)

**Target Platform**: Linux containers (Docker Compose) for the API, worker and database; a
mobile-friendly PWA in modern browsers

**Project Type**: Web application (Django API + Next.js frontend in one repository)

**Performance Goals**:
- Account balance with its supporting entries for any date in under 2 s on a 50,000-entry ledger
  (SC-006).
- A categorisation action in under 3 s per item, and a 100-item bulk action as one request (SC-005).
- Recording a simple expense through the UI in under 30 s (SC-004, usability).

**Constraints**:
- Exact decimal money only, with no floats in any layer.
- Posted entries are immutable at the database level.
- All multi-line operations are atomic.
- Idempotent creating POSTs.
- No PII in logs.
- 100% coverage gate.
- OWASP ASVS Level 2 baseline.

**Scale/Scope**: One household first (owner plus a few members), at about 300 transactions a month
across 8 or more accounts. The design is tested to 50,000 entries over two years, and is multi-tenant
ready.

No item in this section is left as NEEDS CLARIFICATION; the decisions are recorded in research.md
(R1–R17).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F01 complies | Result |
|---|---|---|
| I. Single source of truth | One journal is the only home of financial facts. Balances, trial balance and category totals are computed from lines (R14), not stored. Unknown expected amounts are null and shown as Unknown. Holder and responsibility come from F02 through `LedgerAccountParty`. | Pass |
| II. Facts accurate and provable | Double-entry with side + amount lines (R3). Balance per currency, immutability and locked periods are enforced by database triggers (R4). `Decimal`-only `Money` (R5). Every entry has a source and a status history (R13). Corrections are reversals. Transfers, card payments and loan principal use transfer templates. Principal and interest are separate lines. | Pass |
| III. Evidence-first ingestion | Attachments are stored unaltered, identified by SHA-256 before any use, and de-duplicated (R12). Statement ingestion itself is F03. | Pass (scope) |
| IV. Categorise everything | Versioned category tags with source, rule and confidence (R6). The Uncategorised review list is included in totals. A shared India starter tree is copied per tenant. Budgets and goals are F04/F08. | Pass |
| V. Works, easy to use | Plain-language forms with journal lines one click away. Clear problem-details messages. All-or-nothing posting. Usability targets SC-004/SC-005. End-to-end Playwright flows. | Pass |
| VI. Guidance never acts | F01 only records (FR-041). Expected entries are labelled and never posted automatically. | Pass |
| VII. Modular monolith | Five modules with domain/application/infrastructure/api layers. Cross-module use goes only through `application`. import-linter contracts run in CI. One posting template per event (data-model.md). | Pass |
| VIII. API-first | The OpenAPI contract is written before the UI. Money is serialised as decimal strings plus currency. Cursor pagination. Idempotency-Key on creating POSTs. RFC 9457 problem details. `/api/v1`. Generated TypeScript client. Schema diff in CI. | Pass |
| IX. Test-proven correctness | Test-first for ledger, money and matching. Hypothesis invariants (≥ 10,000 sequences). Real PostgreSQL via Testcontainers. Contract, isolation and boundary tests. Vitest and Playwright. 100% line and branch coverage (R17). | Pass |
| X. Security and privacy | Passkeys or TOTP via allauth. Re-auth for unlocking periods. Object-level checks through the `AccountVisibility` port. Hash-chained append-only audit (R8). Envelope-encrypted documents (R12). No secrets in the repo. Logs exclude PII. No external sharing in F01. Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` everywhere. Fail-closed tenant-scoped managers. RLS policies from the first migration (R7). Per-tenant settings, categories and keys. Shared starter tree is versioned reference data. No signup or billing. | Pass |
| Money & Ledger Rules | `NUMERIC(19,4)`, `ROUND_HALF_UP` at named boundaries, deferred balance trigger, no line with both sides, posted rows immutable, locked periods reject postings, float lint checks. | Pass |
| Technology stack | Uses only the mandated stack and the defaults. Version choices are within the constitution's floors (R1). | Pass |

**Gate result**: Pass. No violations, and the Complexity Tracking table is empty.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| Cross-household data access (IDOR, a missing tenant filter) | Fail-closed tenant managers, RLS on every table, object-level visibility checks in application services, isolation tests on every endpoint |
| A member reading another member's or the owner's accounts | `AccountVisibility` port. Lines on hidden accounts are redacted server-side as "another household account". Permission tests (SC-011) |
| Tampering with posted history or the audit log | Immutability and append-only triggers. The app DB role has no UPDATE or DELETE on those tables. Hash-chain verification command |
| Replay or double submission | Idempotency keys with a request fingerprint. Unique reversal index |
| CSRF and session theft | Same-site BFF, HttpOnly Secure cookies, CSRF tokens, MFA, re-auth for sensitive actions |
| Malicious uploads | Content sniffing, type allow-list, 25 MB limit, files never executed or rendered server-side, served with `Content-Disposition: attachment` |
| Key compromise of stored documents | Per-document data keys wrapped by a per-tenant key held outside the database |
| PII in logs | Structured logging with an allow-list of fields. Audit before/after values mask identifiers |

## Project Structure

### Documentation (this feature)

```text
specs/001-ledger-core/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R17
├── data-model.md        # Phase 1: tables, rules, state transitions, posting templates
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   └── openapi.yaml     # Phase 1: /api/v1 ledger contract
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/
├── pyproject.toml               # uv; ruff, mypy, pytest, coverage (100%), import-linter config
├── manage.py
├── config/                      # settings (env-driven), urls, celery, asgi/wsgi
└── pfm/
    ├── common/                  # money, decimal context, clock, tenancy context, idempotency, problem details
    ├── identity/                # tenant, membership, person, allauth/MFA wiring
    ├── audit/                   # hash-chained audit records, chain verification
    ├── documents/               # S3 storage, envelope encryption, de-duplication (grows into F09)
    └── ledger/
        ├── domain/              # Money rules, posting templates, entry validation, split allocator (no Django)
        ├── application/         # services, DTOs, ports (AccountVisibility, Clock), domain events
        ├── infrastructure/      # models, repositories, migrations with triggers and RLS, Celery tasks
        └── api/                 # DRF views, serializers, URL routes

backend/tests/
├── unit/                        # domain and application with fakes
├── property/                    # Hypothesis state machines
├── integration/                 # Testcontainers PostgreSQL: triggers, RLS, audit, storage
├── contract/                    # schemathesis against contracts/openapi.yaml
├── isolation/                   # cross-tenant and cross-member access
└── performance/                 # 50,000-entry ledger timings

frontend/
├── package.json                 # pnpm; vitest (100% thresholds), playwright, eslint (money rules)
├── src/
│   ├── app/                     # routes: record, entries/[id], accounts/[id], trial-balance, review, recurring, settings
│   ├── components/              # forms, entry view, journal-lines view, money display
│   └── lib/api/                 # generated OpenAPI client (excluded from coverage)
└── tests/
    ├── unit/
    └── e2e/

tests/fixtures/anonymised/       # shared anonymised fixtures (the only place .gitignore allows them)
docker-compose.yml               # postgres, redis, minio, api, worker, web
.importlinter                    # module boundary contracts
```

**Structure Decision**: Web application layout with `backend/` and `frontend/` in one repository, as
fixed in R2. Anonymised fixtures stay at the repository root under `tests/fixtures/anonymised/`,
because that is the only path the existing `.gitignore` allows and the path the constitution names.

## Post-Design Constitution Re-check

The Phase 1 artifacts were checked again against Principles I–XI:

- **data-model.md** keeps every mutable attribute out of posted rows. Every tenant table carries
  `tenant_id`. Money columns are `NUMERIC`. Expected entries are stored outside the journal.
- **contracts/openapi.yaml** uses decimal-string money, cursor pagination, Idempotency-Key on every
  creating POST, problem details, and no delete for posted entries, accounts or categories.
- **quickstart.md** covers the scenarios that test the non-negotiable rules: immutability, balance,
  isolation, the audit chain and the coverage gate.

Result: **Pass**, with no new deviations.

## Complexity Tracking

No violations to justify.
