# Quickstart: validating the EMI Optimizer (F13)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md)

This guide proves F13 works end to end once implemented. It lists prerequisites, commands and scenarios
with expected results, and contains no implementation code. All data is synthetic
(CLAUDE.md, "No real financial data") and comes from `tests/fixtures/anonymised/f13/`.

## Prerequisites

- Everything in the F01 quickstart ([../001-ledger-core/quickstart.md](../001-ledger-core/quickstart.md)).
- F05 (loans) available, or its contract fake (plan Q1). F07, F08, F10, F11, F12, F14, F19 are optional:
  where absent, the fallbacks in the plan's dependency table apply and the scenarios below note the
  difference.
- No new environment variables. `.env.example` is unchanged.

## Setup

```powershell
docker compose up -d postgres redis
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household
```

```powershell
cd backend; uv run python manage.py load_f13_fixtures --sample
```

The sample household has: available and accessible money ₹9,50,000.00, emergency target
₹6,54,690.00, dues ₹95,000.00 in 30 days; a home loan at 8.50% (old regime, 30% marginal rate, interest
within the limit), a personal loan at 13.50% with 2% + 18% GST charge, a card EMI at 15% and a gold
loan at 9%.

## Run the checks

```powershell
cd backend; uv run pytest tests/unit/optimizer tests/property/optimizer tests/acceptance/optimizer -q --timeout=300
```

```powershell
cd backend; uv run pytest tests/integration/optimizer tests/contract tests/isolation -q --timeout=600
```

```powershell
cd frontend; npm run test; npm run e2e -- optimizer
```

Time budgets (Constitution: bounded run time): estimate 30 s for the unit and property suites and
2 min for acceptance; report the actual time, and treat a run far over estimate as a defect.

## Scenarios

| # | Scenario | Expected |
|---|---|---|
| 1 | `GET /optimizer/capacity` on the sample | `capacity` ₹2,00,310.00 with the four parts shown; `limiting_reason` `tier` (US1-1) |
| 2 | Fixture adds a forecast dip below zero on a date | `capacity` reduced to keep the low path non-negative; `limiting_date` is that date (US1-2) |
| 3 | No emergency goal | Target computed by the F08 method, `confirm_needed` true (US1-3) |
| 4 | Capacity ≤ 0 | `capacity` 0 and `shortfall` shows by how much (US1-4) |
| 5 | Evaluate an amount above capacity | Analysis runs; `breach` shows reserve and forecast shortfall (US1-5, SC-003) |
| 6 | `GET /optimizer/loan-costs` | Effective rates 5.95%, 13.50%, 15.00%, 9.00%; personal-loan charge 2.36% of the prepaid amount; net saving per ₹1 shown (US2) |
| 7 | Home-loan interest above the deduction limit | Marginal saving shown at the full 8.50%; new regime gives 8.50% (US2-2, US2-3) |
| 8 | Loan in lock-in, or amount below minimum | `not_eligible` with reason and `eligible_from` (US2-5) |
| 9 | Card revolving balance and zero-interest private loan | Revolving ranks first; zero-interest has 0% and ranks last (US2-6, US2-7) |
| 10 | `POST /optimizer/evaluations` for ₹2,00,000 | Avalanche, snowball, owner order and mixed strategies, each with allocation, interest saved, payoff dates, debt-free date, EMI change; best per objective marked (US3-1..3) |
| 11 | Parity: each single-loan allocation vs F05's calculator | Equal to the paisa (US3-6, SC-002) |
| 12 | Rank "EMI freed soonest" first | Proposal changes accordingly; response states what it gives up on interest saved and debt-free date (US3-4) |
| 13 | Move ₹50,000 between loans via `allocation_override` | All objectives update; response in under 300 ms (US3-4a) |
| 14 | Repeat any evaluation with identical inputs | Identical response body (SC-006) |
| 15 | Both options for one allocation | Reduce-tenure has larger interest saved and a new end date; reduce-EMI shows new EMI and disposable-income increase; F11/F12 absent shows "Unknown" (US4) |
| 16 | Alternative return 5.08% then 6.50% | Home loan +0.87 pp, then −0.55 pp; source labelled; no alternative given uses F08 defaults and says so (US5) |
| 17 | Monthly extra ₹10,000 | Interest saved and debt-free date per strategy, rollover stated; months over the forecast surplus flagged (US6) |
| 18 | Save an analysis, record a prepayment in F05, open `/recomputation` | Saved figures unchanged; current result reflects the new outstanding; changed inputs listed (US7-1, SC-001) |
| 19 | Create a plan from the proposal, record a matching prepayment in F05 | Item progress becomes `done`; recorded amount equals F05's record (FR-010b) |
| 20 | Plan with monthly extras and `remind` on | F10 reminders created; abandoning the plan removes them; no payment is initiated |
| 21 | Stale loan (no reconciled statement in 3 months) | Result and loan flagged `stale_data`; message on the first line (FR-017) |
| 22 | Unknown marginal rate | Tax effect not applied, shown as unknown, assumption listed; nothing guessed |
| 23 | Contract test | No schema property resembles a payment link or initiation; every result has `disclaimer` and `assumptions` (FR-016, SC-004) |
| 24 | Isolation | Another household or a member without loan visibility gets 404 for analyses and plans, and loans they cannot see are absent from results (SC-007) |
| 25 | Frontend | Workbench shows capacity and the proposal at once; keyboard-only ranking; axe clean in light and dark; no raw colours (DESIGN_RULES.md checklist) |

## Expected outcome

All checks pass at 100% line and branch coverage, the OpenAPI diff is clean, and a person can read
"how much can I safely prepay" and "which loan first" within 30 seconds of opening the optimizer
(SC-005, measured in the Playwright run).
