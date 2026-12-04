# Implementation Plan: Credit Card Management

**Branch**: `006-credit-cards` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/006-credit-cards/spec.md`

## Summary

F19 gives each F02 credit-card account a statement model and a lifecycle: billing cycle, statement
summary and bill, payment status, EMI plans, utilisation, cost per card, reward points, add-on cards
and disputes. It adds no new source of money facts. Card lines are posted by F03 through F01 posting
templates; payments arrive as F02 transfers. F19 owns what only a card has: the statement summary,
the bill that the summary creates, the EMI plan, the charge classification and the points chain.

The approach (see [research.md](research.md)):

- A new `pfm.cards` module (domain, application, infrastructure, api) that uses F01 and F02 only
  through their `application` layers, and publishes a small public interface for F03 (summary
  intake and the verification gate), F05 (EMI plans), F10 and F11 (upcoming dues).
- Everything a status or total depends on is computed on read from posted ledger lines and stored
  facts: bill status, payment application (oldest bill first), utilisation, owed split (billed,
  unbilled, EMI principal), cost per card and the interest estimate. Nothing derived is stored.
- A statement summary is a stored fact copied from a document (or entered by the owner). It must
  balance exactly before anything is posted (FR-002), and its totals are compared with the posted
  lines by type (FR-003).
- EMI principal lives in a second liability ledger account per card ("EMI principal not yet
  billed"). Conversion moves principal into it and each billed instalment moves its principal part
  back, so the purchase is counted as spending once, interest and fees are the only EMI expenses,
  and the card's total owed is always the sum of the two accounts (R4).
- The remaining principal the platform computes is `Derived`; the issuer's stated figure is
  `Verified`. A difference is flagged and never adjusted (FR-014).
- The charge type of every card cost line is a classification row in `pfm.cards`, assigned by
  rule on the line description and overridable by the owner. Categories stay F04's.
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml). The
  cross-module interfaces are in [contracts/module-ports.md](contracts/module-ports.md).

**Feature numbers**: this plan uses the F-numbers of the spec: F03 ingestion (`specs/004-statement-ingestion`), F04 categorisation (`specs/005-categorisation-budgets`), F05 loans (`specs/007-loan-management`), F10 bills (`specs/008-bills-obligations`), F11 forecast (`specs/012-cash-flow-forecast`).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01 and F02.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, Celery 5 and Redis 7 (nightly status
  refresh, cycle proposals). No new dependency: EMI maths uses `decimal` from the standard library.
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js, and the Truestead design system.

**Storage**: PostgreSQL 17, `NUMERIC` money, row-level security on every tenant table. A second
liability ledger account per card is created through the F01 ledger application layer.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (summary
identity, FIFO payment application, EMI schedule, utilisation, points chain), Testcontainers-Postgres,
schemathesis, import-linter; golden files for the three card summaries; Vitest with Testing Library
and Playwright with axe (frontend).

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals**:
- Upcoming card dues for 3-8 cards in under 500 ms; the owner reads "what is due" within 10 s of
  opening the app (SC-002).
- Card page with latest bill, owed split and utilisation in under 1 s.
- Cost per card for a financial year across all cards in under 1.5 s (about 12 statements and
  about 100 charge lines per card).
- Summary balance check plus line comparison for one statement in under 200 ms.

**Constraints**:
- Exact decimal money, rates and schedule maths; no floats.
- No stored status, balance, utilisation or estimate.
- Posted entries are never edited; classification, dispute and EMI records are separate rows.
- Full card numbers never enter the system; only the last 4 digits, never CVV or PIN (FR-028).
- The platform never initiates a payment (FR-029).
- 100% line and branch coverage gate.
- OWASP ASVS Level 2.

**Scale/Scope**: One household, 3-8 cards, up to 10 add-ons, about 12 statements per card per year,
5 years of history, up to 5 active EMI plans per card.

**Dependencies on other features** (F02 is largely implemented; F03 and F04 are specified only):
- F01: posting templates, `EntryLink`, `EntryReference`, periods, account visibility port.
- F02: card account and `CreditCardDetails`, holders, transfers (matched payments), lifecycle and
  closing rule, statements and reconciliation. Amendments F19 needs are listed in research R2.
- F03: the three card parsers must emit a `CardSummary` and call the F19 gate. F03 has no plan
  yet, so the interface is fixed here (contracts/module-ports.md) and is decision OQ-3.
- F04: charge lines carry a category; F19 adds the charge type beside it.

No item in this section is left as NEEDS CLARIFICATION. Decisions are recorded in research.md
(R1-R17). Requirements that the spec left unclear were recorded as questions below and are all resolved
(owner decision 2 Dec 2026: accept the plan default for OQ-1 to OQ-10).

## Decided Questions (OQ-1 to OQ-10; all resolved)

| # | Question | Decision | Affects |
|---|---|---|---|
| OQ-1 | **Who owns the credit limit?** F02 stores `CreditCardDetails.credit_limit` with an audit only; FR-010 needs effective-dated history. | F19 owns `CardLimitVersion`; F02's column is kept as the "limit at registration" and F19 seeds the first version from the `AccountRegistered` event. F02 gets a small amendment: its limit edit goes through the F19 port, or the F02 UI links to the card page. The F02 amendment is part of this feature's tasks (T109). **Resolved.** Owner decision 2 Dec 2026: accept plan default. | R2, data-model |
| OQ-2 | **How does each issuer print an EMI conversion?** Some show a credit for the converted purchase then monthly instalment lines; some only the instalments. No anonymised SBI Card/OneCard EMI statement is in the fixtures yet. | The plan handles both: the conversion creates an `EmiPlan` plus an `emi_conversion` ledger move only when the statement shows the credit; otherwise the plan is memo-only until the first instalment posts. Both paths are built and tested (T110); anonymised EMI fixtures are created in T056. **Resolved.** Owner decision 2 Dec 2026: accept plan default. | R4, data-model |
| OQ-3 | **F03 interface.** F03 has no plan. Who calls whom for the gate and for posting? | F03 parser builds a `CardSummary` DTO and calls `cards.application.check_summary()` (pure, no writes) before posting, then `record_statement()` in the same transaction as its posting. F03's plan adopts this interface (tracked by T115). **Resolved.** Owner decision 2 Dec 2026: accept plan default. | contracts/module-ports.md |
| OQ-4 | **What does "EMIs billed" contain in the summary identity?** Spec FR-002 lists "EMIs billed" and "interest" separately. If the issuer's EMIs-billed figure already includes EMI interest and GST, the identity differs. | `emis_billed` is the issuer's printed EMI total (principal plus EMI interest as printed); `interest` is revolving interest only. Each issuer's mapping is fixed per parser against its golden file (T025). **Resolved.** Owner decision 2 Dec 2026: accept plan default. | R3, FR-002 |
| OQ-5 | **Add-on visibility mechanism.** FR-024a is an exception to F01's per-member visibility. F02 rebuilds party links from holding shares. | F02 adds a party source `add_on_viewer` (read through a new accounts port call), so the F01 `AccountVisibility` port needs no change. "Changes limited to their own entries" is enforced in F19 services, not in F01. The F02 port is built under T109. **Resolved.** Owner decision 2 Dec 2026: accept plan default. | R9 |
| OQ-6 | **Payment from a person outside the household** (FR-027): what ledger treatment does the owner's choice "gift, loan or other" produce? | Gift: income-like credit with a `gift received` category, not an own transfer. Loan: a liability to that person via F05 (not yet planned) - until then the choice "loan" is recorded as a note and flagged. Other: unreconciled credit awaiting owner review. **Resolved.** Owner decision 2 Dec 2026: accept plan default. | R6 |
| OQ-7 | **Interest estimate method.** Issuers differ (daily balance, interest from transaction date when not paid in full). FR-007a asks for one labelled estimate. | Simple: unpaid balance x monthly rate x (1 + GST rate), rounded half-up to the paisa, shown with the method and the caveat. Default GST 18% on charges, editable per card; the 18% default is confirmed. **Resolved.** Owner decision 2 Dec 2026: accept plan default. | R7 |
| OQ-8 | **Charge-type rules.** Which description patterns map to each charge type per issuer? | Seed patterns from the owner's FY2025-26 statements (anonymised) per issuer; unmatched charges go to a "needs a type" list, never hidden; the seed and the SC-006 check use the anonymised FY2025-26 fixture (T078). **Resolved.** Owner decision 2 Dec 2026: accept plan default. | R8 |
| OQ-9 | **Utilisation threshold scope.** FR-018 says "owner-adjustable". | One household setting (default 30%), not per card. **Resolved.** Owner decision 2 Dec 2026: accept plan default. | R10 |
| OQ-10 | **Non-INR cards.** F02 allows any currency on an account. | F19 supports INR cards only; a card in another currency shows the F02 basics and "card features not available for this currency". Deferred, no tasks. **Resolved.** Owner decision 2 Dec 2026: accept plan default. | R1 |

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F19 complies | Result |
|---|---|---|
| I. Single source of truth | A card's owed amount is the ledger balance of its two liability accounts; bill status, utilisation, owed split, costs and estimates are computed on read (R5, R10). Statement summaries and EMI plans each have one home in `pfm.cards`; F05 reads EMI plans, it does not copy them (R12). An unknown limit is Unknown, never 0% (R10). Closed, replaced and pre-closed items stay representable with successor links (R14). Holders and responsibility follow F02 (R9). | Pass |
| II. Facts accurate and provable | The summary identity is exact to the paisa and gates posting (R3). Totals are compared with posted lines by type. Paid status requires a matched payment (R6). The issuer's figure is `Verified`; computed remaining principal is `Derived`; the plan is never silently adjusted (R4). EMI conversion posts no expense; card bill payments are F01 transfers (R4, R6). Every summary links to its document and page. Estimates are labelled `Derived` with their method (R7). | Pass |
| III. Evidence-first ingestion | Summaries come from the F03 parsers with the original in the vault; manual entry is allowed only where no document exists and is marked as owner-entered (R3). Re-import of the same statement is idempotent; a corrected statement supersedes the old summary instead of editing it. | Pass |
| IV. Categorise everything | Charge lines keep F04 categories; the charge type is a separate classification with its rule and confidence recorded, and uncategorised or untyped charges appear in a review list (R8). Interest estimates are labelled estimates, not facts. | Pass |
| V. Works, easy to use | "What is due on every card" is one list ordered by due date (SC-002). Multi-step operations (record statement with its EMI instalments, pre-close a plan) are atomic. Failures and mismatches are visible as flags with the numbers. | Pass |
| VI. Guidance never acts | Interest estimates, interest warnings and cycle proposals are labelled guidance; the owner confirms cycles. No payment is initiated (FR-029); the API has no payment endpoint. | Pass |
| VII. Modular monolith | New `pfm.cards` with four layers; uses `ledger.application`, `accounts.application`, `identity.application`, `audit.application`, `documents.application` only. Other modules use `cards.application` (F03, F05, F10, F11). The F02 closing rule is met by a `CloseBlocker` port in `pfm.common` that cards implements, so accounts never imports cards (R13). import-linter contracts forbid every other import. One posting template per accounting event (R4). | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) before the UI; money as decimal string plus currency; cursors; Idempotency-Key on creating POSTs; problem details. | Pass |
| IX. Test-proven correctness | Test-first for the summary identity, FIFO application, EMI schedule and utilisation. Hypothesis properties: identity detects any single-field change; payments never apply more than total due; sum of applications equals payments; remaining principal never goes negative; points chain. Golden files for three card summaries. Isolation and boundary tests. 100% line and branch. | Pass |
| X. Security and privacy | No CVV, PIN or full number fields exist (serializers reject unknown fields; a contract test scans the schema); last 4 only. Card numbers and amounts stay out of logs and notifications (F10 uses last 4 and bill names only). Add-on viewer exception is audited. Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every new table; fail-closed tenant managers; isolation tests on every endpoint (SC-009). Utilisation threshold and GST default are per-tenant settings. | Pass |
| XII. UI and brand consistency | Screens are composed of inventory components (Table, Card, Badge, Tabs, Dialog, Drawer, Alert, Empty State, Money, FactStatusBadge). One new truestead component, `UtilisationBar` (icon plus label for the over-threshold state, never colour alone), with a written reason and all states in R15. `BillStatusBadge`, `EmiPlanCard`, `CardCostTable` and `PointsChain` are compositions of inventory components only. Playwright runs axe in light and dark. See DESIGN_RULES.md. | Pass |
| Money & Ledger Rules | `NUMERIC(19,4)` amounts, `NUMERIC(20,10)` rates, integer points; `ROUND_HALF_UP` at named boundaries only (interest estimate, EMI schedule instalment split, utilisation percentage display). | Pass |
| Technology stack | Mandated stack only; no new dependency. | Pass |

**Gate result**: Pass. No violations. The decided questions above comply with the constitution; the owner accepted every plan default
on 2 Dec 2026.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| Card number, CVV or PIN stored or leaked | No such fields; `last4` only, from F02; unknown request fields rejected; a test scans every response schema, export and log fixture for 13-19 digit runs (SC-008) |
| Add-on holder sees or edits more than allowed | Visibility via the F02 `add_on_viewer` party source; write endpoints check the entry's holder; every add-on action audited; isolation and permission tests |
| Cross-household access | Fail-closed managers, RLS on every table, isolation tests on every endpoint (SC-009) |
| A wrong bill shown as paid | Paid requires a matched payment; one-sided transfers show "payment not yet confirmed"; a Hypothesis property proves applied amounts never exceed payments or total due |
| Silent change of an EMI plan or limit | Append-only versions, issuer figure shown beside the computed one, audit record for every change (FR-030) |
| Fake summary that does not balance posts money | The identity check runs in the posting transaction; failure sends the statement to the F03 review queue and posts nothing |
| Sensitive data in reminders (F10) | `module-ports.md` exposes bill name, last 4, due date and amounts only to F10; F10 channel rules apply |

## Project Structure

### Documentation (this feature)

```text
specs/006-credit-cards/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1-R17
├── data-model.md        # Phase 1: tables, rules, state transitions, posting templates
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   ├── openapi.yaml     # Phase 1: /api/v1 cards contract (reuses F01 components)
│   └── module-ports.md  # Phase 1: public interfaces to F03, F05, F10, F11 and F02
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── common/
│   └── close_blockers.py            # NEW: CloseBlocker port; F02 asks, cards answers
├── ledger/                          # F01 / F02 additions (research R2, R4)
│   ├── domain/templates.py          # + emi_conversion, emi_instalment templates
│   └── domain/system_accounts.py    # (no new system account; the EMI account is per card)
├── accounts/application/            # + AccountRegistered event, add_on_viewer party source
└── cards/                           # NEW module
    ├── domain/                      # pure Python: summary identity, line comparison, FIFO application,
    │                                #   bill status, interest estimate, EMI schedule, utilisation,
    │                                #   points chain, cycle inference, charge-type rules
    ├── application/                 # check_summary, record_statement, manual_bill, bills, emi, limits,
    │                                #   cycle, costs, rewards, add_ons, disputes, upcoming_dues
    ├── infrastructure/              # models, repositories, migrations (RLS, append-only triggers),
    │   │                            #   Celery tasks
    │   └── reference/charge_rules_v1.json
    └── api/                         # DRF views, serializers, URL routes

