# Research: Net Worth Dashboard (F07)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each decision follows the format Decision / Rationale / Alternatives considered. F01's (R1–R17) and
F02's (R1–R18) decisions still apply: versions, tooling, tenancy, audit, idempotency, re-authentication,
fact status, dates, the money rounding context and the frontend stack are not repeated here.

**Numbering note.** The spec uses feature-catalogue numbers (F19 cards, F05 loans, F06 investments,
F10 obligations, F04 categorisation, F11 forecast, F17 reports). The spec directories use a different
sequence (006, 007, 009, 008, 005, 012, 011). This plan names modules by what they do and gives the
catalogue number in brackets where the spec does. The mapping is in `docs/roadmap.md`.

## R1. Module placement: a new `pfm.networth` module

- **Decision**: A new `pfm.networth` module (domain, application, infrastructure, api) computes every
  dashboard figure. It owns only two small tables (`DashboardShare` and `DashboardViewMark`, see
  data-model.md). It stores no figure.
- **Rationale**: Principle VII lists `reporting` as an example bounded context, but F17 (reports,
  directory 011) will reuse the same balance-sheet computation. Putting the computation in its own
  module with a public application interface lets F17, F13 (health score) and F11 (forecast) call it
  without importing the dashboard's API layer. The module is named for the concept (`networth`), not
  the screen.
- **Alternatives considered**: a `dashboard` module inside `reporting` (F17 is not built yet and would
  own a computation that F12 and F13 also need); putting the code in `pfm.ledger` (the ledger must not
  know about loans, cards or investments); a Django app of views only (business rules would end up in
  views, against Principle VII).

## R2. How the dashboard reads other modules: a contributor port in `pfm.common`

- **Decision**: `pfm.common.networth_contract` defines, as plain Python dataclasses and
  `typing.Protocol` classes:
  - `ValuedItem`: one asset or liability item (see data-model.md, "Item contract").
  - `NetWorthContributor`: `positions(as_of_dates, scope_people) -> list[ValuedItem]`,
    `changed_since(as_of, since) -> list[ChangeRef]`, `coverage() -> CoverageDeclaration`.
  - `PayrollContributionSource`: monthly EPF, NPS and EPS amounts with source and status.
  - `ForecastHeadlineSource`: optional; the six-month projection.
  Each source module (accounts, cards, loans, investments, obligations, later assets and properties)
  implements the protocol in its own application layer and registers it from its `AppConfig.ready()`
  through `pfm.common.registry`. `pfm.networth` reads the registry only.
- **Rationale**:
  - The dashboard must work today with only F01 and F02 built, and grow as modules arrive without
    edits to `pfm.networth` (open for extension, closed for modification).
  - The registry is also the honest answer to FR-009: a record type with no registered contributor is
    listed as "not yet tracked".
  - Contributors return values already allocated to people on both bases, so the dashboard never
    re-derives shares (F02 R3 keeps shares summing to the balance to the paisa).
  - Modules never import each other's models. `pfm.common` is already the shared kernel (F02 R2, R3).
- **Alternatives considered**:
  - `pfm.networth` importing each module's `application` layer directly (allowed by import-linter,
    but every new module forces an edit here and tests break when a module is absent);
  - SQL views across module tables (violates Principle VII);
  - each module pushing figures into a dashboard table (a second home for facts, against FR-024 and
    Principle I).

## R3. No stored figures; computed on read from grouped queries

- **Decision**: Every figure is computed on read. Contributors answer with one grouped query for a list
  of dates, not one call per date. The history for 60 month-ends is one call per contributor, using a
  running-sum window over posted lines.
- **Rationale**: FR-024 and Principle I forbid a separately maintained copy. SC-007 sets 3 s for the
  dashboard and 5 s for a past date at about 20,000 transactions. A grouped aggregate over 20,000 lines
  is well inside that on PostgreSQL 17 with the existing `(tenant_id, account_id, entry_date)` index.
  Past-date views are the same query with a different date, so they are reproducible by construction
  (FR-021).
- **Alternatives considered**:
  - Stored month-end snapshots (the spec allows them if reproducible from facts). Deferred: add a
    derived, disposable cache table only if the benchmark in quickstart scenario 11 misses SC-007. If
    added, it is keyed by a ledger revision counter and never read as truth without that key matching.
  - Materialised views (refresh timing makes "same answer every time" harder to prove).

## R4. Reproducibility and "what changed since I last looked"

