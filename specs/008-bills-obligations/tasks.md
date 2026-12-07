---

description: "Task list for F08 Bills, Obligations, Reminders & Subscriptions"
---

# Tasks: Bills, Obligations, Reminders & Subscriptions

**Input**: Design documents from `specs/008-bills-obligations/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory. Matching, schedule, money
(advance allocation, annualised cost) and message-content code is written test-first, and the coverage
gate is 100% line and branch. In every phase, write the test tasks first and confirm they fail before
you implement.

**Organization**: Tasks are grouped by user story (US1–US8 from spec.md). Reminders (US4) need only the
always-on in-app channel, which is built in Phase 2, so US4 does not wait for US5 (other channels).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US8).
- Field constraints are cited as `data-model.md Entity.field`. The data model is the source of truth.
- Open questions OQ-1…OQ-14 are all resolved (owner decision 2 Dec 2026: accept plan default); see
  plan.md. The decisions are built into the tasks that name them.

## Path Conventions

- Backend modules: `backend/pfm/obligations/` and `backend/pfm/notifications/`, each with
  `{domain,application,infrastructure,api}/`
- Backend tests: `backend/tests/{unit,property,integration,contract,isolation,acceptance}/`
  (subfolders `obligations/`, `notifications/`)
- Frontend: `frontend/src/app/{upcoming,obligations,occurrences,subscriptions,alerts,settings/notifications}/`,
  `frontend/src/components/`, `frontend/tests/`
- Fixtures: `tests/fixtures/anonymised/bills/`

## Before you start: prerequisites

| Needs | From | First phase that needs it |
|---|---|---|
| Journal entries, `EntriesPosted` and reversal events, recurring items, `AccountVisibility`, audit, idempotency, tenancy | F01 (`specs/001-ledger-core/`) | Phase 2 |
| `AccountBalances.balance_as_of`, financial accounts, per-tenant field encryption | F02 (`specs/002-account-management/`) | Phase 2, US7 |
| Vault link-target registry, document links, expiry dates | `specs/003-document-vault/` | US2 |
| Ingestion reader framework and review queue (`BillRead`) | `specs/004-statement-ingestion/` (spec only so far) | US2 (T054 stays a port stub until built) |
| Recurring-payment proposals | `specs/005-categorisation-budgets/` (spec only) | US8 (port stub until built) |
| `ObligationFeed` implementers for card bills and EMIs | `specs/006-credit-cards/`, `specs/007-loan-management/` (spec only) | US1, US3 (port defined here, fakes in tests) |

---

## Phase 1: Setup

- [X] T001 Create module skeletons `backend/pfm/obligations/` and `backend/pfm/notifications/` with the four layers and `apps.py` registration, mirroring `backend/pfm/accounts/`
- [X] T002 [P] Add import-linter contracts in `backend/.importlinter`: notifications imports only common, audit.application, identity.application; obligations imports only ledger, accounts, documents, notifications, identity, audit `.application`; domain never imports Django (plan Structure Decision)
- [X] T003 [P] Add dependencies `pywebpush` and `httpx` to `backend/pyproject.toml` and lockfile (research R21)
- [X] T004 [P] Add env variable names only to `.env.example`: `TELEGRAM_BOT_TOKEN`, `VAPID_PRIVATE_KEY`, `VAPID_PUBLIC_KEY`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_FROM` and add MailHog to `docker-compose.yml`
- [X] T005 [P] Create anonymised bill fixtures (at least two billers, for example electricity and broadband: email + PDF, a failing-total bill, an unreadable bill) in `tests/fixtures/anonymised/bills/` with a README stating they are synthetic
- [X] T006 [P] Add Celery beat schedule entries (5-minute reminder tick, daily occurrence generation, daily autopay check, daily subscription check, nightly retention purge) in `backend/config/celery.py`
- [X] T007 [P] Configure frontend route folders and add routes to the navigation in `frontend/src/app/` and `frontend/src/components/nav/` using existing Sidebar components
- [X] T008 Run `pnpm generate:api` against `specs/008-bills-obligations/contracts/openapi.yaml`; the generated client directory is gitignored and excluded from coverage

---

## Phase 2: Foundational (blocks all user stories)

**Purpose**: core tables, ports, schedule logic, alerts with the in-app channel, visibility.

### Tests first

- [X] T009 [P] Unit tests for schedule generation (weekly, monthly, quarterly, half-yearly, yearly, every N months, one-off; month-end clamping with anchor kept; leap year) in `backend/tests/unit/obligations/test_schedule.py`
- [X] T010 [P] Property tests (Hypothesis) that generated due dates are strictly increasing and clamp correctly in `backend/tests/property/obligations/test_schedule_props.py`
- [X] T011 [P] Integration tests for append-only triggers on ObligationTerms, OccurrenceEvent, MatchEvent, SubscriptionPriceVersion, and RLS on every new table in `backend/tests/integration/obligations/test_triggers_rls.py`
- [X] T012 [P] Isolation tests across tenants and members for every endpoint (grown per story) in `backend/tests/isolation/obligations/test_isolation.py` (SC-009, FR-031)
- [X] T013 [P] Unit tests for the visibility function (owner sees all; member sees responsible or account-held items; hidden returns not found) in `backend/tests/unit/obligations/test_visibility.py`

