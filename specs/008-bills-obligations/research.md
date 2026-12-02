# Research: Bills, Obligations, Reminders & Subscriptions (008)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-02

Foundations (Python 3.13, Django 5.2, DRF, PostgreSQL 17, Celery + Redis, tenancy, audit, money,
API conventions) are fixed by F01 R1–R17 and reused unchanged. This file records only the decisions
specific to F08. Questions raised during planning (OQ-n) were all answered by the owner on 2 Dec 2026 (accept
plan default); the decisions are in plan.md under **Decisions on open questions** and cross-referenced here.

---

## R1. Module placement: two new modules, `obligations` and `notifications`

- **Decision**: Add `pfm.obligations` (obligations, occurrences, bills, matching, advance coverage,
  mandates, subscriptions, low-balance check) and `pfm.notifications` (channels, preferences, alerts,
  delivery). `notifications` imports no business module; `obligations` and every later feature publish
  alerts to it through `pfm.notifications.application.publish`.
- **Rationale**: Notifications serve more than bills (budget alerts, unusual spending, import results,
  later F11/F15/F16 reminders; FR-018). Keeping it separate satisfies Principle VII and stops a
  bill-shaped dependency leaking into every producer. Subscriptions stay inside `obligations` because
  each subscription is an obligation (FR-027).
- **Alternatives**: one `bills` module (rejected: budget and import alerts would import "bills");
  notifications inside `identity` (rejected: delivery is operational code with provider adapters, not
  identity).

## R2. Obligation, versioned terms, materialised occurrences

- **Decision**: `Obligation` holds identity and source; its mutable terms (amount or "varies" with
  estimate, schedule, paying account, payment method, responsible member, reminder override) live in
  append-only, effective-dated `ObligationTerms` versions. Occurrences are **materialised rows** for a
  rolling 12-month horizon by a daily Celery task, plus on every terms change from the change date on.
  Past occurrences are never regenerated.
- **Rationale**: Status, matches, bills and advance coverage attach to one occurrence, so it needs an
  identity; "change future amounts without altering history" (FR-004) is exactly effective-dated
  versions. Matches F01's `ExpectedEntry` approach (F01 R11).
- **Schedule rules**: weekly, monthly, quarterly, half-yearly, yearly, every N months, one-off. Day
  clamps to the month's last day (edge case, 31st in a 30-day month); the anchor day is kept so
  February does not drift later months to the 28th. Pure domain function with Hypothesis tests.
- **Alternatives**: compute occurrences on read (rejected: nowhere to hang status, matches and bills);
  reuse F01 `RecurringItem` as the only schedule (see R3).

## R3. Relationship to F01 recurring items and to other features' obligations

- **Decision**: `Obligation.source` is one of `manual`, `ledger_recurring`, `loan_emi`, `card_bill`,
  `subscription_proposal`, `document_expiry`, `bill_email`. For `ledger_recurring` the obligation
  **references** the F01 `RecurringItem` (stored as `source_ref`) and mirrors its schedule through
  `ledger.application`; F08 never writes the ledger's schedule. For `loan_emi` and `card_bill` the
  owning feature **pushes** obligations and status changes through an `ObligationFeed` port that F08
  defines and those modules implement (OQ-1, OQ-3); F08 never matches them itself (FR-007).
- **Rationale**: One home per fact (Principle I): the EMI schedule belongs to loans, the card bill to
  cards. F08 shows them and reminds about them. A `owner_module` marker makes the "not matched twice"
  rule structural: matching code skips any occurrence with an owner module.
- **Duplicate warning (FR-002)**: pure domain scoring over payee similarity, amount within tolerance
  and a schedule that lands within ±3 days; produces a `DuplicateCandidate` the owner merges or
  dismisses. Merge keeps the externally-owned obligation and archives the manual one.
- **Alternatives**: F08 reads loan and card tables (rejected: boundary violation); F08 owns EMI
  obligations (rejected: duplicates the loan schedule).

## R4. Status model: state, matches and a computed display status

- **Decision**: Stored `state` on the occurrence is one of `expected`, `received`, `waived`,
  `cancelled`, `skipped`. "Paid", "partly paid", "overdue" and "paid in advance" are **computed** from
  active matches, advance coverage and today's date in the tenant time zone, not stored. Every state
  change and every match change writes an append-only `OccurrenceEvent`.
