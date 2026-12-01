# Quickstart: validating Accounts & Reconciliation (F02)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md)

This guide proves F02 works end to end once it is implemented. It lists the prerequisites, the
commands, and the scenarios with their expected results. It contains no implementation code. All
amounts are test values. No real account numbers or statements are used anywhere (CLAUDE.md, "No
real financial data").

## Prerequisites

- Everything in the F01 quickstart ([../001-ledger-core/quickstart.md](../001-ledger-core/quickstart.md)).
- The F01 user stories F02 builds on are implemented: US2, US3, US5, US6, US7, US8 and US9 (see
  plan.md, "Dependency on F01 completion").
- `.env` has the F02 key variables (names only in `.env.example`): the per-tenant key-encryption
  key used for account numbers and the blind-index key.

## Setup

```powershell
docker compose up -d postgres redis minio
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household
```

```powershell
cd backend; uv run python manage.py load_exchange_rates --sample
```

```powershell
cd frontend; pnpm install; pnpm generate:api; pnpm dev
```

`load_exchange_rates --sample` loads a stored, anonymised ECB sample file from
`tests/fixtures/anonymised/f02/ecb-sample.xml`. Use `--history` to load the full ECB history file.
`seed_dev_household` (extended for F02) adds people "Self", "Spouse" and "Mother" alongside the F01
seed.

## Automated gates (all must pass)

```powershell
cd backend; uv run pytest --cov --cov-branch --cov-fail-under=100
```

```powershell
cd backend; uv run lint-imports ../.importlinter; uv run ruff check; uv run mypy .
```

```powershell
cd backend; uv run pytest -m property --hypothesis-profile=nightly tests/property/accounts
```

```powershell
cd backend; uv run pytest tests/acceptance/accounts tests/isolation tests/contract
```

```powershell
cd frontend; pnpm test --coverage; pnpm exec playwright test accounts
```

Expected: every command exits 0; coverage is 100% line and branch; import-linter reports the
`accounts` module uses only `ledger.application`, `identity.application`, `audit.application` and
`documents.application`.

## Validation scenarios

Each scenario names the spec acceptance scenario it proves. Run each one through the UI, or through
the API with the generated client. The acceptance test suite automates all of them.

### 1. Register accounts with holders (US1; FR-001–FR-010, FR-035)

1. Create "HDFC Savings", account number `000011112222` (test value), opening balance ₹25,000.00 on
   2026-04-01, holder Self 100%.
   **Expect**: the list shows `••2222` and ₹25,000.00; an opening-balance entry exists in F01.
2. Create "Joint Savings", opening balance ₹40,000.00, Self 50% and Spouse 50%.
   **Expect**: total ₹40,000.00, my share ₹20,000.00.
3. Create "Mother's Savings", ₹10,000.00, legal Mother 100%, responsibility Self 100%.
   **Expect**: responsibility view: my share ₹10,000.00; `basis=legal`: ₹0.00; "Held in someone
   else's name" badge in both views.
4. Try holders Self 60% and Spouse 30%.
   **Expect**: `422 shares_not_100`, with "10% unassigned".
5. Fetch every account endpoint and the list.
   **Expect**: no response contains `000011112222`. Call `reveal-number` without re-auth: `401`.
   After re-auth: `200` with the full number, `Cache-Control: no-store`, and one
   `account_number.revealed` audit record. The sixth reveal within an hour returns `429`.
6. Create another HDFC savings account ending `2222`.
   **Expect**: `201` with a `possible_duplicate` warning.
7. Add a holding version from 2026-07-01 with Self 50% and Spouse 50% on "HDFC Savings".
   **Expect**: my share as of 2026-06-30 uses 100%, and as of 2026-07-01 uses 50%. Spouse's member
   login can now see the account; before 2026-07-01 it could not.

### 2. Reconcile a statement (US2; FR-011–FR-016, FR-018)

1. Post October activity on "HDFC Savings" so the ledger balance on 2026-10-31 is ₹18,240.00.
   Record a statement from 2026-10-01 to 2026-10-31, closing ₹18,240.00. Clear all lines, then
   reconcile.
   **Expect**: the statement is `reconciled`; the cleared entries gain a `Verified` status.
2. Record the same month with closing ₹18,000.00.
   **Expect**: `409 statement_overlap`. Resend with `supersedes_id`. Reconcile returns
   `409 not_balanced` with a difference of ₹240.00, the unmarked lines and the boundary lines.
3. From the reconciliation view, add a ₹240.00 bank charge with `missing-entry`.
   **Expect**: the entry is posted with the statement as its source and cleared; the difference is
   ₹0.00; reconcile succeeds.
4. Post a back-dated expense dated 2026-10-15.
   **Expect**: in the same request, the October statement (and every later reconciled statement)
   becomes `broken`, naming that entry; the coverage map shows October as broken.
5. Record a November statement whose opening balance differs from October's closing balance.
   **Expect**: accepted with `chain_gap` set.
6. Clear a line dated 2026-11-02 on the October statement.
   **Expect**: `422 line_outside_period`, naming the entry's date and the statement's period.
7. Attach a test PDF to the November statement.
   **Expect**: the statement shows its source file. Uploading the same file again links the existing
   document. Attaching to a reconciled statement returns `409`.

### 3. Own-account transfers (US3; FR-021–FR-026, SC-002, SC-003)

1. Record ₹10,000.00 out of HDFC on 2026-11-05 and ₹10,000.00 into SBI on 2026-11-06, separately
   (the inflow categorised as income by mistake).
   **Expect**: a proposal appears with reasons `same_amount` and `days_apart(1)`. Confirming
   reclassifies the income side (a `Derived` entry, no edits), links both sides, and November income
   and expense totals each fall by ₹10,000.00.
2. Record two ₹5,000.00 inflows on the same day and one ₹5,000.00 outflow.
   **Expect**: two proposals listing each other as competing; nothing is auto-linked.
3. Record a ₹10,000.00 out and a ₹10,000.00 in carrying the same UPI reference `412345678901`, with
   no other candidates.
   **Expect**: within 10 s, a match with `method=auto` appears in the review list. Unlink it with a
   reason: both sides become one-sided transfers again, and the unlink is audited.
4. Record ₹10,000.00 out and ₹9,990.00 in.
   **Expect**: a proposal with `fee_difference` ₹10.00. Confirming posts a ₹10.00 "Transfer fees"
   expense.
5. Pay the ICICI card bill from HDFC.
   **Expect**: savings falls, the card's amount owed falls, and no expense is recorded.
6. Record a transfer to an account that is not tracked.
   **Expect**: no proposal; the entry appears under "Outside transfers". Classify it as a loan to
   Mother: a reclassification moves it to Receivables from persons with Mother as the person, and
   nothing is edited. Classify another as a gift: it moves to the chosen expense category.
7. Run the representative-month acceptance test.
   **Expect**: at least 95% of true transfers are auto-linked or proposed, 0 wrong auto-links, and
   ₹0.00 of transfers in income and expense totals.

### 4. Coverage (US4; FR-019, FR-020, SC-004)

With the clock fixed at 2026-11-20, an account opened on 2026-04-01 and reconciled statements for
April, May, June and August:

- **Expect**: March `not_applicable`; April–June and August `reconciled`; July, September and
  October `missing`; November `not_yet_due`.
- A statement from 2026-10-15 to 2026-11-14 makes October `partial`, with the uncovered range 1–14
  October.
- `GET /coverage` lists every gap across accounts, oldest first.
- Fixed deposits and cash wallets do not appear as missing (`statements_expected` is false).

### 5. Fixed and recurring deposits (US5; FR-027–FR-031)

1. Open a ₹1,00,000.00 FD from HDFC at 7.10%, quarterly compounding, cumulative, 12 months.
   **Expect**: HDFC falls by ₹1,00,000.00; the FD shows ₹1,00,000.00; a transfer (not an expense).
   The projection is labelled "Projection" and states the rate, compounding and method.
2. Record an interest credit of ₹1,750.00 gross with ₹175.00 TDS on a payout FD.
   **Expect**: ₹1,750.00 interest income, ₹175.00 to "Tax deducted at source", ₹1,575.00 to the
   linked account.
3. Close prematurely with a payout below balance.
   **Expect**: the shortfall is posted as "Premature closure penalty"; the payout is a transfer; the
   FD is closed.
4. Renew an FD.
   **Expect**: a successor deposit with `predecessor_id`; the old one is closed; history is intact.
5. Open an RD at ₹5,000.00 a month.
   **Expect**: an F01 recurring item with monthly expected instalments. Confirming one posts a
   transfer into the RD.

### 6. Cash (US6; FR-017)

With a cash wallet at ₹3,000.00, record a count of ₹2,650.00.
**Expect**: a proposed ₹350.00 shortfall. Settling with "Unrecorded spending" posts the
adjustment, and the count shows as the wallet's reconciliation for that date. An ATM withdrawal from
HDFC is proposed as a transfer into the wallet.

### 7. Lifecycle (US7; FR-032–FR-034)

- Close an account at ₹0.00: it is closed, hidden from the default list, and still in history and
  coverage up to its close date.
- Close an account at ₹500.00: `409 balance_not_zero`. Repeat with `final_transfer_to_account_id`:
  the transfer and the close happen in one transaction.
- Replace a card with a new card account: `successor_id` is set; both are traceable.
- Post to a closed account: refused by F01. Reopen with a reason (audited), then post.

### 8. Foreign currency (FR-005a–FR-005c, SC-008a)

1. Create a USD account with an opening balance of $1,000.00 on a date with a sample ECB rate.
   **Expect**: the balance is $1,000.00; the INR value uses the cross rate, showing the rate date and
   "ECB".
2. Ask for the INR value on a date more than 4 days after the last rate in the sample.
   **Expect**: `inr_value: null`, `status: unknown`, and the total is `incomplete: true`.
3. Move ₹83,500.00 from HDFC to the USD account, received as $1,000.00.
   **Expect**: a `currency_exchange` proposal with the implied rate. Confirming links one exchange;
   income and expense are ₹0.00.
4. Exchange $500.00 back at a different rate.
   **Expect**: a `realised_fx` entry to "Exchange gains and revaluation", not income. Revaluation
   appears on its own line.

### 9. Isolation and secrets (FR-036, FR-037, SC-007, SC-009)

- A second seeded household requests every F02 endpoint with the first household's ids.
  **Expect**: `404` every time, including with the ORM filter bypassed (RLS forced).
- A member who is neither holder nor responsible requests an account.
  **Expect**: `404`. Entries touching that account show "another household account".
- The schema scan test finds no property named like `password`, `pin`, `cvv`, `otp` or a full
  account number in any response schema.
- `SELECT` on `financial_account` shows only ciphertext, `last4` and the index; no plaintext number
  appears in the database or the logs.

## Usability checks (SC-001, SC-008; manual, recorded in checklists/usability.md)

- **Registration**: 5 participants with no accounting background each register a joint account with
  holders. Target: under 2 minutes each, and at least 90% succeed on the first attempt.
- **Month-end**: one participant reconciles the 8 statements of the representative month. Target:
  under 15 minutes in total.

## Done when

All automated gates pass; scenarios 1–9 behave as described; the usability targets are met and
recorded; Playwright with axe reports zero accessibility violations on `/accounts`, `/accounts/[id]`,
the reconcile screen, `/coverage` and `/transfers` in light and dark mode.
