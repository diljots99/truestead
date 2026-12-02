# Implementation Plan: Insurance Manager

**Branch**: `018-insurance-manager` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/018-insurance-manager/spec.md`

## Summary

The insurance manager (catalogue F16) keeps every policy the household holds: term, savings and
unit-linked life, health (individual, floater, top-up, employer group), personal accident, critical
illness, motor, home, gadget and travel. It records who is covered, who the nominees are, what is
covered and excluded, waiting periods, premiums and renewals. Each premium is an obligation matched to
a real payment, and an unmatched premium raises lapse warnings before the grace period ends. A claims
log tracks settlements. A facts-only coverage view shows cover per person and per asset against targets
the owner chooses.

The approach (see [research.md](research.md)):

- A new `pfm.insurance` module (domain, application, infrastructure, api). It reaches the ledger,
  obligations, documents, assets, ingestion, loans, net worth and tax only through their public
  application interfaces, using ports defined in `insurance.application`
  ([contracts/module-ports.md](contracts/module-ports.md)).
- One policy row per policy **term**, linked to its predecessor, so a renewal with a new policy number
  keeps its history. Status is **derived** from premium matches, dates and an append-only event log;
  only owner-confirmed events (lapse, revival, maturity, surrender, cancellation) are stored as status.
- Premium matching never marks a premium paid on its own account. A premium is paid only through a
  `PremiumPayment` that references a posted ledger entry. Savings and unit-linked premiums are
  reclassified into a per-policy ledger asset account (a transfer); protection premiums stay spending.
- A stated surrender or fund value is evidence (append-only `PolicyValue`), never a stored balance. The
  ledger carries cost; the asset value for net worth is the latest stated value with its date, or
  Unknown.
- Reimbursement claims use a receivable from insurers and the existing reclassification templates.
  Settlement clears the receivable; the remainder becomes out-of-pocket spending. Cashless amounts never
  enter the ledger.
- Policy numbers and nominee identifiers use the same AES-256-GCM field encryption, blind index and
  re-auth reveal as F02 account numbers. The helper moves to `pfm.common` so both modules share it.
- Access is per policy: owner sees all, members see policies where they are proposer, payer or insured,
  nominees are owner and proposer only, and owner-issued grants widen access per area. Outside grantees
  become limited guest members of the household, so tenant isolation stays whole.
- The coverage view, renewal list, lapse state and tax feed are computed on read from stored facts.
- Reading policy documents follows F03's reader rules. Suggestions are saved only on owner confirmation.
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml).

**Feature numbering.** The spec uses catalogue numbers (F01–F22); spec directories use a different
sequence. This plan names a feature by its catalogue number and gives the directory in the table below.

| Spec reference | Feature | Directory | Plan status |
|---|---|---|---|
| F01 | Ledger core | `001-ledger-core` | planned |
| F02 | Accounts | `002-account-management` | planned |
| F03 | Statement and email ingestion (readers) | `004-statement-ingestion` | spec only |
| F05 | Loans | `007-loan-management` | spec only |
| F07 | Net worth | `010-net-worth-dashboard` | spec only |
| F09 | Document vault | `003-document-vault` | planned |
| F10 | Bills, obligations, reminders | `008-bills-obligations` | spec only |
| F14 | Tax planner | `016-tax-planner` | spec only |
| F15 | Asset register | `017-asset-register-warranty` | spec only |
| F19 | Credit cards | `006-credit-cards` | spec only |

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as F01.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, django-allauth (re-auth), Celery 5 and Redis 7
  (daily lapse and renewal evaluation), `cryptography` (AES-256-GCM, HMAC-SHA256). No new dependency.
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js, and the Truestead design system ([DESIGN_RULES.md](../../DESIGN_RULES.md)).

**Storage**: PostgreSQL 17, `NUMERIC` money, row-level security on every tenant table, append-only
triggers on event tables. The rule-of-thumb defaults are a small shared reference file copied into
tenant settings when the tenant is created.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (lapse state, waiting
periods, coverage arithmetic, claim receivable), Testcontainers-Postgres, schemathesis, import-linter;
Vitest with Testing Library and Playwright with axe.

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals**:
- Policy list with cover totals for up to 40 policies in under 1 s.
- Coverage view for a household of 8 people and 20 assets in under 1 s.
- Daily evaluation of all premiums, renewals and stale values in under 30 s for 40 policies.
- "Who is covered for health, by which policy, for how much?" answerable in 15 s of owner time (SC-003).

**Constraints**:
- Exact decimal money; no floats.
- No stored derived status, balance or coverage total.
- A premium is paid only with a referenced posted ledger entry (SC-002).
- Full policy numbers and nominee identifiers never leave the API except through the audited reveal
  endpoint.
- No product, insurer or amount suggestions anywhere (FR-016, SC-004).
- 100% coverage gate; OWASP ASVS Level 2.

**Scale/Scope**: One household, 5 to 40 policies, up to 8 insured people, about 12 premium events and a
handful of claims a year, 5 years of history.

**Dependencies on other features** (implementation order, for `/speckit-tasks`):
- F01 user stories 2, 3 (reclassification, links), 8 (documents) and 9 (periods) done. F02 supplies the
  people and `AccountVisibility` party links.
- F10 obligations (008) and F09 vault (003) are required for US2/US3 and US1 documents. F10 is not yet
  planned; the port in [contracts/module-ports.md](contracts/module-ports.md) is the proposed contract
  (Q1, resolved). US1 (register), US4 (coverage) and US6 (claims) can be built before F10 with the
  port backed by a stub.
- F15 (017) is needed for asset links and per-asset cover; before it exists, the link is a free-text
  asset name and the asset cover list is empty (Q10, resolved).
- F05, F07 are needed only for rule-of-thumb targets; without them the target shows Unknown.
- F03 (004) reader framework is needed for FR-001a; manual entry always works.

Decisions are recorded in research.md (R1–R19). Open questions and their resolutions are listed below; only
Q8 is still open.

## Open questions

Q1–Q7 and Q9–Q14 are resolved: the owner accepted the plan default for each on 2 Dec 2026. Q8 is still
open because it conflicts with spec FR-005 and SC-002 and needs an owner decision.

| # | Question | Decision or status |
|---|---|---|
| Q1 | The F10 obligations interface (008) is not yet planned. What does it offer for creating an obligation with reminders, receiving a match, and sending a custom alert? | **Resolved. Owner decision 2 Dec 2026: accept plan default.** `ObligationsPort` as written in module-ports.md. If 008 differs, only the adapter changes. |
| Q2 | FR-022 lets the owner grant access to "someone outside" the household. How does that person sign in without breaking tenant isolation (FR-021, SC-007)? | **Resolved. Owner decision 2 Dec 2026: accept plan default.** They become a limited **guest membership** in the household tenant that can see only granted policies. This needs a guest role in `identity`, which F01 does not plan; the task for it (T020) sits in the access-grants phase so no other story waits on this question. |
| Q3 | How is the gain or loss on maturity or surrender classified: income, a separate "insurance gain" category, or only a revaluation note? | **Resolved. Owner decision 2 Dec 2026: accept plan default.** Realised difference between proceeds and the policy asset's ledger cost is posted to a new starter-tree income category "Insurance maturity gain" (shortfall to expense "Surrender charge"), labelled Derived. The tax treatment is F14's. |
| Q4 | Rule of thumb "10–15× income": is a multiple preselected when offered, and does "outstanding loans" include all loans or only those the owner bears? | **Resolved. Owner decision 2 Dec 2026: accept plan default.** No preselected multiple; the owner picks within the range. Loans are the sum the owner is responsible for per F05's responsibility shares. |
| Q5 | Should the coverage view show a combined health figure (base plus top-up above deductible)? | **Resolved. Owner decision 2 Dec 2026: accept plan default.** No. Base, top-up (with its deductible) and employer cover are listed separately, never summed, because a top-up pays only above the deductible and employer cover depends on employment. |
| Q6 | For floaters, how is remaining sum insured shown per person, and do no-claim bonus and restoration benefits increase it? | **Resolved. Owner decision 2 Dec 2026: accept plan default.** Remaining is shown for the policy year at policy level (shared). A no-claim bonus recorded by the owner adds to the sum insured for display, labelled "includes bonus". Restoration is not modelled. |
| Q7 | Who owns the 80C and 80D classification: F16 or F14? | **Resolved. Owner decision 2 Dec 2026: accept plan default.** F16 provides policy type, insured relationship, age of the insured at the start of the FY and a non-binding `section_hint` from a small versioned reference file. F14 decides and computes. |
| Q8 | A parent pays a premium from an account that is not in the household's records. SC-002 forbids "paid" without a matched transaction. How should this be shown? | **Open.** This conflicts with spec FR-005 and SC-002 as written, so it needs an owner decision (spec clarification) before T045 and the declared branch of T012.** Until then the declared state is not enabled. Proposed: the premium stays "not matched". The owner may mark it **Declared paid outside household records** with a receipt document; it shows as Declared, never as matched, and the lapse alert stops. This is the only exception and needs the owner's confirmation of the rule. |
| Q9 | Where does the shared field-encryption helper live? | **Resolved. Owner decision 2 Dec 2026: accept plan default.** Moved from `accounts.infrastructure` to `pfm.common.fieldcrypto` by a small F02 refactor task. |
| Q10 | The F15 asset register (017) is not yet planned. How does a policy link to an asset, and what does F15 show about insurance? | **Resolved. Owner decision 2 Dec 2026: accept plan default.** `AssetsPort`: list assets visible to the caller, and resolve an asset id to name, type and owner. Policy stores only the asset id. F15 reads policy cover through `insurance.application.cover_for_asset`. |
| Q11 | Where are document-reader suggestions stored (F03, 004 is not yet planned)? | **Resolved. Owner decision 2 Dec 2026: accept plan default.** Insurance keeps its own encrypted `PolicySuggestion` rows and asks F03 only to run the reader. |
| Q12 | Premium paid by a card EMI (F19, 006): is the match against the card purchase, the instalments, or the first charge? | **Resolved. Owner decision 2 Dec 2026: accept plan default.** Matched against the card purchase entry; F19 owns the EMI plan. |
| Q13 | Are ULIP partial withdrawals and fund switches in scope? | **Resolved. Owner decision 2 Dec 2026: accept plan default.** Partial withdrawals are recorded as a `survival_benefit`-style event with proceeds (kind `partial_withdrawal`). Switches are not modelled. |
| Q14 | Are premiums in currencies other than INR possible (for example a travel policy)? | **Resolved. Owner decision 2 Dec 2026: accept plan default.** INR only in this feature; other currencies are refused with a clear message. |

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F16 complies | Result |
|---|---|---|
| I. Single source of truth | Policy facts live once. Lapse, grace, waiting-period end, remaining cover, coverage and asset value are computed on read (R3, R9, R12). A missing stated value, sum insured or date is Unknown and listed, never zero (R10). Protection premiums are spending and savings premiums are transfers into a policy asset, so nothing is double counted (R6). | Pass |
| II. Facts accurate and provable | A premium is paid only through a `PremiumPayment` that references a posted entry, enforced by a database constraint (R5). Lapse is never assumed: "may have lapsed" until the owner confirms or attaches the insurer's notice (R4). Stated values carry source, date and document. Claim settlement uses reclassification templates, never edits (R8). | Pass |
| III. Evidence-first ingestion | Policy schedules, premium and renewal notices and yearly statements come from the vault or watched emails through F03's readers; read values are suggestions until confirmed; a unmatched or missing document leaves the field manual (R13). | Pass |
| IV. Categorise everything | Premiums carry an insurance category by policy type; claim shortfalls are medical or vehicle repair spending; new starter-tree nodes for maturity gain and surrender charge (R6, R8). | Pass |
| V. Works, easy to use | Policy entry from a document in a few confirmations; manual entry always available; renewals, lapse risk and "who is covered" are one screen each; plain language such as "may have lapsed — confirm with the insurer" (R16). | Pass |
| VI. Guidance never acts | The coverage view states cover, owner target and difference only. Rule-of-thumb targets are optional, labelled, adopted by the owner, never name a product or insurer (R11). The module cannot buy, renew or pay. A lint test fails any response text containing product suggestions. | Pass |
| VII. Modular monolith | New `pfm.insurance` module with four layers; every other module is reached through a port in `insurance.application` (R1, module-ports.md). import-linter forbids imports of other modules' domain, infrastructure and api layers. One posting template per accounting event, in `ledger.domain` (R6, R8). | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) written before the UI; reuses F01's Money, Problem, cursor and Idempotency-Key definitions; creating POSTs take an Idempotency-Key. | Pass |
| IX. Test-proven correctness | Test-first for waiting-period dates, lapse state machine, premium matching, claim receivable, coverage arithmetic and access rules. Hypothesis: nominee shares sum to 100%; a matched premium always has a posted entry; remaining cover never goes negative; a grant never exposes more than its areas. Isolation and contract tests; 100% coverage (R17). | Pass |
| X. Security and privacy | Policy numbers and nominee identifiers: field encryption, blind index, last 4 only, re-auth reveal, audit (R2). No passwords or OTPs. Alerts on third-party channels carry no policy number or amounts by default (R14). Grants audited with identity. Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id` and RLS on every table. Outside grantees are guest members inside the tenant, not cross-tenant (R15, Q2). Settings per tenant. | Pass |
| XII. UI and brand consistency | Composed from the design-system inventory. New components each with a written reason: `CoverageBar` (cover against target, text plus icon, never colour alone) and `WaitingPeriodTimeline` (see R16). `PolicyCard`, `PremiumStatus`, `ClaimTimeline` and `GrantEditor` are feature compositions of inventory components. Reuses `MaskedNumber`, `ShareEditor` and `FactStatusBadge` from F02/F01. | Pass |
| Money & Ledger Rules | `NUMERIC(19,4)` amounts; `NUMERIC(9,6)` percentages; rounding at named boundaries (target computation, nominee share display) with `ROUND_HALF_UP`; postings through F01 templates. | Pass |
| Technology stack | Mandated stack only; no new dependency. | Pass |

