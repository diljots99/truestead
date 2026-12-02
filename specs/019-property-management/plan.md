# Implementation Plan: Property Management (Full)

**Branch**: `019-property-management` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/019-property-management/spec.md`

**Naming**: the spec directory is `019-property-management`; the feature is F22 in the catalogue and the
spec text uses catalogue numbers. Mapping used in this plan: F01 → `001-ledger-core`, F02 →
`002-account-management`, F03 → `004-statement-ingestion`, F05 → `007-loan-management`, F09 →
`003-document-vault`, F10 → `008-bills-obligations`, F11 → `012-cash-flow-forecast`, F14 →
`016-tax-planner`, F15 → `017-asset-register-warranty`, F16 → `018-insurance-manager`. The code lives
in a new `pfm.properties` module.

## Summary

F22 lets the owner manage rented and self-occupied property end to end: units, tenancies with rent
schedules and escalation, rent matching and arrears, security deposits and move-out, property
obligations, maintenance tickets, staff and vendors, per-property P&L, NOI and yield by ownership and
responsibility share, tenant bills with metered utilities, payment proofs, and role-based access for
co-owners, property managers and tenants.

The approach (see [research.md](research.md)):

- A new `pfm.properties` module (domain, application, infrastructure, api). It uses `ledger`,
  `accounts`, `assets`, `obligations`, `loans`, `insurance`, `documents`, `identity` and `audit` only
  through their `application` layers. The F15 asset record stays the single home of the property; F22
  adds a 1:1 `managed_property` row that points at it (no duplicate property, SC-006) (R1).
- **Cash basis for rent.** Expected rent, escalations and tenant bills are plans and records, not
  ledger entries. Rent becomes income only when a posted bank, UPI or cash credit is matched to it, by
  F01 reclassification (the same pattern as F02 transfer links). Deposits post to a per-tenancy
  liability account, advance rent to a rent-received-in-advance liability, never to income (R2, R7).
- **Recharges net against the owner's expense.** Metered utilities and tenant-borne costs the owner
  paid are posted as a receivable from the tenant with a credit to a recovery line on the same expense
  category, so the owner's cost is the unrecovered part (FR-011, R4).
- P&L, NOI, yield, arrears ageing and vacancy loss are computed on read from ledger lines tagged with
  the property, using the F01 largest-remainder allocator for income and expense responsibility shares.
  Nothing is stored twice (R5, R6).
- Pure-domain services hold every rule: rent schedule and escalation, matching and allocation (oldest
  first), arrears ageing, late fee, utility billing and allocation, deposit settlement, P&L and yield,
  access decisions (R2, R6, R7, R8, R9).
- **External people (co-owners, managers, tenants) are guest principals**, not household members. They
  authenticate through a separate guest login and reach the data only through a separate `/api/v1/portal`
  API whose serializers contain nothing beyond the grant. Every portal request is authorised at object
  level against a `property_grant` row, and every view and change is audited (R10, R11).
- Reading rent agreements and vendor invoices reuses F03/F09 reader rules; suggestions only, saved on
  confirmation (R12). Tenant notifications use a new F10 port for external recipients (R13).
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml) (owner API) and
  [contracts/portal.openapi.yaml](contracts/portal.openapi.yaml) (guest API).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01 and F02.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, django-allauth (re-auth; guest login by emailed
  one-time link plus TOTP or passkey), Celery 5 and Redis 7 (rent schedule extension, overdue and
  reminder jobs, notification dispatch, proof matching), `cryptography` (AES-256-GCM, HMAC-SHA256),
  `reportlab` or the PDF writer already chosen by F09/F11 for rent receipts and tenant bills (R14). No
  other new dependency is planned.
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js, the Truestead design system.

**Storage**: PostgreSQL 17 with `btree_gist` (exclusion constraint for overlapping tenancies on a unit),
`NUMERIC` money, row-level security on every tenant table. Photos, agreements, invoices, proofs and
receipts live in the F09 vault.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (matching, ageing,
allocation, escalation, deposit settlement, P&L, access), Testcontainers-Postgres, schemathesis (both
contracts), import-linter; Vitest, Testing Library and Playwright with axe.

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA. The tenant portal is the
same Next.js app under `/portal`.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals**:
- Rent status and arrears for all tenancies (up to 30 units) in under 1 s; the owner sees who owes rent
  within 10 s of opening property management (SC-004).
- Property P&L for a financial year in under 1 s for up to 10 properties and 5 years of data.
- Rent matching of a new credit runs in the background within 10 s of posting.
- Tenant portal pages in under 1 s.

**Constraints**:
- Exact decimal money, rates and percentages; no floats.
- Rent is never income without a matched receipt; deposits are never income (SC-001, SC-002).
- The platform never initiates or collects a payment; payment methods are display only (FR-019, FR-028).
- Posted entries are never edited (reclassify, reverse and re-post only).
- Tenant, staff and vendor identifiers (phone, PAN, ID numbers, UPI IDs, bank details) are encrypted
  fields shown masked.
- No message to staff or vendors, ever; tenant messages carry only the tenant's own data (FR-019, FR-027).
- 100% line and branch coverage; OWASP ASVS Level 2.

**Scale/Scope**: One household, 1–10 properties, up to 30 units, about 30 active tenancies, about 60
ledger entries a month attributable to property, 5 years of history.

**Dependencies on other features** (all must expose the ports in research R1 and R13 before the F22
tasks that use them; `/speckit-tasks` orders F22 after them):
- F01 (done in part): EntryLink with a `property` target, reclassification, posting templates,
  receivable and payable accounts, an entry-tagging dimension for property.
- F02: cash wallets, holder shares (`pfm.common.allocation`), `EntriesPosted` event.
- F15 (017): property asset, holders and responsibility, valuations, disposal event.
- F10 (008): obligation create/link/status API, reminders, and a new external-recipient notification port.
- F05 (007): loan interest per property (read port).
- F16 (018): property cover as obligations (link only).
- F09 (003): documents, sensitive-document rules, reader framework, links.

No item in this section is left as NEEDS CLARIFICATION. Genuinely unclear requirements are recorded as
open questions below, with the default this plan assumes, rather than guessed silently; all were accepted by the owner on 2 Dec 2026.

## Open Questions

Each had a default so planning was not blocked. The owner accepted every default on 2 Dec 2026 (OQ-14 as an interim rule). No question blocks `/speckit-implement`.

| # | Question | Default assumed in this plan |
|---|---|---|
| OQ-1 | **Utility rate "derived from the main bill"** (FR-024): total bill ÷ total units, or only the energy charge per unit, excluding fixed charges and taxes? | Rate = (main bill total − fixed charges the owner marks as owner-borne) ÷ main-meter units, rounded to 4 decimal places; the person in charge can override with a flat rate. Computation is shown on each bill (R9). **Resolved.** Owner decision 2 Dec 2026: accept plan default. |
| OQ-2 | **Vacancy-loss rent**: which rent is lost when a unit is vacant? | The unit's optional `asking_rent`, else its last tenancy's current rent, else unknown (vacancy loss shown as unknown, not zero). **Resolved.** Owner decision 2 Dec 2026: accept plan default. |
| OQ-3 | **Late fee recognition**: income when charged or when received? | When received (cash basis, consistent with rent); the fee is a bill line owed by the tenant until then. **Resolved.** Owner decision 2 Dec 2026: accept plan default. |
| OQ-4 | **Guest authentication** for co-owners, managers and tenants (the spec says only "sign in"): passkey or TOTP required? | Emailed one-time link to enrol, then passkey or TOTP (Principle X); guests never get household-member features. **Resolved.** Owner decision 2 Dec 2026: accept plan default. |
| OQ-5 | **Tenant notification content on email** (Principle X minimises third-party channels): are amounts allowed? | Minimal by default: "a new bill is ready" with a link; amounts only if the person in charge opts in per tenancy (`include_amounts`). Channels follow Principle X: in-app always on; email verified at enrolment; WhatsApp and SMS off until the tenant enables and verifies them, per alert type (`tenant_channel_preference`). The person in charge sets the schedule per tenancy (`tenancy_notification_setting`). Only the content default stays open. **Resolved.** Owner decision 2 Dec 2026: accept plan default. |
| OQ-6 | **Property manager outside the household who is not a Person with a login** : is a manager always a guest principal? | Yes. A household member appointed as manager keeps their member login and gets the same grant checks. **Resolved.** Owner decision 2 Dec 2026: accept plan default. |
| OQ-7 | **Rent matching of one credit across several tenancies** (one payer, two flats) | Allowed only by manual match; auto-match requires a single tenancy candidate. **Resolved.** Owner decision 2 Dec 2026: accept plan default. |
| OQ-8 | **Staff statutory contributions and TDS on rent paid by company tenants** | Out of scope (assumption in the spec); recorded as paid, with TDS as a manual deduction line deferred to a later spec. **Resolved.** Owner decision 2 Dec 2026: accept plan default. |
| OQ-9 | **Security deposit interest** (some leases pay interest on deposit) | Not modelled in v1; a lease with deposit interest is recorded as a note and a manual adjustment. **Resolved.** Owner decision 2 Dec 2026: accept plan default. |
| OQ-10 | **Sub-letting and multiple tenants on one tenancy** | One primary tenant per tenancy plus optional co-tenants (names only, no portal login); shared-tenancy overlap per the spec edge case. **Resolved.** Owner decision 2 Dec 2026: accept plan default. |
| OQ-11 | **Property sale (F15 disposal) with deposits still held** | Disposal is refused while any tenancy is active; a transfer of deposits to the buyer is a manual adjustment. **Resolved.** Owner decision 2 Dec 2026: accept plan default. |
| OQ-12 | **Payment-proof reading** (screenshots): does "read" mean OCR? | Tenant types amount, date and UPI reference when uploading; an optional F03-style reader suggests the same fields. The proof is a hint only (FR-026). **Resolved.** Owner decision 2 Dec 2026: accept plan default. |
| OQ-14 | **Co-owner entries and the P&L** (FR-022: "Inferred until evidence confirms them"): does a co-owner's pending cost appear in the property P&L before the owner confirms it? | Interim rule: a pending entry is listed on the Access tab and in the co-owner's own view, labelled Inferred, but is not in the P&L and posts nothing. **Interim default accepted** (owner decision 2 Dec 2026); the final rule can be revisited. |
| OQ-15 | **Audit volume of guest views** (FR-022 says every view is audited) | Resolved in favour of the spec: every view is audited with a compact record (R11). Revisit only if measured volume is a problem. **Resolved.** Owner decision 2 Dec 2026: accept plan default. |
| OQ-13 | **Catalogue numbering**: F22 maps to spec dir 019 and its dependencies to the dirs above. | Port names may change when those plans are written; behaviour must not. **Resolved.** Owner decision 2 Dec 2026: accept plan default. |

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F22 complies | Result |
|---|---|---|
| I. Single source of truth | The property is the F15 record; F22 adds management data and never copies cost, holders or value (R1). Legal holder and income and expense responsibility shares are separate, effective-dated and default to legal (R5). Unknown value, rent or reading stays Unknown, never zero (yields, vacancy loss, estimated utility) (R6). Closed tenancies, sold properties and ended staff keep history. Every "mine" figure follows responsibility by default with a legal view. | Pass |
| II. Facts accurate and provable | Every posting goes through named F01 templates (R2): rent receipt, advance rent, deposit receipt, deposit settlement, utility recharge, reimbursement, late fee receipt, staff advance, advance recovery. Rent is received only when matched to a posted credit. Deposits are liabilities. Settlement clears the liability exactly or the remainder becomes a receivable (R4). Proofs never mark anything paid. Inferred status for co-owner entries and confirmed-without-bank payments. Audit on every action. | Pass |
| III. Evidence-first ingestion | Agreements, invoices, photos, proofs and receipts are vault documents linked to the record they prove. Readers follow F03 FR-009a–g, suggestions only (R12). Manual entry always remains. Duplicate proofs are detected by content hash and UPI reference. | Pass |
| IV. Categorise everything | Rent, property tax, society charges, repairs, staff pay, insurance, utilities and recoveries map to category-tree nodes added to the starter tree (R5). Property is a tag dimension, not a category, so the P&L is a view over the categorised ledger. | Pass |
| V. Works, easy to use | Owner sees who owes rent in one screen (SC-004). Bulk match, bulk bill issue. Multi-step operations (move-out settlement, bill issue, payment allocation) are atomic (R4). Failures such as an unreadable agreement go to a visible queue. Plain language, no accounting terms on the tenant page. | Pass |
| VI. Guidance never acts | Yield, vacancy loss and arrears forecasts are labelled calculations with their inputs. No payment is initiated or collected; payment methods are display only. Late fees apply only under an owner-set rule. Notifications inform. | Pass |
| VII. Modular monolith | New `pfm.properties` module with four layers. Imports only other modules' `application` layers. F01 and F02 do not know it (it subscribes to `EntriesPosted`). One posting template per accounting event. Domain services are plain Python. import-linter contracts extended. | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) and [contracts/portal.openapi.yaml](contracts/portal.openapi.yaml) are written before the UI. Decimal-string money with currency, Idempotency-Key on creating POSTs, cursor pagination, problem details. The portal is part of the public versioned API, not a backdoor. | Pass |
| IX. Test-proven correctness | Test-first for schedule, escalation, matching, ageing, late fee, utility split, settlement, P&L and access. Hypothesis properties: allocation never exceeds the payment; ledger always balances after settlement; per-share figures sum to the whole to the paisa; a grant never widens access; no tenant request reaches another tenancy. Isolation, contract and boundary tests; 100% line and branch (R15). | Pass |
| X. Security and privacy | Field-level AES-256-GCM for tenant, staff and vendor identifiers, UPI IDs and bank details with blind indexes for VPA matching. Sensitive documents for ID copies. Guest principals with passkey or TOTP, object-level grants, audit of every guest view and change. Minimal notification content. Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every new table; guest principals belong to a tenant; per-tenant settings (grace days, reminder lead times, receipt options). Reference data (category nodes) is shared. | Pass |
| XII. UI and brand consistency | Screens use the design-system inventory (Table, Card, Badge, Dialog, Drawer, Tabs, Alert, Empty State, Money, FactStatusBadge, Combobox, FileUpload). New components, each with a written reason: `ArrearsAgeing` (aged buckets with icon plus label), `GrantEditor` (area by read or read-write, expiry), `PaymentMethodCard` (bank, UPI ID, QR image with copy), `MeterReadingEntry` (reading, photo, units used). Everything else is a feature composition of inventory parts. Tokens only; axe in light and dark. DESIGN_RULES.md is followed in the tasks. | Pass |
| Money & Ledger Rules | `NUMERIC(19,4)` amounts, `NUMERIC(9,6)` percentages, `NUMERIC(14,4)` meter units, `NUMERIC(12,4)` unit rates; rounding at named boundaries (bill line, share allocation, late-fee computation, yield display) with `ROUND_HALF_UP` and the F01 largest-remainder allocator. | Pass |
| Technology stack | Mandated stack only. `btree_gist` is standard contrib. | Pass |

**Gate result**: Pass. No violations; Complexity Tracking is empty. The guest-principal model is the
largest new concept; it is justified by FR-022 and FR-023 and is the simplest way to keep external
people out of household features (R10).

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| A tenant reads another unit, the owner's accounts or the P&L | Portal API is separate; serializers expose only grant-scoped fields; every query filters by `tenancy_id` from the grant, never from the URL alone; isolation test on every portal endpoint (SC-010) |
| Co-owner widens access (reads areas not shared, writes while read-only) | Central `AccessPolicy` domain service decides area and level per request; the default is deny; property tests assert a grant never widens (SC-008) |
| Co-owner or manager entries corrupt household books | Their writes go only to property records, are marked Inferred, post nothing to household accounts until the owner confirms (FR-022); owner confirmation posts through the normal templates |
| Stolen or expired guest access | Expiry and revocation are checked on every request; sessions are killed on revoke; passkey or TOTP; rate limiting; audit of each view |
| Payment proof forged or reused | A proof never marks a bill paid; match requires a posted credit or an owner confirmation (Inferred); content hash and reference detect duplicates; flagged after 7 days |
| Identifier exposure (PAN, phone, ID number, UPI ID, bank account) | Encrypted fields, masked serialisation, blind index only for lookup, audit masks, log allow-list; ID copies are sensitive vault documents with re-auth to view |
| Tenant bill or receipt leaks by email | Minimal content, link back to the portal (OQ-5); no attachments by default; logged |
| Malicious upload (photo, proof, agreement) | F09 pipeline: sniffing, size limit, antivirus, quarantine; portal uploads limited to images and PDF, at most 10 MB |
| Abuse of the portal as a payment-collection channel | Payment methods are static display of owner-provided text and a QR image; no payment API, no redirects; QR images are scanned for type and size and served from the vault with `Content-Disposition` controlled |
| Meter manipulation | Readings are append-only with the reader's identity; a lower reading is refused without a meter change; corrections supersede, never edit |
| Reminders reveal private data to a third party | Tenant notices carry only the tenant's own tenancy; staff and vendors are never contacted |

## Project Structure

### Documentation (this feature)

```text
specs/019-property-management/
├── spec.md
├── plan.md                    # This file
├── research.md                # Phase 0: decisions R1–R16
├── data-model.md              # Phase 1: tables, rules, state transitions, posting templates
├── quickstart.md              # Phase 1: setup and validation scenarios
├── contracts/
│   ├── openapi.yaml           # Phase 1: owner and manager API (/api/v1/properties ...)
│   └── portal.openapi.yaml    # Phase 1: guest API for tenants and co-owners (/api/v1/portal ...)
├── checklists/
│   └── requirements.md
└── tasks.md                   # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── common/
│   └── allocation.py                    # F02: largest-remainder allocator (reused)
├── identity/
│   ├── application/guests.py            # NEW: guest principal enrol, login, revoke (R10)
│   └── api/guest_auth.py                # NEW: /guest-auth
├── ledger/                              # F01; extended (R2)
│   ├── domain/templates.py              # + rent_receipt, advance_rent, deposit_*, recharge, reimbursement,
│   │                                    #   late_fee_receipt, staff_advance, advance_recovery
│   └── infrastructure/reference/category_template_v3.json   # + property nodes (R5)
├── obligations/application/             # F10; + external-recipient notification port (R13)
└── properties/                          # NEW module
    ├── domain/                          # pure Python: schedule, escalation, matching, ageing, late fee,
    │                                    #   utility billing, deposit settlement, pnl, yield, access policy
    ├── application/                     # properties, units, tenancies, rent, deposits, bills, meters,
    │                                    #   tickets, staff, vendors, pnl, grants, proofs, receipts, outputs
    ├── infrastructure/                  # models, repositories, migrations (RLS, exclusion constraint),
    │                                    #   crypto, Celery tasks, PDF, reference/starter data
    └── api/                             # owner views (api/), portal views (portal/), serializers, routes