- **Rationale**: Paid must be a fact (Principle II): it exists only if an active `ObligationMatch` row
  points to a posted journal entry, so a bug cannot "mark paid". Overdue changes with the calendar and
  is never stored, so there is no job that can fail to run. A read model query returns display status in
  one pass.
- **Reversal (FR-008)**: a ledger reversal event voids the match (`MatchEvent` `voided`), and the
  computed status falls back by itself.
- **Alternatives**: a stored `paid` flag (rejected: drifts from facts); a status column updated by a
  nightly job (rejected: stale overdue, silent failure mode).

## R5. Payment matching

- **Decision**: A pure domain `ObligationMatcher` scores candidate (occurrence, ledger line) pairs on:
  paying account or payee (counterparty text from the entry), amount (exact for fixed; within the larger
  of 1% or ₹10 for variable, FR-005), and date (due −15 to due +15 days). It runs in a Celery task after
  commit for each `EntriesPosted` event (F02 R-pattern) and when an amount is received or an occurrence is
  created. Outcomes: one clear candidate becomes a **proposal** or an **automatic match** depending on the
  household setting (OQ-2); two or more candidates always become a proposal the owner resolves; none
  leaves the occurrence unmatched.
- **Partial and over-payment (FR-006)**: a match carries the matched `amount`; the sum of active
  matches against the occurrence amount gives partly paid with remainder, or paid with a `PaymentCredit`
  for the excess. Multiple matches per occurrence are allowed. An entry line can be matched only to the
  amount not yet allocated elsewhere (unique-allocation constraint, checked in a trigger).
- **Cash (US3 AS5)**: the owner links a recorded F01 cash entry by hand; the same match row is used.
- **Locked periods**: matching is not a posting and writes nothing to the ledger, so it works in locked
  periods (edge case).
- **Alternatives**: always auto-match (rejected, owner decision on OQ-2); fuzzy ML matching (rejected: needs to be
  explainable, Principle VI; proposals show their reasons).

## R6. Bills read from email and PDF

- **Decision**: F08 does not parse. It registers an `obligations` consumer with the ingestion reader
  framework (F03 FR-009a–g in the spec's numbering; OQ-1): a reader returns a typed `BillRead` (FR-004b
  fields). On a successful read, `obligations.application.receive_bill` creates the `Bill`, sets the
  occurrence to `received` with the amount and due date, and links the stored document through the vault
  link-target registry (`obligation_occurrence`). A failed or ambiguous read lands in the existing review
  queue, never as a guessed amount (Principle II).
- **Consumer and account numbers**: field-encrypted (F02 pattern), with a keyed blind index so a bill is
  routed to its obligation by consumer number without decrypting; displayed masked.
- **Occurrence selection**: by obligation (watched sender plus consumer number), then billing period,
  then due date; if two occurrences fit, the bill waits in review.
- **Alternatives**: F08-owned parsers (rejected: duplicates the F03 reader rules); AI-extracted amounts
  (rejected: readers must be deterministic, F03).

## R7. Advance coverage and offers

- **Decision**: `AdvanceCoverage` ties one matched payment to N consecutive occurrences of one obligation
  with an optional `OfferTerms` (paid periods, free periods, discount per period). Per-period allocation is
  computed in the domain with `Decimal` and `ROUND_HALF_UP` at 2 places, with the rounding remainder put
  on the last period so the sum equals the payment exactly. Covered occurrences show **paid in advance**,
  are excluded from reminder scheduling, and the free period is shown as ₹0.00 with the offer text.
  Effective monthly cost = payment ÷ covered periods (₹10,989.00 ÷ 12 = ₹915.75).
- **Rationale**: Reproduces both spec examples exactly; reminders resume because coverage ends after the
  last covered occurrence and the next occurrence has no coverage.
- **Removal**: coverage is undone by voiding the underlying match (R4); covered occurrences revert.
- **Alternatives**: one match per covered occurrence (rejected: one payment would be split into fake
  transactions); storing per-period allocations as ledger facts (rejected: they are not postings).

## R8. Reminder scheduling and send-time re-check

