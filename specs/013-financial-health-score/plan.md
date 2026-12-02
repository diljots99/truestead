# Implementation Plan: Financial Health Score

**Branch**: `013-financial-health-score` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/013-financial-health-score/spec.md`

## Summary

The health score is a 0–100 number built from four transparent components (savings, debt, liquidity,
investments) plus four optional ones (credit utilisation, insurance cover, credit score, goal
progress). Each component shows inputs, metric, band mapping, weight and contribution. Unknown inputs
are unknown, never zero; the score is then partial, or absent below 50% known weight.

The approach (see [research.md](research.md)):

- A new `pfm.health` module (domain, application, infrastructure, api). It owns score settings
  (weights and bands) and score snapshots. It owns **no financial facts**: every input comes from the
  public application interface of the module that owns it, through small ports declared in
  `pfm.health.application.ports` (R2).
- All scoring is a pure-Python domain service on `Decimal`: piecewise-linear band mapping, weighted
  sum, partial-score scaling, gap-to-next-band arithmetic and change attribution. No database, no
  clock, no I/O, so SC-001, SC-003, SC-004 and SC-006 are provable by unit and property tests (R3–R6).
- Settings are append-only **versions** (weights and band points per component). Every snapshot
  records the version it used, so "settings in force at the time" and "current settings" are both
  answerable and reproducible (R7).
- A score is computed on read from the ports for any as-of date. Month-end **snapshots** (score,
  component results, input rows and a facts hash) are persisted by a Celery job and lazily on first
  view, so history is cheap and a later recomputation can detect that facts changed and flag it (R8).
- Change explanations split the rounded score change across components with the F01 largest-remainder
  allocator, so they sum exactly (R6).
- The contract comes first: [contracts/openapi.yaml](contracts/openapi.yaml).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, Celery 5 and Redis 7 (month-end snapshots). No
  new third-party dependency.
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js (display only), and the Truestead design system. Charts use the design system's chart
  pattern (R12).

**Storage**: PostgreSQL 17, `NUMERIC` for every metric, score, weight and input value, row-level
security on every tenant table. No shared reference tables (default bands live in code as versioned
domain constants, R7).

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (band mapping,
weights, partial scaling, attribution), Testcontainers-Postgres, schemathesis, import-linter; Vitest
with Testing Library and Playwright with axe (frontend).

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals**:
- Current score with all components in under 1 s (ports return aggregates, not rows; R2).
- 12-month history from persisted snapshots in under 500 ms; a never-computed month is computed on
  demand in under 2 s each and persisted.
- Settings save with immediate recompute in under 1 s.
- SC-005: owner names the weakest component and why within 30 seconds (the screen leads with the
  lowest-contribution component and its gap).

**Constraints**:
- Exact decimal arithmetic; no floats anywhere, including band interpolation.
- No financial fact is stored here except point-in-time evidence in snapshots (R8).
- No advice: gap statements are arithmetic only, and a lint test rejects verbs of action in generated
  gap text (R9).
- Score data never leaves the platform (FR-018); the F18 assistant reads it through the public API only.
- 100% coverage gate; OWASP ASVS Level 2.

**Scale/Scope**: One household, up to about 8 members' scopes, 2 bases, 8 components; 12–60 monthly
snapshots per scope; settings changed a few times a year.

**Dependencies on other features** (spec says "F07, F05, F19…"; directory numbers differ, see R1):

| Input | Provider feature (directory) | Needed for |
|---|---|---|
| Income, expenses, net savings, liquidity tiers, total assets, scope and basis | Net worth dashboard (`010`) | savings, liquidity, investments |
| Monthly EMIs (loans) | Loan management (`007`) | debt, liquidity |
| Card EMIs, overall utilisation | Credit cards (`006`) | debt, liquidity, utilisation |
| Investments at market value (incl. retirement, gold) | Investment portfolio (`009`) | investments |
| Essential categories, essential spending (the owner's marking of essential categories, FR-003, is built in `005`) | Categorisation and budgets (`005`) | liquidity |
| Reconciliation freshness | Account management (`002`, built) | stale marking |
| Cover and targets | Insurance manager (`018`) | optional insurance |
| Latest bureau score | Credit score tracking (`020`) | optional credit score |
| Active goals and on-track status | Financial goals (`014`) | optional goal progress |

Only `002` exists as code today. The other providers are specified but not planned or built.
`/speckit-tasks` must order F013 after `010`, and each optional component after its provider. Until a
provider exists, its port returns `Unknown(reason="not available yet")` (R2), so the module can be
built and tested end to end with fakes.

Decisions and the one open question (Q14) are recorded in the next section; none blocks implementation.

## Open Questions and Decisions

Q1–Q13 and Q15 are resolved (owner decision 2 Dec 2026: accept the plan defaults). Q14 is still open:
the owner has not answered it, and the plan's default (no re-record action) stands until they do.

| # | Question | Working default in this plan |
|---|---|---|
| Q1 | *Resolved:* the spec now carries a cross-reference note mapping catalogue F-codes to directory numbers (spec.md, "Cross-reference note"). | Mapping as in the dependency table above |
| Q2 | *Resolved. Owner decision 2 Dec 2026: accept plan default.* **Essential-category marking** is listed as a key entity here and shared with goals (`014`). Which module owns it? | Owned by categorisation (`005`) as a category attribute; health and goals read it through a port. Health stores nothing. |
| Q3 | *Resolved. Owner decision 2 Dec 2026: accept plan default.* **Averaging window for the current (month-to-date) score.** The 3-month average and 6-month essential average: do they include the partial current month? | No. Flows use the last 3 (essential: 6) **completed** months before the as-of date; positions (liquidity, investments) use the as-of date. MTD label shows the window |
| Q4 | *Resolved. Owner decision 2 Dec 2026: accept plan default.* **Debt-service ratio** with a 3-month average: average of actual EMIs paid, or current scheduled EMIs? The liquidity example uses current EMIs. | Debt: sum of EMIs due in the 3 completed months ÷ sum of income in the same months. Liquidity: current monthly EMIs (as the spec's example) |
| Q5 | *Resolved. Owner decision 2 Dec 2026: accept plan default.* **Credit score for household scope**: F20 holds a score per person. Which person's score counts at household scope? | The owner's. Member scope uses that member's |
| Q6 | *Resolved. Owner decision 2 Dec 2026: accept plan default.* **Insurance targets**: does `018` store life and health cover targets? The spec says "unknown when no targets are set". | Assumed yes (per-person targets chosen by the owner). Otherwise the component stays permanently unknown |
| Q7 | *Resolved. Owner decision 2 Dec 2026: accept plan default.* **Who can change settings, and what do members see?** Settings are per household. | Owner edits; members read the settings in force. A member sees only the score of their own scope (the dashboard's rule) |
| Q8 | *Resolved. Owner decision 2 Dec 2026: accept plan default.* **Which scope and basis combinations are persisted at month-end?** | Household and each member, responsibility basis, by the month-end job. The legal basis and any other combination are persisted lazily on first view |
| Q9 | *Resolved. Owner decision 2 Dec 2026: accept plan default.* **Rounding of component scores.** Spec shows 1 decimal (87.5, 81.8) and the total as a whole number computed from unrounded values (partial example: 77.5 → 78). | Compute unrounded; show components to 1 decimal and total to 0 decimals; contributions to 1 decimal reconciled by largest-remainder so they sum to the unrounded total's displayed rounding |
| Q10 | *Resolved. Owner decision 2 Dec 2026: accept plan default.* **Credit score outside 300–900** (bureau scales): "mapped proportionally" to what range? | Proportional map from the bureau's stated min–max to 300–900; F20 must supply the range, otherwise unknown |
| Q11 | *Resolved. Owner decision 2 Dec 2026: accept plan default.* **Goal progress "on track or ahead"**: is this a status F08 (`014`) exposes? | Assumed (`on_track`, `ahead`, `behind`, `unknown`). Goals with unknown status are excluded from the count and listed |
| Q12 | *Resolved. Owner decision 2 Dec 2026: accept plan default.* **Band edits validity**: may the owner reorder or make a band non-monotonic (for example liquidity score falling as months rise)? | Refused: thresholds strictly increasing, scores within 0–100 and monotonic in the component's stated direction |
| Q13 | *Resolved. Owner decision 2 Dec 2026: accept plan default.* **Investment gap**: the spec's gap needs a stated assumption. Does extra investment come from outside the asset base (total assets also rise) or from converting other assets? | Converting other assets: "with total assets unchanged"; the statement says so |
| Q14 | **Re-recording a changed past month.** The spec only requires flagging changed facts (FR-014). The first design offered a re-record action; it conflicted with append-only snapshots and is not in the spec. | Not offered: the stored snapshot stays the record of what was shown, and a changed month is returned fresh and flagged. Add later only if the owner asks |
| Q15 | *Resolved. Owner decision 2 Dec 2026: accept plan default.* **Month-to-date persistence.** | Never persisted; only month-end snapshots are stored (data-model, Snapshot) |

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F013 complies | Result |
|---|---|---|
| I. Single source of truth | The module holds no financial fact. Inputs are read from their owning modules for the as-of date; unknown stays unknown (R2, R5). Snapshot inputs are point-in-time evidence for reproducibility, never read as current values (R8). Scope and ownership basis follow the dashboard (economic responsibility by default, legal view available, items in others' names marked) | Pass |
| II. Facts accurate and provable | Exact `Decimal` and `NUMERIC`; every input row carries source, as-of date and fact status (Verified, Derived, Inferred or Unknown); a facts hash makes changed facts detectable (R8). Money is never float | Pass |
| III. Evidence-first ingestion | Not applicable: this feature ingests nothing. Staleness of upstream accounts is surfaced from reconciliation freshness | Pass (scope) |
| IV. Categorise, budgets and goals | Essential spending relies on categories marked essential; uncategorised amounts are reported as an input caveat rather than hidden. Goal progress is read from real balances, not projections | Pass |
| V. Works, easy to use | Score, weakest component and gap on the first screen; settings recompute immediately; partial and unknown states explained in plain words. Settings save is atomic | Pass |
| VI. Guidance never acts | Primary principle. Components, weights, inputs and unknowns are always shown; scores labelled guidance, not advice (FR-017); gap statements are arithmetic with no action, product or payment, enforced by a template and a test (R9). No write to any financial record | Pass |
| VII. Modular monolith | New `pfm.health` with four layers; uses only other modules' `application` interfaces through ports; import-linter contract forbids importing their models. Score logic in a pure domain layer; views and tasks are thin adapters | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) first; reuses F01 Money, Problem, Cursor and Idempotency-Key; frontend uses the generated client | Pass |
| IX. Test-proven correctness | Test-first for scoring maths. Hypothesis: band mapping is monotonic and within 0–100; weights sum to 100; partial scaling preserves proportions; attribution sums exactly; recompute is idempotent. Integration on real PostgreSQL (RLS, append-only triggers); contract, isolation, boundary tests; 100% line and branch | Pass |
| X. Security and privacy | Per-household RLS and object-level checks; no external calls; no score data in logs beyond ids; audit on every settings change (R7); threat assessment below | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every table; settings per tenant; defaults are code constants, not tenant config | Pass |
| XII. UI and brand | Composed from inventory components (Card, Table, Badge, Tabs, Drawer, Alert, Empty State, Money, FactStatusBadge, Freshness line). One new component, `ScoreGauge`, with a written reason and all eight states (R12). Colour never the only signal; axe in light and dark | Pass |
| Money and ledger rules | `NUMERIC(19,4)` money, `NUMERIC(14,6)` metrics, `NUMERIC(9,4)` scores and weights; `ROUND_HALF_UP` at the named display boundaries only | Pass |
| Technology stack | Mandated stack only | Pass |

**Gate result**: Pass. No violations; Complexity Tracking is empty.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| A member reads the household score or a scope they may not see | Scope and basis resolved server-side through the dashboard port's visibility rules; a member requesting another scope gets 403; isolation and permission tests |
| Cross-household access to scores or settings | Fail-closed tenant managers, RLS on every table, isolation test on every endpoint (SC-007) |
| Weights or bands tampered silently | Append-only versions, audit record with before and after, owner-only writes, optimistic `If-Match` on the current version |
| Score data sent to an external service | No outbound calls from the module; the assistant (`021`) reaches it only through the read-only public API, subject to its own opt-in |
| Disclosure of inputs through logs or errors | Logs carry ids and statuses only; problem details never echo input amounts |
| Misleading output (unknown shown as zero, advice in gap text) | Domain type forbids a score for an unknown component; gap text built from fixed templates; tests for SC-002 and SC-006 |
| Stale or changed facts presented as reproducible | Facts hash comparison flags changed periods (FR-014) |

## Project Structure

### Documentation (this feature)

```text
specs/013-financial-health-score/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R14
├── data-model.md        # Phase 1: tables, rules, scoring definitions
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   └── openapi.yaml     # Phase 1: /api/v1/health-score contract (reuses F01 components)
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
└── health/                          # NEW module
    ├── domain/                      # pure Python: bands, components, scoring, partial scaling, gaps, attribution, defaults
    ├── application/                 # compute_score, history, explain_change, settings, snapshot_month_end
    │   └── ports.py                 # input ports (income, EMIs, tiers, investments, essential spend, cover, goals…)
    ├── infrastructure/              # models, repositories, migrations (RLS, append-only triggers), Celery task,
    │                                #   adapters implementing ports by calling other modules' application layers
    └── api/                         # DRF views, serializers, URL routes

