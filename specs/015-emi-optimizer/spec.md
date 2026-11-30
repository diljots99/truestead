# Feature Specification: EMI Optimizer

**Feature Branch**: `015-emi-optimizer` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F13", drawn from `docs/requirements/feature-catalogue.md` (F13),
`docs/requirements/requirements-register.md` and `.specify/memory/constitution.md`.

**Traces to**: R-013 (EMI Optimizer: "Recommend which loan to prepay first"). Constitution Principle VI
(primary: recommendations state assumptions and trade-offs — liquidity and the emergency reserve,
prepayment charges, tax effects and opportunity cost — and are reproducible; no action without the
owner), I, II, XI.

**Depends on**: F05 Loans (outstanding, rates, schedules, charge rules, part-payment calculator), F19
Credit cards (card EMIs and revolving balances), F08 Goals (emergency-fund target), F07 (liquidity tiers),
F11 Forecast (cash-flow safety), F14 Tax planner (regime and marginal rate; owner-entered until F14
exists).

## Overview

When the owner has spare money, the optimizer answers "which loan should I prepay first, and how much
can I safely prepay?". It works out how much can be prepaid without touching the emergency reserve or
causing a projected shortfall, computes each loan's true cost after tax benefits and prepayment charges,
and compares strategies — highest effective rate first (avalanche), smallest balance first (snowball),
and the owner's own order — showing interest saved and new payoff dates for each. Every recommendation
lists its assumptions and trade-offs, including what the money might earn elsewhere. Nothing is paid
or changed: the owner acts, and F05 records what actually happened.

## Clarifications

### Session 2026-11-28

- Q: What should the optimizer aim for when recommending which loan to prepay? → A: Consider all
  objectives and help the owner build their own strategy: every strategy is scored on interest saved,
  monthly EMI freed, loans closed and debt-free date, and liquidity kept; the owner ranks what matters
  to them, the optimizer proposes a strategy to match, the owner can adjust it, and save it as a plan
  whose progress is tracked.
- Q: What alternative return should be assumed when the owner does not enter one? → A: F08's default
  growth rates for where the money currently sits, after tax at the owner's marginal rate; overridable
  per analysis.

## Scope boundaries

- **In scope**: safe prepayment capacity; effective cost per loan (rate, tax effect, charges,
  restrictions); strategies and their comparison; lump-sum and monthly-extra modes; reduce-EMI versus
  reduce-tenure per loan; opportunity-cost comparison; ranked recommendation with trade-offs; saved and
  reproducible analyses.
- **Out of scope**: making the prepayment (never); tax computation itself (F14 provides regime and
  rates); investment recommendations (the alternative return is an owner input, not advice); loan
  refinancing offers.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - How much can I safely prepay? (Priority: P1)

Before choosing a loan, the owner sees safe prepayment capacity: money available now and accessible with
notice, minus the emergency-fund target, minus known dues in the next 30 days, further limited so the
90-day forecast never falls below zero or any minimum balance.

**Why this priority**: The constitution requires that recommendations protect liquidity and the
emergency reserve; prepaying into a shortfall caused the kind of bounce Phase A found.

**Independent Test**: With available and accessible money of ₹9,50,000, an emergency target of
₹6,54,690 and ₹95,000 of dues in 30 days, confirm capacity of ₹2,00,310; add a forecast dip and confirm
capacity is reduced to keep the projection non-negative.

**Acceptance Scenarios**:

1. **Given** available and accessible money ₹9,50,000.00, emergency-fund target ₹6,54,690.00 and known
   dues of ₹95,000.00 in 30 days, **When** capacity is computed, **Then** it is ₹2,00,310.00, with each
   part shown.
2. **Given** the 90-day forecast's low path would fall below zero on some date if ₹2,00,310.00 were
   prepaid today, **When** capacity is computed, **Then** capacity is reduced to the largest amount that
   keeps every account non-negative (and above any minimum) on the low path, and the limiting date is
   shown.
3. **Given** no emergency fund goal exists, **When** capacity is computed, **Then** the emergency target
   is computed by the F08 method and shown as used, and the owner is told to confirm it.
