# Feature Specification: Financial Health Score

**Feature Branch**: `013-financial-health-score` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F12", drawn from `docs/requirements/feature-catalogue.md` (F12),
`docs/requirements/requirements-register.md` and `.specify/memory/constitution.md`.

**Traces to**: R-011 (Financial Health Score: "Score financial stability based on savings, debt,
liquidity and investments"). Constitution Principle VI (primary: scores show components, weights and
inputs; unknown inputs marked unknown), I, II, V, XI.

**Depends on**: F07 Net worth dashboard (income, expenses, savings, assets, liquidity tiers), F05 Loans
and F19 Credit cards (EMIs), F06 Investments, F04 Categorisation (essential categories), F02 Accounts
(freshness); optional components read F16 Insurance, F20 Credit score and F08 Goals. **Feeds**: F07 (a score tile), F18 assistant. **Shares** the essential-spending definition
with F08's emergency-fund target.

**Cross-reference note**: the F-codes above are the feature-catalogue numbers. The repository's spec
directories number them differently: F02 Accounts = `002`, F04 Categorisation = `005`, F05 Loans =
`007`, F06 Investments = `009`, F07 Net worth dashboard = `010`, F08 Goals = `014`, F16 Insurance =
`018`, F19 Credit cards = `006`, F20 Credit score = `020`; this feature is `013` (catalogue F12).

## Overview

The health score is one number from 0 to 100 that summarises financial stability, built from four
transparent components the owner named: savings, debt, liquidity and investments. Each component shows
its input figures, the metric computed from them, how the metric maps to a component score, and its
weight. The owner can change the weights and the bands. Inputs that are unknown are shown as unknown —
never scored as zero — and the score says how much of it rests on known data. A monthly trend shows how
the score and each component have moved and why.

## Clarifications

### Session 2026-11-28

- Q: Which extra parts should the health score be able to include? → A: Insurance cover (F16),
  credit score (F20) and goal progress (F08), each optional with a weight the owner sets (0% by
  default), alongside the optional card-utilisation part.

## Scope boundaries

- **In scope**: the four components and their metrics; scoring bands; weights (editable); the overall
  score with completeness; component drill-down; monthly history and trend with change explanations;
  reproducibility; optional components for credit utilisation, insurance cover, credit score and goal
  progress (all weighted 0% by default; clarified 2026-11-28); factual "gap to next band" statements.
- **Out of scope**: advice on what to do (not provided — only factual gaps); forecasting (F11).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See my score and what it is made of (Priority: P1)

The owner sees a score — say 83 out of 100 — with its four components: savings (savings rate), debt
(share of income going to EMIs), liquidity (months of essential costs covered by available money) and
investments (share of assets that are investments). Each shows the metric, the component score, the
weight and the contribution to the total.

**Why this priority**: The owner's requirement (R-011) and Principle VI: a score must show components,
weights and inputs.

**Independent Test**: With seeded figures, confirm each metric, each component score from the default
bands, and the weighted total match hand computation, and that each component opens its inputs.

**Acceptance Scenarios**:

1. **Given** a 3-month average savings rate of 25%, **When** scored, **Then** the savings component is
   87.5 (between the 20% = 75 and 30% = 100 bands).
2. **Given** monthly EMIs (including card EMIs) of ₹49,115.00 against monthly income of ₹1,80,000.00,
   **When** scored, **Then** the debt-service ratio is 27.3% and the debt component 81.8.
3. **Given** money available now plus money accessible with notice of ₹3,54,000.00 and essential monthly
   costs (essential spending ₹60,000.00 + EMIs ₹49,115.00) of ₹1,09,115.00, **When** scored, **Then**
   liquidity is 3.24 months and the liquidity component 63.3.
4. **Given** investments of ₹10,86,000.00 within total assets of ₹14,90,000.00, **When** scored, **Then**
   the investment share is 72.9% and the investment component 100.
