# Research: Financial Goals (F14)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each decision follows the format Decision / Rationale / Alternatives considered. F01's and F02's
decisions (`specs/001-ledger-core/research.md`, `specs/002-account-management/research.md`) still
apply. Versions, tooling, tenancy, RLS, audit, idempotency, fact status, dates and the frontend stack
are not repeated here. Questions raised while planning, and the owner's decisions on them (all plan defaults accepted, 2 Dec 2026), are in plan.md, "Resolved Questions" (OQ-n).

## R1. Module placement

- **Decision**: A new `pfm.goals` module with domain, application, infrastructure and api layers owns
  goals, sources, earmarks and their history, growth-rate assumptions, emergency-fund method and
  snapshots, spend links and outcomes.
- **Rationale**: The constitution lists "Plans: budgets and goals" as a record type that is never
  counted as a balance. A goal is a plan about money held elsewhere, so it needs its own bounded
  context and must never hold balances. Putting goals in `accounts` would couple a planning concept to
  the account lifecycle; putting them in `budgets` (F04) would mix two different plan shapes.
- **Alternatives considered**: extending `pfm.budgets` (shares only the word "plan"; different data and
  rules); a generic `plans` module (YAGNI).

## R2. Integration through consumer-side ports

- **Decision**: `goals.application.ports` defines the interfaces goals needs; adapters in
  `goals.infrastructure` implement them by calling other modules' public application services. Port
  shapes (all return an `Unavailable` result instead of raising when the provider is missing, which the
  domain turns into Unknown):
  - `AccountsPort.balances(account_ids, as_of, basis)` → per account: balance in account currency, the
    caller's/owner's share under the basis, INR value, as-of date, `FactStatus`, interest rate if
    recorded, deposit terms (contractual rate, maturity date) if a deposit, lifecycle state, name and
    last 4 digits. `AccountsPort.holds_or_bears(person_id, account_id)` → share.
  - `HoldingsPort.values(holding_ids, as_of, basis)` → market value, cost, valuation date, asset type,
    declared or recent rate (retirement schemes), state (held or sold).
  - `LiquidityTierPort.tier_of(source)` → `available_now`, `accessible_with_notice`, `locked` (F07).
  - `EssentialSpendingPort.monthly_average(months, as_of)` → average essential spending and a flag for
    "no categories marked, all expense categories used" (F12's definition).
  - `EmiPort.current_monthly_total(as_of)` → total EMIs including card EMIs (loans and cards).
  - `ContributionFlowPort.account_flows(account_ids, month_range)` and
    `ContributionFlowPort.holding_flows(holding_ids, month_range)` → per month: net movements split into
    contribution (transfers, deposits, withdrawals, purchases less sales) and growth (interest credits,
    market change). Backed by ledger lines in a range (F02 `lines_in_range`) and F06 transactions.
  - `SavingsPort.monthly_averages(as_of)` → average monthly savings (F07) and monthly disposable income
    (F11).
  - `EntryLookupPort.get_expenses(entry_ids)` → amount, date, category of posted expense entries, for
    spend links.
  - `NotifierPort.notify(person_ids, kind, message_key, link)` → in-app notice; F10 channels later.
- **Rationale**: Principle VII forbids importing another module's models. F06, F07, F11, F12 and the EMI
  figures are only specs today, so ports let goals be built and fully tested with fakes now and wired to
  real adapters when those modules exist, without redesign. Consumer-side ports keep goals from
  depending on how a provider is built (dependency inversion).
- **Alternatives considered**: calling each module's services directly from goals services (couples the
  rules to unfinished interfaces and makes tests slow); duplicating balances or tiers in goals tables
  (breaks Principle I, one home per fact); waiting for all upstream plans (blocks the owner's
  requirement for no reason).
- **Decided (OQ-15, owner 2 Dec 2026: accept plan default)**: the port shapes above are the contract F14 needs. The upstream features are asked to expose them (task T116); their plans may rename them, and only the adapters change.

## R3. Progress, sources and the over-earmark waterfall

- **Decision**: Progress is computed on read as the sum of counted amounts over a goal's live sources,
  in INR, each with its balance, as-of date and `FactStatus`:
  - A **full-link account** counts at the member's or owner's share of its balance under the basis
    (responsibility by default, legal on request; FR-005).
  - A **holding** counts at market value (F06) with the valuation date; cost is shown alongside.
  - An **earmark** counts at its amount, capped by the cover below.
  - A source whose value is unavailable (no statement, no NAV, no exchange rate) is **Unknown**, listed
    with the reason, and adds nothing to the total; the total is labelled "excludes unknown sources".
  - Foreign-currency sources are converted at the latest F02 rate with the rate date shown (OQ-9).
