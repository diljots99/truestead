# Implementation Plan: Loan Management

**Branch**: `007-loan-management` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/007-loan-management/spec.md`

## Summary

F05 records every loan the owner carries or has given (home, personal, gold, vehicle, education, loan
against property, credit lines, and private loans to or from people), with terms and full history. It
splits every repayment into principal, interest and charges so principal is never spending, proves the
outstanding against the lender's statement of account (SOA), shows the schedule ahead and the outstanding
on any future date as labelled projections, and offers part-payment and foreclosure calculators that
create nothing.

The approach (see [research.md](research.md)):

- A new `pfm.loans` module (domain, application, infrastructure, api). Each loan is an F02 financial
  account (two new types, `loan` and `loan_receivable`) backed by one F01 ledger account, so holders,
  responsibility shares, visibility and the closing rule are reused (R2). F05 uses other modules only
  through their application layers.
- **Nothing derived is stored.** Outstanding principal is the ledger balance with a status (Verified,
  Derived, Unknown); accrued interest, schedules, projections, EMI status, available limit and
  loan-to-value are computed on read (R3, R8).
- **One amortisation engine** in plain Python (`Decimal`, two documented interest methods, named rounding
  boundaries), checked in tests against an independent `Fraction` oracle (R8, R27).
- **A bank debit is reclassified, not edited**, into principal, interest and charges with a new
  `reclassify_split` ledger operation; corrections from an SOA use the same operation. Principal never
  touches an expense account (R4).
- **EMIs are F01 recurring items**, so expected EMIs feed F10 and F11 (R5).
- **Terms and rates are append-only, effective-dated versions**; past facts never change (R7).
- **SOAs follow the F03 reader pattern** through a new `loan_soa` document kind: vault original, a gate
  (opening + disbursals − principal ± adjustments = closing), review queue on failure, and a
  reconciliation screen that matches rows and corrects by reclassification. A built-in InCred reader is
  delivered; other lenders use assistant-built readers (R10, R11).
- **Gold loans** hold pledges and compute loan-to-value from an F06 valuation port, with trigger rates and
  alerts through F10 (R17). **Private loans** carry optional terms, commitments and guidance (R19).
  **Refinancing** is one atomic posting (R20).
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01 to F09.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, django-allauth (re-auth), Celery 5 and Redis 7
  (gold-rate checks, nightly SOA and closure drift checks, expected-EMI refresh), `cryptography`
  (loan-number encryption, via the F02 key service), `openpyxl` (spreadsheet SOA mapping, already added by
  F09). **No new dependency.**
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js, and the Truestead design system. **No new dependency.**

**Storage**: PostgreSQL 17 with `btree_gist` (SOA period exclusion constraint), `NUMERIC` money, RLS on
every tenant table. No new shared reference data.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (amortisation,
allocation, refinance and SOA properties), Testcontainers-Postgres, schemathesis, import-linter; Vitest
with Testing Library and Playwright with axe.

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals**:
- Loans list with totals for up to 15 loans in under 1 s; totals on a future date including projections
  in under 1 s.
- One 360-row schedule in under 300 ms; part-payment or foreclosure result in under 500 ms.
- SOA reconciliation proposals for 12 months in under 2 s.
- Owner answers "owe today and on 31 March" in under 15 s (SC-005); one annual SOA imported and
  reconciled in under 5 minutes of owner time (SC-007).

**Constraints**:
- Exact decimal money, rates and weights; no floats anywhere.
- No stored balance, schedule or projection.
- Posted entries are never edited; reclassification and reversal only.
- Principal never reaches an expense account.
- Full loan number never leaves the API except through the audited reveal endpoint.
- Calculators create no ledger entry, record or audit change.
- Nothing initiates a payment, prepayment or foreclosure.
- 100% coverage gate; OWASP ASVS Level 2.

**Scale/Scope**: One household, up to about 15 loans of all kinds, about 12 EMIs per loan a year, up to
360-row schedules, 5 years of SOAs.

**Dependencies on other features** (the order `/speckit-tasks` must respect):

| Needs | Why | If not yet built |
|---|---|---|
| F01: US2 reclassification, US3 transfers, US5 opening balances, US6 recurring items, US9 periods | Posting, expected EMIs, locked-period rule | Blocking |
| F01 extensions (new): `reclassify_split` (N target lines, payer-untracked variant), loan posting templates, `SYS-LOAN-PURCHASE-PENDING`, category template v3 | Research R4, R16, R21 | Part of F05 tasks, in `pfm.ledger` |
| F02: financial accounts, holding versions, lifecycle, `EntriesPosted` event, key service | Holders, closing rule, number encryption, break detection | Blocking |
| F02 extension (new, Q1 resolved): types `loan` and `loan_receivable` | R2 | Part of F05 tasks, in `pfm.accounts` |
| F09 documents: link-target registry, vault | SOA originals, pledge receipts, certificates | Blocking |
| F03 ingestion: reader registry with document kinds, review queue, connector | SOA reading (R10, Q5) | Not blocking: manual and spreadsheet SOA entry cover everything; reader work lands when F03 exists |
| F06 investments: gold valuation port and `GoldRatePublished` event | LTV (R17) | Not blocking: null adapter, LTV Unknown |
| F10 bills and reminders: consumer of `LoanOverdue`, `LoanAlertRaised`, interest-due obligations | Alerts and reminders | Not blocking: events are published, in-app list shows alerts |
| F19 credit cards: `CardEmiSource` read DTO | Card EMIs in the list (R23, Q6) | Not blocking: empty source |
| F15 asset register: consumer of `SYS-LOAN-PURCHASE-PENDING` | Direct-to-seller disbursals (R16, Q4) | Not blocking |

No item in this section is left as NEEDS CLARIFICATION; decisions are in research.md (R1–R28). Owner decisions on the
open items are recorded under "Open questions".

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F05 complies | Result |
|---|---|---|
| I. Single source of truth | Every loan type in scope is representable, closed and refinanced ones keep history and successor links (R20). Outstanding comes from the ledger; schedules, projections, accrued interest, LTV and EMI status are computed on read (R3, R8). Unknown outstanding, rate, tenure, LTV and terms are Unknown, never zero, and projections are withheld (FR-004). Legal holders and responsibility are reused from F02; "mine" defaults to responsibility, a legal view exists, and both mark items held in someone else's name (R2, R24). All five questions' loan parts ("what do I owe", the future outstanding) trace to records | Pass |
| II. Facts accurate and provable | Every posting uses a named template (disbursal, loan payment, receivable, capitalised interest, reclassify split) and balances. The EMI split is Derived until an SOA row confirms it, then Verified; corrections are reclassifications linked to the SOA (R4, R11). Outstanding equals the SOA's closing principal to the paisa when Reconciled; a back-dated posting flags the SOA Broken in the same transaction (R11). Every figure links to its document and row. Principal and interest are separate (B-002). Projections are not facts. Refinancing posts nothing as income or spending except fees (R20) | Pass |
| III. Evidence-first ingestion | SOAs, sanction letters and certificates enter the vault unaltered with a fingerprint first. The SOA gate and review queue match F03's rule; a failure posts nothing. Overlapping SOA periods are refused. Manual entry covers lenders with no reader or document (R10) | Pass |
| IV. Categorise everything | Interest, each kind of charge and tax on charges post with categories from a new starter-tree subtree (R21). Principal and transfers carry no income/expense category. Private-loan interest received is income with a category | Pass |
| V. Works, easy to use | Plain-language loan setup in three steps; one reconcile screen with bulk confirm and likely causes; unmatched SOA rows ask "how was this paid?" rather than assuming; multi-step operations (split, refinance, renewal, SOA confirm) are atomic. Reconciling an annual SOA under 5 minutes (SC-007) | Pass |
| VI. Guidance never acts | Calculators, projections, the commitment suggestion and LTV warnings are labelled "Projection", "Estimate", "Guidance" with stated assumptions, reproducible from echoed inputs, and create nothing. No endpoint pays, prepays or forecloses (R13, R14, R19) | Pass |
| VII. Modular monolith | New `pfm.loans` module with four layers. It uses only `ledger.application`, `accounts.application`, `documents.application`, `identity.application` and `audit.application`. F03, F06, F10, F15 and F19 interact through registries, ports and domain events, so no module imports F05 and F05 imports none of them. The amortisation, allocation, LTV and guidance logic is plain-Python domain code. import-linter contracts extended | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) is written before the UI. Money is decimal-string plus currency; ISO dates; cursor pagination; Idempotency-Key on every creating POST (calculators create nothing and take none); problem details; no delete endpoint for loans, repayments, terms, charges or SOAs | Pass |
| IX. Test-proven correctness | Test-first for amortisation, allocation, split posting and reconciliation. Hypothesis properties in R27 including principal never touching expense, schedule closing to zero, calculators matching the oracle, refinance neutrality. Integration tests on real PostgreSQL. Golden-file tests for the InCred reader. Contract, isolation and boundary tests. 100% line and branch coverage | Pass |
| X. Security and privacy | Loan numbers AES-256-GCM encrypted per tenant with a blind index; only `last4` serialised; reveal needs re-auth, is rate-limited and audited (R12). No password, PIN, CVV or OTP field exists; serializers reject unknown fields. Notifications from F05 events carry no loan number and no amount unless the owner opts in (F10 rule). No external call is made by F05; gold rates come through the F06 port. Threat assessment below | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every new table; per-tenant `loan_settings`; no tenant data in code. No new shared reference data | Pass |
| XII. UI and brand consistency | Screens are compositions of inventory components only; no new design-system component is proposed (R26). Projection and fact rows differ by a text label and icon, never colour alone. Playwright runs axe in light and dark mode. Copy follows the voice rules ("Unknown", "Projection", "Estimate. Confirm the exact amount with the lender.") | Pass |
| Money & Ledger Rules | `NUMERIC(19,4)` money, `NUMERIC(9,6)` rates, `NUMERIC(12,3)` weights; full-precision interest, rounded `ROUND_HALF_UP` at named boundaries (schedule row, EMI, share allocation); lender rounding override per loan; no float | Pass |
| Technology stack | Mandated stack only. No new dependency | Pass |

**Gate result**: Pass. Complexity Tracking is empty.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| Loan numbers exposed in responses, logs, exports, notifications or SOA matching | Only `last4` serialised; ciphertext in a column no serializer reads; SOA routing uses the keyed blind index; audit masks identifiers; log allow-list excludes them; a test scans response schemas |
| Abuse of the reveal endpoint | Recent re-auth, owner or legal holder only, 5 reveals per hour per user, audited, `Cache-Control: no-store` |
| Malicious or malformed SOA (hostile PDF/spreadsheet, formula injection, oversized file) | Vault scan-then-store (F09); reading engine runs in the worker with no network; spreadsheet cells read as values, never evaluated; size and row caps; a failed gate posts nothing |
| An assistant-built reader that mis-reads | F03 rule: saved only when every sample passes the loan gate exactly; failure on a new SOA sends it to review and flags the reader |
| A wrong correction applied silently | Corrections only on owner confirmation, as reclassification, linked to the SOA, audited; bulk confirm lists every change first |
| A projection or calculator read as a fact, or mistaken for an instruction to pay | Responses carry `kind` projection/estimate/guidance and assumptions; UI banner text; calculators create no rows (integration test counts rows); no payment endpoint exists |
| False comfort from a stale gold rate | LTV carries the rate date; Unknown (not zero) when there is no rate; alert hysteresis only re-arms after recovery |
| Cross-household or cross-member access | Fail-closed tenant managers, RLS, F02 visibility port on every read, isolation tests on every endpoint (SC-009) |
| Silent loss of a reconciliation or a closed loan reopened by drift | Break detection in the posting transaction; nightly job re-verifies reconciled SOAs and the zero balance of closed loans |
| Credential capture by mistake | No password, PIN, CVV or OTP fields; contract test asserts no such field names |

## Project Structure

### Documentation (this feature)

```text
specs/007-loan-management/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R28
├── data-model.md        # Phase 1: tables, rules, state transitions, posting templates
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   ├── openapi.yaml     # Phase 1: /api/v1 loans contract (reuses F01 components)
│   └── ports.md         # Interfaces other features provide (F03, F06, F19) and events F05 publishes (F10)
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── ledger/                          # F01; extended
│   ├── domain/templates.py          # + loan disbursal, loan payment with charges, receivable, capitalised interest
│   ├── domain/system_accounts.py    # + SYS-LOAN-PURCHASE-PENDING
│   ├── application/reclassify.py    # + reclassify_split (N target lines, payer-untracked variant)
│   └── infrastructure/reference/category_template_v3.json   # + loan interest, loan charges, tax on charges, private-loan interest income
├── accounts/                        # F02; extended
│   └── (FinancialAccount type enum + validation: loan, loan_receivable)
└── loans/                           # NEW module
    ├── domain/                      # pure Python: amortisation, allocation, status, LTV, guidance, charge rules, SOA gate/matching
    ├── application/                 # register, terms, disbursals, repayments, charges, soa, schedule, calculators, pledges, private, refinance, tax, totals
    │   └── ports.py                 # GoldValuation, CardEmiSource, ReaderKinds (F03 registry adapter), AlertPublisher
    ├── infrastructure/              # models, repositories, migrations (RLS, exclusion constraint, triggers), Celery tasks, InCred reader definition
    └── api/                         # DRF views, serializers, URL routes