### Implementation

- [X] T014 [P] Domain `schedule.py`: due-date generation with anchor-day clamping in `backend/pfm/obligations/domain/schedule.py` (`data-model.md ObligationTerms.schedule_kind`, `ObligationTerms.interval_n`, `ObligationTerms.anchor_date`)
- [X] T015 Models and migration for Obligation, ObligationTerms, Occurrence, OccurrenceEvent, ObligationMatch and MatchEvent (with the unique-allocation trigger) with tenant_id, RLS, append-only triggers in `backend/pfm/obligations/infrastructure/models.py` (`data-model.md Obligation.kind`, `Obligation.source`, `Obligation.owner_module`, `Obligation.state`, `ObligationTerms.amount`, `ObligationTerms.payment_method`, `ObligationTerms.reminder_offsets`, `Occurrence.due_date`, `Occurrence.amount_basis`, `Occurrence.state`, `Occurrence.waive_reason`) Also cites `data-model.md Obligation.payee_label`, `data-model.md ObligationTerms.amount_is_fixed`, `data-model.md ObligationTerms.responsible_person_id`, `data-model.md ObligationTerms.paying_account_id`, `data-model.md Occurrence.amount_after_due`, `data-model.md Occurrence.terms_id`, `data-model.md ObligationMatch.amount`, `data-model.md ObligationMatch.how`, `data-model.md ObligationMatch.state`.
- [X] T016 [P] Tenant-scoped repositories for obligations and occurrences in `backend/pfm/obligations/infrastructure/repositories.py`
- [X] T017 Domain `display_status.py`: computed status from state, active matches, coverage and today (research R4) in `backend/pfm/obligations/domain/display_status.py`, with unit tests in `backend/tests/unit/obligations/test_display_status.py`
- [X] T018 [P] Ports in `backend/pfm/obligations/application/ports.py`: `ObligationFeed`, `AccountBalances`, `Clock` and fakes in `backend/tests/fakes/`
- [X] T019 Visibility function using F01 `AccountVisibility` in `backend/pfm/obligations/application/visibility.py` (FR-031)
- [X] T020 Occurrence generation service and daily task (rolling 12 months, on terms change from the change date, never regenerating past rows) in `backend/pfm/obligations/application/generation.py` and `backend/pfm/obligations/infrastructure/tasks.py`
- [X] T021 Notifications models and migration: NotificationChannel, ChannelAlertType, MemberPreferences, Alert, Notification, DeliveryAttempt, ChannelHealth, VerificationChallenge, ProviderUsage with RLS in `backend/pfm/notifications/infrastructure/models.py` (`data-model.md NotificationChannel.channel`, `NotificationChannel.availability`, `NotificationChannel.enabled`, `NotificationChannel.verified`, `NotificationChannel.include_amounts`, `Alert.dedupe_key`, `Alert.state`, `DeliveryAttempt.status`)
- [X] T022 Seed the six channel rows per member on membership creation (in-app enabled and verified; email, web push, Telegram off; WhatsApp and SMS `coming_soon`) in `backend/pfm/notifications/application/bootstrap.py` (FR-016, FR-017)
- [X] T023 [P] `ChannelProvider` port, `InAppChannel` adapter and the base per-channel delivery task (one attempt, `DeliveryAttempt` row, minimised preview, no retry yet) in `backend/pfm/notifications/application/ports.py`, `backend/pfm/notifications/infrastructure/channels/in_app.py` and `backend/pfm/notifications/application/delivery.py` Also cites `data-model.md DeliveryAttempt.attempt_no`.
- [X] T024 `publish_alert` application service with dedupe key in `backend/pfm/notifications/application/publish.py` (used by every producer)
- [X] T025 Audit vocabulary for obligation, match, coverage, mandate, subscription, channel, preference and connector actions with masked before/after in `backend/pfm/obligations/application/audit_events.py` and `backend/pfm/notifications/application/audit_events.py` (research R16, FR-030)
- [X] T026 [P] Frontend shared pieces: occurrence row, status badge with text and icon, "Amount not yet known" display using existing Money and Badge components in `frontend/src/components/obligations/`
- [X] T027 ObligationFeed registration: push endpoint for owner modules to create obligations and set owner-module status, rejecting local matching for them in `backend/pfm/obligations/application/feed.py`
- [X] T028 Wire the F01 recurring-item reference: create a `ledger_recurring` obligation that mirrors the schedule through `ledger.application` without copying it in `backend/pfm/obligations/application/from_recurring.py` (`data-model.md Obligation.source_ref`)

**Checkpoint**: obligations and occurrences can exist; alerts can reach in-app.

---

