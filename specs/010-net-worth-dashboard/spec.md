# Feature Specification: Net Worth Dashboard

**Feature Branch**: `010-net-worth-dashboard` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F07", drawn from `docs/requirements/feature-catalogue.md` (F07
and its third-batch amendment), `docs/requirements/requirements-register.md` and
`.specify/memory/constitution.md`.

**Traces to**: R-005 (Net Worth Dashboard), R-023 (the five questions: what do I own, what do I owe,
how much money is available, how much am I saving, what is my position six months from now), R-001
(central control, easy to work with), R-060 (economic-responsibility default with a legal view).
Constitution Principles I, II and V (primary), VI, X, XI.

**Owner's sub-features (verbatim from the catalogue)**: total assets vs liabilities; current net
worth; monthly cash flow; income vs expenses; savings rate; net worth history and trends.

**Depends on**: F01 Ledger core, F02 Accounts, F19 Credit cards, F05 Loans, F06 Investments, F10
Obligations, F04 Categorisation (income and expense categories). **Later inputs**: F11 forecast (the
six-month question), F15 assets and F22 properties (their values), when built.

## Overview

The dashboard is the owner's home screen and the answer to the five questions in the constitution.
It shows what the household owns, what it owes, net worth, how much money is actually available after
upcoming dues, how much is being saved, and — once forecasting exists — the position six months
ahead, clearly labelled as a projection. Every number drills down to the accounts and transactions
behind it; every number states how current and how verified it is; anything unknown is listed, never
counted as zero. The same view can be produced for any past date and gives the same answer every time.

## Clarifications

### Session 2026-11-28

