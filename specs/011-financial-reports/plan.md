# Implementation Plan: Financial Reports

**Branch**: `011-financial-reports` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/011-financial-reports/spec.md`

## Summary

F11 (catalogue F17) turns the ledger into formal personal statements: an income and expense statement,
a balance sheet with a net-worth movement, a cash flow statement and a trial balance, plus supporting
schedules, for any month, quarter, financial year or custom period, with comparisons, drill-down,
Excel and PDF export, saved reports, a read-only chartered-accountant guest login and expiring
password-protected share links.

The approach (see [research.md](research.md)):

- A new `pfm.reporting` module that reads facts only through other modules' public interfaces and stores
  none of its own. Each statement is a pure function of its parameters and a facts snapshot, built by
  plain-Python builders (R1, R3–R6).
- No double counting by construction: transfers, card bill payments, principal and asset purchases post to
  balance-sheet accounts, so they cannot reach the income statement (R3).
- Every reconciliation is a real check, never a plug: the net-worth movement parts are derived
  independently and compared with closing net worth; the cash flow is built per journal leg and compared
  with the independently computed change in cash; a failure is shown on the report (R4, R5).
- Reproducibility: ledger immutability, optional period locking, "as of" category tags and prices, and a
  SHA-256 content hash stored with every saved report; regeneration compares hashes and explains
  differences by entry (R7).
- Exports (Excel via openpyxl, PDF via WeasyPrint) require re-authentication, are audited and stored in
  the vault as fixed copies; guests and share links only ever serve those stored copies (R8–R11).
- The dashboard (F07) calls the same position functions, so the same figure is identical in both (R12).
- Correctness is proven by worked test households with hand-computed expected statements (R14).
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01 and F02.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, django-allauth (re-auth, MFA), Celery 5 and Redis 7
  (pack generation and rendering), `argon2-cffi` (share-link passwords). New: `openpyxl` (Excel),
  `weasyprint` (PDF; needs Pango in the image) with a bundled Noto Sans font (R8).
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js, and the Truestead design system.

**Storage**: PostgreSQL 17, `NUMERIC` only where an amount is stored (none outside the frozen result
JSON, which holds decimal strings), row-level security on every tenant table. Exported files live in the
S3-compatible vault through `documents.application`.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (statement
invariants), Testcontainers-Postgres, schemathesis, import-linter; Vitest with Testing Library and
Playwright with axe (frontend). Worked test households as acceptance fixtures.

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals**: income statement or balance sheet for a year < 1 s; full annual pack over 5 years
generated < 10 s and exported < 30 s total (SC-005); monthly layout from one grouped query.

**Constraints**:
- Exact decimal money everywhere; the Excel writer receives `Decimal` values and the file is read back in
  tests (no float arithmetic in our code).
- Reporting stores no facts, only frozen outputs and access metadata.
- Share-link tokens and passwords are never stored in recoverable form.
- Re-authentication for exports and sharing must be within 5 minutes (`REPORTS_REAUTH_WINDOW_SECONDS`, default 300).
- No partial export files; no full account numbers in any export.
- 100% coverage gate; OWASP ASVS Level 2.

**Scale/Scope**: One household, 8–30 accounts, ~300 transactions a month, 5 years of history, a handful of
members and guests, tens of saved reports a year.

**Dependencies on other features** (the spec's feature numbers differ from the spec directories; the
directory numbers are used here):

| Spec says | Directory | Needed for | Status |
|---|---|---|---|
| F01 Ledger | 001 | statements, periods, category tags, drill-down | implementing |
| F02 Accounts | 002 | account classes, shares, balances | planned |
| F04 Categorisation | 005 | category tree flags (interest, fees) | spec only |
| F05 Loans | 007 | loan schedule | spec only |
| F06 Investments | 009 | valuations, realised gains | spec only |
| F19 Credit cards | 006 | card schedule | spec only |
| F07 Dashboard | 010 | shares position functions (R12) | spec only |
| F09 Vault | 003 | stored exports | planned |

Statements and the trial balance need only 001–003 and can ship first; schedules and the realised-gain
and market-value lines are added as 005–009 land (each behind a port with an "not available yet" note on the
report, never zero). `/speckit-tasks` should order tasks accordingly.

**Requirements this feature places on other features** (to be carried into their plans): F06 stores `published_at` with every price (FR-013, Q6); F14's tax summary pack becomes a grantable pack kind when it exists (FR-016a, Q3); F07 calls `reporting.application.positions` (FR-019, Q2); F02 exposes `classify()` and `responsibility_shares_as_of()`; F01 exposes `category_totals_as_of`, `flows_by_leg`, `equity_postings` and `lines_for_drill_down`.

The former open questions (Q1–Q10) were resolved by the owner on 2 Dec 2026 (accept the plan defaults); see
"Decisions on the former open questions" below. None is left as NEEDS CLARIFICATION; each decision in
research.md names the question it implements.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F11 complies | Result |
|---|---|---|
| I. Single source of truth | Reports are views over ledger facts; nothing is maintained separately. Saved reports are frozen outputs with a hash, labelled as copies. Unknown values listed in notes and mark the report incomplete, never zero. Both economic-responsibility (default) and legal views, each stamped, with items held in others' names marked (R4). | Pass |
| II. Facts accurate and provable | Four internal reconciliation checks run on every report and show failures visibly (R4–R6). Statements use only posted entries; exclusion of transfers, principal and card payments is by construction. Provenance: every line has a drill-down to entries or valuations (FR-010). Status of values shown. Worked households give independent proof (R14). | Pass |
| III. Evidence-first | Not an ingestion feature. Reports show the data state (final or provisional) and coverage gaps from F02 as warnings. | Pass (scope) |
| IV. Categorise everything | Uncategorised is its own line plus a warning that links to the review queue. Budgets and projections do not appear in statements. | Pass |
| V. Works, easy to use | Annual pack in one action, under 1 minute of owner time (SC-005). Plain-language names with accounting terms on drill-down. Exports are atomic: no partial files, failures reported (R8). | Pass |
| VI. Guidance never acts | Reports are facts; no projections. Any estimate (for example tax summaries from F14 listed to guests) keeps its own labels. | Pass |
| VII. Modular monolith | New `pfm.reporting` module in four layers, using only the public interfaces of `ledger`, `accounts`, `documents`, `identity`, `audit` (and later loans, cards, investments) enforced by import-linter. Builders are pure Python; views, tasks and renderers are thin adapters. One rule per concern (classification owned by the module that knows the account, R2). | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) written before UI. Money as decimal strings with currency, ISO dates, cursor pagination, Idempotency-Key on every creating POST, problem details. The two F01 `/reports/...` endpoints remain and are not changed. | Pass |
| IX. Test-proven correctness | Test-first builders; Hypothesis properties (R16); PostgreSQL integration; schemathesis; isolation matrix including guests and share links; worked-household acceptance; Excel read-back and PDF stamp checks; 100% coverage. | Pass |
| X. Security and privacy | Re-auth for exports; audit for exports, guest and link access; account numbers masked; guests limited to stored copies with strong authentication, object-level checks, expiry on every request; share links with hashed 256-bit tokens, Argon2 passwords, rate limits, uniform errors, no data in the URL; all rendering local (no external service) (R8–R11). Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every new table; tenant-scoped managers; public share endpoints resolve the tenant from the token, then run under that tenant's context; isolation tests per endpoint. | Pass |
| XII. UI and brand consistency | Screens composed from the design-system inventory; four new components (`StatementTable`, `CheckBadge`, `ReportStamp`, `PeriodPicker`) each with a written reason and all states (R15). Tokens only, WCAG 2.2 AA, icon plus label for check status. | Pass |
| Money & Ledger Rules | Decimal only; rounding only at documented boundaries (share allocation using the F01 largest-remainder allocator, INR conversion); Excel receives `Decimal`; no float lint violations. | Pass |
| Personal vs company | Receivables from the company are shown; no company books (spec edge case). | Pass |
| Technology stack | Mandated stack; `openpyxl`, `weasyprint`, `argon2-cffi` are small added libraries (documented in research R8). | Pass |

**Gate result**: Pass. No violations; Complexity Tracking is empty.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| Guest sees more than granted, or after expiry | Guests have a dedicated role and reach only `/guest/...` endpoints serving stored copies; one permission class rejects the role elsewhere; grant, expiry and revocation checked on every request; sessions ended on revoke; isolation matrix tests every route (SC-007a) |
| Share link guessed or enumerated | 256-bit random token stored as a hash; identical 404-style response for unknown, expired and revoked; per-token and per-IP rate limits and lock after 10 failures |
| Password brute force on a link | Argon2 hash, minimum 12 characters, back-off and lock, every attempt audited |
| Link leaks financial data in the URL or logs | Token only in the path, no query data; structured-log allow-list excludes the token (logged as the first 6 hash characters); `Referrer-Policy: no-referrer` |
| Link used beyond its limits | Atomic `UPDATE ... WHERE downloads < max AND expires_at > now() AND revoked_at IS NULL`; single-use 5-minute download tickets |
| Export without owner consent | Re-authentication required; audited; idempotent; members export only within their own scope |
| Account numbers in files | Export layer receives only `last4` masked values |
| Partial or corrupted export | Atomic pipeline; temp object deleted on failure; content hash stored and verified before serving |
| Cross-household access to reports, files or links | RLS, tenant-scoped managers, tenant resolved from token for public routes, isolation tests (SC-008) |
| Stored report tampered | Content hash plus audit; locked-period regeneration mismatch raises an integrity alert |
| Malicious content in PDF/XLSX (formula injection) | Text cells starting with `= + - @` are prefixed on export; PDF HTML is generated from escaped templates |

## Project Structure

### Documentation (this feature)

```text
specs/011-financial-reports/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R17
├── data-model.md        # Phase 1: tables, report result schema, rules, state transitions
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   └── openapi.yaml     # Phase 1: /api/v1 reports, exports, guests, share links
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── ledger/application/          # F01; small additions: category_totals_as_of, flows_by_leg, equity_postings
├── accounts/application/        # F02; adds classify(), responsibility_shares_as_of()
├── identity/                    # + role `guest`, expiry and invitation (research R10)
├── documents/application/       # + kind `generated_report`
└── reporting/                   # NEW module
    ├── domain/                  # pure Python: periods, ReportClass, builders (income, balance sheet,
    │                            #   cash flow, trial balance, schedules), checks, diff, money formatting
    ├── application/             # generate, save, regenerate, export, positions (shared with F07),
    │                            #   guests, share links
    ├── infrastructure/          # models, migrations (RLS), Celery tasks, openpyxl and WeasyPrint
    │   │                        #   renderers, templates, fonts, vault adapter
    │   └── templates/pdf/
    └── api/                     # DRF views, serializers, routes, public share endpoints, guest endpoints

