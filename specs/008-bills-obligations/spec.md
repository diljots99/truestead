# Feature Specification: Bills, Obligations, Reminders & Subscriptions

**Feature Branch**: `008-bills-obligations` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F10", drawn from `docs/requirements/feature-catalogue.md` (F10,
including notification channels R-063), `docs/requirements/requirements-register.md` and
`.specify/memory/constitution.md`.

**Traces to**: R-014 (Subscription Manager: "Track recurring subscriptions and renewals"), R-015
(Bill Reminders: "Remind users about EMIs, credit cards, utilities and insurance"), R-026 (recurring
payments), R-031 (upcoming EMIs and card bills), R-062 ("track property tax, bills (utilities,
maintenance, society bills), and other obligations everything"), R-063 (all notification channels,
each enabled or disabled by the user). Constitution Principles I and V (primary), II, VI, X, XI;
Scope of Records "Obligations (everything)".

**Depends on**: F01 Ledger core (recurring items, expected entries), F02 Accounts (payment matching),
F09 Document vault (bill documents, expiry dates), F04 Categorisation (recurring-payment detection),
F19 Credit cards (card bills), F05 Loans (EMIs). **Feeds**: F11 forecast; reminders for F15, F16 and
F22 when those are built.

**Feature-number mapping used by the plan** (from the spec directory names): F01 = 001 ledger,
F02 = 002 accounts, F09 vault = 003, F03 mailbox and readers = 004 ingestion, F04 categorisation = 005,
F19 cards = 006, F05 loans = 007.

## Overview

Every bill or commitment the household has — EMIs, card dues, utilities, society and maintenance
bills, property tax, insurance premiums, school and other fees, AMC renewals, subscriptions — becomes
an obligation with a due date and a status. An obligation counts as paid only when it is matched to
a real transaction. The owner sees everything due in one place, is reminded before each due date on
the channels they choose (in-app always; email, web push, Telegram, WhatsApp and SMS when enabled and
verified), and is warned when an auto-debit is likely to bounce. Subscriptions are found from
recurring payments and tracked through renewals, price changes and cancellations.

## Clarifications

### Session 2026-11-28

- Q: Should bill amounts and due dates be read automatically from bill emails and PDFs? → A: Yes:
  bill emails from watched senders are read by deterministic readers (built in, or built by the owner's
  assistant through the connector), and a bill read this way becomes "received" automatically. Bills
  that arrive by post, and arrangements such as paying several periods at once or prepayment offers
  ("pay 11 months, get 1 free"), are set up manually, optionally with the assistant's help through the
  connector. The platform must be able to record every detail a bill carries.
- Q: Should WhatsApp and SMS reminders be part of the first version? → A: No: ship the free channels
  first (in-app, email, web push, Telegram); add WhatsApp and SMS once a provider and monthly budget are
  chosen, shown as "coming soon" until then.
- Q: When a bill another member is responsible for goes overdue, should the owner be told? → A: Yes:
  the owner is also alerted once it is overdue, with an option to turn this off per bill.

## Scope boundaries

- **In scope**: obligations (recurring and one-off) from all sources; status lifecycle and matching to
  payments; the due-items view and calendar; reminders and their timing; notification channels,
  preferences, verification, content minimisation and delivery reliability; subscriptions; autopay
  and mandate tracking with low-balance warnings; reading bills from emails and PDFs with deterministic
  readers; manual setup of postal bills and multi-period or offer payments (clarified 2026-11-28).
- **Out of scope (other features)**: paying bills (never — no payment initiation); cash-flow
  forecasting (F11); insurance
  policy details (F16); asset warranties (F15); property management (F22). This feature provides the
  obligation and reminder service those features use.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See everything that is due, in one place (Priority: P1)

The owner opens "Upcoming" and sees every obligation due in the next 30 days across all sources —
home-loan EMI, three card bills, electricity, society maintenance, broadband, a term-insurance premium,
Netflix — each with amount (or "amount not yet known"), due date, paying account, autopay or not, and
status. Overdue items are at the top.

**Why this priority**: The owner's core question "what do I need to pay, and when?" — and the base
for reminders and forecasts.