backend/tests/
├── unit/health/                     # scoring maths with fake ports
├── property/health/                 # monotonicity, weights, scaling, attribution, idempotence
├── integration/health/              # PostgreSQL: RLS, append-only, snapshots, facts hash
├── contract/                        # schemathesis against contracts/openapi.yaml
├── isolation/                       # cross-tenant and cross-member access
└── acceptance/health/               # spec worked examples: 83, 78 partial, no score below 50%

frontend/src/
├── app/health-score/                # overview, [component], history, settings
└── components/health/               # ScoreGauge, ComponentCard, BandEditor, ChangeExplanation, GapLine

tests/fixtures/anonymised/f13/       # seeded figures for the spec's worked examples
```

**Structure Decision**: The F01 web-application layout with one new backend module `health`. The
dashboard (`010`) shows a score tile by calling `health.application` (summary), never the reverse
(research R2). The module is not named `reporting` because it has its own settings and snapshots and
`011` reports will read it, not own it.

## Post-Design Constitution Re-check

- **data-model.md**: every table has `tenant_id` and RLS; settings versions, snapshots, component
  results and input rows are append-only; all numeric columns are `NUMERIC`; no live balance stored.
- **contracts/openapi.yaml**: decimal-string money with currency, percentages and ratios as decimal
  strings; `Idempotency-Key` on settings writes; cursor pagination on history; problem details; no
  endpoint writes to any financial record; no delete of versions or snapshots.
- **quickstart.md**: covers hand-computation match, unknown-not-zero, partial and no-score states,
  settings validation and reset, reproducibility and changed-facts flag, exact change attribution,
  gap statements, isolation, and the coverage gate.

Result: **Pass**, with no new deviations.

## Complexity Tracking

No violations to justify.
