# Implementation Plan: Net Worth Dashboard (F07)

**Branch**: `010-net-worth-dashboard` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/010-net-worth-dashboard/spec.md`

## Summary

F07 is the owner's home screen. It answers the five constitution questions: what do I own, what do I
owe, how much money is available, how much am I saving, and (as a labelled projection) where will I
be in six months. Every number drills down to the records behind it, states how current and how
proven it is, and lists unknowns instead of counting them as zero. Any past date can be viewed and
gives the same answer every time.

The approach (see [research.md](research.md)):

- A new `pfm.networth` module (domain, application, infrastructure, api). It **stores no figure**. Its
  only tables are `DashboardShare` (who the owner shares headline totals with) and `DashboardViewMark`
  (when a user last viewed a date, to flag later corrections) (R1, R4).
- Other modules feed it through a **contributor port** in `pfm.common`: each source (accounts, cards,
  loans, investments, obligations, later assets and properties) returns `ValuedItem`s already
  allocated to people on both bases, and registers itself at startup. The dashboard works today with
  F01 and F02 and grows as modules arrive with no edits here; record kinds with no source are listed
  as "not yet tracked" (R2, FR-009).
- Income, expenses and savings come straight from the ledger's income and expense accounts, so
  transfers, card payments, loan principal and investment purchases are excluded by the double-entry
  structure, not by a filter list (R9).
- EPF and NPS contributions come from a `PayrollContributionSource` port; missing months are Unknown
  and named (R11).
- The net-worth change explanation computes "other changes" as the exact remainder, so the parts sum
  to the change by construction (R13).
- Past-date views are the same computation with a different date. "Changed since last viewed" is found
  by asking for records dated in the period but created after the stored view instant (R4).
- Member views are forced to the member's own scope; shared headline totals are a separate endpoint
  with a smaller response type that has no items or links (R15).
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01 and F02.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, Celery 5 and Redis 7 (only the nightly cleanup
  of view marks). No new backend dependency.
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, decimal.js, the Truestead
  design system. A chart library is needed; the choice is made by spike task T096 (Q6, resolved; it must accept design
  tokens and be testable at 100% coverage).

**Storage**: PostgreSQL 17, `NUMERIC` money, row-level security on both new tables. No new extension.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis, Testcontainers-
Postgres, schemathesis, import-linter; Vitest with Testing Library and Playwright with axe.

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as F01.

**Performance Goals** (spec SC-007): dashboard under 3 s and a past-date view under 5 s for 5 years of
history (about 20,000 transactions); 60-month history in one request under 3 s; the five questions
readable within 10 s of opening (SC-001).

**Constraints**:
- No stored copy of any figure (FR-024).
- Exact decimal arithmetic; no floats; the savings rate is rounded in one function.
- Unknown is never zero.
- Reads are consistent: one view sees one snapshot of facts (one read-only `REPEATABLE READ` transaction on one connection; contributors called sequentially, R18).
- Responses `Cache-Control: private, no-store`.
- No endpoint writes a financial fact.
- 100% coverage gate; OWASP ASVS Level 2.

**Scale/Scope**: One household, 8–30 accounts plus loans, cards and holdings, 5+ years of history.

**Dependencies on other features** (directory number in brackets):
- F01 ledger, F02 accounts: built or being built. They supply bank, cash, deposit and card-account
  items, coverage and shares.
- Needed from F01: `reporting_port` (`period_totals`, `balances_as_of_many`, `entries_changed_since`).
  Needed from F02: an accounts `NetWorthContributor` (including per-account missing statement months) and an `AccountShareResolver` for income and expense attribution.
- F19 cards (006), F05 loans (007), F06 investments (009), F10 obligations (008), F04 categorisation
  (005) are specified but not planned in this run. Each must register a contributor or source. Until
  they do, their kinds show as "not yet tracked", which is the correct behaviour, so F07 is
  implementable and testable with only F01 and F02.
- F11 forecast (012) is optional (the tile says "not yet available" until it registers).
- Salary slips and EPF/NPS statements (no owning module yet; the port is the accepted design, Q2).

No item is left as NEEDS CLARIFICATION. Unclear points are recorded as open questions below.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F07 complies | Result |
|---|---|---|
| I. Single source of truth | The dashboard is a view computed from stored facts; its two tables hold no amount (R3, data-model). Unknowns are `null` with a reason, listed and excluded from totals with an explicit count (R5). Economic-responsibility basis by default, legal on request, items held in another name marked (R5, R15). The five questions are the page's structure; the fifth is a labelled projection. | Pass |
| II. Facts accurate and provable | Every figure drills down to items, then to entries or valuations. Each item carries a fact status, source and valuation date; the headline shows the verified, derived, inferred and estimated split (R6). Income and expense come from the double-entry accounts so nothing is double counted (R9). The net-worth change explanation sums exactly by construction and is property-tested (R13). Past dates are reproducible (R4). Exact decimals. | Pass |
| III. Evidence-first ingestion | Not an ingestion feature. It reads payroll contributions only from documents the platform ingested, with the source shown (R11). | Pass (scope) |
| IV. Categorise everything | Uncategorised amounts are shown, never hidden, with a link to the triage queue (R9). Budgets are not on the dashboard. The forecast tile is a labelled projection with an assumptions link (R16). | Pass |
| V. Works, easy to use | One screen answers four questions in 10 seconds (SC-001); accounting detail is one click away; drill-down in at most 3 taps. Failures are visible: a contributor error shows that module's items as `source_unavailable` Unknown, not a silent zero. | Pass |
| VI. Guidance never acts | The tile is read-only and labelled "Estimate" with assumptions. No action is initiated. | Pass |
| VII. Modular monolith | New `pfm.networth` module with four layers. Sources reach it only through `pfm.common` ports and a registry; it imports no other module's models or domain. Business rules (tier rules, savings arithmetic, explanation) are in `networth.domain`; views are thin. import-linter contracts extended. | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) is written first; reuses F01 Money, Problem, Cursor, Idempotency-Key, FactStatus; decimal-string money; cursor pagination; the only POSTs (share, withdraw) take an Idempotency-Key. | Pass |
| IX. Test-proven correctness | Test-first for the arithmetic. Hypothesis properties: net worth = assets − liabilities; shares sum to totals; the explanation parts sum to the change exactly; same date twice gives the same body; transfers, card payments, principal and purchases never reach income or expense; unknowns never enter totals. Integration on real PostgreSQL (RLS, append-only trigger, `REPEATABLE READ`). Contract, isolation, boundary tests. 100% line and branch. | Pass |
| X. Security and privacy | Authenticated members only; object-level visibility applied by contributors; shared totals can never carry drill-down (schema has none); every share and withdrawal audited; no account number in any response (labels use last 4); no external call. Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on both tables; the staleness threshold is a per-tenant setting; contributors are called with the tenant. Isolation tests for every endpoint. | Pass |
| XII. UI and brand consistency | Home screen follows `design-system/patterns.md` template 1, composed from inventory components (Card, Table, Tabs, Badge, Alert, Select, Popover, Skeleton, Empty State, Money, FactStatusBadge, Freshness line). Three new components with reasons and all states (below). Charts have a table view, validated palette, no dual axis. Voice: unknowns shown as unknown; projections labelled "Estimate". | Pass |
| Money & Ledger Rules | `NUMERIC` and `Decimal` only; no new rounding boundary except the savings rate (4 places, `ROUND_HALF_UP`, one function). | Pass |
| Technology stack | Mandated stack only; the chart library is chosen by spike T096 (Q6). | Pass |

**Gate result**: Pass. Complexity Tracking is empty.

### New UI components (Principle XII)

Each needs every state: default, hover, focus-visible, active, disabled, loading, error, empty.

| Component | Reason it is new | States (summary) |
|---|---|---|
| `StatusMixBar` | No inventory component shows a proportion by fact status | default: segments with icon, label and amount (never colour alone); hover and focus: segment Tooltip with amount and count; active: opens the status-history Popover; disabled: n/a; loading: skeleton bar; error: "Couldn't load split"; empty: "Nothing valued yet" |
| `TrendChart` | The inventory has no chart | default: line or bars with direct labels; hover and focus: point tooltip, keyboard stepping through points; active: selects a period to open its explanation; disabled: n/a; loading: skeleton; error: "Couldn't load history" with Retry; empty: Empty State "No history yet"; a mandatory "Table" tab |
| `ProjectionFrame` | One consistent "Estimate" treatment for every projection (SC-008) | default: dashed border, "Estimate" label, assumptions link; hover and focus: link underline and ring; active, disabled: n/a; loading: skeleton; error: "Couldn't load the forecast"; empty: "Not yet available" with the reason |

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| A member sees household totals or another member's figures | Member scope forced server-side; contributors apply `AccountVisibility`; isolation tests per endpoint and per role |
| Shared totals leak drill-down | Separate endpoint and a response schema with `additionalProperties: false` and no item or link fields; contract test asserts it; share/withdraw audited |
| Withdrawn share still readable | The shared endpoint reads the latest share event on every request; no cache |
| Cross-household access | Fail-closed tenant managers, RLS, isolation tests (SC-009) |
| Account numbers or identifiers in responses and logs | Item labels carry at most `last4`; schema scan test; log allow-list |
| A stale or wrong figure presented as precise | Unknowns listed, freshness and status split shown, "complete to" date, month-to-date labelling |
| Silent miscount if a contributor fails | Failure surfaces as `source_unavailable` items and a banner; totals say they are incomplete |
| Expensive request abuse | Authenticated rate limit per user; range limits (120 months) |

## Project Structure

### Documentation (this feature)

```text
specs/010-net-worth-dashboard/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R20
├── data-model.md        # Phase 1: stored tables, item contract, computed read model
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   └── openapi.yaml     # Phase 1: /api/v1/dashboard contract (reuses F01 components)
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── common/
│   ├── networth_contract.py         # NEW: ValuedItem, NetWorthContributor, AccountShareResolver, ObligationSource,
│   │                                #      PayrollContributionSource, InvestmentFlowSource, ForecastHeadlineSource
│   └── registry.py                  # NEW: contributor/source registry (filled from AppConfig.ready)
├── ledger/application/reporting_port.py   # NEW (F01 extension): period_totals, balances_as_of_many, entries_changed_since
├── accounts/application/networth_adapter.py # NEW (F02 extension): bank, cash, wallet, deposit items; coverage
└── networth/                        # NEW module
    ├── domain/                      # pure Python: balance sheet, kinds and tiers, status split, cash flow,
    │                                # savings rate, change explanation, history, freshness, scope/basis
    ├── application/                 # dashboard, balance_sheet, liquidity, cash_flow, history, sharing, view marks
    ├── infrastructure/              # models (DashboardShare, DashboardViewMark), migrations (RLS, triggers), Celery cleanup
    └── api/                         # DRF views, serializers, routes

