# Feature Specification: Financial Reports

**Feature Branch**: `011-financial-reports` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F17", drawn from `docs/requirements/feature-catalogue.md`
(F17), `docs/requirements/requirements-register.md` and `.specify/memory/constitution.md`.

**Traces to**: R-020 (Financial Reports: "Generate monthly, quarterly and annual financial
statements"), R-060 (responsibility and legal views), B-004 (INR reporting; Indian financial year).
Constitution Principles I and II (primary), V, VIII, X, XI.

**Numbering note**: feature numbers in this spec are catalogue numbers (F01–F22). The plan and tasks use
the `specs/NNN` directory numbers; `plan.md` has the mapping table.

**Depends on**: F01 Ledger core (accounts, trial balance, locked periods), F02 Accounts, F04
Categorisation, F05 Loans, F06 Investments, F19 Credit cards, F07 Net worth dashboard (the same
computed figures).

## Overview

Reports turn the ledger into formal personal financial statements: an income and expense statement
(profit and loss), a balance sheet (statement of net worth), a cash flow statement, and a trial
balance, for any calendar month, quarter or Indian financial year, with comparisons to earlier periods
and supporting schedules. Each report reconciles internally (the balance sheet balances, the cash flow
ties to the change in cash, the trial balance nets to zero), every figure traces to its transactions,
and reports for locked periods can be regenerated identically at any time. Reports export to Excel and
PDF. Correctness is proven by the reports' own reconciliation checks and by worked test cases, not
by comparison with the Phase A workbook (clarified 2026-11-28).

## Clarifications

### Session 2026-11-28

- Q: How should the owner's chartered accountant get at the reports? → A: All three ways: exported
  files the owner sends; a read-only chartered-accountant login limited to chosen periods and packs, with
  an expiry; and expiring, password-protected share links to a specific pack.
- Q: How should the reports be checked against the Phase A reference workbook? → A: Drop the
  comparison. Correctness is proven by the internal reconciliation checks and by worked test cases with
  known answers built from anonymised or synthetic data; the workbook is not needed.

## Scope boundaries

- **In scope**: profit and loss, balance sheet, cash flow statement, trial balance; supporting
  schedules (accounts, loans, cards, investments, receivables and payables, category detail); calendar
  month, quarter, financial year and custom periods; comparative columns; responsibility and legal
  views, household or member scope; drill-down; reproducibility and data-state stamping; export to
  XLSX and PDF; saved report history.
- **Out of scope (other features)**: tax computation and tax forms (F14); dashboards (F07);
  forecasts (F11); company books (never — personal finance only); GST reports (F21 deferred).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Income and expense statement for a period (Priority: P1)

The owner generates the income and expense statement for FY 2025-26: income by category (salary,
interest, dividends, rent, realised gains), expenses by category tree, with interest and fees shown
separately, net savings, and a comparison with the previous year.

**Why this priority**: The most-used statement — how much came in, where it went — and the base for
the others.

**Independent Test**: Generate the statement for a period with seeded categorised transactions and
confirm each line equals the sum of its category's posted entries, transfers and principal are
excluded, and net savings equals income minus expenses.

**Acceptance Scenarios**:

1. **Given** FY 2025-26, **When** the owner generates the income and expense statement, **Then** it
   shows income and expenses by category with subtotals by parent category, totals, and net savings,
   for 01-Apr-2025 to 31-Mar-2026.
2. **Given** transfers, card bill payments, loan principal and investment purchases in the period,
   **When** the statement is produced, **Then** none of them appear as income or expense.
3. **Given** a comparison column for FY 2024-25, **When** added, **Then** each line shows both years
   and the change in rupees and percent.
4. **Given** any line, **When** the owner drills down, **Then** they see the transactions that make it
   up.
5. **Given** uncategorised amounts in the period, **When** the statement is produced, **Then** they
   appear as an "Uncategorised" line, never omitted, with a warning on the report.

---

### User Story 2 - Balance sheet (statement of net worth) at a date (Priority: P1)

The owner produces a balance sheet as at 31-Mar-2026: assets (bank and cash, deposits, investments,
gold, receivables), liabilities (loans, cards, other payables) and net worth, with net worth movement
from the previous balance sheet date: opening net worth, plus net savings, plus change in investment
values, plus other movements, equals closing net worth.

**Why this priority**: "What do I own, what do I owe" as a formal, dated statement; needed for loan
applications and planning.

**Independent Test**: Produce balance sheets for two dates and confirm assets − liabilities = net worth
on each, and that the net-worth movement between them equals the period's net savings plus valuation
changes plus other movements exactly.

**Acceptance Scenarios**:

1. **Given** a date, **When** the balance sheet is produced, **Then** assets and liabilities are grouped
   by type with totals, and net worth equals assets minus liabilities exactly.
2. **Given** investments, **When** shown, **Then** they are at market value by default with cost in an
   adjacent column, each with valuation date; the owner can choose cost basis instead, and the report
   states the basis used.
3. **Given** the net-worth movement section, **When** produced, **Then** opening net worth + net savings
   (from the income and expense statement) + change in market value of investments + other movements =
   closing net worth, to the paisa.
4. **Given** items with unknown value, **When** the balance sheet is produced, **Then** they are listed
   in a note as excluded, and the report is marked incomplete.
5. **Given** the default view, **When** produced, **Then** figures use economic responsibility; the
   legal view can be chosen, and the report states which.

---

### User Story 3 - Cash flow statement (Priority: P1)

The owner sees where cash came from and went for a period: from day-to-day income and spending, from
investing (buying or selling investments and assets), and from borrowing and repaying (loan
disbursals, principal repaid, change in card balances), totalling to the change in cash and bank
balances.

**Why this priority**: Explains why the bank balance moved even when savings looked healthy; one of
the four statements named in the catalogue.

**Independent Test**: For a quarter, confirm operating + investing + financing flows equal closing
minus opening cash and bank balances exactly.

**Acceptance Scenarios**:

1. **Given** a quarter, **When** the cash flow statement is produced, **Then** it shows: day-to-day
   (income received and expenses paid in cash terms), investing (purchases, sales, maturities), and
   borrowing (disbursals, principal repaid, card balance change), with a total.
2. **Given** the statement, **When** checked, **Then** the total equals the change in cash, bank and
   wallet balances over the period exactly; any difference is a failure shown on the report, not hidden.
3. **Given** card purchases, **When** shown, **Then** the expense appears in day-to-day flows and the
   card bill payment as a borrowing flow, so the purchase is not counted twice.

---

### User Story 4 - Trial balance (Priority: P2)

The owner (or their chartered accountant) produces a trial balance at a date: every ledger account
with its debit or credit balance, totals that net to zero.

**Why this priority**: The accountant's check that the books are sound; mostly used to verify, less
often to read.

**Independent Test**: Produce a trial balance at a month-end and confirm totals are equal and each
account's balance equals its ledger balance.

**Acceptance Scenarios**:

1. **Given** a date, **When** the trial balance is produced, **Then** every ledger account with a
   non-zero balance is listed with debit or credit balance, and total debits equal total credits.
2. **Given** the owner chooses to include zero-balance accounts, **When** produced, **Then** they are
   listed too.

---

### User Story 5 - Monthly, quarterly and annual periods with comparisons (Priority: P1)

The owner chooses any calendar month, calendar quarter or Indian financial year (or a custom date
range) and optional comparison columns: previous period, same period last year, or a row per month
across a year.

**Why this priority**: R-020 asks for monthly, quarterly and annual statements; the Indian financial
year is required (B-004).

**Independent Test**: Generate the income and expense statement for Q3 FY 2026-27 (Oct–Dec) with a
month-by-month layout and confirm the three months sum to the quarter total.

**Acceptance Scenarios**:

1. **Given** "Q3 FY 2026-27", **When** chosen, **Then** the period is 01-Oct-2026 to 31-Dec-2026.
2. **Given** a monthly layout across FY 2025-26, **When** produced, **Then** each of the 12 months is a
   column and the total column equals the full-year statement.
3. **Given** a calendar-year choice, **When** produced, **Then** the period is January to December.
4. **Given** a period that includes the current incomplete month, **When** produced, **Then** the report
   states it is to-date and not final.

---

### User Story 6 - Export to Excel and PDF (Priority: P1)

The owner exports any report to Excel (with figures as numbers, one sheet per statement and schedule)
or PDF (formatted for printing, with the period, basis, view, generation time and data state on every
page). Exports require re-authentication.

**Why this priority**: Reports are shared with the chartered accountant, lenders and family; the
catalogue names XLSX and PDF exports.

**Independent Test**: Export the FY 2025-26 pack to XLSX and PDF; confirm the XLSX figures equal the
on-screen report exactly, totals are formulas or exact values that sum correctly, and the PDF carries
the required header and footer; confirm re-authentication was required and the export is audited.

**Acceptance Scenarios**:

1. **Given** a report, **When** exported to Excel, **Then** each statement and schedule is a sheet,
   amounts are numeric with two decimal places, and figures equal the on-screen report exactly.
2. **Given** a report, **When** exported to PDF, **Then** every page shows the report name, period,
   basis (market or cost), view (responsibility or legal), scope, generation time and data state
   (final or provisional).
3. **Given** any export, **When** requested, **Then** re-authentication is required, the export is
   recorded in the audit log, and the file is stored in the vault (F09) as a generated document.
4. **Given** account numbers in a report, **When** exported, **Then** they appear masked.
5. **Given** the owner chooses "annual pack", **When** exported, **Then** one file contains the income
   and expense statement, balance sheet, cash flow statement, trial balance and schedules for the year.

---

### User Story 7 - Locked periods regenerate identically (Priority: P2)

A report for a locked period (F01) is final: generating it again at any later time produces the same
figures. Reports for unlocked periods are marked provisional, and if facts change after a report was
saved, regenerating it shows what changed.

**Why this priority**: Catalogue note "reproducible for locked periods"; essential for trusting reports
shared with others.

**Independent Test**: Lock October, generate and save its report, post entries in November (including a
correction to October posted in November), regenerate October and confirm identical figures; for an
unlocked month, post a back-dated entry and confirm the regenerated report flags the difference.

**Acceptance Scenarios**:

1. **Given** a locked period, **When** its report is regenerated after later postings, **Then** every
   figure is identical to the earlier one and the report is marked final.
2. **Given** an unlocked period, **When** its report is generated, **Then** it is marked provisional.
3. **Given** a saved provisional report and later back-dated entries in its period, **When** regenerated,
   **Then** a comparison lists the changed lines and the entries that caused them.
4. **Given** valuations for a locked period, **When** regenerated, **Then** the same published prices
   (those available as of the original valuation date) are used.

---

### User Story 8 - Supporting schedules (Priority: P2)

Each report pack includes schedules: account balances list, loan schedule (outstanding, rate,
principal and interest paid in the period), card schedule (outstanding, EMI principal, charges),
investment schedule (holdings, cost, value, realised and unrealised gains), receivables and payables
(money owed to and by people and the company), and category detail.

**Why this priority**: The detail the accountant and the owner need behind the statements.

**Independent Test**: Generate schedules for FY 2025-26 and confirm each schedule's totals equal the
corresponding balance-sheet or income-statement lines.

**Acceptance Scenarios**:

1. **Given** the loan schedule, **When** produced, **Then** for each loan it shows opening and closing
   outstanding, principal and interest paid in the period, and rate at period end, totalling to the
   balance-sheet loan figures and income-statement interest.
2. **Given** the investment schedule, **When** produced, **Then** for each holding it shows units, cost,
   value with valuation date, realised gain in the period and unrealised gain at period end.
3. **Given** the card schedule, **When** produced, **Then** for each card it shows closing billed and
   unbilled amounts, EMI principal remaining and charges in the period by type.

---

### User Story 9 - Prove the reports with worked test cases (Priority: P2)

A set of worked test households (anonymised or synthetic), each with a full financial year of
transactions and hand-computed expected statements, is kept with the platform. Every report must
reproduce those expected figures exactly.

**Why this priority**: Replaces the dropped Phase A workbook comparison (clarified 2026-11-28) as the
check that reports are right, not just internally consistent.

**Independent Test**: Generate the annual pack for each worked test household and compare every
statement line with its expected value.

**Acceptance Scenarios**:

1. **Given** a worked test household with expected statements, **When** its annual pack is generated,
   **Then** every line of every statement and schedule matches the expected value to the paisa.

---

### Edge Cases

- **Periods before an account was tracked**: the report states which accounts start mid-period.
- **Opening balance entries** in a period: shown in "other movements" in the net-worth reconciliation,
  not as income.
- **Reversals spanning periods**: each entry appears in the period of its date; a correction posted in a
  later period does not change a locked period.
- **Refunds exceeding spending in a category**: shown as a negative expense line.
- **Members with no records in the period**: the report says "no activity" rather than producing empty
  pages.
- **Very long reports** (monthly columns with deep category trees): PDF paginates with repeated headers;
  Excel keeps one row per category.
- **Unknown values or stale prices**: listed in a notes section; the report is marked incomplete.
- **Company-related items**: reimbursements due from the company appear as receivables; salary and
  director remuneration as income; nothing from company books appears.
- **Export failure**: the owner is told and no partial file is stored.

## Requirements *(mandatory)*

### Functional Requirements

**Statements**

- **FR-001**: System MUST produce an income and expense statement for a period: income and expense by
  category hierarchy with subtotals, interest and fees identifiable, realised investment gains as
  income, and net savings; excluding transfers, card bill payments, loan principal and investment or
  asset purchases.
- **FR-002**: System MUST produce a balance sheet at a date: assets and liabilities by type, net worth,
  and a net-worth movement section (opening net worth + net savings + change in investment market value
  + other movements = closing net worth) that reconciles exactly.
- **FR-003**: The balance sheet MUST value investments at market value by default with cost shown
  alongside, offer cost basis as an alternative, and state the basis used.
- **FR-004**: System MUST produce a cash flow statement for a period with day-to-day, investing and
  borrowing sections whose total equals the change in cash, bank and wallet balances exactly; any
  difference MUST be shown on the report as a failure.
- **FR-005**: System MUST produce a trial balance at a date listing every ledger account's debit or
  credit balance (optionally including zero balances), with equal totals.
- **FR-006**: Uncategorised amounts MUST appear as their own line with a report warning; unknown values
  MUST be listed in a notes section and mark the report incomplete.

**Periods, comparisons, scope**

- **FR-007**: Reports MUST be available for any calendar month, calendar quarter, Indian financial-year
  quarter, Indian financial year (April–March), calendar year, or custom date range.
- **FR-008**: The owner MUST be able to add comparison columns (previous period, same period last year)
  with change in rupees and percent, or a month-by-month layout whose total equals the period report.
- **FR-009**: Reports MUST support economic-responsibility (default) and legal-ownership views, and
  household or member scope, and MUST state the view and scope on the report.
- **FR-010**: Every report figure MUST drill down to the transactions or valuations behind it.

**Schedules**

- **FR-011**: Report packs MUST include supporting schedules — account balances, loans, cards,
  investments, receivables and payables, and category detail — each totalling to the corresponding
  statement lines.

**Reproducibility**

- **FR-012**: Every report MUST be stamped with period, basis, view, scope, generation time and data
  state: final (all dates in locked periods) or provisional.
- **FR-013**: Regenerating a report for a locked period MUST produce identical figures, using only
  entries dated in the period and prices published on or before the original valuation dates.
- **FR-014**: System MUST let the owner save generated reports; regenerating a saved provisional report
  MUST show the lines that changed and the entries that caused the change.

**Export**

- **FR-015**: System MUST export any report or annual pack to Excel (one sheet per statement or schedule,
  numeric amounts with two decimals, figures identical to the on-screen report) and PDF (print-ready,
  with the report stamp on every page).
- **FR-016**: Exports MUST require re-authentication, write an audit record, store the exported file in
  the vault as a generated document, and mask account numbers.
- **FR-016a**: The owner MUST be able to invite a chartered accountant as a read-only guest: the guest
  signs in with strong authentication, sees and downloads only the report packs and tax summary packs
  (F14) for the periods the owner grants, cannot see anything else or change anything, and loses access
  at the expiry date the owner sets or when the owner revokes it. Every guest sign-in, view and download
  MUST be audited and visible to the owner.
- **FR-016b**: The owner MUST be able to create a share link to one generated pack: protected by a
  password the owner sets, expiring after a chosen time (default 7 days, at most 30), optionally limited
  to a number of downloads, revocable at any time, and pointing to a fixed copy of the pack as generated.
  The link MUST NOT contain any personal or financial data, and every access MUST be audited.
- **FR-017**: A failed export MUST leave no partial file and MUST be reported to the owner.

**Reference**

- **FR-018**: Report correctness MUST be proven by the internal reconciliation checks (FR-002, FR-004,
  FR-005) and by worked test households with hand-computed expected statements, which every report MUST
  reproduce exactly; no comparison with the Phase A workbook is required.

**Consistency and access**

- **FR-019**: Report figures MUST be computed from the same stored facts as the dashboard (F07); the
  same figure for the same date, view and scope MUST be identical in both.
- **FR-020**: Reports and exports MUST be visible only to authenticated members of the owning household
  (each member within their own scope, as in F07 FR-011a), to an invited guest within their grant, or
  through a valid share link, and isolated from every other household.

### Key Entities *(include if feature involves data)*

- **Report definition**: type (income and expense, balance sheet, cash flow, trial balance, schedule,
  annual pack), period, comparison, basis, view, scope.
- **Generated report**: the computed result with its stamp (generation time, data state, valuation
  dates) and optional saved copy.
- **Report difference**: lines that changed between a saved report and its regeneration, with causing
  entries.
- **Export**: an exported file (format, report, who, when), stored in the vault.
- **Guest grant**: a chartered-accountant guest's access (who, packs and periods granted, expiry,
  status) and its access log.
