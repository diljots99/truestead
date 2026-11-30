# Feature Specification: Tax Planner

**Feature Branch**: `016-tax-planner` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F14", drawn from `docs/requirements/feature-catalogue.md` (F14
and its third-batch amendment), `docs/requirements/requirements-register.md` and
`.specify/memory/constitution.md`.

**Traces to**: R-016 (Tax Planner: "Estimate income tax, deductions and tax liability"), R-040 (income
tax planner: old vs new tax regime). Constitution Principle VI (primary: tax estimates name the
assessment year, regime and sections, are labelled estimates, and the chartered accountant governs),
Principle II (facts from sources), X, XI; Scope of Records (personal versus company finance).

**Depends on**: F01 Ledger (categorised income and payments), F02 (deposit interest and TDS), F05 Loans
(home-loan interest and principal, interest certificates), F06 Investments (capital gains with lots and
holding periods, dividends, EPF/PPF/NPS contributions), F09 Vault (Form 16, AIS, 26AS, certificates),
F10 (advance-tax obligations), F11 (projected income for the rest of the year). **Feeds**: F13 (regime,
marginal rate, remaining deduction room).

## Overview

The tax planner estimates each household member's income tax for the current financial year under both
the old and the new regime, side by side, from facts already in the platform — salary from Form 16 and
payslip credits, interest, dividends, capital gains, rent received, and deductible payments such as
provident fund, insurance premiums, health insurance and home-loan interest. It tracks tax already paid
(TDS and advance tax) against the estimate, reminds of advance-tax instalments, and reconciles the
platform's figures with the tax department's Annual Information Statement (AIS). Every figure names the
assessment year, the regime and the sections applied, is labelled an estimate, and defers to the
chartered accountant. Tax rules are versioned per assessment year, so past estimates can be reproduced.

## Clarifications

### Session 2026-11-28

- Q: Who should prepare and approve each year's tax rules before the planner uses them? → A: The
  owner's assistant drafts them through the connector from official sources; the owner approves them
  before use; the chartered accountant may verify them, but that is optional because the CA may never use
  the software.
- Q: How should Form 16, salary slips, AIS/26AS and tax challans be read? → A: As in F03: built-in
  readers for standard Form 16, AIS and 26AS; assistant-built deterministic readers for everything else,
  saved only when totals tie out; optional AI reading with the owner's own key; manual entry remains.

## Scope boundaries

- **In scope**: per-person estimates for the current and previous financial year under old and new
  regimes; income heads (salary, house property, capital gains, other sources); deductions and exemptions
  by section; rebate, surcharge and cess per the rule set; TDS, advance tax and self-assessment tracking;
  advance-tax schedule and shortfall; Form 16, AIS and 26AS import and reconciliation; what-if inputs for
  deductions; a summary pack for the chartered accountant; versioned tax rules.
- **Out of scope**: filing returns or connecting to the tax portal for filing (never); business or
  professional income computation (only an owner-entered figure); GST (deferred, F21); company tax
  (company books are not kept here); clubbing of income between family members (flagged for the CA, not
  computed); tax advice beyond showing the effect of stated inputs.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Compare old and new regime for this year (Priority: P1)

The owner opens the tax planner for FY 2026-27 (AY 2027-28) and sees two columns — old regime and new
regime — each with gross total income by head, deductions and exemptions by section, taxable income, tax
before rebate, rebate, surcharge, cess and total estimated tax. The lower one is marked, with the
difference.

**Why this priority**: R-040 and R-016; the regime choice is the largest single tax decision a salaried
owner makes each year.

**Independent Test**: With seeded salary, interest, a home loan and 80C/80D payments, confirm both
columns equal the results of an independent computation using the same AY rule set, and that every line
names its section and source.

**Acceptance Scenarios**:

