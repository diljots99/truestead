# Implementation Plan: Tax Planner

**Branch**: `016-tax-planner` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/016-tax-planner/spec.md`

> **Numbering note.** The spec's "Depends on" and "Feeds" lines use feature-catalogue numbers
> (F05 Loans, F06 Investments, F09 Vault, F10 Obligations, F11 Forecast, F13 EMI optimizer). The
> spec directories use different numbers. This plan names modules by what they do and, once, maps
> them: Loans = `007-loan-management`, Investments = `009-investment-portfolio`, Vault =
> `003-document-vault`, Statement ingestion/readers = `004-statement-ingestion`, Obligations =
> `008-bills-obligations`, Forecast = `012-cash-flow-forecast`, EMI optimizer = `015-emi-optimizer`.

## Summary

The tax planner estimates each household member's income tax for a financial year under the old and
the new regime side by side, from facts other modules already hold. It assembles income by head,
assembles deductions by section with limits and remaining room, totals tax already paid (TDS, advance
tax, self-assessment), builds the advance-tax schedule, reconciles with AIS/26AS, runs what-if
scenarios, and exports a summary pack for the chartered accountant. Every figure names its
assessment year, regime, sections and rule-set version, and is labelled an estimate.

The approach (details in [research.md](research.md)):

- A new `tax` module in the Django modular monolith. Its core is a **pure-Python rule engine** that
  interprets a **declarative rule set** (JSON, one per assessment year). No slab, rate, limit, date or
  threshold is written in code; they are all data (spec Assumptions).
- **Rule sets are versioned reference data**: drafted by the owner's assistant through the connector
  with an official source link on every rule, checked against worked examples in the platform,
  approved by the owner, optionally verified by a CA. No approved rule set → no estimate.
- **Facts stay where they live** (Principle I). The tax module reads other modules only through
  ports into their public application interfaces. It stores only tax-specific data: profile,
  confirmations of "possibly eligible" payments, owner-entered figures, tax payments' classification,
  AIS items and their match status, advance-tax schedule, saved estimate snapshots and exported packs.
- **Reproducibility**: a saved estimate freezes its input facts, its rule-set version and its
  result. Re-running the engine on the frozen inputs must give identical output (SC-003).
- **Live estimates are computed on read**; only saved snapshots are stored.
- **What-if** is a stateless computation over base facts plus hypothetical items. It never writes
  tax or ledger records.
- **Nothing is filed and nothing is paid** (FR-021). Advance-tax instalments become obligations in
  the obligations module; a payment counts as paid only when matched to a ledger transaction.
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same
as F01.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, django-allauth (re-auth for export and rule-set
  approval), Celery 5 and Redis 7 (pack generation, rule-set checks, advance-tax obligation sync),
  `cryptography` (field encryption of PAN), `jsonschema` (rule-set schema validation), `openpyxl`
  (Excel pack) and `reportlab` (PDF pack) — **new**; `jsonschema`, `openpyxl` and `reportlab` are the
  only new dependencies (research R3, R14). No AI provider is called by this feature.
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js, and the Truestead design system.

**Storage**: PostgreSQL 17, `NUMERIC` money, row-level security on every tenant table. Rule-set
content is shared reference data (not tenant-owned, read-only to the application role); approvals,
profiles and everything else are tenant tables. Packs are stored in the vault (documents module).

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (monotonicity of
tax in income, regime comparison consistency, what-if isolation, determinism of the engine),
Testcontainers-Postgres, schemathesis, import-linter; Vitest with Testing Library and Playwright
with axe. **Independent oracle**: a second, deliberately naive test-only calculator written from the
worked examples, so SC-001's "independent computation" is real (research R12).

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals**:
- Both-regime estimate for one member, including fact assembly, in under 3 s (SC-005's 15 s covers
  the screen, network and rendering).
- What-if recomputation in under 1 s (engine only; facts are cached for the request).
- Summary pack (Excel and PDF) in under 60 s (SC-007).

**Constraints**:
- Exact decimal money, `ROUND_HALF_UP` only where the rule set names a rounding step.
- Engine is deterministic and does no I/O.
- Tax data never leaves the system (FR-023): no external calls in this module, including no AI.
- PAN encrypted at the field level and masked on display.
- No filing, no payment, no portal connection (FR-021).
- 100% coverage gate; OWASP ASVS Level 2 baseline.

**Scale/Scope**: One household, up to about 6 members with tax profiles, two financial years
(current and previous) per member, a few thousand source facts a year.

**Unknowns**: none remain. The fourteen open questions (OQ-1 to OQ-14) were resolved on 2 Dec 2026 by
the owner accepting the plan defaults; see the table at the end of this plan and research.md §Open
questions.

## Requirements coverage

| Requirement | Where it is met |
|---|---|
| FR-001–003 (estimate, label, exemptions and deductions, actual vs projected) | `tax.domain.engine`, `tax.application.estimates`; data-model `TaxEstimateSnapshot`; contract `/tax/estimates` |
| FR-004 (per person, no clubbing) | `TaxProfile` per person; `ClubbingFlag` computed; research R9 |
| FR-005–009 (income heads) | `tax.application.facts` + ports; `OwnerEntry`; research R5, R6 |
| FR-010–012 (deductions, possible eligibility, feed to EMI optimizer) | `DeductionClassification`, engine deduction step, `planning-facts` endpoint |
| FR-013–014 (taxes paid, advance tax) | `TaxPayment`, `AdvanceTaxInstalment`, obligations port |
| FR-015–016 (AIS/26AS) | `AisImport`, `AisItem`, reconciler |
| FR-015a (document readers) | `tax.domain.documents` fixes the DTOs and the tie-out rule that every reader (built-in, household assistant-built, optional AI with the owner's own key) must meet; readers and their framework live in ingestion (OQ-1, research R16); manual entry in `tax.application.documents` |
| FR-017 (what-if) | `/tax/what-ifs`, stateless |
| FR-018 (pack) | `SummaryPack`, Celery job, vault storage, audit |
| FR-019–020, FR-019a (rule sets) | `TaxRuleSetVersion` (shared), `TaxRuleSetApproval`, check service |
| FR-021–023 | Constraints above; RLS; encrypted PAN; no outbound calls (import-linter forbids network libs in `tax`) |

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F14 complies | Result |
|---|---|---|
| I. Single source of truth | Tax stores no copy of ledger, loan, investment or deposit facts. Income and deduction facts are read through ports on every computation; saved snapshots are labelled frozen views, not a second home. Unknown values (no Form 16, unknown joint-holding share) stay unknown and show as provisional or "needs confirmation". Economic responsibility never moves taxable income (FR-004). | Pass |
| II. Facts accurate and provable | Every figure carries a status (Verified from Form 16/AIS, Derived from ledger, Inferred, Owner-entered) and a source reference to the transaction, document or holding. `Decimal` only. No transaction is invented. Tax payments count only when matched to a ledger transaction. Corrections to facts happen through normal ledger flows, never in tax. | Pass |
| III. Evidence-first ingestion | Form 16, AIS, 26AS, salary slips and challans are stored unaltered in the vault by hash first, then read by F03-style readers; saved only when document totals tie out; manual entry remains. | Pass |
| IV. Categorise, plan with budgets | Uses categories and instrument types to find qualifying payments; unclassified payments go to a visible "possibly eligible — confirm" list, never hidden. What-if inputs are scenarios, not facts. | Pass |
| V. Works, easy to use | Two-column comparison first, detail one click away; plain-language sections ("80C — tax-saving investments"); SC-005 target; problem-details messages that say which fact or rule set is missing. | Pass |
| VI. Guidance never acts | Estimates name AY, regime, sections and rule-set version and carry the estimate label and the CA-governs line. What-if shows arithmetic, not advice. No filing, no payment, no portal. Instalment obligations are reminders, paid only by matching. | Pass |
| VII. Modular monolith | New `tax` module with domain / application / infrastructure / api layers. Reads other modules only through `application` ports. Domain layer imports no Django. import-linter contracts added, including "tax may not import network clients". | Pass |
| VIII. API-first | OpenAPI first (decimal-string money, cursor pagination, Idempotency-Key on creating POSTs, problem details, `/api/v1`). Frontend uses the generated client and does no money arithmetic. | Pass |
| IX. Test-proven | Test-first for the engine. Hypothesis invariants. Independent oracle. Real PostgreSQL. Golden-file tests for the Form 16, AIS and 26AS readers on anonymised documents. Isolation tests on every endpoint. 100% line and branch. | Pass |
| X. Security and privacy | Field-encrypted PAN and landlord PAN, masked by default; export and rule-set approval require re-auth; every approval, confirmation, import, export and refresh writes an audit record; no outbound calls; notification text on third-party channels carries no amounts (from the obligations module). Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` on all tenant tables with RLS. Rule-set content is shared, versioned, read-only reference data; approval is tenant-owned. No tenant-specific settings in code. | Pass |
| XII. UI and brand | Screens use tokens and the Truestead components; new components named in the Project Structure with all states; estimate label, regime marker and "not available" cells never rely on colour alone. UI checklist from `DESIGN_RULES.md` applied at build time. | Pass |
| Money & Ledger Rules | No float in any money path; engine rounding only at steps the rule set names; money stored `NUMERIC(19,4)`. | Pass |
| Scope of Records | Business income is an owner-entered figure only; company books are not kept; company salary is salary and reimbursements are not income. No GST. | Pass |
| Technology stack | Mandated stack plus three small libraries (a default-class change at most; see Complexity Tracking). | Pass |