**Independent Test**: With obligations from F05 (EMI), F19 (card bills), F01 recurring items and two
manually added bills, confirm the upcoming list shows all of them with correct amounts, dates and
statuses, totals for the period, and overdue items first.

**Acceptance Scenarios**:

1. **Given** an EMI from F05, two card bills from F19 and a recurring electricity bill, **When** the
   owner opens Upcoming, **Then** all four appear with their source, amount, due date and status, and
   the 30-day total is shown.
2. **Given** an electricity bill whose amount varies and has not been received, **When** listed,
   **Then** it shows "amount not yet known" with the recent range, and the total states that it
   excludes unknown amounts.
3. **Given** an obligation past its due date with no matched payment, **When** listed, **Then** it is
   shown as overdue at the top with days overdue.
4. **Given** the calendar view, **When** opened, **Then** each day shows the obligations due that day,
   and each opens its detail.
5. **Given** obligations for property-related bills, **When** the owner filters by a property (or by
   account, category or household member responsible), **Then** only those obligations are shown.

---

### User Story 2 - Track any bill or commitment as an obligation (Priority: P1)

The owner adds obligations that no other feature creates: monthly society maintenance of ₹4,500,
half-yearly property tax, quarterly school fees, an annual AMC, a one-off advance tax instalment.
Each has a payee, amount (or "varies"), frequency or single due date, paying account, category,
optional linked record (property, policy, asset, person) and who is responsible.

**Why this priority**: R-062 requires tracking "everything"; obligations outside loans and cards are
otherwise invisible.

**Independent Test**: Add a recurring and a one-off obligation, confirm their occurrences appear with
the right due dates, receive an actual bill amount for one occurrence, and confirm the amount updates
for that occurrence only.

**Acceptance Scenarios**:

1. **Given** the owner adds society maintenance of ₹4,500.00 monthly due on the 10th, **When** saved,
   **Then** occurrences appear for each coming month as expected obligations.
2. **Given** a property-tax obligation that is half-yearly with amount varying, **When** the bill
   arrives, **Then** the owner records the received amount (optionally attaching the bill to the
   vault) and that occurrence becomes "received" with the known amount.
3. **Given** a one-off obligation (an advance-tax instalment due 15-Dec), **When** added, **Then** it
   appears once and disappears from upcoming once paid.
4. **Given** an obligation responsible to another household member, **When** listed, **Then** it shows
   that member and appears in their reminders, not the owner's, unless the owner also opts in; **When**
   it becomes overdue, **Then** the owner is also alerted on the owner's channels (this can be turned off
   per obligation).
5. **Given** an obligation series, **When** the owner skips one occurrence, changes future amounts or
   ends it, **Then** only the affected occurrences change and past history is kept.
6. **Given** an electricity bill email from a watched sender, **When** collected, **Then** the bill is
   stored in the vault, read by its reader (bill number, consumer number, billing period, units used,
   previous balance, current charges, taxes, rebates, amount due, due date and amount after due date),
   and the occurrence becomes "received" with that amount, with no typing.
7. **Given** society maintenance of ₹4,500.00 a month and a single payment of ₹27,000.00 covering six
   months, **When** the owner records it as a multi-period payment, **Then** the next six occurrences show
   "paid in advance" linked to that payment, no reminders are sent for them, and the next reminder is for
   the seventh month.
8. **Given** an offer "pay 11 months, get 1 month free" on broadband at ₹999.00 a month, **When** the owner
   records a ₹10,989.00 payment with the offer, **Then** twelve occurrences are covered, the free month is
   shown as ₹0.00 with the offer noted, and the effective monthly cost (₹915.75) is shown.
9. **Given** a bill that arrives by post, **When** the owner sets it up manually (optionally photographing
   the bill into the vault, or asking their assistant through the connector to set it up), **Then** it is
   tracked exactly like a read bill.

---

### User Story 3 - An obligation is paid only when a real payment matches it (Priority: P1)

When a payment appears in the ledger (imported or entered) that matches an obligation — same payee or
account, amount within tolerance, within the due window — the system proposes or makes the match and
the obligation becomes paid. A payment of less than the amount makes it partly paid. Without a match,
an obligation is never shown as paid.