## Phase 3: User Story 1 — See everything that is due (P1)

**Goal**: one Upcoming view and calendar across all sources with totals and filters.

**Independent test**: with an EMI and two card bills (via the fake feed), a recurring electricity bill and two manual bills, Upcoming lists all with correct amounts, dates, statuses, totals, overdue first (quickstart 1, 2).

### Tests first

- [X] T029 [P] [US1] Contract tests for `/upcoming` and `/upcoming/calendar` in `backend/tests/contract/obligations/test_upcoming_contract.py`
- [X] T030 [P] [US1] Acceptance test for scenarios US1 AS1–AS5 including unknown amount total note and overdue ordering in `backend/tests/acceptance/obligations/test_us1_upcoming.py`
- [X] T031 [P] [US1] Unit tests for totals (known only, unknown count) and recent range in `backend/tests/unit/obligations/test_upcoming_totals.py`
- [X] T032 [P] [US1] Vitest tests for the upcoming list and calendar components in `frontend/tests/unit/upcoming.test.tsx`

### Implementation

- [X] T033 [US1] Upcoming query service (horizon, filters by property, account, category, source, status, responsible member; overdue first) in `backend/pfm/obligations/application/upcoming.py` (FR-010, FR-011)
- [X] T034 [US1] Calendar query service in `backend/pfm/obligations/application/calendar.py`
- [X] T035 [US1] API views, serializers and routes for `/upcoming` and `/upcoming/calendar` in `backend/pfm/obligations/api/upcoming.py`
- [X] T036 [US1] Above-mandate-limit advisory flag in the summary (data only; mandates arrive in US7) in `backend/pfm/obligations/application/upcoming.py`
- [X] T037 [P] [US1] Upcoming page with horizon, filters, totals and "excludes unknown amounts" note in `frontend/src/app/upcoming/page.tsx`
- [X] T038 [P] [US1] Calendar page as a composition of Card and Badge in `frontend/src/app/upcoming/calendar/page.tsx` (OQ-10 decided: composition, no new component)
- [ ] T039 [US1] Playwright flow with axe scan: open Upcoming, filter, open calendar day, open detail in `frontend/tests/e2e/upcoming.spec.ts` (SC-001 timing assertion)

**Checkpoint**: US1 demonstrable.

---

## Phase 4: User Story 2 — Track any bill or commitment (P1)

**Goal**: create, change, skip, end obligations; record bills; read bills from email; advance coverage; duplicate warning; assistant proposals.

**Independent test**: add a recurring and a one-off obligation, receive a bill for one occurrence, only that occurrence changes (quickstart 3, 9, 10).

### Tests first

- [X] T040 [P] [US2] Contract tests for obligations, occurrences, bill, advance-coverage, duplicate and connector endpoints in `backend/tests/contract/obligations/test_obligations_contract.py`
- [X] T041 [P] [US2] Unit tests for advance allocation: ₹27,000.00 over six months; ₹10,989.00 over twelve with one free period gives ₹915.75; remainder on last period; sums exact in `backend/tests/unit/obligations/test_advance_allocation.py`
- [X] T042 [P] [US2] Property tests that coverage allocations always sum to the payment and no active coverage overlaps in `backend/tests/property/obligations/test_coverage_props.py`
- [X] T043 [P] [US2] Unit tests for bill totals check (components must reconcile to amount due or bill is `needs_review`) and consumer-number masking in `backend/tests/unit/obligations/test_bill.py`
- [X] T044 [P] [US2] Unit tests for duplicate scoring in `backend/tests/unit/obligations/test_duplicates.py`
- [X] T045 [P] [US2] Integration tests for bill receipt from a `BillRead` (fixtures), routing by blind index, ambiguous occurrence goes to review, stored document linked via the vault registry in `backend/tests/integration/obligations/test_bill_receipt.py`
- [X] T046 [P] [US2] Acceptance tests for US2 AS1–AS9 in `backend/tests/acceptance/obligations/test_us2_obligations.py`
- [X] T047 [P] [US2] Unit tests for `PendingChange` confirmation executing the UI service and auditing in `backend/tests/unit/obligations/test_pending_change.py`

### Implementation

