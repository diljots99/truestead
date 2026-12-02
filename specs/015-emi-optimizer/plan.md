# Implementation Plan: EMI Optimizer

**Branch**: `015-emi-optimizer` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/015-emi-optimizer/spec.md`

**Numbering note**: this is F13 in the catalogue. The spec's "F05 Loans, F19 Credit cards, F08 Goals,
F07 Liquidity, F10 Bills, F11 Forecast, F12 Health, F14 Tax" are the catalogue numbers of spec
directories `007-loan-management`, `006-credit-cards`, `014-financial-goals`, `010-net-worth-dashboard`,
`008-bills-obligations`, `012-cash-flow-forecast`, `013-financial-health-score` and `016-tax-planner`.
This plan uses catalogue numbers in prose and the module names below in code.

## Summary

F13 answers "which loan should I prepay first, and how much can I safely prepay?". It computes safe
prepayment capacity (money available, minus the emergency reserve, minus dues in 30 days, bounded by
the 90-day low-path forecast), the true cost of every loan and card balance after tax benefits and
prepayment charges, and compares strategies (avalanche, snowball, the owner's order, and mixed
strategies) scored on five objectives. The owner ranks the objectives, the optimizer proposes the
best-fitting strategy with its trade-offs, the owner adjusts it, and saves it as a plan whose progress
follows the prepayments recorded in F05. Nothing is paid or changed by the platform (Principle VI).

The approach (see [research.md](research.md)):

- A **new module `pfm.optimizer`** (bounded context "prepayment guidance"). It owns only its own
  tables (saved analyses, plans, interim tax inputs, settings). Every upstream fact arrives through a
  **port** (a Python protocol) implemented by an adapter that calls the owning module's public
  `application` interface. Ports for features not yet built have an **owner-entered fallback**, so F13
  can be built and tested before F05, F07, F08, F11 and F14 exist (R2).
- **The engine is a pure function.** `evaluate(InputSnapshot) -> Result` in plain-Python domain code,
  all `Decimal`, no clock, no I/O, no randomness. An analysis is reproducible because the full
  `InputSnapshot` (every upstream figure it used) is stored with the result, along with the engine
  version (R1, R12).
- **No duplicated loan arithmetic (DRY, FR-009).** Per-loan amortisation, charges and the
  reduce-EMI/reduce-tenure outcomes come from F05's pure part-payment function, called through the
  `LoanSimulator` port. The optimizer adds only what F05 does not have: allocation across loans,
  tax effect per financial year, strategy search and scoring (R3).
- **Capacity is closed-form** (R4): the forecast bound is `min` over the 90-day low path of
  `balance − minimum`, so there is no search and the limiting date is a by-product.
- **Effective cost is per financial year, not a flat rate** (R5): the tax benefit is applied to each
  year's interest within the deduction limit, so the 5.95% / 8.50% cases in the spec fall out of the
  same code.
- **Strategies** are a deterministic candidate set scored on five objectives; the owner's ranking is
  turned into weights by a documented rule, and the proposal is the highest weighted score with a
  fixed tie-break (R6–R8).
- **Editing is stateless**: `POST /optimizer/evaluations` recomputes any allocation immediately;
  `POST /optimizer/analyses` stores a snapshot; plans reference an analysis and derive progress from
  F05 on read (R10, R11).
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01 to F03.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, Celery 5 and Redis 7 (only for the optional
  plan-progress refresh and F10 reminder sync; the interactive path is synchronous). **No new
  dependency.**
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js (display only), the Truestead design system. **No new dependency.**

**Storage**: PostgreSQL 17 with `NUMERIC` money and row-level security on every tenant table.
Analysis snapshots and results are stored as `jsonb` **documents of decimal strings** (a saved
computation record, not a source of facts; see R12 and the data model). No object storage, no search
index.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (allocation and
determinism properties, parity with the F05 function), Testcontainers-Postgres, schemathesis,
import-linter; Vitest with Testing Library and Playwright with axe (frontend).

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as F01.

**Performance Goals** (from the success criteria):
- Capacity and the ranked recommendation visible within 30 s of opening the screen (SC-005). The
  design target is a first meaningful screen in under 2 s with 10 loans.
- `POST /optimizer/evaluations` (one allocation edit, live update): p95 under 300 ms for up to 10
  loans over 30-year tenures (FR-010b "immediately"). Full strategy comparison for a lump sum: under
  1.5 s for up to 10 loans, with per-loan results memoised by `(loan, amount, option)` (R8).
- Monthly-extra comparison: under 3 s for up to 8 loans over a 30-year horizon.

**Constraints**:
- No float anywhere in a money, rate or tax path (Principle II); lint rule applies to the module.
- Same inputs give byte-identical results (SC-006): no wall-clock reads in the engine, canonical
  ordering and rounding documented in R12.
- No payment, link to a payment, or change to any other record (FR-016): the module has no write
  path to any other module other than F10 reminders requested by an explicit owner action on a plan.
- No analysis leaves the platform (FR-018): no outbound calls; analyses are excluded from any AI
  provider context unless the F21 opt-in covers them.
- 100% line and branch coverage. OWASP ASVS Level 2.

**Scale/Scope**: One household; up to about 12 loans and card balances; tens of saved analyses a
year; a handful of plans. Four frontend routes (optimizer workbench, plan detail, saved analyses,
optimizer settings).

**Dependencies on other features** (all consumed through ports, R2):

| Port | Owner feature (catalogue / dir) | Status today | Fallback until built |
|---|---|---|---|
| `LoanSimulator`, `LoanBook` | F05 `007-loan-management` | spec only | none in production: F13 cannot give per-loan results without F05, so it ships behind F05 and is developed and tested against the contract fake (decision Q1: F05 adds the simulator, see T091 in tasks.md); with no adapter the screen shows "Loans are not available yet" |
| `CardBalances` | F19 `006-credit-cards` | spec only | cards are omitted and the screen says so |
| `EmergencyTarget`, `GrowthRates` | F08 `014-financial-goals` | spec only | owner enters target (method shown); owner enters alternative return |
| `LiquidityTiers` | F07 `010-net-worth-dashboard` | spec only | owner-entered balances per tier, shown as such |
| `DueAmounts` | F10 `008-bills-obligations` | spec only | F01 expected recurring entries for 30 days |
| `ForecastLowPath` | F11 `012-cash-flow-forecast` | spec only | 90-day bound is shown as "not checked" and capacity is labelled "before forecast check" |
| `DebtHealth` | F12 `013-financial-health-score` | spec only | effect on debt component shown as unknown |
| `TaxContext` | F14 `016-tax-planner` | spec only | `optimizer_tax_input` (owner-entered regime and marginal rate) and a small versioned limits file |

## Requirements coverage

| Requirements | Where it is designed |
|---|---|
| FR-001, FR-002 capacity, breach display | R4; `CapacityResult`; `GET /optimizer/capacity`; `Evaluation.breach` |
| FR-003 loan cost profile, eligibility | R3, R5; `LoanCostProfile`; `GET /optimizer/loan-costs` |
| FR-004, FR-005 tax effect, 80C | R5, R9; `TaxContext` port; `optimizer_tax_input` |
| FR-006 net saving per ₹1 | R5, R6 |
| FR-007, FR-008 strategies and restrictions | R6, R7 |
| FR-009 parity with F05 | R3; parity property test |
| FR-010, FR-010a scoring, ranking, proposal | R7, R8 |
| FR-010b adjust and save as plan | R10, R11; `/optimizer/evaluations`, `/optimizer/plans` |
| FR-011 reduce EMI vs tenure, F11 and F12 effects | R3, R9 |
| FR-012 alternative return | R9; `AlternativeReturn` |
| FR-013 monthly-extra mode | R10 |
| FR-014, FR-015 inputs listed, reproducible, saved vs current | R12; `OptimizerAnalysis` |
| FR-016 guidance only | R13; no payment fields, no write ports |
| FR-017 stale and unknown inputs | R14 |
| FR-018 isolation, no external services | R15; RLS; isolation tests |

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F13 complies | Result |
|---|---|---|
| I. Single source of truth | The optimizer stores no loan, balance, rate or tax fact of its own; it reads them through ports and stores only a **snapshot inside a saved analysis**, labelled as a record of what was used then. The one exception is the interim owner-entered tax input, which has a single home (`optimizer_tax_input`) until F14 owns it, and then migrates. Unknown inputs stay unknown (tax rate, 80C room, share of a joint loan, forecast) and are shown as gaps, never as zero. Economic responsibility share is used by default (F05 supplies it), legal holder noted (R14). | Pass |
| II. Facts accurate and provable | All arithmetic is `Decimal`; intermediate interest at full precision, INR rounded half-up at documented boundaries (R12). Every figure on screen carries its source (F05 loan state at date, F11 low path, tax rule version) and a status (Derived, or Unknown). Each result is reproducible from the stored snapshot. Single-loan figures equal F05's function by construction and by parity test. | Pass |
| III. Evidence-first ingestion | Not applicable: no ingestion. Charges and restrictions come from F05 records entered from loan agreements (spec assumption). | Pass (n/a) |
| IV. Categorise, budgets, goals | Uses F08's emergency target and growth rates; never counts a plan as a balance. A prepayment plan is labelled a plan, and "progress" counts only prepayments actually recorded in F05. Projections state assumptions. | Pass |
| V. Works, easy to use | Capacity and the recommendation are the first things on screen (SC-005); live edits; plain-language trade-offs; "Unknown" with a reason for every gap; no silent failure when an upstream port is unavailable (the affected figure shows as unavailable with the reason, and analysis continues where it can). | Pass |
| VI. Guidance, never action (primary) | Every result is labelled guidance and lists assumptions, trade-offs (liquidity and reserve, charges, tax, opportunity cost) and inputs. Reproducible. No payment button or link; the module has no write port to loans, cards, ledger or accounts. The only outward effect is the F10 reminder for a plan's monthly extra, created when the owner saves the plan (an explicit owner action, FR-010b) and removable by the owner. | Pass |
| VII. Modular monolith | New module `pfm.optimizer` with four layers. It imports only `pfm.common`, `pfm.audit.application`, `pfm.identity.application`, and the **public application interfaces** of loans, cards, goals, dashboard, forecast, bills, tax and health, each behind a port in `optimizer.application.ports`. Domain code (engine, strategies, scoring, tax effect, capacity) is plain Python and imports nothing outside `common`. import-linter contracts added: the domain layer imports no Django or other module; no module imports `optimizer` internals. | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) is written before the UI; reuses F01 `Problem`, `Cursor`, `Idempotency-Key`. Money uses F01's `Money` object (decimal string plus ISO 4217 currency, INR); rates and ratios are decimal strings; the contract defines `Rate` for non-money decimals. Evaluation is `POST` but safe and idempotent by nature (no creation), so takes no key; creating POSTs (save analysis, create plan) take one. | Pass |
| IX. Test-proven correctness | Test-first for capacity, tax effect, allocation and scoring. Hypothesis: allocation never exceeds amount or a loan's closing amount; determinism; parity with the F05 function; monotone interest saved in amount; avalanche allocation order equals sort order. Hand-computed golden cases from the spec (capacity ₹2,00,310; 5.95%; 2.36% charge; 0.87 pp). Real PostgreSQL integration, contract, isolation and module-boundary tests. 100% line and branch. | Pass |
| X. Security and privacy | Analyses are household-scoped, tenant-isolated, RLS, audited (create, save, plan changes, tax-input change). No external service sees them. Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every table; per-tenant settings; the deduction-limit file is shared, versioned reference data. No global state; the engine is pure. | Pass |
| XII. UI and brand | No new component (R16): composed from Table, Card, Badge, Select, Input, IconButton, Alert, Money, FactStatusBadge, Freshness line and Empty State. Status by icon and word. Money formatted ₹1,23,450.00; unknowns "Unknown". Playwright with axe in light and dark mode. | Pass |
| Money & Ledger Rules | Decimal only; `NUMERIC(19,4)` for stored money; rates `NUMERIC(9,6)`; JSON snapshots carry decimal strings only, checked by a test that scans stored documents for numeric floats. No posting; the module writes no journal entry. | Pass |
| Technology stack | Mandated stack; no new dependency. | Pass |

**Gate result**: Pass. No Complexity Tracking item.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| Another household reads or edits analyses or plans | Fail-closed tenant managers, RLS, object-level checks, isolation test per endpoint (SC-007) |
| A member sees loans they are not allowed to see through the optimizer | The `LoanBook` port returns only loans visible to the requesting user under F05/F01 visibility; the optimizer never queries loans itself; test per role |
| Recommendation used as if it were advice or an action | "Guidance" label on every screen and response (`disclaimer` field), no payment affordance, no write ports; contract test asserts no payment-like field or link |
| Tampered request alters the stored result | Results are computed server-side from the stored snapshot; clients cannot post a result, only inputs; saved analysis rows are append-only (trigger) |
| Stale or wrong upstream data silently drives a recommendation | Staleness and unknown flags are part of the result (R14); a result built on stale data says so on the first line |
| Sensitive data leaks through logs or notifications | No loan numbers or account numbers are stored (loan ids only); logs carry ids; F10 reminders carry minimal content per Principle X |
| Replay or double-save | Idempotency-Key on save and plan creation |
| Injection through free-text names or notes | Plan name and note are plain text, length-limited, escaped on render |
| Residual risk | Snapshots contain loan outstanding and rates (financial data) in `jsonb`; same sensitivity as ledger data, protected by the same RLS and database encryption at rest; no field-level encryption because they hold no identifiers |

## Project Structure

### Documentation (this feature)

```text
specs/015-emi-optimizer/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R17
├── data-model.md        # Phase 1: tables, value objects, state transitions
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   └── openapi.yaml     # Phase 1: /api/v1 optimizer contract
├── checklists/
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
└── optimizer/                              # NEW module
    ├── domain/                             # plain Python; imports only pfm.common (money, rounding)
    │   ├── model.py                        # InputSnapshot, LoanState, Result and value objects (frozen dataclasses)
    │   ├── capacity.py                     # capacity parts and forecast bound
    │   ├── tax_effect.py                   # per-FY deduction-limited tax benefit, effective rate
    │   ├── cost.py                         # LoanCostProfile, net saving per ₹1, eligibility
    │   ├── allocate.py                     # fill rules for a given order and option policy
    │   ├── strategies.py                   # avalanche, snowball, owner order, mixed candidate generator
    │   ├── monthly.py                      # monthly-extra month-by-month run with rollover
    │   ├── scoring.py                      # five objectives, normalisation, rank-to-weight, proposal
    │   ├── opportunity.py                  # alternative return and difference in percentage points
    │   ├── diff.py                         # saved snapshot vs current snapshot differences
    │   ├── engine.py                       # evaluate(snapshot, request) -> Result; ENGINE_VERSION
    │   └── reference/tax_limits_v1.json    # interim 24(b) and related limits, versioned
    ├── application/
    │   ├── ports.py                        # LoanSimulator, LoanBook, CardBalances, EmergencyTarget, GrowthRates,
    │   │                                   #   LiquidityTiers, DueAmounts, ForecastLowPath, DebtHealth, TaxContext, Reminders
    │   ├── snapshot.py                     # builds InputSnapshot from ports (the only place that reads upstream)
    │   ├── capacity.py, costs.py           # use cases for the two read screens
    │   ├── evaluate.py                     # stateless evaluation use case
    │   ├── analyses.py                     # save, list, get, recompute-and-diff
    │   ├── plans.py                        # create, adjust, progress (derived from F05), abandon, reminders
    │   └── settings.py                     # interim tax input, default objective ranking, alternative-return override
    ├── infrastructure/
    │   ├── models.py, migrations/          # tables, append-only trigger, RLS
    │   ├── adapters/                       # one adapter per port, each calling the owner module's public application layer
    │   ├── fallbacks.py                    # owner-entered fallbacks for ports whose feature is not built
    │   ├── tasks.py                        # plan progress refresh, reminder sync
    │   └── management/commands/            # load_f13_fixtures
    └── api/
        └── views.py, serializers.py, urls.py

