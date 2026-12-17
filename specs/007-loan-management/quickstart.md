# Quickstart: validating Loan Management (F05)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md)

This guide proves F05 works end to end once it is implemented. It lists the prerequisites, the commands
and the scenarios with their expected results. It contains no implementation code. All amounts are test
values. No real loan numbers or statements are used anywhere (CLAUDE.md, "No real financial data").

## Prerequisites

- Everything in the F01 and F02 quickstarts
  ([../001-ledger-core/quickstart.md](../001-ledger-core/quickstart.md),
  [../002-account-management/quickstart.md](../002-account-management/quickstart.md)).
- F09 documents vault (the SOA originals and pledge receipts live there).
- F01 and F02 extensions listed in plan.md "Dependencies" are in place: `reclassify_split`, the loan
  posting templates, F02 types `loan` and `loan_receivable`, F01 category template v3.
- `.env` has the same key variables as F02 (names only in `.env.example`); no new secret is needed.
- Optional: F03 reader registry and F06 gold valuation. Without them the SOA scenarios use manual
  summary or spreadsheet entry, and the gold-loan LTV shows Unknown (scenario 10 checks that).

## Setup

```powershell
docker compose up -d postgres redis minio
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household
```

```powershell
cd backend; uv run python manage.py seed_dev_loans
```

```powershell
cd frontend; pnpm install; pnpm generate:api; pnpm dev
```

`seed_dev_loans` adds anonymised loans to the dev household: a home loan (floating, outstanding
₹32,40,000.00 on 01-Apr-2026), a personal loan (₹4,80,000.00 at 13.5%), a gold loan in "Mother"'s name
(40 g, 22 carat), a credit line, a friend loan, and loads the anonymised SOA fixtures from
`tests/fixtures/anonymised/f05/`.

## Automated checks

Each command has a timeout set from an estimate (constitution, Bounded run time). Estimates are
measured on the first run and recorded in the PR.

```powershell
cd backend; uv run pytest tests/unit/loans tests/property/loans --cov=pfm.loans --cov-branch --cov-fail-under=100
```

```powershell
cd backend; uv run pytest tests/integration/loans tests/contract tests/isolation -k loans
```

```powershell
cd backend; uv run pytest tests/acceptance/loans
```

```powershell
cd backend; uv run lint-imports
```

```powershell
cd frontend; pnpm test; pnpm playwright test loans
```

## Scenarios and expected results

| # | Scenario | Expected result | Spec |
|---|---|---|---|
| 1 | Add the home loan with an opening outstanding of ₹32,40,000.00 as of 01-Apr-2026 from a statement | Loan shows outstanding Verified with its date and the linked vault document; one opening-balance entry; trial balance balances | US1, SC-001 |
| 2 | Add a loan with no outstanding recorded | Outstanding shows "Unknown", never ₹0.00; no schedule or projection; reason in plain words | US1 s3, FR-004 |
| 3 | Add the gold loan with Mother as legal holder and the owner 100% responsible | In the owner's default view it counts as the owner's debt, badged "Held in someone else's name"; legal view excludes it | US1 s2 |
| 4 | Record three EMIs of ₹32,500.00 on the home loan | Each split into interest and principal (first: ₹22,950.00 / ₹9,550.00), outstanding falls by principal, only interest is expense, split marked Derived | US2, SC-002 |
| 5 | Import the SOA fixture with 12 EMIs and one rate change | Gate passes; every row matched; splits become Verified; outstanding equals SOA closing principal; SOA is Reconciled; rate change flagged and recorded | US3, US4, SC-001 |
| 6 | Import the SOA fixture with a planted ₹100.00 difference in one month | Difference shown on that row; after confirmation the split is corrected by reclassification (original entry untouched); loan reconciles | US3 s3 |
| 7 | Import a statement whose parts do not add up | Goes to the review queue; no loan data changes; reason shown | US3 s2 |
| 8 | Bounce the October EMI, then represent it | EMI shows bounced then paid on the later date; bounce and penal charges recorded as loan costs and appear as expense | US2 s3 |
| 9 | Let an EMI date pass with no matching payment | EMI shows overdue; it is paid only after a match | SC-006 |
| 10 | Gold loan: ₹1,50,000.00 against 40 g of 22 carat, lender max 75%, warning 70%; the day's 22-carat rate ₹7,150.00/g | LTV 52.4%, gold value ₹2,86,000.00, warning trigger about ₹5,357/g; with no gold rate LTV shows Unknown and no alert | US7 s3a, SC-008a |
| 11 | Publish a gold rate below the warning trigger, then below the limit trigger | One alert event at each crossing, none repeated the same day | SC-008a |
| 12 | Project outstanding on 31-Mar-2027 for the home loan and ask for totals on the same date | Figures labelled "Projection" with the starting outstanding, date, rate, EMI and "no part-payments"; match the independent amortisation test | US5, SC-003, SC-005 |
| 13 | Run a ₹2,00,000.00 part-payment on the ₹4,80,000.00 personal loan at 13.5% | Both options shown with new EMI or end date, interest saved, prepayment charge and tax; labelled Projection with assumptions; zero ledger rows created | US6, SC-004 |
| 14 | Run a foreclosure quote for a date | Principal, accrued interest, charges and tax shown; labelled "Estimate. Confirm the exact amount with the lender." | US6 s3 |
| 15 | Record a floating-rate change with EMI kept | Rate history has both rates; projected end date moves later; past EMIs unchanged | US4 |
| 16 | Lend ₹50,000.00 to a friend; repay twice; borrow ₹1,00,000.00 from a relative with no terms | Receivable (asset) and liability; neither is income or expense; "No fixed schedule" shown | US7 s5, s6 |
| 17 | Lend ₹1,20,000.00 "within 2 years" | Guidance of about ₹5,000.00 a month, labelled Guidance; progress shown; reminder queued; no payment created | US7 s7 |
| 18 | Borrow ₹2,00,000.00 at 9% with no date | Interest accrues monthly as an obligation; a repayment reduces interest first, then principal | US7 s8 |
| 19 | Refinance a personal loan (₹1,20,000.00 outstanding) into a ₹2,00,000.00 loan with ₹80,000.00 to savings | Old loan closes at ₹0.00, new starts at ₹2,00,000.00, linked, savings +₹80,000.00, no income or spending except fees | US8, SC-008 |
| 20 | Try to close a loan with ₹10.00 outstanding | Refused with the remaining amount | FR-026 |
| 21 | Post a back-dated entry into a reconciled SOA period | SOA becomes Broken in the same transaction; flagged | research R11 |
| 22 | Tax summary for a financial year with a certificate that differs by ₹500.00 | Interest paid and principal repaid shown; difference flagged for F14 | FR-027 |
| 23 | Read every loan response and log line | Only `last4` of a loan number appears; reveal needs re-auth and is audited | FR-030, SC-009 |
| 24 | Call any loan endpoint as another household, and as a member with no holding | Refused or empty in every case | FR-031, SC-009 |

## Performance checks

- Totals for 10 loans with projection to a date: under 1 s.
- One 360-row schedule: under 300 ms.
- A 12-month SOA reconciliation proposal: under 2 s.
- Owner can read "owe today and on 31 March" from the loans page in under 15 s (Playwright timing, SC-005).
- Importing and reconciling one annual SOA that passes the gate: under 5 minutes of owner time (SC-007).

## Done means

All automated checks pass at 100% line and branch coverage, scenarios 1–24 pass on the anonymised
fixtures, the OpenAPI contract diff is clean, import-linter has no violation, and axe reports no
violation in light and dark mode.
