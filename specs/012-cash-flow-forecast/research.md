# Research: Cash Flow Forecasting (F11)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each decision follows the format Decision / Rationale / Alternatives considered. F01's decisions
(`specs/001-ledger-core/research.md`, R1–R17) and F02's still apply. Versions, tooling, tenancy, audit,
idempotency, documents, fact status, dates and the frontend stack are not repeated here. Open questions
(Q1–Q14, all resolved by the owner's decision of 2 Dec 2026 to accept the plan defaults) are in [plan.md](plan.md).

## R1. Module placement and source interfaces

- **Decision**: A new `pfm.forecast` module (domain, application, infrastructure, api). It reads other
  modules only through their `application` layers, via ports in `forecast.application.ports` with thin
  adapters in `forecast.infrastructure.adapters`. Nothing else imports `forecast` except F07, F08, F12
  and F13, through `forecast.application.public`.

  **Interface requests** (agreed by the owner's decision on Q1, 2 Dec 2026; each source feature's plan adopts them, tasks T131–T132). Each returns plain DTOs with `Decimal` money:

  | Source | Function requested | Used for |
  |---|---|---|
  | F02 accounts | `liquid_accounts(viewer)`, `balances(ids, as_of)` with fact status, `last_reconciled_through(id)`, `last_cash_count(id)`, `holding_shares(id, basis)`, `deposit_maturities(from, to)`, `exchange_rate(currency, date)` | starting point, staleness, responsibility totals, FD/RD inflows, FX |
  | F01 ledger | `recurring_series(kind)` with `expected_entries(from, to)`, `fulfilled(occurrence)`; `create_recurring_item(...)`; `entries_between(accounts, from, to)` | recurring income and outflows, late detection, back-test causes |
  | F04 categorisation | `spend_history(months, funding)`: monthly totals per category and funding (`liquid` or `card`), excluding transfers, loan, card-payment, SIP and obligation-matched entries, with entry ids for large items; `recurring_candidates(kind="income")` | everyday allowance, outliers, salary proposals |
  | F05 loans | `emi_schedule(from, to)`: date, paying account, amount, principal part, interest part; `outstanding_projection(on)` | EMIs, six-month loan outstanding |
  | F19 cards | `bills_due(from, to)` (billed total due, due date, usual paying account), `unbilled_estimate(card, to_statement_date)`, `card_emi_schedule(from, to)` | card bills, card EMIs |
  | F10 obligations | `expected_obligations(from, to)`: date, amount or `None`, recent amounts, paying account, commitment class, paid state, overdue; `raise_low_balance_alert(...)`, `clear_low_balance_alert(ref)` | bills, subscriptions, premiums, alerts |
  | Change events | `LoanScheduleChanged`, `ObligationChanged`, `CardBillChanged`, `InvestmentScheduleChanged`, each published by its own module in the same way as F02's `EntriesPosted` (FR-022) | refresh triggers (R12) |
  | F06 investments | `sip_schedule(from, to)`, `maturities(from, to)` | SIPs, SGB interest and maturities |
  | F07 net worth | `net_worth(as_of, basis)`, `savings_between(start, end, basis)` | six-month position, year-end savings (actual part) |

- **Rationale**: The build order puts F11 after all of these, so forecast depends on them and nothing
  loops back. Ports keep the engine pure and let tests use fakes (Principle VII). Direct reads through
  application layers avoid a second copy of any fact (Principle I).
- **Alternatives considered**: a provider registry in `pfm.common` where each module registers an
  "expected cash items" provider (decouples more, but adds indirection and makes ownership of the
  contract unclear for little gain with one consumer); reading other modules' tables or SQL views (forbidden
  by Principle VII); having each module push projections into forecast tables (duplicates facts and goes
  stale).

## R2. A pure, deterministic engine with a stored input snapshot