- **Share link**: a password-protected, expiring link to one fixed pack, with download limit, status and
  access log.
- **Worked test household**: an anonymised or synthetic household with a year of transactions and its
  hand-computed expected statements, used to prove reports.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In 100% of generated reports, the balance sheet balances, the net-worth movement
  reconciles, the cash flow total equals the change in cash, and the trial balance nets to zero.
- **SC-002**: Regenerating reports for locked periods yields identical figures in 100% of checks,
  including after later postings and price updates.
- **SC-003**: Excel exports equal the on-screen figures to the paisa in 100% of checks.
- **SC-004**: For every worked test household, 100% of statement and schedule lines match the expected
  values to the paisa.
- **SC-005**: The owner can generate and export the annual pack for a financial year in under 1 minute
  of their time, and the pack is produced in under 30 seconds for 5 years of history.
- **SC-006**: Report figures equal dashboard (F07) figures for the same date, view and scope in 100% of
  checks.
- **SC-007**: 100% of exports required re-authentication and have an audit record.
- **SC-007a**: In automated tests, guests and share links can reach only what was granted, 100% of
  attempts after expiry or revocation are refused, and 100% of guest and link accesses are audited.
- **SC-008**: Cross-household access attempts to reports and exports are refused in 100% of automated
  isolation tests.

## Assumptions

- **Personal statement conventions**: the "profit and loss" is presented as an income and expense
  statement and the balance sheet as a statement of net worth, using plain language with accounting
  terms available on drill-down.
- **Market value by default** on the balance sheet, because net worth is the owner's main measure;
  unrealised gains appear in the net-worth movement, not as income.
- **Cash flow classification**: day-to-day = income and expenses settled in cash, bank or wallets;
  investing = investments and asset purchases or sales; borrowing = loan disbursals, principal
  repayments and the change in card balances.
- **No workbook comparison (clarified 2026-11-28)**: the Phase A workbook is not used; worked test
  households replace it.
- **Scheduled reports** (for example a monthly pack generated automatically) are not in this version;
  the owner generates reports on demand.
- **Report language and currency**: English, INR, with Indian digit grouping (lakhs and crores).

## Amendment from F06 (Investment Portfolio)

F06 adds the income group "Investment gains" (category "Realised gain") beside "Investment income"
(Dividend, Interest, Distribution) and the expense category "Charges not capitalised". Reports treat
"Investment gains" separately from salary and other income and leave it out of the savings rate by
default, because a realised gain is a change in the form of wealth, not earned income. The owner can
include it with a switch.
