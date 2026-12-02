# Feature Specification: Cash Flow Forecasting

**Feature Branch**: `012-cash-flow-forecast` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F11", drawn from `docs/requirements/feature-catalogue.md` (F11
and its third-batch amendment), `docs/requirements/requirements-register.md` and
`.specify/memory/constitution.md`.

**Traces to**: R-012 ("Predict upcoming 30, 60 and 90-day cash flow"), R-023 (position six months from
now), R-030 (expected salary and rental income), R-031 (upcoming EMIs and credit card bills), R-032
(monthly disposable income), R-035 (expected savings at year-end). Constitution Principle VI
(primary), I, II, V, X, XI.

**Depends on**: F01 (recurring items), F02 (balances, deposits), F04 (categorised history, recurring
detection), F05 (EMI schedules), F06 (SIPs, SGB interest), F10 (obligations), F19 (card bills and EMIs).
**Feeds**: F07 (the six-month question), F08 goals, F12 health score, F13 EMI optimizer. **Later
input**: F22 rental income (owner-entered expected rent until then).

## Overview

The forecast projects the household's cash day by day for the next 30, 60 and 90 days and six months,
per account and in total, from what is already known: current balances, expected income (salary,
rent, interest), scheduled obligations (EMIs, card bills, bills, subscriptions, premiums, SIPs) and
typical variable spending from recent history. It flags any date on which an account would go
negative — the kind of shortfall behind the EMI bounce on 03-Oct-2026 — and gives monthly disposable
income, year-end savings and the six-month position. Every forecast is labelled as a projection,
lists its assumptions, shows a likely range, and is scored afterwards against what actually
happened.

## Clarifications

### Session 2026-11-28