- **Over-earmark waterfall**: for each (account, earmarking member) the **cover** is the member's share
  of the balance (OQ-7), less any amount the account's other earmarks of the same member have taken.
  Earmarks on the same (account, member) are served from the **highest-priority goal down**; the
  lowest-priority goals lose cover first. Priority ties break by earliest goal creation time, then goal
  id, so the result is deterministic. Counted amount per earmark = `min(amount, remaining cover)`; the
  shortfall is reported per earmark and the account is flagged "over-earmarked". The free (unearmarked)
  balance is `max(cover − Σ earmarks, 0)`; the over-earmark amount is `max(Σ earmarks − cover, 0)`.
- **Rationale**: Earmarks are soft (a spec assumption), so the balance can fall below them. A pure,
  deterministic allocation makes SC-001 and SC-006 testable to the paisa and keeps the answer the same
  whichever screen asks. Using the member's share avoids two members earmarking the same money.
- **Alternatives considered**: refusing to let the balance fall (impossible; the bank balance is the
  owner's); pro-rata reduction across goals (simpler to explain but hides priority, which the spec says
  decides); counting unknown sources as zero (breaks Principle I).

## R4. Source exclusivity, concurrency and money that is already spoken for

- **Decision**:
  - A whole account or holding can be an **active full link** to at most one goal, enforced by a partial
    unique index on `(tenant_id, source_kind, source_id) WHERE ended_on IS NULL`.
  - An account with an active full link cannot also carry earmarks, and an account with active earmarks
    cannot be fully linked by another goal (OQ-2). The check runs in the application layer inside a
    per-account advisory lock (`pg_advisory_xact_lock` on the account id), with a constraint trigger as
    the backstop.
  - A holding is only ever linked whole (OQ-1).
  - Earmark changes are append-only rows; the current amount is the latest row. Earmarks are not
    back-dated (YAGNI): the effective date is the date of the change.
- **Rationale**: The partial unique index makes "at most one goal" a database fact, not a hope. The lock
  closes the race between two members earmarking or linking the same account at the same moment.
  Append-only changes give the contribution history for free (R6) and an audit trail.
- **Alternatives considered**: one table row per earmark with an editable amount (loses history needed
  for contributions); serialisable transactions everywhere (heavier than a targeted advisory lock).

## R5. Projection engine

- **Decision**: A pure domain service, `project(goal_inputs) → Projection`, using `decimal.Decimal`
  with context precision 34 and `ROUND_HALF_UP` at named boundaries only.
  - **Monthly growth rate** from an annual rate `a`: `m = (1 + a)^(1/12) − 1`, computed with
    `Decimal.ln()`/`exp()`. Compounding is monthly, applied to each source's running value at month end.
  - **Completion date**: simulate month by month from the as-of date: each month, every source grows by
    its own `m`, then the contribution is added. The first month index at which the total counted value
    is at least the target is the completion month. Horizon cap 600 months (50 years); beyond that the
    result is "not within 50 years". If the average contribution is zero or negative and growth does not
    reach the target, the result is "not reached at this rate".
  - **Two runs always**: the **with-assumptions** run (each source's rate, R7) and the **no-growth**
    run (every rate 0). Both are returned; both are labelled estimates.
  - **Required monthly contribution** to reach the target in `n` months: with future value of existing
    sources `FV₀` (each grown for `n` months), blended rate `r` of the contribution stream (see below)
    and annuity factor `A = ((1+r)^n − 1)/r` (or `n` when `r = 0`): `PMT = max(T − FV₀, 0) / A`, rounded
    **up** to the next paisa so the target is met, not missed by rounding. The no-growth value is
    `max(T − current, 0) / n`. New contributions are assumed to be held as cash and savings, so `r` is
    the household cash-and-savings default (0% unless set).
  - **Inflation** (US5): `future_target = amount_today × (1 + i)^(months_to_target / 12)`, rounded half-up
    to the paisa. Check: ₹2,00,000 for 24 months at 6% = ₹2,24,720.00.
  - **Months to target** is counted in whole calendar months from the as-of month to the target month.
    A target date in the past gives "overdue" (no required contribution; the remaining amount is shown).
  - **Status** (OQ-3): ahead if the with-assumptions completion month is at least 1 month before the
    target month, on track if it is in the target month, behind if it is later or never. A goal without
    a target date has no status. A goal that is not projectable has status Unknown.
  - **Contribution inputs**: actual average (R6) and, when set, the planned monthly contribution. Both
    projections are returned when both exist; the planned one is labelled "Planned".
  - Every result carries an `assumptions` list of structured items (kind, subject, value, source): the
    contribution basis and amount, each source's rate and where it came from (household default, goal
    override, contractual FD or RD rate, account rate, declared scheme rate, unknown), the horizon cap,
    the target basis (fixed, computed, inflation-adjusted, with the rate), and "future contributions
    held as cash".