- **Decision**: A past-date view is a pure function of facts dated on or before the date, prices
  published on or before the date, and the owner's ownership shares effective on the date. To flag
  correction, `DashboardViewMark` stores only the instant a user last viewed an as-of date (or the
  history). On the next view the dashboard asks each contributor, and the ledger, for records dated on
  or before that date that were created after the stored instant (`changed_since`). A non-empty answer
  produces the "changed since last viewed" note with the correcting entries listed. No figure is stored.
- **Rationale**: FR-021 requires the change to be flagged with the correcting entry (User Story 7). The
  ledger is append-only (Principle II), so "created after" is exact and cannot be rewritten. Storing a
  timestamp, not a total, keeps FR-024.
- **Alternatives considered**:
  - Storing a hash or the totals of what the owner last saw (a second copy of a figure; tells you
    that something changed but not what);
  - Event sourcing the dashboard (heavy for one flag).

## R5. Net worth arithmetic and the item contract

- **Decision**:
  - Net worth = Σ asset items − Σ liability items, in INR, on the chosen basis (responsibility or
    legal) for the chosen scope (household, or one person).
  - An item with `value = null` is Unknown: it is excluded from totals, listed in the unknown panel
    with a reason code, and the affected total carries `excludes_count` (FR-006).
  - A card with a credit balance is an asset item, not a negative liability (spec edge case). The
    card contributor decides the side; the dashboard trusts `side`.
  - Pledged gold is an asset item with `pledged = true`; the liquidity rules place it in "locked".
  - Foreign-currency items carry the native amount, the rate and the rate date; the INR value is
    computed once by the contributor using F02's rate lookup. A missing rate makes the value null with
    reason `no_exchange_rate`.
  - Investments carry `cost` alongside `value` (FR-004), plus `valuation_source` and `valuation_date`.
  - Rounding: items arrive rounded to 2 decimal places by their owners; the dashboard only adds, so no
    new rounding boundary is introduced. Percentages (savings rate) are computed with
    `Decimal` at 4 places and displayed at 1, `ROUND_HALF_UP`, in one function.
- **Rationale**: One rule for unknowns, sides and shares in one place (DRY). Exact decimal throughout
  (Principle II).
- **Alternatives considered**: letting the dashboard value holdings itself from units × price (it would
  duplicate F06's valuation rules and drift from F06's own screens).

## R6. Verified / derived / inferred / estimated split

- **Decision**: Each item carries the F01 `FactStatus` (Verified, Derived, Inferred, Unknown) plus an
  `estimated` flag for owner valuations (spec FR-007 lists estimated separately from the F01 status
  set). Headline split = sum of absolute item values by bucket: `verified`, `derived`, `inferred`,
  `estimated`, with Unknown counted by item, not by value. Every bucket counts in full in the headline
  (F01 FR-013a).
- **Rationale**: Matches User Story 3 (absolute values) and the existing `FactStatusBadge`. Splitting
  assets and liabilities separately avoids a liability offsetting an asset in the bar.
- **Resolved (Q3, owner decision 2 Dec 2026: accept plan default)**: `estimated` is a flag beside the F01
  four-value status.

## R7. Freshness and "complete to" date

- **Decision**: Freshness comes from the F02 coverage and reconciliation read model, through the
  accounts contributor, which puts `last_reconciled_through` and `missing_months` on each statement-
  based item. An account is stale when no reconciled statement covers any
  of the last 35 days of the as-of date, or when the F02 coverage map shows a missing month. The
  household "complete to" date is the last day of the latest month for which every active, statement-
  based account is reconciled. Accounts without statements (cash, receivables) are not stale by this
  rule; they appear in "estimated" or "inferred" instead.
- **Rationale**: F02 already computes coverage on read (F02 R7). The threshold is a per-tenant setting
  (default 35 days) so it is not a code constant (Principle XI).
- **Alternatives considered**: computing staleness from last-transaction date (a quiet account would
  look stale; a missing statement month would not).

## R8. Liquidity tiers and "available after dues"

