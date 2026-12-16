# Data Model: Net Worth Dashboard (F07)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions are those of F01 ([../001-ledger-core/data-model.md](../001-ledger-core/data-model.md)) and
F02: UUID v7 ids, `tenant_id UUID NOT NULL` with an RLS policy on every tenant table, money as
`NUMERIC(19,4)` plus `currency CHAR(3)`, `created_at` and `created_by` on every table, append-only
tables reject `UPDATE` and `DELETE` by trigger, and every change under "Audit" writes an audit record
in the same transaction.

**This feature stores no financial figure** (FR-024, Principle I). The dashboard view, balance-sheet
lines, unknown items, freshness indicators, liquidity tiers, cash-flow summaries and change
explanations in the spec's Key Entities are **computed value objects**, defined below as the read
model. Only two small tenant tables exist, and neither holds an amount.

---

## Stored tables (`pfm.networth.infrastructure`)

### DashboardShare (append-only; withdrawal is a new event row)

The owner's grant of household headline totals to one member (FR-011a).

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| grantor_person_id | UUID | must be the owner; checked in the application layer |
| grantee_person_id | UUID | an active household member other than the grantor |
| event | enum `granted`, `withdrawn` | |
| event_at | timestamptz | |
| created_by | UUID | acting user |

- **Current state** of a share is the latest event for `(grantor, grantee)`: `granted` means active.
- Unique partial index: at most one `granted` event not followed by `withdrawn` per pair (enforced by
  the application inside a transaction with `SELECT … FOR UPDATE` on the pair, and checked by a
  constraint trigger).
- The set of shared metrics is fixed in code (net worth, assets, liabilities, savings amount, savings
  rate, available money). It is not stored per share, so a share can never widen silently (R15).
- **Audit**: `dashboard.share_granted`, `dashboard.share_withdrawn`.

### DashboardViewMark

The instant a user last viewed a given as-of date or the history view. Holds no figure (R4).

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| user_id | UUID | |
| view_key | text | `asof:YYYY-MM-DD:<scope>:<basis>` or `history:<granularity>:<scope>:<basis>` |
| viewed_at | timestamptz | updated in place (the only mutable table; it is a bookmark, not a fact) |

- Unique `(tenant_id, user_id, view_key)`. Not audited (no financial change).
- Rows older than 24 months are deleted by a nightly job.

---

## Item contract (`pfm.common.networth_contract`, plain Python, not a table)

### ValuedItem

One asset or liability item, returned by a contributor.

| Field | Type | Rules |
|---|---|---|
| item_id | UUID | the source record's id |
| source | `SourceRef` | module code, kind and id, so the UI can link to the owning screen |
| side | enum `asset`, `liability` | decided by the contributor (a credit-balance card is `asset`) |
| kind | enum, closed list | see "Kinds" below; drives the balance-sheet line and the liquidity tier |
| label | text | plain-language name; only `last4` of any number (F02) |
| value_inr | Money (INR) or null | null means Unknown; never zero |
| unknown_reason | enum or null | required when `value_inr` is null; see "Unknown reasons" |
| native_value | Money or null | present for foreign-currency items |
| fx_rate | NUMERIC(20,10) or null | and `fx_rate_date`, required when `native_value` is non-INR |
| cost_inr | Money or null | investments only (FR-004) |
| fact_status | `Verified`, `Derived`, `Inferred`, `Unknown` | F01 status |
| estimated | bool | owner valuation (spec FR-007) |
| valuation_date | date | the date the value applies to |
| valuation_source | text | source name, for example a price source or document reference |
| shares | list of `ShareAmount` | per person: `legal_inr` and `responsibility_inr`, each set summing exactly to `value_inr` (F02 allocator) |
| held_in_other_name | bool | someone other than the viewer holds it (F02) |
| pledged | bool | pledged gold (spec edge case) |
| maturity_date | date or null | SGBs and deposits, used by the locked rule |
| last_reconciled_through | date or null | statement-based accounts only (freshness) |
| missing_months | list of `YYYY-MM` | statement-based accounts only: months in the account's tracked period with no reconciled statement on the F02 coverage map (empty for other items); drives the `missing_month` stale reason and the "complete to" date (FR-008) |

**Invariants**: `value_inr` null ⇔ `unknown_reason` set; `Σ shares.legal_inr = Σ shares.responsibility_inr
= value_inr`; a liability's `value_inr` is positive (the side carries the sign); `cost_inr` only on
investment kinds; `fact_status = Unknown` ⇒ `value_inr` null.

### Kinds (closed list)