4. **Given** capacity of zero or less, **When** shown, **Then** the optimizer says no prepayment is
   possible without reducing the emergency reserve, and shows by how much.
5. **Given** the owner enters an amount larger than capacity, **When** analysed, **Then** the analysis runs
   but clearly states how far the emergency reserve or forecast would be breached.

---

### User Story 2 - See each loan's true cost (Priority: P1)

The optimizer lists every loan and card balance with its nominal rate, its effective rate after tax
benefits, any prepayment charge (with GST), restrictions (lock-in, minimum amount, prepayments per year,
fixed-rate penalties), and the interest saved per ₹1 prepaid over the remaining tenure, net of charges.

**Why this priority**: The ranking depends on true cost, not the headline rate; tax effects and charges
are mandatory considerations (Principle VI).

**Independent Test**: With a home loan at 8.5% (old regime, 30% marginal rate, interest within the
deduction limit), a personal loan at 13.5% with a 2% + GST charge, a card EMI at 15% and a gold loan at
9%, confirm effective rates of 5.95%, 13.5%, 15% and 9%, the charges, and the net saving per ₹1.

**Acceptance Scenarios**:

1. **Given** a self-occupied home loan at 8.50% whose interest stays within the annual deduction limit
   under the old regime at a 30% marginal rate, **When** shown, **Then** its effective rate is 5.95%, with
   the tax assumption stated.
2. **Given** the home loan's annual interest exceeds the deduction limit, **When** shown, **Then** the
   effective rate applies the tax benefit only to the interest within the limit, and a prepayment that
   lowers interest only above the limit is shown at the full 8.50% cost.
3. **Given** the new tax regime, **When** shown, **Then** no interest deduction is applied to a
   self-occupied home loan and the effective rate equals the nominal rate.
4. **Given** a personal loan with a 2% prepayment charge plus 18% GST, **When** shown, **Then** the charge
   of 2.36% of the prepaid amount is subtracted from the interest saved.
5. **Given** a loan within a lock-in period or below its minimum prepayment amount, **When** shown,
   **Then** it is marked not eligible with the reason and date eligibility begins.
6. **Given** a credit-card revolving balance (not an EMI), **When** present, **Then** it is listed with
   its interest rate as a candidate, normally ranking first.
7. **Given** a zero-interest private loan, **When** shown, **Then** its effective rate is 0% and it ranks
   last on cost.

---

### User Story 3 - Which loan first? Compare strategies (Priority: P1)

For a chosen amount (default: safe capacity), the owner sees three strategies side by side — avalanche
(highest effective cost first), snowball (smallest balance first), and their own order — each showing how
the money is allocated, total interest saved, each loan's new payoff date, total debt-free date, and the
change in monthly EMIs. Every strategy is scored on interest saved, monthly EMI freed, loans closed,
debt-free date and liquidity kept; the owner ranks what matters, the optimizer proposes a strategy that
fits, and the owner can adjust it and save it as a plan.

**Why this priority**: The owner's requirement (R-013) itself.

**Independent Test**: For four loans and ₹2,00,000, confirm avalanche allocates to the highest net-cost
eligible loan first, that interest saved and payoff dates match the F05 part-payment calculator for each
allocation, that the best strategy for each objective is marked, and that changing the owner's ranking
changes the proposed strategy accordingly.

**Acceptance Scenarios**:

1. **Given** ₹2,00,000.00 and four eligible loans, **When** strategies are compared, **Then** each strategy
   shows allocation per loan, interest saved, new payoff dates and debt-free date.
2. **Given** avalanche, **When** allocating, **Then** money goes to the loan with the highest net saving per
   ₹1 until it is closed or a restriction stops it, then to the next.
3. **Given** snowball, **When** allocating, **Then** money goes to the smallest outstanding balance first,
   and the number of loans closed is shown as its benefit.
4. **Given** the owner ranks "lower monthly EMIs soonest" first, **When** the proposal is shown, **Then** it
   names the strategy and first loan that free the most monthly EMI soonest, states what it gives up on
   interest saved and debt-free date compared with the best strategy for those objectives, and lists the
   assumptions and trade-offs.
