# Feature Specification: Credit Card Management

**Feature Branch**: `006-credit-cards` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F19", drawn from `docs/requirements/feature-catalogue.md` (F19,
third batch), `docs/requirements/requirements-register.md` and `.specify/memory/constitution.md`.

**Traces to**: R-038 ("Credit card management: Billing cycles, due dates, utilization"), R-031
(upcoming credit card bills, for F10/F11), R-002 (record credit cards), R-060 (holders and
responsibility), B-002 (a card purchase counted once; card bill payments are not expenses).
Constitution Principles I and II (primary), III, IV, V, X, XI; Scope of Records "Credit cards:
billing cycles, statements, EMI plans, utilisation and rewards".

**Depends on**: F01 Ledger core (`specs/001-ledger-core`), F02 Accounts
(`specs/002-account-management`, which registers the card account with its limit and holders), F03
Ingestion (`specs/004-statement-ingestion`, which reads and verifies card statement lines) and F04
Categorisation (`specs/005-categorisation-budgets`). **Feeds**: F10 bills and reminders, F11 forecast,
F05 loan views (card EMIs).

## Overview

A credit card is more than an account with a balance. It runs on a billing cycle; each statement
has a total due, a minimum due and a due date; purchases can be converted into EMI plans that carry
interest and their own remaining principal; it charges interest, late fees, annual fees and GST; it
earns reward points; and its utilisation affects the owner's credit standing. This feature gives each
card a complete statement model and lifecycle, shows what is owed on every card and in total, tracks
whether each bill was paid in full and on time, tracks every EMI plan to its end, and shows what each
card actually costs per year (Phase A found ₹1.04L of card charges in FY2025-26).

## Clarifications

### Session 2026-11-28

- Q: When a household member has an add-on card on the owner's credit card, what should they see? →
  A: The whole card is visible to both the primary holder and each add-on holder, because one may spend
  while the other pays; each can see what every holder spent and who paid what.
- Q: If a card bill is not paid in full, should the platform estimate the interest? → A: Yes, a
  labelled estimate from the card's recorded monthly rate on the unpaid balance; the next statement's
  actual interest and the difference are then shown.
- Q: Should unredeemed reward points ever be given a rupee value? → A: Optionally, at an owner-set
  value per point per card, used only in the card cost-versus-benefit comparison and labelled an
  estimate; never in net worth or income until redeemed.

## Scope boundaries

- **In scope**: billing cycle and due-date setup; card statement summaries (opening balance, spends,
  EMIs billed, interest, fees and taxes, payments and credits, new EMI conversions, reward points,
  total due, minimum due, due date); bill payment status; unbilled spends; EMI plans (conversion,
  schedule, billed instalments, remaining principal, pre-closure); utilisation per card and overall;
  cost per card; reward point balances; add-on cards; an in-app list of upcoming card dues.
- **Out of scope (other features)**: reminder delivery on any channel (F10); cash-flow forecasting
  (F11); credit-score tracking (F20); paying the card (never — the platform does not initiate
  payments).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See each card's bill: what is due, the minimum, and when (Priority: P1)

The owner imports a OneCard statement. Besides posting its lines (F03), the system records the
statement summary — statement date, due date, opening balance, purchases, EMIs billed, interest,
fees and GST, payments and credits, total amount due and minimum amount due — and shows it on the
card. The card page shows the latest bill and its status.

**Why this priority**: Knowing what is due and when on every card is the core of R-038 and the input
to reminders and forecasts.

**Independent Test**: Import one statement for each of slice, OneCard and SBI Card and confirm each
card shows the correct summary fields equal to the statement, that the summary itself balances, and
that the due date and amounts appear in the upcoming-dues list.

**Acceptance Scenarios**:

1. **Given** a OneCard statement dated 18-Nov-2026, due 07-Dec-2026, total due ₹23,460.00 and minimum
   due ₹1,180.00, **When** imported, **Then** the card shows that bill with those values and status
   "due".
2. **Given** the statement summary, **When** recorded, **Then** opening balance + purchases + EMIs
   billed + interest + fees and taxes − payments and credits equals the total amount due exactly;
   if not, the statement goes to the F03 review queue and nothing is posted.
3. **Given** the summary's purchases and fees, **When** compared with the posted statement lines,
   **Then** the totals agree; any mismatch is flagged.