| Side | Kind | Balance-sheet line | Liquidity tier |
|---|---|---|---|
| asset | `bank_account`, `cash`, `wallet` | Bank and cash | Immediately available |
| asset | `fixed_deposit`, `recurring_deposit` | Deposits | Accessible with notice or penalty |
| asset | `liquid_fund` | Investments: liquid funds | Accessible with notice or penalty |
| asset | `mutual_fund`, `stock`, `etf`, `crypto`, `foreign_holding`, `p2p_lending` | Investments (by class) | None (not in available money) |
| asset | `epf`, `ppf`, `nps` | Retirement schemes | Locked |
| asset | `sgb` | Gold and silver | Locked until `maturity_date`, then None |
| asset | `gold_physical`, `gold_digital`, `silver` | Gold and silver | None; `pledged` ⇒ Locked |
| asset | `receivable_person`, `receivable_company`, `card_credit_balance` | Money owed to me | None |
| asset | `vehicle`, `property`, `other_asset` | Other assets (later features) | None |
| liability | `home_loan`, `vehicle_loan`, `personal_loan`, `gold_loan`, `credit_line` | Loans, by type | n/a |
| liability | `card_billed`, `card_unbilled`, `card_emi_principal` | Cards | n/a |
| liability | `private_loan_taken`, `other_payable` | Money I owe | n/a |

Contributors registered: accounts, cards, loans, investments, assets (property, vehicles, appliances),
insurance (savings policies at their stated value) and properties (tenant deposits held, as
`other_payable`). A loan against property is reported as `home_loan` and an education loan as
`personal_loan`. No contributor reports `receivable_company`.

Adding a kind is a change to this closed list and to the domain table test; it is the one place the
dashboard learns a new record type.

### Unknown reasons

`no_published_price`, `unknown_outstanding`, `unknown_opening_balance`, `no_exchange_rate`,
`no_valuation`, `source_unavailable`. Each has a plain-language message and a "how to fix" link
target, defined in one table.

### Contributor and source ports

| Port | Method | Returns |
|---|---|---|
| `NetWorthContributor` | `positions(as_of_dates, scope_people, acting_person)` | `dict[date, list[ValuedItem]]` |
| | `changed_since(as_of, since)` | list of `ChangeRef` (record kind, id, dated, created_at, entry id) |
| | `coverage()` | `CoverageDeclaration`: the kinds this module covers |
| `AccountShareResolver` (implemented by F02) | `shares(ledger_account_ids, dates)` | per account and date: legal and responsibility percentages in effect; used to attribute income and expense (research R10) |
| `ObligationSource` (F10) | `dues(from_date, to_date, scope)` | `Due`: id, label, due_date, amount (Money or null), source link, `billed_card` flag |
| `PayrollContributionSource` | `contributions(months, scope)` | `PayrollMonth`: employee/employer EPF, employee/employer NPS, employer EPS; each Money or null, with `source_ref` and `fact_status` |
| `InvestmentFlowSource` | `flows(months, scope)` | per month: purchases at cost, sales at cost |
| `ForecastHeadlineSource` | `headline(as_of, months_ahead)` | `ForecastHeadline` or none |

The ledger's `reporting_port` (an F01 extension, see plan "Extensions to earlier features") provides
`period_totals` (grouped by month, category group and cash-side ledger account; no shares),
`balances_as_of_many` and `entries_changed_since`.

---

## Computed read model (value objects in `pfm.networth.domain`)

### DashboardView

| Field | Type | Notes |
|---|---|---|
| scope | `household` or `person(id)` | |
| basis | `responsibility` (default) or `legal` | |
| as_of | date | today by default |
| is_past | bool | true when `as_of` < today |
| locked_through | date or null | latest locked F01 period end, for the "locked (final)" label |
| generated_at | timestamptz | not part of any identity or equality check |
| balance_sheet | `BalanceSheet` | |
| liquidity | `LiquidityPosition` | |
| cash_flow | `PeriodCashFlow` | the month containing `as_of` (month-to-date if current) |
| freshness | `Freshness` | |
| forecast | `ForecastTile` | hidden (`null`) when `is_past` |
| changed_since_viewed | list of `ChangeRef` | empty when nothing changed |
| not_yet_tracked | list of kinds | kinds with no registered contributor (FR-009) |

### BalanceSheet and BalanceSheetLine

| Field | Type | Rules |
|---|---|---|
| assets_total, liabilities_total, net_worth | Money (INR) | net worth = assets − liabilities, may be negative |
| excludes_assets, excludes_liabilities | int | count of Unknown items left out (FR-006) |
| complete | bool | both excludes are 0 |
| lines | list of `BalanceSheetLine` | |
| status_split | per side: verified, derived, inferred, estimated amounts and `unknown_count` | FR-007 |

