<!--
Sync Impact Report (1.8.1)
- Version change: 1.8.0 → 1.8.1 (PATCH: an example in Principle I reworded; no rule changes).
- Templates requiring updates: none

Sync Impact Report (1.8.0)
- Version change: 1.7.0 → 1.8.0 (MINOR: Development Workflow adds a live-pull-request and
  small-commits rule). Source: owner instruction (2026-12-04), after parallel feature builds
  produced large, late commits and merge conflicts.
- Sections changed: Development Workflow & Quality Gates
- Templates requiring updates: none

Sync Impact Report (1.7.0)
- Version change: 1.6.0 → 1.7.0 (MINOR: Development Workflow adds a bounded-run-time rule for
  tests, builds and other commands). Source: owner instruction during F01 performance testing
  (2026-12-01).
- Sections changed: Development Workflow & Quality Gates
- Templates requiring updates: none

Sync Impact Report (1.6.0)
- Version change: 1.5.0 → 1.6.0 (MINOR: adds Principle XII UI & Brand Consistency; adds an
  accessibility and design-token CI gate). Source: design-system work, docs/brand/ (2026-12-01).
- Principles added: XII UI & Brand Consistency
- Sections changed: Development Workflow & Quality Gates (new CI gate)
- Templates requiring updates: none (plans read this file at runtime; each plan's Constitution
  Check must now cover Principles I–XII)
- Follow-up: specs with UI reference the design system (list in specs/022-design-system/plan.md)

Sync Impact Report (1.5.0)
- Version change: 1.4.0 → 1.5.0 (MINOR: new constraint separating personal and company finance;
  GST module deferred). Source: clarification Q-02 / R-066, R-067 (2026-11-28).

Sync Impact Report (1.4.0)
- Version change: 1.3.0 → 1.4.0 (MINOR: Principle V time targets made binding; Principle IX
  coverage gate redefined to 100% line + branch, non-negotiable). Source: clarification Q-01 /
  R-064, R-065 (2026-11-28).

Sync Impact Report (1.3.0)
- Version change: 1.2.0 → 1.3.0 (MINOR: Principle X adds notification-channel privacy rules).
  Source: clarification Q-05 / R-063 (2026-11-28).

Sync Impact Report (1.2.0)
- Version change: 1.1.0 → 1.2.0 (MINOR: Scope of Records adds full property management and
  universal obligation tracking). Source: clarification Q-03 / R-061, R-062 (2026-11-28).

Sync Impact Report (1.1.0)
- Version change: 1.0.0 → 1.1.0 (MINOR: Principle I expanded with tracking independent of legal
  ownership and separate economic responsibility; Scope of Records updated). Source: clarification
  Q-04 / R-060 (2026-11-28).

Sync Impact Report (1.0.0)
- Version change: 0.4.0 (DRAFT) → 1.0.0 (RATIFIED 2026-11-28). MAJOR: first ratified version;
  engineering principles established by the owner (R-046..R-059).
- Principles kept (unchanged in intent): I Single Source of Financial Truth; II Facts Are Accurate
  and Provable (now also holds the money-arithmetic rules); III Evidence-First Ingestion;
  IV Categorise Everything, Plan with Budgets and Goals; V It Must Work, and Be Easy to Work With;
  VI Explainable Guidance, Never Action
- Principles added: VII Modular Monolith, Clean Architecture; VIII API-First; IX Test-Proven
  Correctness; X Security & Privacy by Default; XI Multi-Tenancy Ready
- Sections added: Technology Stack (binding); Money & Ledger Rules
- Superseded decisions: the Phase B plan's "React + Vite" frontend is replaced by Next.js +
  TypeScript (owner decision R-048). Celery + Redis and object storage are retained from the plan
  as defaults (not owner-mandated; changeable by amendment).
