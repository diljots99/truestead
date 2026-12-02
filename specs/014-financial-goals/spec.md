# Feature Specification: Financial Goals

**Feature Branch**: `014-financial-goals` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F08", drawn from `docs/requirements/feature-catalogue.md` (F08
and its third-batch amendment), `docs/requirements/requirements-register.md` and
`.specify/memory/constitution.md`.

**Traces to**: R-010 (goals part of "Budget & Financial Goals"), R-033 (predict emergency-fund
completion date). Constitution Principle IV (primary: goals show progress from real balances, kept
separate from projections; every projection states its assumptions), I, II, VI, XI.

**Owner's sub-features (verbatim from the catalogue)**: wedding savings; emergency fund; vacation and
home goals; goal completion tracking; future savings projections.

**Depends on**: F02 Accounts (balances, deposits), F06 Investments (holding values), F07 (liquidity
tiers), F11 Forecast (disposable income), F12 (essential-spending definition), F05/F19 (EMIs).

## Overview

Goals turn savings into named targets: an emergency fund, wedding savings, a vacation, a home down
payment. Each goal is backed by real money — whole accounts or holdings linked to it, or an earmarked
part of an account's balance — so progress is always a fact computed from actual balances. Separately,
and clearly labelled, the system projects when each goal will be reached and what monthly amount would
reach it by its target date, stating every assumption. The emergency-fund target is computed from the
household's essential spending plus EMIs, using the Phase A method.

## Clarifications

### Session 2026-11-28

- Q: Who should goals belong to? → A: Household and personal goals, as with budgets: the owner
  creates household goals that any member can contribute to from their own accounts; each member can
  also have personal goals; members see a household goal's progress only if the owner shares it.
- Q: What growth should projections assume for investment-funded goals? → A: Editable default yearly
  rates per asset type (for example equity 10%, debt 7%, gold 6%), stated as assumptions, with a no-growth
  projection alongside.

## Scope boundaries

- **In scope**: goals with target amount and date; linking accounts, holdings and earmarked amounts;
  progress from real balances; contributions history; completion projections and required monthly
  amounts; the emergency-fund target method and completion date; optional inflation adjustment; goal
  completion, spending and archiving; a combined view of all goals against disposable income.
- **Out of scope**: moving money into goals (never — earmarks move nothing); investment advice on how to
  fund a goal; budgets (F04); retirement planning beyond what F06 shows.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Create a goal backed by real money (Priority: P1)

The owner creates "Wedding" with a target of ₹8,00,000 by 01-Dec-2027 and links money to it: the whole
of an SBI savings account opened for it, plus ₹1,00,000 earmarked from the HDFC savings account. The
goal shows ₹3,20,000 saved (40%), each source with its balance and date.

**Why this priority**: Goals are an explicit owner requirement and must be grounded in real balances
(Principle IV); everything else builds on a goal with sources.

**Independent Test**: Create a goal, link one account and one earmark, and confirm progress equals the
linked account's balance plus the earmark, with sources listed and the progress marked as fact.

**Acceptance Scenarios**:

1. **Given** an SBI savings account with ₹2,20,000.00 linked in full and ₹1,00,000.00 earmarked from HDFC
   savings, **When** the goal is shown, **Then** progress is ₹3,20,000.00 of ₹8,00,000.00 (40%), listing
   both sources with balances and as-of dates.
2. **Given** an earmark, **When** created, **Then** no money moves and no ledger entry is posted; the HDFC
   balance is unchanged, and its "free" (unearmarked) balance is shown as balance minus earmarks.
3. **Given** earmarks on an account exceeding its current balance (because the balance fell), **When**
   shown, **Then** the account is flagged as over-earmarked, and goal progress counts only what the
   balance can cover, applying the shortfall to the lowest-priority goals first.
4. **Given** a mutual fund holding linked to a goal, **When** shown, **Then** it counts at market value
   with the NAV date (F06), and cost is shown alongside.
5. **Given** an account already linked in full to one goal, **When** the owner tries to link it to
   another, **Then** the system refuses; it can be split by earmarks instead.
6. **Given** a goal with no sources linked, **When** shown, **Then** progress is ₹0.00 with "no money
   linked yet", not a projection.

---

### User Story 2 - Emergency fund with a computed target (Priority: P1)

The owner creates an emergency fund. The target is computed as 6 months (adjustable) of essential costs:
average monthly essential spending plus monthly EMIs. The system shows the method and inputs, links
money as for any goal, and projects the completion date.