1. **Given** a member's facts for FY 2026-27, **When** the planner opens, **Then** both regimes are
   computed with the AY 2027-28 rule set, every line showing its section (for example "80C", "80D",
   "24(b)", "standard deduction", "87A rebate") and the facts behind it.
2. **Given** both results, **When** shown, **Then** the lower regime is marked with the difference in
   rupees, labelled "estimate — your chartered accountant's view governs".
3. **Given** a deduction available only under the old regime, **When** shown, **Then** it appears in the
   old-regime column and is shown as "not available" in the new-regime column.
4. **Given** the year is in progress, **When** shown, **Then** each figure is split into actual to date and
   projected for the remainder (from F11 and recurring items), with the projection labelled.
5. **Given** any figure, **When** the owner drills down, **Then** they see the transactions, documents or
   holdings it came from.

---

### User Story 2 - Income gathered from the platform's facts (Priority: P1)

Each income head is assembled from recorded facts: salary from Form 16 and salary credits (gross, exempt
allowances, standard deduction, professional tax), house property (self-occupied home-loan interest;
rent received for let-out property), capital gains (from F06 lots, by asset type and holding period),
and other sources (savings and deposit interest, dividends, SGB interest, other owner-entered income).

**Why this priority**: The estimate is only as good as its inputs; Principle II requires facts with
sources.

**Independent Test**: For a member with salary, FD interest, dividends, a fund redemption with gains and
SGB interest, confirm each head's total equals the platform's recorded facts for the FY, with the
capital-gains classification by holding period matching the rule set.

**Acceptance Scenarios**:

1. **Given** a Form 16 in the vault, **When** imported, **Then** gross salary, exempt allowances,
   standard deduction, professional tax and TDS are read and shown with the Form 16 as source; until it
   exists, salary is built from salary credits and the owner's entered gross, labelled provisional.
2. **Given** FD interest credited and accrued, savings interest and dividends in F02/F06, **When**
   assembled, **Then** they appear under other sources with their TDS.
3. **Given** realised gains in F06, **When** assembled, **Then** each gain is classified short- or
   long-term and by asset type using the rule set's holding periods and rates for its sale date, with the
   lots shown.