backend/tests/
├── fakes/networth.py                # fake contributors and sources (shared by all test types)
├── unit/networth/                   # domain services with fake contributors
├── property/networth/               # sums, reproducibility, no-double-counting, unknowns excluded
├── integration/networth/            # PostgreSQL: RLS, triggers, REPEATABLE READ, ledger port queries
├── contract/                        # schemathesis against contracts/openapi.yaml
├── isolation/                       # cross-tenant, cross-member, shared-totals leakage
└── acceptance/networth/             # the spec's worked examples; SC-001..SC-009; 20,000-line benchmark

frontend/src/
├── app/page.tsx                     # the dashboard (home)
├── app/net-worth/                   # balance sheet, line drill-down, history and explanation
├── app/cash-flow/                   # monthly cash flow and month detail
├── app/settings/sharing/            # share headline totals with members (owner)
└── components/dashboard/            # StatusMixBar, TrendChart, ProjectionFrame, FigureCard, UnknownPanel

tests/fixtures/anonymised/f07/       # households with known hand-computed totals, payroll months, a back-dated correction
```

**Structure Decision**: The F01/F02 web-application layout with one new backend module,
`networth`. The shared ports live in `pfm.common`, so source modules never import `networth` and
`networth` never imports a source module (R2).

### Extensions to earlier features

| Feature | Extension | Why |
|---|---|---|
| F01 ledger | `reporting_port`: `period_totals(start, end, group_by month/category group/cash-side ledger account)` (no shares), `balances_as_of_many(account_ids, dates)`, `entries_changed_since(as_of, since)` | Grouped, tenant-scoped, read-only queries; the dashboard must not loop per account or per month |
| F02 accounts | `networth_adapter` implementing `NetWorthContributor` for bank, cash, wallet and deposit accounts, (shares as of the date, `missing_months`, coverage declaration) and `AccountShareResolver` | F02 owns account metadata, shares and coverage |
| F19, F05, F06, F10 | Each registers its contributor or source (kinds listed in data-model.md) when it is planned | Keeps the dashboard open for extension |

## Post-Design Constitution Re-check

- **data-model.md**: no amount column in either table; both tables have `tenant_id` and RLS; shares are
  append-only; the item contract enforces `value null ⇔ reason`, and share sums equal the value.
- **contracts/openapi.yaml**: decimal-string money; dates ISO 8601; cursor pagination on the one
  list; Idempotency-Key on both POSTs; problem details; no float; `SharedHeadline` has
  `additionalProperties: false` and no links; no endpoint returns a full account number.
- **quickstart.md**: covers unknowns, reproducibility, the exact-sum property, unit-to-paisa
  hand-computed values, isolation and the 20,000-line benchmark.

Result: **Pass**, no new deviations.

## Open Questions

Recorded rather than guessed. Q2–Q9 were resolved by the owner on 2 Dec 2026 (accept the plan default). **Q1 is still open**: the owner has not answered it. It does not block tasks; the default below is used until it is answered, and it affects only member views of income, expenses and savings.

| # | Question | Default used in this plan | Affects |
|---|---|---|---|
| Q1 | How are income and expense attributed to members in the responsibility view: by the account that carried the cash, by category, or by a per-entry override? **Open (unanswered).** | By the cash-side account's shares on the entry date, resolved in `networth` through `AccountShareResolver`, not in the ledger (R10) | Member views of income, expenses and savings only; household totals unchanged |
| Q2 | Which module parses salary slips and records EPF/NPS contributions: F03 (ingestion), F06 (investments) or the documents module? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. A `PayrollContributionSource` port; contributions are Unknown until a source registers (R11) | FR-014a, savings rate |
| Q3 | How does the spec's "estimated" status map to F01's four statuses (Verified, Derived, Inferred, Unknown)? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. An `estimated` flag on the item beside the F01 status (R6) | Status split display |
| Q4 | Should the explanation's "other changes" show a non-zero "not explained" amount, or should a month with one be flagged as needing review? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. Show it, itemised, with a note (R13) | User Story 6 |
| Q5 | Is the 30-day dues window and the 35-day staleness threshold fixed or a per-household setting? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. Dues window fixed at 30 days (spec); staleness a per-tenant setting, default 35 (R7) | Liquidity, freshness |
| Q6 | Which chart library, given the 100% frontend coverage gate and token-only styling? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. Library chosen by spike task T096, which runs before any chart task and records the choice in research R19 | Frontend only |
| Q7 | Do the catalogue numbers in the spec (F19, F05, F06, F10, F04) map to directories 006, 007, 009, 008, 005 as the roadmap shows? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. Yes (this plan assumes the roadmap) | Dependency wording |
| Q8 | Are Unknown items excluded from "available after dues" tiers the same way as from net worth (listed, not zero)? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. Yes | Liquidity |
| Q9 | Should "locked" include a loan-pledged item other than gold (for example a fixed deposit under lien)? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. Only pledged gold, as the spec says; a `pledged` flag exists on every item for later use | Liquidity |

## Complexity Tracking

No violations to justify.


## Amendment for F11 (T132)

- `application` exposes `net_worth(as_of, basis)` and `savings_between(start, end, basis)` on the accrual basis: income minus expenses, card spending when it is made; principal repayments, SIPs and transfers are excluded (F11 plan Q8).
- The six-month tile reads `pfm.forecast.application.public.six_month_position()` when the `forecast` source is registered (FR-016), and keeps saying "not yet available" otherwise.