`BalanceSheetLine`: `key` (stable, for example `assets.investments.mutual_fund`), `side`, `label`,
`amount`, `cost` (investments), `item_count`, `unknown_count`, `status_split`, `as_of` (the oldest
valuation date among its items, plus the newest), `drilldown` (the path in the contract). Lines nest
two levels: group, then type.

### UnknownItem

`item_id`, `source`, `label`, `side`, `reason` (code and message), `fix_link`. The panel is the list
of all of them, sorted by side then label.

### Freshness

| Field | Type | Rules |
|---|---|---|
| as_of | date | the date the freshness applies to |
| complete_to | date or null | last day of the latest month for which every statement-based active account is reconciled; null when none |
| stale_accounts | list | `account_id`, `label`, `last_reconciled_through`, `reason` (`no_recent_statement`, `missing_month`), `coverage_link` |
| stale_after_days | int | the tenant setting, default 35 |
| uncategorised_count | int | links to the F04 triage queue |

### LiquidityPosition

`immediately_available`, `accessible_with_notice`, `locked` (each Money, with item counts and
`drilldown`), `dues` (list of `Due` with amounts, next 30 days), `dues_total` (known only), `dues_unknown`
(list of dues with unknown amount), `available_after_dues` (= immediately available − `dues_total`),
`unbilled_card_note` (Money or null).

### PeriodCashFlow

| Field | Type | Rules |
|---|---|---|
| month | `YYYY-MM` | |
| month_to_date | bool | true for the current, incomplete month |
| income_take_home | Money | from the ledger |
| contributions | list of `ContributionAmount` | EPF and NPS employee and employer, each Money or Unknown, with source; `eps_employer` shown apart |
| income | Money | take-home + counted contributions |
| expenses | Money | |
| net_savings | Money | income − expenses |
| savings_rate | decimal (4 places) or `not_applicable` | |
| savings_rate_take_home_only | decimal or `not_applicable` | always shown beside `savings_rate` |
| where_it_went | `SavingsUse` | `net_invested`, `loan_principal_repaid`, `change_in_cash`, `difference`, `difference_causes` (list), `not_explained` |
| includes_uncategorised | Money | amount of uncategorised income and expense, linking to the F04 queue |
| unknown_contribution_months | list of months | with the missing slip or statement named |

### NetWorthPoint and ChangeExplanation

`NetWorthPoint`: `period_end`, `assets`, `liabilities`, `net_worth`, `incomplete` (bool),
`incomplete_reason` (accounts that start later), `changed_since_viewed` (bool).

`ChangeExplanation`: `period_start`, `period_end`, `opening_net_worth`, `closing_net_worth`, `change`,
`net_savings`, `investment_value_change`, `other_changes` (a list of `{cause, amount}`, last entry
`not_explained`), and `check` (= `change − (net_savings + investment_value_change + Σ other)`, always
zero; the test asserts it).

### ForecastTile

`available` (bool), `reason` (when not available: `forecast_not_built`, `no_forecast_yet`),
`projection` (always `true` when present), `projected_net_worth`, `projected_available_money`,
`horizon_date`, `forecast_as_of`, `assumptions_link`.

### SharedHeadline (what a grantee sees)

`grantor` (display name), `as_of`, `net_worth`, `assets`, `liabilities`, `net_savings`,
`savings_rate`, `available_after_dues`, `generated_at`. Nothing else: no lines, no items, no links
into accounts (R15).

---

## Rules and state

- **Scope and basis**: `household` sums all people's shares; `person(id)` takes that person's
  `ShareAmount` from each item. A member's scope is forced to themselves; the owner may choose any.
- **Shares in the past**: the contributors resolve shares effective on `as_of` (F02 holding versions),
  so a past view uses the ownership of that date.
- **Past dates**: contributors read only facts dated on or before `as_of` and prices published on or
  before it. The forecast tile is hidden.
- **Locked periods**: a view whose `as_of` falls in an F01 locked period is marked locked (final).
- **No float anywhere**: every amount is `Decimal`; the API returns decimal strings.
- **Idempotent reads**: two requests with equal parameters and no new facts return equal bodies,
  ignoring `generated_at` (SC-005).

## State transitions

- `DashboardShare`: `(none)` → `granted` → `withdrawn` → `granted` (a re-grant is a new `granted` row).
- `DashboardViewMark`: created on first view; `viewed_at` advanced on each view.
- Everything else is derived and has no lifecycle.

## Index and constraint summary

- `DashboardShare`: index `(tenant_id, grantee_person_id, event_at DESC)`; constraint trigger above;
  append-only trigger.
- `DashboardViewMark`: unique `(tenant_id, user_id, view_key)`.
- RLS policies on both tables by `tenant_id`.