**Gate result**: Pass. One justification is recorded in Complexity Tracking (the rule-set
interpreter).

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| Cross-household access to tax data (IDOR) | Fail-closed tenant managers, RLS on every tenant table, object-level checks (a member sees only their own profile, estimate and AIS data unless the owner role allows more), isolation tests on every endpoint (SC-008) |
| A wrong rule set silently produces wrong tax | No estimate without an owner-approved rule set; source link per rule; worked-example check must pass before approval; content hash recorded on every estimate; label shows approval state |
| A drafted rule set changes after approval | Rule-set content is immutable once published; approval is tied to the content hash; a correction is a new version |
| Prompt injection or poisoned official page content in a drafted rule set | Drafts are data only, validated against a strict JSON Schema, cannot run code, and must pass the worked-example check and the owner's review of a rendered "what changed" diff before approval |
| PAN or landlord PAN leakage | Field encryption; masked by default; unmasked only on opt-in at export with re-auth; PAN excluded from logs, audit before/after values and notifications |
| Export of the full pack to the wrong place | Re-auth, audit record, stored in the vault with link rules of F09, short-lived download token |
| Malicious AIS/26AS/Form 16 file | Goes through vault upload checks (type sniffing, size, scanning); readers are deterministic parsers with no code execution; parse failures go to review, post nothing |
| What-if altering real records | What-if endpoint has no write path; contract test asserts no table changed (SC for US6) |
| Replay or double submission | Idempotency keys on creating POSTs; unique constraints on (tenant, person, year, snapshot label), AIS import by document hash |
| Tax data sent to an external AI | The module has no AI or HTTP client; optional AI reading of documents (F03 rule) is invoked only from the documents/ingestion module with the owner's own key and redaction, and the tax module never sees the key |