- **Decision**: `build_forecast(snapshot, parameters) -> Result` in `forecast.domain`. `Snapshot` is an
  immutable value object holding: as-of date, starting balances per account (with date and fact status),
  expected items from every source, the spending history, minimum balances, planned items, outlier
  decisions and exchange rates. `Parameters` holds the settings (history months, outlier multiple,
  salary window, stale days, alert horizon). The engine uses no clock, no randomness and no database;
  dates and orderings are explicit. Items are processed in a total order (date, account, source kind,
  source ref). A run stores the snapshot as `jsonb`, its SHA-256 over canonical JSON (sorted keys,
  decimal strings), and an `engine_version`. `replay(run)` rebuilds the result from the stored snapshot
  and must equal the stored result.
- **Rationale**: FR-007 and SC-001 require identical results from identical inputs and that "the
  forecast can be recomputed from the listed inputs". A pure function makes that a one-line property
  test and makes scenarios and back-tests cheap.
- **Alternatives considered**: computing on read from live data (cannot reproduce past runs, and the
  accuracy measure needs the exact past projection); storing only results (cannot prove or replay).

## R3. Item model, commitment class and economic nature

- **Decision**: Every projected item is an `ExpectedItem`: `date`, `account_id`, `direction` (in or out),
  `amount`, `low` and `high` (equal to `amount` when exact), `exactness` (`exact` or `estimated`),
  `source_kind` (`recurring`, `emi`, `card_bill`, `card_emi`, `obligation`, `sip`, `deposit_maturity`,
  `owner_planned`, `owner_rent`, `variable_spend`), `source_ref`, `label`, `commitment_class`
  (`committed`, `investing`, `everyday`, `other`) and `expense_amount` (the part that is an expense in
  the accrual sense; the rest is principal, investment, transfer or card-bill settlement).
  Committed means EMIs including card EMIs, rent paid, insurance premiums, utilities and bills, and
  subscriptions (FR-014). SIPs are `investing`. Variable spend is `everyday`.
- **Rationale**: One item list answers four questions without four models: cash balance (all items),
  disposable income (income minus committed), savings (income minus expense_amount) and the six-month
  position (R9). `expense_amount` is needed because a loan EMI is mostly principal, a card bill pays an
  expense already counted when the card was used, and a SIP is not an expense (Principle II: no double
  counting).
- **Alternatives considered**: separate models for cash flow and for savings (two sources of truth,
  drift); deriving expense from categories at read time (forecast items have no ledger entry yet).

## R4. Starting point, overdue and late items

- **Decision**:
  - Day 0 is today. Starting balance per liquid account is the ledger balance as of today, with the
    as-of date and a fact status: Verified when the account is reconciled through today, Derived
    otherwise. Items dated today that are already fulfilled (matched to a posting) are not projected.
  - An item before today that is unfulfilled is *overdue*. Obligations overdue and unpaid are projected
    **tomorrow** and flagged overdue (Q4). Expected income past its date and not received is *late*:
    projected tomorrow, shown as "expected, not yet received" (FR-017, US4). "Obligation already paid
    early" is not projected again (the source reports it paid).
  - Unknown amounts (an obligation with no amount and no history) are carried as Unknown items: listed,
    excluded from totals, and named in the assumptions as "not included". They are never zero.
  - If a source module does not exist yet or an account has no known starting balance, the account is
    listed under "not yet tracked" and is excluded from totals with a warning.
- **Rationale**: Principle I (unknown is not zero) and US1 acceptance 1. Projecting overdue items on the
  first future day keeps balances conservative: money that is owed will leave.
- **Alternatives considered**: projecting overdue items at their original (past) date (would alter
  history, which is a fact); dropping them (hides a real cash need).

## R5. Everyday-spending estimate

