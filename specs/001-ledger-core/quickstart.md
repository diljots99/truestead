# Quickstart: validating Ledger Core (F01)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md)

This guide proves F01 works end to end once it is implemented. It lists the setup, the commands, and
the scenarios with their expected results. It contains no implementation code.

## Prerequisites

- Docker Desktop (or Docker Engine) with Compose v2
- Python 3.13 with `uv`; Node 22 LTS with `pnpm`
- A `.env` created from `.env.example` (never committed)

## Setup

```powershell
docker compose up -d postgres redis minio
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household
```

```powershell
cd frontend; pnpm install; pnpm generate:api; pnpm dev
```

`seed_dev_household` creates one household (owner + one member, test credentials written to the
untracked `.env.dev-users` file), the system ledger accounts, the India starter category tree, an
"HDFC Savings" asset account and an "ICICI Card" liability account.

## Automated gates (all must pass)

```powershell
cd backend; uv run pytest --cov --cov-branch --cov-fail-under=100
```

```powershell
cd backend; uv run lint-imports; uv run ruff check; uv run mypy .
```

```powershell
cd backend; uv run pytest -m property --hypothesis-profile=nightly
```

```powershell
cd frontend; pnpm test --coverage; pnpm exec playwright test
```

```powershell
cd backend; uv run python manage.py audit_verify_chain
```

## Scenario walkthrough

Use the web app at `http://localhost:3000` signed in as the owner, or the API at
`http://localhost:8000/api/v1` (every creating POST needs an `Idempotency-Key` header).

| # | Scenario (spec reference) | Steps | Expected result |
|---|---|---|---|
| 1 | Everyday expense (US1-1) | Opening balance ₹10,000.00 on HDFC Savings; record ₹450.00 Groceries expense | Balance ₹9,550.00; Groceries ₹450.00; trial balance nets to 0.00; entry status Inferred, source "owner entry" |
| 2 | Unbalanced journal refused (US1-2) | Draft journal: D ₹1,000.00 / C ₹900.00; post | `422`, code `unbalanced_entry`, detail names the ₹100.00 difference; draft remains editable |
| 3 | Uncategorised (US1-4) | Record an expense with no category | Appears in the uncategorised list and in totals under Uncategorised |
| 4 | Correct by reversal (US2-1, US2-3) | Correct the ₹450.00 entry to ₹540.00 | Original, reversal and replacement linked in one correction group; only ₹540.00 counts; audit shows who and why |
| 5 | Edits refused (US2-2) | `PATCH` a posted entry; also try a direct SQL `UPDATE` as the app role | `409` from the API; the database trigger raises an error |
| 6 | Recategorise (US2-4) | Change the line's category to Household | New tag version and audit record; no new journal entry; old category visible in history |
| 7 | Card payment is a transfer (US3-1) | Card payment ₹12,000.00 from HDFC Savings to ICICI Card | Both balances move; income and expense totals unchanged |
| 8 | Split with receivable (US4-1, US4-3) | ₹3,200.00 split 2,500 / 500 / 200; then ₹2,000.00 dinner with ₹1,000.00 owed by a friend | One account movement each; category parts correct; ₹1,000.00 receivable from the friend |
| 9 | Opening balances (US5) | ₹25,000.00 savings and ₹8,000.00 card as of 01-Apr-2026 | Card shown as owed; opening-balance equity balances both; trial balance 0.00 |
| 10 | Recurring rent (US6) | Monthly ₹15,000.00 rent due on the 5th; post an actual ₹15,500.00 on the 6th and confirm | Expected entry never changes balances; fulfilled with a ₹500.00 difference; no second entry |
| 11 | Attachments (US8) | Attach the same receipt PDF twice; download it | One document (same SHA-256); download is byte-identical |
| 12 | Optional locking (US9) | With locking off, post a late October entry; turn locking on, lock October, try again; unlock | First accepted; second `422` `period_locked`; unlock asks for re-authentication and a reason |
| 13 | Member access (FR-040a–c, SC-011) | Sign in as the member, who is linked only to HDFC Savings | Sees only HDFC Savings entries; the card side of a card payment shows "another household account"; a ₹5,000.00 transfer the member records to "another household account" posts against Transfer in transit, shows as awaiting counterpart, and the owner links the other side; every action audited with the member's identity |
| 14 | Tenant isolation (SC-010) | Run the isolation test suite | 100% of cross-household requests refused (`404`), including with RLS forced on |
| 15 | Idempotency (FR-036) | Send the same expense POST twice with one key | One entry; second response identical to the first |

## Performance check (SC-006)

```powershell
cd backend; uv run python manage.py seed_volume --entries 50000 --years 2
```

```powershell
cd backend; uv run pytest -m performance
```

Expected: account balance with supporting entries for any date in under 2 seconds; trial balance nets to
zero at every month-end (SC-001).