**Why this priority**: Catalogue note (Phase A method) and R-033; the emergency fund protects every other
goal and was the gap behind the Phase A EMI bounce.

**Independent Test**: With essential spending of ₹60,000 a month and EMIs of ₹49,115, confirm the target
₹6,54,690 for 6 months, that it updates when inputs change, and that the completion date follows from the
contribution rate.

**Acceptance Scenarios**:

1. **Given** a 6-month average essential spending of ₹60,000.00 and monthly EMIs of ₹49,115.00, **When** the
   emergency fund is created with 6 months, **Then** the target is ₹6,54,690.00, with the method and inputs
   shown.
2. **Given** linked money of ₹2,14,000.00 (an FD of ₹1,14,000.00 and a ₹1,00,000.00 earmark), **When**
   shown, **Then** progress is 32.7%, and only money in the "available now" or "accessible with notice"
   tiers (F07) may be linked to the emergency fund.
3. **Given** average contributions of ₹20,000.00 a month over the last 6 months, **When** the completion
   date is projected, **Then** it is month 23 from now (about October 2028), labelled a projection,
   stating the contribution assumption and that the target may change.
4. **Given** EMIs or essential spending change, **When** the month closes, **Then** the target is
   recomputed, the change and its cause are shown, and the completion projection updates.
5. **Given** the owner prefers a fixed target, **When** they override the computed one, **Then** the
   override is used and the computed figure remains visible for comparison.

---

### User Story 3 - See projections: when will I get there, and what does it take? (Priority: P1)

For each goal, the owner sees two labelled projections: the expected completion date at the current
contribution rate, and the monthly contribution needed to reach the target by the target date. The goal
shows on track, ahead, or behind.

**Why this priority**: "Future savings projections" is an owner sub-feature; projections must state
assumptions (Principle IV).

**Independent Test**: For the wedding goal (₹4,80,000 to go in 12 months), confirm the required monthly
contribution of ₹40,000; with an actual rate of ₹30,000 a month, confirm "behind" and a completion month
after the target date.

**Acceptance Scenarios**:

1. **Given** ₹4,80,000.00 remaining and 12 months to the target date, **When** shown, **Then** the required
   monthly contribution is ₹40,000.00, labelled a projection.
2. **Given** an average actual contribution of ₹30,000.00 a month, **When** shown, **Then** the goal is
   "behind", with projected completion in month 16 (after the target date), and the assumption stated.
3. **Given** the owner sets a planned monthly contribution, **When** shown, **Then** projections use the
   planned amount, labelled as such, alongside the actual-rate projection.
4. **Given** investment-linked sources, **When** projected, **Then** each source grows at the default
   yearly rate for its asset type (or the owner's override for the goal), contractual rates are used for
   FDs and RDs, the rates used are stated, and a no-growth projection is shown alongside for comparison.
5. **Given** progress figures and projections, **When** shown together, **Then** facts and projections are
   visually and textually distinct.

---

### User Story 4 - Track contributions and completion (Priority: P2)

The owner sees each goal's contribution history (money added to linked accounts and earmark increases,
less withdrawals), month by month. When progress reaches the target, the goal is marked achieved. When the
money is spent (the wedding happens), the owner records it, links the actual expenses, and the goal is
archived with a summary of target versus saved versus spent.

**Why this priority**: "Goal completion tracking" is an owner sub-feature.

**Independent Test**: Add contributions over three months, reach the target, then record spending against
the goal; confirm the contribution history, the achieved date, and the archived summary.

**Acceptance Scenarios**:

1. **Given** transfers into a goal-linked account and earmark increases, **When** shown, **Then** each
   month's net contribution is listed, and interest or market gains on linked sources are shown separately
   from contributions.
2. **Given** progress reaches 100%, **When** it happens, **Then** the goal is marked achieved with the date,
   and the owner is notified in the app.
3. **Given** an achieved goal, **When** the owner records "spent" and links the expenses, **Then** the goal
   is archived with target, saved and spent amounts, and its earmarks are released.
4. **Given** a goal abandoned, **When** the owner closes it, **Then** its earmarks are released and it is
   archived as abandoned with its history.

---

### User Story 5 - Inflation-adjusted targets (Priority: P3)

For long goals, the owner can state the target in today's money and an inflation rate; the system shows
the future target at the target date.

**Why this priority**: Improves realism for home and education goals; optional.