4. **Given** a card without imported statements, **When** the owner enters a bill manually (statement
   date, due date, total and minimum due), **Then** it is recorded with the owner as source and
   tracked the same way.
5. **Given** several cards, **When** the owner opens upcoming card dues, **Then** every unpaid bill is
   listed by due date with total due, minimum due, amount already paid and amount remaining.

---

### User Story 2 - Know whether each bill was paid in full and on time (Priority: P1)

Payments to the card (from savings, matched as transfers in F02) are applied to the open bill.
The system shows each bill as paid in full, minimum paid, partly paid, unpaid or overdue, and warns
when paying less than the total due will cause interest.

**Why this priority**: Missing a full payment triggers interest that wipes out any card benefit;
Phase A found an EMI bounce in October 2026. Paid status must be a fact proven by a matched payment
(Scope of Records: obligations count as paid only when matched).

**Independent Test**: Against one bill of ₹23,460.00 due 07-Dec, record a ₹10,000.00 payment on
01-Dec and a ₹13,460.00 payment on 06-Dec; confirm the status moves from partly paid to paid in full
on time; repeat with only ₹1,180.00 paid and confirm "minimum paid" and an interest warning.

**Acceptance Scenarios**:

1. **Given** a bill of ₹23,460.00 due 07-Dec, **When** matched payments totalling ₹23,460.00 arrive by
   07-Dec, **Then** the bill shows "paid in full, on time".
2. **Given** only ₹1,180.00 is paid by the due date on a card with a recorded monthly rate of 3.75%,
   **When** the due date passes, **Then** the bill shows "minimum paid", a warning that interest will
   apply, and an estimated interest of about ₹835.50 for a month on the ₹22,280.00 unpaid (plus GST),
   labelled an estimate; when the next statement arrives, the actual interest and the difference are
   shown.
3. **Given** less than the minimum is paid by the due date, **When** the due date passes, **Then** the
   bill shows "overdue" with the shortfall, and a late fee on the next statement is expected.
4. **Given** a payment made after the statement date but before the next one, **When** applied,
   **Then** it reduces the oldest unpaid bill first.
5. **Given** a bill whose status depends on a payment that is not yet matched (for example an
   unconfirmed transfer), **When** viewed, **Then** it shows "payment not yet confirmed" rather than
   "paid".
6. **Given** a refund or reversal credited before the due date, **When** the bill is assessed,
   **Then** the credit counts toward the amount remaining as the issuer shows it on the next
   statement, and the system says so rather than assuming.

---

### User Story 3 - Track EMI plans to the end (Priority: P1)

The owner converts a ₹60,000 laptop purchase into a 12-month EMI on their SBI Card. The system
records the plan (principal, rate, tenure, monthly instalment, processing fee, start date) under the
card, shows each billed instalment's principal and interest, and always shows the remaining
principal and remaining instalments. The laptop is counted as spending once, at purchase.

**Why this priority**: Card EMIs are loans hidden inside cards; their remaining principal is a real
liability and blocks card limit. Counting the purchase once is a constitution rule.

**Independent Test**: Convert a ₹60,000 purchase into a 12-month EMI at 15% p.a., import three
statements with billed instalments, and confirm remaining principal after each matches the issuer's
figures, interest and GST are expenses, principal is not expense again, and the plan shows 9
instalments remaining.

**Acceptance Scenarios**:

1. **Given** a posted ₹60,000.00 laptop purchase on SBI Card, **When** the owner (or the statement)
   records its conversion to a 12-month EMI, **Then** an EMI plan is created under the card with
   remaining principal ₹60,000.00, the purchase is still counted once (as a ₹60,000.00 expense, or
   as an asset if registered in F15), and the conversion itself is not spending.
2. **Given** a statement billing instalment 1 of ₹5,415.00 (₹4,665.00 principal, ₹750.00 interest)
   plus GST on interest, **When** imported, **Then** remaining principal falls by ₹4,665.00, and
   ₹750.00 interest and the GST are recorded as card costs.
3. **Given** a processing fee charged at conversion, **When** imported, **Then** it is a card cost.
4. **Given** a "no-cost EMI" where interest is charged and an equal discount credited, **When**
   imported, **Then** both are recorded as they appear and the net cost is shown as ₹0.00.
