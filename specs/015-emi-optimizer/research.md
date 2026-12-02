# Research: EMI Optimizer (F13)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each decision follows the format Decision / Rationale / Alternatives considered. F01's decisions
(`specs/001-ledger-core/research.md`) still apply: versions, tooling, tenancy, audit, idempotency,
decimal context, dates and the frontend stack are not repeated here.

**Naming**: the spec directory is `015-emi-optimizer`; the feature is F13 in the catalogue and the code
lives in a new `pfm.optimizer` module.

## R1. Module placement: a new `pfm.optimizer` module

- **Decision**: A new bounded context, `pfm.optimizer`, with domain / application / infrastructure /
  api layers. It reads from other modules only through ports (R2) and owns four tables.
- **Rationale**: The feature reads loans, cards, goals, liquidity, bills, forecast, health and tax. If
  it lived in `loans`, that module would have to import eight others, inverting the dependency
  direction (Principle VII). F05's spec explicitly puts "which loan to prepay first" out of its scope.
- **Alternatives considered**: inside `loans` (dependency inversion, bloated module); inside
  `reporting` (reporting is read-only views; the optimizer stores plans and analyses, which are
  state).

## R2. Ports and owner-entered fallbacks

- **Decision**: `optimizer.application.ports` defines one protocol per upstream need (`LoanSimulator`,
  `LoanBook`, `CardBalances`, `EmergencyTarget`, `GrowthRates`, `LiquidityTiers`, `DueAmounts`,
  `ForecastLowPath`, `DebtHealth`, `TaxContext`, `Reminders`). Each is implemented by one adapter in
  `infrastructure/adapters/` that calls the owner module's public `application` layer. A **single
  function**, `snapshot.build()`, is the only code that calls ports; everything else works on the
  resulting `InputSnapshot`. Where the owner feature is not built, `fallbacks.py` supplies an
  owner-entered or "not available" value, marked as such (status `owner_entered` or `unavailable`).
- **Rationale**: Principle VII forbids reaching into other modules' models. One snapshot function
  makes reproducibility (R12) trivial: what was read is what is stored. The fallbacks let F13 be
  implemented and verified before its seven upstream features exist, and satisfy the spec's "owner-entered
  until F14 exists" assumption without a second code path in the engine.
- **Alternatives considered**: calling modules directly from services (breaks boundaries and makes
  tests slow); domain events plus a local read model (duplicates facts, violating the single-home rule
  of Principle I, and adds eventual consistency to a calculation that must be exact now).

## R3. Reuse F05 for single-loan arithmetic

- **Decision**: Per-loan amortisation, accrued interest, foreclosure amount, prepayment charges with
  GST and the reduce-EMI/reduce-tenure outcomes are computed by F05's pure function behind
  `LoanSimulator.simulate(loan_state, prepayments, option, as_of)`. It returns schedule-level results
  by month (interest, principal, EMI, outstanding) so the optimizer can add the **tax effect per
  financial year** (R5) without re-running amortisation. A parity property test asserts that for every
  generated loan and amount the optimizer's single-loan figures equal the function's, and that the
  optimizer's own code contains no amortisation formula.
- **Rationale**: FR-009 and SC-002 demand equality with the F05 calculator. Duplicating the formula
  is the surest way to drift (DRY, Principle VII). F05's "money rules" (rounding, day count) stay in
  one place.
- **Alternatives considered**: re-implementing amortisation in the optimizer domain (parity risk,
  two places to fix a bug); calling F05's HTTP API (module-internal call is simpler and keeps one
  deployable).
- **Dependency**: F05's plan must expose a multi-prepayment, month-resolved form of its calculator
  (decision Q1 in the plan). Until then the contract fake in `tests/` implements the same
  documented function with a reference amortiser used **only in tests**.

## R4. Safe prepayment capacity