**Gate result**: Pass. No violations; Complexity Tracking is empty. Principle XI passes with the
accepted Q2 decision (guest membership inside the tenant).

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| Policy numbers and nominee identifiers exposed in responses, logs, exports, alerts | Only `last4` serialised; ciphertext in a column no serializer reads; audit and logs mask identifiers; alerts name the policy by insurer and type, not number; a test scans every response schema for the fields |
| Brute-forcing the policy-number blind index | HMAC-SHA256 with a per-tenant key held outside the database |
| Reveal abuse | Recent re-authentication; owner, proposer or a grantee with the nominee area; 5 reveals per hour per user; audited; `Cache-Control: no-store` |
| A member or grantee seeing more than allowed | One `PolicyAccessResolver` in the application layer used by every query; no endpoint filters on its own; Hypothesis and isolation tests per role and per area; grants expire and revoke immediately (SC-008) |
| Nominee data leaking to members who are insured but not proposer | Nominee area excluded from member visibility by rule, tested per endpoint |
| Cross-household access | Fail-closed tenant manager, RLS, isolation test on every endpoint (SC-007) |
| False "paid" shown for an unpaid premium | Database constraint: a payment row requires a ledger entry id (or the Declared flag, Q8); nightly job re-verifies that referenced entries are still posted |
| A forged or mistaken lapse | Lapse is an owner-confirmed event with an optional attached insurer notice; system only ever shows "may have lapsed" |
| Malicious document read by a reader | Readers run in F03's sandbox rules; output is suggestions only; nothing is saved without confirmation; suggestion payloads encrypted at rest |
| Notification leakage | Third-party channels get minimal content, no number, no amount unless the owner opts in (R14) |
| Outside grantee account takeover | Guest members need MFA like members; grants default to a 90-day expiry the owner may extend; every view audited |