backend/tests/
├── unit/properties/                     # domain services with fakes
├── property/properties/                 # Hypothesis: allocation, ageing, escalation, shares, access
├── integration/properties/              # PostgreSQL: constraints, RLS, events, encryption, postings
├── contract/                            # schemathesis against both contracts
├── isolation/                           # cross-tenant, cross-member, cross-tenancy, cross-grant
└── acceptance/properties/               # seeded rent, deposit, P&L and utility cases: SC-001..SC-010

frontend/src/
├── app/properties/                      # list, [id] (units, tenancies, P&L, bills, tickets, staff), arrears
├── app/properties/[id]/tenancies/       # new, [tenancyId], move-out
├── app/properties/[id]/meters/          # readings and utility billing
├── app/vendors/ , app/staff/            # directories
├── app/portal/                          # tenant page: dues, bills, receipts, payment methods, proofs, agreement
├── app/portal/shared/[propertyId]/      # co-owner shared areas
└── components/properties/               # ArrearsAgeing, GrantEditor, PaymentMethodCard, MeterReadingEntry

tests/fixtures/anonymised/f22/           # a building with three units, tenancies, meters, bills, invoices, proofs
```

**Structure Decision**: The F01 web-application layout with one new backend module `properties`. People
stay in `identity` (F01 `Person`); guest principals are added to `identity` because authentication is
its responsibility, while grants and what they mean live in `properties`. The ledger and accounts never
import `properties`.

## Post-Design Constitution Re-check

The Phase 1 artifacts were checked again against Principles I–XII:

- **data-model.md**: no stored balances, ageing or P&L; arrears, status and yields are computed from
  schedule rows and ledger lines. Every table has `tenant_id` and RLS. Rent due, readings, grant,
  deposit event, bill-line and proof-status tables are append-only or versioned. Identifiers are
  ciphertext plus `last4` or masked form plus blind index. All money and rate columns are `NUMERIC`.
- **contracts**: decimal-string money with currency, Idempotency-Key on every creating POST, cursor
  pagination, problem details, no endpoint that initiates or collects a payment, no field that accepts a
  bank credential, OTP or PIN, no delete for tenancies, bills, deposits or readings (close, void and
  supersede instead). The portal schema contains no field outside the tenant's own tenancy.
- **quickstart.md**: covers rent matching and arrears, escalation, the deposit and move-out settlement
  to the paisa, utility billing and proofs, P&L and yield numbers from the spec, co-owner and tenant
  access refusals, and the coverage gate.

Result: **Pass**, with no new deviations.

## Complexity Tracking

No violations to justify.