- **Rationale**: Hand-checkable examples in the spec (₹4,80,000 at ₹30,000 a month is month 16;
  ₹4,40,690 at ₹20,000 is month 23; ₹2,24,720 inflated target) all fall out of this rule set. Rounding
  the required contribution up means the stated amount always reaches the target (SC-003). `Decimal`
  `ln`/`exp` are exact enough at precision 34 for any rate in range and avoid floats (Principle II).
- **Alternatives considered**: closed-form completion date with logarithms (fails on mixed per-source
  rates and on deposits that mature); `numpy_financial` (floats; a new dependency); simple interest
  (not how FDs, funds or inflation behave).

## R6. Contribution history and averages

- **Decision**: Contributions are computed on read, per goal and per calendar month, from the sources:
  - **Full-link account**: the net of every posted ledger movement on the account in the month, **less**
    interest credits (shown as growth) (OQ-4). The month the link starts is not a contribution: the
    balance on the link date is the starting point, not money added.
  - **Holding**: purchases less sales (cost flows) are contributions; the change in market value net of
    those flows is growth.
  - **Earmark**: the sum of changes (increases less decreases) effective in the month.
  - Interest and market gains are returned separately (US4 scenario 1).
  - **Average rate** = mean of net contribution over the last up to 6 **completed** calendar months in
    which the goal had at least one live source (OQ-16). Fewer than 2 such months and no planned
    contribution means "not projectable" (FR-014). Negative months stay in the average.
- **Rationale**: One home per fact (Principle I): flows live in the ledger and the earmark history, so
  nothing is copied. Excluding the starting balance stops a newly linked ₹2,20,000 account from looking
  like a ₹2,20,000 contribution, which would wreck the projection.
- **Alternatives considered**: a stored monthly contribution table (a second copy that can drift);
  counting only transfers (misses salary credited straight into a goal account).

## R7. Growth-rate assumptions

- **Decision**: A tenant-level table `goal_rate_assumption`, append-only and versioned by
  `effective_from`, holds one annual rate per asset type, seeded at tenant creation with the spec's
  defaults: equity 10%, hybrid 8.5%, debt 7%, gold and silver 6%, crypto 0%, cash and savings 0%,
  retirement 0% (used only if F06 provides no rate; OQ-8). A goal may override a rate per asset type
  (`goal_rate_override`). Resolution order for each source: the goal override, then the contractual rate
  (FD, RD from F02 deposit terms until maturity, then the cash-and-savings default), then the account's
  recorded interest rate (savings), then the declared or recent scheme rate (F06), then the household
  default. The chosen rate and its origin are returned in the `assumptions` list.
- **Rationale**: Matches the clarified rule (editable per household, overridable per goal) and
  Principle XI (settings are per tenant, not code). Append-only versions keep an old projection
  explainable: the rates used on a date can be reproduced.
- **Alternatives considered**: constants in code (violates XI); asking the user for a rate per holding
  (heavier than needed; the per-goal override covers the exception).

## R8. Emergency fund method and eligibility

- **Decision**: The computed target is `months × (average monthly essential spending + current monthly
  EMIs)` using the last 6 completed months for the average (F12's essential flag; all expense
  categories if none are marked, with that statement shown) and the current EMI total including card
  EMIs. `months` defaults to 6 and is adjustable from 1 to 36. An owner can set a fixed override; the
  computed value is still returned for comparison. Worked check: (₹60,000.00 + ₹49,115.00) × 6 =
  ₹6,54,690.00.
  - Only sources whose F07 tier is `available_now` or `accessible_with_notice` can be linked or
    earmarked (checked at link time). Pledged or locked money is refused with a plain-language reason.
  - A live source that later leaves the eligible tiers is flagged `ineligible`, excluded from progress,
    and the owner is notified (OQ-6).
  - One active emergency fund per scope (OQ-5).
  - The emergency-fund projection reuses R5 with the current computed target.
