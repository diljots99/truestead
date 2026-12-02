# Implementation Plan: Financial Goals

**Branch**: `014-financial-goals` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/014-financial-goals/spec.md`

## Summary

Goals turn savings into named targets (emergency fund, wedding, vacation, home down payment). Each goal
is backed by real money: whole accounts or holdings linked to it, or an earmarked part of an account's
balance. Progress is always a fact computed from current balances. Projections (completion date,
required monthly amount, inflation-adjusted target) are computed separately, labelled as estimates and
always list their assumptions. The emergency-fund target is computed from average essential spending
plus EMIs.

The approach (see [research.md](research.md)):

- A new `pfm.goals` module (domain, application, infrastructure, api). It owns only goal metadata,
  links, earmarks, assumptions, emergency-fund snapshots and archived outcomes. **It stores no balance
  and no progress.** Progress, free (unearmarked) balance, over-earmark flags, contributions,
  projections and the overview are computed on read from other modules' public interfaces.
- Earmarks are an append-only change history in the goals module. They post nothing to the ledger
  (FR-003, SC-001). An over-earmarked account is resolved by a deterministic priority waterfall:
  the lowest-priority goals lose cover first.
- Other modules are reached only through consumer-side **ports** (Principle VII): account balances and
  shares (F02), holding values and asset types (F06), liquidity tiers (F07), essential-spending
  average (F12), EMI total (loans and cards), disposable income (F11), notifications. Adapters call
  those modules' application services. Goals never reads their tables.
- Projections are a pure domain service: month-by-month `Decimal` simulation with a stated growth rate
  per source, a no-growth run alongside, and a closed-form required-contribution solver. Inflation
  uses exact compounding. Every result carries an `assumptions` list.
- Emergency-fund targets are stored as an append-only month-end snapshot with inputs and the cause of
  change; the live target is computed on read.
- Achievement is detected asynchronously (event-driven plus a nightly sweep) and notifies in-app.
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml).

## Scope note: feature numbering

Specs refer to features by the catalogue numbers used when they were written. This plan maps them to
spec directories:

| Spec says | Spec directory | Used here for |
|---|---|---|
| F02 Accounts | `002-account-management` | balances, owner shares, lifecycle, FX, deposit terms |
| F04 Categorisation | `005-categorisation-budgets` | essential flag on categories |
| F05 Loans / F19 Cards | `007-loan-management`, `006-credit-cards` | monthly EMIs |
| F06 Investments | `009-investment-portfolio` | holdings, market value, asset type, cost |
| F07 Net worth | `010-net-worth-dashboard` | liquidity tiers, average monthly savings |
| F10 Bills | `008-bills-obligations` | notification channels |
| F11 Forecast | `012-cash-flow-forecast` | monthly disposable income |
| F12 Health score | `013-financial-health-score` | essential-spending definition |

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01 and F02.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, Celery 5 and Redis 7 (achievement sweep,
  month-end emergency-fund snapshot). **No new dependency**: projection maths use the standard
  library `decimal` module (research R5).
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js, and the Truestead design system.

**Storage**: PostgreSQL 17, `NUMERIC` money and rates, row-level security on every tenant table. No
shared reference tables (default growth rates are tenant settings, seeded per tenant; R7).

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (waterfall,
projection, inflation, contribution properties), Testcontainers-Postgres, schemathesis, import-linter;
Vitest with Testing Library and Playwright with axe (frontend).

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals**:
- Goal list with progress for up to 30 active goals and 60 sources in under 1 s.
- One goal's projection (both runs, 50-year horizon) in under 200 ms in the domain service.
- Overview in under 1 s.
- Achievement notification within 60 s of the balance change that causes it (market-value changes: at
  the next nightly sweep).
- SC-005: goal with a linked account and an earmark created in under 2 minutes by 90% of 5 or more
  participants.

**Constraints**:
- Exact decimal money, rates and exponents; no floats.
- No stored progress, balance, contribution or projection (only the snapshot and outcome evidence in
  R9 and R12).
- No payment, transfer or ledger posting from this module (FR-021). The goals module has no write
  path into the ledger at all; a test asserts it imports no ledger write interface.
- Every projection is labelled and lists its assumptions (SC-004).
- Cross-household and cross-member isolation (FR-001a, FR-022).
- 100% coverage gate; OWASP ASVS Level 2.

**Scale/Scope**: One household, up to about 30 goals (active and archived), up to 60 live sources,
earmark changes in the low hundreds a year.

**Dependency on other features (all need their application interfaces first)**: F14 needs F02 (planned,
tasks exist), F06 and F07 and F11 and F12 and the loans and cards EMI figures (spec only today). Plan
and tasks must therefore put the ports behind fakes first and the real adapters last (research R2).
Until an upstream module exists, its adapter returns "unavailable", which surfaces as Unknown, never
zero (Principle I). See decision OQ-15.

No item in this section is left as NEEDS CLARIFICATION. The 17 questions raised while planning are
recorded under **Resolved Questions** below; the owner accepted the plan default for every one.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F14 complies | Result |
|---|---|---|
| I. Single source of truth | A goal stores intent (target, date, links), never money. Progress is read from the one home of each balance (F02 ledger-backed balances, F06 values). Unknown inputs stay Unknown: a source whose balance or valuation is unavailable counts as Unknown with its reason, not ₹0.00 (R3). Sources count at the owner's responsibility share by default, with a legal view (R3, FR-005). Closed accounts and sold holdings keep their history (end-dated, not deleted) | Pass |
| II. Facts accurate and provable | Progress equals the sum of linked balances to the paisa and each source shows its as-of date and `FactStatus` (SC-001). Earmarks create no ledger entry; a property test counts ledger lines before and after. Contribution history is derived from posted ledger lines. Rounding happens at named boundaries only (R5). Append-only change history for earmarks, emergency-fund snapshots and outcomes. Audit on every change (FR-020) | Pass |
| III. Evidence-first ingestion | Out of scope: goals ingest nothing. Spending is evidenced by linking real ledger expense entries (US4) | Pass (scope) |
| IV. Categorise, budgets and goals | This feature is the "goals" half of the principle: progress from real balances, kept visually and textually separate from projections; every projection states its assumptions (R5, R10). The essential-spending basis comes from F12's category definition and is stated, including the "no categories marked" fallback | Pass |
| V. Works, easy to use | Goal with a linked account and an earmark created in under 2 minutes (SC-005). The emergency-fund wizard shows method and inputs in plain words. Multi-step operations (record spent with links and earmark release; abandon; replace sold holding) are atomic. Failures (an unavailable upstream) are visible, never silent | Pass |
| VI. Guidance never acts | Projections and the overview are labelled "Estimate" with assumptions. The overview states the monthly gap as a fact and recommends nothing (FR-019). No payment or transfer; earmarks move nothing; goals cannot post to the ledger (FR-021) | Pass |
| VII. Modular monolith | New `pfm.goals` module with four layers. It calls other modules only through consumer-side ports whose adapters use their `application` interfaces. It consumes domain events (`AccountClosed`, `HoldingSold`, `EntriesPosted`) through the `pfm.common` dispatcher. import-linter contracts forbid any import of another module's models or of any ledger write interface | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) is written before the UI and reuses F01's Money, Problem, Cursor and Idempotency-Key components. Creating POSTs take an Idempotency-Key. No goal, source or outcome is deletable (archive and end-date instead) | Pass |
| IX. Test-proven correctness | Test-first for waterfall allocation, projection, required-contribution, inflation and emergency-fund target. Hypothesis properties in R13. Integration tests on real PostgreSQL (partial unique indexes, RLS, append-only triggers). Contract (schemathesis), isolation, member-visibility and boundary tests. 100% line and branch | Pass |
| X. Security and privacy | Threat assessment below. Object-level permission on every request (goal scope, sharing flag, own-contribution rule). Notifications carry no amounts on third-party channels by default (Principle X notification rules). No identifiers stored: sources are referenced by id and shown as the account name and last 4 digits via the F02 interface | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every new table. Default growth rates and the projection window are per-tenant settings, not code constants. No shared reference data | Pass |
| XII. UI and brand consistency | Screens are composed from the design-system inventory. One new design-system component, `GoalProgress`, with a written reason and all eight states (R14); the other goal components in the structure below are compositions of inventory components, not new components. Colour is never the only signal; every projection carries the "Estimate" badge and the facts carry `FactStatusBadge` | Pass |
| Money & Ledger Rules | `NUMERIC(19,4)` amounts, `NUMERIC(9,6)` rates, `ROUND_HALF_UP` at named boundaries (required monthly amount, future target, projected value display) | Pass |
| Technology stack | Mandated stack only; no new library | Pass |

**Gate result**: Pass. No violations; Complexity Tracking is empty. The resolved questions below
record the defaults the owner accepted.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| A member sees a household goal the owner has not shared, or another member's personal goal | Object-level policy in the application layer, covered by a visibility matrix test (owner, goal creator, other member, shared and unshared). The list endpoint filters before counting. Unshared household goals return `404`, not `403`, to non-owners who did not contribute; a contributing member reads only their own contribution rows (research R15) |
| A member links or earmarks money from an account they neither hold nor bear | The accounts port returns the caller's share of the account; zero share is refused. Household goals accept only the caller's own accounts (FR-001a) |
| Another member's contribution is exposed through a shared goal | Shared goal progress shows totals; per-member contributions are shown only to the owner and to that member |
| Earmark totals leak a balance | Free-balance and over-earmark figures are returned only to members who hold or bear the account (the F02 `AccountVisibility` rule through the port) |
| Cross-household access | Fail-closed tenant managers, RLS on every table, isolation test on every endpoint (SC-007) |
| Double submission of a creating request | `Idempotency-Key` on every creating POST |
| Concurrent earmarks pushing an account past its cover or creating a second full link | Per-account advisory lock around link and earmark writes; partial unique index on active full links (R4) |
| A goal used to move money | The module has no ledger write interface and no payment code; import-linter contract and a test assert it (FR-021) |
| Notification content leaks amounts | Third-party channels get a minimal message ("A goal was reached") with a link back, per Principle X |

## Project Structure

### Documentation (this feature)

```text
specs/014-financial-goals/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R15
├── data-model.md        # Phase 1: tables, rules, state transitions, derived figures
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   └── openapi.yaml     # Phase 1: /api/v1 goals contract (reuses F01 components)
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── common/
│   └── events.py                       # F02: synchronous dispatcher (reused)
└── goals/                              # NEW module
    ├── domain/                         # pure Python: waterfall, progress, projection, inflation,
    │                                   # required contribution, emergency-fund target, status, priorities
    ├── application/
    │   ├── ports.py                    # consumer-side ports: AccountsPort, HoldingsPort, LiquidityTierPort,
    │   │                               # EssentialSpendingPort, EmiPort, ContributionFlowPort,
    │   │                               # SavingsPort, NotifierPort, EntryLookupPort
    │   └── services/                   # goals, sources, earmarks, progress, projections, emergency fund,
    │                                   # contributions, completion, overview, assumptions, reaction handlers
    ├── infrastructure/                 # models, repositories, migrations (RLS, partial unique indexes,
    │                                   # append-only triggers), port adapters, Celery tasks
    └── api/                            # DRF views, serializers, URL routes