## Project Structure

### Documentation (this feature)

```text
specs/016-tax-planner/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R16 and open questions
├── data-model.md        # Phase 1: tables, rule-set document shape, state transitions
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   └── openapi.yaml     # Phase 1: /api/v1/tax contract
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/tax/
├── domain/                          # pure Python, no Django, no I/O
│   ├── rules/
│   │   ├── schema.json              # JSON Schema of a rule set (R2)
│   │   ├── model.py                 # typed rule-set objects parsed from the JSON
│   │   └── examples.py              # worked-example runner used by the approval check
│   ├── engine.py                    # compute(facts, rules, regime) -> Computation
│   ├── heads.py                     # salary, house property, capital gains, other sources
│   ├── gains.py                     # holding-period classification, set-off, carry-forward
│   ├── deductions.py                # section limits, regime availability, remaining room
│   ├── slabs.py                     # slab tax, rebate (incl. marginal relief), surcharge, cess
│   ├── advance_tax.py               # schedule, shortfall, interest estimate
│   ├── reconcile.py                 # AIS/26AS item matching
│   ├── compare.py                   # regime comparison and difference
│   ├── whatif.py                    # apply hypothetical items, report deltas
│   ├── clubbing.py                  # flag-only detection rules
│   ├── exemptions.py                # exemptions by section from Form 16 or owner-entered figures
│   ├── foreign.py                   # foreign holdings/accounts listing and flags (no tax computed)
│   └── documents.py                 # parsed-document DTOs (Form 16, slip, challan, AIS, 26AS) and tie-out rule
├── application/
│   ├── ports.py                     # LedgerFacts, DepositFacts, LoanFacts, InvestmentFacts,
│   │                                #   TaxDocuments, Obligations, Forecast, PersonDirectory
│   ├── facts.py                     # assembles Facts from ports + OwnerEntry + classifications
│   ├── estimates.py                 # live estimate, save, refresh, drill-down
│   ├── deductions.py                # list, confirm, reject possibly-eligible
│   ├── payments.py                  # TDS/advance/self-assessment totals, challan matching
│   ├── advance_tax.py               # schedule build and obligation sync
│   ├── ais.py                       # import, compare, explain, link
│   ├── whatif.py
│   ├── packs.py                     # build, store, audit
│   ├── rulesets.py                  # draft ingest, check, approve, verify, diff, refresh notice
│   ├── planning_facts.py            # public interface for the EMI optimizer
│   ├── documents.py                 # manual entry of document figures; reader-output intake
│   ├── access.py                    # object-level visibility: owner sees all, member sees own
│   ├── auditing.py                  # audit-record writers for tax events
│   └── events.py                    # domain events: RuleSetPublished, EstimateSaved, ...
├── infrastructure/
│   ├── models.py, migrations/       # tables, RLS, append-only triggers, shared-table grants
│   ├── ports_impl/                  # adapters calling other modules' public interfaces
│   ├── pdf_pack.py, xlsx_pack.py    # renderers
│   ├── tasks.py                     # Celery: pack build, obligation sync, rule-set check
│   └── management/commands/         # tax_load_rule_set, tax_check_rule_set
└── api/
    └── views.py, serializers.py, urls.py

backend/pfm/ingestion/readers/tax/   # (module owned by statement ingestion; see OQ-1)
├── form16.py, ais.py, form26as.py   # built-in readers; output DTOs defined by tax.application

backend/tests/
├── unit/tax/                        # engine and domain with fakes
├── property/tax/                    # Hypothesis
├── oracle/tax/                      # independent naive calculator and worked examples
├── regression/tax/                  # stored per-engine-version fixtures that must still reproduce
├── integration/tax/                 # PostgreSQL, RLS, triggers, pack generation
├── contract/                        # schemathesis against contracts/openapi.yaml
├── isolation/                       # cross-household and cross-member
└── acceptance/tax/                  # SC-001 to SC-008 on seeded profiles

frontend/src/
├── app/tax/                         # page: year + person switcher, comparison
│   ├── deductions/, paid/, advance/, ais/, what-if/, pack/, rules/
└── components/tax/                  # RegimeComparison, LineWithSection, EstimateLabel,
                                     #   DeductionRoomBar, AdvanceTaxTable, AisMatchList,
                                     #   WhatIfPanel, RuleSetReview

tests/fixtures/anonymised/f14/       # synthetic Form 16, AIS, 26AS, challans; synthetic rule set
                                     #   (invented numbers; never a real year's rates)
```