4a. **Given** a proposed strategy, **When** the owner moves ₹50,000.00 from one loan to another, **Then**
   every objective's figures update immediately, and the owner can save it as a plan whose progress is
   tracked as prepayments are recorded in F05.
5. **Given** the same inputs, **When** the analysis is rerun, **Then** results are identical.
6. **Given** the figures for any single loan, **When** checked, **Then** they equal the F05 part-payment
   calculator's figures for that loan and amount.

---

### User Story 4 - Reduce EMI or reduce tenure? (Priority: P2)

For the chosen loan, the owner sees both options: keeping the EMI and shortening the tenure (more
interest saved), or keeping the tenure and lowering the EMI (more monthly cash flow), with the effect on
disposable income (F11) and the health score's debt component (F12).

**Why this priority**: The choice changes both savings and monthly comfort; Principle VI asks for
trade-offs.

**Independent Test**: For one allocation, confirm both options' interest saved, new EMI or end date, and
the change in monthly disposable income.

**Acceptance Scenarios**:

1. **Given** a prepayment to the personal loan, **When** both options are shown, **Then** reduce-tenure
   shows the larger interest saving and the new end date, and reduce-EMI shows the new EMI and the monthly
   disposable income increase.
2. **Given** the lender does not allow one of the options, **When** recorded in F05, **Then** only the
   allowed option is shown, with a note.

---

### User Story 5 - Opportunity cost (Priority: P2)

By default the optimizer assumes the money would otherwise earn F08's default rate for where it sits,
after tax; the owner may instead enter their own figure (for example an FD at
7.25% taxed at 30%, i.e. 5.08% after tax). The optimizer compares each loan's effective cost with this
alternative and states where prepaying saves less than the alternative is assumed to earn.

**Why this priority**: Opportunity cost is a mandated trade-off (Principle VI); the home loan's low
effective rate often makes this the deciding factor.

**Independent Test**: With an alternative of 5.08% after tax, confirm the home loan at 5.95% effective is
shown as saving 0.87% more than the alternative, and that at an alternative of 6.5% the statement reverses.

**Acceptance Scenarios**:

1. **Given** an alternative after-tax return of 5.08%, **When** compared with the home loan's 5.95%
   effective cost, **Then** the optimizer states that prepaying saves 0.87 percentage points more per year
   than the assumed alternative.
2. **Given** an alternative of 6.50%, **When** compared, **Then** it states the alternative is assumed to
   earn 0.55 percentage points more than prepaying the home loan saves.
3. **Given** no alternative entered, **When** shown, **Then** the comparison uses F08's default rates for
   where the money currently sits, after tax, and says so.
4. **Given** any alternative return, **When** shown, **Then** it is labelled as an assumption (F08 default or owner override), not
   a forecast or a recommendation of that alternative.

---

### User Story 6 - Monthly extra payments (Priority: P3)

Instead of a lump sum, the owner tests paying an extra ₹10,000 a month toward loans. The optimizer shows,
for each strategy, interest saved and the debt-free date, and checks the extra against the forecast.

**Why this priority**: A common alternative to a lump sum, building on the same engine.

**Independent Test**: With ₹10,000 a month extra, confirm each strategy's debt-free date and interest
saved, and that months in which the forecast cannot support the extra are flagged.

**Acceptance Scenarios**:

1. **Given** ₹10,000.00 a month extra, **When** analysed, **Then** each strategy shows interest saved and
   debt-free date, rolling freed EMIs into the next loan when one closes ("debt snowball rollover"),
   stated as an assumption.
2. **Given** forecast months where the extra would cause a shortfall, **When** analysed, **Then** those
   months are flagged.

---

### User Story 7 - Save and revisit analyses (Priority: P3)

The owner saves an analysis with its inputs; later they reopen it to see the original result and a
recomputation on current data, with differences explained. After actually prepaying, F05 records the
payment and the next analysis reflects it.

**Why this priority**: Reproducibility (Principle VI) and follow-through.

**Independent Test**: Save an analysis, record a prepayment in F05, reopen the analysis and confirm the
original figures are unchanged and the current recomputation reflects the new outstanding.

**Acceptance Scenarios**:

1. **Given** a saved analysis, **When** reopened, **Then** the original inputs and results are shown as
   saved, alongside a recomputation on current data, with changed inputs listed.
2. **Given** the analysis, **When** shown, **Then** it contains no payment button or link that initiates a
   payment; it says the owner must make the prepayment with the lender.

---

### Edge Cases

- **Floating-rate loans**: costs use the current rate; the analysis states that future rate changes are
  not assumed.
- **Loans in someone else's name with the owner responsible**: included at the owner's responsibility
  share in the default view; the analysis notes the legal holder.
- **Joint home loans with tax benefits split between co-borrowers**: the tax effect uses the owner's
  share as recorded; unknown shares make the tax effect unknown (effective rate shown as nominal with a
  note).
- **Card EMIs**: pre-closure charges from F19 apply; remaining principal from the issuer's latest
  statement.
- **Principal deduction (80C)**: prepaying principal may add to a deduction only if the yearly limit is
  not already used; the optimizer shows this as unknown unless F14 provides the 80C position.
- **Marginal tax rate unknown**: tax effects are not applied, and the analysis says so.
- **All loans ineligible** (lock-ins, minimums): the optimizer says no eligible loan exists and when the
  first becomes eligible.
- **Very small amounts** below every loan's minimum prepayment: shown as not usable for prepayment.
- **Stale loan data** (no reconciled statement of account in 3 months): flagged; results marked as based
  on out-of-date outstanding.

## Requirements *(mandatory)*

### Functional Requirements

**Capacity**

- **FR-001**: System MUST compute safe prepayment capacity as money in F07's "available now" and
  "accessible with notice" tiers, minus the emergency-fund target (F08), minus known dues in the next 30
  days (F10), further reduced so that F11's low-path projection for 90 days keeps every account at or
  above zero and its minimum; every part and the limiting date MUST be shown.
- **FR-002**: The owner MUST be able to analyse any amount; amounts above capacity MUST show the breach of
  the emergency reserve or forecast.

**Loan cost**

- **FR-003**: For each loan (F05), card EMI and card revolving balance (F19), System MUST show nominal
  rate, effective rate after tax effects, prepayment charge with GST, restrictions (lock-in, minimum
  amount, maximum prepayments per year, permitted options) and eligibility.
- **FR-004**: Tax effects MUST use the owner's regime and marginal rate (from F14, or owner-entered until
  F14 exists): under the old regime, interest on a self-occupied home loan reduces the effective cost only
  for interest within the applicable annual deduction limit; under the new regime, no such deduction
  applies. Deduction limits MUST come from versioned tax rules for the assessment year (F14 reference
  data).
- **FR-005**: The 80C principal effect MUST be shown only when F14 provides the owner's remaining 80C
  room; otherwise it MUST be shown as unknown.
- **FR-006**: For each eligible loan, System MUST compute interest saved per ₹1 prepaid over the remaining
  tenure, net of prepayment charges.

**Strategies**

- **FR-007**: System MUST compare at least: avalanche (highest net saving per ₹1 first), snowball
  (smallest outstanding first), and an owner-defined order, each showing allocation per loan, total
  interest saved, each loan's new payoff date, debt-free date and change in monthly EMIs.
- **FR-008**: Allocations MUST respect restrictions (eligibility, minimums, maximum per year, permitted
  options) and close a loan before moving to the next.
- **FR-009**: Single-loan figures MUST equal F05's part-payment calculator for the same loan, amount and
  date.
- **FR-010**: System MUST score every strategy on all objectives — total interest saved, monthly EMI
  freed (and when), number of loans closed and when, debt-free date, and liquidity kept — and show
  them side by side, marking the best strategy for each objective; it MUST NOT force a single answer.
- **FR-010a**: The owner MUST be able to rank or weight the objectives; System MUST then propose the
  strategy that best fits those priorities (including mixed strategies, for example closing a small loan
  first and then highest cost first), explain why, and state the trade-off against the best strategy for
  each other objective. The default ranking puts interest saved first.