- Q: When an account is about to go negative, should the forecast suggest a fix? → A: Yes: suggest
  the smallest transfer from an account with surplus (checked against that account's own forecast) and
  the latest safe date, labelled guidance; no money moves, and the owner records the transfer when made.
- Q: How far ahead should the forecast look? → A: 12 months: daily detail for 6 months, then monthly
  totals to 12 months, so every yearly bill appears at least once.

## Scope boundaries

- **In scope**: daily projected balances per liquid account and in total for 30/60/90 days and 6 months,
  then monthly projections up to 12 months (clarified 2026-11-28);
  expected income and outflows with their sources; variable-spend estimates with ranges; negative-
  balance and low-balance flags; monthly disposable income; expected year-end savings (Indian FY end);
  six-month net-worth and available-money position for F07; what-if scenarios; back-testing accuracy.
- **Out of scope (other features)**: moving money or paying anything (never); recommendations on which
  loan to prepay (F13); goal projections (F08 uses this forecast); market-return predictions for
  investments (not made — values are held constant).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See my cash for the next 30, 60 and 90 days (Priority: P1)

The owner opens the forecast and sees projected total liquid balance day by day for the next 90 days,
with each expected inflow and outflow on its date: salary on the 1st, home-loan EMI on the 5th, card
bills on their due dates, SIPs, subscriptions, utilities, and an allowance for everyday spending.
Headline figures show projected balance at 30, 60 and 90 days.

**Why this priority**: The owner's core request (R-012) and the base for every other forecast output.

**Independent Test**: With seeded balances, a monthly salary, EMIs, card bills and three months of
spending history, confirm the projected balance at each horizon equals starting balance + expected
inflows − expected outflows − variable-spend allowance, and that each item is listed with its source.

**Acceptance Scenarios**:

1. **Given** liquid balances of ₹2,40,000.00 today, **When** the forecast opens, **Then** day 0 starts
   at ₹2,40,000.00 with its as-of date and status, and each later day reflects that day's expected items.
2. **Given** expected items, **When** listed, **Then** each shows date, amount (or range), account,
   source (F05 EMI schedule, F10 obligation, F19 card bill, F01 recurring item, variable-spend estimate)
   and whether it is known exactly or estimated.
3. **Given** the forecast, **When** shown, **Then** it is labelled "projection" throughout, visually
   distinct from facts, with a link to its assumptions.
4. **Given** headline figures, **When** shown, **Then** projected balance and the low-to-high range at
   30, 60 and 90 days are displayed.
5. **Given** a known item without an amount (a variable bill not yet received), **When** projected,
   **Then** its estimate comes from recent occurrences, is marked estimated, and contributes to the
   range.

---

### User Story 2 - Be warned before an account goes negative (Priority: P1)

The forecast projects each liquid account separately and flags any date on which an account's
projected balance would fall below zero (or below a minimum balance the owner sets), naming the
outflow that causes it and the shortfall, so the owner can move money in time.

**Why this priority**: The catalogue note and Phase A evidence (EMI bounce on 03-Oct-2026); the most
actionable output.

**Independent Test**: Set an account with ₹28,000 and an EMI of ₹32,500 due in 10 days with no inflow
before it; confirm a flag on the EMI date showing a ₹4,500 shortfall, and confirm the flag clears when
a transfer into the account is recorded.

**Acceptance Scenarios**:

1. **Given** HDFC savings with ₹28,000.00 and an EMI of ₹32,500.00 on 05-Dec with no inflow before it,
   **When** the forecast runs, **Then** 05-Dec is flagged for HDFC savings: projected −₹4,500.00, caused
   by the home-loan EMI.
2. **Given** a minimum balance of ₹10,000.00 set for an account, **When** the projected balance would
   fall below it, **Then** a "below minimum" flag is raised for that date.
3. **Given** money is available in another account, **When** a flag is shown, **Then** the flag states
   which other accounts have projected surplus on that date and suggests a fix, for example "move
   ₹4,500.00 from SBI savings to HDFC savings by 04-Dec", labelled guidance; nothing is moved.
4. **Given** a flag within the next 30 days, **When** raised, **Then** a low-balance alert is sent
   through F10 according to the owner's channel preferences.
5. **Given** the owner records a transfer that covers the shortfall, **When** the forecast refreshes,
   **Then** the flag clears.
6. **Given** total liquid balance stays positive but one account goes negative, **When** shown,
   **Then** the account-level flag is still raised.

---

### User Story 3 - Know my monthly disposable income (Priority: P1)

For each of the coming months, the owner sees expected income, committed outflows (EMIs including card
EMIs, rent, insurance premiums spread monthly, utilities and bills, subscriptions), and the remainder —
monthly disposable income — before everyday spending and investing.

**Why this priority**: R-032; tells the owner how much is genuinely free each month.

**Independent Test**: With salary ₹1,80,000 and committed outflows of ₹65,500, confirm disposable income
₹1,14,500 and that each committed item opens its source.

**Acceptance Scenarios**:

1. **Given** expected salary ₹1,80,000.00 and committed outflows of home EMI ₹32,500.00, personal-loan
   EMI ₹11,200.00, card EMIs ₹5,415.00, insurance ₹5,000.00 (monthly equivalent), utilities and bills
   ₹9,885.00 and subscriptions ₹1,500.00, **When** shown, **Then** committed outflows total ₹65,500.00
   and disposable income is ₹1,14,500.00.
2. **Given** an annual premium, **When** computing disposable income, **Then** it is shown both in its
   actual month and as a monthly equivalent, and the owner can choose which view to use.
3. **Given** SIPs, **When** shown, **Then** they are listed separately as planned investing, after
   disposable income, not as committed spending.
4. **Given** a loan ending within the horizon, **When** the month after it ends is shown, **Then** that
   EMI is no longer included and disposable income rises accordingly.

---

### User Story 4 - Expected income: salary and rent (Priority: P1)

The forecast recognises the owner's salary (amount, day and account) from history or from a recurring
item, and expected rent from tenants (entered by the owner until F22), and shows them as expected
inflows; if a salary credit is late, the forecast says so rather than assuming it arrived.

**Why this priority**: R-030; income is half of any forecast.

**Independent Test**: From six months of salary credits, confirm the forecast proposes salary of the
typical amount on the typical day; delay one credit past its expected date and confirm it is shown as
"expected, not yet received".

**Acceptance Scenarios**:

1. **Given** six monthly salary credits around the 1st of ₹1,79,200.00–₹1,80,400.00, **When** the forecast
   is built, **Then** expected salary is proposed at the latest amount on the 1st, with the range shown,
   for the owner to confirm.
2. **Given** an expected salary not credited by its date, **When** the forecast refreshes, **Then** it is
   shown as late and kept as expected, and the forecast says how projected balances change if it does
   not arrive within 7 days.
3. **Given** expected rent of ₹25,000.00 on the 5th entered by the owner, **When** projected, **Then** it
   appears as an inflow labelled owner-entered.
4. **Given** irregular income (a bonus, freelance receipts), **When** the forecast is built, **Then** it is
   not assumed unless the owner adds it as a planned item.

---

### User Story 5 - Six-month position and year-end savings (Priority: P2)

The owner sees projected net worth, liquid money and loan outstanding six months ahead (for F07), and
expected savings by 31 March (the Indian financial year-end), each with assumptions.

**Why this priority**: R-023 question 5 and R-035; longer horizon, less certain, built on the same
forecast.

**Independent Test**: With seeded data, confirm the six-month projection equals current net worth plus
projected savings over the period (loan outstanding reduced per F05 schedules, investments held at
current value), and that year-end savings equals actual savings to date plus projected savings to 31
March.

**Acceptance Scenarios**:

1. **Given** current net worth and the forecast, **When** the six-month position is shown, **Then**
   projected net worth = current net worth + projected savings over six months, with loan outstanding
   from F05 projections, and investments held at today's value (no market return assumed), all stated.
2. **Given** FY 2026-27 with ₹4,20,000.00 saved to date and ₹2,10,000.00 projected for the remaining
   months, **When** shown, **Then** expected year-end savings is ₹6,30,000.00 with actual and projected
   parts separate.
3. **Given** the six-month position, **When** sent to F07, **Then** it carries its assumptions and
   range.

---

### User Story 6 - Ranges and assumptions I can read (Priority: P2)

Every forecast lists its assumptions in plain language: starting balances and their dates, each
recurring income and its basis, each obligation and its source, how everyday spending was estimated
(for example the median of the last 6 months per category, excluding one-off items), and what is held
constant. Projected balances show a low and high range based on how much spending has varied.

**Why this priority**: Principle VI requires stated assumptions and reproducibility; ranges prevent
false precision.

**Independent Test**: Open the assumptions for a forecast and confirm every input listed matches its
source; recompute the forecast from those inputs and get identical figures.

**Acceptance Scenarios**:

1. **Given** a forecast, **When** the owner opens assumptions, **Then** every input is listed with its
   value and source, and the variable-spend method and period are stated.
2. **Given** the same inputs, **When** the forecast is recomputed, **Then** figures are identical.
3. **Given** variable spending that varied between ₹38,000.00 and ₹52,000.00 a month, **When** projected,
   **Then** the range reflects that variation and the expected line uses the typical value.
4. **Given** stale or incomplete data (an account not reconciled for 2 months), **When** the forecast is
   shown, **Then** it warns that its starting point may be wrong and names the account.
5. **Given** one-off past expenses (a laptop, a wedding gift), **When** estimating everyday spending,
   **Then** they are excluded as outliers and listed so the owner can include them.

---

### User Story 7 - What-if scenarios (Priority: P2)

The owner adds planned items — a ₹1,50,000 wedding expense in February, a ₹60,000 bonus in March, pausing
a SIP, a salary change — to a named scenario and compares it with the base forecast. The base forecast
is never changed by a scenario.

**Why this priority**: Lets the owner test decisions before making them; builds on the base forecast.

**Independent Test**: Create a scenario with a one-off outflow and a paused SIP; confirm differences
versus base on each affected date and horizon, and that the base forecast is unchanged.

**Acceptance Scenarios**:

1. **Given** a scenario adding a ₹1,50,000.00 outflow on 10-Feb from HDFC savings, **When** compared,
   **Then** balances from 10-Feb are ₹1,50,000.00 lower than base, and any new negative flags are shown.
2. **Given** a scenario pausing a ₹5,000.00 SIP for three months, **When** compared, **Then** those
   instalments are removed in the scenario only.
3. **Given** saved scenarios, **When** the owner returns later, **Then** they are recomputed on current
   data with their planned items, and labelled as scenarios, not plans of record.
4. **Given** a planned item the owner wants in the base forecast (a confirmed upcoming expense), **When**
   they add it as a planned base item, **Then** it appears in the base with "owner-planned" as source.

---

### User Story 8 - How accurate has the forecast been? (Priority: P3)

The system keeps each forecast it makes and, as actual balances arrive, measures how far off the 30-day
projection was. The owner sees accuracy over recent months (for example "30-day projections were within
±₹12,000 of the actual balance 80% of the time").

**Why this priority**: Catalogue requirement for a back-test accuracy measure; builds trust over time.

**Independent Test**: Replay three months of history, making a forecast at each week start, and confirm
the accuracy measure equals the computed differences between projected and actual 30-day balances.

**Acceptance Scenarios**:

1. **Given** forecasts made over past months, **When** their 30-day horizon passes, **Then** projected
   and actual liquid balances are compared and the error recorded.
2. **Given** at least 8 completed comparisons, **When** the owner views accuracy, **Then** the typical
   error in rupees and percent and the share of actuals within the projected range are shown.
3. **Given** fewer than 8 comparisons, **When** viewed, **Then** accuracy is shown as "not enough history
   yet".
4. **Given** a large miss, **When** shown, **Then** the main causes (for example an unexpected expense or
   late salary) are listed from the actual transactions.

---

### Edge Cases

- **Card bills not yet generated**: the next bill is estimated from unbilled spends plus typical card
  spending to the statement date, paid on the expected due date from the usual paying account, marked
  estimated.
- **Card spending vs cash**: card purchases do not reduce bank balances until the card bill is paid; the
  forecast models the bill payment, not each purchase.
- **Autopay obligations from different accounts**: each outflow is projected on its paying account.
- **FD maturities**: projected as inflows to the payout account on maturity (unless auto-renewing).
- **Salary on a weekend or holiday**: projected on the expected date with a ±3-day window; no flag is
  raised for a negative balance inside that window unless it persists after.
- **No history** (new household): variable spend cannot be estimated; the forecast shows known items only
  and says that everyday spending is not included.
- **Obligation already paid early**: not projected again.
- **Loan ending, SIP ending, subscription cancelled**: removed from dates after the end.
- **Accounts held for someone else** (R-060): projected in full per account, and shown in totals per the
  responsibility view.
- **Foreign-currency accounts** (F02): projected in their own currency from their known items; INR
  totals use the latest available exchange rate held constant, stated as an assumption.

## Requirements *(mandatory)*

### Functional Requirements

**Forecast build**

- **FR-001**: System MUST project, for each liquid account (bank, cash, wallet) and in total, the balance
  for each day from today to 6 months ahead, and for each month from 6 to 12 months ahead, starting from
  the latest ledger balance with its as-of date; yearly items (premiums, property tax, fees, annual
  subscriptions) MUST appear in the month they fall, and ranges MUST widen with distance.
- **FR-002**: Expected inflows MUST include confirmed recurring income (salary and other recurring
  credits), owner-entered expected rent, deposit maturities and payouts, and owner-planned items;
  irregular income MUST NOT be assumed.
- **FR-003**: Expected outflows MUST include F05 EMIs (and card EMIs via F19), F19 card bills (billed
  amounts, and estimated next bills), F10 obligations including subscriptions and premiums, SIPs and
  other investment instalments, and an everyday-spending allowance.
- **FR-004**: The everyday-spending allowance MUST be estimated per category from the median of the last
  6 months of categorised spending, excluding obligations already projected and one-off outliers
  (listed for the owner), and MUST be spread across the month by historical pattern and across accounts
  by historical share.
- **FR-005**: Every projected item MUST show date, amount or range, account, source and whether it is
  exact or estimated.

**Labelling, assumptions, ranges**

- **FR-006**: All forecast outputs MUST be labelled as projections and be visually distinct from facts.
- **FR-007**: Each forecast MUST list its assumptions in plain language (starting balances and dates,
  income and obligation inputs with sources, spending method and period, items held constant) and MUST
  be reproducible: the same inputs MUST give identical results.
- **FR-008**: Projected balances MUST show a low-to-high range derived from the variation in historical
  everyday spending and estimated items.
- **FR-009**: The forecast MUST warn, naming the accounts, when its starting balances are stale (no
  reconciled statement covering the last 35 days) or incomplete.

**Flags**

- **FR-010**: System MUST flag each date on which a liquid account's projected balance falls below zero
  or below an owner-set minimum, naming the causing outflow and the shortfall, and listing other
  accounts with projected surplus on that date.
- **FR-010a**: For each flag, System MUST suggest the smallest transfer that clears it, from an account
  whose own projected balance stays at or above zero and its minimum for the rest of the horizon after the
  transfer, and the latest date by which to make it (allowing one working day for the transfer to
  arrive); suggestions MUST be labelled guidance, MUST NOT move money, and MUST say when no single account
  can cover the shortfall. Recording the actual transfer (F01/F02) clears the flag.
- **FR-011**: Flags within the next 30 days MUST raise a low-balance alert via F10, subject to the
  owner's channel preferences; flags MUST clear automatically when the projection no longer breaches.
- **FR-012**: Negative balances projected within a ±3-day window of an expected salary date MUST NOT be
  flagged unless they persist beyond the window.

**Outputs**

- **FR-013**: System MUST show headline projected balances and ranges at 30, 60, 90 days, 6 months and
  12 months.
- **FR-014**: System MUST show monthly disposable income for each projected month: expected income minus
  committed outflows (EMIs, card EMIs, rent paid, premiums, utilities and bills, subscriptions), with
  annual items shown in their month and as monthly equivalents; SIPs MUST be shown separately as planned
  investing.
- **FR-015**: System MUST show expected savings to the end of the current Indian financial year as actual
  savings to date plus projected savings for the remaining period, the two parts shown separately.
- **FR-016**: System MUST provide the six-month position — projected net worth, liquid money and loan
  outstanding — computed as current figures plus projected savings and F05 loan projections, holding
  investment values constant, with assumptions and range, to F07.
- **FR-017**: Late expected income MUST be shown as late (not received) and the forecast MUST show the
  effect if it does not arrive within 7 days.

**Scenarios**

- **FR-018**: The owner MUST be able to create named scenarios adding one-off or recurring inflows and
  outflows, pausing or changing recurring items, or changing income, and compare them with the base
  forecast by date and horizon; scenarios MUST never change the base forecast.
- **FR-019**: The owner MUST be able to add owner-planned items to the base forecast, labelled as such.

**Back-testing**

- **FR-020**: System MUST keep each forecast's projected 30-day total liquid balance and range, and when
  the date arrives compare it with the actual balance, recording the error.
- **FR-021**: System MUST show accuracy once at least 8 comparisons exist: typical error in rupees and
  percent, and the share of actuals within the projected range; below 8, "not enough history yet".

**General**

- **FR-022**: The forecast MUST refresh whenever relevant facts change (new postings, obligations,
  matches) and show when it was last computed.
- **FR-023**: Forecasting MUST NOT initiate any payment or transfer, and MUST NOT change any recorded
  fact (journal entries, balances, statements, schedules). The only records it may create outside its
  own plans are those the owner explicitly confirms, for example turning a proposed salary into a
  recurring item (Principle VI).
- **FR-024**: Forecasts and scenarios MUST be visible only to the owning household and isolated from
  every other household; forecast data MUST NOT be sent to external services.

### Key Entities *(include if feature involves data)*

- **Forecast run**: a computed forecast with its as-of time, inputs, assumptions, horizons and ranges.
- **Projected item**: an expected inflow or outflow (date, amount or range, account, source, exact or
  estimated).
- **Projected balance**: per account and total, per day, with range.
- **Balance flag**: a projected breach of zero or a minimum, with cause, shortfall and surplus accounts.
- **Spending estimate**: per category typical monthly amount, variation and excluded outliers.
- **Scenario**: a named set of planned changes compared with the base.
- **Planned item**: an owner-entered expected inflow or outflow, in the base or a scenario.
- **Accuracy record**: a past forecast's projected 30-day balance and range versus the actual.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Projected balances equal starting balance plus listed inflows minus listed outflows for
  every day in 100% of test cases, and recomputation from the same inputs is identical.
- **SC-002**: In replayed test history containing planted shortfalls (including the 03-Oct-2026 EMI
  bounce scenario), 100% of account-level negative balances are flagged at least 7 days ahead.
- **SC-003**: After 6 months of use, the actual 30-day liquid balance falls within the projected range in
  at least 75% of comparisons.
- **SC-004**: Disposable income, year-end savings and six-month position match hand-computed values from
  the stated inputs in 100% of test cases.
- **SC-005**: The owner can see the 30/60/90-day outlook and any flags within 10 seconds of opening the
  forecast.
- **SC-006**: 100% of forecast outputs carry a projection label and an assumptions link.
- **SC-007**: Scenario comparisons never alter the base forecast (verified in 100% of tests).
- **SC-008**: The forecast refreshes within 1 minute of a statement being posted.
- **SC-009**: Cross-household access attempts to forecasts are refused in 100% of automated isolation
  tests.

## Assumptions

- **Spending method**: per-category median of the last 6 months, excluding outliers above 3 times the
  category median, as a simple and explainable default; the range uses the spread of the same history.
- **Investments held constant**: no market return is assumed in the six-month position.
- **Rent before F22**: expected rent is owner-entered; F22 later provides it from tenancies.
- **Salary detection**: proposed from at least 3 recurring credits and confirmed by the owner before
  use.
- **Horizon (clarified 2026-11-28)**: daily detail up to 6 months, monthly up to 12 months; the
  financial-year-end savings figure uses the same projections.
- **Minimum balances**: none by default; the owner sets them per account (for example, to avoid bank
  minimum-balance charges).
- **Alerts** are delivered through F10; the forecast itself only raises them.
