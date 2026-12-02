# Quickstart: validating the Investment Portfolio (F06)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md)

This guide proves F06 works end to end once it is implemented. It lists prerequisites, commands and
scenarios with expected results, and contains no implementation code. All amounts, units and identifiers
are test values. No real statement, folio, demat, PRAN, UAN or account number is used anywhere
(CLAUDE.md, "No real financial data"); fixtures live in `tests/fixtures/anonymised/f06/`.

## Prerequisites

- Everything in the F01 and F02 quickstarts ([../001-ledger-core/quickstart.md](../001-ledger-core/quickstart.md),
  [../002-account-management/quickstart.md](../002-account-management/quickstart.md)).
- F01 and F02 pieces F06 uses are implemented: reclassification, transfer-in-transit, exchange rates,
  `accounts_port`, share validation in `pfm.common.shares`, and the F02 matching and deposit read
  functions (plan.md, Dependencies).
- For the import scenarios (1, 3, 8, 9): F03's statement-kind extension point
  ([contracts/ingestion-port.md](contracts/ingestion-port.md)). Scenarios 2, 4, 5, 6, 7 and 10 run on
  manually entered data and do not need it.
- `.env` has the F06 key variables (names only in `.env.example`): reuse the F02 per-tenant key and
  blind-index key. **No price-source API keys are needed**: all sources are public files.

## Setup

```powershell
docker compose up -d postgres redis minio
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household
```

```powershell
cd backend; uv run python manage.py load_prices --sample
```

```powershell
cd frontend; pnpm install; pnpm generate:api; pnpm dev
```

`load_prices --sample` loads stored, anonymised sample files for every price adapter (AMFI NAV file,
exchange end-of-day file, NPS NAV file, bullion rates, a crypto ticker list, ECB rates from F02) from
`tests/fixtures/anonymised/f06/prices/`. `seed_dev_household` (extended for F06) adds a representative
portfolio: five folios, a stock account with a split, gold items, an SGB, EPF, PPF and NPS, a foreign
holding and a SIP.

## Automated gates (all must pass)

Start each with an explicit timeout set from an estimate (Constitution, bounded run time); measure a
small run first and report estimate against actual.

```powershell
cd backend; uv run pytest --cov --cov-branch --cov-fail-under=100
```

```powershell
cd backend; uv run lint-imports ../.importlinter; uv run ruff check; uv run mypy .
```

```powershell
cd backend; uv run pytest -m property --hypothesis-profile=nightly tests/property/investments
```

```powershell
cd backend; uv run pytest tests/acceptance/investments tests/isolation tests/contract tests/oracles
```

```powershell
cd frontend; pnpm test --coverage; pnpm exec playwright test investments
```

Expected: every command exits 0; coverage is 100% line and branch; import-linter reports that
`investments` uses only `ledger.application`, `accounts.application`, `identity.application`,
`audit.application`, `documents.application` and `ingestion.application`; the float lint finds
nothing under `pfm/`; contract tests find no route that can place an order or accept a credential.

## Validation scenarios

Each names the spec scenario it proves. Run through the UI or the API with the generated client.

### 1. Import a CAS and post it (US1; FR-005, FR-006; SC-001, SC-005)

1. Upload the anonymised five-folio CAS PDF (password from the fixture README) through the vault, then
   start an import of kind `cas_mf`.
2. Expect: the original is stored unaltered with its hash; each folio-scheme's gate row shows
   opening + added − removed = closing exactly at the scheme's decimals; status `verified`.
3. Confirm new holdings and their holders as stated on the folio; post.
4. Expect: units per scheme equal the CAS; cost equals purchases (including stamp duty) less redeemed
   FIFO lots; each purchase is a one-sided entry against **Investment cash in transit**; nothing is
   counted as spending (SC-004); the value is labelled "CAS value of <NAV date>" with status Verified.
5. Import next month's overlapping CAS. Expect only new transactions are added (`already_recorded`
   counts the rest).
6. Tamper test: edit one unit figure in a copy of the CAS fixture. Expect the gate fails, the import goes
   to review, and **no** holding, transaction or journal entry is created.

### 2. Cost versus value with sources (US2; FR-012..FR-015, FR-018; SC-006, SC-007)

1. For the seeded fund holding of 1,234.567 units with NAV 45.6789 on 27-Nov-2026, open the holding.
   Expect value **₹56,393.66**, source "AMFI NAV of 27-Nov-2026", status Derived, not stale.
2. Set the system date six working days past the last price. Expect the value flagged stale with its date.
3. Add a holding with no published price. Expect value shown as unknown, excluded from totals, and the
   portfolio total says how many holdings are unvalued.
4. Open any holding's lots: date, units, cost per unit, remaining units after sales.
5. Request the portfolio as of a past date twice. Expect byte-identical results (SC-006). Open the
   portfolio: total cost, total value and gain appear in under 10 s (target 3 s), cost and value never
   merged in one figure.

### 3. Tradebook with a partial sale, split and dividend (US3; FR-009..FR-011)

1. Import the anonymised tradebook (household reader) with two buys, one partial sale, a 1:2 split and
   a ₹1,000.00 dividend with ₹100.00 TDS.
2. Expect: remaining quantity and cost follow FIFO; realised gain = net proceeds − FIFO cost, posted to
   realised gains; purchase charges inside cost, sale charges reducing proceeds, each visible; the split
   doubles quantity, halves cost per share, leaves total cost and lot dates unchanged; dividend income
   ₹1,000.00, tax paid in advance ₹100.00, ₹900.00 pending a bank match.