backend/tests/
├── unit/loans/                      # domain services with fakes
├── property/loans/                  # amortisation oracle, allocation, SOA, refinance, no-principal-expense
├── integration/loans/               # PostgreSQL: constraints, RLS, events, reclassify_split, recurring sync, calculator no-write
├── contract/                        # schemathesis against contracts/openapi.yaml
├── isolation/                       # cross-tenant and cross-member access for every new endpoint
└── acceptance/loans/                # spec vectors: SC-001 to SC-009

frontend/src/
├── app/loans/                       # list, new, [id] (tabs), [id]/soa/[soaId], [id]/history, calculators
└── components/loans/                # LoanCard, ScheduleTable, ProjectionBanner, SoaReconcilePanel, CalculatorForm, LtvPanel, CommitmentPanel

tests/fixtures/anonymised/f05/       # SOAs (InCred and a second lender), schedules, gold-rate series, certificate
```

**Structure Decision**: The F01/F02 web-application layout with one new backend module `loans`, as the
constitution's module list names it. The dependency points one way: loans → accounts → ledger, with
other features reaching loans only through its public application functions, events and ports.

## Post-Design Constitution Re-check

The Phase 1 artifacts were checked again against Principles I–XII:

- **data-model.md**: no balance, schedule or projection columns; every tenant table has `tenant_id` and
  RLS; term versions, repayments, charges, links, SOA rows, matches and pledge history are append-only;
  loan numbers are ciphertext plus `last4` plus blind index; every money, rate and weight column is
  `NUMERIC`; unknowns are nullable, never zero.
- **contracts/openapi.yaml**: decimal-string money with currency; Idempotency-Key on every creating
  POST; cursor pagination; problem details; projections and calculator results carry `kind` and
  `assumptions`; `OptionalMoney` expresses Unknown; no payment, prepayment or foreclosure endpoint; no
  delete endpoints; no field accepts a password, PIN, CVV or OTP; the only endpoint returning a full loan
  number is the re-auth `reveal-number`.
- **quickstart.md**: covers the non-negotiable scenarios: principal not expense, SOA reconciliation to
  the paisa, Unknown shown as Unknown, projection labelling, calculator no-write, refinance neutrality,
  isolation and the reveal audit.

Result: **Pass**, with no new deviations.

## Open questions

All questions below were answered by the owner on 2 Dec 2026: every plan default is accepted. Nothing
blocks `/speckit-implement` on a decision. The interfaces other features must provide are written down
in [contracts/ports.md](contracts/ports.md).

| # | Question | Decision | Status |
|---|---|---|---|
| Q1 | Is extending F02's account type with `loan` and `loan_receivable` acceptable, or should loans be ledger accounts with their own holder tables? | Extend F02 (reuse holders, visibility, closing rule). F05 tasks T012 make the change, and F02's contract is amended in the same change | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q2 | Which interest method does each real lender use (monthly reducing vs daily balance), and do any round the EMI up? | `monthly_reducing`, `nearest`; per-loan override; gold loans, credit lines and private loans default to `daily_actual_365` | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q3 | Should month-end accrued interest be posted so net worth includes it? | No: cash basis, accrual shown as Derived on the loan | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q4 | Where does a loan paid directly to a seller (builder, dealer) land until the asset is recorded? | System account `SYS-LOAN-PURCHASE-PENDING`, resolved by F15 later | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q5 | Is the assumed F03 reader-registry interface (document kinds with a gate and apply step) right? | Adopted as written in R10; recorded in [contracts/ports.md](contracts/ports.md) for the F03 plan to implement. Manual and spreadsheet SOA entry work without it | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q6 | What is F19's read interface for card EMI plans? | `CardEmiSource` DTO (R23), recorded in contracts/ports.md for the F19 plan; empty until F19 exists | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q7 | What is the closed list of loan purposes F14 needs? | Small enum in the data model (`self_occupied`, `let_out`, `education`, `business`, `other`) | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q8 | Who owns the gold asset record versus the pledge, and does F06 publish a `GoldRatePublished` event? | Loans owns the pledge; F06 owns valuation and publishes the event (contracts/ports.md); null adapter until F06 exists | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q9 | Are lender repayment schedules needed from PDF, or is spreadsheet and manual entry enough for v1? | Spreadsheet and manual only | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q10 | How do credit-line lenders bill interest? | Record interest as charged; no model of the billing cycle | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q11 | Do business-day shifts of EMI dates matter? | No shift; the matching window (default 3 days) absorbs it | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q12 | For a joint loan, which account is expected to pay the EMI? | The loan's repaying account is only the default for the expected EMI; any borrower's account may pay, and the payer is recorded per repayment | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q13 | Write-off of a private loan that will not be repaid: expense, gift, or kept as a receivable? | Owner reclassifies by hand; no automatic write-off | Resolved. Owner decision 2 Dec 2026: accept plan default. |
| Q14 | Do other parallel features also add `category_template_v3` or `SYS-*` system accounts? | F05 asks for v3 and `SYS-LOAN-PURCHASE-PENDING`. If a sibling plan claims the same name, the first merged keeps it and the other renames; T008 and T009 check at implementation time | Resolved. Owner decision 2 Dec 2026: accept plan default. |

Also noted: the F01 extensions (`reclassify_split`, templates) and the F02 type change land in modules F05
does not own. They are tasks T006–T012 of this feature and are made in the same change set.

## Complexity Tracking

No violations to justify.

## Amendment from F06 (Investment Portfolio)

F05 pledges gold against a loan through `pfm.investments.application.public`: `pledge_items(audit,
loan_id, item_ids, from_date)`, `release_pledge(audit, loan_id, on)`, `pledge_status(loan_id)` and
`pledged_items_value(actor, loan_id, as_of)`. A pledged item cannot be sold or moved. F05 provides
`LoansPort.loan_summary(loan_id)` so a pledge can check the loan exists.


## Interfaces the cash flow forecast reads (F11, T131)

- `application.emi_schedule(as_of, end)`: dated EMI instalments with principal and interest parts.
- `application.outstanding_projection(as_of, end)`: outstanding principal by date.
- Event `LoanScheduleChanged`, so the forecast refreshes.

Recorded from `specs/012-cash-flow-forecast/research.md` R1. F11 reads these through `pfm.forecast.application.ports` and uses a null adapter until they exist; see `docs/pending-work.md` under "012 Cash flow forecast".
