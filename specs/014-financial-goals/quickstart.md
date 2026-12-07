# Quickstart: validating Financial Goals (F14)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md)

This guide proves F14 works end to end once it is implemented. It lists the prerequisites, the commands
and the scenarios with their expected results. It contains no implementation code. All amounts are test
values. No real account numbers or statements are used anywhere (CLAUDE.md, "No real financial data").

## Prerequisites

- Everything in the F01 and F02 quickstarts ([../001-ledger-core/quickstart.md](../001-ledger-core/quickstart.md),
  [../002-account-management/quickstart.md](../002-account-management/quickstart.md)).
- F02 is implemented (balances, owner shares, lifecycle events, deposit terms, exchange rates).
- The upstream ports are wired to real adapters when F06 (holdings), F07 (liquidity tiers, average
  savings), F11 (disposable income), F12 (essential spending) and the EMI totals exist. Until then the
  scenarios run against the **fake adapters** shipped with the test fixtures, and any scenario that
  needs a missing provider is marked "needs upstream" below. A missing provider must show Unknown, never
  zero (scenario 11).
- No new environment variables.

## Setup

```powershell
docker compose up -d postgres redis minio
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household
```

```powershell
cd backend; uv run python manage.py seed_goals_fixture
```

```powershell
cd frontend; pnpm install; pnpm generate:api; pnpm dev
```

`seed_goals_fixture` (a development-only command added by F14) loads the anonymised household from
`tests/fixtures/anonymised/f14/`: an SBI savings account of ₹2,20,000.00, an HDFC savings account, an FD
of ₹1,14,000.00, a mutual fund holding, eight months of flows, and the people Self (owner), Spouse and
Mother (members). It also seeds the default growth rates.

## Automated gates (all must pass)

```powershell
cd backend; uv run pytest --cov --cov-branch --cov-fail-under=100
```

```powershell
cd backend; uv run lint-imports ../.importlinter; uv run ruff check; uv run mypy .
```

```powershell
cd backend; uv run pytest -m property --hypothesis-profile=nightly tests/property/goals
```

```powershell
cd backend; uv run pytest tests/acceptance/goals tests/isolation tests/contract
```

```powershell
cd frontend; pnpm test --coverage; pnpm playwright test goals
```

The import-linter contracts must forbid `pfm.goals` from importing any other module's models and any
ledger write interface.

## Validation scenarios

Each scenario names the user story or requirement it proves. Expected values are hand-computed in the
spec.

1. **Goal backed by real money (US1, SC-001).** As Self, create household goal "Wedding", target
   ₹8,00,000.00, target date 01 Dec 2027. Link the SBI savings account (balance ₹2,20,000.00) and
   earmark ₹1,00,000.00 from HDFC savings.
   *Expect*: progress ₹3,20,000.00 (40.0%), two sources each with balance and as-of date, progress
   labelled as fact. The HDFC balance is unchanged, the ledger line count is unchanged, and HDFC's free
   balance is its balance less ₹1,00,000.00.
2. **Over-earmark waterfall (US1 scenario 3, SC-006).** Earmark ₹1,00,000.00 for Wedding and
   ₹50,000.00 for a lower-priority "Vacation" on an account with ₹1,20,000.00. *Expect*: the account is
   flagged over-earmarked by ₹30,000.00; Wedding counts ₹1,00,000.00; Vacation counts ₹20,000.00 and
   shows a ₹30,000.00 shortfall. Swap the priorities and the result swaps.
3. **Exclusivity (US1 scenario 5).** Try to link the SBI account to a second goal. *Expect*: refused with
   a plain-language message offering earmarks instead. Try to earmark it: refused (OQ-2).
4. **Holding at market value (US1 scenario 4; needs upstream F06).** Link a fund holding. *Expect*:
   counted at market value with the NAV date, cost shown alongside.
5. **No money linked (US1 scenario 6).** A new goal with no sources. *Expect*: ₹0.00, "No money linked
   yet", no projection presented as progress.
6. **Emergency fund method (US2, SC-002; needs upstream F12 and EMI totals, or fakes).** Create an
   emergency fund with essential spending ₹60,000.00 and EMIs ₹49,115.00, 6 months. *Expect*: target
   ₹6,54,690.00 with the method in words. Link an FD (₹1,14,000.00) and earmark ₹1,00,000.00: progress
   32.7%. Try to link a pledged or locked source: refused. Set an override: it is used and the computed
   figure stays visible. Run the month-start job twice: one snapshot, with the change and its cause.
7. **Projections (US3, SC-003, SC-004).**
   - Wedding with ₹4,80,000.00 to go and 12 months: required ₹40,000.00 a month (no-growth), labelled
     an estimate with assumptions listed.
   - With an actual average of ₹30,000.00 a month: status "behind", completion in month 16, after the
     target date.
   - Emergency fund with ₹4,40,690.00 to go at ₹20,000.00 a month: completion in month 23 (about
     October 2028).
   - Set a planned contribution: a second projection labelled "Planned" appears.
   - Investment sources: each shows its rate and origin; a no-growth projection is shown alongside.
   - Fewer than 2 months of history and no plan: "not projectable".
   Every projection response has `label: estimate` and at least one assumption.
