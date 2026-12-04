# Implementation Plan: Investment Portfolio

**Branch**: `009-investment-portfolio` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/009-investment-portfolio/spec.md` (catalogue F06)

## Summary

F06 records every investment the household holds (mutual funds and SIPs, stocks and ETFs, gold and
silver, SGBs, EPF, PPF, NPS, bonds, REITs and InvITs, crypto, peer-to-peer lending, post-office
schemes, foreign holdings and unlisted shares) from source statements, and shows for each holding its
**cost** and its **market value** as separate figures, each with source, date and fact status. It
computes XIRR, CAGR and absolute return only from recorded cash flows and official prices, shows asset
allocation with an optional target, and a retirement view of EPF, PPF and NPS.

The approach (see [research.md](research.md)):

- A new `pfm.investments` module (domain, application, infrastructure, api). It uses the ledger only
  through `pfm.ledger.application`. Each holding is backed by one ledger asset account holding its
  **cost**; market value and unrealised gain are **never posted**, only computed (R2).
- Lots, FIFO cost, realised gains and corporate actions come from a deterministic **replay** of each
  holding's transactions; no remaining-units column exists (R5).
- Purchases, sales and income post the holding side against an **investment cash-in-transit** account
  and are joined to the bank's own line by a confirmed match that reclassifies the bank line, so
  nothing is counted twice (R3).
- Published prices come from **complete public files** (AMFI NAV, exchange end-of-day, NPS NAV,
  bullion rates) stored as shared reference data, so fetching reveals nothing about the household (R6).
- Valuation is one pure function with explicit statuses (Verified, Derived, Inferred, Unknown) and a
  stale flag; unvalued holdings are excluded from totals and counted (R7, R12).
- XIRR, CAGR and the foreign price/currency split use `Decimal` only, checked against an independent
  oracle in tests (R8, R13).
- Imports plug into F03's pipeline as statement kinds with unit/balance gates (R11). Pledged gold links
  to F05 loans, SIP instalments to F10 obligations (R14, R15).
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml); what F06 needs
  from F03 and the neighbour modules is in [contracts/ingestion-port.md](contracts/ingestion-port.md).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01 and F02.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, django-allauth (re-auth), Celery 5 and Redis 7
  (price fetch, back-fill, SIP checks, nightly discrepancy checks), `cryptography` (identifier
  encryption), `defusedxml` (already added by F02) and the standard library for file fetches. The PDF
  text layer for the CAS comes from F03's chosen library; F06 adds no PDF dependency of its own.
  **New runtime dependencies: none.** Test-only: `pyxirr` (independent XIRR oracle, R8).
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js, the Truestead design system. A chart: whatever F07 and the design system pick for the
  validated palette (R16); F06 does not choose a charting library of its own (O-10).

**Storage**: PostgreSQL 17, `NUMERIC` money (19,4), quantities (30,18), prices (24,8), rates (20,10);
row-level security on every tenant table. Shared reference tables (instruments, published prices,
asset-class map, bullion-purity factors, post-office scheme rules, business calendar) are not
tenant-owned and are read-only to the application role.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis, Testcontainers-
Postgres, schemathesis, import-linter; Vitest with Testing Library and Playwright with axe.

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals** (R17; household of about 150 holdings, 15,000 transactions):
- Portfolio summary (total cost, total value, overall XIRR, allocation): under 3 s (SC-007 allows 10 s).
- Holding detail with lots: under 500 ms. XIRR for 500 flows: under 100 ms.
- Monthly CAS import to posted: under 3 minutes of owner time when the gate passes (SC-005).
- Daily price refresh for all sources: under 5 minutes of background time.

**Constraints**:
- Exact decimal money, quantities, prices and returns; no floats in `pfm/`.
- No stored values, balances or remaining units; no posted market-value adjustments.
- Posted ledger entries are never edited (reversal, reclassification and linking only).
- Price retrieval sends nothing derived from household data (FR-017, SC-008).
- No order, trade or transfer can be initiated (FR-029).
- 100% coverage gate. OWASP ASVS Level 2.

**Scale/Scope**: One household, about 150 holdings across 10 types, about 300 investment transactions a
month at peak (SIPs and broker trades), 10 years of history.

**Dependencies on other features** (each is a gate for `/speckit-tasks` ordering):
- **F01 / F02 (implemented or planned)**: `ledger.application` (templates, reclassification,
  `accounts_port`), F02 `ExchangeRate`, F02 matching function, F02 deposit read model, and the share
  validation moved to `pfm.common.shares` (R10). F06 also adds ledger system accounts, templates and
  category nodes (R2).
- **F03 (spec only, no plan yet)**: the statement-kind extension point and pluggable gate
  ([contracts/ingestion-port.md](contracts/ingestion-port.md)). **Required for US1, US3, US6 imports** (decided: F03 provides it, O-01).
  Manual entry (FR-008) and valuation do not depend on it, so US2 and US4 can be built first on manual
  data.
- **F09 Document vault (003)**: originals, saved CAS passwords, invoice links.
- **F05 Loans (007, spec only)** and **F10 Obligations (008, spec only)**: ports defined here with
  fakes; real adapters when those plans exist.
- **Cross-feature edits**: tasks T007–T010 change F01/F02 code (share validation, two F02 read functions, ledger system accounts and categories). They must be coordinated with the F01/F02 task lists so each change is made once.
- **F14 Tax (016)**: reads realised-gain lots and the foreign-asset statement; F06 defines the DTOs.

Decisions are in research.md (R1–R20). Items that could not be settled from the spec are listed under
**Open questions** below (all resolved by the owner on 2 Dec 2026).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F06 complies | Result |
|---|---|---|
| I. Single source of truth | Every investment type in scope is representable, including closed holdings (zero-unit folios stay in history). Values, returns, allocation and retirement figures are computed on read from facts; only statement-stated and owner-estimate values are stored, as dated evidence. Unknown prices, purity, cost and rates are Unknown, never zero, and unvalued holdings are listed (R7, R14, R16). Legal holders and responsibility shares are recorded separately, effective-dated; views default to responsibility with a legal toggle and mark items in others' names (R10). | Pass |
| II. Facts accurate and provable | All postings use named ledger templates (R2) and balance. Cost sits in the ledger; market value is a labelled derivation and never an invented transaction. Realised gains post from persisted FIFO allocations; re-allocation after a back-dated import is a reversal and re-post, never an edit (R5). Every transaction stores document id and page/row provenance (R11). Every value carries Verified, Derived, Inferred or Unknown. Returns are Unknown when a start or end value is Unknown (R8). Quantities never rounded before final money (R4). | Pass |
| III. Evidence-first ingestion | Originals go to the vault first; the gate checks units and balances exactly; failures post nothing and go to review; overlapping statements de-duplicate by natural key; quantity differences are discrepancies the owner resolves, never silent adjustments (R11). Manual entry for facts without documents. | Pass |
| IV. Categorise everything | Dividends, interest, distributions and realised gains post to new category nodes (`category_template_v3`); transfers into holdings are excluded from spending by construction (SC-004). Projections (SGB expected interest, EPF projection, post-office accrual) are labelled with assumptions. | Pass |
| V. Works, easy to use | Monthly CAS import under 3 minutes (SC-005). Plain-language screens with accounting detail one click away. Multi-step operations (import post, switch, re-allocation, cash-leg match) are atomic. Discrepancies, unmatched cash legs, unvalued and stale holdings are always visible. | Pass |
| VI. Guidance never acts | Allocation drift is shown as facts with no buy/sell wording (FR-026). No order or trade route exists; a contract test asserts it (R18). Re-allocation and cash-leg matches wait for the owner except the narrow exact-match auto-link, which is marked and undoable. | Pass |
| VII. Modular monolith | New `pfm.investments` module with four layers; uses only `ledger.application`, `accounts.application`, `identity.application`, `audit.application`, `documents.application` and `ingestion.application`. Outbound ports to loans and obligations are interfaces in `investments.application` implemented by adapters when those modules exist. Other modules read F06 only through `investments.application` DTOs. One posting template per event. import-linter contracts extended. The shared-kernel move to `pfm.common.shares` is called out (R10). | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) is written before the UI; reuses F01 Money, Problem, cursor and Idempotency-Key components; money as decimal strings with currency; quantities and prices as decimal strings; creating POSTs take an Idempotency-Key. | Pass |
| IX. Test-proven correctness | Test-first replay, FIFO, returns, valuation and FX split; Hypothesis properties (R19); golden files for every reader; PostgreSQL integration; contract, isolation, boundary and acceptance tests for SC-001..SC-009; 100% line and branch. The XIRR oracle uses floats only under `tests/oracles/`, outside the lint scope (R8). | Pass |
| X. Security and privacy | Identifiers encrypted, masked, blind-indexed, reveal audited (R18). Price fetches are complete public files with no household data, verified by an outbound-request test (SC-008). No credentials, OTPs or broker tokens are accepted or stored. Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every tenant table. Instruments, prices, asset-class map and rule tables are shared, versioned, read-only reference data (R6, R9). Per-tenant settings (stale threshold, unmatched-leg days, targets). | Pass |
| XII. UI and brand consistency | Screens use the inventory (Table, Card, Badge, Tabs, Drawer, Dialog, Alert, Empty State, Combobox, Select, Money, FactStatusBadge, Freshness line, ShareEditor). New components, each needing the written reason and every state at build time (listed in "UI plan"): `HoldingValueCell`, `LotTable`, `AllocationChart`, `ReturnBreakdown`. Charts use the validated palette (max 5 series) with "View as table"; colour never the only cue; axe in light and dark. | Pass |
| Money & Ledger Rules | `NUMERIC` everywhere; `ROUND_HALF_UP` at named boundaries only (valuation final step, posting amounts, INR conversion); no float or `FloatField` in `pfm/`. | Pass |
| Technology stack | Mandated stack only; no new runtime dependency. | Pass |

**Gate result**: Pass. No violations. Complexity Tracking lists two judgement calls, not violations.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| Price fetches reveal holdings to a third party | Complete public files only; the adapter port takes a date, never an instrument; an automated test records every outbound request in a full refresh and asserts none contains a tenant identifier, ISIN or symbol it was not already publishing (SC-008) |
| Identifiers (folio, demat, PRAN, UAN, PPF, wallet address) exposed in responses, logs, exports or notifications | `last4` only is serialised; ciphertext in a column no serializer reads; blind-index search; audited re-auth reveal, rate-limited; log allow-list excludes them; a contract test scans every response schema for full-identifier fields |
| Poisoned or wrong prices or rates (a bad file) | Fixed publisher hosts over TLS; schema and range checks; a day-on-day move above a threshold (equity 40%, NAV 25%, gold 10%) is quarantined for review, not used; prices are immutable and superseded by dated rows; the used price and its date are always shown |
| A malicious or malformed statement (PDF/XML bombs, crafted CAS) | F03 sandboxed extraction and size limits; `defusedxml`; reader output is validated by the gate before anything posts |
| Wrong cash-leg match | Auto-link only for a sole, exactly equal candidate; everything else is a proposal with reasons; matches are undoable (a new linking row) and listed for review |
| Silent quantity drift | Discrepancies are persisted, visible and block "reconciled" status; the platform never writes an adjustment on its own (FR-007) |
| Cross-household access | Fail-closed tenant managers, RLS, isolation tests on every endpoint (SC-009) |
| Order or trade initiation | No such route, no broker credentials or tokens in any schema; contract test asserts absence (FR-029) |
| Credential capture by mistake | No password, PIN, OTP or API-key fields except F03's statement-password and AI-key handling; serializers reject unknown fields |
| Pledge tampering (selling pledged gold) | Domain rule blocks sale or transfer of an item with an open pledge; audited |

## Project Structure

### Documentation (this feature)

```text
specs/009-investment-portfolio/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R20
├── data-model.md        # Phase 1: tables, rules, state transitions, posting templates
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   ├── openapi.yaml     # Phase 1: /api/v1 investments contract (reuses F01 components)
│   └── ingestion-port.md# Phase 1: what F06 needs from F03, F05, F10, F02 and what it offers F07/F14/F05
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── common/
│   └── shares.py                    # MOVED/NEW from accounts.domain: share-set validation (R10)
├── ledger/                          # F01/F02; extended (R2)
│   ├── domain/templates.py          # + investment_* templates
│   ├── domain/system_accounts.py    # + SYS-REALISED-GAIN, SYS-INVEST-TRANSIT, SYS-UNTRACKED-FUNDING
│   └── infrastructure/reference/category_template_v3.json
├── accounts/application/            # + deposit_valuations(as_of), match_candidates(...) public functions
└── investments/                     # NEW module
    ├── domain/                      # pure Python: replay, lots, FIFO, corporate actions, valuation rules,
    │                                #   returns (XIRR/CAGR), FX split, allocation, retirement, SIP, gates
    ├── application/                 # holdings, transactions, imports, prices, valuation, returns,
    │                                #   allocation, retirement, metals and pledges, SIPs, discrepancies,
    │                                #   cash-leg matching; ports: ObligationsPort, LoansPort
    ├── infrastructure/              # models, repositories, migrations (RLS, triggers, raw-SQL FKs),
    │   │                            #   crypto, Celery tasks, price-source adapters, readers
    │   ├── price_sources/           # amfi.py, exchange_eod.py, nps.py, bullion.py, crypto.py, foreign_eod.py
    │   ├── readers/                 # cas_mf, cas_demat, epf_passbook, nps_statement (built-in definitions)
    │   └── reference/               # asset_class_map_v1.json, purity_factors_v1.json, post_office_rules_v1.json
    └── api/                         # DRF views, serializers, URL routes

