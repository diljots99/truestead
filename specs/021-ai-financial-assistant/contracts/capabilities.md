# Capability Registry Contract (internal)

The assistant reads the platform only through registered **capabilities**. This is the contract each feature's
adapter (`pfm.<module>.application.assistant_capabilities`) must meet. Related: [model-protocol.md](model-protocol.md).

## Rules

1. **Read-only.** A capability calls the feature's `application` *query* services only. Importing write
   services or `infrastructure` is blocked by import-linter. Decorator `@read_only_capability` registers it.
2. **Runs as the asker.** Receives `RequestContext(tenant_id, user_id)` from the orchestrator, never from
   model arguments. Visibility ports (F01 `AccountVisibility`, F20 credit-report rule) apply.
3. **Typed arguments.** pydantic schema; entities by *reference or name* resolved server-side to objects the
   asker can see; ambiguous or unknown names return `needs_clarification` with candidates.
4. **Typed result**: `figures[]` (`id`, kind, Decimal/currency or null=unknown, label from the source feature),
   `warnings[]` (the source feature's own, e.g. uncategorised or stale data), `interpretation` (exact dates,
   scope), `coverage` (what period/data is covered and what is missing), `citations[]` (capability key,
   parameters, UI route, backing row ids), `data[]` (record text such as narrations, flagged untrusted).
5. **No rounding or arithmetic** in the adapter beyond what the source feature returns.
6. **Bounded.** Timeout, row cap on `data[]`, and `slow=True` for capabilities that run as jobs with progress.
7. **Versioned key** (`spend.by_category.v1`); changing result shape bumps the version and the eval set.

## Intended capabilities by feature (each feature's plan confirms its query service; Q10 resolved)

| Feature | Capabilities (illustrative keys) |
|---|---|
| F01 ledger | `ledger.balance_at`, `ledger.entries_search`, `ledger.coverage_start` |
| F02 accounts | `accounts.list`, `accounts.statement_coverage`, `accounts.reconciliation_status` |
| F04 categories/budgets | `spend.by_category`, `spend.by_payee`, `spend.compare_periods`, `budget.status` |
| F05 loans | `loans.list`, `loans.outstanding`, `loans.schedule_next` |
| F06 investments | `portfolio.holdings`, `portfolio.xirr`, `portfolio.allocation` |
| F07 dashboard | `networth.summary`, `networth.trend` |
| F08 goals | `goals.progress` |
| F10 obligations | `bills.upcoming`, `obligations.summary` |
| F11 forecast | `forecast.balances`, `forecast.what_if` (stateless; F11 amendment task T078, Q5 resolved) |
| F12 health score | `health.score` |
| F13 optimizer | `optimizer.prepay_ranking` (guidance) |
| F14 tax | `tax.estimate` (names AY, regime, sections) |
| F15 assets | `assets.register`, `assets.warranty_expiring` |
| F16 insurance | `insurance.policies`, `insurance.premiums_due` |
| F17 reports | `reports.run` (named report ids) |
| F19 cards | `cards.fees`, `cards.statement_summary`, `cards.utilisation` |
| F20 credit | `credit.latest` (permission-gated per F20) |
| F22 property | `property.summary`, `property.rent_status` |

## Refusal and link map

Action requests map to a static `intent → screen` table (e.g. categorise → F04 triage queue). No capability
performs the action. Payment, transfer, trade and investing requests have no link; the answer states that
the platform never initiates payments.

## Consistency pairs

A feature may register a `consistency_pair(a_key, b_key, tolerance=0)`; the orchestrator checks it whenever both
are read in one answer and reports mismatches (research R9).