4. **Given** a self-occupied home loan, **When** assembled, **Then** interest paid in the FY (from F05,
   cross-checked against the lender's interest certificate) is applied under the house-property head
   within the rule set's limit for the old regime.
5. **Given** income from the owner's company (salary or director remuneration), **When** assembled,
   **Then** it is treated as salary; reimbursements from the company are not income (personal versus
   company rule).
6. **Given** a fact with no source (an owner-entered figure), **When** used, **Then** it is labelled
   owner-entered.

---

### User Story 3 - Deductions and remaining room (Priority: P1)

The owner sees each deduction section used under the old regime — 80C (EPF employee contribution, PPF,
ELSS, life insurance premiums, home-loan principal, tuition fees), 80CCD(1B) NPS, 80D health insurance,
80TTA/80TTB, 24(b), 80E and others in the rule set — with the amount claimed, the limit, and the room
remaining.

**Why this priority**: Deductions drive the regime comparison and are what the owner can still act on
before 31 March.

**Independent Test**: With EPF contributions, a PPF deposit, a life premium and home-loan principal,
confirm 80C totals, capping at the rule-set limit, and remaining room.

**Acceptance Scenarios**:

1. **Given** qualifying payments recorded in the ledger and F05/F06, **When** shown, **Then** each section
   lists its items, total, limit (from the rule set), amount allowed and remaining room.
2. **Given** qualifying items exceeding a section limit, **When** shown, **Then** the allowed amount is
   capped and the excess is shown as not deductible.
3. **Given** a payment the system cannot classify (for example a premium not marked as qualifying),
   **When** shown, **Then** it is listed as "possibly eligible — confirm" and not counted until confirmed.
4. **Given** remaining 80C room, **When** F13 asks, **Then** it is provided for the optimizer's principal
   deduction check.

---

### User Story 4 - Tax already paid and what is still due (Priority: P1)

The owner sees tax paid so far — TDS from salary, interest and dividends, advance tax and
self-assessment tax paid — against the estimated liability, and the remaining amount. The advance-tax
schedule shows each instalment's due date, the cumulative amount due by then, paid, and any shortfall.
Instalments become F10 obligations with reminders.

**Why this priority**: Missing advance tax causes interest charges; TDS tracking shows whether the owner
will owe or get a refund.

**Independent Test**: With TDS from salary and FD interest, and one advance-tax payment, confirm the
paid total, remaining liability, and per-instalment shortfall against the rule set's schedule.

**Acceptance Scenarios**:

1. **Given** TDS from Form 16, F02 interest and F06 dividends, **When** shown, **Then** TDS is listed by
   source and totalled.
2. **Given** an estimated liability above TDS by more than the rule set's advance-tax threshold, **When**
   shown, **Then** the advance-tax schedule lists due dates, cumulative percentages and amounts due, paid
   and shortfall.
3. **Given** an advance-tax instalment, **When** the schedule is created, **Then** an F10 obligation is
   created with reminders, and it is paid only when a matching tax payment transaction is matched.
4. **Given** tax payments recorded (challans), **When** matched, **Then** they count as paid with the
   challan stored in the vault.
5. **Given** a shortfall on a past instalment, **When** shown, **Then** it is flagged, and an estimate of
   interest for late payment is shown if the rule set defines it, labelled an estimate.
6. **Given** TDS exceeds the liability, **When** shown, **Then** the expected refund is shown, labelled an
   estimate.

---

### User Story 5 - Reconcile with AIS and 26AS (Priority: P2)

The owner downloads their AIS (and 26AS) and uploads it. The system compares every item the tax
department holds — salary, interest by bank, dividends, securities sales, TDS — with the platform's
facts, and lists matches and mismatches.

**Why this priority**: The tax department's view is what the return is checked against; mismatches cause
notices.

**Independent Test**: Upload an anonymised AIS with one interest item the platform lacks and one TDS
amount that differs; confirm both mismatches are listed with amounts and suggested places to look, and
that matched items are marked.

**Acceptance Scenarios**:

1. **Given** an AIS file, **When** uploaded, **Then** it is stored in the vault (password-protected files
   handled by F09) and its items are read.
2. **Given** each AIS item, **When** compared, **Then** it is marked matched, differs (both amounts shown)
   or missing from the platform; platform items missing from AIS are also listed.
3. **Given** a mismatch, **When** shown, **Then** the owner can mark it explained with a note, or link it to
   the platform fact after correcting the platform (through normal correction flows).
4. **Given** reconciliation results, **When** the summary pack is produced, **Then** unexplained mismatches
   are included for the chartered accountant.

---

### User Story 6 - What if I invest or claim more? (Priority: P2)

The owner tries inputs — ₹50,000 more in PPF, a ₹25,000 health premium for parents, ₹50,000 in NPS under
80CCD(1B) — and sees the effect on each regime's tax and on which regime is lower. The effect is shown as
arithmetic on the stated inputs, not as a suggestion to make the investment.

**Why this priority**: Helps decide before 31 March; builds on the comparison.

**Independent Test**: Add ₹50,000 of 80C in a what-if and confirm the old-regime tax falls by the amount
an independent computation gives, the new-regime tax is unchanged, and the base estimate is unaffected.

**Acceptance Scenarios**:

1. **Given** a what-if adding ₹50,000.00 to 80C with room remaining, **When** computed, **Then** the
   old-regime tax change is shown, the new-regime tax is unchanged, and whether the lower regime changes
   is stated.
2. **Given** a what-if exceeding a section's limit, **When** computed, **Then** only the amount within the
   limit has effect, and the excess is shown as no benefit.
3. **Given** any what-if, **When** shown, **Then** it is labelled a scenario and never alters the base
   estimate or records.

---

### User Story 7 - Summary pack for the chartered accountant (Priority: P2)

The owner exports a tax summary for the year: both regime computations, income by head with sources,
deductions with documents, capital-gains schedule with lots, TDS and advance-tax details, AIS
reconciliation and open questions. Export requires re-authentication.

**Why this priority**: The CA governs; giving them complete, sourced figures is the practical outcome.

**Independent Test**: Export the pack for FY 2025-26; confirm it contains every section, figures equal the
on-screen estimate, documents are referenced, and the export is audited.

**Acceptance Scenarios**:

1. **Given** a completed year, **When** exported (Excel and PDF), **Then** the pack contains all sections
   listed, each figure with its source reference, labelled "estimate prepared for review by a chartered
   accountant".
2. **Given** an export, **When** requested, **Then** re-authentication is required, the export is audited
   and stored in the vault, and PAN appears only masked unless the owner opts to include it in full.

---

### User Story 8 - Versioned tax rules (Priority: P2)

Tax slabs, rates, limits, rebates, surcharges, cess, holding periods, advance-tax dates and thresholds are
stored as a rule set per assessment year, approved by the owner before use (CA verification optional). Estimates always name the rule set and
version used, and re-running a past year with its rule set gives the same result.

**Why this priority**: Constitution requirement; tax rules change every budget and mid-year.

**Independent Test**: Compute FY 2025-26 with its rule set, publish a corrected rule-set version, and
confirm old estimates still show the version used and recompute identically with it, while a new
computation shows which version applies.

**Acceptance Scenarios**:

1. **Given** an estimate, **When** shown, **Then** it names the assessment year and rule-set version.
2. **Given** a new rule-set version for the same year, **When** published, **Then** existing saved
   estimates keep their version, and the owner is told the estimate can be refreshed with the new version
   and what changed.
3. **Given** a rule that changes mid-year (for example a capital-gains rate from a given date), **When**
   applied, **Then** transactions are taxed by the rule in force on their date as defined in the rule set.
4. **Given** no owner-approved rule set exists for a year, **When** the owner opens that year, **Then** no
   estimate is produced, the planner says why, and offers to have the assistant draft one.
5. **Given** a rule set approved by the owner but not verified by a CA, **When** an estimate is shown,
   **Then** it is labelled "rules approved by owner, not CA-verified".

---

### Edge Cases

- **Several household members**: each person is computed separately on income legally theirs; economic
  responsibility (R-060) does not move taxable income between people.
- **Joint holdings** (joint FD, joint home loan): income and deductions are split by legal shares as
  recorded; unknown shares make the affected items "needs confirmation".
- **Income from assets gifted to a spouse or minor** (clubbing): not computed; flagged for the CA where the
  platform can see it (assets with a spouse or minor as holder and the owner as funder).
- **Accrued but uncredited FD interest**: included per the owner's chosen basis (accrual or receipt),
  stated in the estimate.
- **Capital losses**: set off and carried forward per the rule set; carried-forward losses from previous
  years entered by the owner from their last return.
- **Mid-year job change**: two Form 16s combined; standard deduction applied once.
- **Rent paid without HRA** or HRA claims needing landlord PAN: the landlord PAN is stored protected and
  masked; missing PAN where required is flagged.
- **Foreign income or assets**: foreign holdings from F06 (and foreign-currency accounts from F02) are
  listed with the values and dates the rule set requires for foreign-asset reporting; tax on foreign
  income and any foreign tax credit are not computed and are flagged for the CA.
- **Senior-citizen or other age-based rules**: applied from the member's date of birth per the rule set.
- **No Form 16 yet**: salary from credits and owner-entered gross, labelled provisional.

## Requirements *(mandatory)*

### Functional Requirements

**Computation**

- **FR-001**: System MUST estimate income tax per household member for a financial year under both the old
  and new regimes, showing gross total income by head, exemptions and deductions by section, taxable
  income, tax, rebate, surcharge, cess and total, and marking the lower regime with the difference.
- **FR-002**: Every estimate MUST name the assessment year, regime, sections applied and rule-set version,
  and MUST be labelled an estimate whose final view rests with the owner's chartered accountant.
- **FR-003**: For the current year, figures MUST be split into actual to date and projected remainder (from
  F11 and recurring items), the projection labelled.
- **FR-004**: Income MUST be assessed per person on legal ownership shares; economic responsibility MUST NOT
  move taxable income between people; clubbing situations MUST be flagged, not computed.

**Income heads**

- **FR-005**: Salary MUST be taken from imported Form 16s (gross, exemptions, standard deduction,
  professional tax, TDS), or from salary credits and owner-entered gross when no Form 16 exists, labelled
  provisional.
- **FR-006**: House property MUST include self-occupied home-loan interest from F05 (cross-checked against
  interest certificates, differences flagged) and rent received for let-out property.
- **FR-007**: Capital gains MUST come from F06 realised gains with lots, classified by asset type and
  holding period, and taxed by the rule in force on each sale date; losses MUST be set off and carried
  forward per the rule set, with prior-year losses owner-entered.
- **FR-008**: Other sources MUST include savings and deposit interest (on the owner's chosen receipt or
  accrual basis), dividends, SGB interest and owner-entered other income.
- **FR-009**: Company reimbursements MUST NOT be income; salary and director remuneration from the owner's
  company MUST be salary.

**Deductions**

- **FR-010**: System MUST assemble deductions by section from recorded facts (EPF, PPF, ELSS, life
  premiums, home-loan principal and interest, tuition, NPS, health premiums, education-loan interest,
  savings interest and others defined in the rule set), showing items, totals, limits, allowed amounts and
  remaining room, and applying each only in the regimes where the rule set allows it.
- **FR-011**: Payments that may qualify but are not classified MUST be shown as "possibly eligible —
  confirm" and excluded until the owner confirms.
- **FR-012**: System MUST provide the regime, marginal rate and remaining room per section to F13.

**Taxes paid**

- **FR-013**: System MUST total TDS by source (Form 16, deposits, dividends, AIS), advance tax and
  self-assessment tax paid (from matched challan payments with challans in the vault), and show remaining
  liability or expected refund, labelled estimates.
- **FR-014**: When the rule set's advance-tax threshold is exceeded, System MUST show the advance-tax
  schedule (due dates, cumulative amounts due, paid, shortfall), create F10 obligations for instalments,
  and flag shortfalls with an interest estimate where the rule set defines one.

**AIS / 26AS**

- **FR-015**: System MUST import AIS and 26AS files into the vault and compare each item with platform
  facts, marking matched, differing (both amounts) or missing, and listing platform items absent from AIS.
- **FR-015a**: Tax documents MUST be read following F03's reader rules (F03 FR-009a–g): built-in readers
  for the standard Form 16 (Part A and Part B), AIS and 26AS; household readers for employer-specific Form
  16s, salary slips, tax payment challans and other formats, created and fixed by the owner's assistant
  through the connector, deterministic, versioned and saved only when the document's own totals tie out;
  optional AI reading with the owner's own key, whose results must tie out and be reviewed by the owner;
  manual entry always available.
- **FR-016**: The owner MUST be able to mark mismatches explained with a note; unexplained mismatches MUST
  appear in the summary pack.

**What-if and export**

- **FR-017**: System MUST let the owner add hypothetical deductions or income and see the effect on each
  regime and on the lower regime, labelled as scenarios that never change the base estimate or records,
  and without suggesting any investment.
- **FR-018**: System MUST export a summary pack (Excel and PDF) with both computations, income by head with
  sources, deductions with documents, capital-gains schedule, taxes paid, AIS reconciliation and open
  questions; export MUST require re-authentication, be audited, be stored in the vault, and mask PAN unless
  the owner opts in.

**Rules**

- **FR-019**: Tax rules (slabs, rates, limits, rebates, surcharge, cess, holding periods, advance-tax dates
  and thresholds, deduction availability per regime, effective dates) MUST be shared reference data,
  versioned per assessment year; estimates MUST record the version used and reproduce identically with it.
- **FR-019a**: A rule set MUST be drafted (by the owner's assistant through the connector, or entered by
  the owner), with a link to the official source for every rule; the platform MUST check it against
  worked examples for that year before it can be approved; it MUST be approved by the owner before any
  estimate uses it. Verification by a chartered accountant MAY be recorded (who, when, which version) but
  MUST NOT be required. Every estimate MUST show whether its rule set is owner-approved only or also
  CA-verified. Drafts, approvals and verifications MUST be versioned and audited.
- **FR-020**: When a new rule-set version is published, saved estimates MUST keep their version and the
  owner MUST be told a refresh is available and what changed; years without an owner-approved rule set
  MUST NOT be estimated.

**General**

- **FR-021**: System MUST NOT file returns, pay taxes or connect to the tax portal to submit anything.
- **FR-022**: PAN and landlord PAN MUST be stored protected and shown masked.
- **FR-023**: Tax data MUST be visible only to the owning household and isolated from every other
  household, and MUST NOT be sent to external services.

### Key Entities *(include if feature involves data)*

- **Tax rule set**: shared, versioned rules for an assessment year (with effective dates within the year).
- **Tax profile**: per member — date of birth, residential status, PAN (protected), chosen accrual or
  receipt basis, carried-forward losses.
- **Tax estimate**: per member, year, regime and rule-set version — heads, deductions, tax computation,
  actual/projected split.
- **Deduction item**: a qualifying payment with section, status (confirmed or possibly eligible) and source.
- **Tax payment**: TDS item, advance-tax or self-assessment payment with challan and source.
- **Advance-tax schedule**: instalments with due dates, amounts due and paid, and linked obligations.
- **AIS item**: an item read from AIS/26AS with match status, linked platform fact and note.
- **What-if scenario**: hypothetical inputs and resulting estimates.
- **Summary pack**: an exported set of computations and schedules.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For a set of test profiles, both regime computations match an independent computation with
  the same rule set to the rupee in 100% of cases, verified for at least one year by a chartered
  accountant.
- **SC-002**: 100% of estimates display the assessment year, regime, sections and rule-set version and the
  estimate label.
- **SC-003**: Re-running a past year with its recorded rule-set version reproduces identical results in
  100% of checks.
- **SC-004**: In a seeded AIS with planted differences, 100% of mismatches (missing and differing items)
  are listed.
- **SC-005**: The owner can see which regime is lower for the current year, and by how much, within 15
  seconds of opening the planner.
- **SC-006**: 100% of advance-tax instalments due under the rule set appear as F10 obligations with
  reminders.
- **SC-007**: The summary pack for a year is produced in under 1 minute and its figures equal the on-screen
  estimates in 100% of checks.
- **SC-008**: Cross-household access attempts to tax data are refused in 100% of automated isolation tests.

## Assumptions

- **Rule maintenance (clarified 2026-11-28)**: the owner's assistant drafts each year's rule set from
  official sources, the owner approves it, and CA verification is optional; this spec deliberately does
  not fix any slab, rate or limit.
- **Residents only**: members are assumed to be resident individuals; other statuses are flagged.
- **Interest basis**: receipt basis by default for deposit interest, switchable to accrual.
- **AIS access**: the owner downloads AIS/26AS from the tax portal and uploads it; the platform does not log
  in to the portal.
- **Tax document readers (clarified 2026-11-28)**: built-in readers for standard Form 16, AIS and 26AS;
  employer-specific formats, salary slips and challans via assistant-built readers as in F03.
- **Business income**: only an owner-entered figure, with no computation.
