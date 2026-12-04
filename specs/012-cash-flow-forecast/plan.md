# Implementation Plan: Cash Flow Forecasting

**Branch**: `012-cash-flow-forecast` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/012-cash-flow-forecast/spec.md`

**Numbering note**: the spec text uses feature-catalogue numbers (this feature is "F11"). Directory
numbers differ from catalogue numbers after F03. This plan uses catalogue numbers in prose, as the spec
does, and this map for paths:

| Spec says | Feature | Directory |
|---|---|---|
| F01 / F02 | Ledger core / Accounts | `specs/001-ledger-core`, `specs/002-account-management` |
| F04 | Categorisation and budgets | `specs/005-categorisation-budgets` |
| F19 | Credit cards | `specs/006-credit-cards` |
| F05 | Loans | `specs/007-loan-management` |
| F10 | Bills, obligations, reminders | `specs/008-bills-obligations` |
| F06 | Investments | `specs/009-investment-portfolio` |
| F07 | Net worth dashboard | `specs/010-net-worth-dashboard` |
| F08 / F12 / F13 | Goals / Health score / EMI optimizer | `specs/014-…`, `specs/013-…`, `specs/015-…` |
| F22 | Property management | `specs/019-property-management` |

## Summary

The forecast projects the household's cash day by day for six months and month by month to twelve
months, per liquid account and in total, from what is already known: today's ledger balances, expected
income, scheduled obligations (EMIs, card bills, bills, subscriptions, premiums, SIPs) and a typical
everyday-spending allowance taken from recent history. It flags any date on which an account would go
below zero or below an owner-set minimum, suggests the smallest covering transfer and the latest safe
date (guidance only), and gives monthly disposable income, expected savings to 31 March and the
six-month position for F07. Everything is labelled a projection, lists its assumptions, shows a range,
and is scored later against what actually happened.

The approach (see [research.md](research.md)):

- A new `pfm.forecast` module that sits at the top of the dependency graph. It reads other modules only
  through their `application` layers (ledger, accounts, categorisation, cards, loans, obligations,
  investments, net worth), and nothing imports it except F07, F08, F12 and F13 through its public
  application interface. It stores no facts and changes none (FR-023).
- A **pure, deterministic engine** in `forecast.domain`: `build_forecast(snapshot, parameters)` takes an
  immutable input snapshot and returns projected items, balances, ranges, flags, fix suggestions and
  savings. Same snapshot, same figures. The snapshot's hash and an engine version are stored with every
  run, so any run can be replayed (FR-007, SC-001).
- All money is `Decimal`. Items carry their source, exact-or-estimated status, a low and high amount,
  a commitment class (committed, investing, everyday, other) and an economic nature (expense, principal,
  investment, transfer, liability settlement), so disposable income, savings and the six-month position
  fall out of the same items without a second model (R3, R9).
- Everyday spending is a per-category median of the last 6 complete months of *liquid-funded* spending
  (card purchases are covered by projected card bills, so nothing is counted twice), with outliers
  listed and excludable by the owner (R5).
- Ranges come from the min and max of the monthly history and from each estimated item, and widen
  linearly with distance (R6).
- Scenarios are overlays applied to a copy of the base snapshot. The base is never touched (R10).
- Accuracy is measured from a weekly checkpoint of each 30-day projection (R11).
- Refresh runs in Celery, debounced after relevant postings and nightly, with one run per household at
  a time (R12).
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01 and F02.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, Celery 5 and Redis 7 (refresh, nightly run,
  weekly checkpoint, accuracy measurement). No new third-party dependency: date arithmetic uses
  `datetime` and a small `add_months` helper in the domain (month-end clamping), and statistics use
  `statistics.median` on `Decimal` values.
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js (display only), and the Truestead design system. Chart rendering library: to be chosen with
  F07's plan (decision Q9); this plan only specifies the component and its states.

**Storage**: PostgreSQL 17, `NUMERIC` money, row-level security on every tenant table. Run snapshots and
assumptions are `jsonb`. No new extension.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (balance identity,
determinism, range ordering, scenario isolation, flag completeness, fix validity), Testcontainers-
Postgres, schemathesis, import-linter; Vitest with Testing Library and Playwright with axe (frontend).
A replay harness drives the engine over seeded history (SC-002, SC-003).

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals**:
- Engine run for 30 liquid accounts and 12 months of daily items: under 3 s (it is pure arithmetic over
  about 10,000 items).
- Forecast overview (headlines, flags, chart series) served from the stored current run in under 1 s;
  the owner sees the 30/60/90-day outlook and flags within 10 s of opening (SC-005).
- Refresh finished within 1 minute of a statement posting (SC-008): 15 s debounce plus the run.
- Scenario comparison for a scenario of up to 20 changes: under 3 s, computed on demand.

**Constraints**:
- Exact decimal money; no floats anywhere in the engine or the API.
- No stored balance of the ledger is changed; the forecast stores projections, never facts.
- No money movement; suggestions are text and numbers only (FR-023, Principle VI).
- No forecast data leaves the system (FR-024); no external service is called.
- 100% line and branch coverage; OWASP ASVS Level 2.
- Bounded run time: every test, performance and replay run is started with an explicit timeout set from
  an estimate (constitution, Development Workflow).

**Scale/Scope**: One household, 8–30 liquid accounts, about 20 recurring and scheduled items a month,
12 months ahead, 2–5 scenarios, weekly checkpoints for 5 years (about 260 accuracy records).

**Dependencies on other plans**: F11 is built after F01, F02, F04, F19, F05, F10, F06 and F07 (build
order in the feature catalogue). Each of those must expose the read functions listed in
[research.md](research.md) R1 ("Interface requests"). The owner accepted these functions as the interface
(Q1, Q2), but those plans have not adopted them yet, so the other features' plans must adopt them (tasks
T131–T132). Until a source module exists, its adapter returns
nothing and the assumptions list says "not yet tracked", never zero.

## Decisions on scope questions

These questions came up in planning. **Owner decision 2 Dec 2026: accept the plan default for every
question, Q1–Q14.** Each default below is therefore the decision, not a provisional choice. Nothing
in this table is still waiting for the owner.

| # | Question | Decision (the plan default) | Status |
|---|---|---|---|
| Q1 | **Source interfaces.** F05, F06, F10, F19, F04 and F07 plans must each expose the functions in research R1 (names and DTOs are proposals). | Proposed as written; reconcile when those plans are finalised. Forecast uses adapters behind ports in `forecast.application.ports`, so a rename touches one file | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q2 | **Recurring-income detection.** The spec says salary is "proposed from at least 3 recurring credits". F04 owns recurring detection (spec F04). Does F04 expose income candidates? | Forecast consumes F04's `recurring_candidates(kind="income")`. It builds no detector of its own (DRY). Until F04 confirms the function, US4 is built against a fake in the port fakes (tasks T012, T076) | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q3 | **Outlier rule.** The spec says "outliers above 3 times the category median" without saying of what: single transaction, or monthly total. | A single transaction larger than 3 times the category's *median monthly total*, over the same 6 months. Listed for the owner, who can include any (R5) | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q4 | **Late and overdue conventions.** Where do overdue unpaid obligations and late (not yet received) income sit in the projection? | Overdue obligation: projected tomorrow. Late income: projected tomorrow, with a sensitivity view where it arrives 7 days after its expected date. See R4 | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q5 | **Working-day calendar** for "latest date to move money, allowing one working day" (FR-010a). No holiday dataset exists. | Sundays and 2nd and 4th Saturdays are non-working; national and bank holidays are a later shared reference dataset. The suggestion text says "assuming no bank holiday" | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q6 | **Low-range breaches and months 7–12.** Should a breach only on the *low* line, or a breach after month 6, raise a flag? | No. Flags use the expected line, inside the daily horizon (6 months). Months 7–12 show their lowest projected balance and a "may go below zero" note, no alert | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q7 | **Staleness for cash and wallets** (FR-009 says "reconciled statement covering the last 35 days"; cash has no statement). | Cash and wallets are stale when their latest F02 cash count is older than 35 days; no count at all counts as stale | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q8 | **Savings definition.** Year-end savings (FR-015) and the six-month position (FR-016) need "savings". | Accrual basis, same as F07's "How much am I saving": income minus expenses, card spending counted when made, loan principal, SIPs and transfers excluded. Confirm F07 uses the same (R9) | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q9 | **Chart component.** F07 also needs a line chart. Who owns the shared one? | F11 specifies `ProjectionChart` (R17). If F07's plan adds a general chart, `ProjectionChart` becomes a thin variant of it | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q10 | **Interest income** (savings-account interest, dividends, SGB interest). The overview lists "interest" as expected income. | Deposit maturities and RD/FD interest come from F02 and F06 schedules when they exist. Savings-account interest and dividends are irregular and not assumed (spec: irregular income is not assumed) unless the owner adds a planned item | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q11 | **Variable bills.** "Estimate from recent occurrences" (US1 scenario 5): how many? | Median of the last 3 occurrences, range from their min and max; F10 supplies the occurrences | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q12 | **Checkpoint cadence and "large miss".** Back-test needs a cadence and a miss threshold. | Weekly checkpoint (Monday). A "large miss" is an actual outside the projected range | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q13 | **Member visibility.** Household members see only accounts F01/F02 make visible to them. Do their totals then exclude hidden accounts? | Yes: totals cover visible accounts only and say "excludes accounts you can't see". Flags and alerts on hidden accounts go to the account's holders and the owner only | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q14 | **Accuracy statistics.** The spec's example says "within ±₹12,000 of the actual 80% of the time" (a percentile of error); FR-021 asks for typical error and share of actuals within the range. | Typical error is the median absolute error, plus the share within range (R11). A percentile band such as the 80th percentile of absolute error is not built until the owner confirms it is wanted | Resolved. Owner decision 2 Dec 2026: accept plan default. |

No `NEEDS CLARIFICATION` remains in Technical Context, and no scope question is open. What remains is
cross-feature follow-through, recorded as tasks T131–T133: the other features' plans adopt the interfaces
that Q1, Q2, Q8 and Q9 settle.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F11 complies | Result |
|---|---|---|
| I. Single source of truth | The forecast stores no fact. Balances, recurring items, schedules, obligations and card bills are read from their one home. Confirmed salary becomes an F01 recurring item rather than a copy (R7). Planned items and scenarios are plans, held only here. Unknown inputs (missing exchange rate, unknown loan schedule, source module absent) stay Unknown and are listed, never zero (R4, R14). "Mine" totals follow the responsibility basis by default with a legal basis available (R14) | Pass |
| II. Facts accurate and provable | No journal entry is ever written. Money is `Decimal` and `NUMERIC(19,4)`; allocation across days and accounts uses the shared largest-remainder allocator so parts sum to the whole to the paisa (R5). Every figure traces to its items and every item to its source (FR-005). Starting balances carry their as-of date and fact status (R4) | Pass |
| III. Evidence-first ingestion | Not an ingestion feature. Forecast reads only posted, verified ledger data and states when a starting balance is stale (FR-009) | Pass (n/a) |
| IV. Categorise, budget, goals | Everyday spending is estimated per category from the categorised ledger. Projections are never presented as facts or counted as balances (FR-006). Goals (F08) consume the forecast and keep progress separate | Pass |
| V. Works, easy to use | 10-second outlook (SC-005); refresh within 1 minute (SC-008); failures show as a visible "forecast couldn't be refreshed" state with the last good run and its age, never a silent stale figure (R12). Plain-language flags and assumptions | Pass |
| VI. Guidance, never action | Primary principle. Every output is labelled a projection (FR-006, SC-006); assumptions are listed and reproducible; ranges prevent false precision. Transfer suggestions are labelled guidance and move nothing; the endpoint set has no payment, transfer or posting call (R8, contract). A contract test asserts that no endpoint under `/forecast` writes to the ledger | Pass |
| VII. Modular monolith | New `pfm.forecast` module with four layers. It imports only other modules' `application` layers. The engine is plain Python with no Django import. Celery tasks, views and signals are thin adapters. import-linter contracts: `forecast` may import `*.application` only; only `networth`, `goals`, `health` and `emi_optimizer` may import `forecast.application`. Splitting off a service is not needed | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) is written before the UI and reuses F01's Money, Problem, Cursor and Idempotency-Key. Money is a decimal string with currency; dates are ISO 8601; lists use cursors; creating POSTs take an Idempotency-Key; errors are problem details | Pass |
| IX. Test-proven correctness | Test-first for the engine. Hypothesis properties in R18. Integration tests on real PostgreSQL (RLS, partial unique index for the current run, retention). Contract, isolation and boundary tests. Replay tests for SC-002, SC-003. 100% line and branch coverage | Pass |
| X. Security and privacy | Object-level permission on every request; forecast data never leaves the system and no external service is called; low-balance alerts go through F10 with minimal content and no account numbers (R15); audit records for settings, minimums, planned items, scenarios, proposals confirmed and outlier decisions. Threat assessment below | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every new table; per-tenant settings; no global state: the engine is a pure function, and the debounce key and run lock are tenant-scoped | Pass |
| XII. UI and brand consistency | Screens use only the component inventory plus one new component, `ProjectionChart`, with a written reason and every state (R17). Projection labelling uses Badge, Alert and the Money "(estimate)" label; colour is never the only signal; every chart has a table view (DESIGN_RULES §4). Playwright runs axe in light and dark mode | Pass |
| Money & Ledger Rules | `NUMERIC(19,4)`; INR rounding `ROUND_HALF_UP` at named boundaries only (daily allocation, weighted share totals, display); no float or `FloatField`; frontend does no authoritative arithmetic | Pass |
| Technology stack | Mandated stack only; no new dependency | Pass |

**Gate result**: Pass. No violations; Complexity Tracking is empty.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| Another household reads or alters forecasts or scenarios | Fail-closed tenant managers, RLS on every table, isolation tests on every endpoint (SC-009) |
| A member sees balances of accounts they neither hold nor bear | Snapshot builder asks F01/F02 for visible accounts per viewer; the stored run is household-wide, so the API filters series, items and flags per viewer before serialising (Q13). Tests cover a restricted member |
| Alert content leaks amounts or account numbers on third-party channels | Forecast passes structured data to F10 (account display name, date, link). F10 applies channel minimisation and amount opt-in. No full account numbers exist in the forecast at all (only account ids) |
| Forecast data sent to an external AI or analytics service | The engine is local and deterministic; no outbound call exists. F18 may read forecasts only under its own opt-in and redaction rules |
| A projection mistaken for a fact, leading to action on it | Every response object carries `label: "projection"`; the UI shows the label, dashed styling and an assumptions link (SC-006); a contract test fails if a forecast schema lacks the label field |
| Tampering with run history to flatter the accuracy measure | Accuracy records are append-only with a trigger; the projected values come from the stored checkpoint snapshot and its hash; actuals are read from the ledger, not entered |
| Abuse of recompute (denial of service) | `POST /forecast/runs` is rate-limited (6 per hour per household) and coalesces: a run already queued returns the same run id |
| Scenario input abuse (huge changes, absurd dates) | Limits: 50 changes per scenario, 20 scenarios per household, dates within -1 to +12 months, amounts within `NUMERIC(19,4)`; request schemas reject unknown fields |

## Project Structure

### Documentation (this feature)

```text
specs/012-cash-flow-forecast/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R19
├── data-model.md        # Phase 1: tables, rules, state transitions, engine records
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   └── openapi.yaml     # Phase 1: /api/v1/forecast contract (reuses F01 components)
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── common/
│   └── allocation.py                # F02: largest-remainder allocator (reused, not changed)
└── forecast/                        # NEW module
    ├── domain/                      # pure Python, no Django
    │   ├── model.py                 # Snapshot, ExpectedItem, Parameters, Result value objects
    │   ├── calendar.py              # add_months, working days, Indian FY, ±window helpers
    │   ├── spending.py              # category medians, outliers, weekday profile, account shares
    │   ├── ranges.py                # low/high bands and widening
    │   ├── engine.py                # build_forecast(snapshot, parameters) -> Result
    │   ├── flags.py                 # breach runs, salary-window suppression, cause, surplus
    │   ├── suggestions.py           # smallest covering transfer and latest date
    │   ├── income.py                # lateness and the 7-day sensitivity
    │   ├── savings.py               # disposable income, year-end savings, six-month position
    │   ├── scenarios.py             # overlay application
    │   └── accuracy.py              # error, coverage and typical-error statistics
    ├── application/                 # public interface of the module
    │   ├── ports.py                 # source ports (ledger, accounts, cards, loans, obligations, …)
    │   ├── snapshot.py              # builds a Snapshot through the ports
    │   ├── runs.py                  # compute, store, supersede, replay
    │   ├── flags.py                 # flag lifecycle and alerts
    │   ├── planning.py              # planned items, minimums, outlier decisions, proposals
    │   ├── scenarios.py             # scenario CRUD and comparison
    │   ├── accuracy.py              # checkpoints and measurement
    │   └── public.py                # six_month_position(), balance_projection(), year_end_savings()
    ├── infrastructure/              # models, repositories, migrations (RLS, triggers), Celery tasks,
    │   │                            # source adapters implementing the ports
    │   └── adapters/                # one thin adapter per source module's application interface
    └── api/                         # DRF views, serializers, URL routes