- **Decision**:
  - **History**: the last 6 *complete* calendar months from F04's `spend_history`, per category, split
    by **funding**: `liquid` (paid from a bank, cash or wallet account) and `card`. If fewer than 6
    months exist, use what exists (minimum 2 months) and say so; with fewer than 2 months, no estimate
    is made and the forecast says everyday spending is not included (edge case "No history").
  - **Cash allowance** uses `liquid` funding only. Card purchases reach the bank only through the card
    bill, which is modelled from F19 (billed amount, then estimate from unbilled spends plus typical card
    spending to the statement date). This prevents counting card spending twice (Principle II).
  - **Exclusions**: transfers, loan EMIs, card-bill payments, SIPs and anything matched to an obligation
    that is projected separately are excluded by F04's history query.
  - **Typical amount**: per-category median of the monthly totals (`statistics.median` on `Decimal`),
    after removing outliers. With an even number of months the median is the mean of the middle two,
    rounded `ROUND_HALF_UP` at currency scale: the one rounding boundary of the estimate (Money &
    Ledger Rules). **Low and high** for the category are the minimum and maximum of the monthly totals
    after outlier removal. Daily and per-account allocation uses the largest-remainder allocator, which
    does not round.
  - **Outliers (Q3)**: a single transaction larger than 3 times the category's median monthly total is
    removed from that month and listed. The owner can include any listed outlier
    (`outlier_decision`); the estimate is recomputed.
  - **Spread across the month**: a weekday profile. For each weekday, the share of the 6 months'
    liquid spending that fell on it (7 weights summing to 1). A month's allowance is distributed over
    its days by weekday weight using the largest-remainder allocator, so the days sum exactly to the
    month's amount. The current month's remaining allowance is the typical amount times the remaining
    weight, less nothing already spent (spent-to-date is in the starting balance).
  - **Across accounts**: by historical share of liquid spending per account over the same months,
    allocated with the same allocator. Accounts with no history get no allowance.
- **Rationale**: FR-004 and the spec assumption (median, 3× outlier). The weekday profile is simple,
  reproducible and explainable; a day-of-month profile would be too noisy with 6 data points per day.
  Splitting by funding is the only way to keep cash flow and savings consistent (R9).
- **Alternatives considered**: mean (distorted by one large month); day-of-month profile (noisy, and
  salary-day spikes would double-count the salary-linked items); a statistical model such as ARIMA
  (not explainable to the owner, not needed at this scale; Principle VI wants reproducible and plain
  assumptions).

## R6. Ranges

- **Decision**: Each item has `low` and `high` amounts. Exact items have none (low = high = amount).
  Estimated items take their range from their basis: variable spend from the min and max monthly totals
  (R5); a variable bill from the min and max of its last 3 occurrences (Q11); an estimated next card bill
  from the unbilled spend plus typical card spending ± its history spread; income from the range of the
  last credits (for example ₹1,79,200 to ₹1,80,400). Two balance lines are built from the same item
  list: the **low line** uses minimum inflows and maximum outflows, the **high line** the reverse. Because
  each item's range is spread over time (a month's variable allowance accrues daily), the band is the
  running sum of the per-item deviations, so it **widens linearly with distance** (FR-001). The
  expected line uses typical amounts and always lies between the two (`low ≤ expected ≤ high`).
  Yearly items beyond the previous occurrence are estimated from the last occurrence, with range from
  the last two if known.
- **Rationale**: FR-008 asks for a range from the variation in history. Using the extremes of 6 monthly
  totals is easy to explain ("your spending has varied between ₹38,000 and ₹52,000") and conservative.
  Summing deviations assumes bad months stack, which is cautious for a money-shortage warning; SC-003
  (75% within range after 6 months) is then checked in the replay.
- **Alternatives considered**: standard-deviation bands with a square-root-of-time spread (narrower; it
  assumes independent months, which is not safe with 6 samples); percentile bands (6 samples do not
  support percentiles).

## R7. Income: salary, rent, late detection