- Q: Should money deducted from salary into EPF and NPS (and the employer's contributions) count as
  income and savings in the savings rate? → A: Yes, counted accurately from the employer's salary
  slips and the EPF/EPS and NPS statements: contributions actually credited to EPF and NPS balances
  (employee and employer) count as income and savings; the employer's EPS (pension) contribution is shown
  separately, as it is not a withdrawable balance.
- Q: What should other household members see on their dashboard? → A: Their own view (accounts they
  hold or are responsible for, at their share); the owner can share household headline totals with chosen
  members, without drill-down into what they cannot otherwise see.

## Scope boundaries

- **In scope**: the five-question summary; assets and liabilities breakdown; net worth; liquidity
  ("available money"); monthly cash flow; income versus expenses; savings rate; net worth history and
  change explanation; drill-down; as-of dates, verification status and data-completeness indicators;
  past-date views; economic-responsibility and legal-ownership views, overall and per member.
- **Out of scope (other features)**: the forecast itself (F11 — this dashboard only shows its
  headline); formal financial statements and exports (F17); health score (F12); goals (F08);
  budgets (F04 has its own views).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See what I own, what I owe and my net worth (Priority: P1)

The owner opens the app and sees total assets, total liabilities and net worth, each broken down by
type: bank and cash, deposits, investments by class, gold, money owed to me; home loan, personal
loans, gold loan, card dues and EMIs, money I owe. Each figure shows its as-of date.

**Why this priority**: "What do I own? What do I owe?" are the first two constitution questions and
the core of R-005.

**Independent Test**: With seeded accounts, loans, cards and investments, confirm total assets,
liabilities and net worth equal hand-computed values from the same records, and every line opens the
underlying accounts.

**Acceptance Scenarios**:

1. **Given** bank and cash ₹2,40,000.00, FDs ₹1,14,000.00, investments ₹10,86,000.00 and receivables
   ₹50,000.00, and liabilities of home loan ₹31,85,000.00, card dues and EMIs ₹68,000.00 and a gold
   loan ₹1,50,000.00, **When** the dashboard opens, **Then** assets ₹14,90,000.00, liabilities
   ₹34,03,000.00 and net worth −₹19,13,000.00 are shown, each line broken down by type.
2. **Given** any figure, **When** the owner taps it, **Then** they see the accounts or holdings that
   make it up, and from each, the transactions behind it.
3. **Given** investment values from F06, **When** shown, **Then** assets use market value where known,
   with cost shown alongside, and each valuation's date is visible on drill-down.
4. **Given** the default view, **When** shown, **Then** figures use the owner's economic-responsibility
   shares (F02 rules), and items held in someone else's name are marked; switching to the legal view
   recomputes all figures on legal shares.
5. **Given** a household with two members, **When** the owner switches to a member or to the whole
   household, **Then** figures recompute for that scope.

---

### User Story 2 - Unknowns are listed, never treated as zero (Priority: P1)

Some items have no value: a holding with no price, a loan with unknown outstanding, an account with no
opening balance. The dashboard lists them in an "Unknown or incomplete" panel with the reason, and the
totals state that they exclude these items.

**Why this priority**: Principle I and the catalogue note: unknown items are listed rather than
treated as zero. Hiding them would make net worth look precise when it is not.

**Independent Test**: Add an account with unknown balance, an unpriced holding and a loan with unknown
outstanding; confirm all three appear in the panel with reasons, totals exclude them, and the total is
labelled incomplete.

**Acceptance Scenarios**:

1. **Given** an unpriced holding, **When** the dashboard shows assets, **Then** the holding is listed as
   "value unknown — no published price" and the asset total says "excludes 1 item".
2. **Given** a loan with unknown outstanding, **When** shown, **Then** it appears in the panel and the
   liabilities total is labelled incomplete.
3. **Given** the owner resolves an unknown (for example by importing a statement), **When** the
   dashboard refreshes, **Then** the item leaves the panel and joins the totals.
4. **Given** no unknown items, **When** shown, **Then** the panel says everything is valued.

---

### User Story 3 - Know how current and how proven each number is (Priority: P1)

Each headline shows how much of it is verified (reconciled to statements or source documents), derived
(computed from verified facts, such as units × published price), inferred (owner-entered, not yet confirmed by evidence), or estimated (owner valuations), and
which accounts have stale data — for example no statement for more than 35 days, or a missing month on
the coverage map.

**Why this priority**: The owner must be able to trust or question each figure (Principle II); stale or
unverified data must be visible.

**Independent Test**: With one account reconciled, one with a two-month gap and one owner-estimated
asset, confirm each headline's verified/derived/estimated split and the stale-data list.

**Acceptance Scenarios**:

1. **Given** net worth inputs of which ₹12,00,000.00 is verified, ₹2,40,000.00 derived and ₹50,000.00
   estimated (absolute values), **When** shown, **Then** the split is displayed for assets and
   liabilities.
2. **Given** an account whose last reconciled statement is 2 months old, **When** shown, **Then** it is
   listed under "data out of date" with its last statement date and a link to the coverage map (F02).
3. **Given** every account is reconciled for the last completed month, **When** shown, **Then** the
   dashboard shows "complete to 31-Oct-2026".

---

### User Story 4 - How much money is actually available (Priority: P1)

The owner sees money available now in three tiers — immediately available (bank, cash, wallets), 
accessible with notice or penalty (FDs, liquid funds), and locked (PPF, EPF, NPS, SGBs before
maturity) — and "available after dues": immediately available money minus known unpaid obligations in
the next 30 days (F10).

**Why this priority**: Constitution question 3 ("How much money is available?"); total assets overstates
what can be spent.

**Independent Test**: With ₹2,40,000 in bank and cash and ₹95,000 of known dues in 30 days, confirm
available after dues is ₹1,45,000, the dues list opens, and unknown-amount dues are noted.

**Acceptance Scenarios**:

1. **Given** immediately available ₹2,40,000.00 and known unpaid obligations of ₹95,000.00 due in the
   next 30 days, **When** shown, **Then** "available after dues" is ₹1,45,000.00, and tapping it lists
   the dues.
2. **Given** a due whose amount is unknown, **When** shown, **Then** the figure states it excludes that
   due and names it.
3. **Given** FDs and liquid funds, **When** shown, **Then** they appear under "accessible with notice or
   penalty", not in immediately available money.
4. **Given** card dues, **When** computing available money, **Then** billed card amounts due within 30
   days are included in dues (from F19), and unbilled spends are shown as a note.
5. **Given** an account held in someone else's name with the owner responsible, **When** in the default
   view, **Then** it counts in available money per responsibility share.

---

### User Story 5 - How much am I saving (Priority: P1)

For each month, the owner sees income, expenses, net savings and savings rate, with a 12-month trend,
plus where the savings went: invested, used to repay loan principal, or kept as cash.

**Why this priority**: Constitution question 4 and the owner's sub-features "monthly cash flow",
"income vs expenses" and "savings rate".

**Independent Test**: For a month with ₹1,80,000 income and ₹1,26,000 expenses, confirm savings
₹54,000, savings rate 30%, and the where-it-went split equals the month's net investments, principal
repaid and change in cash.

**Acceptance Scenarios**:

1. **Given** November income ₹1,80,000.00 and expenses ₹1,26,000.00, **When** shown, **Then** net
   savings is ₹54,000.00 and savings rate 30.0%.
2. **Given** transfers, card bill payments, loan principal and investment purchases in the month,
   **When** income and expenses are computed, **Then** none of them count as income or expense (B-002).
3. **Given** the month's savings, **When** "where it went" is shown, **Then** it lists net amount
   invested, loan principal repaid and change in cash balances, and any difference from net savings is
   shown and explained (for example uncategorised items or unreconciled accounts).
4. **Given** uncategorised amounts in the month, **When** shown, **Then** income, expenses and savings
   rate state they include uncategorised items and link to the F04 triage queue.
5. **Given** the current month in progress, **When** shown, **Then** it is labelled month-to-date and
   not compared as if complete.
6. **Given** a month with zero income, **When** shown, **Then** savings rate is shown as not applicable,
   not as a division result.

---

### User Story 6 - Net worth history and what changed (Priority: P2)

The owner sees net worth at each month-end over time, with assets and liabilities, and for any month a
plain explanation of the change: saved from income, investment value changes, debt repaid, and other
movements.

**Why this priority**: Owner sub-feature "net worth history and trends"; built on the P1 figures.

**Independent Test**: For 12 months of data, confirm each month-end net worth equals a fresh computation
for that date, and that each month's change equals the sum of its explained parts.

**Acceptance Scenarios**:

1. **Given** 12 months of records, **When** the owner opens history, **Then** month-end net worth,
   assets and liabilities are charted and listed.
2. **Given** October's change of +₹78,000.00, **When** explained, **Then** it is broken into net savings
   from income, change in investment market values, and other changes (for example asset revaluation
   or opening balances), summing exactly to ₹78,000.00.
3. **Given** a back-dated entry posted today for a past month, **When** history is viewed, **Then** that
   month's figures reflect it, and a "changed since last viewed" note marks months whose values moved.
4. **Given** months before the owner started tracking an account, **When** shown, **Then** history marks
   the period as incomplete rather than showing a false jump.

---

### User Story 7 - View the dashboard as of any past date (Priority: P2)

The owner picks a date — say 31-Mar-2026 — and the whole dashboard is shown as it stood on that date,
from the facts recorded for that date and the prices published on or before it. Viewing the same date
again gives the same answer, unless facts for that period were added or corrected, which is shown.

**Why this priority**: Catalogue note — historical snapshots are reproducible for any past date — and
the basis for F17 reports.

**Independent Test**: View 31-Mar-2026 twice with no changes between and confirm identical figures;
post a back-dated correction and confirm the figure changes and the change is flagged with the
correcting entry.

**Acceptance Scenarios**:

1. **Given** a past date, **When** selected, **Then** every tile recomputes as of that date, the date is
   shown prominently, and projections are hidden.
2. **Given** no changes to facts for the period, **When** the same date is viewed again, **Then** all
   figures are identical.
3. **Given** a locked period (F01), **When** viewed, **Then** its figures are marked as locked (final).

---

### User Story 8 - The six-month question (Priority: P3)

A tile answers "What is my financial position six months from now?" with the forecast net worth and
available money from F11, labelled as a projection with its assumptions and visually distinct from
facts. Until F11 exists, the tile says the forecast is not yet available.

**Why this priority**: Constitution question 5, but its content depends on F11.

**Independent Test**: Without F11, confirm the tile shows "not yet available"; with F11 data seeded,
confirm the projected figures, the label and the assumptions link.

**Acceptance Scenarios**:

1. **Given** no forecast available, **When** the dashboard opens, **Then** the tile states that the
   six-month projection is not yet available and why.
2. **Given** a forecast from F11, **When** shown, **Then** projected net worth and available money for
   six months ahead are shown in projection styling, with "projection" in the label and a link to the
   assumptions.

---

### Edge Cases

- **Negative net worth** (common with a home loan): shown plainly as negative, without alarming colour
  unless the owner chooses.
- **Card in credit**: counted as an asset (money owed to the owner), not a negative liability.
- **Pledged gold**: counted in assets and marked pledged; excluded from available money.
- **Reimbursements due from the company**: assets (receivables), not income, per the personal/company
  separation rule.
- **Assets not yet built into the platform** (vehicles, property before F15/F22): not shown; the
  dashboard notes which record types are not yet covered rather than implying completeness.
- **Stale prices**: the holding is valued at its latest price and flagged; if no price exists it moves
  to unknowns.
- **Months with refunds larger than spending in a category**: expenses can go down; the savings rate
  uses total income and total expenses.
- **Foreign-currency spends**: in INR as charged (F01 rule).
- **Foreign-currency accounts** (F02): included at their INR value using the dated exchange rate shown
  on drill-down; exchange-rate movements appear under other changes in the net-worth explanation;
  missing rates put the account in the unknown list.
- **Very large history** (5+ years): the trend remains readable by switching to quarterly or yearly
  points.
- **A member with no records**: their scope shows zeros where facts are zero, and "nothing recorded"
  rather than implying a net worth of zero.

## Requirements *(mandatory)*

### Functional Requirements

**Summary and five questions**

- **FR-001**: The dashboard MUST answer the five constitution questions — total owned, total owed (with
  net worth), money available, savings, and the six-month position — each traceable to its records.
- **FR-002**: The first four answers MUST be computed only from recorded facts and valuations; the
  fifth MUST come from F11 and be labelled a projection, visually distinct from facts, or shown as not
  yet available.

**Assets, liabilities, net worth**

- **FR-003**: System MUST compute total assets (bank, cash and wallets; deposits; investments by class
  at market value; gold and silver; receivables including loans given and reimbursements due; card
  credit balances; and any later-built asset types) and total liabilities (loans by type; card billed,
  unbilled and unbilled EMI principal; private loans taken; other payables), and net worth as assets
  minus liabilities, as of any date.
- **FR-004**: Investment assets MUST use market value where known, with cost shown alongside on
  drill-down, and each valuation's source and date available.
- **FR-005**: Every figure MUST drill down to the accounts or holdings that compose it, and from those to
  the transactions or valuations behind them.

**Unknowns, freshness, status**

- **FR-006**: Items with unknown value MUST be listed with the reason in an "unknown or incomplete"
  panel and excluded from totals, and every affected total MUST say it excludes them.
- **FR-007**: Each headline MUST show the split of its inputs by status: verified, derived, inferred
  (owner-entered, not yet confirmed by evidence) and estimated (owner valuation); every status counts
  in full in the headline (F01 FR-013a).
- **FR-008**: System MUST list accounts with stale data (no reconciled statement covering the last 35
  days, or a missing month on the F02 coverage map) and show the date up to which all accounts are
  complete.
- **FR-009**: The dashboard MUST state which record types are not yet covered by the platform, so totals
  are not mistaken for complete.

**Views and scope**

- **FR-010**: All figures MUST default to economic responsibility, with a legal-ownership view, and mark
  items held in someone else's name (F02 rules).
- **FR-011**: The owner MUST be able to scope the dashboard to the whole household or a single member.
- **FR-011a**: Every other member MUST see a dashboard of only the accounts they hold or are responsible
  for, at their share (F01 FR-040a). The owner MAY share household headline totals (net worth, assets,
  liabilities, savings and savings rate, available money) with chosen members; shared totals MUST NOT
  allow drill-down into accounts or transactions the member cannot otherwise see, and sharing can be
  withdrawn at any time; each share and withdrawal is audited.

**Available money**

- **FR-012**: System MUST show money in three tiers: immediately available (bank, cash, wallets);
  accessible with notice or penalty (deposits, liquid investments); locked (retirement schemes, SGBs
  before maturity, pledged gold).
- **FR-013**: System MUST show "available after dues" as immediately available money minus known unpaid
  obligations due in the next 30 days (F10, including billed card dues), listing the dues and naming any
  excluded unknown-amount dues.

**Income, expenses, savings, cash flow**

- **FR-014**: For each month and any chosen period, System MUST show income, expenses, net savings
  (income − expenses) and savings rate (net savings ÷ income), computed from the categorised ledger and
  excluding transfers, card payments, loan principal and investment purchases.
- **FR-014a**: Income for these figures MUST be take-home income plus payroll contributions actually
  credited to EPF and NPS (employee and employer), and those contributions MUST also count as savings;
  amounts MUST come from salary slips (stored in the vault and read as in F03) and EPF/NPS statements
  (F06), each with its source. The employer's EPS pension contribution MUST be shown separately and not
  counted as savings. A take-home-only savings rate MUST be shown alongside; if a month's slip or
  statement is missing, the contribution is unknown for that month and named, not assumed.
- **FR-015**: Savings rate MUST be shown as not applicable when income is zero; current-month figures
  MUST be labelled month-to-date.
- **FR-016**: System MUST show monthly cash flow: income, expenses, net savings, and where savings went
  (net invested, loan principal repaid, change in cash and bank balances), with any unexplained
  difference shown and explained.
- **FR-017**: Figures that include uncategorised items MUST say so and link to the F04 triage queue.
- **FR-018**: System MUST show a 12-month trend of income, expenses and savings rate.

**History and past dates**

- **FR-019**: System MUST show month-end net worth, assets and liabilities history for the full tracked
  period, switchable to quarterly or yearly points.
- **FR-020**: For each period, System MUST explain the change in net worth as net savings from income,
  change in investment market values, and other changes, summing exactly to the total change.
- **FR-021**: The whole dashboard MUST be viewable as of any past date, computed from facts with dates
  on or before it and prices published on or before it; repeated views of the same date MUST give
  identical results unless facts for that period changed, in which case the change MUST be flagged.
- **FR-022**: Periods before tracking of an account began MUST be marked incomplete in history.

**Usability and performance**

- **FR-023**: The dashboard MUST be usable on phone and desktop and understandable without accounting
  knowledge, with accounting detail one click away.
- **FR-024**: All dashboard figures MUST be computed from the stored facts; the dashboard MUST NOT keep a
  separately maintained copy of any figure (any stored snapshot must be reproducible from facts).

**Access**

- **FR-025**: Dashboard data MUST be visible only to authenticated members of the owning household and
  isolated from every other household.

### Key Entities *(include if feature involves data)*

- **Dashboard view**: a computed view for a scope (household or member), ownership basis
  (responsibility or legal) and as-of date; not a stored copy of facts.
- **Balance-sheet line**: an asset or liability type with amount, status split and as-of date, drilling
  to accounts and holdings.
- **Unknown item**: an item excluded from totals with its reason.
- **Freshness indicator**: per account, last reconciled date and coverage gaps; household "complete to"
  date.
- **Liquidity tier**: grouping of balances by availability, plus dues within 30 days.
- **Period cash-flow summary**: income, expenses, net savings, savings rate, and where savings went.
- **Net worth change explanation**: the parts of a period's net-worth change.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The owner can answer each of the first four constitution questions within 10 seconds of
  opening the app, measured with at least 5 participants, 90% succeeding first time.
- **SC-002**: Assets, liabilities, net worth, available money, income, expenses and savings rate match
  hand-computed values from the same records to the paisa in 100% of test cases.
- **SC-003**: 100% of dashboard figures drill down to their underlying transactions or valuations in at
  most 3 taps or clicks.
- **SC-004**: 0 items with unknown value are counted as zero in any total; 100% appear in the unknown
  panel.
- **SC-005**: Viewing any past date twice without intervening fact changes yields identical figures in
  100% of checks; changed periods are flagged in 100% of cases.
- **SC-006**: Each month's net-worth change explanation sums exactly to the change in 100% of test
  months.
- **SC-007**: The dashboard loads in under 3 seconds, and a past-date view in under 5 seconds, for a
  household with 5 years of history (about 20,000 transactions).
- **SC-008**: Projections are visually and textually distinguishable from facts in 100% of places they
  appear.
- **SC-009**: Cross-household access attempts to dashboard data are refused in 100% of automated
  isolation tests.

## Assumptions

- **Net worth default (confirmed 2026-11-28)**: economic-responsibility view by default with a legal
  view (R-060).
- **Savings definition (clarified 2026-11-28)**: savings = income (take-home plus EPF/NPS
  contributions credited, from salary slips and statements) − categorised expenses; investments and loan
  principal repayment are uses of savings, not expenses.
- **Available after dues**: uses a 30-day window and known amounts only; the full forward view is F11.
- **Staleness**: an account is stale if no reconciled statement covers the last 35 days (one statement
  cycle plus a few days).
- **Liquid investments**: liquid and overnight mutual funds count as accessible with notice; all other
  investments (including crypto, foreign holdings and P2P lending added in F06) count under investments
  and are not in available money.
- **Coverage notes**: record types not yet built (vehicles, property, insurance cash values) are named as
  not covered until their features exist.
- **Alerts**: the dashboard shows figures; any alerts come from F04 and F10.

## Amendment from F06 (Investment Portfolio)

F06 adds the income group "Investment gains" (category "Realised gain") beside "Investment income"
(Dividend, Interest, Distribution) and the expense category "Charges not capitalised". Reports treat
"Investment gains" separately from salary and other income and leave it out of the savings rate by
default, because a realised gain is a change in the form of wealth, not earned income. The owner can
include it with a switch.