**Structure Decision**: F01's layout, with a new `tax` module. Cross-module reads go through ports
implemented as adapters in `tax/infrastructure/ports_impl`, so the domain and application layers can
be tested with fakes before the modules they read (loans, investments, obligations, forecast) exist.

**New UI components** (Principle XII). Checked against `design-system/components.md`: the inventory has
Table, Card, Badge, Alert, Dialog, Money, FactStatusBadge and MaskedNumber, and no progress or meter.
- `RegimeComparison`: a Table cannot align the rows of two regimes with differing lines (an old-only
  deduction is "not available" in the new column) under one difference banner, and two Cards break
  row alignment. It is composed from Table, Money, FactStatusBadge and Alert, with all states.
- `DeductionRoomBar`: the inventory has no progress or meter; it shows limit, used and room with a
  text equivalent, and never relies on colour alone.
- `LineWithSection`, `EstimateLabel`, `AdvanceTaxTable`, `AisMatchList`, `WhatIfPanel` and
  `RuleSetReview` are compositions of existing components, not new primitives.
Reasons in research R13.

## Post-Design Constitution Re-check

- **data-model.md**: no tax-owned table duplicates another module's facts; all tenant tables carry
  `tenant_id` and RLS; rule-set content is shared and immutable; saved snapshots, approvals,
  confirmations and imports are append-only or versioned; money is `NUMERIC`; PAN is encrypted.
- **contracts/openapi.yaml**: decimal-string money, cursor pagination, Idempotency-Key on creating
  POSTs, problem details; export and approval require re-auth; no delete of saved snapshots or
  approvals; the what-if endpoint is a pure POST without side effects (documented as safe).
- **quickstart.md**: covers the scenarios that test the non-negotiable rules: determinism and
  reproducibility, no-estimate-without-approval, what-if isolation, PAN masking, export audit, and
  cross-household refusal.

Result: **Pass**, with no new deviations.

## Open questions (all resolved)