- **FR-010b**: The owner MUST be able to adjust the proposed allocation (amounts per loan, order, reduce
  EMI or tenure per loan), see the effect on every objective immediately, and save the result as a
  prepayment plan. A saved plan MUST show progress as actual prepayments are recorded in F05, and
  planned monthly extras MUST appear as F10 reminders; nothing is ever paid by the platform.

**Options and trade-offs**

- **FR-011**: For each allocated loan, System MUST show reduce-tenure and reduce-EMI outcomes (where the
  lender permits), with the effect on monthly disposable income (F11) and on the health score's debt
  component (F12).
- **FR-012**: System MUST compare each loan's effective cost with an alternative after-tax return for the
  money and state the difference in percentage points. By default the alternative is F08's default
  growth rate for the asset types the prepayment money currently sits in (weighted by amount), after tax
  at the owner's marginal rate; the owner MAY override it per analysis. The rate and its source (F08
  default or owner override) MUST be stated, labelled an assumption, not a recommendation.
- **FR-013**: System MUST support a monthly-extra mode showing each strategy's interest saved and debt-free
  date, with freed EMIs rolled into the next loan (stated as an assumption), and flag months the forecast
  cannot support.

**Reproducibility and safety**

- **FR-014**: Every analysis MUST list its inputs and assumptions (outstanding and dates, rates, tax
  regime and rate, charges, capacity parts, alternative return, rate-change assumption) and MUST give
  identical results from the same inputs.
- **FR-015**: The owner MUST be able to save analyses and later see the saved result beside a
  recomputation on current data, with changed inputs listed.
- **FR-016**: Analyses MUST be labelled as guidance, MUST NOT initiate or link to any payment, and MUST NOT
  change any record.
- **FR-017**: Analyses MUST flag stale loan data (no reconciled statement of account in 3 months) and
  unknown inputs, never substituting guesses.
- **FR-018**: Analyses MUST be visible only to the owning household and isolated from every other
  household, and MUST NOT be sent to external services.

### Key Entities *(include if feature involves data)*

- **Prepayment capacity**: available and accessible money, emergency target, near-term dues, forecast
  limit, result and limiting date.
- **Loan cost profile**: nominal rate, tax effect, effective rate, charges, restrictions, eligibility, net
  saving per ₹1.
- **Strategy result**: allocation per loan, interest saved, payoff dates, debt-free date, EMI changes.
- **Optimizer analysis**: amount or monthly extra, strategies compared, recommendation, assumptions,
  trade-offs, saved state.
- **Alternative return**: after-tax return used for opportunity cost, from F08 default rates or the
  owner's override, with its source.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Capacity, effective rates, allocations, interest saved and payoff dates match hand
  computation from the stated inputs in 100% of test cases.
- **SC-002**: Single-loan results equal the F05 calculator for the same inputs in 100% of test cases.
- **SC-003**: 0 recommendations leave the projected 90-day low path below zero or the emergency reserve
  reduced, unless the owner explicitly analysed an amount above capacity (in which case the breach is shown
  100% of the time).
- **SC-004**: 100% of analyses list assumptions covering liquidity, charges, tax and opportunity cost,
  including the source of the alternative return.
- **SC-005**: The owner can see which loan to prepay first and how much they can safely prepay within 30
  seconds of opening the optimizer.
- **SC-006**: Rerunning any analysis with the same inputs yields identical results in 100% of checks.
- **SC-007**: Cross-household access attempts to analyses are refused in 100% of automated isolation
  tests.

## Assumptions

- **Strategy building (clarified 2026-11-28)**: all objectives are scored for every strategy; the owner
  ranks them (interest saved first by default), the optimizer proposes a matching strategy, and the owner
  adjusts and saves it as a plan.
- **Rates held constant**: floating rates are assumed to stay at today's value.
- **Tax inputs** come from F14 when built; until then the owner enters regime and marginal rate, and
  deduction limits come from the versioned tax-rule reference data.
- **Emergency reserve** is always protected first, using the F08 target (or its method if no goal exists).
- **Alternative return (clarified 2026-11-28)**: defaults to F08's per-asset-type rates after tax, or the
  owner's override; either way it is an assumption, and the platform does not suggest investments.
- **Charges and restrictions** come from each loan's F05 record, entered from the loan agreement.
