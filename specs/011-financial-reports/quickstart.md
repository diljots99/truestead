# Quickstart: validating Financial Reports (F11)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md)

This guide proves F11 works end to end once implemented. It lists prerequisites, commands and scenarios
with expected results, and contains no implementation code. All data is synthetic or anonymised
(CLAUDE.md, "No real financial data").

## Prerequisites

- The F01 quickstart ([../001-ledger-core/quickstart.md](../001-ledger-core/quickstart.md)) and F02
  quickstart ([../002-account-management/quickstart.md](../002-account-management/quickstart.md)) work.
- F01 period locking (US9) and F02 accounts, shares and the vault (F03 documents) are implemented. The
  loans, cards and investments schedules and the realised-gain and market-value lines need the later
  features; until then those sections show a "not available yet" note and the scenarios marked (later)
  are skipped.
- The Docker image includes Pango (for WeasyPrint) and the bundled Noto Sans font.

## Setup

```powershell
docker compose up -d postgres redis minio
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household
```

```powershell
cd backend; uv run python manage.py load_worked_household A
```

```powershell
cd frontend; pnpm install; pnpm generate:api; pnpm dev
```

`load_worked_household` loads a household from `tests/fixtures/anonymised/f11/<name>/seed` through the
public application services (A: simple salaried; B: multi-member with loans, card EMI, investments, gold and
company receivables; C: edge cases).

## Automated gates (all must pass)

```powershell
cd backend; uv run pytest --cov --cov-branch --cov-fail-under=100
```

```powershell
cd backend; uv run lint-imports ../.importlinter; uv run ruff check; uv run mypy .
```

```powershell
cd backend; uv run pytest -m property --hypothesis-profile=nightly tests/property/reporting
```

```powershell
cd backend; uv run pytest tests/acceptance/reporting tests/isolation tests/contract
```

```powershell
cd frontend; pnpm test --coverage; pnpm exec playwright test reports
```

Expected: every command exits 0; coverage 100% line and branch; import-linter confirms `reporting` uses
only the public interfaces of `ledger`, `accounts`, `documents`, `identity`, `audit` (and later loans,
cards, investments).

## Validation scenarios

Run each through the UI, or the API with the generated client.

1. **Income and expense statement (US1, FR-001, FR-006)**: load household A; generate FY 2025-26. Each
   line equals its category's posted entries; transfers, card bill payments, principal and investment
   purchases are absent; net savings = income − expenses; an uncategorised entry appears as its own line
   with a warning; a drill-down on any line lists exactly the entries behind it. Compare every line with
   `expected/income_expense.csv`.
2. **Balance sheet and movement (US2, FR-002, FR-003)**: produce balance sheets for 31-Mar-2025 and
   31-Mar-2026. Assets − liabilities = net worth on both; the movement section ties
   (`net_worth_movement` check passes); switch basis to cost and confirm the stamp changes; add an
   investment with no price and confirm it appears in the notes, the report is marked incomplete and the
   value is not counted as zero. (later: market value and valuation dates)
3. **Cash flow (US3, FR-004)**: generate a quarter. The `cash_flow_ties` check passes; a card purchase shows
   in day-to-day with the matching amount in borrowing, and the card bill payment shows only as a
   borrowing outflow. Force a failure in a test by removing a ledger line from a copy of the facts and
   confirm the report shows the failure rather than hiding it.
4. **Trial balance (US4, FR-005)**: month-end trial balance nets to zero; tick "include zero balances" and
   confirm closed and empty accounts appear.
5. **Periods and comparisons (US5, FR-007, FR-008)**: Q3 FY 2026-27 resolves to 1-Oct-2026–31-Dec-2026;
   monthly layout across FY 2025-26 has 12 columns whose total column equals the full-year statement
   (`monthly_sums` passes); a period containing today is stamped to-date.
6. **Views and scope (FR-009)**: switch to the legal view and to a member scope; figures change as the shares
   dictate, the stamp says which, items held in others' names are marked, and a member can request only
   their own scope.
7. **Export (US6, FR-015–FR-017)**: export the annual pack to XLSX and PDF. Re-authentication is demanded
   first; the audit log has the export; the file is in the vault; reading the XLSX back gives numbers equal
   to the screen to the paisa; the PDF text on every page contains report name, period, basis, view, scope,
   generated time and data state; account numbers are masked. Kill the worker mid-export and confirm no
   vault document exists and the owner is told it failed.
8. **Reproducibility (US7, FR-012–FR-014)**: turn on locking, lock October, save the October report, post
   November entries including a correction to October (posted in November, dated in November) and a
   price update, regenerate October: the outcome is `identical` and the hash matches. For an unlocked
   month, post a back-dated entry and regenerate: outcome `differences`, listing the changed lines and the
   causing entry ids; the report was stamped provisional.
9. **Schedules (US8, FR-011)**: every schedule's total equals its statement line (`schedule_ties`). (later:
   loans, cards, investments)
10. **Worked test households (US9, FR-018, SC-004)**: for each of A, B, C generate the annual pack and
    compare every line with `expected/` to the paisa.
11. **Guest access (FR-016a, SC-007a)**: invite a guest with a two-month grant and a one-week expiry; the
    guest signs in with MFA, sees only the granted packs, cannot reach any other route (every other route
    returns 403), downloads one pack; the owner sees the sign-in, list, view and download events. Advance the
    clock past expiry: all guest requests are refused. Revoke a second grant mid-session: the next request is
    refused.
12. **Share links (FR-016b)**: create a link (default 7 days; a request for 31 days is rejected; limit 2
    downloads). Open it unauthenticated: wrong password gets 401 and is logged; the right password gives a
    ticket; the third download is refused; unknown, expired and revoked tokens return identical 404s; the
    URL contains no personal or financial data; after 10 wrong passwords the link locks.
13. **Dashboard consistency (FR-019, SC-006)**: for ten dates, both views and two scopes, compare
    `/positions/net-worth` with the dashboard (F07) figures once F07 exists; until then compare with the
    balance sheet totals.
14. **Isolation (FR-020, SC-008)**: with two households, every report, export, guest and link endpoint refuses
    cross-household ids; a member cannot read another member's scope; a guest of one household sees
    nothing of another.
15. **Performance (SC-005)**: load the 5-year fixture and time the annual pack (generation under 10 s,
    export under 30 s in total) and the one-minute owner flow (choose year → pack → export).

## Pre-ship UI checklist

Follow `DESIGN_RULES.md`: tokens only, components from the inventory, the four new components with every
state, WCAG 2.2 AA in light and dark (axe in Playwright), check status conveyed by icon and text, brand
voice for notes and failures.

## Decisions affecting validation

Owner decisions of 2 Dec 2026 (accept plan defaults, plan.md Q1–Q10) fix the expected results: scenarios 2, 8,
11 and 13 use Q1 (final only when the months are locked), Q3 (tax packs added when F14 exists), Q5 and Q6
(foreign-currency and price rules) and Q2 (`positions` shared with the dashboard).