Full text in [research.md](research.md#open-questions). All fourteen were resolved on 2 Dec 2026
("Owner decision 2 Dec 2026: accept plan default"). None is open.

| # | Question | Resolution |
|---|---|---|
| OQ-1 | Do the Form 16, AIS and 26AS built-in readers belong to statement ingestion (004, which owns the F03 reader framework) or to tax? | Resolved. Owner decision 2 Dec 2026: accept plan default. Ingestion owns the framework and the readers; tax defines the DTOs they must emit and ships golden-file tests for them |
| OQ-2 | What exactly is "the connector" through which the assistant drafts a rule set? | Resolved. Owner decision 2 Dec 2026: accept plan default. An authenticated owner-scope API endpoint (`POST /tax/rule-set-drafts`) that accepts a rule-set JSON; the connector is just a client of it |
| OQ-3 | Interfaces of loans (007), investments (009), obligations (008) and forecast (012) are not planned yet | Resolved. Owner decision 2 Dec 2026: accept plan default. Ports in `tax.application.ports` define what tax needs; those plans must provide them or the adapters change |
| OQ-4 | HRA, 80GG, perquisites, leave travel and other salary exemptions: in v1 or flagged for the CA? Spec lists "rent paid without HRA" only as an edge case | Resolved. Owner decision 2 Dec 2026: accept plan default. The rule set can express them as exemption rules with owner-entered inputs; v1 engine supports only exemptions that take a Form 16 figure or an owner-entered figure, no formula-driven HRA |
| OQ-5 | Default for unknown shares on joint items | Resolved. Owner decision 2 Dec 2026: accept plan default. Excluded and shown as "needs confirmation" until the owner confirms shares |
| OQ-6 | Interest estimate on late advance tax: v1 or later? | Resolved. Owner decision 2 Dec 2026: accept plan default. Implemented as a rule kind; shown only when the rule set defines it |
| OQ-7 | Snapshot policy: manual only, or also automatic at 31 March and on filing deadlines? | Resolved. Owner decision 2 Dec 2026: accept plan default. Manual save plus a prompt at year end; no silent snapshots |
| OQ-8 | Can non-owner members export their own pack or see others' estimates? | Resolved. Owner decision 2 Dec 2026: accept plan default. A member sees and exports only their own estimate; the owner sees all |
| OQ-9 | Which years can be estimated? Spec says "current and previous" | Resolved. Owner decision 2 Dec 2026: accept plan default. Any year with an owner-approved rule set; the UI offers the current and previous year first |
| OQ-10 | Who publishes rule-set content into the shared table in single-tenant mode? | Resolved. Owner decision 2 Dec 2026: accept plan default. The same service the owner approves through, running under a dedicated database role; revisited for SaaS |
| OQ-11 | Loss carry-forward across years: owner-entered only (spec), but may the platform carry forward from its own saved prior-year snapshot? | Resolved. Owner decision 2 Dec 2026: accept plan default. Owner-entered only; offer "use last year's computed carry-forward" as a suggestion the owner confirms |
| OQ-12 | Residency status other than resident individual and HUF/AOP: flagged only | Resolved. Owner decision 2 Dec 2026: accept plan default. Non-resident or other status → no estimate, shows "flagged for your CA" |
| OQ-13 | Does the new-regime default / opt-out choice need to be stored per person (as a filing election)? | Resolved. Owner decision 2 Dec 2026: accept plan default. Not stored; both regimes are always shown; the choice itself is not an action the platform takes |
| OQ-14 | Spec SC-001 requires verification of at least one year by a chartered accountant, while the 2026-11-28 clarification says CA verification is optional because the CA may never use the software. Is the CA check a release gate for SC-001 or a recommendation? | Resolved. Owner decision 2 Dec 2026: accept plan default. Treated as a manual acceptance step recorded in the hand-over notes; SC-001's automated part (oracle equality) is built regardless; no release gate is assumed |

## Complexity Tracking

| Deviation | Why needed | Simpler alternative rejected because |
|---|---|---|
| A declarative rule-set interpreter (JSON schema plus engine) instead of Python code per year | FR-019/019a require rules to be data, versioned, drafted by an assistant, approved by the owner and reproducible; tax code in Python would need a deploy per budget and could not be owner-approved | Per-year Python modules fail the "drafted by assistant, approved by owner" workflow and mix rules with code |

## Amendment from F06 (Investment Portfolio)

F14 reads investment tax inputs from `pfm.investments.application.public` only:
`realised_gains(fy_start_year)`, `income_summary(fy_start_year)`,
`foreign_asset_statement(calendar_year)` and `section_80c_contributions(fy_start_year)`. F06 supplies
facts (acquisition date and cost, sale date and proceeds, the holding-period days); F14 owns every
tax rule, rate and classification.