backend/tests/
├── unit/investments/                # domain services with fakes
├── property/investments/            # replay, returns, FX split, allocation
├── oracles/                         # test-only independent XIRR (pyxirr, Fraction bisection)
├── integration/investments/         # PostgreSQL: RLS, triggers, FKs, adapters against stored samples
├── contract/                        # schemathesis against contracts/openapi.yaml
├── isolation/                       # cross-tenant and cross-member access for every endpoint
└── acceptance/investments/          # SC-001..SC-009 on the representative portfolio

frontend/src/
├── app/investments/                 # portfolio, holdings/[id], import, allocation, returns, retirement,
│                                    #   gold, sips, discrepancies, cash-legs, targets
└── components/investments/          # HoldingValueCell, LotTable, AllocationChart, ReturnBreakdown, ...

tests/fixtures/anonymised/f06/       # CAS (CAMS/KFin and demat), tradebook, EPF, NPS, price files, rates
```

**Structure Decision**: The F01/F02 web-application layout with one new backend module `investments`,
as the constitution names it. Dependencies point one way: investments → ledger, accounts, documents,
ingestion; F05, F07, F14 and F10 reach F06 through `investments.application` only.

### UI plan (Principle XII; details at `/speckit-tasks`, rules in `DESIGN_RULES.md`)

Screens: Portfolio (totals, allocation, returns, unvalued note), Holding detail (tabs: Summary, Lots,
Transactions, Returns, Documents), Import (upload, gate result, review), Allocation (chart with table
view, target and drift), Returns (period picker, cash-flow list), Retirement, Gold and silver (items,
pledge status), SIPs, Discrepancies, Unmatched cash legs.

- Existing components do most of the work: Table, Tabs, Card, Badge, FactStatusBadge, Money, Freshness
  line, Alert (unvalued and stale notes), Drawer (lot detail), Dialog (confirm re-allocation),
  ShareEditor (holders).
- **New components** (each needs a written reason and all eight states at build time):
  - `HoldingValueCell` — a Money cell that also shows source, price date, status badge and stale flag;
    Table cells cannot carry the combination without repeating it.
  - `LotTable` — lots with date, units, cost per unit, remaining units and holding period; needs a
    per-lot "after split" explanation row.
  - `AllocationChart` — validated palette, 4 series plus "Other classes", direct labels and patterns,
    "View as table" (WCAG 1.1.1).
  - `ReturnBreakdown` — the return, its dates, start and end values and the cash-flow list in one
    expandable panel.
- Voice: unknown values read "Value unknown: no published price" and totals read "excludes 2 items";
  no word of advice appears in drift ("5 points above target", never "sell").

## Open questions: all resolved

Every question below was put to the owner. **Owner decision 2 Dec 2026: accept plan default** for O-01 to O-15: the plan's
stated approach stands. The "Resolution" column is that approach. Follow-up work in other features is tracked as
tasks in [tasks.md](tasks.md) (Phase 12, cross-feature follow-ups). Source verification in the price-source
spikes is engineering work, not an open decision.

| # | Question | Where it bites | Resolution | Status |
|---|---|---|---|---|
| O-01 | Does F03's plan expose a `register_statement_kind` extension point with a pluggable verification gate? F03 has a spec but no plan yet. | R11 | F03 provides it; the exact interface is in [contracts/ingestion-port.md](contracts/ingestion-port.md), and F03's plan is amended to match (task in Phase 12). US1, US3 and US6 imports are built against that interface; manual entry does not depend on it. | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| O-02 | Which publisher and file feed the gold and silver rates per gram (the spec says "recognised bullion association")? Does it publish a stable machine-readable file, and its licence? | R6, R12 | IBJA rates, verified in the first spike. If no stable file exists, fall back to owner-entered rates labelled "owner-entered (source named by owner)", status Inferred, until a feed is chosen. | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| O-03 | Back-fill of historical prices for an instrument that becomes held later (CAS imported late; past-date valuation, US4 period start values). Official bulk history exists for AMFI and exchanges; not confirmed for NPS, bullion, crypto, foreign stocks. | R6, R7, R8 | Back-fill where a bulk source exists; elsewhere the price is missing, so the period return is Unknown, per the spec. Statement-stated values on CAS lines supply some dates. | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| O-04 | Price source for crypto and foreign stocks and ETFs without revealing holdings (FR-017). Most public APIs are per-symbol. | R6, R12, R13 | Use a bulk "all tickers" endpoint of a recognised exchange for crypto. For foreign stocks no bulk free feed is confirmed: until the owner chooses a source, foreign prices are owner-entered with a labelled source (Inferred). Option to evaluate: request a fixed large universe (decoy set) so the request does not identify holdings. | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| O-05 | FX conventions: (a) the order of the price/currency split (this plan: price effect at purchase-date rate, currency effect on the ending value); (b) rate source: F02's ECB rates cover about 30 currencies and not RBI or SBI reference rates that tax rules use. | R13 | Plan's order and ECB rates; currencies outside the ECB set take an owner-entered, labelled rate. | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| O-06 | What exactly does foreign-asset reporting (F14) need beyond opening/closing value, cost, proceeds and peak value? | R13, FR-013b | F06 exposes those and flags holdings; F14's spec decides the rest and consumes the read model (task in Phase 12). | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| O-07 | Purchases funded from accounts the household does not track, and events before the ledger start date. | R3 | The owner picks "funded from an untracked source" (posts to opening-balance equity before the ledger start, `SYS-UNTRACKED-FUNDING` after) or waits for the bank line. | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| O-08 | PPF has no standard electronic statement across banks. How are PPF transactions ingested? | R11, R20 | Manual entry plus bank passbook export through F03 where the bank offers one; PPF balance is checked against the owner-entered statement balance with its date. | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| O-09 | F10 (Obligations) has no plan yet; SIP "missed" status depends on it. | R15 | `ObligationsPort` with a no-op adapter; F06 computes a visible SIP-missed note itself until F10 lands. | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| O-10 | The F06 spec lacks the design-system line "allocation charts use the validated palette (max 5 series) with a table view" that `specs/022-design-system/plan.md` expects. | R16 | Plan follows the design-system plan (four largest classes plus "Other classes"); the line is added to spec.md as FR-025a. | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| O-11 | Cost method: spec assumes FIFO for all instruments, but some tax treatments use average cost (for example units in certain funds, or crypto under other conventions). | R5 | FIFO only. F14 may need an alternative allocation; lots and transactions carry everything required to replay another method later. | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| O-12 | Demergers, spin-offs and cost apportionment ratios are not in the spec (it lists split, bonus, merger, rights). | R5 | Out of scope; the owner enters a demerger manually as sale-like transfers if needed. The spec records this as out of scope. | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| O-13 | Do realised gains count as income in budgets, savings rate and cash-flow reports (US3 says "recorded as income")? | R2 | Posted to a separate `Investment gains` income group that reports can include or exclude; default: shown separately and not counted in savings rate. F04, F07 and F17 specs are amended to follow it (tasks in Phase 12). | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| O-14 | Exchange data licence and terms for end-of-day files, and the BSE-only securities path. | R6 | Verified in the spike; if an exchange file is unusable, exchange prices are owner-entered until another source is chosen. | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| O-15 | Source and upkeep of the Indian market-holiday calendar used for the stale rule (FR-014). | R7 | Exchange holiday list, loaded each year by `load_business_calendar`; weekends otherwise; the freshness line shows the calendar's last update. | Resolved. Owner decision 2 Dec 2026: accept plan default. |

## Post-Design Constitution Re-check

The Phase 1 artifacts were checked again against Principles I–XII:

- **data-model.md**: no stored value, balance or remaining-units column; every tenant table has
  `tenant_id` and RLS; transactions, charges, allocations, share versions, stated values and
  corporate actions are append-only; identifiers are ciphertext plus `last4` plus blind index;
  reference tables are separate from tenant data; every money, quantity, price and rate column is
  `NUMERIC`.
- **contracts/openapi.yaml**: decimal-string money with currency; Idempotency-Key on every creating
  POST; cursor pagination; problem details; no endpoint returns a full identifier except the audited
  reveal; no order, trade or credential field; no delete for transactions, holdings or matches
  (reverse, close and unlink instead); every valuation payload carries source, date, status and stale.
- **quickstart.md**: covers the non-negotiable scenarios: units gate failure posts nothing, FIFO and
  split cost, XIRR against the oracle, unknown stays unknown, no spending from purchases, price
  fetch discloses nothing, past-date reproducibility, isolation and the coverage gate.

Result: **Pass**, with no new deviations.

## Complexity Tracking

No constitution violations. Two choices add moderate complexity and are justified here:

| Choice | Why needed | Simpler alternative rejected because |
|---|---|---|
| Holding-side-only postings through an in-transit account, joined later by reclassification (R3) | The CAS is evidence of a holding even when the bank statement is missing, and the bank line is evidence of a payment; both must stay true without double counting | Posting the bank side from the CAS invents a bank transaction; waiting for the bank statement leaves holdings wrong |
| Replay-derived lots plus persisted allocations only for posted sales (R5) | Remaining units must never be a second copy of a fact, yet posted realised gains need a stable record | Stored mutable lots drift on back-dated imports and need in-place edits that Principle II forbids |


## Interfaces the cash flow forecast reads (F11, T131)

- `application.sip_schedule(as_of, end)`: dated SIP debits.
- `application.maturities(as_of, end)`: dated maturity proceeds.
- Event `InvestmentScheduleChanged`.

Recorded from `specs/012-cash-flow-forecast/research.md` R1. F11 reads these through `pfm.forecast.application.ports` and uses a null adapter until they exist; see `docs/pending-work.md` under "012 Cash flow forecast".