5. **Given** the issuer's statement shows a remaining principal different from the plan's, **When**
   compared, **Then** the difference is flagged and the issuer's figure is shown as the verified
   value; the plan is never silently adjusted.
6. **Given** the owner pre-closes the plan, **When** the statement bills the remaining principal and
   any foreclosure fee, **Then** the plan is closed, its principal reaches zero, and the fee is a
   card cost.
7. **Given** a card with active EMI plans, **When** viewed, **Then** the card's total owed shows
   billed balance, unbilled spends and EMI principal not yet billed, separately and in total.

---

### User Story 4 - See utilisation per card and across cards (Priority: P2)

The owner sees, for each card and for all cards together, how much of the credit limit is used,
counting billed balance, unbilled spends and EMI principal that the issuer blocks against the limit.
Utilisation above 30% is highlighted.

**Why this priority**: Explicit in R-038 and important for credit standing, but builds on statements
and EMIs above.

**Independent Test**: With two cards (limits ₹1,00,000 and ₹2,00,000) and known balances and EMI
principal, confirm per-card and overall utilisation percentages and the highlight above the
threshold.

**Acceptance Scenarios**:

1. **Given** a card with limit ₹1,00,000.00, billed balance ₹12,000.00, unbilled spends ₹8,000.00 and
   EMI principal ₹25,000.00, **When** viewed, **Then** utilisation shows ₹45,000.00 used, 45%, and is
   highlighted as above 30%.
2. **Given** two cards with limits ₹1,00,000.00 and ₹2,00,000.00 and used amounts ₹45,000.00 and
   ₹15,000.00, **When** viewed together, **Then** overall utilisation is ₹60,000.00 of ₹3,00,000.00,
   20%.
3. **Given** a card whose limit changes, **When** the new limit is recorded with its effective date,
   **Then** utilisation from that date uses the new limit and history keeps the old.
4. **Given** the owner views utilisation over time, **When** opened, **Then** each statement date's
   utilisation is shown as a trend.
5. **Given** a card whose limit is unknown, **When** viewed, **Then** utilisation shows as unknown,
   not 0%, and that card is excluded from the overall figure with a note.

---

### User Story 5 - Know what each card really costs (Priority: P2)

For each card and financial year, the owner sees every charge the card cost them: annual and
joining fees, interest, late fees, over-limit fees, EMI interest and processing fees, forex markup,
fuel surcharge net of waivers, cash-advance fees and GST on all of these, against the value of
rewards and cashback earned.

**Why this priority**: Phase A found ₹1.04L of card charges in FY2025-26; showing it per card lets the
owner decide which cards are worth keeping. Valuable once statements and EMIs are tracked.

**Independent Test**: For one card with a year of statements, confirm the cost total equals the sum of
all charge lines by type, the cashback total equals all cashback credits, and each figure opens its
lines.

**Acceptance Scenarios**:

1. **Given** a year of SBI Card statements, **When** the owner opens card costs for FY 2025-26,
   **Then** charges are listed by type with totals and a grand total, each opening its transactions.
2. **Given** cashback credits and redeemed reward value, **When** shown, **Then** they appear as
   benefits alongside costs, and net cost is shown; reward points not yet redeemed are shown in
   points, not counted as money.
3. **Given** all cards, **When** compared, **Then** the owner sees each card's cost, benefit and net
   for the year side by side.

---

### User Story 6 - Track reward points (Priority: P3)

Each statement's reward points — opening balance, earned, redeemed, expired, closing balance and
points expiring soon — are recorded per card.

**Why this priority**: Rewards matter to card choice but not to money facts.

**Independent Test**: Import two consecutive statements with points and confirm the points chain
(opening + earned − redeemed − expired = closing) and that points expiring within 60 days are shown.

**Acceptance Scenarios**:

1. **Given** a statement with points opening 4,200, earned 650, redeemed 1,000, expired 0, closing
   3,850, **When** imported, **Then** the card shows 3,850 points and the chain balances.
2. **Given** a points chain that does not balance or does not continue from the previous statement,
   **When** imported, **Then** it is flagged (without blocking the money posting).
3. **Given** 500 points expiring on 31-Dec, **When** viewed in December, **Then** the expiry is
   highlighted.

---

### User Story 7 - Set up a card's billing cycle and add-on cards (Priority: P3)