- **Decision**:
  - **Salary**: F04's `recurring_candidates(kind="income")` supplies candidates with at least 3
    occurrences. Forecast stores each as an `income_proposal` (amount from the latest credit, day,
    account, observed range, sample entry ids). The owner **confirms** (FR, Assumptions): confirming
    creates an F01 recurring item through the ledger's application interface (so the recurring fact has
    one home) and an `income_stream` row linking it, with `role` and the ±3-day window. A dismissed
    proposal is not proposed again until the pattern changes.
  - **Expected income** in the forecast comes from confirmed streams, other confirmed F01 recurring
    income items, F02 deposit maturities and payouts, owner-entered rent and owner-planned items. Bonuses
    and freelance receipts are never assumed (FR-002).
  - **Owner-entered rent** (until F22): a `planned_item` with `source_kind = owner_rent`, recurring
    monthly on its day, account and amount; F22 later replaces it with tenancy-derived items.
  - **Late income**: an expected occurrence past its date and unfulfilled is *late*. It is projected
    tomorrow (Q4), marked late, and `income.sensitivity` is computed: the same forecast with that income
    arriving 7 days after its expected date (or 7 days from today if that date has passed); the API
    returns the balance differences and any new flags (FR-017). It is computed on read from the stored
    snapshot, not stored.
- **Rationale**: Principle I (one home for recurring facts) and Principle VI (owner confirms before the
  system relies on an inference).
- **Alternatives considered**: forecast-owned income streams with their own amounts (a second copy of
  salary that drifts from F01); auto-confirming detected salary (the spec requires confirmation).

## R8. Flags, salary window and transfer suggestions

- **Decision**:
  - **Threshold** per account per day: 0, or the owner's minimum (effective-dated), whichever is
    higher. A **breach run** is a maximal sequence of consecutive days with expected balance below the
    threshold. Kind is `negative` if the balance is below zero, else `below_minimum`.
  - **Cause**: the outflow item on the run's first day that moves the balance below the threshold (the
    largest outflow of that day on that account if several). **Shortfall**: threshold minus the lowest
    balance in the run, shown as the amount needed to clear it.
  - **Surplus accounts** on the breach date: other liquid accounts whose expected balance minus their
    threshold is positive, with the amount of surplus.
  - **Salary window (FR-012)**: a run is suppressed when every one of its days lies within ±3 days of an
    expected salary credit into that same account. A run that has any day outside the window is flagged
    whole.
  - **Suggestion (FR-010a)**: for a flag, the transfer amount is the smallest amount that clears the
    run (its shortfall). The latest date is the breach date minus one working day (Q5), and not earlier
    than tomorrow. A donor qualifies when, after sending the amount on that date, its **low-line** balance
    stays at or above its own threshold on every later day of the daily horizon. The donor with the most
    headroom is named; if none qualifies the suggestion says "no single account can cover this" and lists
    the largest headroom. Suggestions are produced in date order and each applied to a working copy, so
    two flags never rely on the same headroom. Text is labelled guidance.
  - **Lifecycle**: a flag is identified by (account, kind, first breach date). A new run updates it,
    opens a new one, or marks it **cleared** when the projection no longer breaches (for example after a
    transfer is recorded). Flags clear automatically (FR-011).
  - **Alerts**: a flag whose first breach date is within 30 days raises one low-balance alert through
    F10, once per flag (and again only if its shortfall grows by more than the `realert_shortfall_growth` setting (default ₹1,000) or the date moves
    earlier). Clearing calls F10 to clear the alert.
- **Rationale**: matches FR-010 to FR-012. Using the donor's low line is the conservative reading of
  "stays at or above zero and its minimum for the rest of the horizon".
- **Alternatives considered**: flagging each day separately (noisy, many alerts for one problem);
  suggesting multi-account splits (the spec says only to say when no single account can cover it).

## R9. Disposable income, savings, year-end and six-month position

- **Decision**:
  - **Disposable income** per month = expected income − committed outflows. Annual and other irregular
    committed items appear in their actual month and, in the other view, as a monthly equivalent
    (amount divided by months in its period). The request chooses `view=actual_month` or
    `monthly_equivalent` (US3 scenario 2). SIPs are listed separately after disposable income. A loan
    that ends is absent from months after its last EMI (US3 scenario 4).
  - **Savings** (Q8, accrual): per period, income minus the `expense_amount` of all items minus the
    projected everyday spending of **all funding** (liquid and card), so card spending counts when made.
    EMI principal, SIPs, transfers and card-bill settlements contribute nothing. Interest and fees on
    loans and cards that are known (F05 schedules) are expenses.
  - **Year-end savings**: actual savings to date from F07 for the Indian financial year (April to
    March) plus projected savings from tomorrow to 31 March. Both parts shown.
  - **Six-month position**: projected net worth = current net worth (F07) + projected savings over six
    months, with investments held at today's value; loan outstanding from F05's projection; liquid money
    = projected total liquid balance (expected line). Range = the cumulative low and high of savings.
    Each carries its assumptions. This is what `forecast.application.public.six_month_position()`
    returns to F07 (FR-016).
