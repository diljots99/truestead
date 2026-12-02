# Quickstart: validating Property Management (F22)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml),
[contracts/portal.openapi.yaml](contracts/portal.openapi.yaml) | **Data model**: [data-model.md](data-model.md)

This guide proves F22 works end to end once it is implemented. It lists prerequisites, commands and
scenarios with expected results. It contains no implementation code. All data is synthetic (CLAUDE.md,
"No real financial data") and comes from `tests/fixtures/anonymised/f22/`.

## Prerequisites

- The F01 and F02 quickstarts pass ([../001-ledger-core/quickstart.md](../001-ledger-core/quickstart.md),
  [../002-account-management/quickstart.md](../002-account-management/quickstart.md)).
- The ports F22 depends on are implemented: F15 property asset and valuations, F10 obligations with the
  external-recipient notification port, F05 loan interest read, F09 vault and readers, F01 entry tags
  and a `property` link target.
- `.env` has the F22 variable names (names only in `.env.example`): `PROPERTY_FIELD_KEY` (identifier
  encryption key source), `PROPERTY_BLIND_KEY` (blind-index key source), `GUEST_SESSION_SECRET` and
  `PORTAL_BASE_URL`.

## Setup

```powershell
docker compose up -d postgres redis minio clamav mailpit
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household
```

```powershell
cd backend; uv run python manage.py load_f22_fixtures --sample
```

```powershell
docker compose up -d worker
```

The fixture is a household with a flat registered in F15 (value ₹80,00,000, home loan, co-owned 50/50
with a sibling), a building with a shop and two flats, cash and bank accounts, and the documents below.

## Run the tests

Every run has an explicit timeout set from an estimate (constitution). Estimates: unit and property
tests about 2 minutes, integration about 6 minutes, contract about 4 minutes, acceptance about 3 minutes.

```powershell
cd backend; uv run pytest tests/unit/properties tests/property/properties --timeout=300 --cov=pfm.properties --cov-branch --cov-fail-under=100
```

```powershell
cd backend; uv run pytest tests/integration/properties tests/isolation tests/contract --timeout=600
```

```powershell
cd backend; uv run pytest tests/acceptance/properties --timeout=300
```

```powershell
cd frontend; pnpm test; pnpm exec playwright test properties portal --timeout=120000
```

## Scenarios

Each scenario maps to the spec's stories and success criteria. Expected values are exact.