- **Decision**: With `A` = F07 "available now" plus "accessible with notice" for the chosen source
  accounts, `E` = emergency-fund target (F08; or its method if there is no goal, flagged), `D` = known
  dues in the next 30 days (F10 obligations plus F01 expected entries), the **tier capacity** is
  `C_tier = A − E − D`. The **forecast bound** is `C_fc = min over days t in 0..90 of (L_t − M_t)`,
  where `L_t` is F11's low-path balance of the source accounts on day `t` and `M_t` the sum of their
  minimum balances (zero if none). Capacity is `max(0, min(C_tier, C_fc))`, and the day achieving the
  minimum is the **limiting date**. If `min` is negative, the result also carries `shortfall` (how
  much the reserve or forecast is already breached). Every part is returned.
- **Rationale**: Prepaying `x` today lowers every later balance by exactly `x` (interest saved and EMI
  reductions are ignored, which is conservative), so the largest safe `x` is the minimum headroom; no
  search is needed, which makes it exact and instant. Golden case: 9,50,000.00 − 6,54,690.00 −
  95,000.00 = 2,00,310.00.
- **Notice-tier money**: the amount is available only after its notice period and may carry a
  penalty (F07). The plan counts it in `A`, shows the notice days and penalty as a trade-off, and
  (decision Q7) counts it in the forecast only from its notice date.
- **Charges**: capacity is compared with **cash needed** = principal prepaid + prepayment charge
  (Q2). The default amount is the largest principal whose cash needed is within capacity.
- **Over-capacity amounts** (FR-002): analysed, with `breach = {reserve_shortfall, forecast_shortfall,
  first_breach_date}` computed from the same figures.
- **Alternatives considered**: simulating the forecast with the prepayment applied (needs the F11
  engine to be re-run per candidate, slow, and equals the closed form here); a safety margin on top
  (not in spec; the owner can raise the emergency target instead).

## R5. Effective rate and tax effect

- **Decision**: For each loan, simulation (R3) gives monthly interest. The tax benefit per financial
  year `y` is `marginal × min(interest_y, limit_y)` for interest that qualifies (old regime and, for
  the first release, self-occupied home loans under the 24(b) limit; the qualifying category and limit
  come from `TaxContext`). **Net interest cost** over the horizon is `Σ interest − Σ benefit`. The
  **effective rate** shown for a loan is the nominal rate × `(1 − marginal)` for the part of
  next-year interest within the limit, and nominal otherwise; the **net saving per ₹1** (FR-006) is
  `(net_cost(no prepay) − net_cost(prepay x) − charge(x)) / x` evaluated for a reference amount (the
  smaller of the closing amount and ₹1,00,000) and then re-evaluated exactly for each actual
  allocation. Golden cases: 8.50% × (1 − 0.30) = 5.95%; interest above the limit is taxed at 0%
  benefit so the marginal saving is the full 8.50%; new regime gives 8.50%; 13.5% loan with 2% + 18%
  GST has charge 2.36% of the prepaid amount.
- **Rationale**: A flat "rate × (1 − tax)" is wrong exactly when the interest is above or only just
  below the limit, which is the case spec scenario US2-2 calls out. A per-year calculation falls out
  of the month-resolved result and is exact for any allocation.
- **80C principal** (FR-005): shown only if `TaxContext.remaining_80c` is known; otherwise status
  `unknown` and no effect is applied.
- **Alternatives considered**: flat effective rate (inexact at the limit); asking F14 to compute the
  benefit (F14 supplies regime, rate and limits; computing a loan's benefit under a hypothetical
  prepayment is not tax computation but loan economics, and F14 is out of the loop for what-ifs).

## R6. Allocation rules (restrictions and closing)

- **Decision**: `allocate(order, amount, loans)` walks the order. For each loan it computes the
  **cap** = min(remaining money net of that loan's charge, closing amount, per-prepayment maximum,
  remaining annual allowance when "maximum prepayments per year" is set, 0 if ineligible), requires
  the loan's **minimum prepayment** (otherwise skips it and records "below minimum"), closes the loan
  when the cap equals the closing amount, and carries the remainder to the next loan. Unallocated
  money is reported, not forced. A loan whose permitted options exclude one of reduce-EMI or
  reduce-tenure only offers the allowed one.
- **Rationale**: FR-008. Pure and deterministic. Eligibility reasons and "eligible from" dates are
  data from F05 (lock-in end, count of prepayments used this year).
- **Alternatives considered**: linear/integer programming (overkill; per-loan results are
  independent given the amount, so greedy-by-order is exact for a given order).

