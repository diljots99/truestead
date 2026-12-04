# Implementation Plan: Accounts & Reconciliation (Account Management)

**Branch**: `002-account-management` (spec directory; no git branch created) | **Date**: 2026-12-01 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-account-management/spec.md`

## Summary

F02 turns F01's bare ledger accounts into the real-world accounts the owner holds: savings, current,
salary, cash and prepaid wallets, credit cards, fixed and recurring deposits, in INR or any other
currency. It records who legally holds each account and who bears it, proves each balance against
the bank's statement, shows which statement months are missing, and links transfers between the
owner's own accounts so they never count as income or spending.

The approach (see [research.md](research.md)):

- A new `pfm.accounts` module (domain, application, infrastructure, api) that uses F01 only through
  `pfm.ledger.application`. Every financial account is backed by exactly one ledger account. Balances
  are always computed from posted ledger lines; F02 stores no balances.
- Effective-dated, append-only holding-share versions drive both "my" views (responsibility by
  default, legal on request) and F01's per-member visibility links.
- Full account numbers are AES-256-GCM encrypted per tenant, shown as the last 4 digits, matched
  through a keyed blind index, and revealed only after re-authentication, with every reveal audited.
- Reconciliation works on journal lines. A PostgreSQL exclusion constraint stops overlapping
  statements. A synchronous `EntriesPosted` domain event from the ledger flags reconciled statements
  as broken in the same transaction as the posting that breaks them.
- The coverage map and the missing-months list are computed on read from statement date ranges.
- Transfer matching is a pure domain service. It auto-links only sole, equal-amount, same-reference
  pairs; everything else becomes a proposal with its reasons.
- Exchange rates are ECB euro reference rates, stored as shared reference data and fetched as a
  complete daily file, so the fetch reveals nothing about any household.
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, django-allauth (re-auth), Celery 5 and Redis 7
  (matching, rate fetch, nightly checks), `cryptography` (AES-256-GCM, HMAC-SHA256). The rate fetch
  uses the standard library (`urllib`, `xml.etree` via `defusedxml`). `defusedxml` is the only new
  dependency (research R5).
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js, and the Truestead design system.

**Storage**: PostgreSQL 17 with the `btree_gist` extension (statement overlap exclusion constraint),
`NUMERIC` money, row-level security on every tenant table. Shared reference tables (institutions,
exchange rates) are not tenant-owned and are read-only to the application role.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (matching, share
and coverage properties), Testcontainers-Postgres, schemathesis, import-linter; Vitest with Testing
Library and Playwright with axe (frontend).

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals**:
- Account list with balances, owner shares and INR values for 8–30 accounts in under 1 s.
- Coverage map for all accounts over 5 years in under 1 s.
- Transfer suggestions for a 300-transaction month in under 2 s; auto-matching of a new entry runs
  in the background within 10 s of posting.
- Reconciling 8 statements for a representative month in under 15 minutes of owner time (SC-001).

**Constraints**:
- Exact decimal money and rates; no floats.
- No stored balances.
- Posted ledger entries are never edited (reclassification, reversal and linking only).
- Full account numbers never leave the API except through the audited reveal endpoint.
- The rate fetch sends no household data.
- 100% coverage gate.
- OWASP ASVS Level 2.

**Scale/Scope**: One household, 8–30 financial accounts, about 300 transactions a month, 5 years of
statements (about 1,800 statements, about 18,000 cleared marks a year).

**Dependency on F01 completion**: F01 is part-implemented (setup, foundation and US1 are done). F02
implementation needs these F01 user stories done first: US2 (reclassification, EntryLink), US3
(transfer templates and counterpart links), US5 (opening balances), US6 (recurring items), US7
(adjustments and currency exchange), US8 (documents) and US9 (periods). `/speckit-tasks` must order
F02 tasks after them. The F01 extensions F02 needs are listed in research R2.

No item in this section is left as NEEDS CLARIFICATION; decisions are recorded in research.md
(R1–R18).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F02 complies | Result |
|---|---|---|
| I. Single source of truth | Every account type in scope is representable, including closed, dormant and replaced accounts with successor links (R11). Balances are computed from ledger lines; coverage and suggestions are computed on read (R7). Unknown opening balances and missing exchange rates are Unknown, never zero (R5, R12). Legal holders and economic responsibility are recorded separately, effective-dated; "my" figures default to responsibility, a legal view exists, and both mark items held in someone else's name (R3). | Pass |
| II. Facts accurate and provable | All postings go through F01 posting templates (opening balance, transfer, interest with TDS, fee, adjustment, exchange). Linking corrects categorisation by reclassification, never edits (R8). Reconciliation requires closing balance = ledger balance on the end date, and breaks are flagged in the posting transaction (R6). Statements link to their source document. Cleared lines gain a `Verified` status. Realised exchange gains and losses are separate from income and spending (R5). | Pass |
| III. Evidence-first ingestion | Statements may attach their original document (F01 documents module). Overlapping statement periods are refused (R6). Cash counts cover the case with no document. Automatic statement import is F03, which feeds the same reconciliation. | Pass (scope) |
| IV. Categorise everything | Fee, penalty, interest and cash-adjustment postings carry categories from new starter-tree nodes (R9, R10). Transfers are excluded from income and expense through reclassification. Deposit maturity values are labelled projections with their assumptions. | Pass |
| V. Works, easy to use | Plain-language account setup with holders in under 2 minutes (SC-008). Bulk clear and bulk confirm. The reconciliation screen shows the difference and likely causes. Breaks, gaps and overlaps are always visible. Multi-step operations (link with fee, close with final transfer, renew deposit) are atomic. | Pass |
| VI. Guidance never acts | Proposals wait for the owner. The only automatic action is the narrow auto-link rule the owner clarified, and it is marked, listed for review and undoable. Projections are labelled. No money movement. | Pass |
| VII. Modular monolith | New `pfm.accounts` module with four layers. It uses `ledger.application`, `identity.application`, `audit.application` and `documents.application` only. The ledger never imports accounts; it publishes `EntriesPosted` through a small synchronous event dispatcher in `pfm.common` (R2). The share allocator moves to `pfm.common.allocation`, so the accounts domain never imports the ledger's domain (R3). import-linter contracts are extended to forbid any import of another module's domain, infrastructure or api layer. Each accounting event has one posting template in `ledger.domain`. | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) is written before the UI. It reuses F01's Money, Problem, cursor and Idempotency-Key definitions. Creating POSTs take an Idempotency-Key. The frontend uses the generated client. | Pass |
| IX. Test-proven correctness | Test-first for matching, shares, reconciliation, coverage and FX. Hypothesis properties: no ambiguous pair is ever auto-linked; owner shares sum to the balance to the paisa; any back-dated posting flags every affected reconciled statement; coverage has no false gaps. Integration tests on real PostgreSQL (exclusion constraint, RLS, triggers). Contract, isolation and boundary tests. 100% line and branch coverage (R17). | Pass |
| X. Security and privacy | Field-level AES-256-GCM encryption for account numbers with a per-tenant key held outside the database; a keyed blind index for matching; reveal only after re-auth, audited and rate-limited (R4). No passwords, PINs, CVVs or OTPs accepted: request schemas reject unknown fields, and there are no such fields. Masked identifiers in audit and logs. The rate fetch sends no household data. Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every new tenant table. Per-tenant settings (matching window, fee tolerance). Institutions and exchange rates are shared, versioned, read-only reference data (R5, R14). | Pass |
| XII. UI and brand consistency | Screens are composed from the design-system inventory (Table, Card, Badge, Dialog, Drawer, Combobox, Tabs, Alert, Empty State, Money, FactStatusBadge). Three new components, each with a written reason and every state in R16: `CoverageMap` (icon plus label per month, never colour alone, as the design-system plan asks), `ShareEditor` (running 100% check) and `MaskedNumber` (secret value with a re-auth reveal). `ReconcilePanel`, `DepositTerms`, `InrValue` and `AccountCard` are feature compositions of inventory components only (R16). Playwright runs axe in light and dark mode. | Pass |
| Money & Ledger Rules | `NUMERIC(19,4)` amounts, `NUMERIC(9,6)` share percentages, `NUMERIC(20,10)` rates; rounding at named boundaries (share allocation, INR conversion, projection display) using `ROUND_HALF_UP` and the F01 largest-remainder allocator (R3, R5, R9). | Pass |
| Technology stack | Mandated stack only. `btree_gist` is a standard PostgreSQL contrib extension. `defusedxml` is a small, safe XML parser for the rate file. | Pass |

**Gate result**: Pass. No violations; Complexity Tracking is empty.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| Account numbers exposed in responses, logs, exports or notifications | Only `last4` is ever serialised. The ciphertext lives in a separate column that no serializer reads. Audit masks identifiers. The structured-log allow-list excludes them. Notifications in later features use `last4` only. A test scans every response schema for the field (SC-007) |
| Brute-forcing a blind index (account numbers have little entropy) | HMAC-SHA256 with a per-tenant secret held outside the database, so a database dump alone cannot be searched |
| Abuse of the reveal endpoint | Recent re-authentication required (allauth); owner or a legal holder only; 5 reveals per hour per user; every reveal audited; response `Cache-Control: no-store` |
| A member seeing accounts they neither hold nor bear | Party links rebuilt from the current share version; the F01 `AccountVisibility` port redacts everything else; isolation and permission tests |
| Cross-household access | Fail-closed tenant managers, RLS on every new table, isolation tests on every endpoint (SC-009) |
| A wrong pair auto-linked as a transfer | The auto-link rule requires a sole candidate on both sides, equal amount and currency, and the same normalised reference. Auto-links are marked, listed for review and undoable. A Hypothesis property proves ambiguity never auto-links (SC-002) |
| Silent loss of a reconciliation | Breaks are flagged in the posting transaction; a nightly job re-verifies every reconciled statement and flags any drift |
| Poisoned or wrong exchange rates | TLS fetch from the ECB host only; `defusedxml` parsing; schema and range checks (a move of more than 10% in a day is quarantined for owner review); rates are stored with their source and date and are never edited, only superseded |
| Credential capture by mistake | No password, PIN, CVV or OTP fields exist; serializers reject unknown fields; a contract test asserts no such field names appear in the schema |

## Project Structure

### Documentation (this feature)

```text
specs/002-account-management/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R18
├── data-model.md        # Phase 1: tables, rules, state transitions, posting templates
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   └── openapi.yaml     # Phase 1: /api/v1 accounts contract (reuses F01 components)
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── common/
│   ├── events.py                    # NEW: synchronous in-transaction domain-event dispatcher
│   └── allocation.py                # MOVED from ledger.domain: largest-remainder allocator (shared kernel)
├── identity/
│   ├── application/people.py        # NEW: people list/create/update (FR-010)
│   └── api/people.py                # NEW: /people
├── ledger/                          # F01; extended (research R2)
│   ├── domain/templates.py          # + interest_credit (with TDS), fee, deposit templates
│   ├── domain/system_accounts.py    # + SYS-TDS, SYS-FX-RESULT
│   ├── application/accounts_port.py # NEW: create backing account, set parties, batch balances, lines in range
│   ├── application/events.py        # NEW: EntriesPosted event published on post/reverse
│   └── infrastructure/reference/category_template_v2.json  # + deposit, fee, cash-adjustment nodes
└── accounts/                        # NEW module
    ├── domain/                      # pure Python: shares, matching, coverage, reconciliation rules, FX, deposit projections
    ├── application/                 # register, holders, reconcile, cash count, transfers, deposits, lifecycle, coverage, rates
    ├── infrastructure/              # models, repositories, migrations (RLS, exclusion constraint), crypto, Celery tasks, ECB client
    │   └── reference/institutions_v1.json
    └── api/                         # DRF views, serializers, URL routes