- **Decision**:
  - The tier is a pure function of `ValuedItem.kind` and flags, in `networth.domain.liquidity`:
    - immediately available: bank, cash, wallet balances (not pledged, not blocked);
    - accessible with notice or penalty: fixed and recurring deposits, liquid and overnight mutual
      funds;
    - locked: EPF, PPF, NPS, SGBs before maturity, pledged gold. Other investments and receivables
      are in assets but in none of the three tiers (they are not "available money").
  - Available after dues = immediately available − Σ known unpaid obligations due in the next 30 days,
    from the `ObligationSource` port (F10): its items include billed card amounts due (F19). Dues with
    unknown amounts are listed and named, not counted.
  - Unbilled card spend is a note, not a deduction.
  - Liquid versus other mutual funds is decided by the investments contributor's `kind`
    (`liquid_fund`), which F06's classification sets.
- **Rationale**: Matches User Story 4 and the spec's assumptions. A closed enum of kinds keeps the
  rule testable with a table-driven test.
- **Alternatives considered**: tier stored on each account (a second home for a fact derived from the
  kind); an amount-weighted "haircut" for penalties (guesswork the spec does not ask for).

## R9. Income, expenses and savings from the ledger

- **Decision**:
  - Income and expense come from the ledger's income-type and expense-type accounts. Transfers, card
    bill payments, loan principal and investment purchases already post to asset or liability
    accounts, so they never reach income or expense (Principle II, B-002). No exclusion list is
    needed; a Hypothesis property asserts it.
  - The ledger gains one read function, `reporting_port.period_totals(start, end, group_by, tenant)`,
    returning income and expense totals per month and per category group, with each line's
    contribution allocated by the payer's economic-responsibility or legal shares (R10).
  - Uncategorised amounts are totalled separately (they sit on the F04 "Uncategorised" node) so the
    "includes uncategorised" note and triage link need no extra query (FR-017).
  - The current month is labelled month-to-date and excluded from the 12-month trend average.
  - Savings rate = net savings ÷ income at 4 places; not applicable when income is zero (FR-015).
    Where income is negative (refunds exceed income, an extreme case) the rate is also "not applicable".
- **Rationale**: The double-entry structure is the single source of truth. Reading it directly keeps
  FR-024.
- **Alternatives considered**: summing transactions by kind (duplicates the posting rules); excluding
  by category (the B-002 rule would be re-implemented and could drift).

## R10. Attributing income and expense to people

- **Decision**: An income or expense line is attributed to people through the shares of the account
  that carried the cash side of the entry, as effective on the entry date: economic responsibility on
  the default basis, legal on the other. A split entry's parts follow the part's own owner when F01
  records `owed_by_person_id`.
  **Where the rule runs**: the ledger does not know shares (F02 owns them), so
  `reporting_port.period_totals` returns totals grouped by month, category group **and cash-side
  ledger account** only, with no shares. `pfm.networth` then asks an `AccountShareResolver` (a port in
  `pfm.common.networth_contract`, implemented by the F02 accounts adapter) for the shares of those
  ledger accounts as of each entry date, and allocates with the shared largest-remainder allocator in
  `pfm.common.allocation`. The ledger never imports accounts.
- **Rationale**: F01 and F02 define shares per account, not per category. The cash account is the one
  place both exist for every entry.
- **Open (plan question Q1, unanswered by the owner)**: confirm the attribution rule. It affects member views of income, expenses
  and savings only; the household total is unaffected.

## R11. EPF and NPS in income and savings (FR-014a)

- **Decision**:
  - Take-home income comes from the ledger as in R9.
  - Payroll contributions come from `PayrollContributionSource`: per month, employee EPF, employer EPF,
    employee NPS, employer NPS (all counted), and employer EPS (shown separately, never counted). Each
    amount carries its source (salary slip document and page, or the EPF/NPS statement line) and fact
    status.
  - Income (headline) = take-home income + counted contributions. Savings (headline) = income −
    expenses; the counted contributions are therefore savings by construction. A second figure,
    "savings rate on take-home only", is always shown beside it.
  - If a month has no slip and no statement line, that month's contribution is Unknown: the month's
    income and savings state "excludes EPF/NPS for this month" and name the missing slip. Unknown is
    never assumed equal to last month's amount.
  - Employer EPS is displayed as its own line in cash flow, outside income and savings.
- **Rationale**: Owner clarification of 2026-11-28 and FR-014a. Reading from the salary slip needs the
  slip's parsed figures; those belong to the ingestion and documents modules, so the dashboard
  consumes a port.
- **Resolved (Q2, owner decision 2 Dec 2026: accept plan default)**: no module owns slip parsing yet; the
  `PayrollContributionSource` port is the contract, and the owning feature registers a source (task T097). Until a source registers, the contributions are Unknown for every month
  and the dashboard says so; take-home figures still work.

