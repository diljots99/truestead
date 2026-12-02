# Implementation Plan: Credit Score Tracking

**Branch**: `020-credit-score-tracking` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/020-credit-score-tracking/spec.md`

## Summary

F20 lets the owner and each household member bring in credit reports from the four bureaus (CIBIL,
Experian, Equifax, CRIF High Mark), read them into score, accounts, payment history and enquiries, and
above all **cross-check every account on the report against the platform's own records**, so an
account the platform does not know (the open Union Bank question) is flagged at once, together with late
payments, adverse statuses, balance differences and unrecognised enquiries. It charts score history per
bureau (never combined), lists factual differences between consecutive reports, tracks disputes the
owner raises, reminds the owner to refresh, and offers rule-based suggestions that show their facts and
never predict a score, name a product, or act. It never logs in to a bureau and never scrapes.

The approach (see [research.md](research.md)):

- A new **`pfm.credit` module** owns every credit table and the single access rule: **only the member
  and the household owner, no grants** (R1, R4). Everything else is reached through small **ports**
  that the owning features fulfil, so `credit` imports no business module and can be built and tested
  against fakes before F05, F10, F19 and F03 exist.
- **Reports are vault documents** (F09): upload, hashing, scanning, encryption, duplicates and password
  unlock are F09's; a report is a sensitive document of type `credit_report`. A second, semantic
  duplicate check on the bureau's report number catches re-downloads (R2, R14).
- **Reading reuses F03's deterministic reader runtime** (built-in readers, household readers made through
  the assistant connector, optional AI reading with the owner's key). F20 adds the report schema, the
  **reading check** (counts and totals against the report's own summary; failure records nothing) and a
  **masking function** whose output the owner previews before anything leaves (R3, R5, R12).
- **Cross-check is a pure, explainable, conservative function**: lender (via shared and household
  aliases), type, last digits, open date and amount produce `matched`, `possible_match` or `unknown`
  with the evidence stored; ties and weak evidence never become a silent match (R6, R7). Owner
  decisions persist across reports through a keyed-hash **tradeline key** (R8).
- **Flags are stored rows with owner state**, derived idempotently and re-derived when platform records
  change; they are cleared, never deleted (R9).
- **History and differences are computed on read** from stored facts; no combined series, no causal
  claims (R10).
- **Personal details are field-encrypted and shown masked**; reveal needs re-authentication and is
  audited without values (R13).
- **Suggestions are fixed-template rules** with their facts, rule version, editable thresholds and
  audited dismissal; banned content is enforced by tests (R16).
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01 to F09.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, django-allauth (re-auth), Celery 5 and Redis 7
  (reading, cross-check recheck, reminders), `cryptography`. **No new third-party dependency** is planned:
  PDF text comes from F09/F03's existing extraction (`pypdfium2`, Tesseract); readers are F03's.
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js, and the Truestead design system. **No new dependency** (the chart is built on the design
  system's existing charting approach, see Constitution Check XII).

**Storage**: PostgreSQL 17 (tables in [data-model.md](data-model.md)) with RLS on every tenant table;
vault object storage for originals (F09); Redis for Celery.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (matching, reading
check, flag idempotency, differences, suggestion arithmetic, masking), Testcontainers-Postgres, golden-file
tests of the four readers on synthetic reports, schemathesis, import-linter; Vitest with Testing Library
and Playwright with axe (frontend).

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals**:
- Unknown-account answer visible within 15 seconds of opening a report (SC-004): flags are stored, the
  count is one indexed query (R22).
- Reading a 20-page report in about 10 seconds typically; the cross-check over a few hundred accounts in
  milliseconds after one candidate-pool fetch.
- Overview in one grouped query per member.

**Constraints**:
- Zero bureau credentials stored and zero requests to bureau sites (SC-005).
- Personal details unmasked only after re-authentication, in no view, export or log (SC-006).
- No access for anyone but the member and the owner; cross-household refusal 100% (SC-007).
- No score prediction, no product or lender recommendation (SC-008, FR-017).
- A report that fails the reading check records nothing.
- 100% coverage gate. OWASP ASVS Level 2.

**Scale/Scope**: One household, up to about 6 members, a few reports per member per year (tens in total),
up to about 60 accounts and 40 enquiries per report; eight routes in the frontend.

**Cross-feature assumptions** (each is a dependency `/speckit-tasks` must order or fake):

| # | Assumption | If wrong |
|---|---|---|
| A1 | F09 lets `credit` register link targets `credit_report` and `credit_dispute` with its own visibility function, and adds the document type `credit_report` (sensitive by default). | Add the type and the registration to F09's task list. |
| A2 | F03's reader runtime can host a second document kind (a score block, accounts with a per-month strip, enquiries, summary counts) and exposes `ReportReading`. | Fallback: `credit.domain.layouts`, a small declarative engine reusing F03's connector and versioning (OQ-2, resolved). |
| A3 | F19, F05 and F02 register adapters for `PlatformCreditAccounts` (candidate pool, outstanding as of a date, payment status for a month, next statement date). | Fakes in tests and dev; the screen shows which providers answered, so "unknown" is never claimed on missing coverage (OQ-3, resolved). |
| A4 | F02, F05 and F19 create forms accept a prefill (with outstanding status Derived and provenance) and call `credit.application.accounts.link` on success. | Credit cannot add records itself (Principle VII); linking to an existing record still works. |
| A5 | F10 exposes a reminder service (`schedule`, `cancel`) with minimal-content messages. | A null adapter shows due dates on the overview; reminders are added when F10 lands. |
| A6 | F03 mailbox collection can route a message from a watched sender to `credit` as a `credit_report` document for a chosen member (credit side: `create_from_collected`, task T113). | Upload remains the way in. |
| A7 | The owner supplies one anonymised real-layout report per bureau (task T110) before the readers are finished. | A bureau without a sample ships "synthetic only", marked on screen; SC-001 is not claimed for it (R25). |

## Requirements coverage

| Requirements | Where it is designed |
|---|---|
| FR-001 import, email source, duplicates | R2, R14; `POST /credit/reports`, F09 vault, `create_from_collected` (T113) |
| FR-002, FR-002a reading and readers, masking, external-use preview and audit | R3, R12, R25; `/external-preview`, `/external-submissions`; `BureauReport`, `ReportAccount`, `ReportEnquiry`, `ReportPaymentMonth` |
| FR-003 reading check | R5; `check_result`; `/credit/reports/{id}` |
| FR-004 no bureau access | R19; no credential fields, egress test |
| FR-005, FR-006 cross-check and unknown accounts; same account across bureaus | R6, R7, R8, R18, R24; `/bureau-comparison`; `AccountLink`, `/credit/report-accounts/*` |
| FR-007, FR-008 balance, late, adverse, overdue, closed-open, guarantor | R9; `CrossCheckFlag` |
| FR-009 enquiries | `EnquiryMark`, `ReportEnquiry`; `/credit/enquiries/*` |
| FR-010, FR-011 history and differences, no score | R10; `/credit/history`, `/credit/differences` |
| FR-012, FR-013 disputes and reminders | R11, R17; `Dispute`, `Reminders` port |
| FR-018 PAN identity check (added from OQ-8) | R15; `BureauReport.identity_check`, `identity_mismatch` flag, reassign |
| FR-014 personal details protected | R13; `ReportPersonalDetail` |
| FR-015 audit | every table's "Audit" line in data-model.md |
| FR-016 isolation and no grants | R4; `can_view_member`; contract test of no grant endpoint |
| FR-017, FR-017a no prediction; suggestions | R16; `Suggestion`; template and schema tests |
| SC-001 to SC-008 | quickstart scenarios 1, 4 to 8, 13, 14; test strategy R23 |

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F20 complies | Result |
|---|---|---|
| I. Single source of truth | Report originals live once, in the vault. Platform records stay in their owning modules: "add as record" returns a prefill the owning feature saves (R18), so credit holds no second copy of a loan or card. Report figures are facts copied from a document and are never read as platform balances. Unknown score, limit, balance and platform balance are null and shown as unknown, never zero (R9, R10). Guarantor accounts are shown as guarantees, not the member's debt. `missing_from_report` and "unknown" make gaps visible. Tracking by legal holder: matching uses the legal holder; economic responsibility does not change the match (spec edge case). | Pass |
| II. Facts accurate and provable | Every report-derived value links to its source document and row (provenance in `AccountPrefill`, flags and facts). Reading check against the report's own summary before anything is recorded (R5). Money is `NUMERIC(19,4)` and `Decimal`; the payment-to-threshold amount is rounded up to the paisa with exact arithmetic (R16). Status of values pushed to platform records is **Derived**. No invented values. Report rows are append-only; owner decisions are stored as superseded-not-overwritten (R8). No posting to the ledger occurs in F20. | Pass |
| III. Evidence-first ingestion | Original stored unaltered and fingerprinted before reading (F09); password-protected PDFs handled by F09; verification gate = reading check, failure records nothing; duplicates detected at byte and report-number level (R14); email collection is F03's, read-only and owner-authorised. | Pass |
| IV. Categorise, budgets, goals | Not applicable: no transactions, budgets or goals. | Pass (n/a) |
| V. Works, easy to use | Unknown accounts shown first, within 15 s (SC-004); one-click link, add, or dispute; failures visible (review queue with each failed comparison, provider-coverage notice, recheck result); multi-step operations (read, mark-not-mine plus dispute, reassign) are single transactions. | Pass |
| VI. Guidance never acts | Suggestions show facts, rule and version; no predictions, no products; dismissal audited; no endpoint pays, disputes or edits platform records on a suggestion (R16). Disputes are recorded, never filed. | Pass |
| VII. Modular monolith | New `pfm.credit` with domain, application, infrastructure, api. It imports only `common`, `audit.application`, `identity.application`, `documents.application`. Accounts, cards, loans, reminders and ingestion are ports whose adapters live in those modules. Domain code (matching, check, flags, diff, suggestions, masking) is plain Python; views and Celery tasks are thin. import-linter contracts added. | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) written first, reusing F01 components; Idempotency-Key on every creating POST; money as decimal strings; cursor pagination; problem details; the frontend uses the generated client only. | Pass |
| IX. Test-proven | See R23: test-first for matching, reading check, flags and arithmetic; Hypothesis properties; golden-file readers on synthetic reports; isolation, boundary, contract and acceptance suites; 100% line and branch. | Pass |
| X. Security and privacy | Field-level encryption and masking of personal details; reveal re-auth and audit; sensitive vault documents; masked, owner-previewed, audited external submissions only if the owner enables them; no credentials stored; minimal reminder content; no external sharing by default; member-and-owner-only access with 404 on others. Threat assessment below. | Pass |
| XI. Multi-tenancy | `tenant_id NOT NULL` and RLS on every table; per-tenant blind-index and field keys; shared reference datasets (alias, type map, adverse-status map) separate from household aliases. | Pass |
| XII. UI and brand | Composed from the inventory (Table, Card, Badge, FactStatusBadge, MaskedNumber, Money, Freshness line, Alert, Empty State, Dialog, Tabs, Combobox, Stepper form). **One new component**, `ScoreHistoryChart`: reason, the design system has a net-worth line pattern but no multi-series, per-series-scale chart component; states: default, hover and focus-visible (point tooltip, keyboard-navigable), loading (Skeleton), empty ("No reports yet"), error (Alert), disabled n/a; a data table alternative is always available for accessibility; series told apart by marker shape and label, not colour alone. Scores are not coloured by a hard-coded good/bad band. Voice: plain language ("on your credit report but not in the platform"). | Pass |
| Money & Ledger Rules | Decimal only; no float; no money movement; projections are not produced. | Pass |
| Technology stack | Mandated stack; no new technology. | Pass |

**Gate result**: Pass. No Complexity Tracking item.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| A member (or someone with access to a shared account) reads another member's report | One access function used by every endpoint, link target and public function; no grants; 404 not 403; isolation tests per endpoint and role (R4) |
| Report attached to the wrong member, exposing it to the wrong person | Identity check against the member's PAN with a flag; reassign is owner-only and audited (R15) |
| Identifiers leak through logs, audit, exports, notifications or the AI/assistant | Field-level encryption; masked display; reveal re-auth; no values in audit; reminder text without data; masking with owner preview and audit before any external use; disabled by default (R12, R13) |
| Crafted or malicious PDF | F09 scanning and sniffing; reading in the worker without network |
| Credential capture or scraping | No credential fields (schema test); no HTTP client outside two owner-enabled adapters (static check); egress-blocked acceptance run (R19) |
| Silent wrong match hides an unknown loan | Conservative match rule, evidence stored, ties never silent, property tests, seeded tests (R6) |
| Reading error records bad data | Reading check against the report's own summary; failure records nothing (R5) |
| Misleading guidance | Fixed templates, facts shown, banned-content tests, no prediction or product fields (R16) |
| Cross-household access | Fail-closed tenant managers, RLS, isolation tests (SC-007) |
| Residual risk: lender names, amounts and dates sent to an assistant or AI are not identifiers under the spec | Accepted and disclosed in the owner's preview; both paths are off by default |

## Project Structure

### Documentation (this feature)

```text
specs/020-credit-score-tracking/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R25
├── data-model.md        # Phase 1: tables, rules, state transitions, cross-module effects
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   └── openapi.yaml     # Phase 1: /api/v1/credit contract (reuses F01 components)
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── documents/                       # F09; gains document type credit_report; no code change beyond reference data
├── credit/                          # NEW module
│   ├── domain/                      # pure Python
│   │   ├── schema.py                # report schema a reader must produce (ReadResult)
│   │   ├── reading_check.py         # R5
│   │   ├── matching.py              # R6: match_account, evidence
│   │   ├── lenders.py               # normalisation and alias resolution (R7)
│   │   ├── tradeline.py             # tradeline and enquiry key inputs (R8)
│   │   ├── flags.py                 # R9: derive_flags and per-kind rules
│   │   ├── differences.py           # R10: diff_reports
│   │   ├── utilisation.py           # utilisation and payment-to-threshold (Decimal)
│   │   ├── suggestions.py           # R16: rules and template rendering
│   │   ├── masking.py               # R12, R13: mask_for_external, detail masks
│   │   ├── disputes.py              # R17: corrected-item rules
│   │   └── reference/               # lender_aliases_v1, credit_type_map_v1, adverse_status_map_v1, bureau_scales_v1, templates_v1
│   ├── application/
│   │   ├── access.py                # can_view_member (R4)
│   │   ├── ports.py                 # ReportReading, PlatformCreditAccounts, Reminders, BureauFeed
│   │   ├── reports.py               # create, read orchestration, reassign, supersede
│   │   ├── crosscheck.py            # match, persist, recheck
│   │   ├── accounts.py              # link, not-mine, expected-absent, prefill
│   │   ├── enquiries.py, flags.py, disputes.py, suggestions.py, history.py
│   │   ├── external_use.py          # masked preview, owner confirmation, audit (FR-002a)
│   │   ├── details.py               # masked list, reveal
│   │   ├── settings.py              # settings and aliases
│   │   └── summaries.py             # owner-only public summaries for other modules
│   ├── infrastructure/
│   │   ├── models.py, migrations/   # tables, RLS, partial unique indexes, check constraints, update trigger
│   │   ├── apps.py                  # registers vault link targets
│   │   ├── repositories.py, crypto.py
│   │   ├── tasks.py                 # Celery: read, recheck on platform events, refresh and dispute reminders
│   │   ├── adapters/                # null and fake providers for dev and tests
│   │   └── management/commands/load_f20_fixtures.py
│   └── api/                         # DRF views, serializers, URLs for every contract endpoint
├── accounts/, cards/, loans/        # later features register PlatformCreditAccounts adapters and accept prefill

backend/tests/
├── unit/credit/, property/credit/, integration/credit/
├── contract/, isolation/, acceptance/credit/

frontend/src/
├── app/credit/                      # overview, reports, reports/[id], history, enquiries, disputes, suggestions
├── app/settings/credit/page.tsx
└── components/credit/               # ScoreHistoryChart (new), FlagList, AccountMatchRow, PlatformCompare, SuggestionCard

tests/fixtures/anonymised/f20/       # synthetic reports for four bureaus plus the planted-case variants
```

**Structure Decision**: The F01 web-application layout with one new backend module, `credit`, because
Principle VII names bounded contexts and the credit-privacy rule must live in one place. All
cross-module knowledge goes through ports and the vault's link-target registry, so the dependency
points one way (accounts, cards, loans, reminders, ingestion → credit's ports; credit → documents).

## Changes to other modules and docs (for `/speckit-tasks`)

1. **F09 documents**: add document type `credit_report` (sensitive by default) and the registration
   hook for `credit_report` and `credit_dispute` link targets (A1).
2. **F03 ingestion**: report document kind and `ReportReading` port; mailbox routing to `credit`;
   assistant connector accepts report samples with masking (A2, A6).
3. **F02, F05, F19**: register `PlatformCreditAccounts` adapters; accept a prefill in their create
   forms and call `credit.application.accounts.link` (A3, A4). Publish an event when a platform record the
   report may touch changes, for the recheck task.
4. **F10**: reminder kinds `credit_report_refresh` and `credit_dispute_review` (A5).
5. **design-system (022)**: add `ScoreHistoryChart` to `components.md`.
6. **import-linter**: `credit` may import only `common`, `audit.application`, `identity.application`,
   `documents.application`; no module imports `credit` internals; only `credit.application.summaries`
   is public to others.
7. **F21 assistant and F13 health score**: must not read credit data; they may call only `credit.application.summaries`, which is owner-only and which the F21 plan excludes (OQ-4). Add the exclusion to the F21 spec, plan and tasks (task T118 adds the credit-side test).
8. **Docs**: update `docs/architecture.md` (module list, credit privacy rule) and `.env.example`
   (variable names only).
9. **Build order**: F20 after F19, F05 and F10 in the catalogue; if built earlier, the fakes keep it
   testable and the provider-coverage notice keeps "unknown" honest (OQ-3).

## Post-Design Constitution Re-check

- **data-model.md**: every table has `tenant_id` and RLS; identifiers are ciphertext with masked
  companions; report rows append-only; unknowns are null; no table stores a platform balance; reference
  data separate from tenant data; no column predicts a score or names a product; no credential column.
- **contracts/openapi.yaml**: personal identifiers only masked, with one re-auth-gated reveal; no grant
  endpoint; no combined-bureau series; no causal field in differences; Idempotency-Key on every creating
  POST; cursor pagination; problem details; 404 for other members' data; `additionalProperties: false` on
  write models so credential-like fields are rejected.
- **quickstart.md**: covers four-bureau golden reading, reading-check block, duplicates, unknown and
  ambiguous matches, add/link/dispute, planted problems, suggestion arithmetic and banned content,
  enquiry carry-over, history and differences, disputes and reminders, reader fix, privacy and isolation,
  no-egress, and deletion.

Result: **Pass**.

## Open questions

All eleven questions were **Resolved** by the owner (Owner decision 2 Dec 2026: accept plan default). The table keeps each question with the accepted default, which is now a settled decision, not an assumption. No question is open.

| # | Question | Accepted default |
|---|---|---|
| OQ-1 | The spec's feature numbers (F02, F03, F05, F09, F10, F19) differ from the spec directory numbers (002, 004, 007, 003, 008, 006). Is the spec's catalogue numbering the intended reference? | Yes; this plan keeps catalogue numbers and maps them once in research.md. **Resolved. Owner decision 2 Dec 2026: accept plan default.** |
| OQ-2 | Can F03's reader runtime host a non-tabular document kind (score block, accounts with monthly strips)? F03 has no plan yet. | Yes (A2); fallback is a small layout engine in `credit.domain`, with no change to behaviour or data. **Resolved. Owner decision 2 Dec 2026: accept plan default.** |
| OQ-3 | If the credit-card or loan modules are not yet built when F20 ships, "unknown account" would wrongly include their accounts. Should F20 wait for F05 and F19, or ship with a provider-coverage notice? | Ship order per the catalogue (after F19, F05, F10); the report screen always lists which providers answered and never flags as unknown against a missing provider. **Resolved. Owner decision 2 Dec 2026: accept plan default.** |
| OQ-4 | May other features' read-only views, the F21 assistant or the F13 health score use credit data (for example utilisation)? The spec allows only owner-visible summaries. | Only `credit.application.summaries`, owner-only. The F21 assistant is **not** given credit data (it would otherwise read member data); the F21 plan and tasks must exclude it (task T118). **Resolved. Owner decision 2 Dec 2026: accept plan default.** |
| OQ-5 | The spec's "shared alias list": shared reference data only, or also household additions? | Both: shared read-only dataset plus owner-confirmed household aliases that never alter the shared list. **Resolved. Owner decision 2 Dec 2026: accept plan default.** |
| OQ-6 | Do lender branch addresses printed inside account rows count as personal identifiers to mask before sending to an assistant or AI? | Yes if the row text contains an address-like pattern; the personal-details section is always removed wholesale and the owner previews what is sent. **Resolved. Owner decision 2 Dec 2026: accept plan default.** |
| OQ-7 | How often should open disputes be reviewed (FR-013 says "check open disputes" without an interval)? | 30 days, editable in settings. **Resolved. Owner decision 2 Dec 2026: accept plan default.** |
| OQ-8 | Should a report whose PAN differs from the chosen member's PAN be blocked or only flagged? (Not in the spec; proposed protection.) | Flagged (`identity_mismatch`), recorded, owner can reassign; never blocked. **Resolved. Owner decision 2 Dec 2026: accept plan default.** |
| OQ-9 | When the owner deletes a report's vault document, should score history points remain? | Score, date and bureau remain unless the owner chooses "delete all data from this report". Task T102 is unblocked. **Resolved. Owner decision 2 Dec 2026: accept plan default.** |
| OQ-10 | What balance tolerance should flag a difference (the spec's example is ₹12,000; no tolerance given)? And how long after closing may a bureau still list an account open before it is a "possible reporting error"? | Tolerance ₹1.00 and 45 days, both editable settings. **Resolved. Owner decision 2 Dec 2026: accept plan default.** |
| OQ-11 | Should payment-history months with no platform record (account tracked only from a later date) be shown as "platform unknown" rather than disagree? | Yes (Principle I). **Resolved. Owner decision 2 Dec 2026: accept plan default.** |

## Complexity Tracking

No constitution violations. Two design choices are noted for review, not as violations:

| Choice | Why needed | Simpler alternative rejected because |
|---|---|---|
| Ports in `credit.application` instead of importing accounts, cards and loans | Principle VII forbids importing other modules' models; three of those modules do not exist yet | Direct imports would couple credit to modules not yet built and break the boundary contract |
| A stored `CrossCheckFlag` table instead of computing flags on read | Owner state, dispute links and "cleared" history must persist across rechecks | Compute-on-read would lose acknowledgements and could not show what changed since the previous report |