- **Rationale**: matches the spec's own check ("current net worth plus projected savings"). Accrual
  keeps the position consistent with F07's actual savings so the "actual to date" and "projected" parts
  join without a seam.
- **Alternatives considered**: cash-basis savings (bill payments would count as spending, double
  counting the card spend that is already accrued); estimating net worth by projecting every account
  separately (more moving parts for the same result).

## R10. Scenarios and planned items

- **Decision**: A scenario is a named list of changes applied to a copy of the base snapshot in
  `domain/scenarios.py`: add a one-off or recurring inflow or outflow, pause a source (a source ref and a
  date range), change a source's amount or date from a date, change an income stream. The result is
  compared with base by date and horizon; new flags are listed. Scenarios are **computed on read** from
  the current base snapshot (so they follow current data) and never stored as results (US7 scenario 3).
  Base is never mutated: the overlay builds a new snapshot; a property test checks the base run
  is unchanged. **Planned items** (FR-019) are owner-entered items in the base, with source
  `owner_planned`; the same table holds scenario items, distinguished by `scenario_id`. Limits: 50
  changes per scenario, 20 scenarios.
- **Rationale**: FR-018, SC-007. Pure overlays make "never changes the base" structural.
- **Alternatives considered**: copying and storing a full run per scenario (stale as soon as data changes,
  and much more storage); editing base items in place and rolling back (risky).

## R11. Back-testing

- **Decision**: Each Monday a Celery task stores a **checkpoint run** (its snapshot is kept), and writes an
  `accuracy_record` with `due_on = made_on + 30 days`, the projected total liquid balance and its low
  and high, and the account ids included. When `due_on` arrives (and the next day's postings are in), the
  task fills the actual balance from the ledger for those same accounts, and records the error
  (actual − projected), the percentage error, and whether the actual lay within the range. Records
  are append-only: measurement writes a new `accuracy_measurement` row rather than updating (Principle
  II spirit). Accuracy is shown once at least 8 measurements exist: median absolute error in rupees and
  percent, and the share within range (SC-003). A **large miss** (Q12) is an actual outside the range; its
  causes are computed on read by comparing the checkpoint's projected items with the ledger entries in
  the 30 days: unmatched large outflows, expected items that did not occur, late income.
  A measurement is marked `unmeasurable` when a checkpoint account was closed or not reconciled by the
  due date, and is excluded from the statistics, with the reason shown.
- **Rationale**: FR-020, FR-021. Weekly checkpoints give the 8 needed comparisons in 8 weeks without 30
  heavily overlapping daily samples skewing the statistics.
- **Alternatives considered**: daily checkpoints (overlapping, 7× the storage); measuring on every
  refresh run (most runs are minor refreshes of the same day).

## R12. Refresh and jobs

- **Decision**:
  - **Triggers**: the ledger's `EntriesPosted` event (F02's synchronous dispatcher) and change events
    from F05, F10, F19, F06 and F02 mark the household *dirty*; a Celery task `refresh_forecast` runs
    15 seconds after the first dirty mark (debounce key per tenant in Redis), so a statement posting 300
    entries causes one run. A manual `POST /forecast/runs` and the nightly run (02:00 IST) also run it.
  - **Concurrency**: one run per tenant at a time (PostgreSQL advisory lock); a request while a run is
    in progress is coalesced and returns the in-flight run.
  - **Failure**: a failed run keeps the last good `current` run and records the failure; the API reports
    `status: stale` with the age and reason, and the UI shows it (Principle V: no silent failures).
  - **Atomicity**: a run replaces the `current` run in one transaction (the previous becomes
    `superseded`); a partial result is never visible.
  - **Meeting SC-008**: 15 s debounce plus a run under 3 s plus queue time is well inside 1 minute.