## R12. "Where savings went" and the change-in-cash difference

- **Decision**: For a month:
  - net invested = purchases − sales of investments at cost, from the investments contributor's
    `flows(month)`, or from the ledger lines on investment-type accounts until that module exists;
  - loan principal repaid = debits to loan liability accounts net of new borrowing;
  - change in cash = Δ balances of immediately available accounts (bank, cash, wallets) over the month.
  The three are shown beside net savings. The difference (net savings minus the three) is shown with
  its likely causes, computed not guessed: uncategorised items, accounts not reconciled for the month,
  unknown payroll contributions, receivable and card movements. Anything left is shown as "not
  explained", never absorbed into another line.
- **Rationale**: Spec User Story 5 asks for the difference to be shown and explained. Explaining only
  from named, checkable causes keeps it honest (Principle II).
- **Alternatives considered**: forcing the three parts to sum by adding a plug "other" line (hides
  real problems).

## R13. Net worth change explanation (FR-020)

- **Decision**: For a period [start, end]:
  `Δ net worth = net savings + change in investment market value + other changes`, where:
  - net savings = income − expenses for the period, including counted EPF and NPS contributions
    (R11), on the chosen basis and scope;
  - change in investment market value = (market value at end − market value at start) − net invested
    in the period (purchases − sales at cost), so a purchase is not counted twice;
  - other changes = the exact remainder, itemised where a contributor names the cause: exchange-rate
    movement, asset revaluation, opening balances and corrections dated in the period, and anything
    not attributable (shown as "not explained").
  The three parts sum to the change exactly by construction, so SC-006 is a property test, not an
  approximation.
- **Rationale**: Matches User Story 6 and keeps investment gains separate from savings, as the spec
  asks. Computing "other" as a remainder guarantees the sum while the itemisation keeps it honest.
- **Alternatives considered**: three independently computed parts (cannot guarantee they sum, and a
  mismatch would be unexplainable).

## R14. History granularity and incomplete periods

- **Decision**: History is computed for month-ends, with quarterly and yearly points taken as the
  last month-end of the period. For each account, tracking starts at its first dated fact (opening
  balance or first posting). A month before an account's start has the account excluded and the
  month flagged `incomplete` with the names of accounts that start later, so a new account never
  shows as a jump from zero (FR-022). A past date before any facts shows "nothing recorded".
- **Rationale**: User Story 6 scenario 4. Month-end points are what the owner reads; more granular
  points are YAGNI.
- **Alternatives considered**: daily series (heavier, no spec need); back-filling an assumed opening
  balance (inventing a fact, against Principle II).

## R15. Member views and shared headline totals (FR-011a)

- **Decision**:
  - A non-owner member's request is forced to their own person scope on the basis they choose; their
    figures are the F01 visibility-filtered items at their share. Requesting another scope returns
    403 `not_visible`.
  - The owner can share the headline totals with a chosen member. A share (`DashboardShare`) names the
    grantee, the grantor and the time; it can be withdrawn at any time, which sets `withdrawn_at`.
    Shared totals are served by a separate endpoint (`/dashboard/shared/{granteeView}`) that returns
    only: net worth, assets, liabilities, savings amount and rate, and available money, for the
    household scope, with no `drilldown` links and no item lists. Each grant and withdrawal writes an
    audit record.
  - The shared totals use the household scope on the owner's default basis.
- **Rationale**: A separate endpoint with a separate, smaller response type makes "no drill-down"
  true by the schema, not by a flag a later change could forget. Contract tests assert the schema has
  no item or link fields.
- **Alternatives considered**: reusing the summary endpoint with a "redacted" flag (one bug away from a
  leak); caching shared totals in the share row (a stored figure, against FR-024).

## R16. The six-month tile

- **Decision**: `ForecastHeadlineSource` returns, when F11 (directory 012) is built and has a
  forecast: projected net worth and available money at today + 6 months, the forecast's `as_of`, and a
  link target to its assumptions. If no source is registered, or it returns none, the tile says the
  projection is not yet available and gives the reason code. Projections never appear on past-date
  views (spec User Story 7 scenario 1) and never contribute to any total.
- **Rationale**: The dashboard only shows the headline (spec scope). Distinct styling is a front-end
  concern (R19); the API marks the whole object `projection: true`.
- **Alternatives considered**: computing a naive projection in the dashboard (duplicates F11 and would
  need its assumptions).

