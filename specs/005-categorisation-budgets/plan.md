# Implementation Plan: Categorisation & Budgets

**Branch**: `005-categorisation-budgets` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/005-categorisation-budgets/spec.md`

## Summary

F05 makes every rupee land in a category quickly, and then plans against it. Posted lines are categorised by
rules (the owner's, ones learned from corrections, and a shared starter set of common Indian merchants);
what is not confident goes to a keyboard-first triage queue built for decisions in under 3 seconds, with bulk
actions. On the categorised ledger the owner and each member set monthly and annual budgets with optional
rollover and see plan against actual. The feature also proposes recurring payments, flags unusual spending
with a plain explanation, and gives UPI spend views.

The approach (see [research.md](research.md)):

- **Three modules**: `pfm.categorisation` (rules, payees, triage, learning, optional AI), `pfm.budgets`
  (plans, rollover, actuals, alerts) and `pfm.insights` (recurring detection, unusual spending, UPI views).
  They use only other modules' `application` layers. The ledger tells them about changes through events
  (`EntriesPosted`, and a new `CategoryTagged`).
- **Deterministic rule engine**: AND-conditions, integer specificity, owner tier above starter tier, optional
  pinned order, ties go to triage with every candidate shown. Confidence (high, medium, low) is computed by one
  function; only high is applied automatically. Every tag records its rule id and confidence in F01's
  existing columns.
- **After-commit processing with an outbox and a sweep**, so posting never waits for or fails because of
  categorisation, and a lost message cannot leave a line unconsidered.
- **One write path to category tags** (F01's), so versioning, audit and locked-period rules stay in one place.
  Learning is propose-then-accept; applying a rule to past lines is preview, impact token, then apply.
- **Actuals are computed, never stored**, from a new ledger aggregate; roll-ups, refunds, exclusions,
  member responsibility shares, rollover chains and alert states are pure domain code.
- **Detectors are pure functions** with stored figures: four unusual-spending checks, recurring-payment
  detection with evidence, and UPI views built from a payee-per-entry table plus ledger amounts.
- **AI is opt-in and low**: with the owner's own key, one redacted request per distinct unmatched payee;
  results are low-confidence suggestions, never applied. The assistant connector can only propose.
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml) (45 paths).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as F01
to F03.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, Celery 5 and Redis 7 (categorisation, detectors,
  alerts), `cryptography` (provider key wrapping), `httpx` (provider adapter, only when a key is saved).
  **No other new dependency**: matching, detection and roll-ups are plain Python.
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod, decimal.js
  (display only), and the Truestead design system. **No new dependency.**

**Storage**: PostgreSQL 17 with row-level security on every tenant table (data-model.md); a shared,
versioned starter-rule JSON file (reference data); Redis for Celery.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis, Testcontainers-Postgres,
schemathesis, import-linter; Vitest with Testing Library and Playwright with axe (frontend). See research R25.

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals** (research R26): rule evaluation under 1 ms per line with 500 rules; 300 lines
categorised in under 5 s; triage decision under 150 ms p95 and under 3 s median in the keyboard flow
(SC-003); `GET /triage/items` under 300 ms p95; bulk apply of 2,000 lines under 5 s; budgets overview over 12
months of 50,000 entries under 1 s; UPI month view under 500 ms; nightly detectors under 30 s.

**Constraints**:
- Posted entries never change; every category change is a new F01 tag version with an audit record (FR-006).
- No transaction data leaves the platform unless the owner supplies a provider key (FR-007, FR-007a).
- Plans are never stored as or presented as facts (Principle IV).
- Exact decimal money only; shares and averages round `ROUND_HALF_UP` at named boundaries.
- Alerts are in-app only here; other channels are F10.
- 100% coverage gate. OWASP ASVS Level 2.

**Scale/Scope**: One household; about 300 lines a month over 8 accounts; tested to 50,000 entries; up to 500
rules; 8 frontend routes.

**Dependencies**: F01 (tags, categories, recurring items, split and transfer flows), F02 (responsibility
shares, transfer matching, `AccountVisibility`), F03 (parsed UPI fields; connector transport). F03 has no plan
yet, so the plan is built against a port and a fallback (Q1, Q9).

No item in this section is left as NEEDS CLARIFICATION. Q2–Q14 are resolved (owner decision 2 Dec 2026:
accept plan default); only Q1 (F03's parsed UPI fields) remains open.

## Requirements coverage

| Requirements | Where it is designed |
|---|---|
| FR-001 to FR-005 automatic categorisation, rules, starter rules, confidence | R2, R3, R4, R5; `CategorisationRule`, `Suggestion`, `CategorisationAttempt` |
| FR-006 tag versions and audit, no posted-entry change | R7, R23; F01 write path; quickstart 12 |
| FR-007, FR-007a, FR-007b no external sharing, AI key, connector | R10, R11; `AiProviderCredential`, `RuleProposal` |
| FR-008 to FR-012 triage, bulk, 3-second target | R8; `/triage/*`; `TriageCard` |
| FR-013 to FR-017 learning, apply to past, conflicts, rule list, linked payees | R6, R7; `Correction`, `RuleProposal`, `Payee*` |
| FR-018, FR-018a budgets and scopes | R12; `Budget` |
| FR-019 to FR-023 actuals, roll-up, unbudgeted, plan versus fact | R13; `BudgetOverview` |
| FR-024 suggestions for a new period | R17; `/budgets/proposals` |
| FR-025, FR-025a, FR-025b audit, rollover, unspent suggestions | R12, R14, R15; `RolloverRule` |
| FR-026, FR-027 budget alerts | R16; `BudgetAlertState` |
| FR-028, FR-029 recurring | R18; `RecurringProposal` |
| FR-030 to FR-032 unusual spending | R19; `SpendingAlert`, `AlertSuppression`, `InsightSettings` |
| FR-033, FR-034 UPI views | R20; `/upi/*` |
| FR-035 access | R22; isolation tests |

SC-009 scope: F05 owns the labelled uncategorised row in the F01 category totals and the budgets overview; later features that show spending totals reuse it.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F05 complies | Result |
|---|---|---|
| I. Single source of truth | The category lives only in F01's tag table; actuals are computed from lines and never stored (R13); the entry-to-payee relationship has one home (`entry_payee`, R6); the triage queue is a view, not a copy (R8). Unknowns stay unknown: an entry with no usable payee has a null payee, a line with no history raises no baseline alert (R19), a budget never invents a zero. Gaps are visible: uncategorised amounts appear in every total (FR-009). | Pass |
| II. Facts accurate and provable | Posted entries are untouched; every category change is a new tag version with rule id, confidence and audit (R7, quickstart 12). Actuals come from posted ledger lines only, with refunds netted and transfers, card payments, loan principal and asset purchases excluded by construction (R13). `Decimal` only; shares use the F01 largest-remainder allocator so member shares sum to the paisa. Every alert and proposal stores its evidence entries and figures. | Pass |
| III. Evidence-first ingestion | Not the ingestion feature. It reads F03's parsed fields and never alters or re-parses a document; a line with unrecognised UPI details keeps its original narration and gets no guessed payee. | Pass (scope) |
| IV. Categorise everything, plan with budgets | Rules record rule id and confidence on every automatic tag; only high is applied; the queue shows every uncategorised line; corrections feed learning only with the owner's accept (R7). Budgets are plans in their own table, labelled "Plan", never counted as balances (R12). Goals are F08; only a link is offered (R15). | Pass |
| V. Works, easy to use | The 3-second target is a latency and interaction budget with a timing harness (R8, R26); bulk actions in one request; failures are visible (a categorisation error becomes a labelled triage item; the sweep re-enqueues lost work, R2); apply-to-past is one transaction; plain-language explanations on every automatic choice, alert and proposal. | Pass |
| VI. Guidance never acts | Suggestions, recurring proposals, learned and assistant rules, AI suggestions and unspent-money suggestions all wait for the owner. Nothing moves money; suggestions name no product (R15). Split rules never post by themselves (R9). | Pass |
| VII. Modular monolith | Three modules, four layers each, using only other modules' `application` layers; the ledger and accounts publish events and import none of them. import-linter gains contracts: `budgets` and `insights` may not import `categorisation` internals or each other's; `categorisation.domain` imports nothing outside `pfm.common`. Rules, detectors, rollover and alert state are plain Python; Celery tasks and views are thin adapters. | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) first; money as decimal strings with currency; cursor pagination; Idempotency-Key on every creating POST; problem details; the AI key is write-only. Query-shaped computations are GETs. | Pass |
| IX. Test-proven correctness | Test-first for matching, specificity, confidence, share allocation, rollover and alert state. Hypothesis properties in R25. Real PostgreSQL integration tests (outbox, idempotent attempts, RLS, F01 tag path). Contract, isolation, boundary, acceptance (SC-001 to SC-010) and performance suites. 100% line and branch coverage, adapters included. | Pass |
| X. Security and privacy | Provider key wrapped with the per-tenant key, never returned, revocable, re-auth to save; redaction before any outbound text, one request per distinct payee, no amounts, audited; no network call when no key (tested); connector scopes are narrow and every call is audited; object-level access in `application` (R22). Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every table; rules, budgets, rollover, payees, alerts and settings are per tenant; the starter rule set is shared, versioned, read-only reference data (R5); no global mutable state (the compiled rule set is cached per tenant and rule-set version). | Pass |
| XII. UI and brand consistency | Screens compose the inventory. Two new components with written reasons (R24): `BudgetMeter` and `TriageCard`, specified below with every state. Plan versus actual and automatic versus owner-chosen are told apart by icon and word, never colour alone. Copy follows the brand voice. Playwright runs axe in light and dark mode. | Pass |
| Money & Ledger Rules | `NUMERIC(19,4)`; `ROUND_HALF_UP` at the named boundaries (member shares, budget averages, percent display); no float anywhere; no money movement (suggestions only). | Pass |
| Technology stack | Mandated stack only; `httpx` is the only addition, loaded only when a provider key is saved. | Pass |

**Gate result**: Pass. No unjustified violation. One justified item is recorded in Complexity Tracking.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| Cross-household access to rules, budgets or alerts (IDOR, missing tenant filter) | Fail-closed tenant managers, RLS on every table, object-level checks in `application`, isolation tests on every endpoint (SC-010) |
| A member reading another member's personal budget or hidden lines through totals or drill-down | Visibility through `AccountVisibility` on every query; household budget totals only when shared; drill-down limited to visible lines; alerts and proposals derived from hidden lines suppressed; permission tests |
| Provider key leaked (response, log, audit, export, backup) | Wrapped with the per-tenant key; write-only field; no endpoint, schema, log or audit field can return it; a contract test scans every schema; revocation deletes the ciphertext |
| Transaction data sent to an external AI service without consent | Off by default; the code path exits early with no key (tested with network blocked); redaction (digit runs, e-mails, phones, VPA local parts); no amounts, dates, accounts or names; one request per distinct payee; daily cap; each call audited |
| A malicious or mistaken rule changing many past lines | Preview with an impact token the apply must echo; owner only; locked periods skipped and listed; one transaction with per-line audit; undo by re-tagging; 2,000-line cap |
| Poisoned narration text steering categorisation (prompt injection into AI, or crafted payee names) | Rules match only normalised text with fixed operators; AI replies are validated against the category list and discarded otherwise, and are never applied; narration text is never executed or rendered as HTML |
| An assistant connector acting beyond its scope | Two narrow scopes; proposals only; the owner accepts through the same code path; every call audited with channel `assistant` |
| Replay or double submission of bulk actions | Idempotency keys; the impact token applies once |
| Alert flooding that hides a real alert | Debounced evaluation, once-per-crossing state machine, history guards, per-type switches and thresholds |
| Residual risk: payee names and narrations are plaintext columns | Accepted: needed for rules and views; masked in audit before/after values, as in F01 |

## Project Structure

### Documentation (this feature)

```text
specs/005-categorisation-budgets/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R26
├── data-model.md        # Phase 1: tables, rules, state transitions, cross-module additions
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   └── openapi.yaml     # Phase 1: /api/v1 contract (45 paths)
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── ledger/                              # F01; changed
│   ├── application/events.py            # + CategoryTagged
│   ├── application/queries.py           # + category_actuals, entry_cash_flow, uncategorised_lines filters
│   ├── application/recurring.py         # + link_past_occurrences
│   └── application/categories.py        # + in-use check port for deactivation
├── accounts/application/                # F02; + responsibility_share, mark_line_as_transfer (public)
├── categorisation/                      # NEW
│   ├── domain/
│   │   ├── normalise.py                 # text normalisation, VPA parsing
│   │   ├── matching.py                  # conditions, specificity, resolution, ties
│   │   ├── confidence.py                # levels and the numeric mapping
│   │   ├── learning.py                  # correction history, proposals, conflict handling
│   │   ├── redact.py                    # outbound text redaction for the AI suggester
│   │   └── splits.py                    # split-rule validation (uses common.allocation)
│   ├── application/
│   │   ├── engine.py                    # compile and cache rule sets; categorise an entry
│   │   ├── rules.py, starter.py         # rule CRUD, ordering, starter on/off
│   │   ├── payees.py                    # resolve, merge, unmerge
│   │   ├── triage.py                    # items, decisions, bulk preview and apply
│   │   ├── learning.py                  # CategoryTagged handler, proposals, apply to past
│   │   ├── ai.py                        # grouping, suggester port, caps
│   │   ├── facts.py                     # LineFactsProvider port
│   │   ├── access.py                    # owner and member rules
│   │   └── explain.py, settings.py      # per-line explanation read model; categorisation settings
│   ├── infrastructure/
│   │   ├── models.py, migrations/       # tables, RLS, append-only triggers
│   │   ├── reference/starter_rules_v1.json
│   │   ├── facts_adapter.py             # ledger + ingestion adapter (fallback until F03 exposes fields)
│   │   ├── ai_provider.py               # Anthropic adapter behind CategorySuggester
│   │   ├── tasks.py                     # categorise_entries, sweep_uncategorised, suggest_with_ai
│   │   └── management/commands/         # load_f05_fixtures, f05_accuracy_report
│   └── api/                             # views, serializers, urls
├── budgets/                             # NEW
│   ├── domain/                          # periods, rollup, rollover, member shares, alert state machine, drafts
│   ├── application/                     # budgets, overview, rollover, summary, alerts, proposals
│   ├── infrastructure/                  # models, migrations, tasks (evaluate_budget_alerts)
│   └── api/
└── insights/                            # NEW
    ├── domain/                          # recurring.py, detectors.py, upi.py (aggregation)
    ├── application/                     # recurring, spending alerts, suppression, upi
    ├── infrastructure/                  # models, migrations, tasks (nightly detection)
    └── api/

backend/tests/
├── unit/{categorisation,budgets,insights}/
├── property/{categorisation,budgets,insights}/
├── integration/{categorisation,budgets,insights}/
├── contract/test_f05_contract.py
├── isolation/test_f05_isolation.py
├── acceptance/f05/                      # SC-001 to SC-010 on the synthetic month
└── performance/f05/                     # 50,000-entry ledger timings

frontend/src/
├── app/triage/, app/rules/ (+ proposals), app/budgets/ (+ [id]), app/insights/, app/upi/,
│   app/settings/categorisation/
└── components/{triage,budgets,rules,insights}/   # TriageCard, BudgetMeter, RuleEditor, compositions

tests/fixtures/anonymised/f05/           # synthetic month generator inputs, expected oracle totals
```

**Structure Decision**: The F01 web-application layout, with three new modules aligned to the bounded contexts
Principle VII names. All cross-module knowledge goes through `application` functions and domain events, so
dependencies point one way (insights → categorisation → ledger and accounts; budgets → ledger and accounts).

## UI notes (Principle XII)

Routes: `/triage`, `/rules`, `/rules/proposals`, `/budgets`, `/budgets/[id]`, `/alerts`, `/insights` (tabs: Recurring,
Unusual spending), `/upi`, `/settings/categorisation`. Read `DESIGN_RULES.md` and follow tokens only.

New components (written reasons in research R24), each with all eight states:

| Component | Default | Hover | Focus-visible | Active | Disabled | Loading | Error | Empty |
|---|---|---|---|---|---|---|---|---|
| `BudgetMeter` (plan bar versus actual bar, remaining text, 100% marker, over-budget state shown by icon and word "Over by ₹…" as well as colour) | plan and actual with Money | tooltip with exact figures | ring on the row link | pressed row | n/a | skeleton bar | "Could not load" with retry | "No budget set" with a Set budget action |
| `TriageCard` (item, suggestion with rule and confidence, ranked choices, category type-ahead, shortcuts) | one item | choices highlight | ring on the active control; arrow keys move among choices | pressed choice | locked line: read-only with "Period locked" | saving state with `aria-busy`, the next item already shown | "Could not save. Try again" inline with the item kept | "Nothing to categorise this month" with the month's totals |

Automatic categories carry a rule icon and the word "Automatic" plus rule name and confidence; owner-chosen
carry "You chose". Uncategorised is its own labelled row in every total. Budgets say "Plan"; actuals say
"Actual". Keyboard shortcuts are listed in a help popover and are never the only way to act.

## Changes to other modules and docs (for `/speckit-tasks`)

1. **F01 ledger**: let `tag_line` and `assign` carry a rule id and confidence and accept the system actor for single-line rule tags; publish `CategoryTagged` inside every tag insert; add `category_actuals` (expense and income categories, per category and
   funding account, current tags, refunds netted, reversals netted, uncategorised returned apart),
   `entry_cash_flow`, filters on `uncategorised_lines`, `link_past_occurrences` for recurring items and the
   category-deactivation in-use port; index (current tag, line date, account) for the aggregate.
2. **F02 accounts**: public `responsibility_share(account, person, on_date)` and
   `mark_line_as_transfer(entry, line)`.
3. **F03 ingestion (not yet planned)**: expose parsed UPI details per posted line through its public
   interface (Q1, still open) and, as decided in Q9, provide the connector transport that accepts the two F05 scopes.
4. **identity**: connector scope names `categorisation.queue.read` and `categorisation.propose`.
5. **design-system (022)**: add `BudgetMeter` and `TriageCard` to `components.md`.
6. **Infrastructure and docs**: `httpx` dependency (provider adapter); `.env.example` variable names for the
   provider default model; Celery beat entries (sweep every 5 minutes, nightly detectors); update
   `docs/architecture.md` with the three modules; import-linter contracts.
7. **Later features**: F08 reads `period-summary` suggestions and may offer the earmark link; F10 subscribes
   to `BudgetThresholdCrossed` and `UnusualSpendingRaised` and reads accepted recurring items.

   **F05 outputs, as built** (for F08 and F10 to pick up; no edits to their files): the endpoint
   `GET /budgets/period-summary` (under, over and carried-forward figures for a finished month); the
   events `BudgetThresholdCrossed` (`pfm.budgets.application.alerts`) and `UnusualSpendingRaised`
   (`pfm.insights.application.spending_alerts`), both published in-process; and accepted recurring
   items, which are ordinary F01 `RecurringItem` rows.

## Open questions

Q2–Q14 were answered by the owner on 2 Dec 2026: **accept the plan default** for each. Q1 was left blank
and stays **open**; the plan builds against a port and a fallback until it is answered.

| # | Question | Resolution | Affects |
|---|---|---|---|
| Q1 | How does F05 read a line's payee, UPI ID, reference and narration for lines that came from a statement? F03 has no plan yet. | **Open.** F03 will expose a public function returning parsed fields per entry; until then a fallback uses the entry description and a pattern for the VPA (R2) | Rule matching quality, UPI views, SC-001 |
| Q2 | FR-002 allows a rule to assign "a split by fixed amounts or percentages". A tag is one category per line and posted entries cannot change. May a split rule ever apply automatically (reverse and re-post), or only as a suggestion the owner confirms? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. Suggestion only; the owner saves the F01 split form (R9) | FR-002, US2 scenario 4 |
| Q3 | The spec says rules can be "ordered" (FR-016) but also that "the more specific rule wins". Should an owner-set order override specificity? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. A pinned order beats specificity; unpinned rules follow specificity; ties go to triage (R3) | Rule list UI, precedence tests |
| Q4 | Personal budgets count spending "at their responsibility share", but responsibility sits on the funding account, and an entry can have several expense lines or several funding lines. How is a line attributed to accounts? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. The funding account is the account on the other side of the entry; with several counter lines the ledger allocates pro rata (R13) | FR-018a, SC-005 |
| Q5 | F01 lets only the owner categorise more than one line at once. Should a member be able to bulk-categorise lines on their own accounts? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. No: a member decides one line at a time, as F01 requires (R8) | FR-011 for members, SC-003 |
| Q6 | "Expected" suppresses "the same alert type for the same payee and amount pattern" (FR-032), but "Higher than usual" and "Fee spike" are about categories, not payees. What is suppressed? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. New payee: that payee. Duplicate: payee and amount within ±5%. Higher than usual: that category for that month. Fee spike: that fee kind (R19) | FR-032 |
| Q7 | Where does the owner see all in-app alerts together (budget, unusual spending, later ones)? No notification centre is specified before F10. | **Resolved.** Owner decision 2 Dec 2026: accept plan default. Each feature keeps its own list; the topbar badge merges them in the client; F10 may add a common centre (R21) | FR-026, FR-030 UX |
| Q8 | Which AI providers must the owner's own key support? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. Anthropic only, behind a port (R10) | FR-007a |
| Q9 | F05 relies on F03's FR-009c connector for the owner's assistant. What are its scope and token mechanics? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. F05 defines two scopes and ordinary endpoints; F03 provides the transport (R11) | FR-007b |
| Q10 | What does "towards a goal" do before F08 exists, and what does F08 expose to raise an earmark? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. A link shown only when F08 exists; otherwise a "remind me to invest" note (R15) | FR-025b |
| Q11 | When is a recurring pattern "materially changed" for a dismissed proposal? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. A different frequency, or a typical amount more than 25% from the dismissed one (R18) | FR-029 |
| Q12 | Which starter rules ship, and who reviews the list? The spec names "common Indian merchants and billers" only. | **Resolved.** Owner decision 2 Dec 2026: accept plan default. About 150 rules across the families in R5, reviewed by the owner when the starter-rules task is done | FR-003, SC-001 |
| Q14 | The spec says a refund is categorised like the purchase it reverses, but not how a credit is recognised as a refund rather than income. | **Resolved.** Owner decision 2 Dec 2026: accept plan default. A credit from a payee with an earlier posted debit of at least that amount within 90 days gets that purchase's category as a medium-confidence suggestion only; never applied automatically | Spec edge case "Refunds" |
| Q13 | SC-001 (85% automatic after three months) and SC-002 need real use to measure. What proves them before then? | **Resolved.** Owner decision 2 Dec 2026: accept plan default. A synthetic month with a seeded owner rule set measures the engine; the real figures are tracked after launch from the audit | SC-001, SC-002 |

## Post-Design Constitution Re-check

The Phase 1 artifacts were checked again against Principles I–XII:

- **data-model.md**: every table has `tenant_id` and RLS; correction, attempt, merge, rollover and payee
  history tables are append-only; no money column is stored that duplicates the ledger (budgets hold plans only,
  alerts hold the figures at a moment in time as evidence); the AI key is ciphertext with no readable column;
  starter rules are shared reference data outside tenant tables.
- **contracts/openapi.yaml**: no schema carries the provider key; the only creating POSTs are idempotent;
  apply-to-past and bulk apply require the impact token; money is decimal strings with a currency; cursor
  pagination; problem details; owner-only and member-visibility rules named per endpoint; no endpoint deletes
  or edits a posted entry or a tag.
- **quickstart.md**: covers the non-negotiable scenarios: immutability and audit of category changes,
  isolation, the no-network path without a key, exact budget figures against an oracle, and the coverage
  and performance gates.

Result: **Pass**, with the single recorded complexity item below.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Three modules (`categorisation`, `budgets`, `insights`) instead of one | The three have different change rates and data, and one module would exceed what 100% coverage and import-linter can keep clean: rules and payees, plans and rollover, and nightly detectors share no models | One module forces budgets to import payee and rule code they never use, and a detector change would touch the matching engine's tests |


## Interfaces the cash flow forecast reads (F11, T131)

- `application.spend_history(months)`: posted spending per category, account and funding (liquid or card).
- `application.recurring_candidates()`: repeating payments that are not yet obligations.

Recorded from `specs/012-cash-flow-forecast/research.md` R1. F11 reads these through `pfm.forecast.application.ports` and uses a null adapter until they exist; see `docs/pending-work.md` under "012 Cash flow forecast".