- Templates requiring updates: none (the plan, spec and tasks templates read this file at runtime;
  each plan's Constitution Check must cover Principles I–XI)
- Deferred TODOs (do not block ratification): confirm the targets marked "(proposed)"; GST scope
  (F21); property scope (F22); joint/family accounts; notification channels; mailboxes beyond Gmail
-->

# Personal Finance Management System Constitution

## Core Principles

### I. Single Source of Financial Truth

The platform is the central control point for every financial decision the owner makes. It MUST
hold a complete, authoritative record of every financial account of every type listed in
**Scope of Records**, so that no decision depends on a figure kept somewhere else.

- Every account MUST be representable, including closed, dormant and refinanced ones, so the
  history stays complete.
- A fact MUST have exactly one home in the system. Every report, dashboard and export is a view
  computed from those stored facts, never a separately maintained copy.
- Unknown values MUST be stored as unknown, not as zero, and MUST be visible as gaps
  (for example, missing statement months on an account's coverage map).
- **Tracking is not limited by legal ownership.** A user MAY track any account, asset, loan or
  policy, whoever its legal holder is. Every item MUST record, separately:
  - **legal holder(s):** the people named on the account, each with their legal share;
  - **economic responsibility:** who actually bears the cost or benefit, and in what share. This
    defaults to the legal share and can be overridden, for example a gold loan in a relative's
    name that the user is responsible for repaying.

  Net worth and every other "mine" figure MUST be computed on **economic responsibility** by
  default. A legal-ownership view MUST also be available. Both views MUST show which items are
  held in someone else's name.
- The platform MUST answer five questions at any time, each traceable to the records behind it.
  The first four are facts; the fifth is a labelled projection under Principle VI.
  1. **What do I own?**
  2. **What do I owe?**
  3. **How much money is available?**
  4. **How much am I saving?**
  5. **What is my financial position six months from now?**

### II. Facts Are Accurate and Provable (NON-NEGOTIABLE)

Every financial figure MUST be an accurate representation of a source fact, and MUST be provable.

- **Double-entry:** every financial transaction MUST be recorded as a journal entry under
  double-entry accounting principles.
- **Balanced:** every journal entry MUST balance (Σ debits = Σ credits, per currency) before it
  can be posted. This is enforced in the domain layer **and** by the database, so
  Assets = Liabilities + Equity holds for every posted state.
- **Exact money:** all monetary values and calculations MUST use exact decimal arithmetic
  (see **Money & Ledger Rules**). Floating-point arithmetic MUST NEVER be used for money, in any
  layer.
- **Provenance:** every transaction, balance and valuation MUST link to its source document and
  the page, row or reference within it.
- **Status:** every value MUST carry a status of Verified, Derived, Inferred or Unknown. The system
  MUST NOT invent transactions, balances, interest rates or values.
- **Immutability:** posted entries are immutable. Corrections are made by reversing and
  re-posting entries, never by editing or deleting them.
- **Audit:** every financial change (create, post, reverse, reclassify, match, import, delete
  request) MUST write an audit record (see Principle X).
- **No double counting:** transfers between the owner's own accounts, credit-card bill payments,
  loan principal and asset purchases MUST NOT be counted as income or expense. Loan principal and
  interest MUST be kept separate. A card purchase MUST be counted once.

### III. Evidence-First Ingestion

Facts MUST enter the system from their source evidence, with as little re-typing as possible.

- **Sources:** the platform MUST ingest email, PDF (including password-protected files), XLS,
  XLSX, CSV and the institution-specific statement formats. Manual entry MUST remain available
  for facts with no document (for example, cash).
- **Originals:** the original document MUST be stored unaltered and identified by a content hash
  before any extraction happens.
- **Verification gate:** an extracted statement MUST pass a verification gate before anything is
  posted: either the running-balance chain is continuous, or opening balance + movements =
  closing balance (or total amount due). A statement that fails MUST go to a review queue and post
  nothing.
- **No duplicates:** duplicate documents, overlapping statement periods and duplicate
  transactions MUST be detected and never double-counted.
- **Email:** email access MUST be explicitly authorised, read-only and limited to the scope the
  owner sets.

### IV. Categorise Everything, Plan with Budgets and Goals

- **Categories:** every income and expense transaction MUST end up with a category from a
  maintained, hierarchical, India-appropriate category tree. Uncategorised items MUST be visible in
  a review queue, never hidden in totals.
- **Learning:** categorisation MUST learn from the owner's corrections. Every automatic
  categorisation MUST record the rule that produced it and a confidence level.
- **Budgets:** budgets are plans per category and period, compared against actuals from the
  categorised ledger. Plans MUST never be presented as facts.
- **Goals:** goals MUST show progress computed from real balances, kept separate from projections.
  Every projection MUST state its assumptions.

### V. It Must Work, and Be Easy to Work With

- **Done means working:** a feature is done only when it works end to end on the owner's real
  (anonymised) data formats.
- **Routine work is fast (binding targets, confirmed 2026-11-28):**
  - a month's statements closed (imported, verified, categorised, reconciled) in **under 30 minutes**;
  - a categorisation decision in **under 3 seconds per item**, with bulk actions.

  Both are measured in acceptance tests on a representative month (about 300 transactions across
  8 accounts).
- **Usable by anyone:** the interface MUST be web-first, mobile-friendly, and understandable
  without accounting knowledge, with full accounting detail one click away.
- **No silent failures:** failures MUST be visible and actionable. The system MUST never fail
  silently or leave partially posted data behind. Multi-step financial operations are atomic.

### VI. Explainable Guidance, Never Action

Scores, forecasts, recommendations, tax estimates and assistant answers are guidance.

- **Scores** MUST show their components, weights and inputs, and MUST mark unknown inputs as
  unknown.
- **Recommendations** (for example, which loan to prepay first) MUST state their assumptions and
  trade-offs: liquidity and the emergency reserve, prepayment charges, tax effects and opportunity
  cost. They MUST be reproducible from the stated inputs.
- **Tax estimates** MUST name the assessment year, the regime and the sections applied, and MUST
  be labelled as estimates. The owner's chartered accountant governs.
- **The AI assistant** MUST answer only from the owner's recorded data, with read-only access, and
  MUST cite the source of every figure. It MUST say "not in the data" rather than guess. Using an
  external AI provider requires explicit opt-in, with redaction.
- **No action without the owner:** no guidance feature may initiate a payment, prepayment, trade or
  any change to records without an explicit owner action.

### VII. Modular Monolith, Clean Architecture

- **One deployable:** the system MUST start as a single deployable **modular monolith**. That is
  one Django project, composed of modules aligned to bounded contexts. Examples: `ledger`,
  `accounts`, `documents`, `ingestion`, `categorisation`, `budgets`, `cards`, `loans`,
  `investments`, `reporting`, `identity`, `audit`.
- **Public interfaces only:** each module MUST expose a public interface (an application-service
  layer plus DTOs and domain events). Other modules MUST use only that interface. A module MUST NOT
  import another module's models or query its tables directly. Module boundaries MUST be enforced
  in CI (for example with `import-linter` contracts).
- **Dependencies point inward:** domain logic (accounting rules, posting templates, matching,
  calculations) lives in plain-Python domain and service layers. Views, serializers, admin, ORM
  signals and Celery tasks are thin adapters with no business rules.
- **Design rules:** code MUST follow **SOLID**, **DRY** (no duplicated business rules; one posting
  template per accounting event) and **KISS** (the simplest design that satisfies the spec).
  Complexity beyond that MUST be justified in the plan's Complexity Tracking table.
- **Splitting off a service:** extracting a module into a separate service requires a documented,
  measured need (scale, isolation or team) and a constitution-compliant plan.

### VIII. API-First

- **Contract first:** every capability MUST be defined first as an API contract (OpenAPI 3,
  generated and validated with drf-spectacular) in the feature's plan, before the UI is built.
- **Public API only:** the frontend MUST consume only the public, versioned REST API
  (`/api/v1/...`) through a client generated from the OpenAPI schema. No UI-only backdoor
  endpoints, and no direct database access from the frontend tier.
- **API conventions:**
  - money is serialised as **decimal strings** together with an ISO 4217 currency code;
  - dates use ISO 8601;
  - pagination uses cursors;
  - every POST that creates a financial record takes an **idempotency key**;
  - errors use one consistent problem-details format.
- **Breaking changes** require a new API version and a deprecation window. Contract tests MUST fail
  the build when the implementation drifts from the schema.

### IX. Test-Proven Correctness

- **Automated tests are mandatory:** no feature is complete without them.
- **Test-first for the money core:** for the ledger, money and matching logic, tests are written
  first (red → green → refactor).
- **Required test types:**
  - **Unit:** domain services.
  - **Property-based (Hypothesis):** accounting invariants. Every posted state balances; reversals
    restore the prior balances; no float ever appears in a money path.
  - **Integration:** against **real PostgreSQL** in containers. No SQLite, because the
    constraints and triggers must be exercised.
  - **API contract:** tests against the OpenAPI schema.
  - **Golden-file:** for every statement parser, using anonymised real statements.
  - **Frontend:** component tests (Vitest/Testing Library) and end-to-end tests (Playwright) for
    critical flows: import → verify → categorise → report.
  - **Isolation:** tenant-isolation tests (Principle XI) and module-boundary tests (Principle VII).
- **Coverage gate: 100% (NON-NEGOTIABLE).**
  - **What is measured:** 100% line **and** branch coverage for all first-party code. On the
    backend this is `pytest-cov --cov-branch --cov-fail-under=100`. On the frontend it is the
    Vitest/v8 thresholds for lines, branches, functions and statements, all set to 100.
  - **The only exclusions:** generated code (the OpenAPI TypeScript client and Django migrations),
    settings and configuration modules, and type-only declarations. They are listed in one
    reviewed config file.
  - **Escape hatch:** `pragma: no cover` (or the equivalent) is allowed only with an inline
    justification, and every use is reported in review.
  - **Coverage is necessary, not sufficient:** the money core MUST also pass the property-based
    tests above. Mutation testing (for example mutmut) on the `ledger` module is RECOMMENDED to
    show the tests actually assert behaviour.
  - **Merges are blocked** on any failing test, any coverage below 100%, or any boundary violation.

### X. Security & Privacy by Default (NON-NEGOTIABLE)

Security and data privacy are mandatory in every feature, not a later phase.

- **Authentication:** strong authentication (passkeys or TOTP MFA), secure sessions, re-auth for
  sensitive actions (exports, deletes, viewing secrets), and least-privilege authorisation that is
  checked on every request at object level.
- **Encryption:** TLS in transit; encryption at rest; field-level encryption for identifiers
  (account numbers, PAN, policy numbers, phone numbers); envelope-encrypted document storage.
- **Never stored:** banking passwords, net-banking credentials, OTPs, CVVs or PINs. Statement
  passwords may be stored only on opt-in, encrypted, and never displayed.
- **Secrets:** secrets live outside the repository (env/sops/secret manager). No PII or account
  numbers in logs. Dependency and secret scanning run in CI.
- **Audit log:** append-only and tamper-evident (hash-chained). It records who, what, when,
  before/after and where, and it cannot be disabled or edited by the application.
- **No external sharing:** financial data MUST NOT be sent to external services without explicit
  per-integration authorisation. Read-only and official integrations are preferred.
- **Data control:** the owner can export all their data and verifiably delete it.
- **Notifications:** the supported channels are in-app, email, web push, Telegram, WhatsApp and
  SMS. Each channel MUST be independently enabled or disabled by the user, and per alert type.
  - **In-app is always available.** Every other channel is off until the user enables and verifies
    it.
  - **Content minimised on third-party channels:** messages sent over channels that pass through a
    third party (Telegram, WhatsApp, SMS, email) MUST carry minimal content by default: no full
    account numbers, no PAN, and amounts only if the user opts in. Each message links back into
    the app for details.
  - **Delivery reliability:** delivery is attempted, retried and logged. A failure on one channel
    MUST NOT block the others.
- **Security reviews:** each feature plan includes a short threat assessment. The target baseline
  is OWASP ASVS Level 2.

### XI. Multi-Tenancy Ready

The system serves one household first, but MUST be designed so it can become a SaaS without a
rewrite.

- **Tenant on every record:** every tenant-owned table MUST carry a non-null `tenant_id` from the
  first migration. Every query MUST be tenant-scoped through a tenant-aware repository or manager.
  Unscoped queries MUST fail closed.
- **Isolation built in:** tenant isolation MUST be testable now, through automated cross-tenant
  access tests, and enforceable at the database later, through PostgreSQL row-level security.
- **No shared state:** no global mutable state, per-process singletons holding tenant data, or
  tenant-specific configuration in code. Settings, category trees, rules and encryption keys are
  stored per tenant.
- **Shared reference data:** institution catalogues, statement parsers, tax rule tables and the
  category template are shared, read-only reference data, versioned separately from tenant data.
- **Single-tenant first:** the first deployment is single-tenant. No billing, signup or
  tenant-admin features are built until a SaaS spec exists (YAGNI). Only the foundations above are
  mandatory.

### XII. UI & Brand Consistency

Every screen MUST look, read and behave like one product, whoever (or whatever) builds it.

- **Tokens only:** all UI MUST use the Truestead design tokens (`design-system/tokens/tokens.json`
  and its generated CSS). Hard-coded colours, spacing, radii, shadows or font sizes are not allowed.
- **Components first:** UI MUST be composed from the Truestead component inventory
  (`design-system/components.md`). A new component needs a written reason in the plan and MUST
  specify every state (default, hover, focus-visible, active, disabled, loading, error, empty).
- **Accessible:** all UI MUST meet WCAG 2.2 Level AA in light and dark mode, verified by the
  checklist in `design-system/accessibility.md`. Colour MUST never be the only way meaning is
  conveyed.
- **Agent rules:** every person and AI agent building UI MUST follow `DESIGN_RULES.md`, including its
  pre-ship checklist.
- **Voice:** copy MUST follow the voice and microcopy rules in `docs/brand/brand-guidelines.md`:
  plain language, exact money formatting, and unknowns shown as unknown (Principle I).

## Scope of Records

The system MUST support at least the following record types, each with its own lifecycle
(open, active, closed, refinanced):

- **Holders and responsibility:** any record may belong legally to someone else (a family member,
  joint holders) and still be tracked. Holders and economic-responsibility shares are recorded per
  item (Principle I). People are first-class records within a tenant.

- **Deposit accounts:** savings and current accounts; cash wallets.
- **Credit cards:** billing cycles, statements, EMI plans, utilisation and rewards.
- **Loans of all types:** home, personal, gold, vehicle, credit lines, card EMIs, and private loans
  to or from individuals. Includes schedules, floating-rate history, prepayments, foreclosure and
  refinancing links.
- **Investments:** mutual funds and SIPs, stocks and ETFs, gold (physical, digital, SGB) and silver,
  and retirement schemes (EPF, PPF, NPS).
- **Deposits:** fixed and recurring deposits.
- **Credit standing:** credit-score history and bureau reports.
- **Plans:** budgets and goals (never counted as balances).
- **Properties (full management):** property master, ownership/responsibility shares, tenants and
  tenancies, rent schedules, deposits, maintenance tickets, staff, vendors, utilities, property
  tax, society/maintenance charges, and P&L and yield per property.
- **Obligations (everything):** every bill or commitment, whether recurring or one-off, MUST be
  trackable as an obligation with a due date and a status lifecycle. Examples: property tax,
  utilities, society and maintenance bills, EMIs, card dues, premiums, subscriptions, school or
  other fees, and AMC renewals. An obligation counts as paid only when it is matched to a
  transaction.
- **Other modules:** assets, warranties, insurance, bills, subscriptions, documents, rental income
  and reports are governed by the same principles and defined in feature specs.

**Personal and company finance are separate.** This platform is personal (household) finance.
Company books  MUST NOT be maintained here.
The platform records only the personal side of company dealings:
- salary and director remuneration received;
- expenses paid personally and claimed back, held as a receivable from the company until the
  reimbursement arrives;
- loans to or from the company;
- shareholdings as investments.

Any future integration with company systems is limited to exports or links. There are no shared
ledgers.

**GST is deferred.** No GST module is in scope for now (F21). GST amounts that appear inside
personal transactions (for example GST on card fees or EMIs) are recorded as part of the expense
they belong to. A GST module needs a separate, later spec and an amendment.

Reporting currency is INR, with the original currency preserved. Annual reporting uses the Indian
financial year (April to March).

## Money & Ledger Rules

- **Python:** `decimal.Decimal` only, constructed from strings or integers, never from `float`.
  A project-wide decimal context with an explicit rounding mode is defined in one module. Rounding
  happens only at documented boundaries:
  - INR amounts use 2 decimal places, `ROUND_HALF_UP`, unless an institution's documented rule
    says otherwise;
  - intermediate interest calculations keep full precision;
  - mutual-fund units use 3 or more decimal places, per registrar.
- **Database:** money is stored as PostgreSQL `NUMERIC` with an explicit precision and scale
  (amounts `NUMERIC(19,4)` stored at currency scale; units and rates at their own scales).
  Never `real` or `double precision`.
- **Frontend (TypeScript):** money arrives as decimal strings and is displayed through a
  decimal-safe library (for example decimal.js). The frontend MUST NOT do authoritative money
  arithmetic; totals and balances come from the API.
- **Enforcement:** lint and CI checks MUST reject `float` and `FloatField` in money code paths, and
  JavaScript `number` arithmetic on money fields.
- **Ledger invariants enforced by the database:**
  - a deferred constraint trigger checks Σdebit = Σcredit per posted entry;
  - no single journal line may carry both a debit and a credit;
  - posted rows cannot be updated or deleted;
  - locked periods reject postings.
- **Structure:** every accounting event maps to one named posting template (single source,
  Principle VII). Journal entries reference their source transaction or document, and their audit
  record.
- **No money movement:** the system MUST NEVER initiate payments, transfers, prepayments or trades.
  Projections MUST always be labelled as projections.

## Technology Stack (binding)

| Layer | Technology | Status |
|---|---|---|
| Architecture | Modular monolith (Principle VII) | Owner-mandated |
| Backend | Python 3.12+ with Django and Django REST Framework | Owner-mandated |
| API schema | OpenAPI 3 via drf-spectacular; generated TypeScript client | Owner-mandated (API-first) |
| Frontend | Next.js (App Router) + TypeScript (`strict: true`); mobile-friendly PWA | Owner-mandated |
| Database | PostgreSQL (16+) | Owner-mandated |
| Background jobs | Celery + Redis | Default (from the Phase B plan) |
| Documents | S3-compatible object storage, envelope-encrypted | Default |
| Testing | pytest, pytest-django, Hypothesis, Testcontainers-Postgres, Vitest, Playwright | Default (Principle IX) |
| Packaging | Docker / Docker Compose | Default |

Changing an owner-mandated technology requires a MAJOR amendment. Changing a default requires a
MINOR amendment with a justification in the relevant plan. Next.js MUST be used as a frontend and
backend-for-frontend only. Business rules and money calculations stay in the Django API
(Principles VII and VIII).

## Development Workflow & Quality Gates

- **Spec-driven flow:** every feature follows `/speckit-specify` → (`/speckit-clarify`) →
  `/speckit-plan` → `/speckit-tasks` → `/speckit-implement`.
- **Constitution Check:** each plan MUST pass it against Principles I–XI and list any justified
  deviations.
- **CI gates (must pass to merge):**
  - formatting and linting (ruff/black; ESLint/Prettier);
  - type checks (mypy or pyright; tsc);
  - all tests and coverage gates;
  - module-boundary contracts;
  - OpenAPI contract diff;
  - migration checks (reversible, no float money columns);
  - dependency and secret scanning;
  - UI checks: automated accessibility scan (zero violations) and a lint that rejects
    raw colour and spacing values outside `design-system/tokens/`.
- **Bounded run time:** every test run, performance run, build and long command MUST be started
  with an explicit timeout set from an estimate (measure a small size first, then scale). A run
  that exceeds its timeout, or takes far longer than estimated, signals a defect (a slow query,
  stale statistics, a stuck process or a design flaw). Stop it, find the cause and fix it; never
  just wait longer or raise the limit. Report the estimate and the actual time.
- **Live PR and small commits:** every piece of work (a feature, a story, a fix, a docs change)
  has a pull request that is opened as a draft with its first commit and stays open and current
  until it is merged. Commit in small steps: one coherent change per commit, with a short message
  (a type prefix, then what changed), pushed soon after it is made so the PR shows live progress.
  The PR description says what is done, what is not, how it was tested and what is deferred, and is
  updated as work proceeds. Merge main into the branch often so conflicts stay small. Never commit
  test output, logs, caches or other generated files.
- **No real data in the repo:** real financial documents MUST never be committed. Parser fixtures
  MUST be anonymised and stored under `tests/fixtures/anonymised/`.
- **Migrations:** database migrations are backward-compatible. Destructive changes need a
  multi-step plan.

## Governance

This constitution supersedes all other practices, plans and documents for this project, including
the Phase B plan where they differ. Amendments require the owner's approval, an updated Sync Impact
Report, and a semantic version bump:

- MAJOR for removing or redefining a principle or an owner-mandated technology.
- MINOR for adding a principle or section, or changing a default technology.
- PATCH for clarifications.

Every spec, plan and review MUST state its compliance or justify any deviation in Complexity
Tracking. Requirements are traced through `docs/requirements/requirements-register.md` and
`docs/requirements/feature-catalogue.md`. Targets marked "(proposed)" become binding when the owner
confirms them (PATCH amendment).

**Version**: 1.8.1 | **Ratified**: 2026-11-28 | **Last Amended**: 2026-12-17