## Project Structure

### Documentation (this feature)

```text
specs/018-insurance-manager/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R19
├── data-model.md        # Phase 1: tables, rules, state transitions, posting templates
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   ├── openapi.yaml     # Phase 1: /api/v1/insurance contract (reuses F01 components)
│   └── module-ports.md  # Phase 1: ports to and from other modules
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── common/
│   └── fieldcrypto.py               # MOVED from accounts.infrastructure: AES-256-GCM, blind index (Q9)
├── identity/                        # extended: guest membership role (Q2)
├── ledger/                          # extended (research R6, R8)
│   ├── domain/templates.py          # + claim_receivable, claim_settlement, claim_writeback; reuse reclassification
│   ├── domain/system_accounts.py    # + SYS-INSURER-RECEIVABLE
│   └── infrastructure/reference/category_template_v3.json  # + insurance premium, maturity gain, surrender charge
└── insurance/                       # NEW module
    ├── domain/                      # pure Python: policy status, waiting periods, premium schedule, claims, coverage, targets
    ├── application/                 # policies, premiums, renewals, events, values, claims, coverage, grants, tax feed, suggestions
    │   └── ports/                   # obligations, assets, documents, ingestion, loans, net_worth, notifier
    ├── infrastructure/              # models, repositories, migrations (RLS, triggers), Celery tasks, adapters
    │   └── reference/               # rules_of_thumb_v1.json, premium_tax_classes_v1.json
    └── api/                         # DRF views, serializers, URL routes

backend/tests/
├── unit/insurance/                  # domain with fakes
├── property/insurance/              # lapse state, waiting periods, shares, coverage, access
├── integration/insurance/           # PostgreSQL: constraints, RLS, triggers, encryption, ledger postings
├── contract/                        # schemathesis against contracts/openapi.yaml
├── isolation/                       # cross-tenant, cross-member and grantee access
└── acceptance/insurance/            # five-policy household fixture: SC-001–SC-006

frontend/src/
├── app/insurance/                   # list, new, [id], [id]/premiums, [id]/claims, renewals, coverage, access
└── components/insurance/            # PolicyCard, PremiumStatus, WaitingPeriodTimeline, CoverageBar, ClaimTimeline, GrantEditor

tests/fixtures/anonymised/f16/       # five policies, premiums, one claim, statements and notices (synthetic)
```

**Structure Decision**: The F01 web-application layout with one new backend module `insurance`. The
constitution's module list gains `insurance` as an example bounded context; no amendment is needed
because the list is illustrative.

## Post-Design Constitution Re-check

- **data-model.md**: no stored status or total; every tenant table has `tenant_id` and RLS; events,
  values and claim events are append-only; identifiers are ciphertext plus last 4 plus blind index; money
  columns are `NUMERIC`; the `premium_payment` constraint ties "paid" to a posted entry.
- **contracts/openapi.yaml**: decimal-string money; Idempotency-Key on creating POSTs; cursor pagination;
  problem details; full policy numbers only from `reveal-number`; no delete of policies, payments, claims
  or events (close, void and supersede instead); no endpoint accepts a password or OTP; no field or text
  suggests a product or insurer.
- **quickstart.md**: covers lapse alerts, no false "paid", accounting treatment, claim receivable,
  coverage arithmetic, access and isolation, and the coverage gate.

Result: **Pass**, with no new deviations.

## Complexity Tracking

No violations to justify.