backend/tests/
├── unit/forecast/                   # domain with fakes
├── property/forecast/               # engine invariants (R18)
├── integration/forecast/            # PostgreSQL: RLS, constraints, retention, tasks
├── contract/                        # schemathesis against contracts/openapi.yaml
├── isolation/                       # cross-tenant and cross-member access for every endpoint
├── performance/                     # engine, overview, scenario and refresh timings (SC-005, SC-008)
└── acceptance/forecast/             # replay: SC-001..SC-004, planted 03-Oct-2026 style shortfall

frontend/src/
├── app/forecast/                    # overview, balances, items, flags, disposable-income,
│                                    # scenarios, scenarios/[id], accuracy, assumptions, settings
└── components/forecast/             # ProjectionChart (new); FlagCard, HorizonCards,
                                     # AssumptionsList, ScenarioCompare (compositions)

tests/fixtures/anonymised/f11/       # 12 months of history, planted shortfall, late salary, outliers
```

**Structure Decision**: The F01 web-application layout with one new backend module `forecast`. The
constitution lists `reporting` as a module name; forecast is a separate bounded context because it owns
plans (planned items, scenarios) and run history, which reporting does not.

## Post-Design Constitution Re-check

The Phase 1 artifacts were checked again against Principles I–XII:

- **data-model.md**: no table holds a ledger fact; `forecast_run`, `projected_*` and `balance_flag`
  are derived and may be pruned (R13); `accuracy_record` is append-only; every table has `tenant_id`
  and RLS; every money column is `NUMERIC`; no float.
- **contracts/openapi.yaml**: every forecast schema carries `label: projection`; no endpoint writes to
  the ledger or moves money; the only writes are plans (planned items, scenarios, minimums, outlier
  decisions, settings) and the confirm or dismiss of a salary proposal; creating POSTs take an
  Idempotency-Key; cursor pagination; problem details.
- **quickstart.md**: covers the non-negotiable scenarios: balance identity, determinism, planted
  shortfall flagged at least 7 days ahead, scenario isolation, back-test, assumptions, isolation and
  the coverage gate.

Result: **Pass**, with no new deviations.

## Complexity Tracking

No violations to justify.


## Follow-ups recorded (T133)

- When F07 or another feature adds a general chart component, `ProjectionChart` becomes a thin variant of it, keeping the dashed projection line, range band and table view (Q9).
- A shared holiday calendar is a later shared reference dataset. It replaces the weekend-and-second/fourth-Saturday rule in `backend/pfm/forecast/domain/calendar.py` (Q5).
