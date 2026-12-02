# Quickstart: validating Asset Register & Warranty Manager (F15)

**Feature**: [spec.md](spec.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml) |
**Data model**: [data-model.md](data-model.md)

This guide proves F15 works end to end once it is implemented. It lists prerequisites, commands and
scenarios with expected results. It contains no implementation code. All amounts and names are test
values; no real invoices, serial numbers or registration numbers are used (CLAUDE.md, "No real
financial data"). Fixtures live in `tests/fixtures/anonymised/f15/`.

## Prerequisites

- The F01 quickstart ([../001-ledger-core/quickstart.md](../001-ledger-core/quickstart.md)) passes.
- F02 holdings are implemented (the share rules and `pfm.common.allocation`).
- F09 vault link-target registry is implemented (`assets` registers `asset`, `asset_cover` and
  `asset_claim`).
- F04 categories exist in the household tree: Electronics, Appliances, Furniture, Vehicles (the
  starter tree, `template_ref`).
- Not required: F03 readers, F05 loans, F10, F16, F18 and F19. Scenarios that need them are marked
  and use stubs behind the ports (`AssetDocumentReader`, the F05 disbursal entry, the F10 feed
  consumer, the assistant principal).
- `.env` has the F02 field-encryption and blind-index key variable names (no new variables).

## Setup

```powershell
docker compose up -d postgres redis minio
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household; uv run python manage.py load_f15_fixtures
```

```powershell
cd frontend; pnpm install; pnpm generate:api; pnpm dev
```

`load_f15_fixtures` loads the shared reference data (`depreciation_defaults_v1`,
`durable_merchants_v1`) and a seeded purchase history: a ₹60,000.00 Acer laptop on a card, a
₹45,999.00 Samsung appliance, a ₹4,500.00 headphone, a ₹12,000.00 non-durable purchase, a ₹1,20,000.00
second durable purchase at a listed merchant, a ₹75,00,000.00 flat payment, ₹5,25,000.00 stamp duty and
₹30,000.00 registration charges.

## Automated gates (all must pass)

```powershell
cd backend; uv run pytest --cov --cov-branch --cov-fail-under=100
```

```powershell
cd backend; uv run lint-imports ../.importlinter; uv run ruff check; uv run mypy .
```

```powershell
cd backend; uv run pytest -m property --hypothesis-profile=nightly tests/property/assets
```

```powershell
cd backend; uv run pytest tests/acceptance/assets tests/isolation tests/contract
```

```powershell
cd frontend; pnpm test --coverage; pnpm exec playwright test assets
```

Expected: every command exits 0; coverage is 100% line and branch; import-linter reports `assets` uses
only `ledger.application`, `documents.application`, `identity.application`, `audit.application` and
`pfm.common`; the contract diff shows no drift from `contracts/openapi.yaml`.

## Validation scenarios

Each scenario names the spec scenario it proves. Run through the UI or the generated client. Each
estimates its own time, and no run may exceed its stated timeout without being investigated
(constitution, Bounded run time).

1. **Register from a purchase (US1.1–1.3, SC-002)**: register "Acer laptop" from the ₹60,000.00 card
   purchase with invoice attached. Expected: asset cost ₹60,000.00; one linked reclassification entry
   (debit asset account, credit the expense account); the original entry has no edit; the month's
   Electronics spending is ₹60,000.00 lower; net worth before and after differs by ₹0.00; invoice
   visible from the asset and from the transaction.
2. **Opening asset (US1.4)**: register a fridge with no transaction, owner-entered cost ₹30,000.00 and
   a 2022 purchase date. Expected: opening-balance entry at the tracking start date; the asset shows
   "owner-entered"; status Inferred.
3. **Locked period (US1.5)**: lock the month of the laptop purchase, then register it. Expected: the
   reclassification posts in the earliest open period and links to the source.
4. **Partial capitalisation (US1.6)**: capitalise ₹52,000.00 of a ₹60,000.00 bill as a TV and
   ₹6,000.00 as a mount (two assets). Expected: remaining ₹2,000.00; capitalising ₹2,500.00 more is
   refused with `amount_exceeds_remaining`; concurrent identical requests post once.
5. **Funding links (US1.7, FR-004)** *(F19 and F05 stubs)*: link a card-EMI plan id; link a loan whose
   disbursal sits in "Assets awaiting registration". Expected: cost counted once; the pending account
   returns to zero after registration.
6. **Suggestions (US2, SC-001)**: run the sweep. Expected: exactly the three durable purchases at or
   above ₹10,000.00 are suggested (laptop, Samsung appliance, second durable); the ₹4,500.00 and
   ₹12,000.00 non-durable ones are not; dismissing one keeps it out of later sweeps; raising the
   threshold to ₹50,000.00 drops the ₹45,999.00 one; a re-categorisation after posting still produces
   the suggestion.
7. **Warranty chain (US3.1, SC-003)**: record a 1-year manufacturer warranty from 10 Jan 2026 and a
   2-year extended warranty that follows it. Expected on 28 Nov 2026: "covered by manufacturer
   warranty until 09 Jan 2027, then extended warranty until 09 Jan 2029"; status `covered`; on
   20 Dec 2026 status `expiring`; on 10 Jan 2029 `expired`; an asset with no cover is `unknown`.
8. **Reminders (US3.2–3.3, FR-009)**: call the reminders feed for the window around expiry.
   Expected: a `warranty_end` item 30 days ahead, an `amc_renewal` item 15 days ahead with the renewal
   cost, vehicle expiries 15 days ahead; changing the household lead time changes `remind_on`.
   *(F10 consumption verified in F10's own quickstart.)*
9. **Spending, not asset (US3.4)**: link the ₹3,000.00 AMC purchase to the AMC. Expected: no
   reclassification, no change to asset cost or value.
10. **Claims and visits (US4)**: log a claim, resolve it; log two of three AMC visits. Expected: claim
    history with outcome and cost borne linked to the transaction; "1 visit remaining"; a fourth visit
    shows "1 extra"; `resolved` cannot be re-opened.
11. **Valuation (US5, SC-005, SC-006)**: laptop bought 2 years ago for ₹60,000.00, electronics 20%.
    Expected: ₹38,400.00 labelled "depreciation estimate", rate and method shown. Enter an owner
    valuation ₹35,000.00 with source "resale listing" dated 28 Nov 2026: it becomes current, the
    estimate is still available in history, the old value is kept. A property with no valuation reads
    "Unknown", is absent from totals (total says "excludes 1 item"), and `/asset-values` marks it
    unknown, not zero and not cost. A 13-month-old valuation shows the stale flag.
12. **Assistant estimate (FR-012a)** *(assistant principal stub)*: the assistant fetches the research
    brief and posts a proposal. Expected: the brief has no serial, registration number, names or
    documents; the proposal is `pending` and the asset value is unchanged; accepting from a person
    session creates an `assistant_estimate` valuation with source and date; accepting as the assistant
    principal is refused 403; every brief, proposal and decision is in the audit log.
13. **Vehicle and property (US6)**: add a car with a loan link and a pollution certificate expiring in
    20 days; add a flat with components ₹75,00,000.00 + ₹5,25,000.00 + ₹30,000.00 and two 50/50
    co-owners. Expected: flat cost ₹80,55,000.00 with components shown; the owner's view counts
    50%; registration number shown as last four only; the car's reminder appears 15 days ahead.
    Expected: the property record is the only one (F22 reads it by `asset_id`).
14. **Disposal (US7, SC-005)**: sell a car (cost ₹8,00,000.00, carried value ₹2,80,000.00) for
    ₹3,20,000.00 into savings. Expected: the preview shows ledger result against cost
    (−₹4,80,000.00) and gain against carried value (+₹40,000.00, labelled an estimate); after posting,
    proceeds are not income, the asset account is ₹0.00 and closed, and the asset's history, documents
    and claims remain. A sale with no receipt yet is saved as `pending_proceeds` and completes on
    matching. Gift, write-off and replacement close at cost to Asset disposals with their label.
15. **Return (edge case)**: return the laptop and match the refund. Expected: the registration
    reclassification is reversed (F01 reversal), spending is restored then offset by the refund, the
    asset is closed as returned.
16. **Warranty-only and gifted purchases (FR-005, edge cases)**: track a ₹6,000.00 headphone for
    warranty only; register a phone bought for a parent with the owner's responsibility at 0%.
    Expected: no reclassification, the purchase stays in spending, neither is in asset value.
17. **Gold redirect**: try to register gold jewellery. Expected: refused with a pointer to F06.
18. **Reading documents (FR-001a)** *(reader stub)*: read the sample invoice. Expected: suggestions
    appear and nothing is saved until the owner confirms; a total that differs from the transaction is
    shown; with no reader, a clear message and a working manual form.
19. **Isolation and security (FR-021, SC-007)**: a second household and a member without visibility
    cannot read, list, search or change any asset, claim, valuation or suggestion; serial and
    registration numbers never appear in responses, logs or audit entries beyond the last four.
20. **Accessibility and design**: Playwright runs axe in light and dark mode on `/assets`,
    `/assets/new`, `/assets/[id]`, `/assets/suggestions`, `/warranties` and `/settings/assets`: zero violations;
    status is icon plus word; money formatted ₹1,23,450.00; unknown shows "Unknown" with a reason; the
    design-token lint passes.
21. **Speed (SC-004)**: with 200 seeded assets, searching for an item and opening its Cover tab and
    invoice takes under 15 seconds by a scripted flow (Playwright), and the register list loads in
    under 1 second.