- [X] T048 [P] [US2] Models and migration: Bill, BillComponent, AdvanceCoverage, AdvanceCoverageItem, DuplicateCandidate, PendingChange in `backend/pfm/obligations/infrastructure/models.py` (`data-model.md Bill.consumer_number_enc`, `Bill.consumer_number_index`, `Bill.amount_due`, `Bill.status`, `Bill.extras`, `AdvanceCoverage.periods_covered`, `AdvanceCoverage.effective_per_period`, `AdvanceCoverageItem.allocated_amount`, `PendingChange.state`) Also cites `data-model.md Bill.origin`, `data-model.md Bill.amount_after_due`, `data-model.md AdvanceCoverage.offer_paid_periods`, `data-model.md AdvanceCoverage.offer_free_periods`, `data-model.md AdvanceCoverageItem.is_free_period`.
- [X] T049 [P] [US2] Domain `advance.py`: per-period allocation with ROUND_HALF_UP and remainder on the last period, offer handling, effective cost in `backend/pfm/obligations/domain/advance.py`
- [X] T050 [P] [US2] Domain `bill.py`: totals reconciliation and masking in `backend/pfm/obligations/domain/bill.py`
- [X] T051 [P] [US2] Domain `duplicates.py` scoring in `backend/pfm/obligations/domain/duplicates.py`
- [X] T052 [US2] Obligation services: create, change terms (append version), end, skip, waive, cancel, restore in `backend/pfm/obligations/application/obligations.py` (FR-001, FR-003, FR-004, FR-013)
- [X] T053 [US2] Record received bill service (manual): sets occurrence `received`, stores bill, optional vault link in `backend/pfm/obligations/application/bills.py` (FR-004, FR-004b)
- [X] T054 [US2] `receive_bill(BillRead)` consumer and reader registration, with `BillRead` port stub until 004 exists, in `backend/pfm/obligations/application/bill_reader.py` (FR-004a, research R6)
- [X] T055 [US2] Advance coverage service: create, void, reminder exclusion hook in `backend/pfm/obligations/application/coverage.py` (FR-004c)
- [X] T056 [US2] Duplicate detection on create and merge/dismiss services (externally owned obligation kept) in `backend/pfm/obligations/application/duplicates.py` (FR-002)
- [X] T057 [US2] Auto-creation from document expiry dates via the vault in `backend/pfm/obligations/application/from_documents.py` (FR-002)
- [X] T058 [US2] `PendingChange` services (propose, confirm, reject) in `backend/pfm/obligations/application/pending_changes.py` (FR-004d)
- [X] T059 [US2] API for obligations, occurrences, bill, advance coverage, duplicates, connector in `backend/pfm/obligations/api/` with Idempotency-Key on creating POSTs Includes the watched-sender and consumer-reference fields (`data-model.md Obligation.watched_sender`, `data-model.md Obligation.consumer_ref_index`; the consumer number is write-only and stored via the bill blind index).
- [X] T060 [P] [US2] Obligation create/edit form and list in `frontend/src/app/obligations/` (plain-language fields, "varies" amount, reminder offsets)
- [X] T061 [P] [US2] Occurrence detail page: bill details, record amount, skip, waive, restore in `frontend/src/app/occurrences/[id]/page.tsx`
- [X] T062 [P] [US2] Advance payment dialog with offer fields and effective cost preview (preview only; API is authoritative) in `frontend/src/components/obligations/AdvanceDialog.tsx`
- [X] T063 [P] [US2] Duplicate merge dialog and pending-change confirmation list in `frontend/src/components/obligations/`
- [ ] T064 [US2] Playwright flows: add obligation, record bill, advance payment in `frontend/tests/e2e/obligations.spec.ts`

**Checkpoint**: US1 + US2 work; nothing is paid yet.

---

## Phase 5: User Story 3 — Paid only when a payment matches (P1)

**Goal**: matching with proposals, partial and over-payment, cash link, reversal.

**Independent test**: exact, partial and no payments produce paid, partly paid and overdue with linked transactions (quickstart 4–8).

### Tests first

- [X] T065 [P] [US3] Unit tests for matcher tolerance (exact for fixed; larger of 1% or ₹10 for variable), ±15-day window, ambiguity, reasons in `backend/tests/unit/obligations/test_matcher.py`
- [X] T066 [P] [US3] Property tests: no `paid` display status without an active match; matches never exceed line amount; voiding restores prior status in `backend/tests/property/obligations/test_matching_props.py`
- [X] T067 [P] [US3] Integration tests for the unique-allocation trigger, `EntriesPosted` and reversal handlers, owner-module occurrences skipped in `backend/tests/integration/obligations/test_matching.py`
- [X] T068 [P] [US3] Acceptance tests for US3 AS1–AS6 and edge cases (paid early, overpayment credit, locked period) in `backend/tests/acceptance/obligations/test_us3_matching.py`
- [X] T069 [P] [US3] Contract tests for match, proposal and credit endpoints in `backend/tests/contract/obligations/test_matching_contract.py`

### Implementation