backend/tests/
├── unit/goals/                         # domain services with fake ports
├── property/goals/                     # waterfall, projection, required contribution, inflation
├── integration/goals/                  # PostgreSQL: constraints, RLS, triggers, snapshot job
├── contract/                           # schemathesis against contracts/openapi.yaml
├── isolation/                          # cross-tenant and member-visibility for every endpoint
└── acceptance/goals/                   # wedding, emergency fund, inflation and overview scenarios

frontend/src/
├── app/goals/                          # overview + list, new, [id], settings
└── components/goals/                   # GoalProgress, SourceTable, EarmarkDialog, ProjectionCard,
                                        # AssumptionsList, EmergencyFundMethod, ContributionTable

tests/fixtures/anonymised/f14/          # goals household: accounts, FD, fund holding, 8 months of flows
```

**Structure Decision**: The F01 web-application layout, with one new backend module `goals`, aligned to
the constitution's "Plans: budgets and goals (never counted as balances)" record type. Consumer-side
ports keep the dependency one way (goals → other modules' application interfaces) and let the module be
built and tested before F06, F07, F11 and F12 exist.

## Resolved Questions

Each question was answered by the owner on 2 Dec 2026: **accept the plan default** for OQ-1 to OQ-17.
The default in the third column is therefore the decision, and the spec, research, data model, contract
and tasks are written to it. A later change edits the spec and the named artifact only.

| # | Question | Decision (the default) | Affects | Status |
|---|---|---|---|---|
| OQ-1 | Can a holding be earmarked in part (an amount or number of units), or only linked whole? The spec allows earmarks on "an account's balance" only | Whole holding only (YAGNI). Partial funding of a goal from one holding needs the holding's money moved to an account first | data-model (Earmark), R4 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-2 | Can a different goal earmark part of an account that another goal links in full? | No. A full link takes the whole account; the account cannot also be earmarked (it would double count) | R4 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-3 | Which projection decides on track, ahead or behind: the one with growth assumptions, or the no-growth one? And what counts as "on track"? | The with-assumptions projection decides; the no-growth run is shown alongside. Ahead = finishes at least 1 month before the target month; on track = in the target month; behind = later or never | R5, FR-012 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-4 | What is a "contribution" on a fully linked account: every non-growth movement (so spending from the account reduces it), or only transfers in and out? | Every posted movement except interest credits (the spec treats withdrawals as negative contributions). Growth is interest credits and, for holdings, market value changes | R6, FR-015 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-5 | Can a household have more than one active emergency fund? | One active emergency fund per scope (one household fund; one personal fund per member). A second is refused | data-model, FR-006 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-6 | If a source linked to the emergency fund later leaves the eligible tiers (for example a deposit is pledged or locked), what happens? | It is flagged "no longer eligible", excluded from progress and the owner is notified; it stays linked until the owner unlinks it | R8, FR-008 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-7 | An earmark on a joint account: is the cap the whole balance or the earmarking member's share of it? | The member's share under the chosen basis (responsibility by default). Two members each earmark against their own share | R3, FR-005 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-8 | Growth after an FD or RD matures, and growth for a retirement scheme with no declared or recent rate | After maturity the money grows at the household default for cash and savings (0% unless set). A scheme with no known rate grows at 0% and the assumption line says "rate unknown" | R5, FR-011 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-9 | Are goals INR only? Sources in another currency are converted at the latest stored rate | Goals are INR only. Foreign-currency sources are converted at the latest F02 rate with the rate date shown. A missing rate makes that source Unknown | R3 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-10 | Is priority one order across household and personal goals, or separate orders? | One rank per household. A member reorders only the goals they can see and the ranks they occupy are redistributed among those goals | R4, FR-019 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-11 | How are overdue goals (target date passed, not achieved) counted in the overview's required monthly total? | Excluded from the monthly total and listed separately with the full remaining amount | R10, FR-019 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-12 | Who owns the notification service for "goal achieved" and the optional alert type? F10 (bills) owns channels per its spec | Goals publishes through a `NotifierPort`; until F10 ships, the adapter writes an in-app notice only. Third-party channels get a minimal message | R11, FR-016 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-13 | For an inflation-adjusted goal, does "achieved" compare progress with the future target (at the target date) or with today's-money target? | The future target (the amount actually needed on the target date), shown next to the today's-money figure | R5, FR-016, FR-018 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-14 | Recording "spent": must spent equal the saved amount? Can spent exceed saved or be partial? | Any amount from linked ledger expense entries; the summary shows target, saved and spent side by side and flags differences without blocking | data-model (GoalOutcome), FR-017 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-15 | Upstream interfaces F06, F07, F11 and F12 and the EMI total are not planned yet. Which names and shapes should the ports assume? | The port shapes in research R2, to be reconciled when those plans are written; each missing adapter returns Unavailable (shown as Unknown) | R2, Technical Context | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-16 | Is a 6-month window of completed calendar months the right average for essential spending, EMIs and contributions? Does a zero-contribution month count as history? | Last 6 completed calendar months. A month in which the goal had at least one live source counts, even at ₹0.00. Fewer than 2 such months gives "not projectable" | R6, FR-010, FR-014 | Resolved. Owner decision 2 Dec 2026: accept plan default |
| OQ-17 | Should v1 include a projection chart? | No. Tables and the progress bar only, which also satisfies the "chart needs a table" rule. A chart can be added in a follow-up using the design-system chart rules | R14 | Resolved. Owner decision 2 Dec 2026: accept plan default |

## Post-Design Constitution Re-check

The Phase 1 artifacts were checked again against Principles I–XII:

- **data-model.md**: no balance, progress or projection column; every tenant table has `tenant_id` and
  RLS; earmark changes, emergency-fund snapshots and outcomes are append-only; the only stored amounts
  are the user's own inputs (target, planned contribution, earmark amounts, rates) and point-in-time
  evidence (snapshot inputs, outcome totals), which no current-balance query reads.
- **contracts/openapi.yaml**: decimal-string money with currency; Idempotency-Key on every creating
  POST; cursor pagination; problem details; every projection schema requires `label: estimate` and a
  non-empty `assumptions` array; every progress schema requires `fact_status`; no delete endpoints; no
  endpoint moves money or posts to the ledger.
- **quickstart.md**: covers the non-negotiable scenarios: progress equals sources to the paisa, earmark
  creates no ledger entry, over-earmark waterfall, emergency-fund method, labelled projections,
  visibility matrix, isolation and the coverage gate.

Result: **Pass**, with no new deviations.

## Complexity Tracking

No violations to justify.