| # | Scenario | Steps | Expected result |
|---|---|---|---|
| 1 | Set up property (US1, SC-006) | Enable management on the F15 flat; add a building with three units | One record each, no duplicates; shares as recorded; units vacant; a second enable returns `property_already_managed` |
| 2 | Separate shares (US1.3) | Income 50/50, expense owner 100% | Per-share P&L uses the two sets; person figures sum to the whole to the paisa |
| 3 | Tenancy and schedule (US2) | 01-Dec-2026, ₹25,000.00 due on the 5th, 5% each 12 months, deposit ₹75,000.00, 11 months | Monthly expected rent labelled expected; month 13 rent ₹26,250.00 shown ahead of time; reminder 45 days before the end; masked phone and PAN |
| 4 | Deposit not income (US2.3, SC-002) | Match the ₹75,000.00 credit as deposit | Liability ₹75,000.00; rental income unchanged |
| 5 | Rent matching (US3, SC-001) | Three months: one full UPI credit from the tenant's VPA, one ₹15,000.00 partial, one unpaid | Statuses received, partly received (₹10,000.00 arrears), overdue after grace with an F10 reminder; no rent shown received without a matched credit |
| 6 | Two months in one payment (US3.6) | One credit of ₹50,000.00 | Applied oldest month first |
| 7 | Cash rent (US3.5) | Record against a cash wallet | Matched; receipt can be generated |
| 8 | Arrears ageing | Open the arrears view | Buckets 0–30, 31–60, 61–90, over 90 with totals equal to the sum of overdue |
| 9 | Move-out (US4, SC-002) | Deposit ₹75,000.00, deductions ₹8,000.00 and ₹3,500.00, refund ₹63,500.00 | Deposit ledger balance ₹0.00, deductions offset the related expenses, tenancy closed, unit vacant; excess deductions become an amount owed by the tenant |
| 10 | Unpaid refund | Settle without paying the refund | An F10 obligation exists and the amount shows as owed |
| 11 | Property obligations (US5) | Property tax ₹12,000.00 a year in halves; society ₹4,500.00 a month; tenant-paid electricity | Two tax obligations a year; society in the P&L; tenant-paid electricity tracked for dues only, not owner spending |
| 12 | Maintenance ticket (US6) | Open, assign vendor, ₹2,400.00 quote, approve, invoice, match payment | Lifecycle with dates; photos and invoice in the vault; ₹2,400.00 repairs in the P&L; tenant-borne cost becomes a billed reimbursement |
| 13 | Staff and vendors (US7) | Caretaker ₹12,000.00 monthly on the 1st; advance ₹5,000.00 over two months | F10 monthly obligation; advance owed by staff, reduced as recovered; cost split by the owner's shares |
| 14 | P&L and yield (US8, SC-003) | Flat: rent ₹3,00,000.00, expenses ₹88,000.00, value ₹80,00,000.00, loan interest ₹1,80,000.00 | NOI ₹2,12,000.00; gross 3.75%; net 2.65%; ₹32,000.00 after interest; principal excluded; valuation source and date shown; vacancy loss of 2 months at ₹25,000.00 is ₹50,000.00 information only; unknown value shows value-based yields as unknown and cost-based yields still show |
| 15 | Utility billing (US10, SC-009) | Readings 4,210 and 4,390; main-bill rate ₹8.00 | 180 units, ₹1,440.00, with both readings, rate, source bill; shared meter split equals the total exactly; a lower reading is refused until a meter change is recorded |
| 16 | Tenant bill (US10.4) | Rent ₹25,000.00 + electricity ₹1,440.00 + reimbursement ₹600.00 | Bill total ₹27,040.00; each line linked; tenant notified (mail visible in Mailpit, minimal content) |
| 17 | Proof and match (US10.5, SC-010) | Tenant uploads a ₹27,040.00 screenshot, then the credit posts | Proof attached to the match and the bill paid; the screenshot alone left the bill unpaid; a repeat upload is `duplicate`; an unmatched proof is flagged after 7 days |
| 18 | Payment to an unseen account (US10.6) | Person in charge confirms a proof | Recorded Inferred with the proof attached |
| 19 | Payment methods (US10.7a) | With and without methods set up | Tenant sees exactly the methods set, bill amount and bill number; with none, sees the contact message and the chosen contact only |
| 20 | Late fee (FR-008a) | No rule: pay late. Then set a rule and pay late | First: overdue, no fee. Then a fee line on the next bill with its computation, waivable with a reason, effective from its date only |
| 21 | Receipts and outputs (US9) | Annual rent receipt for FY 2026-27; query F14 and F11 ports | PDF amounts equal matched rent; PAN only if chosen; per-owner rental income and property tax by legal share; expected rent with escalations and end dates |
| 22 | Co-owner access (US1.3a, SC-008) | Invite the sibling to P&L and rent read-only, costs read-write | Sibling sees only those areas for that property, with their own share; their added cost is Inferred, audited, pending owner confirmation, and posts nothing; revocation or expiry ends access on the next request |
| 23 | Tenant isolation (US10.1, SC-010) | Tenant calls every owner and portal endpoint with other ids | Only own-tenancy data returned; everything else 403 or 404; no owner endpoint accepts a guest session |
| 24 | Manager grant (US10.8) | Manager with `bills` and `meters` write only | Can issue bills and record readings; cannot see other properties; every action audited with their identity; grants to tenants only within their own grant |
| 25 | Isolation and security (SC-007) | Cross-household access tests on every endpoint; scan response schemas for identifier fields | All refused; no endpoint returns a full phone, PAN, ID, UPI ID or account number; no field accepts a credential, OTP, PIN or CVV |
| 26 | No money movement (FR-019) | Contract scan | No endpoint initiates or collects a payment; no message path to staff or vendors |

## Gates

- 100% line and branch coverage for `pfm.properties` (pytest-cov).
- import-linter contracts: `pfm.properties` imports only other modules' `application` layers; `ledger`
  and `accounts` do not import `properties`.
- OpenAPI diff of both contracts against the generated schema is empty.
- Axe scan with zero violations on `/properties` screens and `/portal` in light and dark mode; token lint
  passes (DESIGN_RULES.md).
- Migration check: reversible, no float money columns, RLS on every new table.