- [X] T070 [P] [US3] Models and migration: MatchProposal and PaymentCredit in `backend/pfm/obligations/infrastructure/models.py` (`data-model.md MatchProposal.state`, `data-model.md MatchProposal.proposed_amount`, `data-model.md PaymentCredit.state`); ObligationMatch and MatchEvent already exist from T015
- [X] T071 [US3] Domain `matcher.py` in `backend/pfm/obligations/domain/matcher.py` (FR-005, FR-006) Uses `data-model.md ObligationTerms.amount_is_fixed` to pick exact vs 1%/₹10 tolerance.
- [X] T072 [US3] Matching service and Celery task on `EntriesPosted` and on amount received; auto-match only for fixed single-candidate when the household setting allows (OQ-2) in `backend/pfm/obligations/application/matching.py` Records `data-model.md ObligationMatch.how` (`auto` or `confirmed_proposal`).
- [X] T073 [US3] Reversal handler voiding matches and writing events in `backend/pfm/obligations/application/reversal.py` (FR-008)
- [X] T074 [US3] Manual match, cash link, un-match, proposal accept/reject, credit assign services in `backend/pfm/obligations/application/match_actions.py` Records `data-model.md ObligationMatch.how` (`manual`, `cash_link`).
- [X] T075 [US3] Status sync from owner modules through `ObligationFeed` (EMI, card bill) in `backend/pfm/obligations/application/feed.py` (FR-007)
- [X] T076 [US3] Household setting for auto-match vs proposals only (`data-model.md HouseholdObligationSettings.auto_match_mode`) with `GET/PATCH /settings/obligations` in `backend/pfm/obligations/application/settings.py` and `backend/pfm/obligations/api/settings.py`; contract test in T069
- [X] T077 [US3] API for matches, proposals and credits in `backend/pfm/obligations/api/matching.py`
- [ ] T078 [P] [US3] Proposal inbox, "choose payment" dialog and credit assignment UI in `frontend/src/app/occurrences/[id]/` and `frontend/src/components/obligations/MatchPanel.tsx`
- [ ] T079 [US3] Playwright flow: match, partial, ambiguous, reverse in `frontend/tests/e2e/matching.spec.ts`

**Checkpoint**: status is a fact.

---

## Phase 6: User Story 4 — Reminders before things are due (P1)

**Goal**: T-7, T-2, T-0, T+1 reminders, combined, quiet hours, cancel when paid; owner overdue alert. Delivered in-app only until US5.

**Independent test**: Clock to T-7/T-2/T-0/T+1; none after a match; combined messages (quickstart 11, 12, 20).

### Tests first

- [X] T080 [P] [US4] Unit tests for reminder rule resolution (obligation → kind → household) and offsets in `backend/tests/unit/obligations/test_reminder_rules.py`
- [X] T081 [P] [US4] Unit tests for quiet-hours shift and combining in `backend/tests/unit/notifications/test_quiet_and_combine.py`
- [X] T082 [P] [US4] Property tests: no scheduled alert exists for paid, waived, cancelled, skipped or covered occurrences in `backend/tests/property/obligations/test_reminder_props.py` (SC-004)
- [X] T083 [P] [US4] Integration tests with the Clock port for catch-up after downtime and send-time re-check in `backend/tests/integration/notifications/test_reminder_tick.py`
- [ ] T084 [P] [US4] Acceptance tests for US4 AS1–AS6 and FR-013a in `backend/tests/acceptance/obligations/test_us4_reminders.py`
- [X] T085 [P] [US4] Contract tests for reminder-rule and `/me/alerts` endpoints in `backend/tests/contract/notifications/test_alerts_contract.py` Also a `publish_alert` contract test covering alert types from other features (`budget`, `unusual_spending`, `import_result`).

### Implementation

- [X] T086 [P] [US4] Models and migration: ReminderRule in `backend/pfm/obligations/infrastructure/models.py` (`data-model.md ReminderRule.scope`, `ReminderRule.offsets_before`, `ReminderRule.overdue_offsets_after`)
- [X] T087 [P] [US4] Domain `reminder_rules.py` in `backend/pfm/obligations/domain/reminder_rules.py` (FR-012)
- [X] T088 [P] [US4] Domain `quiet_hours.py` and `combine.py` in `backend/pfm/notifications/domain/` (FR-014, FR-015) Quiet hours come from `data-model.md MemberPreferences.quiet_start` and `data-model.md MemberPreferences.quiet_end`.
- [X] T089 [US4] Reminder scheduling service: create alerts per occurrence from the effective rule, cancel with reason on pay/waive/skip/cover in `backend/pfm/obligations/application/reminders.py` (FR-013) Cancellation reason stored in `data-model.md Alert.cancel_reason`.
- [X] T090 [US4] Dispatch tick task: re-read live status, group per member per channel, apply quiet hours, enqueue delivery; metric `reminder_dispatch_lag_seconds` in `backend/pfm/notifications/application/dispatch.py` (research R8, SC-003)
- [X] T091 [US4] Overdue alert to the owner when another member is responsible, honouring `Obligation.notify_owner_when_overdue` in `backend/pfm/obligations/application/reminders.py` (FR-013a, `data-model.md Obligation.notify_owner_when_overdue`; OQ-7 for members without a login)
- [X] T092 [US4] Reminder-rule and in-app alert endpoints in `backend/pfm/obligations/api/reminder_rules.py` and `backend/pfm/notifications/api/alerts.py`
- [X] T093 [P] [US4] Alerts inbox page and timing settings UI in `frontend/src/app/alerts/page.tsx` and `frontend/src/components/obligations/ReminderRuleForm.tsx`
- [ ] T094 [US4] Playwright flow: reminders appear in-app at the right times in `frontend/tests/e2e/reminders.spec.ts`

