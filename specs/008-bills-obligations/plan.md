# Implementation Plan: Bills, Obligations, Reminders & Subscriptions

**Branch**: `008-bills-obligations` (spec directory; no git branch created) | **Date**: 2026-12-02 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/008-bills-obligations/spec.md`

## Summary

F08 makes every bill and commitment an obligation with a due date and a status, shows everything due
in one place, reminds the owner on the channels they choose, warns before an auto-debit bounces, and
tracks subscriptions. An obligation is paid only when a real ledger line is matched to it.

The approach (see [research.md](research.md)):

- Two new modules: `pfm.obligations` (obligations, occurrences, bills, matching, advance coverage,
  mandates, subscriptions, low-balance check) and `pfm.notifications` (channels, preferences, alerts,
  delivery). Other features publish alerts through `notifications.application`.
- Terms are append-only and effective-dated; occurrences are materialised for a rolling 12 months.
  Paid, partly paid, overdue and paid in advance are **computed** from active matches, coverage and the
  date, never stored (R4).
- Matching is a pure domain service driven by ledger events. Ambiguity always goes to the owner.
  Obligations owned by loans or cards take status from those features and are never matched here (R3, R5).
- Bills are read by deterministic readers from the ingestion framework; F08 only consumes a typed
  `BillRead` and stores every bill detail (R6).
- Reminders come from a 5-minute Celery tick that re-checks live status at send time, combines messages
  per member and channel, and respects quiet hours (R8).
- Channels are ports and adapters: in-app, email, web push, Telegram now; WhatsApp and SMS are enum values
  marked "coming soon". Message content is built only from an allow-listed template registry, so third-party
  messages cannot carry account numbers or PAN, and amounts only on opt-in (R9, R10).
- Delivery is per-channel, retried for up to 6 hours, logged, and failures surface in the app (R11).
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as F01.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, django-allauth, Celery 5 (with beat) and Redis 7,
  `cryptography`. New: `pywebpush` (web push), `httpx` (Telegram Bot API) (research R21).
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  decimal.js, the Truestead design system.

**Storage**: PostgreSQL 17 (`NUMERIC` money, triggers for append-only tables and unique line allocation,
row-level security on every tenant table); Redis as Celery broker. No new object storage: bills live in
the F03 vault.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis, Testcontainers-Postgres,
schemathesis, import-linter; Vitest with Testing Library and Playwright with axe. Time travel through a
`Clock` port; fake channel providers for outage tests.

**Target Platform**: Linux containers; mobile-friendly PWA. Web push needs HTTPS and a service worker.

**Project Type**: Web application (Django API + Next.js frontend), as F01.

**Performance Goals**:
- Upcoming (30 days) renders in under 10 s from opening the app (SC-001); target under 500 ms API time for
  200 occurrences.
- 99% of reminders on healthy channels sent within 15 minutes of schedule (SC-003).
- Matching a posted entry in under 5 s after commit.

**Constraints**:
- Exact decimal money only. Unknown amounts are `null`, never zero.
- No payment initiation anywhere (FR-029, Principle VI).
- Third-party messages never contain full account or card numbers or PAN (SC-006).
- Reminders for already-paid items: zero (SC-004).
- One combined message per channel per member per scheduled time.
- No PII in logs; delivery logs hold minimised previews only.

**Scale/Scope**: One household, about 60 active obligations, 12-month occurrence horizon (about 700 rows),
up to 5 members, a few hundred deliveries a month.

**Unknowns**: No item is left as NEEDS CLARIFICATION that blocks design. The fourteen open questions were all answered by the owner (2 Dec 2026, accept plan default); see **Decisions on open questions**.

## Constitution Check

*GATE: passes before Phase 0; re-checked after Phase 1 design.*

| Principle | How F08 complies | Result |
|---|---|---|
| I. Single source of truth | Schedules for EMIs and card bills stay with loans and cards; F08 references them (R3). F01 recurring items are referenced, not copied. Status is computed from matches, never stored as a flag (R4). Unknown amounts are null and shown as "not yet known". Subscription due dates come from the obligation, not a second schedule (R13). | Pass |
| II. Facts accurate and provable | Paid exists only through an active match to a posted ledger line (R4, R5). Reversal voids the match. Bill totals must reconcile to components or the bill waits in review (data-model Bill rule). Advance allocations sum exactly to the payment (R7). Append-only match, occurrence and terms history. | Pass |
| III. Evidence-first | Bill emails and PDFs are stored unaltered in the vault and read by deterministic readers; unreadable bills go to review and the amount is never guessed (R6). | Pass |
| IV. Categorise everything | Obligations carry a category; matched payments keep the F01 category flow. Subscription proposals come from F05 detection. | Pass |
| V. Works and easy to use | Unknown amounts and failures are visible (channel-failing notice, review queue). Combined reminders avoid storms. Plain-language screens. Upcoming in one view. | Pass |
| VI. Guidance never acts | Reminders and warnings only; mandates are information; no bank link; assistant changes need owner confirmation (R14, R17). Low-balance is a labelled warning with as-of date. | Pass |
| VII. Modular monolith | New `obligations` and `notifications` modules, four layers each. `notifications` imports no business module. Cross-module use only via `application` ports (`ObligationFeed`, `AccountBalances`, `AccountVisibility`, vault link registry). New import-linter contracts below. | Pass |
| VIII. API-first | OpenAPI first; decimal-string money; cursor pagination; Idempotency-Key on creating POSTs; problem details; `/api/v1`. No endpoint pays anything. | Pass |
| IX. Test-proven | Test-first for matching, schedules, coverage allocation and message templates; Hypothesis invariants; real PostgreSQL; contract, isolation, inspection and Playwright tests; 100% line and branch (R20). | Pass |
| X. Security and privacy | Channels off until verified; in-app always on; per-channel alert types; amounts opt-in; allow-listed templates; retry and logging; one channel's failure never blocks another. Addresses, chat ids, consumer and mandate numbers field-encrypted; verification codes hashed and single-use; bot token and VAPID key in secrets; audit vocabulary R16. Threat assessment below. | Pass |
| XI. Multi-tenancy | `tenant_id NOT NULL` and RLS on every table; per-tenant settings, rules and keys; the channel provider credentials are deployment config (single-tenant first). | Pass |
| XII. UI and brand | Existing component inventory only; unknown shown as unknown; badges pair colour with text; copy per DESIGN_RULES. No new component proposed (calendar is a composition, OQ-10). | Pass |
| Money & Ledger Rules | `NUMERIC(19,4)`, `ROUND_HALF_UP` at the named boundary (per-period cost, annualised cost); F08 writes no journal entries. | Pass |
| Technology stack | Only mandated stack plus two small, justified dependencies (default-level change: MINOR note, none needed since they are libraries, not stack layers). | Pass |

**Gate result**: Pass. Complexity Tracking is empty.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| Cross-household access to obligations, preferences or delivery logs | Fail-closed tenant managers, RLS, isolation tests on every endpoint (SC-009) |
| A member seeing obligations or accounts they should not | One visibility function over `AccountVisibility`; hidden items return 404; owner health view shows no addresses |
| Sensitive data leaking through third-party channels | Allow-listed placeholders (no account, card or PAN placeholder exists); amounts only on opt-in; inspection test on every template and sampled sends (SC-006) |
| Hijacking a channel (attacker verifies someone else's address or chat) | Single-use hashed codes with 15-minute expiry and attempt limits; Telegram binds chat id through the member's own code; address change resets to unverified |
| Reminder abuse or spam through the API | Rate limits on verification start; combined messages; per-channel caps |
| Forged or malicious bill emails | Only watched senders and deterministic readers; component total check; failed reads go to review; documents scanned by the vault |
| Assistant (connector) altering records | `PendingChange` needs owner confirmation; same service as UI; audited with connector identity |
| Secrets in code or logs | Bot token, VAPID and SMTP credentials in the secret store; logs use a field allow-list; delivery previews are minimised |
| Replay or double submission | Idempotency keys; unique allocation trigger; unique dedupe key on alerts |
| Third-party provider outage or leak | Failure isolation per channel; retry cap; no financial identifiers sent |

## Project Structure

### Documentation (this feature)

```text
specs/008-bills-obligations/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R21
├── data-model.md        # Phase 1: tables, rules, state transitions, ports
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   └── openapi.yaml     # Phase 1: /api/v1 contract
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── obligations/
│   ├── domain/          # schedule generation, matcher, advance allocation, annualised cost,
│   │                    # duplicate scoring, reminder rule resolution, low-balance rule (no Django)
│   ├── application/     # services, DTOs, ports (ObligationFeed, AccountBalances, Clock), events
│   ├── infrastructure/  # models, repositories, migrations (triggers, RLS), Celery tasks
│   └── api/             # DRF views, serializers, routes
└── notifications/
    ├── domain/          # message templates (allow-list), quiet-hours shift, retry schedule, combining
    ├── application/     # publish_alert, preferences, verification, dispatch services, ChannelProvider port
    ├── infrastructure/  # models, channel adapters (in_app, email, web_push, telegram), Celery tasks
    └── api/

