# Quickstart: validating the Financial Health Score (F013)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md)

This guide proves F013 works end to end once implemented. It lists prerequisites, commands and the
scenarios with expected results, and contains no implementation code. All amounts are test values;
no real data is used (CLAUDE.md, "No real financial data").

## Prerequisites

- Everything in the F01 and F02 quickstarts ([../001-ledger-core/quickstart.md](../001-ledger-core/quickstart.md),
  [../002-account-management/quickstart.md](../002-account-management/quickstart.md)).
- The providers named in the plan's dependency table exist, or their ports are bound to the fixture
  fakes below. Scenarios 1–8 run on fakes alone; scenario 9 needs the real net worth dashboard (`010`).

## Setup

```powershell
docker compose up -d postgres redis minio
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household
```

```powershell
cd backend; uv run python manage.py seed_health_fixture --scenario spec-worked-example
```

`seed_health_fixture` loads the fixed figures from `tests/fixtures/anonymised/f13/` behind fake
ports: income ₹1,80,000.00 a month, savings rate 25%, EMIs ₹49,115.00, essential spending
₹60,000.00, available plus accessible ₹3,54,000.00, investments ₹10,86,000.00, total assets
₹14,90,000.00. Other scenario names: `investments-unknown`, `three-unknown`, `zero-income`,
`stale-account`, `twelve-months`.

```powershell
cd frontend; pnpm install; pnpm generate:api; pnpm dev
```

## Scenarios

| # | Scenario | Steps | Expected |
|---|---|---|---|
| 1 | Hand-computed score (US1, SC-001) | Load `spec-worked-example`; `GET /health-score` | Savings 87.5, debt 81.8 (DSR 27.3%), liquidity 63.3 (3.24 months), investments 100 (72.9%); weights 25% each; contributions sum to the total; score 83; each component lists inputs with source and as-of date |
| 2 | Unknown is not zero (US2, SC-002) | Load `investments-unknown` | Investments `unknown` with a reason and message, no score value; score 78, `partial`, "75% of weight known" |
| 3 | No score below half (US2) | Load `three-unknown` | `status: none`, no score, known components still listed with what is missing |
| 4 | Zero income (US2) | Load `zero-income` | Savings and debt unknown (not applicable), not 0 or infinite |
| 5 | Stale inputs (US2) | Load `stale-account` (35+ days unreconciled) | Affected components `is_stale` with the account named; score unchanged |
| 6 | Settings (US3) | `PUT /health-score/settings` weights 20/25/35/20; then weights totalling 99 | First: new version, score recomputed with new weights. Second: 422 stating the difference. A changed liquidity band (100 at 9 months) shows the new curve; `POST /health-score/settings/reset` restores defaults; every change audited |
| 7 | Optional components (US3) | Give credit utilisation a weight | It is included from the cards port (lower is better); other weights must still total 100 |
| 8 | Gaps (US5, SC-006) | `GET /health-score/components/liquidity` and `/debt` on scenario 1 | Liquidity: ₹3,00,690.00 more available money reaches 6 months. Debt: EMIs ₹13,115.00 lower reaches the 20% band. A component at 100 has no gap. Gap text passes the no-action deny-list test |
| 9 | History and explanation (US4, SC-003, SC-004) | Load `twelve-months`; `GET /health-score/history`; `.../history/{month}/explanation` | 12 month-end points; each equals a fresh computation; every explanation's `parts` sum exactly to `change`; viewing "at the time" vs "current" states which view; a past month with a back-dated posting returns `facts_changed` with the differing inputs and the stored snapshot untouched |
| 10 | Month-to-date | Open the score mid-month | Labelled month-to-date; window shows the completed months used |
| 11 | Scope and basis | Member requests household scope | 403; member's own scope returns only their figures; legal basis returns a different result with items held by others marked |
| 12 | Isolation (SC-007) | Run the isolation suite | Every endpoint refuses cross-tenant and cross-member access |

## Commands

Run each with an explicit timeout set from an estimate (constitution, Bounded run time); measure
the first run and report estimate and actual.

```powershell
cd backend; uv run pytest tests/unit/health tests/property/health -x --timeout=120
```

```powershell
cd backend; uv run pytest tests/integration/health tests/isolation tests/contract -k health --timeout=300
```

```powershell
cd backend; uv run pytest tests/acceptance/health --cov=pfm.health --cov-branch --cov-fail-under=100 --timeout=300
```

```powershell
cd backend; uv run lint-imports
```

```powershell
cd frontend; pnpm test; pnpm exec playwright test health-score --project=chromium
```

## Done when

- Scenarios 1–12 pass and the 100% line and branch coverage gate holds for `pfm.health` and the
  health frontend files.
- Accessibility: axe reports zero violations on the four screens in light and dark mode, and the
  score, band and unknown states are never conveyed by colour alone.
- The OpenAPI contract diff is clean and import-linter reports no boundary violations.
