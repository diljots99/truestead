# Quickstart: validating Cash Flow Forecasting (F11)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md)

This guide proves F11 works end to end once it is implemented. It lists the prerequisites, the
commands, and the scenarios with their expected results. It contains no implementation code. All
amounts are test values. No real account numbers or statements are used anywhere (CLAUDE.md, "No
real financial data").

## Prerequisites

- Everything in the F01 and F02 quickstarts ([../001-ledger-core/quickstart.md](../001-ledger-core/quickstart.md),
  [../002-account-management/quickstart.md](../002-account-management/quickstart.md)).
- The source features F11 reads are implemented: F04 (spend history, recurring candidates), F19 (card
  bills), F05 (EMI schedules), F10 (obligations and alerts), F06 (SIPs) and F07 (net worth, actual
  savings). If one is missing, its adapter returns nothing and the forecast says "not yet tracked";
  scenarios 1–3 can then be run with the seeded fixture alone (the fixture supplies fake ports).
- `.env` needs no new variables.

## Setup

```powershell
docker compose up -d postgres redis minio
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household --with-forecast-history
```

```powershell
cd frontend; pnpm install; pnpm generate:api; pnpm dev
```

`--with-forecast-history` loads the anonymised fixture `tests/fixtures/anonymised/f11/`: 12 months of
history for 3 liquid accounts (HDFC savings, SBI savings, cash), a monthly salary, a home-loan EMI, a
personal-loan EMI, two cards, a SIP, utilities, an annual premium, two one-off outliers, a planted
shortfall (an EMI due 10 days ahead with no inflow before it) and a salary credit that is a few days
late. It starts a fresh forecast run.

## Automated gates (all must pass)

Each command is started with an explicit timeout set from an estimate (constitution, Development
Workflow). Measure the unit run first, then scale.

```powershell
cd backend; uv run pytest tests/unit/forecast tests/property/forecast --cov=pfm.forecast --cov-branch --cov-fail-under=100
```

```powershell
cd backend; uv run pytest tests/integration/forecast tests/isolation tests/contract tests/acceptance/forecast
```

```powershell
cd backend; uv run lint-imports; uv run ruff check; uv run mypy .
```

```powershell
cd frontend; pnpm test; pnpm e2e --grep forecast
```

## Scenario 1: the 90-day outlook (US1, FR-001, FR-005, SC-001, SC-005)

1. Open `/forecast`.
2. Expect: a "Projection" label, the freshness line, and horizon cards for 30, 60, 90 days, 6 months
   and 12 months, each showing an expected balance and a "low to high" range. The page is usable within
   10 seconds.
3. Open **Items**. Each row shows date, amount or range, account, source and Exact or Estimated.
4. Check by hand for one account and one horizon: starting balance + inflows − outflows − everyday
   spending equals the headline figure. The property test `balance identity` asserts this for every
   day.
5. Open **Assumptions**: starting balances with dates, each income and obligation with its source, the
   spending method and period, and what is held constant. Press "Recompute"; the figures and the input
   hash are identical (FR-007).

## Scenario 2: a shortfall flag and its fix (US2, FR-010, FR-010a, FR-011, SC-002)

1. In the seeded data HDFC savings holds ₹28,000.00 and a ₹32,500.00 EMI is due in 10 days with no
   inflow before it.
2. Expect an open flag on that date for HDFC savings: lowest balance −₹4,500.00, cause "home-loan EMI",
   other accounts with surplus listed, and the guidance "move ₹4,500.00 from SBI savings to HDFC savings
   by <date>", labelled guidance. Nothing is moved.
3. Expect a low-balance alert queued through F10 (flag is within 30 days).
4. Set a ₹10,000.00 minimum on HDFC savings: a "below minimum" flag appears for earlier dates.
5. Record a ₹4,500.00 transfer through the ledger (F01/F02). Within a minute the run refreshes, the flag
   clears and the F10 alert is cleared.
6. Replay the acceptance fixture: every planted account-level shortfall is flagged at least 7 days
   ahead.

## Scenario 3: salary window and late salary (US4, FR-012, FR-017)

1. Take an account whose balance dips below zero two days before the expected salary and recovers when
   it arrives: expect no flag. Make the dip last past the window: expect a flag.
2. In the fixture the salary is late: expect it listed as "expected, not yet received", projected for
   tomorrow, and the income status shows the balances and any new flags if it arrives 7 days after its
   expected date.
3. Detected salary: expect a proposal (amount of the latest credit, typical day, observed range). Confirm
   it; expect one F01 recurring item and the salary in the forecast. Dismiss another proposal; it does not
   return.

## Scenario 4: disposable income, savings and the six-month position (US3, US5, SC-004)

1. Open **Disposable income** for the fixture: expected income, committed outflows (each opening its
   source), disposable income, and SIPs listed separately afterwards.
2. Switch "actual month" and "monthly equivalent": the annual premium moves between its month and a
   twelfth of its amount in every month.
3. Check against hand figures for the stated inputs (salary ₹1,80,000, committed ₹65,500 gives
   ₹1,14,500). Check that the month after a loan's final EMI no longer includes it.
4. Open **Year-end savings**: actual to date plus projected to 31 March, shown separately. Open the
   six-month position: current net worth plus projected savings, investments at today's value, loan
   outstanding from F05; the same figures come from `forecast.application.public.six_month_position()`.

## Scenario 5: scenarios never change the base (US7, FR-018, SC-007)

1. Create a scenario with a ₹1,50,000.00 outflow on 10 Feb from HDFC savings and a paused ₹5,000.00 SIP
   for three months.
2. Compare: balances from 10 Feb are ₹1,50,000.00 lower than base, the paused SIP instalments are absent
   in the scenario only, and any new flags are listed.
3. Reload `/forecast`: base figures and the run's input hash are unchanged. Add a planned base item
   ("owner-planned"): it appears in the base.

## Scenario 6: spending estimates and outliers (US6, FR-004)

1. Open **Spending**: per-category typical monthly amount with low and high, the method and months used.
2. The two seeded one-off items (a laptop, a gift) are listed as outliers. Include one: the estimate and
   the forecast change; the base hash changes because an input changed.
3. For a household with no history: expect "everyday spending is not included" and known items only.

## Scenario 7: accuracy (US8, FR-020, FR-021, SC-003)

1. With fewer than 8 measured weekly comparisons: expect "Not enough history yet".
2. Run the replay command to make weekly checkpoints over 6 months of fixture history and measure them:

   ```powershell
   cd backend; uv run python manage.py replay_forecast_history --weeks 26
   ```

3. Expect typical error in rupees and percent and the share within range (at least 75%). A large miss
   lists its causes from the actual transactions.

## Scenario 8: stale data, currency and visibility (FR-009, FR-024, Q13)

1. Leave an account without a reconciled statement for 40 days: expect a warning naming the account.
2. A foreign-currency account is projected in its own currency; the INR total uses the latest rate and
   says so. With no rate, the account is excluded from the INR total with a warning.
3. Sign in as a restricted member: totals, flags and items cover only visible accounts and say so.
4. Run the isolation suite: every forecast endpoint refuses another household's data (SC-009).

## What done looks like

- All gates above pass with 100% line and branch coverage.
- Every output in scenarios 1–8 matches its expected result on the anonymised fixture.
- The pre-ship UI checklist in `DESIGN_RULES.md` is complete, including axe with zero violations in light
  and dark mode, and the chart table view.
- Cross-feature tasks T131–T133 in [tasks.md](tasks.md) are done or tracked in the other features' task lists. Plan questions Q1–Q14 are resolved (owner decision 2 Dec 2026).