- **Decision**: A Celery beat task runs every 5 minutes. For each alert due in the next window it
  (1) re-reads the live status of every item (SC-004: 0 reminders for paid items), (2) groups items per
  member per channel into one combined message (FR-014, reminder-storm rule), (3) applies quiet hours,
  and (4) enqueues one delivery task per channel. Reminder rows are generated per occurrence from the
  effective rule (obligation override → obligation-type rule → household default T-7, T-2, T-0, T+1,
  FR-012) and are cancelled, not deleted, when the occurrence is paid, waived, cancelled, skipped or
  covered.
- **Time zone**: all "day" arithmetic uses the tenant time zone (default Asia/Kolkata, F01 R15);
  storage is UTC. A `Clock` port makes time travel testable.
- **SC-003 (15 minutes)**: a 5-minute tick plus queue time keeps well inside 15 minutes; the metric
  `reminder_dispatch_lag_seconds` is recorded and alarmed.
- **Quiet hours (FR-015)**: default 22:00–08:00 IST per member; in-app is exempt. A reminder inside quiet
  hours has `deliver_at` set to the end of the period and is merged with any others due then.
- **Alternatives**: one Celery ETA task per reminder (rejected: tasks lost on broker restart and cannot be
  cancelled reliably); polling only on the due day (rejected: misses T-7 after downtime — the tick
  catches up on missed windows).

## R9. Notification channels: ports and adapters

- **Decision**: A `ChannelProvider` port with `send(message) → ProviderResult`, one adapter per channel:
  `InAppChannel` (writes a `Notification` row, always available), `EmailChannel` (Django email backend;
  SMTP provider is deployment configuration), `WebPushChannel` (Web Push with VAPID keys,
  `pywebpush`), `TelegramChannel` (Telegram Bot API over `httpx`, a single platform bot per
  deployment). WhatsApp and SMS are enum values with `status = coming_soon` and no adapter; adding one
  later means registering an adapter, with no change to preferences, verification, content or delivery
  rules (FR-016).
- **Verification (FR-017, FR-021)**: email — a one-time link token mailed to the address; Telegram — a
  single-use code the member sends to the bot (deep link `t.me/<bot>?start=<code>`), which also yields
  the chat id; web push — browser permission plus a test push the browser acknowledges. Codes are random,
  stored hashed, expire in 15 minutes, and are single use. Changing an address or number resets the
  channel to `unverified` and stops sending.
- **Secrets**: bot token, VAPID private key and SMTP credentials live in the environment/secret store.
  Telegram chat ids, email addresses and push endpoints are field-encrypted at rest (Principle X: phone
  numbers and identifiers).
- **Alternatives**: Twilio/WhatsApp now (rejected by clarification 2026-11-28); a notification SaaS
  (rejected: sends household data to a third party without per-integration authorisation).

## R10. Content minimisation

- **Decision**: Messages are built only from a registry of `MessageTemplate` objects whose placeholders
  are an allow-list: `count`, `due_date`, `status_label`, `payee_label` and `amount` (both only when the channel
  has `include_amounts`), `deep_link`. There is no placeholder for account, card or PAN data, so a
  template cannot include them. Third-party channels (email, Telegram, WhatsApp, SMS) get the
  minimised renderer; in-app and web push to the member's own browser also use it (web push passes
  through the browser vendor's push service). A test iterates every template with worst-case data and
  asserts no 9+ digit run, no PAN pattern and no amount unless opted in (SC-006); another test samples
  stored `DeliveryAttempt.rendered_preview` values.
- **Payee names**: see OQ-3. Owner decision (OQ-3, 2 Dec 2026): accept the default: `payee_label` is allowed in a message only when the channel has `include_amounts` on, so by default a third-party message says how many bills are due and when, with a link into the app.
- **Alternatives**: free-text templates with redaction after the fact (rejected: negative check instead of
  structural guarantee).

## R11. Delivery reliability

- **Decision**: One `Alert` fans out to one `DeliveryAttempt` chain per enabled, verified, alert-type-
  subscribed channel; each chain is its own Celery task so a failing provider cannot delay another
  (FR-022, SC-005). Retry schedule on transient failure: 1, 5, 15, 45, 90, 180 minutes after the first
  attempt (cumulative 336 minutes = 5 h 36 min, within the 6-hour cap); permanent errors (bot blocked, invalid
  address) fail at once. Each attempt writes a row; `status` ∈ `queued`, `sent`, `delivered` (where the
  provider reports it), `failed`, `skipped_preference`, `skipped_unverified`, `cancelled`, `deferred_cap`.
  Before every retry the chain re-checks that the items are still unpaid and that the channel is still
  enabled (FR-013, FR-020, US6 AS4).