- **Rationale**: avoids a recompute per posting; keeps the owner's view consistent.
- **Alternatives considered**: compute on every API read (slow, no stored history for back-testing);
  recompute synchronously inside the posting transaction (would slow postings and couple modules).

## R13. Persistence and retention

- **Decision**: `forecast_run` plus its detail tables are derived data. For each (tenant, scope) there
  is exactly one `current` run (partial unique index). Superseded non-checkpoint runs are deleted after 7
  days by a nightly job; **checkpoint runs** keep their snapshot and header for 13 months so accuracy
  records can be replayed, then drop the snapshot but keep the accuracy record forever. Detail rows
  (`projected_item`, `projected_balance`) are kept only for the current run and for checkpoints'
  30-day window; a replay can regenerate any other detail from the snapshot.
- **Rationale**: Derived data is cheap to regenerate; keeping every run would grow without value.
  Principle II's immutability covers posted ledger entries, not derived projections.
- **Alternatives considered**: keep everything forever (grows with every posting); keep nothing but
  accuracy records (cannot explain or replay a past figure).

## R14. Currency and responsibility basis

- **Decision**: Foreign-currency accounts are projected in their own currency from their own items; the
  INR total uses the latest rate (F02) held constant and listed as an assumption; a missing rate makes the
  account's INR value Unknown and excludes it from the INR total with a warning. Per-account series are
  always the full account. The household "total" series accepts `basis=responsibility` (default) or
  `basis=legal` and weights each account by the viewer's share on the date, using the F02 shares and the
  largest-remainder allocator at currency scale per day. Flags and minimums use the full account.
- **Rationale**: edge cases "foreign-currency accounts" and "accounts held for someone else";
  Principle I (both views).
- **Alternatives considered**: converting everything at the date's forecast rate (invents rates, which
  Principle II forbids); scaling flags by share (a bounced EMI does not care who bears the cost).

## R15. Alerts through F10