backend/tests/{unit,property,integration,contract,isolation}/   # obligations/ and notifications/ subfolders
tests/fixtures/anonymised/bills/                                # anonymised bill emails and PDFs only

frontend/src/app/
├── upcoming/            # list, calendar
├── obligations/         # list, new, [id]
├── occurrences/[id]/
├── subscriptions/
├── alerts/
└── settings/notifications/
```

**Structure Decision**: Same web-application layout as F01. New import-linter contracts: `notifications`
may import only `pfm.common`, `pfm.audit.application`, `pfm.identity.application`; `obligations` may import
`ledger.application`, `accounts.application`, `documents.application`, `notifications.application`,
`identity.application`, `audit.application`; no module imports another's internals; `domain` never imports
Django.

## Decisions on open questions

All questions were answered by the owner on 2 Dec 2026: accept the plan default for each. Each row
shows the question and the decision now in force.

| # | Question | Decision | Affects |
|---|---|---|---|
| OQ-1 | Which spec directories do the spec's feature numbers refer to? (vault 003, ingestion and readers 004, categorisation 005, cards 006, loans 007; recorded in spec.md) | Resolved. Owner decision 2 Dec 2026: accept plan default. Ports are named by capability. | R3, R6 |
| OQ-2 | When exactly one clear candidate payment exists, should the match be made automatically or only proposed? Spec says "proposes or makes". | Resolved. Owner decision 2 Dec 2026: accept plan default. Auto-match only for a fixed-amount obligation with one candidate; everything else is a proposal. A household setting can switch to proposals only. | R5, SC-002 |
| OQ-3 | May third-party messages name the payee? FR-019 forbids numbers, PAN and amounts, not names, but Principle X asks for minimal content by default. | Resolved. Owner decision 2 Dec 2026: accept plan default. Names omitted by default; shown only when the channel's amount opt-in is on. | R10 |
| OQ-4 | Which balance does the low-balance check use? (spec FR-026: latest ledger balance with its as-of date; stale if over 7 days old) | Resolved. Owner decision 2 Dec 2026: accept plan default. Latest ledger balance. | R12 |
| OQ-5 | Who receives a low-balance warning: the paying account's holders, the responsible member, or the owner? | Resolved. Owner decision 2 Dec 2026: accept plan default. Responsible member, plus the owner. | R12, FR-018 |
| OQ-6 | On a detected price change, does the subscription price update automatically (US8 AS4 says it updates) or only after the owner confirms? | Resolved. Owner decision 2 Dec 2026: accept plan default. Alert is raised and the price version is appended automatically from the matched charge, marked source `detected_charge`; owner can correct. | R13 |
| OQ-7 | A responsible person with no login (a household "person" without a membership): where do their reminders go? | Resolved. Owner decision 2 Dec 2026: accept plan default. They get none; the owner is told once that the obligation has no reachable responsible member and is alerted on overdue. | R15 |
| OQ-8 | The connector (assistant) spec is not written. Is `PendingChange` the right contract? | Resolved. Owner decision 2 Dec 2026: accept plan default. Yes; only this minimal contract is built here and may move to the connector feature. | R17 |
| OQ-9 | Retention of delivery history. | Resolved. Owner decision 2 Dec 2026: accept plan default. 24 months, then purged. Audit kept with the chain. | R18 |
| OQ-10 | Does the design system provide a month Calendar component? | Resolved. Owner decision 2 Dec 2026: accept plan default. Not in the inventory; build the calendar as a composition. If the design-system owner later adds a Calendar component, switch to it via a proposal in the design-system spec. | R19 |
| OQ-11 | A stale balance with enough money: warn or stay silent? US7 AS3 says warn that it may be out of date. | Resolved. Owner decision 2 Dec 2026: accept plan default. Warn (once per occurrence) with the stale note. | R12 |
| OQ-12 | Should overdue and low-balance reminders respect quiet hours? | Resolved. Owner decision 2 Dec 2026: accept plan default. Yes for third-party channels; in-app immediate. A per-member "urgent bypass" is not built. | R8 |
| OQ-13 | Alert types for budget, unusual spending and import results are produced by features not yet planned (F04/F03 numbering). | Resolved. Owner decision 2 Dec 2026: accept plan default. They publish through `publish_alert`; F08 owns only types and delivery. | R1 |
| OQ-14 | Email sender: which SMTP provider and sending domain, and Telegram bot name? | Resolved. Owner decision 2 Dec 2026: accept plan default. Deployment configuration; dev uses MailHog and a fake Telegram. | R9 |

## Post-Design Constitution Re-check

- **data-model.md**: tenant id and RLS everywhere; append-only history for terms, occurrence events, match
  events and price versions; no stored paid flag; unknown amounts null; identifiers encrypted.
- **contracts/openapi.yaml**: decimal-string money; cursor pagination; Idempotency-Key on creating POSTs;
  problem details; no payment endpoint; masked identifiers; assistant changes confirmed by the owner.
- **quickstart.md**: covers paid-only-by-match, reminders, minimisation, outage isolation, low balance,
  advance coverage, isolation and the coverage gate.

Result: **Pass**, no new deviations.

## Complexity Tracking

No violations to justify.

## Amendment from F06 (Investment Portfolio)

F06 defines `ObligationsPort` (`pfm.investments.application.ports`): `upsert_sip(plan)`,
`cancel_sip(plan_id)` and a callback to read paid and missed status. F10 provides the real adapter
that turns an active SIP into a recurring obligation and reports each month paid or missed; until
then F06 uses a no-op adapter and derives made and missed months from its own transactions.


## Interfaces the cash flow forecast reads (F11, T131)

- `application.expected_obligations(as_of, end)`: dated expected payments with amount, account and commitment class.
- `raise_low_balance_alert(...)` and `clear_low_balance_alert(...)`: how F11 raises and clears its flag alert.
- Event `ObligationChanged`.

Recorded from `specs/012-cash-flow-forecast/research.md` R1. F11 reads these through `pfm.forecast.application.ports` and uses a null adapter until they exist; see `docs/pending-work.md` under "012 Cash flow forecast".