backend/tests/
├── unit/optimizer/                         # domain with fakes
├── property/optimizer/                     # allocation, determinism, parity, monotonicity
├── integration/optimizer/                  # PostgreSQL, adapters against real upstream modules when present
├── contract/                               # schemathesis against contracts/openapi.yaml
├── isolation/                              # cross-household and cross-member
└── acceptance/optimizer/                   # SC-001 to SC-007, hand-computed golden cases

frontend/src/
├── app/optimizer/                          # workbench (capacity, costs, strategies), plans/[id], analyses, settings
└── components/optimizer/                   # compositions only: CapacityBreakdown, LoanCostTable, StrategyCompare,
                                            #   ObjectiveRanking, AllocationEditor, TradeOffList, AssumptionsPanel

tests/fixtures/anonymised/f13/              # synthetic four-loan household and expected results
```

**Structure Decision**: The F01 web-application layout. A separate module because the optimizer
reads from eight others and writes to none; putting it inside `loans` would invert the dependency
(loans would import cards, goals, forecast and tax), and F05's spec itself places this question out
of its scope (R1).

## Decisions on open questions (all resolved 2 Dec 2026)

These were not settled by the spec. Each row states the plan default; on 2 Dec 2026 the owner accepted the
plan default for every question, Q1–Q13, so all are resolved and none blocks implementation. Full discussion is in [research.md](research.md) R17.

| # | Question | Decision (the plan default) | Status |
|---|---|---|---|
| Q1 | Does F05 expose a **pure, multi-prepayment simulation** (several lump sums and monthly extras on one loan, with charges, per option) or only a single-amount calculator? | Plan assumes `LoanSimulator.simulate(loan, prepayments, option)`; if only single-amount exists, F05's plan must add this function (the optimizer will not re-implement amortisation) | Resolved. Owner decision 2 Dec 2026: accept plan default |
| Q2 | **Capacity: cash out includes the prepayment charge?** Spec says the charge is subtracted from interest saved but does not say whether capacity must also cover it | Cash needed = principal prepaid + charge; the default amount is the largest principal whose cash needed fits capacity | Resolved. Owner decision 2 Dec 2026: accept plan default |
| Q3 | **Avalanche order**: by highest effective rate, or by highest net saving per ₹1 over remaining tenure (FR-007)? These differ when tenures differ | Net saving per ₹1 (FR-007), effective rate as tie-break; both columns shown | Resolved. Owner decision 2 Dec 2026: accept plan default |
| Q4 | **Marginal tax rate with cess**: spec example (30% gives 5.95%) ignores the 4% cess | Use the rate as supplied by F14 or the owner, no cess added; label states "rate used" | Resolved. Owner decision 2 Dec 2026: accept plan default |
| Q5 | **Whose rate and limit** when a joint loan or several members: marginal rate per person | Per person (`optimizer_tax_input.person_id`), loan benefit uses each borrower's share; unknown share gives nominal rate and a note (spec edge case) | Resolved. Owner decision 2 Dec 2026: accept plan default |
| Q6 | **Alternative return tax**: spec says "after tax at the owner's marginal rate", which overstates tax on equity funds and understates it on tax-free assets | Apply the marginal rate to the whole return as the spec says; each asset type may carry a tax treatment flag later | Resolved. Owner decision 2 Dec 2026: accept plan default |
| Q7 | **Source accounts** for the prepayment and the forecast bound: which accounts are drawn on, and how "accessible with notice" money (FDs) enters the 90-day low path | Aggregate over the chosen source accounts (default all available-now accounts); notice-tier money counts from its notice date and its penalty is shown | Resolved. Owner decision 2 Dec 2026: accept plan default |
| Q8 | **Revolving card balances**: interest horizon when no repayment plan is known | Horizon of 12 months at the card's rate, clearly labelled; owner may enter the planned monthly payment | Resolved. Owner decision 2 Dec 2026: accept plan default |
| Q9 | **"Liquidity kept" objective** definition for scoring | Cash left in selected accounts after the prepayment, minus the emergency target, as a fraction of the capacity; plus minimum 90-day low-path headroom | Resolved. Owner decision 2 Dec 2026: accept plan default |
| Q10 | **Rank-to-weight rule** for the five objectives | Rank-order centroid weights (0.457, 0.257, 0.157, 0.090, 0.040); owner may instead enter weights directly | Resolved. Owner decision 2 Dec 2026: accept plan default |
| Q11 | **Interim tax limits ownership** before F14: is the 24(b) limit file shipped by F13 and migrated to F14 later? | Yes, `reference/tax_limits_v1.json` owned by F13 until F14 takes it over | Resolved. Owner decision 2 Dec 2026: accept plan default |
| Q13 | **Reminder default** (follows FR-010b): extras MUST appear as F10 reminders, so `remind` defaults on for plans with a monthly extra, with an owner off switch | Default on | Resolved. Owner decision 2 Dec 2026: accept plan default |
| Q12 | **Do saved plans stay active** after the owner pays part but not the planned order, or do they re-plan? | Progress is shown per planned item (done, partly done, not done, different loan); nothing is re-planned automatically | Resolved. Owner decision 2 Dec 2026: accept plan default |

## Post-Design Constitution Re-check

The Phase 1 artifacts were checked again against Principles I–XII:

- **data-model.md**: every table has `tenant_id` and RLS; saved analyses are append-only by trigger;
  no table stores a loan fact except inside a saved snapshot; JSON documents carry decimal strings
  only; unknown values are explicit `null` with a reason code; no payment-related columns.
- **contracts/openapi.yaml**: money and rates are decimal strings; `disclaimer` and `assumptions` on
  every result; no payment link or field; creating POSTs take Idempotency-Key; cursor pagination;
  problem details; no endpoint writes to another module's records.
- **quickstart.md**: covers capacity (golden ₹2,00,310 and the forecast reduction), effective rates,
  charge handling, strategy comparison and parity, objective ranking, plans and progress,
  reproducibility, stale data, isolation and the no-payment check.

Result: **Pass**. Complexity Tracking is empty.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| None | | |