- **Channel health (FR-023)**: `ChannelHealth.consecutive_failures` per member and channel; at 3 it raises
  an in-app notice with fix instructions, and resets on a success.
- **Provider caps (FR-024)**: a `ProviderUsage` counter with a configurable monthly cap per channel;
  at the cap the attempt becomes `deferred_cap`, a fallback attempt is made on the remaining enabled
  channels, and the owner gets an in-app notice. Only relevant once WhatsApp/SMS exist; implemented now
  for email and Telegram rate limits (Telegram ≈ 30 messages a second globally).
- **Logs (FR-031)**: attempts store a minimised `rendered_preview` and the provider's error class, never
  a raw provider payload, address or full account data.

## R12. Low-balance warning for auto-debits

- **Decision**: A daily task finds every occurrence whose terms say `auto_debit` (NACH, UPI autopay,
  card standing instruction) and whose due date is today + 2 (tenant calendar). For each paying account it
  sums amounts of all autopay occurrences due from that account on or before that due date, reads the
  account's ledger balance through `accounts.application.balances.balance_as_of` (F02), and raises a
  `low_balance` alert when balance < total. The alert states balance, its as-of date, amount due and
  shortfall. If the account's newest posted line or reconciled statement is more than 7 days old the alert
  says the balance may be out of date. A warning is raised when the balance is insufficient (the stale note
  is added if it is old) **or** when the balance is stale, so a stale balance never makes the check silent
  (US7 AS3). A fresh, sufficient balance raises nothing (US7 AS4).
- **Unknown amounts**: autopay occurrences with an unknown amount use the mandate maximum if set, else the
  estimate, else are listed as "amount not known" and excluded from the sum (never counted as zero).
- **Dedupe**: one alert per (occurrence, day); suppressed if the occurrence is already matched.
- **Resolved**: the latest ledger balance counts (spec FR-026). **Decided (OQ-5)**: the responsible member and the owner are told.

## R13. Subscriptions

- **Decision**: A `Subscription` is a 1:1 extension of an `Obligation` (kind `subscription`) holding
  provider, plan, status (`trial`, `active`, `paused`, `cancelled`), trial end, cancel date and
  append-only `SubscriptionPriceVersion` rows. Annualised cost = price × periods per year (weekly 52,
  monthly 12, quarterly 4, half-yearly 2, yearly 1, every-N-months 12÷N), computed in the domain.
  Proposals arrive from F05's recurring-payment detector through a `RecurringProposalFeed` port; accept
  creates obligation + subscription together (one atomic operation).
- **Alerts** raised from the matching step and a daily check: price change (matched charge ≠ recorded
  price → alert, price version appended after owner confirmation of the new price or automatically? see
  OQ-6); charge after cancellation (a posted debit from the same payee dated after `cancelled_on`);
  missing renewal (no matching charge 7 days after the expected date → question to the owner:
  cancelled or moved?); trial conversion at T-3 and annual renewal at T-10 (adjustable) via the reminder
  rule engine of R8, not a second scheduler.
- **Alternatives**: separate subscription tables with their own schedule (rejected: second source of due
  dates, Principle I).

## R14. Auto-debit mandates

- **Decision**: `Mandate` records type (`nach`, `upi_autopay`, `card_si`), payee, paying account,
  maximum amount and frequency, linked to an obligation. A mandate is information only (FR-029: no payment
  initiation, no bank connection). Maximum amount below an occurrence's known amount raises an advisory in
  the Upcoming list ("above the mandate limit").
- **Alternatives**: bank mandate APIs (rejected: out of scope, no money movement, Principle VI).

## R15. Visibility and responsibility

- **Decision**: Owner sees every obligation; a member sees obligations where they are the responsible
  member or the paying account is one they hold or are responsible for, using F01's `AccountVisibility`
  port (FR-031, F01 FR-040a). The check is one application-layer function used by every query and
  endpoint; hidden obligations are absent (404), never redacted. Delivery logs and preferences are
  visible only to the member who owns them, plus the owner's read-only health view of failures (no
  addresses).