5. **Given** equal weights of 25% each, **When** the total is computed, **Then** the score is 83, and each
   component's contribution (score × weight) is shown and sums to the total.
6. **Given** any component, **When** the owner opens it, **Then** they see the input figures, their
   sources and as-of dates, and can drill down into them (via F07 and the ledger).

---

### User Story 2 - Unknown inputs are unknown, not zero (Priority: P1)

If an input is missing — no priced investments, no income recorded this quarter, a loan with unknown
EMI — that component is shown as unknown with the reason. The score is computed from the known
components with their weights scaled up, and it is labelled partial with the share of weight that is
known. If less than half the weight is known, no score is shown.

**Why this priority**: Principle VI and the catalogue note: unknown inputs are shown as unknown, not
scored as zero.

**Independent Test**: Remove the investment valuations so that component is unknown; confirm the score
is computed from the other three (78, partial, 75% known) with the reason shown; remove two more and
confirm no score is shown.

**Acceptance Scenarios**:

1. **Given** the investment component is unknown and the others are 87.5, 81.8 and 63.3 at 25% each,
   **When** scored, **Then** the score is 78 labelled "partial — 75% of weight known", with the missing
   component and reason listed.
2. **Given** less than 50% of the weight is known, **When** scored, **Then** no score is shown; the known
   components are still listed with what is missing.
3. **Given** stale inputs (an account not reconciled for over 35 days), **When** scored, **Then** the
   affected components are marked "based on out-of-date data" with the accounts named.
4. **Given** zero income in the period, **When** scored, **Then** savings rate and debt-service ratio are
   unknown (not applicable), not zero or infinite.

---

### User Story 3 - Change the weights and bands (Priority: P2)

The owner decides liquidity matters more right now and sets weights to savings 20%, debt 25%,
liquidity 35%, investments 20%. They can also change a component's bands (for example liquidity 100 at
9 months). The score recomputes immediately, and the settings used are shown with every score.

**Why this priority**: Catalogue note: weights can be edited; the owner's priorities differ from generic
defaults.

**Independent Test**: Change weights and one band; confirm the score recomputes from the same inputs as
expected, that weights must total 100%, and that "reset to defaults" restores the original values.

**Acceptance Scenarios**:

1. **Given** new weights summing to 100%, **When** saved, **Then** the score recomputes and shows the new
   weights.
2. **Given** weights that do not sum to 100%, **When** saving, **Then** the system refuses and shows the
   difference.
3. **Given** a changed band, **When** saved, **Then** the component's score mapping is shown with the new
   band, and the change is audited.
4. **Given** "reset to defaults", **When** chosen, **Then** default weights and bands are restored.
5. **Given** the optional credit-utilisation component, **When** the owner gives it a weight, **Then** it
   is included using overall card utilisation from F19 (lower is better).

---

### User Story 4 - See the trend and why it moved (Priority: P2)