**Why this priority**: Constitution rule ("an obligation counts as paid only when it is matched to a
transaction") — status must be a fact.

**Independent Test**: Post payments that exactly match, partly match and do not match three
obligations; confirm statuses paid, partly paid and overdue, and that the matched transactions are
linked.

**Acceptance Scenarios**:

1. **Given** a broadband obligation of ₹999.00 due 12-Nov and a ₹999.00 debit to the same payee on
   11-Nov, **When** the payment posts, **Then** the obligation is matched and shown as paid, with the
   transaction linked.
2. **Given** a ₹4,500.00 maintenance obligation and a ₹2,000.00 payment, **When** matched, **Then** the
   status is partly paid with ₹2,500.00 remaining.
3. **Given** a payment that could match two obligations (two ₹999.00 bills), **When** posted, **Then**
   the owner chooses; nothing is matched automatically when ambiguous.
4. **Given** card bills (F19) and EMIs (F05), **When** their payments are matched in those features,
   **Then** their obligation status follows and is not matched twice.
5. **Given** the owner pays a bill in cash, **When** they record the cash payment (F01) and link it,
   **Then** the obligation becomes paid.
6. **Given** a matched payment is later reversed (F01 correction), **When** reversed, **Then** the
   obligation returns to its previous status.

---

### User Story 4 - Be reminded before things are due, on the channels I choose (Priority: P1)

Seven days before, two days before and on the due day, the owner is reminded of each unpaid
obligation — in the app always, and on the channels they have enabled (email, web push, Telegram,
WhatsApp, SMS). Overdue items are reminded the day after. Reminders stop once the obligation is paid.

**Why this priority**: R-015 is explicitly about reminding; Phase A's EMI bounce is the kind of
failure reminders prevent.

**Independent Test**: With in-app and email enabled, create an obligation due in 8 days; advance time
and confirm reminders at T-7, T-2 and T-0 in both channels, none after a matched payment on T-1, and
an overdue reminder at T+1 for an unpaid one.

**Acceptance Scenarios**:

1. **Given** an unpaid obligation due 15-Dec and in-app plus email enabled, **When** 08-Dec, 13-Dec and
   15-Dec arrive, **Then** a reminder is delivered on each enabled channel on each of those days.
2. **Given** the obligation is matched as paid on 14-Dec, **When** 15-Dec arrives, **Then** no due-day
   reminder is sent.
3. **Given** an obligation still unpaid on 16-Dec, **When** the day starts, **Then** an overdue reminder
   is sent.
4. **Given** several obligations due the same day, **When** reminders are sent, **Then** each channel
   receives one combined message listing them, not one message per item.
5. **Given** the owner changes reminder timing for an obligation type (for example T-10, T-3, T-0 for
   insurance premiums), **When** saved, **Then** future reminders for that type follow it.
6. **Given** quiet hours (22:00–08:00 by default), **When** a reminder falls inside them, **Then** it is
   delivered at the end of the quiet period, except in-app which appears immediately.

---

### User Story 5 - Control and verify notification channels (Priority: P1)

The owner opens notification settings: in-app is always on; email, web push, Telegram, WhatsApp and
SMS are off until the owner enables and verifies each. For each channel they choose which alert types
it carries (bill reminders, overdue, low balance, budget alerts, unusual spending, import results).
Messages on third-party channels carry minimal content by default and link back into the app.

**Why this priority**: Constitution Principle X sets binding notification rules (R-063); reminders
cannot go beyond the app without them.

**Independent Test**: Enable Telegram, complete verification, set it to carry only overdue reminders,
and confirm an overdue reminder arrives there with no account number, no amount (until amounts are
opted in) and a link to the app, while due reminders do not.

**Acceptance Scenarios**:

1. **Given** a new household member, **When** they open notification settings, **Then** in-app is on
   and cannot be disabled, and every other channel is off.
2. **Given** the owner enables Telegram, **When** they start connecting it, **Then** the channel stays
   inactive until verification succeeds; no messages are sent before that. (WhatsApp and SMS show as
   "coming soon" in the first version and follow the same rule when added.)
3. **Given** a channel enabled for some alert types only, **When** an alert of another type is raised,
   **Then** it is not sent on that channel.
4. **Given** a reminder sent by Telegram, WhatsApp, SMS or email, **When** delivered, **Then** it
   contains no full account or card number and no PAN, includes amounts only if the owner opted in
   for that channel, and links to the obligation in the app.
5. **Given** the owner disables a channel, **When** saved, **Then** no further messages are sent on it,
   including any queued ones.
6. **Given** each household member, **When** they set preferences, **Then** their settings apply to
   their own reminders only.

---

### User Story 6 - Reminders are reliable and failures are visible (Priority: P2)

If a channel fails (provider down, number unreachable), the message is retried, the failure is
logged and visible, and other channels still deliver. Repeated failure on a channel is reported to
the owner in the app.

**Why this priority**: "No silent failures" (Principle V) and delivery reliability (Principle X);
reminders that silently fail are worse than none.

**Independent Test**: Simulate a Telegram outage; confirm email and in-app still deliver, Telegram is
retried and logged, and after the retry limit the owner sees "Telegram reminders failing" in the app.

**Acceptance Scenarios**:

1. **Given** Telegram fails for a reminder, **When** delivery is attempted, **Then** it is retried at
   increasing intervals for up to 6 hours, and email and in-app deliver without waiting.
2. **Given** a channel failing for 3 consecutive reminders, **When** this happens, **Then** an in-app
   notice tells the owner the channel is failing and how to fix it.
3. **Given** any reminder, **When** the owner views its history, **Then** they see each channel's
   delivery status (sent, delivered where known, failed, skipped by preference).
4. **Given** a reminder retried after its obligation was paid, **When** the retry is due, **Then** it is
   cancelled.

---

### User Story 7 - Warn me before an auto-debit bounces (Priority: P2)

For obligations paid by auto-debit (NACH mandate, UPI autopay, card standing instruction), the owner
records the mandate and the paying account. Two days before the due date, if the paying account's
current balance is below the amount due (plus other auto-debits due before it), the owner is warned.

**Why this priority**: Phase A found an EMI bounce on 03-Oct-2026; bounce charges and credit damage
are avoidable with a simple fact-based warning.

**Independent Test**: Set an EMI of ₹32,500 on autopay from an account holding ₹28,000 two days before
due; confirm a low-balance warning stating balance, amount due and shortfall, sent on the owner's
channels for that alert type.

**Acceptance Scenarios**:

1. **Given** an autopay EMI of ₹32,500.00 due 05-Dec from HDFC savings with a balance of ₹28,000.00
   on 03-Dec, **When** the check runs, **Then** a warning states the balance (and the date it is as
   of), amount due and ₹4,500.00 shortfall.
2. **Given** two auto-debits due before the next statement import from the same account, **When**
   checked, **Then** their combined amount is compared to the balance.
3. **Given** the account's balance is stale (no statement or entry for more than 7 days), **When**
   checked, **Then** the warning says the balance may be out of date rather than staying silent.
4. **Given** sufficient balance, **When** checked, **Then** no warning is sent.

---

### User Story 8 - Manage subscriptions and renewals (Priority: P2)

The owner sees all subscriptions — YouTube Premium, Google Play, Apple iCloud, Jio, Netflix and others
found from recurring payments — with price, billing frequency, next renewal, payment method and total
yearly cost. They are told about upcoming renewals (especially annual ones and free trials ending),
price changes, and charges that continue after they marked a subscription cancelled.

**Why this priority**: R-014; subscriptions leak money quietly, but they are a subset of obligations.

**Independent Test**: From six months of history, accept detected subscriptions from F04 proposals,
then post a renewal at a higher price and a charge after cancellation; confirm the yearly total,
a price-change alert and a "charged after cancellation" alert.

**Acceptance Scenarios**:

1. **Given** F04 recurring-payment proposals for YouTube, Google Play, Apple and Jio, **When** the owner
   accepts them as subscriptions, **Then** each appears with price, frequency, next renewal date,
   payment method (card or UPI autopay) and annualised cost, and the total yearly cost is shown.
2. **Given** an annual subscription renewing on 10-Jan, **When** 10 days before arrives, **Then** a
   renewal reminder is sent per the owner's preferences.
3. **Given** a free trial with an end date, **When** recorded, **Then** a reminder is sent 3 days before
   the trial converts to paid.
4. **Given** a renewal charged at ₹179.00 instead of ₹129.00, **When** matched, **Then** a price-change
   alert shows old and new prices and the subscription's price updates.
5. **Given** a subscription the owner marked cancelled on 01-Nov, **When** a charge from that payee
   appears after that date, **Then** a "charged after cancellation" alert is raised.
6. **Given** a subscription renewal is missing (no charge within 7 days of the expected date), **When**
   detected, **Then** the owner is asked whether it was cancelled or moved to another payment method.

---

### Edge Cases

- **Due date on a non-existent day** (the 31st in a 30-day month): the last day of the month is used.
- **Obligation with unknown amount** reaching its due date: reminders say "amount not known yet" and
  the obligation can still be matched to whatever is paid.
- **Payment made long before due** (paid a quarterly bill a month early): matched if within the
  obligation's current period; the obligation shows paid early.
- **Overpayment**: the obligation is paid; the excess is shown as a credit with the payee for the owner
  to assign.
- **Obligation cancelled or waived** (late fee waived): marked waived with a reason, removed from
  reminders, kept in history.
- **Duplicate obligation sources** (an EMI also entered manually): the system warns of a probable
  duplicate and the owner merges them.
- **Time zone and timing**: reminders are scheduled in Indian Standard Time.
- **A household member without a verified channel**: only in-app reminders reach them.
- **Channel verification expires or a number changes**: the channel returns to unverified and stops
  sending until re-verified; the owner is told in the app.
- **Provider limits or cost caps** on WhatsApp/SMS: when reached, messages fall back to the remaining
  enabled channels and the owner is told.
- **Obligations in a locked period**: status can still change when a payment is matched (matching is
  not a posting).
- **Reminder storms**: never more than one combined message per channel per member per scheduled
  reminder time.

## Requirements *(mandatory)*

### Functional Requirements

**Obligations**

- **FR-001**: System MUST represent every bill or commitment as an obligation with: payee, amount or
  "varies" (with optional estimate), due date or schedule (one-off, weekly, monthly, quarterly,
  half-yearly, yearly, every N months), paying account, payment method (manual, auto-debit mandate,
  UPI autopay, card standing instruction), category, responsible household member, optional linked
  record (account, loan, card, policy, asset, property, person, document) and source.
- **FR-002**: System MUST create obligations automatically from F05 EMIs, F19 card bills, F01 recurring
  items, accepted F04 recurring-payment proposals and F09 document expiry/renewal dates, and let the
  owner add obligations manually; it MUST warn of probable duplicates across sources.
- **FR-003**: Each obligation occurrence MUST have a status: expected, received (amount known), paid,
  partly paid, overdue, waived/cancelled; expected occurrences MUST NOT count as facts.
- **FR-004**: The owner MUST be able to record a received bill amount for an occurrence (optionally
  attaching the bill to the vault), skip an occurrence, change future occurrences, or end a series,
  without altering history.
- **FR-004a**: System MUST read bill emails and attached bill PDFs from watched senders (F03 mailbox
  collection) with deterministic readers following F03's reader rules (F03 FR-009a–g): built-in
  readers or readers built by the owner's assistant through the connector. A bill read successfully MUST
  make its occurrence "received" automatically, stored in the vault and linked; a bill that cannot be read
  MUST wait in review, and the owner can always type the amount.
- **FR-004b**: A bill MUST be able to hold every detail it carries: bill or invoice number, consumer or
  account number (stored protected, shown masked), billing period, consumption (units and readings where
  given), previous balance and arrears, current charges by component, taxes, rebates and discounts, late
  fees, amount due, due date, and amount payable after the due date.
- **FR-004c**: The owner MUST be able to record one payment covering several occurrences (for example six
  months of society maintenance), including prepayment offers with free or discounted periods; covered
  occurrences MUST show "paid in advance" linked to the payment, receive no reminders, and show the
  effective cost per period; reminders resume after the covered periods.
- **FR-004d**: Obligations that cannot be read automatically (postal bills, irregular arrangements) MUST be
  set up manually; the owner's assistant MAY create or update obligations through the connector, taking
  effect only after the owner confirms, with every connector action audited.

**Matching and status**

- **FR-005**: An obligation MUST be marked paid only when matched to a posted transaction; matches MUST
  be proposed when payee or paying account, amount (within 1% or ₹10, whichever is larger, for
  variable bills; exact for fixed) and date (from 15 days before to 15 days after due) fit, and
  ambiguous matches MUST be left to the owner.
- **FR-006**: Payments less than the amount MUST make the occurrence partly paid with the remainder
  shown; overpayments MUST be shown as a credit to assign.
- **FR-007**: Obligations owned by other features (card bills, EMIs) MUST take their status from those
  features' matching and MUST NOT be matched twice.
- **FR-008**: Reversing a matched payment MUST return the obligation to its previous status.
- **FR-009**: Unpaid occurrences past their due date MUST show as overdue with days overdue.

**Views**

- **FR-010**: System MUST show upcoming obligations for a chosen horizon (default 30 days) with amount
  or "not yet known", due date, paying account, payment method and status, overdue items first, and
  the total of known amounts with a note of unknown ones.
- **FR-011**: System MUST provide a calendar view and filters by property, account, category, source,
  status and responsible member.

**Reminders**

- **FR-012**: System MUST send reminders for unpaid obligations at T-7, T-2 and T-0 days by default, and
  an overdue reminder at T+1; timings MUST be adjustable per obligation type and per obligation.
- **FR-013**: Reminders MUST stop once an obligation is paid, waived or cancelled; pending retries MUST
  be cancelled.
- **FR-013a**: When an obligation another household member is responsible for becomes overdue, System
  MUST also alert the owner (on the owner's channels and preferences), unless the owner turned this off
  for that obligation; normal reminders before the due date go only to the responsible member.
- **FR-014**: Reminders due at the same time for the same member MUST be combined into one message per
  channel.
- **FR-015**: Reminders MUST respect each member's quiet hours (default 22:00–08:00 IST), delaying
  non-in-app delivery until quiet hours end.

**Channels and preferences**

- **FR-016**: System MUST support the channels in-app, email, web push and Telegram in the first version,
  and MUST be designed to add WhatsApp and SMS later without changing preferences, verification,
  content or delivery rules; until added, those two MUST show as "coming soon".
- **FR-017**: In-app MUST always be on; every other channel MUST be off by default and MUST send nothing
  until the member enables and verifies it.
- **FR-018**: Each member MUST be able to enable or disable each channel and, per channel, each alert
  type (bill reminders, overdue, low balance, renewals and trials, subscription alerts, budget alerts
  from F04, unusual-spending alerts from F04, import results from F03).
- **FR-019**: Messages on email, Telegram, WhatsApp and SMS MUST by default contain no full account or
  card numbers, no PAN and no amounts; amounts MAY be included only when the member opts in per
  channel; each message MUST link back to the app for details.
- **FR-020**: Disabling a channel MUST stop all further messages on it, including queued ones.
- **FR-021**: Verification MUST be repeated when a channel's address or number changes; an unverified
  channel MUST NOT send.

**Delivery reliability**

- **FR-022**: Every message MUST be attempted, retried on failure at increasing intervals for up to 6
  hours, and logged with its status per channel; failure on one channel MUST NOT delay or block others.
- **FR-023**: After 3 consecutive failures on a channel for a member, System MUST show an in-app notice
  explaining the failure and how to fix it.
- **FR-024**: When a channel's provider limit or cost cap is reached, messages MUST fall back to the
  member's other enabled channels and the owner MUST be told.

**Auto-debit and low balance**

- **FR-025**: System MUST record auto-debit mandates (type, payee, paying account, maximum amount,
  frequency) against obligations.
- **FR-026**: Two days before an auto-debit is due, System MUST compare the paying account's latest
  ledger balance with the total auto-debits due from it before the obligation's due date and warn of
  any shortfall, stating the balance's as-of date; if the balance is more than 7 days old, the warning
  MUST say it may be out of date.

**Subscriptions**

- **FR-027**: System MUST let the owner create subscriptions (directly or by accepting F04 proposals)
  with provider, plan, price, billing frequency, next renewal, payment method, start date, trial end
  date and status (trial, active, paused, cancelled), and show annualised cost per subscription and in
  total.
- **FR-028**: System MUST remind of annual renewals 10 days ahead and of trial conversions 3 days ahead
  (adjustable), raise a price-change alert when a renewal charge differs from the recorded price, raise
  a "charged after cancellation" alert for charges after a cancellation date, and ask the owner when an
  expected renewal charge is missing for 7 days.

**General**

- **FR-029**: System MUST NOT initiate any payment.
- **FR-030**: Obligation changes, matches, waivers, channel enable/disable/verify and preference changes
  MUST write audit records.
- **FR-031**: Obligations, preferences and delivery logs MUST be visible only to the owning household
  (and preferences only to their member) and isolated from every other household; delivery logs MUST NOT
  contain full account numbers or PAN. Within the household, the owner MUST see every obligation;
  other members MUST see only obligations they are responsible for or that are paid from accounts they
  hold or are responsible for (F01 FR-040a).

### Key Entities *(include if feature involves data)*

- **Obligation**: a bill or commitment (payee, amount or varies, schedule, paying account, payment
  method, category, responsible member, linked record, source).
- **Obligation occurrence**: one due instance with due date, amount (expected, estimated or received),
  status (including paid in advance), matched payments and remainder.
- **Bill**: the details read or entered for an occurrence (FR-004b), its source document and reader.
- **Advance coverage**: one payment covering several occurrences, with any offer (free or discounted
  periods) and the effective cost per period.
- **Mandate**: an auto-debit instruction (type, payee, paying account, maximum amount, frequency).
- **Subscription**: a recurring service (provider, plan, price history, frequency, renewal date, trial
  end, payment method, status) linked to its obligation.
- **Reminder rule**: timings per obligation type or obligation, and quiet hours.
- **Notification channel**: a member's channel with address/number, enabled flag, verification state,
  amount opt-in and alert-type selections.
- **Alert**: a reminder or warning raised for a member (type, related items, scheduled time).
- **Delivery attempt**: a per-channel attempt with status, time and failure reason.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The owner can see everything due in the next 30 days, across all sources, in under 10
  seconds from opening the app.
- **SC-002**: 0 obligations are shown as paid without a matched transaction across all test cases; at
  least 95% of true payments for fixed-amount obligations are matched or proposed automatically.
- **SC-003**: At least 99% of scheduled reminders on enabled, healthy channels are sent within 15
  minutes of their scheduled time (outside quiet hours).
- **SC-004**: 0 reminders are sent for obligations already paid at the time of sending.
- **SC-005**: A simulated outage of any one channel causes 0 delays on the other channels, and the
  owner is notified in the app after 3 consecutive failures.
- **SC-006**: 100% of messages on third-party channels contain no full account or card number and no
  PAN, and contain amounts only where opted in (verified by automated inspection of every message
  template and a sample of sent messages).
- **SC-007**: In test scenarios with insufficient balance, 100% of auto-debits due receive a
  low-balance warning two days before.
- **SC-008**: Subscription price changes and charges after cancellation are alerted in 100% of seeded
  test cases.
- **SC-008a**: For reference bill emails from supported billers, 100% of amounts and due dates are read
  exactly; occurrences covered by a multi-period payment receive 0 reminders.
- **SC-009**: Cross-household access attempts to obligations, preferences and delivery logs are
  refused in 100% of automated isolation tests.

## Assumptions

- **Reminder defaults**: T-7, T-2, T-0 and T+1, quiet hours 22:00–08:00 IST, annual-renewal reminder
  10 days ahead and trial reminder 3 days ahead, all adjustable.
- **WhatsApp and SMS later (clarified 2026-11-28)**: the first version ships the free channels (in-app,
  email, web push, Telegram); WhatsApp and SMS are added once a business messaging provider and monthly
  budget are chosen. All six channels remain in scope per R-063; only their timing differs.
- **Telegram** uses a platform bot the member connects to; **web push** requires the member's browser
  permission; **email** uses a verified address.
- **Matching tolerance**: exact amount for fixed obligations; 1% or ₹10 for variable ones; a ±15-day
  window around the due date.
- **Property obligations**: linked to property records once F15/F22 exist; until then the owner can
  label them with a property name.
- **Bill reading (clarified 2026-11-28)**: bill emails and PDFs are read with deterministic readers as in
  F03; postal bills and multi-period or offer payments are set up manually, with optional help from the
  owner's assistant.
- **Members (aligned with F01 clarification, 2026-11-28)**: each household member has their own
  channel preferences; the owner sees all obligations, other members only theirs (FR-031).