- **Responsible person without a login**: reminders reach only members with a membership; a person
  without one has in-app nowhere to land (OQ-7).
- **Overdue alert to owner (FR-013a)**: when an occurrence responsible to another member passes T+1 unpaid
  and `notify_owner_when_overdue` is true (default), an `overdue` alert is also addressed to the owner.

## R16. Audit vocabulary

- **Decision**: Using F01's audit service, new action names: `obligation.create/update/end/skip/waive/
  cancel/merge`, `occurrence.receive_bill/set_amount`, `match.create/propose/accept/reject/void`,
  `coverage.create/void`, `mandate.create/update/delete`, `subscription.create/update/cancel/pause`,
  `channel.enable/disable/verify/unverify/delete`, `preference.update`, `reminder_rule.update`,
  `connector.proposal` (assistant-proposed change, with `confirm`/`reject`). Audit before/after values
  mask consumer numbers, addresses and chat ids. Delivery attempts are operational logs, not audit.

## R17. Connector (assistant) changes (FR-004d)

- **Decision**: The connector creates a `PendingChange` (a typed, validated payload for create/update
  obligation or advance coverage) that does nothing until the owner confirms it in the app; confirmation
  executes the same application service as the UI, so there is one code path. Every pending change,
  confirmation and rejection is audited with the connector identity.
- **Open point**: the connector's own spec is not yet written (F22 in the spec's numbering); only the
  `PendingChange` contract is defined here (OQ-8).

## R18. Retention of delivery history

- **Decision**: Keep delivery attempts and alerts 24 months, then purge in a nightly task; keep channel
  and preference audit forever with the audit chain. (Owner decision OQ-9.)

## R19. Front-end

- **Decision**: Routes: `/upcoming` (list with 7/30/90-day horizon, totals, filters), `/upcoming/calendar`,
  `/obligations`, `/obligations/new`, `/obligations/[id]` (terms history, occurrences, bills, coverage),
  `/occurrences/[id]` (bill details, match proposals, record amount, record payment), `/subscriptions`,
  `/settings/notifications` (channels, alert types per channel, quiet hours, reminder timing, amount
  opt-in), `/alerts` (inbox plus delivery history).
- **Components**: existing Truestead inventory only (Table, Badge, Card, Dialog, Drawer, Switch, Tabs,
  Alert, Empty State, Toast, Money, FactStatusBadge, Freshness line). Calendar month grid is a
  composition of Card and Badge, not a new component; if the design-system owner requires a Calendar
  primitive it is proposed in `specs/022-design-system`, not invented here (OQ-10).
- **Copy**: unknown amounts render "Amount not known yet" (never ₹0.00); overdue count in words
  ("3 days overdue"); status badges pair colour with text and icon (Principle XII).

## R20. Test strategy

- **Unit (test-first)**: schedule generation, matching tolerance and ambiguity, advance allocation and
  offers, annualised cost, reminder rule resolution, quiet-hours shift, low-balance sum, message
  template allow-list, retry schedule.
- **Property (Hypothesis)**: a payment never produces `paid` without an active match; sum of coverage
  allocations equals the payment; schedule dates are monotonic and clamp correctly; reversing a match
  restores the previous display status; no reminder rows exist for covered or paid occurrences.
- **Integration (real PostgreSQL)**: unique-allocation trigger, RLS on every new table, append-only
  triggers, outage simulation with fake providers (SC-005), time travel through `Clock`.
- **Contract (schemathesis)** against `contracts/openapi.yaml`; **isolation** across tenants and members
  for every endpoint (SC-009); **message inspection** (SC-006); **Playwright** with axe for the upcoming,
  occurrence and notification-settings flows.
- **Fixtures**: anonymised bill emails/PDFs under `tests/fixtures/anonymised/bills/` only; no real
  consumer numbers.

## R21. New dependencies (all justified)

| Dependency | Why | Alternative rejected |
|---|---|---|
| `pywebpush` | Web Push with VAPID | hand-rolled RFC 8291 encryption |
| `httpx` | Telegram Bot API with timeouts and retries control | `requests` (no async/timeouts by default) |

The month-clamping schedule logic is hand-written in the domain (no `dateutil` in production code).
Everything else (Celery beat, email, cryptography) is already in the stack.