## R17. Authorisation and isolation

- **Decision**: All endpoints require an authenticated household member. Every contributor call
  carries the tenant and the acting person; contributors apply the F01 `AccountVisibility` port, so a
  member gets only the items at their share. `pfm.networth` tables carry `tenant_id` and RLS. A
  dedicated isolation suite asserts every endpoint with another household's token returns 404, and a
  member requesting another member's scope gets 403.
- **Rationale**: Principle XI and SC-009. Doing visibility in the contributors (which already own
  their items' shares) keeps the dashboard free of per-module permission rules.

## R18. Caching and performance

- **Decision**:
  - No server cache in v1. HTTP responses are `Cache-Control: private, no-store` for figures.
  - The summary endpoint calls the contributors **sequentially inside one read-only transaction at
    `REPEATABLE READ`** on one database connection, so one view sees one snapshot of facts. (Separate
    connections would not share a snapshot, and a back-dated posting could land between two reads,
    breaking SC-005.) If the benchmark in quickstart scenario 11 misses SC-007, the alternative is
    parallel workers that each import the same snapshot with `pg_export_snapshot()` /
    `SET TRANSACTION SNAPSHOT`; never independent transactions.
  - Indexes: `(tenant_id, account_id, entry_date)` already exist from F01; F02 adds
    `(tenant_id, statement account, end_date)` for coverage. The only new index is on
    `DashboardViewMark(tenant_id, user_id, view_key)`.
  - A benchmark fixture of 5 years and about 20,000 lines drives the SC-007 test.
- **Rationale**: Reproducibility needs consistent reads; the speed target is met by grouped
  queries (R3).
- **Alternatives considered**: Redis caching of computed payloads (cache invalidation on any back-
  dated entry; a stale dashboard would break SC-005).

## R19. Front end composition (Principle XII)

- **Decision**: Home screen `app/page.tsx` follows page template 1 in `design-system/patterns.md`,
  built from inventory components: Card, Table, Tabs, Badge, Alert, Select, Popover, Skeleton, Empty
  State, Money, FactStatusBadge and Freshness line. Three new components, each with a written reason
  and all states in the plan:
  - `StatusMixBar`: the verified, derived, inferred, estimated bar with legend and counts. No
    inventory component shows a proportion split by status.
  - `TrendChart`: a line or bar chart with a mandatory "Table" view, direct labels and no dual axis
    (`DESIGN_RULES.md`). The inventory has no chart.
  - `ProjectionFrame`: a labelled container that gives every projection one consistent "Estimate"
    treatment (dashed border, label, assumptions link), so SC-008 is one component rather than
    per-use styling.
  Charts use the validated palette order from the design system; they carry a Table view for
  accessibility.
- **Rationale**: DESIGN_RULES §2 allows a new component only with a written reason.
- **Alternatives considered**: a third-party chart dashboard kit (introduces tokens outside the design
  system, against Principle XII). The chart library is chosen by spike T096 (Q6, resolved) and recorded here.
- **Spike result (T096): no chart library.** One line on one axis is the only chart this feature
  draws, so `TrendChart` is plain SVG (a `polyline` and `circle`s). Compared on the three criteria:
  - *100% coverage gate*: a library renders through canvas or generated SVG that jsdom cannot assert
    on and adds branches we do not own; plain SVG is covered by ordinary component tests.
  - *Token-only styling*: Tailwind's `stroke-series-1`, `fill-surface` and `stroke-axis` map straight
    to the design tokens; the candidates style through their own option objects, which means hex or
    `var()` strings repeated in code.
  - *Built-in table view*: none of the small candidates provides one; ours is a `details` table of
    the same points, which is also where "why is this point incomplete" lives.
  A gap in the data is a real gap (`runs()` splits the line), never a drop to zero. Files:
  `frontend/src/components/networth/TrendChart.tsx` and the pure `plot`/`runs` helpers in
  `frontend/src/lib/networth.ts`. If a later feature needs bars or several series, revisit with a
  library then; this choice does not block it. Dashboard components live in `components/networth/`
  (not `components/dashboard/` as the task list first named it) to match the module's name.

## R20. Alerts and notifications

- **Decision**: None in this feature. The dashboard shows figures; alerts come from F04 and F10 (spec
  assumption). The "needs attention" list links to those features' queues.
- **Rationale**: YAGNI and the spec's scope boundary.
