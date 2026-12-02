# Implementation Plan: Asset Register & Warranty Manager

**Branch**: `017-asset-register-warranty` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/017-asset-register-warranty/spec.md`

Numbering: the spec uses catalogue numbers (F15 is this feature). Folder numbers differ for
neighbours: F03 → `004`, F04 → `005`, F19 → `006`, F05 → `007`, F10 → `008`, F07 → `010`, F16 → `018`,
F22 → `019`, F18 → `021`.

## Summary

F15 records what the household owns (appliances, electronics, furniture, vehicles, property), what was
paid, who holds and who bears it, what it is worth now, and what protects it (warranties, AMCs,
expiry dates), and moves asset purchases out of spending. The approach (see
[research.md](research.md)):

- A new module `pfm.assets` using only the public interfaces of the ledger, vault, identity and audit
  modules. Nothing imports it except later readers (F07, F10, F22, F16).
- **Cost is a ledger fact; value is a read model.** A capitalised asset has its own ledger account
  holding recorded cost, funded by an F01 `reclassification` from the expense line (partial amounts
  allowed, original entry untouched). Estimated value is never posted: it comes from stored owner or
  accepted-assistant valuations, else a computed depreciation estimate, else "unknown" (R2, R11).
- **Cost components** decompose cost and must sum to the posted links (R4); opening assets use the F01
  opening-balance entry (R5); loan-funded purchases go through a system "assets awaiting
  registration" account (R6, provisional); card EMIs are links only.
- **Holders and responsibility** follow F02's share rules through `pfm.common.allocation` (R7).
- **Suggestions** are a pure rule over posted lines (threshold, durable categories, shared merchant
  list), evaluated on `EntriesPosted` and by a nightly sweep; dismissal is permanent per line (R8).
- **Coverage** is one pure function over warranty, extended warranty and AMC rows; reminders are a
  pull feed that F10 consumes (R9, R10).
- **Assistant research** is propose-then-accept: the assistant gets a minimal brief and can only
  submit a proposal; only a person's accept creates a valuation; all of it audited (R12).
- **Disposal** closes the asset account, takes sale proceeds out of income, and records the result
  against cost (ledger fact) and against carried value (labelled estimate) under a system equity
  account "Asset disposals" (R16).
- Contract first: [contracts/openapi.yaml](contracts/openapi.yaml).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01 to F03.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, Celery 5 and Redis 7 (suggestion handler and
  nightly sweep), the F02 field-encryption helper (serial and registration numbers). **No new
  dependency.**
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  Truestead design system. **No new dependency and no new component** (R18).

**Storage**: PostgreSQL 17 with RLS on every tenant table; shared reference data in two JSON datasets
loaded into read-only tables; documents in the F09 vault (no storage here).

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (R19),
Testcontainers-Postgres, schemathesis, import-linter; Vitest with Testing Library and Playwright with
axe.

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals**: register list and coverage view under 1 second for 200 assets; finding an
asset's warranty status and invoice within 15 seconds (SC-004); suggestion sweep over a month of
transactions (about 300) under 2 seconds; coverage and current value are computed on read, so no
background recomputation is needed.

**Constraints**:
- No float anywhere in money, rate or depreciation code; depreciation uses an integer exponent
  (completed years) with `ROUND_HALF_UP` to 2 places.
- No posted entry is edited; every capitalisation, disposal and return is a new linked entry.
- Unknown value is never shown or summed as zero or as cost (FR-013, SC-006).
- The assistant can never create a valuation directly; its brief carries no identifiers (FR-012a).
- Every registration, reclassification, valuation, cover change, claim and disposal is audited
  (FR-020); multi-step operations are one transaction (Principle V).
- Serial and registration numbers are encrypted at rest and masked in all responses and logs.
- 100% coverage gate. OWASP ASVS Level 2.

**Scale/Scope**: One household; tens to a few hundred assets; six frontend routes (register, new,
detail, suggestions, coverage, settings).

**Dependencies on other features** (all by public interface):
- F01 (implemented): reclassification, opening balance, reversal, `EntriesPosted`, system accounts,
  periods, visibility. **Changes**: new system accounts (see below).
- F02 (implemented): share rules in `pfm.common.allocation`, field encryption helper, people.
- F09 (planned in `003`): link-target registry. Assets registers targets after it exists; until then
  the F01 attachment functions are used behind the same port.
- F04 categorisation (`005`, spec only): category tree and merchant identity (OQ4).
- F03 ingestion (`004`, spec only): `AssetDocumentReader` implementation (OQ8).
- F05 loans (`007`), F19 cards (`006`), F10 obligations (`008`), F16 insurance (`018`), F18 assistant
  (`021`), F07 net worth (`010`), F22 property (`019`): later consumers or producers; each integration
  is a port or feed defined here, with stubs in tests, so F15 can be built and verified before them.

No item is left as NEEDS CLARIFICATION; decisions are in research.md (R1–R20). Questions that need
the owner or another feature's plan are recorded under **Open questions** below, each with the
provisional choice the design makes.

## Requirements coverage

| Requirements | Where it is designed |
|---|---|
| FR-001, FR-003, FR-005 register, opening, warranty-only | R3, R4, R5; `Asset`, `AssetCostComponent`; `POST /assets` |
| FR-001a readers | R13; `/asset-document-readings` |
| FR-002 reclassification, partial | R3, R17; `AssetPurchaseLink`, `/purchase-candidates`, `/assets/{id}/purchases` |
| FR-004 loan or EMI link | R6; `AssetFunding` |
| FR-006 suggestions | R8; `AssetSuggestion`, `/asset-suggestions`, `AssetSettings` |
| FR-007–FR-010 covers, status, reminders, claims (FR-009: F15 provides the dated feed; F10 creates the reminders and AMC obligations, proved with a stub consumer, T043) | R9, R10; `AssetCover`, `AmcVisit`, `AssetClaim`, `/coverage`, `/asset-reminders` |
| FR-011–FR-015 valuation | R11; `AssetValuation`, `/assets/{id}/valuations`, `/asset-values` |
| FR-012a assistant research | R12; `AssetValuationProposal`, `/research-brief`, `/valuation-proposals` |
| FR-016, FR-017 vehicles, property | R15; `VehicleDetails`, `PropertyDetails`, `AssetExpiry` |
| FR-018, FR-019 disposal | R16; `AssetDisposal`, `/disposal`, `/disposal-preview` |
| FR-020 audit | every table's "Audit" line; R12 for assistant calls |
| FR-021 isolation | RLS, tenant-scoped repositories, R19 isolation tests |

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F15 complies | Result |
|---|---|---|
| I. Single source of truth | Cost has one home (posting links; components are a breakdown that must sum to it, not a second cost). Value has one home (valuations, else the rule). Coverage, visits remaining and expiry state are computed, never stored. Unknown stays unknown and is listed. Holders and responsibility are recorded separately per asset, with default view on responsibility and a legal view (R7). Warranty-only tracking is explicit, not a half-registered asset. | Pass |
| II. Facts accurate and provable | Capitalisation is an F01 reclassification, linked to the source line, original untouched; cost is Decimal and ledger-balanced. Estimates are never posted, always carry method, source and date, and are labelled Inferred or Derived, never Verified. Invoices link through the vault as provenance. Disposal shows the ledger fact and the estimate-based figure separately. Asset purchases are not expenses; loan principal and card purchases are counted once (R3, R6). | Pass |
| III. Evidence-first ingestion | Invoices and warranty cards are vault documents; extraction belongs to F03 and only produces suggestions the owner confirms (R13). The invoice total is compared with the transaction. | Pass (scope) |
| IV. Categorise everything | Suggestions read the F04 category and never alter it; re-categorisation still happens by tagging. Capitalised spending leaves the category's totals through the reclassification only. | Pass |
| V. Works, easy to use | Suggestions with one-click prefill; the register finds an asset in under 15 seconds (SC-004); registration, disposal and return are atomic; failed readers, missing readers and missing receipts have visible, actionable states; stale and unknown values are shown, not hidden. | Pass |
| VI. Guidance never acts | Suggestions, depreciation, assistant estimates and gain figures are labelled estimates. The assistant has no write path to a valuation. Reminders are produced for F10; nothing pays, buys or sells. | Pass |
| VII. Modular monolith | New `pfm.assets` module with four layers; uses only `ledger.application`, `documents.application`, `identity.application`, `audit.application`, `pfm.common`. Domain rules (capitalisable remainder, coverage, depreciation, current value, suggestion rule, disposal arithmetic, reminder dates) are plain Python. Views, serializers and Celery tasks are thin. New import-linter contract: `assets` imports only those interfaces; nothing imports `assets` internals. | Pass |
| VIII. API-First | [contracts/openapi.yaml](contracts/openapi.yaml) is written before the UI and reuses F01's Money, Problem, Cursor and Idempotency-Key. Money is decimal strings with currency; dates ISO 8601; cursor pagination; Idempotency-Key on every creating POST; problem details. The frontend uses the generated client only. | Pass |
| IX. Test-proven correctness | Test-first for capitalisation, cost components, depreciation, coverage and disposal arithmetic (money core). Hypothesis properties in R19. Real PostgreSQL integration, contract, isolation, boundary and acceptance suites. 100% line and branch. | Pass |
| X. Security and privacy | Serial and registration numbers encrypted with blind index and masked; property address sealed; object-level authorisation through ledger visibility and holders; the research brief is a fixed minimal schema; assistant calls audited and unable to write; documents handled by the vault's rules; no credential fields (schemas reject unknown fields). Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every tenant table; depreciation defaults and durable merchants are shared, versioned reference data; household settings and overrides are tenant rows; no global state. | Pass |
| XII. UI and brand consistency | Only inventory components (Table, Tabs, Card, Badge, FactStatusBadge, Freshness line, Money, Dialog, Combobox, Form layout, Empty State, Alert, Drawer); no new component. Status by icon and word; unknown shown as "Unknown" with reason; money as ₹1,23,450.00; read DESIGN_RULES.md checklist before building; axe in both modes. | Pass |
| Money & Ledger Rules | `Decimal` only, `NUMERIC(19,4)`, INR 2 places `ROUND_HALF_UP`; percentages `NUMERIC(7,4)`; no float in depreciation (integer exponent). Postings reuse the F01 templates; no new template needed beyond the system accounts. | Pass |
| Technology stack | Mandated stack; no addition. | Pass |

**Gate result**: Pass. No complexity violation. The open questions below do not block planning.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| Cross-household or cross-member access to assets, values or claims | RLS, tenant-scoped repositories, object-level visibility via ledger parties and asset holders; isolation tests per endpoint and role (SC-007) |
| Assistant writes or distorts a valuation | No assistant write path; proposals are pending until a person accepts; accept refuses the assistant principal; every brief, proposal and decision audited; proposals expire in 90 days |
| Assistant brief leaks identifiers | Fixed response schema with `additionalProperties: false`; no serial, registration, holders, accounts or documents; contract test asserts the field set |
| Identifier exposure (serial, registration, address) | Field-level encryption, blind index, last-four masking in responses, logs and audit; address sealed |
| Invoice or reader content trusted blindly | Reader output is suggestions only; confirmation required; total mismatch shown; reader runs inside F03's sandbox |
| Double capitalisation or lost update on a purchase line | Row lock on the source line's capitalisation key; remaining amount recomputed under lock; idempotency key; property test |
| Silent value inflation in net worth | Unknown never summed as zero or cost; `/asset-values` marks unknown; stale flag; revaluation reported separately |
| Disposal used to hide income or spending | Disposal results go to a labelled system equity account; proceeds reclassified out of income only against a linked receipt; preview shows both figures; audited and reversible only by a linked reversal |
| Credential capture | No field accepts passwords, PINs, CVVs or OTPs; unknown fields rejected |

## Project Structure

### Documentation (this feature)

```text
specs/017-asset-register-warranty/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R20
├── data-model.md        # Phase 1: tables, rules, state transitions, postings
├── quickstart.md        # Phase 1: setup and 21 validation scenarios
├── contracts/
│   └── openapi.yaml     # Phase 1: /api/v1 asset contract (reuses F01 components)
├── checklists/
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── ledger/                          # F01; changed (additive)
│   └── domain/reference             # system accounts SYS-ASSETS, SYS-ASSETS-PENDING, SYS-ASSET-DISPOSAL
├── common/                          # share allocator and field-encryption helper (from F02) used here
├── documents/                       # F09; assets registers link targets asset, asset_cover, asset_claim
└── assets/                          # NEW module
    ├── domain/
    │   ├── capitalise.py            # remaining-amount, partial capitalisation, component-sum rules
    │   ├── depreciation.py          # reducing balance, whole years, Decimal
    │   ├── valuation.py             # current value selection, staleness, unknown
    │   ├── coverage.py              # status and chain text
    │   ├── suggest.py               # should_suggest rule
    │   ├── disposal.py              # ledger result, carried-value gain, labels
    │   ├── reminders.py             # lead-time dates
    │   └── reference/               # depreciation_defaults_v1.json, durable_merchants_v1.json
    ├── application/
    │   ├── register.py, purchases.py, holders.py, covers.py, claims.py
    │   ├── valuations.py            # owner valuations, proposals, research brief
    │   ├── vehicles.py, properties.py, expiries.py, disposal.py
    │   ├── suggestions.py           # handler for EntriesPosted, sweep
    │   ├── readings.py              # AssetDocumentReader port use
    │   ├── reminders.py             # feed for F10
    │   ├── values.py                # feed for F07
    │   └── settings.py
    ├── infrastructure/
    │   ├── models.py, migrations/   # tables, share-sum and component-sum triggers, RLS, append-only triggers
    │   ├── ledger_gateway.py        # the only code that calls ledger.application
    │   ├── tasks.py                 # nightly suggestion sweep, proposal expiry
    │   ├── apps.py                  # registers vault link targets, subscribes to EntriesPosted
    │   └── management/commands/     # load_f15_fixtures
    └── api/
        └── views.py, serializers.py, urls.py