The owner sees the score at each month-end over the past 12 months (and further back), with each
component's line, and for any month an explanation of the change: which components moved, by how much,
and the input changes behind them (for example "liquidity −8: available money fell ₹1,20,000 after the
FD was used for a down payment").

**Why this priority**: Catalogue note: a trend over time; a single score is less useful than its
direction.

**Independent Test**: For 12 months of data, confirm each month-end score equals a fresh computation for
that date with the settings in force, and that each month's change equals the sum of component
contributions' changes.

**Acceptance Scenarios**:

1. **Given** 12 months of history, **When** the trend is shown, **Then** month-end scores and component
   scores are charted and listed.
2. **Given** a month's change of −6, **When** explained, **Then** the change is split by component
   contribution, summing exactly to −6, each with its main input changes.
3. **Given** the owner changed weights in July, **When** viewing history, **Then** they can view past
   scores with the weights in force at the time or recomputed with current weights, and the view used is
   stated.
4. **Given** a past month, **When** recomputed, **Then** the result is identical to the score originally
   shown for that month with the same settings, unless facts for that period changed (flagged).

---

### User Story 5 - Know the gap to the next band (Priority: P3)

For each component, the owner sees a factual statement of what would move it to the next band — for
example "Liquidity reaches 6 months (score 100) with ₹3,00,690 more in available money" or "Debt reaches
the 20% band when EMIs fall by ₹13,115 a month". These are arithmetic facts, not recommendations.

**Why this priority**: Makes the score actionable without giving advice (Principle VI).

**Independent Test**: Confirm each gap statement equals the arithmetic difference between the current
input and the next band's threshold.

**Acceptance Scenarios**:

1. **Given** liquidity of 3.24 months with essential costs of ₹1,09,115.00, **When** the gap is shown,
   **Then** it states ₹3,00,690.00 more available money reaches 6 months.
2. **Given** a component already at 100, **When** shown, **Then** no gap is stated.
3. **Given** any gap statement, **When** shown, **Then** it contains no suggestion of how to close the gap
   (no product, payment or action suggested).

---

### Edge Cases

- **Negative net worth or negative savings rate**: savings rate below 0% scores 0; the metric is still
  shown with its actual negative value.
- **No EMIs**: debt-service ratio 0%, debt component 100.
- **No essential categories marked**: liquidity uses all expense categories, and says so.
- **Income spikes** (a bonus month): savings rate and debt ratio use 3-month averages to smooth single
  months; the averaging period is shown.
- **Assets not yet covered** (property, vehicles before F15/F22): investment share uses the assets the
  platform holds, and the component says which asset types are not covered.
- **Retirement schemes** (EPF, PPF, NPS): count as investments.
- **Pledged gold**: counts as an investment but not as available money.
- **Household versus member scope**: the score follows the dashboard's scope and ownership view.
- **Score exactly on a band boundary**: the band point's own score applies (bands are inclusive at
  their thresholds, so the metric sits in the band that starts there); the "next band" for a gap
  statement is the next threshold beyond it in the improving direction. Because scores interpolate
  linearly between points, the score itself has no jump at a boundary.

## Requirements *(mandatory)*

### Functional Requirements

**Components and metrics**

- **FR-001**: System MUST compute four components: Savings — savings rate (income − expenses) ÷ income,
  3-month average; Debt — debt-service ratio, monthly EMIs (loans and card EMIs, excluding card
  revolving balances) ÷ monthly income, 3-month average; Liquidity — months covered, (money available now
  + money accessible with notice, from F07 tiers) ÷ (monthly essential spending + monthly EMIs);
  Investments — investment share, investments (including retirement schemes and gold) at market value ÷
  total assets.
- **FR-002**: System MUST offer optional components, each weighted 0% by default and included once the
  owner gives it a weight: Credit utilisation (overall card utilisation from F19, lower is better);
  Insurance cover (F16: life cover as a share of the owner's life-cover target, and for each person,
  health cover as a share of the owner's health-cover target, averaged; unknown when no targets are
  set); Credit score (the latest bureau score from F20 for the member, with the report date; unknown
  when no report exists, and flagged when older than 12 months); Goal progress (F08: share of active
  goals on track or ahead; unknown when there are no active goals).
- **FR-003**: Essential spending MUST be the 6-month average of spending in categories marked essential;
  the owner MUST be able to mark categories essential (with a default marking from the category
  template), and the same definition MUST be available to F08.

**Scoring**

- **FR-004**: Each component MUST map its metric to a 0–100 score by bands with linear interpolation
  between band points. Default bands: Savings 0%→0, 10%→50, 20%→75, 30%+→100; Debt 20% or less→100,
  30%→75, 40%→50, 60%+→0; Liquidity 0→0, 1 month→20, 3 months→60, 6+ months→100; Investments 0%→0,
  10%→30, 25%→60, 50%+→100; Credit utilisation 10% or less→100, 30%→70, 50%→40, 90%+→0; Insurance
  cover 0%→0, 50%→50, 100%+→100; Credit score (300–900 scale; other bureau scales mapped proportionally)
  600 or less→0, 650→40, 700→60, 750→80, 800+→100; Goal progress 0%→0, 50%→50, 100%→100.