backend/tests/
├── unit/reporting/              # builders with fakes
├── property/reporting/          # invariants (research R16)
├── integration/reporting/       # PostgreSQL: RLS, counters, export atomicity
├── contract/                    # schemathesis against contracts/openapi.yaml
├── isolation/                   # members, guests, links, expired and revoked
└── acceptance/reporting/        # worked households, SC-004, SC-005, SC-006

frontend/src/
├── app/reports/                 # builder, view, saved, [id]/diff, exports
├── app/settings/sharing/        # guests and share links (owner)
├── app/s/[token]/               # public share-link page (minimal, no app chrome)
├── app/guest/                   # guest home and packs
└── components/reports/          # StatementTable, CheckBadge, ReportStamp, PeriodPicker

tests/fixtures/anonymised/f11/   # worked households A, B, C with hand-computed expected statements
```

**Structure Decision**: The F01 web-application layout with one new backend module, `reporting`, as the
constitution's module list names it. Account classification stays with the modules that own accounts
(R2); reporting depends on them, never the reverse, except that F07 depends on `reporting.application.
positions`.

## Decisions on the former open questions

**Owner decision 2 Dec 2026: accept the plan default for every question, Q1–Q10.** Each row below is Resolved; the decision column is what is built.

| # | Question | Decision | Impact | Status |
|---|---|---|---|---|
| Q1 | F01 makes period locking optional and off by default, but FR-012 and SC-002 depend on "final = all dates in locked periods". Should reports be "final" only when locking is on and the months are locked, or should there be another rule, for example "all accounts reconciled for the months" (F02)? | Final only when locked; with locking off every report is provisional and the difference view is the safeguard | Data-state rule in R7; SC-002 can only be tested with locking on | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q2 | Who owns the net worth and net savings calculation that F07 and F11 must share (FR-019)? | `reporting.application.positions` owns it and F07 calls it (R12) | Moves the function to a shared module; F07's plan must agree | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q3 | Guests: may only the owner invite and grant? Is the F14 tax summary pack (not yet specified in detail) listed to guests now, or added when F14 exists? How are guests invited (email link plus MFA enrolment)? | Owner only; the grant lists any stored pack, tax packs added when F14 ships; invitation by emailed single-use link | `identity` extension size; wording of guest screens | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q4 | In the responsibility view, how are income and expense lines split between members? By the share of the account that carries the entry, or by an explicit per-entry share? | Account share version in force on the entry date | A per-entry share would need a ledger change and a new F01 field | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q5 | Foreign-currency items: convert balance sheet items at the report-date rate and income and expenses at the transaction-date rate, and show revaluation in "other movements"? Which F02 rate source is authoritative for a date with no published rate? | F01/F02 INR amounts per line and ECB rates; most recent earlier rate; the report notes the rate dates | Presentation and the "other movements" content | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q6 | Market value for items without a price feed (gold at a local rate, unlisted shares, deposits): value at last known price, accrued value or cost, and how stale before "unknown"? F06 must also store the publication time separately from the price date (FR-013). | Last known price with its date shown; stale (older than 7 days for listed instruments, 35 for NAV, owner-set for manual) goes to the notes and marks the report incomplete; F06 must record `published_at` | F06 data model; "incomplete" frequency | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q7 | EPF, NPS and employer contributions: the F07 clarification counts them as income and savings and shows EPS separately. Should the income statement show the employer contribution as income (decided, with an offsetting asset increase) and EPS as a separate non-balance line? | Same as F07 | Income statement lines; net savings figure must equal F07's | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q8 | If a category is renamed, merged or moved, should a locked-period report show the category as it was (decided, from the cut-off tree) or as it is now? | As of the cut-off, using the F01 category versions | May need category tree versioning in F01 | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q9 | If the owner deletes a vault document that is an export, what happens to guest grants and share links pointing at it (decision: link and grant entries show "file removed", access refused, audited)? Is there an export retention period? | As decided; no automatic expiry of exports | Retention policy and the data-control feature | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q10 | Cash flow: the spec lists three sections; the design also needs a visible fourth line for opening balances and equity adjustments, and card purchases appear in both day-to-day and borrowing lines (netting to zero cash). Accepted. | Yes, with notes explaining each | Statement layout and test expectations | Resolved. Owner decision 2 Dec 2026: accept plan default. |

Amendments to other features that these decisions imply (carried as tasks in tasks.md, applied when those features are planned or implemented):

- F01: version category tree changes (rename, merge, move) append-only and expose `category_tree_as_of(cutoff)` (Q8).
- F06: record `published_at` with every price, separate from the price date (Q6).
- F07: use `reporting.application.positions` for net worth and net savings (Q2) and count EPF/NPS contributions as in Q7.
- F14: its tax summary pack becomes a grantable pack kind when it exists (Q3).
- F02: foreign-currency rates keep the date used so reports can note them (Q5).

Also noted, not blocking: the spec says "Depends on F19 Credit cards" etc. using catalogue numbers; this plan
uses directory numbers. Scheduled monthly packs are out of scope per the spec's assumptions.

## Post-Design Constitution Re-check

The Phase 1 artifacts were checked again against Principles I–XII:

- **data-model.md**: the only tenant data are generated reports (frozen output and hash), exports, guest
  grants and events, share links and events; no table stores a balance or a fact owned elsewhere. Every
  table has `tenant_id`, RLS, and append-only event tables. Share tokens and passwords are stored only as
  hashes. Money inside the result JSON is decimal strings.
- **contracts/openapi.yaml**: decimal-string money with currency; Idempotency-Key on creating POSTs; cursor
  pagination; problem details; exports require re-auth; public share endpoints leak nothing on unknown,
  expired or revoked tokens; guest endpoints return only stored packs; no endpoint accepts or returns a
  full account number.
- **quickstart.md**: covers reconciliation checks, reproducibility, export and re-auth, guests and links,
  isolation, worked households, performance and the coverage gate.

Result: **Pass**, with no new deviations.

## Complexity Tracking

No violations to justify.