backend/tests/
├── unit/assets/, property/assets/, integration/assets/, contract/, isolation/, acceptance/assets/

frontend/src/
├── app/assets/                      # register, new, [id], suggestions
├── app/warranties/                  # coverage view
├── app/settings/assets/             # threshold, lead times, depreciation rates
└── components/assets/               # compositions only: AssetSummaryRow, ValueLabel, CoverageText, DisposalPreviewPanel

tests/fixtures/anonymised/f15/       # synthetic invoices, purchase history, assistant proposal samples
```

**Structure Decision**: The F01 web-application layout with a new `assets` module. The ledger, vault
and accounts modules gain only registrations and additive system accounts; the dependency points one
way (assets → their public interfaces).

## Changes to other modules and docs (for `/speckit-tasks`)

1. **F01 ledger**: add system accounts `SYS-ASSETS`, `SYS-ASSETS-PENDING`, `SYS-ASSET-DISPOSAL`;
   confirm `reclassification` supports linking to many source lines and a same-type system-account
   exception for `SYS-ASSETS-PENDING` (F02 R8 already allows one system side).
2. **F02 / common**: confirm the share allocator and field-encryption helper are in `pfm.common`; move
   them there if not.
3. **F09 vault**: `assets` registers three link targets; the link locator carries a role.
4. **F05 loans** (when planned): disbursal to a seller posts to `SYS-ASSETS-PENDING` (OQ2).
5. **F19 cards** (when planned): expose the EMI plan id for linking.
6. **F10 obligations** (when planned): consume `/asset-reminders` (and `reminders.upcoming`) to create
   reminders and AMC renewal obligations.
7. **F07 net worth** (`010`): take asset values from `assets.application.values`, exclude `SYS-ASSETS`
   child balances from the ledger sum, and report revaluation under other movements; list unknown
   assets (FR-013, FR-014).
8. **F16 insurance**: link `insurance_policy_id`; until then the policy is a vault document.
9. **F22 property** (`019`): build on `PropertyDetails` by `asset_id`.
10. **design-system (022)**: no new components; document the "Unknown value" and "Estimate" label
    patterns if not already in `patterns.md`.
11. **import-linter**: add the `assets` contract; **docs**: update `docs/architecture.md`.

## Open questions

Each has a provisional design so planning is not blocked; the owner or the named feature should
confirm.

- **OQ1 Gain basis on disposal.** US7 expects a ₹40,000 gain against book value (₹2,80,000), but the
  ledger carries cost (₹8,00,000). Provisional: show both, "result against cost" (ledger fact) and
  "gain or loss against carried value" (estimate-labelled), and put the cost-based result in
  `SYS-ASSET-DISPOSAL`. Alternative: post every accepted valuation to a revaluation reserve so the
  ledger carries value (R2). Confirm which figure reports should treat as "the" gain.
- **OQ2 Loan disbursed to a seller.** F05 only says the disbursal is "recorded as the purchase of the
  asset (for F15)". Provisional: F05 debits `SYS-ASSETS-PENDING`; registration reclassifies from it.
  Needs agreement in F05's plan.
- **OQ3 Depreciation granularity.** The spec example fits whole completed years. Provisional: step on
  each purchase anniversary. Confirm whether a smoother daily or monthly curve is wanted (harder to
  verify by hand).
- **OQ4 Merchant and category identity.** F04 owns merchants and the category tree. Provisional:
  durable categories by starter-tree `template_ref`, merchants by normalised description text.
  Confirm F04's interface when it is planned.
- **OQ5 F10 intake.** Provisional: F10 pulls `/asset-reminders`. Confirm F10 does not instead expect
  producers to push obligations.
- **OQ6 Category "other".** No default depreciation rate, so value is unknown until a valuation or a
  household rate exists. Confirm that is acceptable.
- **OQ7 Assistant connector.** The brief and proposal endpoints assume F18 gives the assistant a
  distinct, read-mostly principal with per-integration authorisation. Confirm against F18's plan, and
  whether registration state code may be shared (used-vehicle guides need a state).
- **OQ8 Document reader port.** F03 has no plan yet; `AssetDocumentReader` is provisional. Confirm
  its signature and where reader output suggestions are stored.
- **OQ9 Tax.** Holding period and gain on sale may matter to F14 (capital gains). Purchase and
  disposal dates are kept; no tax logic is in scope here.
- **OQ10 Currency.** Assets are INR only in this plan. Confirm foreign-currency purchases are
  capitalised at their INR posting value (F02 already carries INR values).
- **OQ12 Gold jewellery detection.** There is no jewellery category, so the redirect (T024a) triggers on an explicit owner choice or a shared keyword list. Confirm that is acceptable, and whether F06 (investments) offers a hand-off link.
- **OQ13 Durable categories.** T037a adds missing starter-tree nodes (Electronics, Appliances, Furniture, Vehicles) if absent; confirm F04 (categorisation) keeps those names.
- **OQ11 Vehicle sale before a valuation exists.** If carried value is unknown at disposal, the gain
  is shown as unknown (not zero). Confirm that is acceptable for reports.

## Post-Design Constitution Re-check

- **data-model.md**: every tenant table has `tenant_id` and RLS; money is `NUMERIC`; no table stores a
  live value or balance (disposal snapshots are named point-in-time evidence); valuations are
  append-only and carry method, source and date; reference data is separate from tenant data; share
  and component sums are database-checked.
- **contracts/openapi.yaml**: decimal-string money, cursor pagination, Idempotency-Key on every
  creating POST, problem details; no endpoint edits cost or deletes history; no serial or registration
  number is readable; the research brief schema is closed; accept refuses the assistant principal.
- **quickstart.md**: covers the non-negotiable scenarios: spending falls and net worth is unchanged,
  no entry edited, locked-period fallback, partial and concurrent capitalisation, estimates labelled
  and unknown not zero, assistant propose-then-accept, disposal figures, return reversal, isolation,
  accessibility and speed.

Result: **Pass**, with no new deviations.

## Complexity Tracking

No violations to justify.