**Checkpoint**: MVP complete (US1–US4).

---

## Phase 7: User Story 5 — Control and verify notification channels (P1)

**Goal**: email, web push, Telegram with verification, alert-type selection, amount opt-in, minimised content.

**Independent test**: Telegram verified, set to overdue only, an overdue message arrives with no numbers and no amount (quickstart 13–16).

### Tests first

- [X] T095 [P] [US5] Unit tests for the template allow-list: every template with worst-case data has no 9+ digit run, no PAN pattern, no amount unless opted in, always a deep link in `backend/tests/unit/notifications/test_templates.py` (SC-006)
- [X] T096 [P] [US5] Unit tests for verification: hashed single-use codes, 15-minute expiry, attempt limit, address change resets verification in `backend/tests/unit/notifications/test_verification.py`
- [X] T097 [P] [US5] Integration tests with fake providers: unverified never sends, per-alert-type filter, disable cancels queued, per-member isolation in `backend/tests/integration/notifications/test_channels.py`
- [ ] T098 [P] [US5] Acceptance tests for US5 AS1–AS6 in `backend/tests/acceptance/notifications/test_us5_channels.py`
- [X] T099 [P] [US5] Contract tests for `/me/*` settings, channel, verification and web-push endpoints in `backend/tests/contract/notifications/test_channels_contract.py`

### Implementation

- [X] T100 [P] [US5] Domain `templates.py`: versioned allow-listed message registry in `backend/pfm/notifications/domain/templates.py` (research R10, FR-019) Includes templates for every alert type in `data-model.md ChannelAlertType.alert_type`, including `budget`, `unusual_spending` and `import_result` published by other features.
- [X] T101 [P] [US5] Email adapter in `backend/pfm/notifications/infrastructure/channels/email.py`
- [X] T102 [P] [US5] Web push adapter with VAPID in `backend/pfm/notifications/infrastructure/channels/web_push.py`
- [X] T103 [P] [US5] Telegram adapter (Bot API over httpx, timeouts) in `backend/pfm/notifications/infrastructure/channels/telegram.py`
- [X] T104 [US5] Verification service for email link, Telegram code deep link, push test; codes hashed in `backend/pfm/notifications/application/verification.py` (`data-model.md VerificationChallenge.code_hash`, `VerificationChallenge.expires_at`; FR-017, FR-021) Attempt limit uses `data-model.md VerificationChallenge.attempts`.
- [X] T105 [US5] Channel settings service: enable/disable, address (encrypted via F02 field encryption, hint masked), amount opt-in, alert types, cancel queued on disable in `backend/pfm/notifications/application/channels.py` (`data-model.md NotificationChannel.address_enc`, `NotificationChannel.address_hint`, `ChannelAlertType.alert_type`; FR-018, FR-020)
- [X] T106 [US5] Refuse disabling in-app and enabling `coming_soon` channels with problem codes `in_app_cannot_be_disabled`, `channel_coming_soon` in `backend/pfm/notifications/application/channels.py`
- [X] T107 [US5] Settings API in `backend/pfm/notifications/api/settings.py` (responses never contain addresses or codes)
- [X] T108 [P] [US5] Notification settings page: channels, alert types, amount opt-in, quiet hours, "coming soon" rows, in `frontend/src/app/settings/notifications/page.tsx` using Switch, Card, Alert components
- [ ] T109 [US5] Playwright flow with axe: enable and verify a channel in `frontend/tests/e2e/notification-settings.spec.ts`

---

## Phase 8: User Story 6 — Reliable delivery, visible failures (P2)

**Independent test**: Telegram outage; email and in-app unaffected; retries logged; owner sees failing notice after 3 (quickstart 17).

### Tests first

- [X] T110 [P] [US6] Unit tests for the retry schedule (1, 5, 15, 45, 90, 180 minutes, cap 6 hours) and permanent vs transient errors in `backend/tests/unit/notifications/test_retry.py`
- [X] T111 [P] [US6] Integration test: simulated outage on one channel delays no other; retry cancelled when the obligation is paid; 3 failures raise the notice; cap fallback in `backend/tests/integration/notifications/test_delivery_reliability.py` (SC-005)
- [X] T112 [P] [US6] Contract tests for `/me/delivery-history` and `/notification-health` in `backend/tests/contract/notifications/test_delivery_contract.py`

### Implementation