- **Rationale**: Directly encodes FR-006 to FR-009 and keeps the method shown in words with its inputs.
  Using the same definition F12 uses stops the health score and the goal disagreeing.
- **Alternatives considered**: a different essential-spending definition for goals (two definitions of
  one fact); letting locked money count with a warning (the spec refuses it).

## R9. Month-end emergency-fund snapshot

- **Decision**: A Celery beat task runs on the first day of each month (household time zone) and
  appends an `emergency_fund_snapshot` per active emergency fund: months multiple, essential average,
  EMI total, computed target, the basis flag, and a `cause` object that splits the change from the
  previous snapshot into essential-spending change, EMI change and months-multiple change. The task is
  idempotent on `(goal_id, month)`. The live target on read is the same calculation as of today; the
  snapshot is point-in-time evidence and no current-balance query reads it.
- **Rationale**: FR-007 requires "recalculated at each month-end, showing the change and its cause".
  Storing the inputs makes any past target reproducible (Principle VI) and the cause can only be
  explained from the previous inputs. Idempotency makes a retry safe.
- **Alternatives considered**: compute the change cause on read by re-running history (needs F12 and EMI
  history at past dates, which providers may not keep); no snapshot (loses "change and cause").

## R10. Overview

- **Decision**: The overview lists active goals ordered by priority and states, as facts: the sum of
  required monthly contributions (with-assumptions run) for goals that have a target date and are not
  overdue; average monthly savings (F07); monthly disposable income (F11); and the difference
  (`required − savings`, stated as a shortfall or a surplus, with no recommendation). Overdue goals
  (OQ-11), goals without a target date and not-projectable goals are listed separately and excluded
  from the sum with the reason. If F07 or F11 is unavailable, those figures are Unknown and no
  difference is shown.
- **Rationale**: Matches FR-019 and Principle VI (state the gap, never tell the owner what to cut).
- **Alternatives considered**: suggesting which goal to drop or delay (explicitly out of scope).

## R11. Achievement detection and notifications

- **Decision**: Achievement is evaluated by a Celery task `evaluate_goal(goal_id)`:
  - triggered by the synchronous `EntriesPosted` event (the handler only enqueues goal ids whose active
    sources include an affected ledger account, no business logic in the handler);
  - triggered by earmark changes and source changes in the same transaction;
  - a nightly sweep evaluates every active goal, which also covers market-value changes.
  When the counted progress is at least the target (the future target for an inflation-adjusted goal;
  OQ-13), the goal moves to `achieved` with `achieved_on`, an audit record is written, and
  `NotifierPort.notify` sends an in-app notice (and the optional alert channels through F10 when
  enabled; OQ-12). A later fall in market value never reverts the status; the goal shows the current
  value next to the achieved date.
- **Rationale**: Event plus sweep gives a prompt notice for ledger movements and a bounded delay for
  valuations, without a heavy listener. Handlers stay thin (Principle VII).
- **Alternatives considered**: evaluate synchronously on every posting (couples the ledger's latency to
  goals); sweep only (notice up to a day late for a plain deposit).

## R12. Spending, abandoning and the archived outcome

- **Decision**: `POST /goals/{id}/spent` records the spend (a date and one or more posted ledger expense
  entry ids, optionally with an amount per entry), writes `goal_spend_link` rows, and in **one
  transaction**: ends every source and earmark (earmarks get a final change to 0 with reason
  `released`), writes the immutable `goal_outcome` (kind `spent`, target, saved at that moment, spent
  total, achieved date, closed date, a JSON list of the sources it had) and sets the status to
  `spent`. `POST /goals/{id}/abandon` does the same with kind `abandoned` and no spend links. Neither
  moves money. Goals and outcomes are never deleted (OQ-14).
- **Rationale**: Atomic release plus archive satisfies Principle V (no partial state) and FR-017. The
  outcome stores totals at the time because the linked accounts will keep changing afterwards.
- **Alternatives considered**: deleting a finished goal (loses history); computing the summary on read
  (balances change after closure, so it would stop being the true outcome).

## R13. Test strategy