## R7. Strategies and the candidate set

- **Decision**: Strategies are orderings of eligible loans plus an **option policy** per loan. Named
  strategies are: **Avalanche** (descending net saving per ₹1, tie-break effective rate, then
  smaller balance, then loan id), **Snowball** (ascending outstanding, then id), **Owner order**
  (the owner's list), and **Mixed**: "close the *k* smallest loans first, then avalanche" for
  *k* = 1..n−1, plus "highest EMI-per-rupee-outstanding first" (frees monthly EMI soonest). For up
  to 6 eligible loans all permutations are also evaluated (≤ 720) so the proposal for any ranking is
  the true best among them; above 6 only the named family is searched, and the result says so.
  Option policy per candidate: all reduce-tenure, all reduce-EMI, or per loan the one the lender
  allows.
- **Rationale**: FR-007, FR-010, FR-010a ("including mixed strategies"). Because per-loan results
  depend only on `(loan, amount, option)`, they are memoised, so 720 permutations cost little.
  Avalanche by net saving per ₹1 is **not** guaranteed to maximise total interest saved when caps or
  the deduction limit make saving non-constant; for that reason "best for interest saved" is chosen
  over the whole candidate set and avalanche is labelled by its rule, not by a claim of optimality.
- **Alternatives considered**: pure avalanche/snowball only (does not meet FR-010a); full search over
  all allocations (not needed for lump sums where each loan's saving is concave and caps bind); genetic
  or LP solvers (nondeterministic or heavy; SC-006 requires identical results).

## R8. Objective scoring, ranking and the proposal

- **Decision**: Each candidate is scored on five objectives, all derived from the same simulation:
  1. **Interest saved**: net of charges and after tax effect, in ₹, higher is better.
  2. **Monthly EMI freed**: ₹ per month and the date it begins (earliest), higher and sooner better.
  3. **Loans closed**: count and dates.
  4. **Debt-free date**: earlier is better.
  5. **Liquidity kept**: cash remaining beyond the emergency target and the minimum forecast headroom
     (Q9), higher is better.

  Raw values are shown. For the proposal, each objective is min-max normalised over the candidate set
  to 0..1 (1 = best; all-equal gives 1 for everyone). The owner's **ranking** is converted to weights
  by rank-order centroid `w_i = (1/n) Σ_{k=i..n} 1/k` (0.457, 0.257, 0.157, 0.090, 0.040 for five),
  or the owner enters weights directly (must sum to 100%). The proposal is the candidate with the
  highest weighted sum; ties break by interest saved, then earlier debt-free date, then fewer
  steps, then a stable candidate id. The result lists, per other objective, the best candidate and the
  proposal's gap to it (the "gives up" statement in US3-4). Default ranking: interest saved first,
  then debt-free date, EMI freed, loans closed, liquidity kept.
- **Rationale**: FR-010 forbids forcing one answer; FR-010a asks the optimizer to propose a strategy
  that fits the owner's priorities and say what it gives up. Rank-order centroid is a standard,
  deterministic way to turn a ranking into weights and is simple to explain; direct weights are the
  escape hatch. Normalising over the candidate set is explainable ("best of the options shown").
- **Alternatives considered**: lexicographic ranking (a tiny difference in the first objective hides
  all others); equal weights (ignores ranking); AHP or pairwise comparison (more questions for the
  owner than the feature merits).

## R9. Reduce EMI vs reduce tenure; alternative return

- **Decision**: For each allocated loan the simulator returns both options (where allowed). The result
  adds the **monthly disposable income** change (EMI reduction, from `ForecastLowPath`/F11's
  disposable-income definition) and the **debt-component** change from `DebtHealth` (F12 recomputed
  with the new EMI total; a pure function call, no write). If F12 or F11 is unavailable, the effect is
  `unknown` with the reason. The alternative return is `Σ weight_i × growth_i × (1 − marginal)` with
  weights by the amount currently held in each asset type (F07 breakdown) and `growth_i` from F08's
  defaults; the owner may override a single rate per analysis. Each loan's difference is
  `effective_rate − alternative_return` in percentage points (positive: prepaying saves more).
  Golden: 5.95 − 5.08 = +0.87; 6.50 alternative gives −0.55.
- **Rationale**: FR-011, FR-012. The source label ("F08 default" or "owner override") is stored.
- **Alternatives considered**: per-asset-type tax treatment (decision Q6; spec says marginal
  rate); recommending an investment (out of scope).

## R10. Monthly-extra mode

- **Decision**: A month-by-month run over all loans: each month every loan pays its EMI, the extra
  goes to the first open loan in the strategy order, and when a loan closes its EMI **rolls** into the
  extra for the next (stated assumption, can be turned off). The F11 monthly surplus (low path) for
  each of the next 12 forecast months is compared with the extra; months where it exceeds the surplus
  are flagged; beyond the forecast horizon the months are marked "not checked". Charges apply on each
  extra payment unless the lender exempts part-payments from the schedule (F05 charge rule). Outputs
  per strategy: interest saved, debt-free date, per-loan payoff, EMI freed over time. In this mode
  loans are dependent through rollover, so memoisation (R7) is limited to the named family plus
  permutations when n ≤ 5.
- **Rationale**: FR-013, US6. Reuses the same scoring (R8).
- **Alternatives considered**: closed form (not available with rollover and charges); solving once
  per loan (rollover couples loans).

## R11. Plans and progress

- **Decision**: A **prepayment plan** is saved from an analysis and a chosen (possibly adjusted)
  allocation: items `(loan, planned amount, option, planned month, order)` and optional monthly
  extras. **Progress is derived on read** by matching F05's recorded prepayments (via `LoanBook`) to
  items by loan and date window; no progress is stored. Each item is `not_started`, `partly_done`,
  `done` or `different` (paid to another loan or not matching). Planned monthly extras create F10
  reminders **by default (the owner can switch them off)**, because FR-010b says planned monthly
  extras MUST appear as reminders and saving the plan is the explicit owner action; a reminder is
  never a payment, and cancelling the plan cancels the reminders. The plan keeps its originating analysis id, so the owner can see the
  original numbers and a recomputation.
- **Rationale**: FR-010b; Principle I (progress is computed from real records, never stored as a
  second copy). Derived progress cannot drift from F05.
- **Alternatives considered**: subscribing to F05 events and updating a progress table (duplicate fact,
  missed-event drift); auto-replanning (Q12; surprising and not asked for).

## R12. Reproducibility and saved analyses

- **Decision**: `evaluate(snapshot, request)` is pure and deterministic. The **snapshot** holds every
  upstream value used (loan states with outstanding and as-of date, rates, schedules'
  parameters, charge rules, restrictions, balances by tier, emergency target and method, dues, low
  path, tax regime, marginal rate, limits and the rule version, growth rates, source accounts) and the
  **request** holds the owner's choices (amount or monthly extra, owner order, ranking, overrides,
  options). A saved analysis stores both, the result, `engine_version` and a SHA-256 of the canonical
  JSON of snapshot + request. Re-running the stored inputs with the same `engine_version` must give
  the same result byte for byte (property test). "Reopen" shows the stored result, a recomputation
  on a **fresh snapshot**, and a **diff** of changed inputs (`diff.py`), such as a lower outstanding
  after a prepayment. If `engine_version` has changed, both the original and a re-run on the stored
  inputs are available, and the difference is labelled as an engine change. Canonical rules:
  Decimal context from `pfm.common`; INR rounded half-up to 2 places only at the boundaries named in
  F05 and at display; loans sorted by id; no `datetime.now()` in the domain (the as-of date is an
  input).
- **Storage**: snapshot, request and result are `jsonb` documents of strings (decimal strings, ISO
  dates). They are a record of a computation, not a fact source; the append-only trigger stops
  edits. Upstream facts remain in their own modules (Principle I).
- **Alternatives considered**: storing only the request and recomputing from history (needs bitemporal
  upstream data, which no module provides); normalised result tables (heavy and no query needs them).

## R13. Guidance-only enforcement

- **Decision**: Every result carries `disclaimer` ("Guidance based on the figures and assumptions
  listed. Make any prepayment with your lender; Truestead does not move money.") and `assumptions[]`.
  The module has no write port to loans, cards, ledger or accounts; its only outward write is the
  F10 reminder created when the owner saves a plan with a monthly extra. A contract test asserts that no schema contains payment-like
  properties (`pay_url`, `payment_link`, `initiate_*`), and a boundary test asserts there is no import
  of a write interface of another module.
- **Rationale**: FR-016, Principle VI, Money & Ledger "no money movement".

## R14. Staleness, unknowns and holders

- **Decision**: Each loan in the snapshot has `data_status` (`current`, `stale` when no reconciled
  statement of account within 3 months, or `unknown`), `last_reconciled_on`, `responsibility_share`
  and `legal_holder_note`. Results built on a stale loan are flagged at result level and on that loan.
  Unknown inputs (marginal rate, share, 80C room, forecast, F12 effect) are passed through as
  `status: unknown` with a reason and never replaced by a default; the engine treats unknown tax as
  "no tax effect applied" and says so in `assumptions`. Loans in someone else's name with the owner
  responsible are included at the owner's share by default (Principle I); a switch shows the legal
  view.
- **Rationale**: FR-017, Principle I and II.

## R15. Security and isolation

- **Decision**: Standard F01 patterns: tenant-scoped managers, RLS, object-level visibility through
  the ports (the optimizer sees only what the user may see), audit for save, plan create/change/
  abandon, reminder toggles, and tax-input changes. No outbound network calls; the module is included
  in the AI-context exclusion list of F21 unless the owner opts in.
- **Alternatives considered**: field-level encryption of snapshots (they hold no identifiers; the
  cost is not justified).

## R16. UI approach (Principle XII, DESIGN_RULES.md)

- **Decision**: One workbench page with sections in reading order: **capacity** (one `Card` with the
  four parts and the limiting date), **loan costs** (`Table` with nominal, effective, charge, eligibility
  and net saving columns, `FactStatusBadge` for unknown or stale), **your priorities** (an ordered list
  with up/down `IconButton`s, no drag-only interaction, plus an "enter weights" switch),
  **strategies** (side-by-side `Card`s or `Table` columns with the best-per-objective marked by icon and
  word, the proposed one labelled "Suggested"), **adjust** (a `Table` with an `Input` per loan and
  option `Select`), **trade-offs and assumptions** (`Alert` and list). No new component: each named
  piece is a composition. Save as plan and Save analysis are buttons; there is no payment control and the
  page says the owner makes the prepayment with the lender. Live recompute is debounced (300 ms) and
  announces changes in an `aria-live="polite"` region; money by the `Money` component; "Unknown" with a
  reason where a value is missing; every status by icon and word. Copy follows the brand voice
  ("Safe to prepay", "Suggested", "Unknown: no marginal tax rate entered").
- **Alternatives considered**: drag-and-drop ranking (accessibility cost); a wizard (slower; SC-005
  wants the answer at once).

## R17. Decisions on open questions

Q1–Q13 are recorded in the plan's decisions table. On 2 Dec 2026 the owner accepted the plan default for
every one, so none is open. Accepted defaults that need work outside F13 (F05 simulator, F14 taking over the
limits file, F11 low path and monthly surplus, F10 reminder port, F21 context exclusion) are listed as
amendment tasks in tasks.md (T091–T093).

## R18. Testing strategy

- **Decision**: Test-first for `capacity`, `tax_effect`, `allocate`, `scoring`. Golden fixtures from the
  spec: capacity ₹2,00,310.00; effective rates 5.95 / 13.5 / 15 / 9; charge 2.36%; alternative
  differences +0.87 and −0.55; four-loan household with ₹2,00,000 for all three named strategies, with
  results hand-computed in the fixture file. Hypothesis properties: sum of allocations plus
  unallocated equals amount; no allocation exceeds a closing amount or a restriction; evaluate is
  deterministic across runs and across processes; saving is non-negative and monotone in amount for a
  single loan; single-loan results equal the `LoanSimulator`; permutation search proposal is never worse
  than any named strategy under the same weights. Performance test with 10 loans under the time
  budgets, with an explicit timeout set from a small-size measurement (constitution run-time rule).
  Isolation tests per endpoint and per role.