backend/tests/
├── unit/accounts/                   # domain services with fakes
├── property/accounts/               # matching, shares, coverage, break detection
├── integration/accounts/            # PostgreSQL: constraints, RLS, events, encryption, ECB parser
├── contract/                        # schemathesis against contracts/openapi.yaml
├── isolation/                       # cross-tenant and cross-member access for every new endpoint
└── acceptance/accounts/             # representative-month fixture: SC-001, SC-002, SC-003, SC-004

frontend/src/
├── app/accounts/                    # list, new, [id], [id]/reconcile/[statementId], [id]/cash-count
├── app/coverage/page.tsx            # all missing or unreconciled account-months
├── app/transfers/page.tsx           # proposals, auto-links for review, manual link
├── app/people/page.tsx
└── components/accounts/             # CoverageMap, ShareEditor, AccountCard, ReconcilePanel, MaskedNumber

tests/fixtures/anonymised/f02/       # representative month: 8 accounts, ~300 entries, statements, references
```

**Structure Decision**: The F01 web-application layout, with one new backend module `accounts`, as
the constitution's module list and `docs/architecture.md` name it. People stay in `identity`, where
F01 placed `Person`. Ledger-side additions are public application functions and templates in the
ledger, so the dependency points one way: accounts → ledger.

## Post-Design Constitution Re-check

The Phase 1 artifacts were checked again against Principles I–XII:

- **data-model.md**: no balance columns; every tenant table has `tenant_id` and RLS; holding shares,
  statement events, lifecycle events and transfer-match events are append-only; account numbers are
  ciphertext plus `last4` plus blind index; reference tables are separate from tenant data; every
  money and rate column is `NUMERIC`.
- **contracts/openapi.yaml**: decimal-string money with currency; Idempotency-Key on every creating
  POST; cursor pagination; problem details; no endpoint returns a full account number except
  `POST /financial-accounts/{id}/reveal-number`, which requires re-auth; no field accepts a password,
  PIN, CVV or OTP; no delete for accounts, statements or links (close, supersede and unlink instead).
- **quickstart.md**: covers the non-negotiable scenarios: reconciliation equality and breaks, no
  double counting after linking, unknowns shown as unknown, the reveal audit, isolation, and the
  coverage gate.

Result: **Pass**, with no new deviations.

## Complexity Tracking

No violations to justify.

## Update from F03 (statement ingestion, 2 Dec 2026)

F03 uses two F02 behaviours recorded here: a statement created from a document for a **trimmed
period** (the part of the statement not already covered, so F02's no-overlap rule holds) and
`Statement.source = import`. F02 gained `accounts.application.ingestion_support` (account lookup by
blind index or institution plus last four, statement creation, bulk cleared marks, retiring the
statement of an undone import, creating a bank account from what a statement said). See
`specs/004-statement-ingestion/plan.md`.


## Interfaces the cash flow forecast reads (F11, T131)

- `application.last_cash_count(account)`, `last_reconciled_through(account)`, `deposit_maturities(as_of, end)` and `exchange_rate(from, to, day)`.

Recorded from `specs/012-cash-flow-forecast/research.md` R1. F11 reads these through `pfm.forecast.application.ports` and uses a null adapter until they exist; see `docs/pending-work.md` under "012 Cash flow forecast".