8. **Contributions and achievement (US4).** Post deposits over three months into a linked account.
   *Expect*: monthly net contributions listed, interest shown separately as growth; when progress
   reaches the target the goal becomes achieved with the date within 60 seconds and an in-app notice.
   A later fall in value leaves it achieved and shows the current value.
9. **Spent and abandoned (US4, FR-017).** Record the wedding as spent against two linked expense
   entries. *Expect*: one atomic change that releases earmarks (free balance returns), ends the sources
   and writes the outcome with target, saved and spent. An abandoned goal does the same with no spend.
   Neither moves money.
10. **Inflation (US5).** A ₹2,00,000.00 vacation in today's money, 24 months out, 6% inflation.
    *Expect*: future target ₹2,24,720.00 with both figures and the rate stated. With no inflation set,
    the goal says "No inflation assumed".
11. **Unknown, not zero (Principle I).** Remove the exchange rate for a foreign-currency source, or make
    a provider unavailable. *Expect*: that source is listed as Unknown with its reason and the total is
    labelled "excludes unknown sources"; no ₹0.00 appears for it. An unavailable essential-spending or
    EMI figure makes the emergency target Unknown.
12. **Overview (US6).** Three goals requiring ₹40,000.00, ₹20,000.00 and ₹15,000.00 a month, with average
    savings ₹60,000.00. *Expect*: required total ₹75,000.00, a stated ₹15,000.00 shortfall, goals in
    priority order, and no recommendation. Reorder goals: the order persists. Overdue goals and goals
    with no target date are listed separately and excluded from the total.
13. **Visibility matrix (FR-001a, SC-007).** As Spouse: cannot create a household goal; can create a
    personal goal funded only from their own accounts; cannot see an unshared household goal's progress
    but sees their own earmarks to it; sees it fully once the owner sets `shared`. As Mother: cannot see
    Spouse's personal goal; Self (owner) sees all. Requests for goals outside the caller's visibility
    return `404`.
14. **Isolation (SC-007).** A user from another household requests every endpoint with this household's
    ids: all refused, nothing leaks, including through list counts and cursors.
15. **Events.** Close a linked account: the source is end-dated with `account_closed` and history stays.
    Mark a linked holding sold (needs upstream F06): the source ends and a prompt asks whether the
    proceeds' account or an earmark should take its place; nothing is linked automatically.

## UI checks (DESIGN_RULES.md pre-ship checklist)

Run for `/goals`, `/goals/new`, `/goals/[id]` (all tabs) and `/goals/settings`:

- Only tokens and inventory components, plus the one new `GoalProgress` with its eight states.
- Facts and projections are visually and textually distinct (facts under a Fact badge with an as-of
  date; projections under an "Estimate" badge with the assumptions list).
- Behind, overdue and over-earmarked states use words and icons, never colour alone; red is not used for
  "behind".
- Light and dark, comfortable and compact; 375 px and 1280 px; keyboard only; screen reader reads money
  correctly; axe shows zero violations; reduced motion respected.
- Copy: sentence case, "₹1,23,450.00", "30 Nov 2026", unknowns shown as Unknown.

## Done when

All automated gates pass; scenarios 1 to 15 pass (those marked "needs upstream" with fakes until the
upstream modules ship, then re-run with the real adapters); the plan.md questions are resolved (owner accepted every default on 2 Dec 2026); and `/speckit-tasks` can be run.

## Implementation notes (T105, T110)

Results of running the scenarios against the fake ports and, where an interface exists, the real adapters.

| Scenario | Proven by | Result |
|---|---|---|
| 1, 2, 3, 5, 6, 10, 12 | `backend/tests/acceptance/goals/test_quickstart_scenarios.py` (hand-computed figures from this file) | pass |
| 4, 15 (holding sold) | `tests/integration/goals/test_real_holdings.py`, `test_sources.py::test_holding_sold_event` | pass; the investments module does not yet publish `HoldingSold` |
| 6 (month-start job twice) | `tests/integration/goals/test_emergency.py` | pass |
| 7 | `tests/integration/goals/test_projection.py`, `tests/unit/goals/test_worked_examples.py` (months 16 and 23, ₹40,000) | pass |
| 8, 9 | `tests/integration/goals/test_completion.py` | pass |
| 11 | `tests/integration/goals/test_flows.py::test_unknown_source_is_not_zero`, `test_emergency.py` | pass |
| 13, 14 | `tests/integration/goals/test_sources.py::test_member_rules`, `tests/isolation/test_goals_isolation.py` | pass |
| 15 (account closed) | `tests/integration/goals/test_real_adapters.py`, `test_sources.py` | pass |

Constitution re-check against the built code: money and rates are `Decimal` end to end (`test_no_float.py`); Unknown stays Unknown and is never shown as zero (scenario 11); goals has no ledger write path and imports no other module's models (`test_boundaries.py`, import-linter contracts); history tables are append-only in the database; every state change writes an audit record (`test_audit_sweep.py`); there is no delete endpoint and no secret field (`test_goals_security.py`). The resolved questions OQ-1 to OQ-17 are implemented at their accepted defaults.