- [X] T113 [P] [US6] Domain `retry.py` in `backend/pfm/notifications/domain/retry.py` (FR-022)
- [X] T114 [US6] Extend the Phase 2 delivery task (T023) with retry at increasing intervals, error class, and re-check of status and channel before each retry in `backend/pfm/notifications/application/delivery.py` (`data-model.md DeliveryAttempt.rendered_preview`, `DeliveryAttempt.error_class`, `DeliveryAttempt.next_retry_at`)
- [X] T115 [US6] Channel health counter, in-app failing notice with fix instructions in `backend/pfm/notifications/application/health.py` (FR-023) Counter is `data-model.md ChannelHealth.consecutive_failures`.
- [X] T116 [US6] Provider usage caps and fallback with owner notice in `backend/pfm/notifications/application/caps.py` (FR-024) Cap is `data-model.md ProviderUsage.cap`.
- [X] T117 [US6] Delivery history and owner health endpoints (no addresses) in `backend/pfm/notifications/api/delivery.py`
- [X] T118 [US6] 24-month retention purge task (OQ-9) in `backend/pfm/notifications/infrastructure/tasks.py`
- [X] T119 [P] [US6] Delivery history view and failing-channel banner in `frontend/src/app/alerts/history/page.tsx`

---

## Phase 9: User Story 7 — Auto-debit and low-balance warning (P2)

**Independent test**: ₹32,500.00 EMI on autopay, ₹28,000.00 balance, warning with shortfall ₹4,500.00 two days before (quickstart 18).

### Tests first

- [X] T120 [P] [US7] Unit tests for the low-balance rule: sum of autopays due before, stale-balance wording, unknown amounts use mandate maximum then estimate else excluded, sufficient balance silent in `backend/tests/unit/obligations/test_low_balance.py`
- [X] T121 [P] [US7] Integration and acceptance tests for US7 AS1–AS4 and SC-007 (every seeded insufficient case warned) in `backend/tests/acceptance/obligations/test_us7_autopay.py`
- [X] T122 [P] [US7] Contract tests for mandate and `/autopay-checks` endpoints in `backend/tests/contract/obligations/test_mandates_contract.py`

### Implementation

- [X] T123 [P] [US7] Model and migration: Mandate in `backend/pfm/obligations/infrastructure/models.py` (`data-model.md Mandate.type`, `Mandate.max_amount`, `Mandate.reference_enc`, `Mandate.state`) Also cites `data-model.md Mandate.frequency`.
- [X] T124 [P] [US7] Domain `low_balance.py` in `backend/pfm/obligations/domain/low_balance.py` (FR-026)
- [X] T125 [US7] Mandate services (create, change, end; information only) in `backend/pfm/obligations/application/mandates.py` (FR-025, FR-029)
- [X] T126 [US7] Daily autopay check task using `AccountBalances.balance_as_of`, one alert per occurrence and day, to the responsible member and owner (OQ-5, OQ-11) in `backend/pfm/obligations/application/autopay_check.py`
- [X] T127 [US7] Mandate and autopay-check API in `backend/pfm/obligations/api/mandates.py`
- [X] T128 [P] [US7] Mandate form and autopay warning panel in `frontend/src/components/obligations/MandateForm.tsx` and `frontend/src/app/occurrences/[id]/`

---

## Phase 10: User Story 8 — Subscriptions and renewals (P2)

**Independent test**: accept proposals, post a higher renewal and a post-cancellation charge; yearly total and both alerts appear (quickstart 19).

### Tests first

- [X] T129 [P] [US8] Unit tests for annualised cost per frequency and household total in `backend/tests/unit/obligations/test_subscription_cost.py`
- [X] T130 [P] [US8] Integration tests for price-change, charged-after-cancellation and missing-renewal (7 days) detection in `backend/tests/integration/obligations/test_subscription_alerts.py`
- [X] T131 [P] [US8] Acceptance tests for US8 AS1–AS6 and SC-008 in `backend/tests/acceptance/obligations/test_us8_subscriptions.py`
- [X] T132 [P] [US8] Contract tests for subscription endpoints in `backend/tests/contract/obligations/test_subscriptions_contract.py`

### Implementation

- [X] T133 [P] [US8] Models and migration: Subscription, SubscriptionPriceVersion, SubscriptionAlertState in `backend/pfm/obligations/infrastructure/models.py` (`data-model.md Subscription.status`, `Subscription.cancelled_on`, `Subscription.trial_ends_on`, `SubscriptionPriceVersion.price`, `SubscriptionAlertState.kind`, `SubscriptionAlertState.state`) Also cites `data-model.md Subscription.provider`, `data-model.md Subscription.plan`.
- [X] T134 [P] [US8] Domain `subscription_cost.py` (periods per year, ROUND_HALF_UP) in `backend/pfm/obligations/domain/subscription_cost.py`
- [X] T135 [US8] Subscription services: create with obligation atomically, accept proposal through `RecurringProposalFeed` port (stub until categorisation is built), price versions, pause, cancel, restart in `backend/pfm/obligations/application/subscriptions.py` (FR-027)
- [X] T136 [US8] Detection from matching: price change (OQ-6), charged after cancellation; daily missing-renewal check; renewal and trial reminders through the reminder rule engine (T-10 annual, T-3 trial) in `backend/pfm/obligations/application/subscription_checks.py` (FR-028)
- [X] T137 [US8] Subscription API including alert answers in `backend/pfm/obligations/api/subscriptions.py`
- [X] T138 [P] [US8] Subscriptions page with yearly total, alerts and answer actions in `frontend/src/app/subscriptions/page.tsx`
- [ ] T139 [US8] Playwright flow: accept proposal, handle alerts in `frontend/tests/e2e/subscriptions.spec.ts`