The owner records a card's statement day and payment due period (or lets them be learned from
statements), and records add-on cards (for example a spouse's add-on) so their spends are tagged to
the add-on holder while the liability stays on the primary card.

**Why this priority**: Needed for expected bills before statements arrive and for household clarity,
but statements alone already provide dates.

**Independent Test**: Set statement day 18 and due period 20 days; confirm the next expected
statement and due dates; add an add-on card and confirm a spend on it is tagged to the add-on holder
and owed on the primary card.

**Acceptance Scenarios**:

1. **Given** statement day 18 and a 20-day due period, **When** viewed on 25-Nov, **Then** the next
   statement is expected on 18-Dec and its due date on 07-Jan, shown as expected (not facts).
2. **Given** two imported statements, **When** no cycle was entered, **Then** the system proposes the
   statement day and due period from them for the owner to confirm.
3. **Given** an add-on card in the spouse's name on the owner's card, **When** a spend on it is
   imported, **Then** it is posted to the primary card's liability and tagged with the add-on holder.
3a. **Given** the spouse signs in, **When** they open the card, **Then** they see the whole card (all
   spends, bills, limit, EMIs) and, for each statement, spends by card holder and payments by payer
   (for example "Spouse spent ₹18,200.00; Owner paid ₹23,460.00").
4. **Given** a card replaced or upgraded (new number), **When** recorded via F02 lifecycle, **Then**
   billing history, EMI plans and points continue on the successor where the issuer carries them.

---

### Edge Cases

- **Card in credit** (overpaid): total due is zero or negative; the bill shows "nothing due" and the
  credit balance is an amount owed to the owner.
- **Statement with no activity**: recorded with zero due; counts for coverage.
- **Due date on a bank holiday**: the issuer's stated due date is used as given; no shifting is
  assumed.
- **Payment from an untracked account** (a family member pays the bill): the payment is recorded as
  a credit to the card with the payer recorded; it is not an own-account transfer (F02 rule), and the
  owner chooses gift, loan or other.
- **Disputed transaction**: the owner can mark a line disputed; when the issuer reverses it, the
  reversal is linked; a disputed amount still counts as owed until reversed.
- **EMI conversion on a statement without the owner's prior record**: the statement creates the
  plan from its stated values, as Verified.
- **EMI plan details unknown** (no rate or schedule shown): the plan is recorded with unknown fields;
  remaining principal comes from statements only; nothing is invented.
- **Cash withdrawal on card**: a transfer into the cash wallet (F02) plus a cash-advance fee and
  interest from day one as card costs.
- **Foreign-currency spend**: posted at the INR amount charged with the original amount kept (F01);
  forex markup and its GST are card costs.
- **Fuel surcharge and waiver** on separate lines: both recorded; net cost shown.
- **Limit unknown or not disclosed**: utilisation unknown, never 0%.
- **Card closed with an outstanding EMI**: refused until EMIs are billed or closed (F02 closing rule).

## Requirements *(mandatory)*

### Functional Requirements

**Statement model**

- **FR-001**: For every card statement, System MUST record: statement date, period, due date, opening
  (previous) balance, purchases and debits, EMI instalments billed, interest, fees, taxes on fees and
  interest, payments, refunds and credits, new EMI conversions, total amount due, minimum amount due,
  and reward-point fields where shown.
- **FR-002**: The statement summary MUST balance (opening + purchases + EMIs billed + interest + fees +
  taxes − payments and credits = total amount due) exactly; a summary that does not balance MUST send
  the statement to the F03 review queue and post nothing.
- **FR-003**: System MUST check summary totals against the sum of posted statement lines by type and
  flag any mismatch.
- **FR-004**: The F03 parsers for slice, OneCard and SBI Card MUST extract these summary fields;
  for cards without imported statements the owner MUST be able to enter a bill summary manually,
  recorded with the owner as source.

**Bill status and dues**

- **FR-005**: Each bill MUST have a status: due, partly paid, minimum paid, paid in full, overdue, or
  nothing due; status MUST be derived only from payments matched to the card (F02 transfers or
  recorded credits), applied to the oldest unpaid bill first.
- **FR-006**: A bill MUST show "payment not yet confirmed" when a payment exists but is not yet
  matched, and MUST NOT be shown as paid until it is.
- **FR-007**: When less than the total amount due is paid by the due date, System MUST show that
  interest will apply to the unpaid balance; when less than the minimum is paid, it MUST show the bill
  as overdue with the shortfall.
- **FR-007a**: When a card's monthly interest rate (and GST rate on charges) is recorded, System MUST
  show an estimated interest charge on the unpaid balance up to the next statement date, labelled an
  estimate, stating the rate and method and that issuers may also charge interest on purchases from
  their transaction dates when a bill is not paid in full, so the actual may be higher. When the next
  statement arrives, System MUST show the actual interest and the difference from the estimate. With no
  rate recorded, only the warning is shown.
- **FR-008**: System MUST provide an upcoming-card-dues list across all cards, ordered by due date,
  with total due, minimum due, paid and remaining, and MUST expose due dates and amounts to F10 and
  F11.

**Billing cycle**

- **FR-009**: Each card MUST record its statement day, due period and (optionally) monthly interest
  rate and GST rate on charges, entered by the owner or proposed
  from at least two statements for confirmation, and MUST show the next expected statement and due
  dates labelled as expected.
- **FR-010**: Credit-limit changes MUST be recorded with an effective date, keeping history.

**EMI plans**

- **FR-011**: System MUST record EMI plans under a card with: source purchase (if known), principal,
  interest rate, tenure, instalment amount, processing fee, start date, instalments billed and
  remaining, and remaining principal; unknown fields MUST be recorded as unknown.
- **FR-012**: An EMI conversion MUST NOT create spending; the original purchase is counted once —
  as an expense, or as an asset if registered in F15 (asset purchases are not expenses).
- **FR-013**: Each billed instalment MUST reduce remaining principal by its principal part; its
  interest, the taxes on it, and any processing or foreclosure fee MUST be recorded as card costs.
- **FR-014**: When an issuer's stated remaining principal differs from the plan's computed value,
  System MUST flag the difference and treat the issuer's figure as the verified value; the plan MUST
  NOT be silently adjusted.
- **FR-015**: System MUST support pre-closure of an EMI plan, closing it when its remaining principal
  reaches zero.
- **FR-016**: For each card, System MUST show what is owed as billed balance, unbilled spends and
  unbilled EMI principal, separately and in total; EMI plans MUST be available to F05's loan views.

**Utilisation**

- **FR-017**: System MUST compute utilisation per card as (billed balance + unbilled spends + unbilled
  EMI principal) ÷ credit limit, and overall utilisation across all cards with known limits.
- **FR-018**: Utilisation above 30% (owner-adjustable) MUST be highlighted; a card with an unknown
  limit MUST show utilisation as unknown and be excluded from the overall figure with a note.
- **FR-019**: System MUST show each card's utilisation at each statement date as a trend.

**Cost per card**

- **FR-020**: System MUST classify card charges into types: annual or joining fee, interest
  (revolving), late payment fee, over-limit fee, EMI interest, EMI processing and foreclosure fee,
  cash-advance fee, forex markup, fuel surcharge (and waiver), other fees, and taxes on charges.
- **FR-021**: System MUST show, per card and per financial year (or any chosen period), total cost
  by type, benefits (cashback and redeemed reward value recorded in money), and net cost, each figure
  opening its transactions, and a side-by-side comparison of all cards.

**Rewards**

- **FR-022**: System MUST record reward points per statement (opening, earned, redeemed, expired,
  closing, expiring soon), check the points chain within and across statements, and flag breaks
  without blocking money posting.
- **FR-023**: Unredeemed points MUST be shown in points and MUST NOT be counted as money in balances,
  net worth or income.
- **FR-023a**: The owner MAY set a rupee value per point for each card; it MUST be used only in the card
  cost-versus-benefit comparison (FR-021), labelled an estimate, alongside the money-only figures.

**Add-on cards and holders**

- **FR-024**: System MUST record add-on cards under a primary card with their holder; spends on an
  add-on MUST post to the primary card's liability and be tagged with the add-on holder.
- **FR-024a**: Add-on holders who are household members MUST be able to see the whole primary card
  (spends, bills, limit, EMIs, payments), as an exception to F01's per-member visibility rule; changes
  they make are limited to their own entries and context, and are audited.
- **FR-024b**: For each statement and period, System MUST show spends by card holder (primary and each
  add-on) and payments by payer, so each person sees what they spent and what they paid.
- **FR-025**: Card holders and economic responsibility MUST follow F02 rules (R-060).

**Other**

- **FR-026**: The owner MUST be able to mark a card transaction as disputed and link the issuer's
  reversal; a disputed amount remains owed until reversed.
- **FR-027**: Payments to a card from accounts not tracked by the owner MUST be recorded with the payer
  and MUST NOT be treated as own-account transfers.
- **FR-028**: System MUST NOT store card CVVs or PINs and MUST display card numbers only masked
  (last 4 digits).
- **FR-029**: System MUST NOT initiate any card payment.
- **FR-030**: Every bill-status change, EMI plan change, limit change, dispute mark and manual bill
  entry MUST write an audit record.
- **FR-031**: Card data MUST be visible only to the owning household and isolated from every other
  household.

### Key Entities *(include if feature involves data)*

- **Card profile**: card-specific details on an F02 card account: network, variant, credit limit
  history, statement day, due period, add-on cards.
- **Add-on card**: a secondary card under a primary card, with its holder and masked number.
- **Card statement summary**: the statement-level fields in FR-001, its source (document or owner),
  and its balance check result.
- **Card bill**: the payable created by a statement (total due, minimum due, due date) with its
  status and the payments applied to it.
- **Payment application**: the link between a matched payment and the bill(s) it pays.
- **EMI plan**: a conversion under a card (principal, rate, tenure, instalment, fees, start, state:
  active, pre-closed, completed) and its instalments.
- **EMI instalment**: one billed instalment with principal, interest and tax parts, linked to its
  statement lines.
- **Reward points record**: per-statement points chain and expiries.
- **Card charge classification**: the charge type assigned to a card cost line.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For the anonymised reference statements of slice, OneCard and SBI Card, 100% of summary
  fields (total due, minimum due, due date, EMIs billed, points) match the statement exactly.
- **SC-002**: The owner can tell, in under 10 seconds from opening the app, what is due on every card
  this month and by when.
- **SC-003**: Bill statuses match hand-assessed status for 100% of bills in a test year that includes
  full, minimum, partial, late and unmatched payments.
- **SC-004**: For every EMI plan in the test data, remaining principal after each statement matches
  the issuer's stated figure, or a mismatch is flagged, in 100% of cases.
- **SC-005**: EMI conversions add ₹0.00 to spending, and card bill payments add ₹0.00 to spending, in
  100% of test cases.
- **SC-006**: Per-card annual cost totals equal the sum of their charge lines to the paisa; for the
  owner's FY2025-26 data, total card charges reproduce the Phase A figure (₹1.04L) within rounding to
  the nearest rupee.
- **SC-007**: Utilisation figures match hand-computed values for 100% of test cases, and cards with
  unknown limits never show 0%.
- **SC-008**: Full card numbers, CVVs and PINs never appear anywhere in the system (verified across
  every view, export and log).
- **SC-009**: Cross-household access attempts to card data are refused in 100% of automated isolation
  tests.

## Assumptions

- **Card EMIs live here; F05 reads them**: EMI plans are owned by this feature under their card; F05
  loan views include card EMIs (read-only) so the "loans of all types" list is complete without a
  second record.
- **Issuer is the authority**: when the issuer's statement and the platform's computed figures
  differ (remaining principal, total due, points), the issuer's figure is the verified fact and the
  difference is flagged.
- **Utilisation basis**: EMI principal not yet billed is counted as used limit, because Indian
  issuers block limit for EMI principal; the 30% highlight is a common credit-health guideline and is
  adjustable.
- **Point values (clarified 2026-11-28)**: an optional owner-set value per point is used only to compare
  cards, never in net worth or income.
- **Rewards in money**: only cashback credited and rewards redeemed for a money value are counted as
  benefits; point balances stay in points.
- **Manual entry**: cards from issuers without a parser use manual bill entry and F03 column mapping
  until a parser exists.
- **Reminders**: this feature shows upcoming dues in the app; reminders on channels (T-7, T-2, T-0)
  are F10.
- **Interest estimates (clarified 2026-11-28)**: a labelled estimate from the card's recorded monthly
  rate on the unpaid balance; the issuer's next statement provides the fact, and the difference is
  shown.