**Independent Test**: Set a ₹2,00,000 vacation in today's money, 2 years out, at 6%; confirm a future
target of ₹2,24,720.

**Acceptance Scenarios**:

1. **Given** ₹2,00,000.00 in today's money, a target date 2 years ahead and 6% inflation, **When** shown,
   **Then** the future target is ₹2,24,720.00, with both figures and the rate stated.
2. **Given** no inflation set, **When** shown, **Then** the target is used as entered and the goal states
   that no inflation is assumed.

---

### User Story 6 - All goals against what I can afford (Priority: P3)

The owner sees all active goals together: total required monthly contributions compared with average
monthly disposable income after everyday spending (from F11 and F07), and goals in priority order.

**Why this priority**: Shows whether the goals fit together; factual, not advice.

**Independent Test**: With three goals requiring ₹40,000, ₹20,000 and ₹15,000 a month and ₹60,000 of
average monthly savings, confirm the overview states a ₹15,000 monthly gap and lists goals by priority.

**Acceptance Scenarios**:

1. **Given** required monthly contributions totalling ₹75,000.00 and average monthly savings of
   ₹60,000.00, **When** shown, **Then** the overview states the ₹15,000.00 difference as a fact, without
   suggesting which goal to cut.
2. **Given** goal priorities, **When** shown, **Then** goals are ordered by priority, and the owner can
   reorder them.

---

### Edge Cases

- **Goal target date in the past and not achieved**: shown as overdue with the remaining amount.
- **Linked account closed**: removed from the goal's sources from its closing date with a notice; history
  kept.
- **Linked holding sold**: proceeds are not automatically linked; the owner is asked whether the proceeds'
  account (or an earmark) should take its place.
- **Market fall reduces progress** below a previously reached level: shown as a fact; an achieved goal
  stays achieved but displays the current value.
- **Joint or other-holder accounts linked**: counted at the owner's responsibility share in the default
  view (F02 rules).
- **Pledged gold or locked money** linked to the emergency fund: refused, because the emergency fund only
  accepts available or accessible money.
- **Negative contribution months** (withdrawals): shown as negative contributions; projections use the
  average including them.
- **No contribution history**: completion date is "not projectable" until a planned contribution is set
  or 2 months of contributions exist.
- **Essential categories not marked**: the emergency-fund target uses all expense categories and says so
  (F12 rule).

## Requirements *(mandatory)*

### Functional Requirements

**Goals and sources**

- **FR-001**: System MUST let the owner create goals with name, type (emergency fund, wedding, vacation,
  home down payment, vehicle, education, custom), target amount, target date (optional for emergency
  fund), priority and notes.
- **FR-001a**: Goals MUST have a scope: household (created by the owner; any member may link or earmark
  money from accounts they hold or are responsible for, with their contribution shown) or personal
  (created by any member, funded only from their own accounts, visible to that member and the owner).
  Members MUST see a household goal's progress only when the owner shares it; a member always sees their
  own contributions to it.
- **FR-002**: Goals MUST be funded only by linked sources: whole accounts or holdings, or earmarked
  amounts of an account's balance; an account or holding MUST be linked in full to at most one goal.
- **FR-003**: Earmarks MUST NOT move money or post ledger entries; System MUST show each account's
  unearmarked balance, flag over-earmarked accounts, and when earmarks exceed the balance, reduce counted
  progress starting with the lowest-priority goals.
- **FR-004**: Goal progress MUST be computed only from current balances of linked sources (investments at
  market value with valuation date, cost shown alongside) and earmarked amounts, and MUST be shown as fact
  with source dates and statuses.
- **FR-005**: Sources MUST be counted at the owner's economic-responsibility share in the default view,
  with the legal view available (F02 rules).

**Emergency fund**

- **FR-006**: The emergency-fund target MUST default to 6 × (6-month average monthly essential spending +
  current monthly EMIs including card EMIs), using F12's essential-category definition, with the months
  multiple adjustable and a fixed-target override available; the method and inputs MUST be shown.
- **FR-007**: The computed target MUST be recalculated at each month-end, showing the change and its cause.
- **FR-008**: Only money in F07's "available now" and "accessible with notice" tiers MUST be linkable to the
  emergency fund.
- **FR-009**: System MUST project the emergency-fund completion date (R-033) as for other goals.

**Projections**