- **Decision**: Test-first for the pure domain. Hypothesis properties:
  - waterfall: per (account, member) the counted total never exceeds cover; no earmark loses cover
    while a lower-priority earmark on the same cover keeps any; counted + shortfall = amount; result
    independent of input order;
  - progress equals the sum of counted source amounts to the paisa;
  - projection: at the reported completion month the simulated total is at least the target and at the
    month before it is below; the required contribution, simulated forward, reaches the target within
    the same horizon; the no-growth run completes no earlier than the with-growth run when all rates
    are non-negative;
  - inflation: future target is monotonic in months and rate and equals the spec examples;
  - emergency fund: target equals `months × (essential + EMI)` for any inputs;
  - earmark writes never change the ledger line count (SC-001);
  - isolation: cross-tenant and cross-member (visibility matrix) for every endpoint (SC-007).
  Integration tests run on real PostgreSQL (partial unique index, advisory lock race, RLS, append-only
  triggers, snapshot idempotency). Acceptance tests build the three spec worked examples (wedding,
  emergency fund, three-goal overview) from the anonymised fixture.
- **Rationale**: Principle IX. The hand-computable examples in the spec are the oracle for SC-003.
- **Alternatives considered**: example-only tests (miss ordering and rounding bugs).

## R14. Frontend

- **Decision**: Pages `/goals` (overview and list), `/goals/new`, `/goals/[id]` (tabs: Progress,
  Sources, Projection, Contributions, History) and `/goals/settings` (growth-rate assumptions). All
  composed from the design-system inventory (Card, Table, Badge, Tabs, Dialog, Drawer, Combobox, Alert,
  Empty State, Money, FactStatusBadge, Freshness line). Facts sit in cards headed with their
  `FactStatusBadge` and as-of date; projections sit in a visually distinct card with an "Estimate"
  Badge, the assumptions list and the no-growth comparison, so facts and projections differ in layout,
  words and icon, not just colour (FR-013).
  - **Other goal components are compositions**: `SourceTable`, `EarmarkDialog`, `FreeBalanceNote`, `ProjectionCard`, `AssumptionsList`, `EmergencyFundMethod` and `ContributionTable` are feature-level compositions of inventory components (Table, Dialog, Card, Badge, Alert, Money, FactStatusBadge, Freshness line). They add no new visual primitive and need no design-system entry.
  - **One new design-system component, `GoalProgress`**: a progress bar with the percentage and "₹x of ₹y" as text.
    *Reason*: the inventory has no progress indicator, and a bare coloured bar fails the colour-only
    rule. *States*: default (value shown); hover (tooltip with sources); focus-visible (the bar is
    focusable only when it opens the sources drawer; outline token); active (pressed, drawer opens);
    disabled (archived goal, muted with the outcome text); loading (skeleton bar and number);
    error (value unavailable: "Progress unavailable" with retry); empty ("No money linked yet", not a
    projection, as in spec US1 scenario 6). Unknown sources add a note, not a zero.
  - Voice: "Saved so far", "Estimated completion", "You'd need ₹40,000.00 a month", never "you should".
    Behind goals say what is behind, in sentence case, never in red; red is for errors only.
  - No projection chart in v1 (OQ-17).
- **Rationale**: DESIGN_RULES.md sections 1 to 4 (tokens only, components first, voice, banned
  patterns).
- **Alternatives considered**: a chart of balance against projection (valuable but needs the chart
  rules, a table view and 2 series; deferred); reusing Meter if the design system adds it (check
  `design-system/components.md` before building; if present, use it instead).

## R15. Permissions and visibility

- **Decision**: A pure `GoalPolicy` in the domain decides, per goal and caller:
  - **Owner**: sees and manages every goal, including members' personal goals (FR-001a).
  - **Member**: sees goals they created and shared household goals; for an unshared household goal they
    see only their own contributions to it (their sources and earmarks), not its target or progress.
  - **Create**: owner creates household goals; any member creates personal goals; a personal goal accepts
    only the creator's own accounts and holdings.
  - **Link or earmark**: allowed only for accounts the caller holds or bears (non-zero share) and, for a
    household goal, only the caller's own.
  - **Share flag**: only the owner can set `shared` on a household goal.
  - **Own contributions**: a member may read the contributions endpoint for a goal they cannot otherwise see (an unshared household goal) but the response contains only their own `by_member` rows, with no target, totals or other members. Any other read of an unshared goal returns `404`.
  Reads that fail the policy return `404` (existence not revealed). Sharing and policy are applied in
  the application service, so serializers stay thin.
- **Rationale**: Encodes the clarified ownership model once (DRY) and makes the visibility matrix a
  single testable function.
- **Alternatives considered**: per-view filters scattered in serializers (drift); RLS per member (RLS
  protects tenants; per-member visibility already lives in the F01 `AccountVisibility` port).