backend/tests/
├── unit/cards/                      # domain services with fakes
├── property/cards/                  # identity, FIFO, EMI, utilisation, points
├── integration/cards/               # PostgreSQL: RLS, append-only triggers, ledger templates, close blocker
├── contract/                        # schemathesis against contracts/openapi.yaml
├── isolation/                       # cross-tenant and add-on access for every new endpoint
└── acceptance/cards/                # three-issuer golden statements: SC-001, SC-003, SC-004, SC-005, SC-006

frontend/src/
├── app/cards/                       # list with dues and utilisation, [id], [id]/statements/[statementId], emi, costs
├── app/cards/[id]/bills/[statementId]/page.tsx   # one bill with payments and estimate
├── app/dues/page.tsx                # upcoming card dues (all cards)
└── components/cards/                # UtilisationBar, BillStatusBadge, EmiPlanCard, CardCostTable, PointsChain

tests/fixtures/anonymised/f19/       # slice, OneCard, SBI Card statements incl. EMI; FY2025-26 charge list
```

**Structure Decision**: The F01/F02 web-application layout with one new backend module `cards`, as
the constitution's module list names it. The card's money lines stay in the ledger; F19 adds the
facts only a card has. Dependencies point one way: cards -> accounts -> ledger; F03, F05, F10 and F11
depend on `cards.application`.

## Post-Design Constitution Re-check

- **data-model.md**: no stored status, balance, utilisation or estimate; every table has
  `tenant_id` and RLS; statements, limits, cycles, EMI instalments, classifications and disputes are
  append-only with supersede links; every money column is `NUMERIC`, points are integers; the only
  stored amounts are copies of a document's printed figures and point-in-time checks.
- **contracts/openapi.yaml**: decimal-string money; Idempotency-Key on every creating POST;
  cursor pagination; problem details; no endpoint accepts or returns a card number, CVV or PIN; no
  payment endpoint; no delete for statements, plans, limits or disputes (supersede, close, resolve).
- **quickstart.md**: covers the non-negotiable scenarios: identity gate, paid only when matched,
  EMI counted once, issuer figure beats computed, unknown limit never 0%, no card secrets,
  isolation and the coverage gate.

Result: **Pass**, with no new deviations.

## Complexity Tracking

No violations to justify.


## Interfaces the cash flow forecast reads (F11, T131)

- `application.bills_due(as_of, end)`, `unbilled_estimate(as_of)` and `card_emi_schedule(as_of, end)`.
- Event `CardBillChanged`.

Recorded from `specs/012-cash-flow-forecast/research.md` R1. F11 reads these through `pfm.forecast.application.ports` and uses a null adapter until they exist; see `docs/pending-work.md` under "012 Cash flow forecast".