- **FR-010**: For each goal, System MUST show the projected completion date at the 6-month average actual
  contribution rate (and at the owner's planned contribution, if set), and the monthly contribution
  required to reach the target by the target date.
- **FR-011**: Projections MUST grow each investment-linked source at a default yearly rate for its asset
  type, editable by the owner per household and overridable per goal: equity 10%, hybrid 8.5%, debt 7%,
  gold and silver 6%, retirement schemes at their declared or recent rate, crypto 0%, cash and savings at
  the account's interest rate if recorded, otherwise 0%; contractual deposit rates MUST be used for FDs
  and RDs. Every projection MUST state the rates used and show a no-growth projection alongside.
- **FR-012**: Each goal MUST show a status of on track, ahead or behind, comparing projected completion
  with the target date. The status uses the projection that includes the stated growth assumptions (the
  no-growth projection is shown alongside): ahead means completion at least 1 month before the target
  month, on track means completion in the target month, behind means later or not reached. (Owner
  decision 2 Dec 2026, OQ-3.)
- **FR-013**: Progress (fact) and projections MUST be visually and textually distinct everywhere.
- **FR-014**: A goal without at least 2 months of contributions and without a planned contribution MUST
  show completion as not projectable.

**Contributions and completion**

- **FR-015**: System MUST show monthly net contributions per goal (inflows to linked accounts and earmark
  increases, less withdrawals and earmark decreases), with interest and market changes shown separately.
- **FR-016**: Goals MUST be marked achieved when progress reaches the target, with the date and an in-app
  notification.
- **FR-017**: The owner MUST be able to record a goal as spent (linking actual expenses) or abandoned; both
  release earmarks and archive the goal with target, saved and spent amounts and full history.

**Inflation and overview**

- **FR-018**: The owner MAY state a target in today's money with an inflation rate; System MUST show the
  future target at the target date and state the rate.
- **FR-019**: System MUST show all active goals with total required monthly contributions compared with
  average monthly savings (F07), ordered by owner-set priority, as facts without recommendations. The
  difference is stated against average monthly savings; average monthly disposable income (F11) is shown
  beside it as context, not as a second comparison.

**General**

- **FR-020**: Goal changes, links, earmarks and completions MUST write audit records.
- **FR-021**: Goals MUST NOT initiate any payment or transfer.
- **FR-022**: Goals MUST be visible only to the owning household (within each member's scope per
  FR-001a) and isolated from every other household.

### Key Entities *(include if feature involves data)*

- **Goal**: name, type, scope (household or personal to one member), sharing setting, target (fixed,
  computed, or today's money with inflation), target date, priority, status (active, achieved, spent,
  abandoned), planned contribution, expected return.
- **Goal source**: a whole account or holding linked to a goal.
- **Earmark**: an amount of an account's balance reserved for a goal, with history of changes.
- **Emergency-fund method**: months multiple, essential spending average, EMIs, and the computed target
  per month.
- **Goal projection**: completion date and required monthly contribution with stated assumptions.
- **Contribution record**: monthly net contribution per goal, separate from growth.
- **Goal outcome**: archived summary (target, saved, spent, dates).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Goal progress equals the sum of linked balances and earmarks to the paisa in 100% of test
  cases, and 0 earmarks ever create ledger entries.
- **SC-002**: The emergency-fund target matches the stated method and inputs in 100% of test months.
- **SC-003**: Completion dates and required contributions match hand computation from the stated
  assumptions in 100% of test cases.
- **SC-004**: 100% of projections are labelled and list their assumptions; 0 projections are presented
  as progress.
- **SC-005**: The owner can create a goal with a linked account and an earmark in under 2 minutes, measured
  with at least 5 participants, 90% succeeding first time.
- **SC-006**: Over-earmarked accounts are flagged in 100% of seeded cases.
- **SC-007**: Cross-household access attempts to goals are refused in 100% of automated isolation tests.

## Assumptions

- **Emergency-fund method (Phase A)**: essential spending plus EMIs, times 6 months by default; the
  multiple is adjustable.
- **Contribution rate**: projections use the 6-month average of actual net contributions, because it
  reflects behaviour rather than intention; a planned contribution is shown alongside when set.
- **Default growth rates (clarified 2026-11-28)**: per-asset-type default rates, editable and labelled
  assumptions, with a no-growth projection shown alongside; they are planning assumptions, not forecasts
  of market returns.
- **Earmarks are soft**: they reserve money on paper only; the bank balance remains fully usable, which is
  why over-earmarking is flagged rather than prevented.
- **Notifications**: goal achievements are in-app; other channels through F10 if the owner enables that
  alert type.
