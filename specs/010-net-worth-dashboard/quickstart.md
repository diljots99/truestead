# Quickstart: validating the Net Worth Dashboard (F07)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md)

This guide proves F07 works end to end once implemented. It lists prerequisites, commands and
scenarios with expected results, and no implementation code. All amounts are test values; no real
financial data is used anywhere (CLAUDE.md).

## Prerequisites

- Everything in the F01 and F02 quickstarts ([../001-ledger-core/quickstart.md](../001-ledger-core/quickstart.md),
  [../002-account-management/quickstart.md](../002-account-management/quickstart.md)).
- F01 `reporting_port` and the F02 accounts contributor are implemented (plan, "Extensions to earlier
  features").
- Not required: cards, loans, investments, obligations, forecast. Scenarios 2, 5 and 9 use **fake
  contributors** registered by the test fixtures, so they run before those modules exist. Scenario 3
  says when it needs the real ones.

## Setup

```powershell
docker compose up -d postgres redis minio
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household --with-f07
```

```powershell
cd frontend; pnpm install; pnpm generate:api; pnpm dev
```

`--with-f07` loads `tests/fixtures/anonymised/f07/`: a two-member household with the worked amounts
from the spec, 12 months of history, one month with an EPF slip missing, and one back-dated
correction.

## Automated gates (all must pass)

```powershell
cd backend; uv run pytest --cov --cov-branch --cov-fail-under=100
```

```powershell
cd backend; uv run lint-imports ../.importlinter; uv run ruff check; uv run mypy .
```

```powershell
cd backend; uv run pytest -m property --hypothesis-profile=nightly tests/property/networth
```

```powershell
cd backend; uv run pytest tests/acceptance/networth tests/isolation tests/contract
```

```powershell
cd frontend; pnpm test --coverage; pnpm exec playwright test dashboard
```

Expected: every command exits 0; coverage 100% line and branch; import-linter reports `networth`
imports only `pfm.common` and the identity, audit and ledger public interfaces; Playwright axe finds
no violations in light and dark mode.

## Validation scenarios

### 1. Assets, liabilities, net worth (US1; FR-003–FR-005, SC-002)

1. Load the spec's figures: bank and cash ₹2,40,000.00; FDs ₹1,14,000.00; investments ₹10,86,000.00;
   receivables ₹50,000.00; home loan ₹31,85,000.00; card dues and EMIs ₹68,000.00; gold loan
   ₹1,50,000.00.
   **Expect**: assets ₹14,90,000.00, liabilities ₹34,03,000.00, net worth −₹19,13,000.00, shown
   plainly as negative, each line broken down by type.
2. Open any figure, then an item, then its transactions.
   **Expect**: at most 3 taps; investments show cost beside value and the valuation date and source.
3. Switch basis to `legal`, then scope to Spouse, then the household.
   **Expect**: all figures recompute; items held in someone else's name are marked in both bases.

### 2. Unknowns are never zero (US2; FR-006, SC-004)

1. Add an unpriced holding, a loan with unknown outstanding and an account with no opening balance
   (fake contributors).
   **Expect**: all three in the unknown panel with reasons; totals say "excludes 3 items"; the
   balance sheet reports `complete: false`.
2. Resolve one (for example set a price).
   **Expect**: it leaves the panel and joins the total; with none left the panel says everything is
   valued.
3. Property: for any generated items, the sum of totals never includes a null-valued item.

### 3. Status split and freshness (US3; FR-007, FR-008)

1. Seed verified ₹12,00,000.00, derived ₹2,40,000.00 and estimated ₹50,000.00 (absolute).
   **Expect**: the split is shown for assets and liabilities separately.
2. One account last reconciled 2 months ago.
   **Expect**: listed under "data out of date" with its date and a link to the F02 coverage map.
3. Reconcile every account for October.
   **Expect**: "complete to 31-Oct-2026".

### 4. Available money (US4; FR-012, FR-013)

1. Immediately available ₹2,40,000.00 and known dues ₹95,000.00 in 30 days.
   **Expect**: available after dues ₹1,45,000.00; tapping lists the dues.
2. Add a due with unknown amount.
   **Expect**: the figure says it excludes that due and names it.
3. FDs and liquid funds.
   **Expect**: under "accessible with notice or penalty"; pledged gold and PPF under "locked".
   (Needs the real investments contributor for liquid funds; fakes otherwise.)

### 5. Savings and cash flow (US5; FR-014–FR-018)

1. November income ₹1,80,000.00, expenses ₹1,26,000.00.
   **Expect**: net savings ₹54,000.00, rate 30.0%.
2. Post a transfer, a card bill payment, a loan principal payment and an investment purchase in the
   month.
   **Expect**: income and expenses unchanged.
3. Open the month detail.
   **Expect**: net invested, principal repaid and change in cash shown; any difference shown with named
   causes, and "not explained" only for the remainder.
4. Leave uncategorised items in the month.
   **Expect**: a note with the amount and a link to the F04 triage queue.
5. View the current month, and a month with zero income.
   **Expect**: month-to-date label; savings rate "not applicable".

### 6. EPF and NPS (FR-014a)

1. Register fake payroll data: employee EPF ₹6,000.00, employer EPF ₹6,000.00, employer EPS
   ₹1,250.00, NPS ₹4,000.00 (employee) for November; none for October.
   **Expect**: November income includes the counted amounts (not EPS); EPS shown separately; a
   take-home-only rate is shown beside the main rate; October states it excludes EPF/NPS and names the
   missing slip.

### 7. History and explanation (US6; FR-019, FR-020, FR-022, SC-006)

1. Open 12 months of history, then switch to quarterly and yearly.
   **Expect**: month-end values equal a fresh as-of computation for each date.
2. Open October's explanation (change +₹78,000.00).
   **Expect**: net savings, investment value change and other changes sum to exactly ₹78,000.00; `check`
   is 0.00.
3. Add an account that starts in July.
   **Expect**: months before July are marked incomplete, with no false jump.
4. Property: for any generated month, parts sum to the change.

### 8. Past dates and corrections (US7; FR-021, SC-005)

1. View 31-Mar-2026 twice with `mark_viewed=true` the first time.
   **Expect**: identical bodies apart from `generated_at`; forecast tile absent; locked periods marked.
2. Post a back-dated correction into March and view again.
   **Expect**: figures change, and "changed since last viewed" lists the correcting entry.

### 9. The six-month tile (US8; FR-002)

1. No forecast source registered.
   **Expect**: "not yet available" with the reason.
2. Register a fake forecast source.
   **Expect**: projected net worth and available money in the `ProjectionFrame` labelled "Estimate"
   with an assumptions link; the figures never appear in any total.

### 10. Members and sharing (FR-011, FR-011a, SC-009)

1. Sign in as Spouse; request household scope.
   **Expect**: `403 not_visible`; own scope shows only their accounts at their share.
2. The owner shares headline totals with Spouse, then withdraws.
   **Expect**: `shared-with-me` shows the headline while active and nothing afterwards; the response has
   no items or links; both events are in the audit log.
3. Call every endpoint with another household's token.
   **Expect**: 404 each time.

### 11. Performance (SC-007)

1. Load the 5-year benchmark fixture (about 20,000 lines).
   **Expect**: the dashboard under 3 s and a past-date view under 5 s, measured over 10 runs at the
   95th percentile. If missed, add the derived cache described in research R3.

### 12. Coverage notes (FR-009)

1. With only F01 and F02 registered.
   **Expect**: the footer lists cards, loans, investments, vehicles and property as "not yet tracked";
   registering a fake loans contributor removes loans from the list.

## Frontend checks (Principle XII)

- Home screen matches `design-system/patterns.md` template 1 on phone and desktop.
- Charts have a Table view, direct labels and no dual axis; meaning never relies on colour alone.
- Every projection is inside `ProjectionFrame`.
- Pre-ship checklist in `DESIGN_RULES.md` is ticked in the PR.