---

## Phase 11: Polish & cross-cutting

- [X] T140 [P] Message inspection test over every template and a sample of stored `DeliveryAttempt.rendered_preview` in `backend/tests/integration/notifications/test_message_inspection.py` (SC-006)
- [X] T141 [P] Complete isolation tests for every endpoint in `backend/tests/isolation/` (SC-009)
- [X] T142 [P] Performance test: Upcoming for 200 occurrences under 500 ms API time; matching under 5 s after commit; measure a small run first and set explicit timeouts in `backend/tests/performance/obligations/test_upcoming_perf.py`
- [X] T143 [P] Schemathesis run and OpenAPI diff against `contracts/openapi.yaml` in CI config `.github/workflows/`
- [X] T144 [P] Verify no log line or audit record contains consumer numbers, addresses, chat ids or mandate references in `backend/tests/integration/test_pii_logs.py`
- [ ] T145 [P] Accessibility and design-token checks on all new screens, copy review against `DESIGN_RULES.md`
- [ ] T146 Run the quickstart scenarios 1–22 end to end and record results in `specs/008-bills-obligations/quickstart.md` notes
- [X] T147 Confirm 100% line and branch coverage (backend `pytest-cov`, frontend Vitest thresholds) and import-linter pass on both new modules
- [X] T148 [P] Update `docs/roadmap.md` and `docs/architecture.md` with the two new modules
- [ ] T149 [P] Include obligations, occurrences, bills, subscriptions, mandates, channels, preferences and delivery history in the owner's data export and verifiable-delete flows through the F01 export interface in `backend/pfm/obligations/application/export.py` and `backend/pfm/notifications/application/export.py` (Principle X data control)
- [X] T150 [P] Match-rate test over a seeded set of fixed-amount obligations asserting at least 95% matched or proposed in `backend/tests/acceptance/obligations/test_match_rate.py` (SC-002)
- [X] T151 [P] Reminder lag test asserting 99% of scheduled reminders on healthy channels are dispatched within 15 minutes using the Clock port in `backend/tests/integration/notifications/test_dispatch_lag.py` (SC-003)
- [X] T152 [P] Schema test that fails if any path or operation in the OpenAPI schema can initiate a payment or money movement in `backend/tests/contract/test_no_payment_endpoints.py` (FR-029)
- [X] T153 [P] Bill reading exactness test over all reference fixtures (two or more billers): 100% exact amount and due date in `backend/tests/integration/obligations/test_reference_bills.py` (SC-008a)
- [X] T154 Owner-notified-once rule for an obligation whose responsible person has no login: create the one-off in-app notice to the owner and the overdue alert path in `backend/pfm/obligations/application/reminders.py`, with a unit test in `backend/tests/unit/obligations/test_unreachable_member.py` (OQ-7 decided)
- [X] T155 [P] Record the amendments other features must make, as notes in `docs/roadmap.md` (no edits to other feature directories): loans (007) and cards (006) implement `ObligationFeed`; categorisation (005) implements `RecurringProposalFeed` and publishes `budget` and `unusual_spending` alerts via `publish_alert`; ingestion (004) emits `BillRead` and publishes `import_result` alerts; the future connector feature adopts `PendingChange` (OQ-8, OQ-13)

---

## Dependencies and execution order

- Phase 1 → Phase 2 → stories. US1 and US2 can start together after Phase 2; US3 needs the US2 obligation and occurrence services (T052). Advance coverage (T055, T062) links to a match; the match model is built in Phase 2 (T015), so US2 does not wait for US3. US4 needs US2 and US3 (cancel on paid); US5 needs Phase 2 only and can run in parallel with US2–US4; US6 needs US5; US7 needs US2 and US3; US8 needs US2 and US3.
- Within a story: tests → models/domain → services → API → frontend → e2e.

```text
Phase 1 → Phase 2 ─┬─ US1
                   ├─ US2 → US3 → US4
                   │          ├─ US7
                   │          └─ US8
                   └─ US5 → US6
```

## Parallel examples

- After Phase 2: US1 (T029–T039), US2 (T040–T064) and US5 (T095–T109) in parallel.
- US5 adapters T101, T102, T103 in parallel; US2 domain T049, T050, T051 in parallel.

## Implementation strategy

- **MVP**: Phases 1–6 (US1–US4): see everything due, track obligations, paid only by match, in-app reminders.
- Increment 2: US5 (real channels) and US6 (reliability). Increment 3: US7 and US8. Then Polish.
- No open questions remain; OQ-1…OQ-14 are resolved (plan.md).

## Cross-feature note from F13 (EMI optimizer)

F13 (`specs/015-emi-optimizer`) uses this feature for reminder create/cancel (prepayment plans) and 30-day dues. Keep both in the public interface.