- **FR-005**: The overall score MUST be the weighted sum of component scores, rounded to a whole number
  for display, with default weights of 25% for each of the four main components.
- **FR-006**: Each component MUST show its inputs (with sources and as-of dates), metric, score, weight
  and contribution, and drill down to its inputs.

**Unknowns and quality**

- **FR-007**: A component whose inputs are unknown or not applicable MUST be shown as unknown with the
  reason and MUST NOT be scored as zero.
- **FR-008**: When some components are unknown, the score MUST be computed from known components with
  their weights scaled to 100% and labelled partial with the share of weight known; when less than 50% of
  weight is known, no score MUST be shown.
- **FR-009**: Components based on stale inputs (accounts not reconciled within 35 days) MUST be marked
  with the accounts named.

**Settings**

- **FR-010**: The owner MUST be able to edit weights (summing to 100%) and bands, and reset to defaults;
  changes MUST be audited and stored per household.
- **FR-011**: Every displayed score MUST state the weights and bands used.

**History**

- **FR-012**: System MUST compute the score at each month-end for the tracked history and show score and
  component trends.
- **FR-013**: For each period, System MUST explain the score change by component contribution, summing
  exactly to the change, with the main input changes.
- **FR-014**: Past scores MUST be viewable with the settings in force at the time or with current
  settings, stating which; recomputation with the same settings and facts MUST give identical results,
  and changed facts MUST be flagged.

**Gaps**

- **FR-015**: For each component below 100, System MUST state the arithmetic change in its input needed
  to reach the next band, without suggesting any action, product or payment.

**General**

- **FR-016**: The score MUST follow the dashboard's scope (household or member) and ownership view.
- **FR-017**: The score MUST be labelled as guidance computed from recorded data, not advice.
- **FR-018**: Scores and settings MUST be visible only to the owning household and isolated from every
  other household; score data MUST NOT be sent to external services.

### Key Entities *(include if feature involves data)*

- **Score settings**: weights and bands per component, per household, with change history.
- **Component result**: inputs (with sources and dates), metric, score, weight, contribution, status
  (known, unknown with reason, stale).
- **Health score**: overall score for a date and scope, completeness share, settings used.
- **Score change explanation**: per-period change split by component, with main input changes.
- **Essential category marking**: which categories count as essential spending (shared with F08).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Component and overall scores match hand computation from the same inputs and settings in
  100% of test cases.
- **SC-002**: 0 unknown inputs are scored as zero; 100% of unknown components show a reason.
- **SC-003**: Recomputing any past month with the same settings and facts gives identical scores in 100%
  of checks.
- **SC-004**: Monthly change explanations sum exactly to the score change in 100% of test months.
- **SC-005**: An owner can say which component most lowers their score, and why, within 30 seconds of
  opening the score, measured with at least 5 participants, 90% succeeding.
- **SC-006**: 100% of gap statements equal the arithmetic difference to the next band threshold and
  contain no action suggestion.
- **SC-007**: Cross-household access attempts to scores and settings are refused in 100% of automated
  isolation tests.

## Assumptions

- **Default bands** reflect common personal-finance guidelines (for example 6 months of essential costs
  as an emergency reserve, debt service below 30–40% of income); they are editable and presented as
  defaults, not as advice.
- **Income** for ratios (aligned with F07 clarification, 2026-11-28) is take-home income plus EPF and
  NPS contributions credited (employee and employer), from salary slips and statements, as in F07
  FR-014a.
- **3-month averages** smooth one-off months for savings and debt; liquidity and investment share use
  month-end positions.
- **Investment share denominator** is total assets the platform holds; once property and vehicles are
  tracked (F15/F22), they enter the denominator and the change is visible in the trend.
- **Monthly cadence**: the score is recorded at month-ends and shown live for the current month
  (labelled month-to-date).