3. Import a holdings statement with one quantity changed. Expect a discrepancy opens and quantity is
   **not** adjusted. Resolve it by recording the missing transaction.
4. Back-date a purchase before the first buy. Expect a re-allocation proposal showing old and new
   gains; applying it reverses and re-posts atomically (period-locked case: blocked, in review).

### 4. XIRR, CAGR, absolute (US4; FR-019..FR-021; SC-002)

1. Open returns for the seeded SIP (24 instalments of ₹5,000.00, value ₹1,42,300.00). Expect XIRR within
   0.01 percentage points of `tests/oracles` and the cash-flow list shown.
2. Lump sum ₹1,00,000.00 for 1,095 days now ₹1,40,000.00: CAGR **11.87%** with start and end dates
   and values.
3. This-FY period with the start price missing: return unknown, reason stated. Unvalued holding: its
   return unknown and excluded from the portfolio return with a note.
4. Confirm no screen shows a return built from a price that is not official, statement-stated or an
   owner estimate labelled as such (SC-003).

### 5. Gold, silver, SGB, pledge (US5; FR-016, FR-022, FR-023)

1. Record 40 g of 22K jewellery bought for ₹2,40,000.00 (₹18,000.00 making charges). With the 22K rate of
   ₹7,150.00/g, expect value **₹2,86,000.00**, cost ₹2,40,000.00, making charges visible in cost.
2. Pledge it to a seeded gold loan. Expect "pledged, not freely available" with the loan linked and
   it remains in assets; attempting to sell it is refused.
3. 10 SGB units: a ₹750.00 interest credit matches the expected half-yearly credit and posts as
   interest income; redemption posts proceeds as a transfer with the gain realised.
4. 100 g silver 999: valued from the silver rate with source and date. Purity unknown: value unknown.

### 6. Retirement (US6; FR-024)

1. Import the EPF passbook, record PPF deposits and the 31-March interest, import the NPS statement
   (Tier I and Tier II).
2. Expect balances equal their sources with as-of dates; EPF employee and employer contributions
   separate; interest this FY; maturity or vesting dates; combined total.
3. With an EPF balance last confirmed nine months ago, expect the date shown and no accrued interest
   added except as a labelled projection.

### 7. Allocation and target (US7; FR-025, FR-026)

1. With equity ₹6,00,000, debt ₹2,00,000, gold ₹2,86,000 and FDs ₹1,14,000 (FDs from F02), expect 50%,
   16.67%, 23.83% and 9.5% of ₹12,00,000, summing to 100.00.
2. A hybrid fund appears under hybrid; unvalued holdings are listed separately, not at zero.
3. Set a 60/20/15/5 target. Expect drift in points and rupees with no buy or sell wording.
4. Toggle to legal ownership; items held in another person's name are marked in both views.
5. Open the chart: at most five series, direct labels and patterns, and "View as table" lists all
   classes. Run axe in light and dark mode: zero violations.

### 8. SIPs and unlisted shares (US8; FR-027)

1. Detect a ₹5,000.00 monthly SIP from the CAS; confirm it. Expect instalments linked, an obligation
   per instalment (or the visible F06-computed fallback until F10 exists) and a missed month flagged.
2. Record unlisted shares in the owner's company at cost, then an owner valuation with date and basis.
   Expect it labelled "owner estimate", status Inferred, never presented as a market price.

### 9. Cash legs and no double counting (R3; SC-004)

1. After scenario 1 and 3, import the matching bank statements (F03). Expect proposals on the cash-leg
   screen: a sole exact amount-and-date candidate auto-links (marked, undoable); others are proposals.
2. Confirm a match. Expect the bank line is reclassified to in-transit (an entry linked to the original,
   no edit), in-transit nets to zero, and spending and income reports exclude the purchase and the
   dividend's principal from ordinary spending.
3. Mark one leg "funded from an untracked source". Expect it posts to the documented equity account and
   shows as a gap.

### 10. Foreign holding (FR-013a, FR-013b; SC-007a)

1. With a seeded foreign stock (USD), cost at each purchase date's rate and value at the valuation-date
   rate, expect INR cost and value equal the hand-computed figures and the gain split into price effect
   and currency effect that sum exactly to the INR gain.
2. Remove the rate for the valuation date. Expect INR value unknown.
3. Open the foreign-asset statement for the calendar year: opening, closing, acquisition cost, sale
   proceeds, and peak value (or unknown where daily prices are missing).

### 11. Privacy, security and isolation (FR-017, FR-029..FR-032; SC-008, SC-009)

1. Run a full price refresh with request recording on. Expect every outbound request goes to an
   allow-listed publisher host, none carries an instrument or household identifier, and a seeded
   canary identifier never appears (SC-008).
2. Search every response schema and every log line in the run for a full folio, demat, PRAN or UAN:
   none found. Reveal one identifier: requires re-authentication, is audited, and is rate-limited.
3. Inspect the OpenAPI: no route places an order or trade; no field accepts a password, PIN, OTP or
   broker token.
4. As a second household's user, request every investment endpoint with the first household's ids.
   Expect refusal every time (SC-009).

## Done when

All gates pass, scenarios 1–11 give the expected results on the anonymised fixtures, and the owner has
confirmed or answered the open questions in [plan.md](plan.md) that block the work in question
(imports need F03's extension point; gold and foreign prices stay on the labelled owner-entered fallback until their feed is verified).