- **Decision**: Forecast calls F10's `raise_low_balance_alert(account_id, first_breach_date, kind,
  link)` and `clear_low_balance_alert(ref)`; it passes structured data, not message text. F10 builds the
  message, applies channel preferences, quiet hours and minimisation (no account numbers; amounts only
  if the owner opts in; link into the app), and retries. Forecast stores the returned alert reference on
  the flag.
- **Rationale**: spec says the forecast "only raises them"; Principle X notification rules live in F10.
- **Alternatives considered**: forecast sends notifications itself (duplicates the channel rules).

## R16. API shape and public interface

- **Decision**: Resources under `/api/v1/forecast`: overview, balances, items, flags, assumptions, runs,
  disposable-income, year-end-savings, six-month-position, income-status, income-proposals,
  spending-estimates and outliers, account-minimums, planned-items, scenarios (with overrides and
  comparison), accuracy, settings. Every forecast schema has `label: "projection"`, `as_of`,
  `computed_at`, `run_id` and `assumptions_url`. Money is `{amount, currency}`; ranges are
  `{expected, low, high}` of Money. The viewer's visibility filters series, items and flags (Q13). The
  non-HTTP public interface `forecast.application.public` offers `balance_projection(as_of, horizon)`,
  `six_month_position(basis)`, `year_end_savings(basis)` and `flags(viewer)`, each returning DTOs that
  carry assumptions and range, for F07, F08, F12 and F13.
- **Rationale**: Principle VIII; the label field makes SC-006 testable at the contract level.
- **Alternatives considered**: one large `/forecast` document (slow, hard to paginate); GraphQL (not in
  the stack).

## R17. Frontend and design system

- **Decision**: Screens follow the F07 and F02 patterns and `DESIGN_RULES.md`.
  - **Overview** (`/forecast`): header "Your cash, next 6 months" with a "Projection" Badge and freshness
    line ("Computed 2 Dec, 09:14"); stale-account Alert; four horizon cards (30, 60, 90 days, 6 months,
    12 months) each with Money (estimate) and range text "₹1,92,000 to ₹2,31,000"; open flags as cards
    with cause, shortfall, surplus accounts and the guidance text; the `ProjectionChart`; link to
    assumptions.
  - **Items**: Table of date, item, account, amount or range, source, Exact or Estimated Badge.
  - **Disposable income**: month Table with a Radio for "actual month" or "monthly equivalent".
  - **Scenarios**: list and a compare view with a delta Table.
  - **Accuracy**: figures with "not enough history yet" Empty State below 8 records.
  - **Settings**: minimum balances, planned items, income proposals to confirm, outliers to include.
  - **New component `ProjectionChart`**. *Reason*: the inventory has no chart (DESIGN_RULES allows
    charts with a validated palette, direct labels and a table view). It draws the expected line dashed
    (distinct from facts), a shaded low-to-high band, a zero line and minimum-balance line, markers for
    flags and a table-view toggle. Series are limited to total plus up to 4 selected accounts (rule: no
    more than 5 series), no dual axis. *States*: default; hover and focus-visible (a keyboard-reachable
    point shows date, expected, low and high in a Tooltip); active (a selected date opens that day's
    items); disabled (n/a); loading (Skeleton of the same height with `aria-busy`); error ("Couldn't
    load the projection" with Retry); empty (Empty State: "Nothing to project yet. Add an account
    balance first"). The table view is the accessible equivalent of the chart.
  - Colour is never the only signal: a flag has a warning icon and the words "Below zero" or "Below
    minimum"; the dashed line and the "Projection" text carry the projection meaning; the band is also
    stated in text.
- **Rationale**: Principle XII and the F02 plan's approach (only the components the inventory lacks).
- **Alternatives considered**: sparkline-only (cannot show the daily low point that causes a flag); a
  heatmap calendar (harder to read amounts).

## R18. Testing strategy

- **Decision**: Test-first for the engine and flags. Hypothesis properties:
  1. **Balance identity**: for every account and day, balance = start + Σ inflows − Σ outflows to that
     day (SC-001).
  2. **Determinism**: two runs on the same snapshot are equal; `replay(run)` equals the stored result.
  3. **Ordering**: `low ≤ expected ≤ high` every day; the band width never decreases with time.
  4. **Allocation**: daily and per-account spending sums to the monthly amount to the paisa.
  5. **Scenario isolation**: building any scenario leaves the base snapshot and its result unchanged
     (SC-007).
  6. **Flag completeness**: every day with expected balance below threshold outside a salary window is
     covered by a flag; no flag exists without a breach.
  7. **Fix validity**: applying every suggested transfer to the snapshot leaves no flagged breach it
     targeted and creates none in the donor.
  8. **No float**: money paths are `Decimal` only (lint plus a property).
  Integration tests on real PostgreSQL: RLS, current-run uniqueness, retention job, append-only accuracy
  trigger. Acceptance replay: a 12-month anonymised fixture with the planted 03-Oct-2026-style shortfall
  (SC-002), a late salary, outliers and a card bill; weekly checkpoints replayed over 6 months for
  SC-003. Contract tests assert every forecast schema has `label` and `assumptions_url`.
- **Rationale**: Principle IX and the spec's measurable outcomes.
- **Alternatives considered**: example-only unit tests (cannot cover the balance identity or fix
  validity across inputs).

## R19. Performance

- **Decision**: The engine works on per-account arrays by day (366 days × accounts) and bucketed item
  lists; no per-day database call. Snapshot building is the main cost: one call per port per run, each
  returning a date range. API reads page through stored `projected_balance` and `projected_item` rows,
  indexed on (run_id, account_id, day). The overview reads the stored headline `jsonb` on the run, so it
  does not scan detail rows. Measure with a seeded 30-account, 12-month fixture before setting final
  budgets; budgets in the plan are targets, started with explicit timeouts as the constitution requires.
- **Rationale**: SC-005 and SC-008.
- **Alternatives considered**: computing the series in SQL (puts business rules in the database).
