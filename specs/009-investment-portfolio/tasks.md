---

description: "Task list for F06 Investment Portfolio"
---

# Tasks: Investment Portfolio

**Input**: Design documents from `specs/009-investment-portfolio/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[contracts/ingestion-port.md](contracts/ingestion-port.md), [quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory. Replay, FIFO, returns, valuation,
the foreign-currency split and posting code are written test-first, and the coverage gate is 100% line
and branch. In every phase, write the test tasks first and confirm they fail before you implement.

**Organization**: Tasks are grouped by user story (US1–US8 from spec.md), so each story can be built,
tested and demonstrated on its own once the foundation is in place. Imports (US1, US3, US6) are built against
F03's extension point, which F03 provides by owner decision (plan.md O-01, the cross-feature follow-up tasks in Phase 12 track
the F03 amendment); every other story runs on manually entered data.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US8).
- Field constraints are cited as `data-model.md Entity.field`. The data model is the source of truth.

## Path Conventions

The F01/F02 web-application layout from plan.md:

- Backend module: `backend/pfm/investments/{domain,application,infrastructure,api}/`
- Backend tests: `backend/tests/{unit,property,integration,contract,isolation,acceptance,oracles}/`
- Frontend: `frontend/src/app/investments/`, `frontend/src/components/investments/`, `frontend/tests/`
- Fixtures: `tests/fixtures/anonymised/f06/`

## Before you start: prerequisites from other features

| Needs | From | First F06 phase that needs it |
|---|---|---|
| Reclassification, transfer-in-transit, locked-period check, reversal | F01 US2, US3, US9 | Phase 2 |
| `accounts_port`, `ExchangeRate`, share validation, matching | F02 (plus the two new F02 functions in T008) | Phase 2, US1, US7 |
| Document vault: originals, saved passwords, invoice links | F09 / `specs/003-document-vault/` | US1 |
| Statement-kind extension point and pluggable gate | F03 / `specs/004-statement-ingestion/` (O-01) | US1, US3, US6 |

**Cross-feature edits**: T007–T010 change F01/F02 code. Coordinate them with `specs/001-ledger-core/tasks.md` and `specs/002-account-management/tasks.md` so each change is made once; where those lists already schedule one, reference it instead of repeating it.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: the `investments` module skeleton, boundary contracts and CI wiring.

- [X] T001 Create the `backend/pfm/investments/{domain,application,infrastructure,api}/` skeleton with `__init__.py` files and the module registration in `backend/config/settings.py`
- [X] T002 Extend the import-linter contracts in `.importlinter` so `investments` may import only `ledger.application`, `accounts.application`, `identity.application`, `audit.application`, `documents.application` and `ingestion.application`, and so no other module imports `investments` except through `investments.application`
- [x] T003 [P] Add `pyxirr` as a test-only dependency in `backend/pyproject.toml` and create `backend/tests/oracles/__init__.py`; scope the float lint in `backend/pyproject.toml` to `pfm/` so `tests/oracles/` is exempt (research R8)
- [x] T004 [P] Create the anonymised fixture folders and README (sources, how each file was made, passwords) in `tests/fixtures/anonymised/f06/` for CAS, tradebook, EPF, NPS, prices and rates
- [X] T005 [P] Add `.env.example` entries (names only) for any new F06 settings and document that no price-source key is needed, in `.env.example`
- [X] T006 [P] Add the frontend route and component folders `frontend/src/app/investments/` and `frontend/src/components/investments/` with empty barrel files, and wire the Investments entry into the sidebar in `frontend/src/components/layout/AppShell.tsx`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: ledger extensions, shared reference data, holdings, transactions, replay and posting. No user
story can start before this phase is complete.

### Shared kernel and ledger extensions

- [X] T007 Extract the share-set validation from `backend/pfm/accounts/domain/` into `backend/pfm/common/shares.py` and re-point F02 to it, with unit tests in `backend/tests/unit/common/test_shares.py` that prove F02 behaviour is unchanged (research R10)
- [x] T008 Add to F02 the two public functions `deposit_valuations(as_of)` and `match_candidates(...)` in `backend/pfm/accounts/application/investments_port.py`, with unit tests in `backend/tests/unit/accounts/test_investments_port.py` (contracts/ingestion-port.md section 2)
- [X] T009 [P] Add system accounts `SYS-REALISED-GAIN`, `SYS-INVEST-TRANSIT` and `SYS-UNTRACKED-FUNDING` in `backend/pfm/ledger/domain/system_accounts.py` with a data migration for existing tenants in `backend/pfm/ledger/infrastructure/migrations/`
- [X] T010 [P] Add `category_template_v3.json` (Investment income > Dividend, Interest, Distribution; Investment gains > Realised gain; Investment charges > Charges not capitalised) in `backend/pfm/ledger/infrastructure/reference/` with a node-adding data migration
- [x] T011 Write failing tests for the posting templates `investment_purchase`, `investment_sale`, `investment_income`, `investment_switch`, `investment_capital_repayment`, `investment_transfer_between_holdings`, `investment_write_off`, `investment_opening` and `investment_untracked_funding` (every posted state balances; lines per data-model.md "Posting templates") in `backend/tests/unit/ledger/test_investment_templates.py` and `backend/tests/property/ledger/test_investment_templates_balance.py`
- [X] T012 Implement those templates in `backend/pfm/ledger/domain/templates.py` and expose them through `backend/pfm/ledger/application/investments_port.py`

### Reference data and holdings tables

- [X] T013 Create the shared reference tables `Instrument`, `PublishedPrice`, `BullionRate`, `AssetClassMap`, `PurityFactor`, `PostOfficeRule` and `BusinessCalendar` (read-only to the app role; constraints per data-model.md `PublishedPrice.price`, data-model.md `PublishedPrice.superseded_by_id` and data-model.md `BullionRate.per_gram`) in `backend/pfm/investments/infrastructure/models/reference.py` and a migration in `backend/pfm/investments/infrastructure/migrations/0001_reference.py`
- [ ] T014 [P] Create the seed files `asset_class_map_v1.json`, `purity_factors_v1.json`, `post_office_rules_v1.json` and a business calendar in `backend/pfm/investments/infrastructure/reference/`, plus the loader command `load_investment_reference` in `backend/pfm/investments/infrastructure/management/commands/load_investment_reference.py`
- [X] T015 [P] Add the `load_business_calendar` command (exchange holiday list, yearly update; plan O-15), the freshness-line "calendar last updated" field, and tests in `backend/pfm/investments/infrastructure/management/commands/load_business_calendar.py` and `backend/tests/integration/investments/test_business_calendar.py`
- [X] T016 Create tenant tables `CustomInstrument`, `Holding` (check constraint per data-model.md `Holding.instrument_id`; data-model.md `Holding.account_ref_kind`, `Holding.tier`; encrypted `account_ref_*` columns per data-model.md `Holding.account_ref_ciphertext`, `Holding.account_ref_blind_index`; `Holding.kind`, `Holding.state`), `HoldingInstrumentVersion` and `InvestmentHolderShare` with RLS, raw-SQL foreign keys and audit hooks in `backend/pfm/investments/infrastructure/models/holdings.py` and migration `0002_holdings.py`
- [X] T017 Create append-only tables `InvestmentTransaction` (per data-model.md `InvestmentTransaction.type`, `.natural_key`, `.cash_leg_status`, `.ledger_treatment`, with the quantity/ratio/amount check constraints), `TransactionCharge` (data-model.md `TransactionCharge.kind`, `TransactionCharge.treatment`, `TransactionCharge.amount`), `CorporateAction`, `LotAllocation`, `StatedValue`, with `UPDATE`/`DELETE` rejection triggers and RLS, in `backend/pfm/investments/infrastructure/models/transactions.py` and migration `0003_transactions.py`
- [x] T018 Write integration tests on real PostgreSQL for RLS, append-only triggers, check constraints, duplicate `natural_key` rejection and raw-SQL foreign keys in `backend/tests/integration/investments/test_schema.py`

### Domain core (test-first)

- [X] T019 [P] Write failing unit and property tests for `replay(transactions) → lots, allocations, position`: FIFO consumption order; splits and bonuses conserve total cost and lot dates; bonus lots at zero cost; units never negative; replay idempotent and order-stable; merger keeps lots; switch is redeem plus buy, in `backend/tests/unit/investments/test_replay.py` and `backend/tests/property/investments/test_replay_properties.py`
- [X] T020 Implement `replay`, `Lot`, `LotAllocation` preview and corporate-action handling in `backend/pfm/investments/domain/replay.py` and `backend/pfm/investments/domain/lots.py` (research R4, R5; quantities `Decimal` at full precision)
- [x] T021 [P] Write failing tests for the valuation function: precedence of statement-stated over official price over owner estimate, "latest on or before date", stale after 5 working days, Unknown when no price, rounding only at the final step (₹56,393.66 example), in `backend/tests/unit/investments/test_valuation.py`
- [x] T022 Implement `valuation(holding, as_of)` and the per-kind `ValuationRule`s in `backend/pfm/investments/domain/valuation.py` and `backend/pfm/investments/domain/valuation_rules.py` (research R7, R12)
- [x] T023 [P] Write failing tests for the cash-flow classification (data-model.md "Cash-flow classification") in `backend/tests/unit/investments/test_cashflows.py`, then implement it in `backend/pfm/investments/domain/cashflows.py`

### Application services and API foundation

- [X] T024 Implement the identifier encryption and blind-index helpers (reuse the F02 pattern) and the audited re-auth reveal in `backend/pfm/investments/infrastructure/crypto.py` and `backend/pfm/investments/application/identifiers.py`, with tests in `backend/tests/integration/investments/test_identifiers.py` (research R18)
- [X] T025 Implement holding create, update, close and the effective-dated share versions (data-model.md `InvestmentHolderShare.legal_pct` and `InvestmentHolderShare.responsibility_pct`, each set summing to 100; calling `accounts_port.set_parties`) in `backend/pfm/investments/application/holdings.py` and `backend/pfm/investments/application/shares.py`
- [X] T026 Implement manual transaction recording (FR-002, FR-008): validation, charges treatment, ledger posting through the templates, audit record, idempotency, and reversal rows in `backend/pfm/investments/application/transactions.py`
- [X] T027 Implement the persisted `LotAllocation` write on posted sales and the re-allocation proposal and atomic apply (locked period blocks) in `backend/pfm/investments/application/reallocation.py`
- [x] T028 Implement the cash-leg matching service (R3): proposals via the F02 `match_candidates`, exact sole-candidate auto-link, link by F01 reclassification, undo, "funded from untracked source" disposition, and the unmatched-legs list in `backend/pfm/investments/application/cash_legs.py`
- [X] T029 Implement the DRF serializers, views and routes for holdings, shares, reveal-identifier, transactions, reverse, corporate actions, reallocations and cash-legs per [contracts/openapi.yaml](contracts/openapi.yaml) in `backend/pfm/investments/api/`; reject unknown fields and expose no order, trade or credential field
- [ ] T030 [P] Write contract tests (schemathesis against `contracts/openapi.yaml`), tenant and member isolation tests for every endpoint added so far, and a test asserting the schema has no order/trade route and no credential field, in `backend/tests/contract/test_investments_contract.py` and `backend/tests/isolation/test_investments_isolation.py`
- [ ] T031 [P] Generate the TypeScript API client and add the shared components `HoldingValueCell` (every state from DESIGN_RULES.md) with Vitest tests in `frontend/src/components/investments/HoldingValueCell.tsx` and `frontend/tests/investments/HoldingValueCell.test.tsx`
- [x] T032 [P] Extend `seed_dev_household` with the F06 representative portfolio (fixtures only, no real data) in `backend/pfm/identity/infrastructure/management/commands/seed_dev_household.py`

**Checkpoint**: manual holdings and transactions post to the ledger, replay gives lots, valuation function exists. Story phases can begin.

---

## Phase 3: User Story 1 — Import mutual fund holdings from a CAS (Priority: P1) 🎯 MVP

**Goal**: a password-protected CAS is stored unaltered, read, gate-checked per folio-scheme, and posted with
no double counting; the next month's overlapping CAS adds only new transactions.

**Independent Test**: quickstart scenario 1 (five-folio CAS, tamper test, overlapping re-import).

### Tests for User Story 1 (write first)

- [x] T033 [P] [US1] Golden-file tests for the CAMS/KFintech CAS reader on the anonymised five-folio PDF (folios, schemes, purchases, SIPs, redemptions, switches, dividends, stamp duty, provenance page and row) in `backend/tests/integration/investments/test_cas_mf_reader.py`
- [X] T034 [P] [US1] Unit and property tests for the unit-balance gate (opening + added − removed = closing exactly at the stated decimals; any failure posts nothing) in `backend/tests/unit/investments/test_unit_gate.py`
- [X] T035 [P] [US1] Tests for natural-key de-duplication across overlapping CAS files and for near-match-goes-to-review in `backend/tests/unit/investments/test_dedup.py`
- [x] T036 [P] [US1] Acceptance test for quickstart scenario 1 including the tamper case (no holding, transaction or entry created) in `backend/tests/acceptance/investments/test_us1_cas_import.py`
- [ ] T037 [P] [US1] Performance test with an explicit timeout that a CAS import from upload to posted completes within the SC-005 budget (3 minutes of owner time; measure the system part on the five-folio fixture) in `backend/tests/performance/investments/test_cas_import_perf.py`
- [x] T038 [P] [US1] Integration test that a statement read by F03's optional AI reader still goes through the unit gate and owner review before anything posts (FR-005a) in `backend/tests/integration/investments/test_ai_read_gate.py`

### Implementation for User Story 1

- [X] T039 [US1] Implement the registrar-precision-aware unit gate in `backend/pfm/investments/domain/gates.py` (FR-006; uses `Instrument.quantity_decimals` per data-model.md)
- [X] T040 [US1] Implement the natural-key builder and overlap de-duplication in `backend/pfm/investments/domain/dedup.py` (research R11)
- [x] T041 [US1] Implement the built-in `cas_mf` reader definition and version it in `backend/pfm/investments/infrastructure/readers/cas_mf/` using F03's PDF text layer and F09's saved or entered password
- [x] T042 [US1] Implement the `cas_mf` posting adapter (holding creation with stated holders proposed, transactions, charges, stamp duty into cost, CAS-stated value as a `StatedValue` with the NAV date, one-sided purchases against in-transit) in `backend/pfm/investments/application/imports/cas_mf.py`
- [X] T043 [US1] Register the statement kinds with F03 per [contracts/ingestion-port.md](contracts/ingestion-port.md) in `backend/pfm/investments/infrastructure/ingestion_registration.py`, and implement import status, confirm (holders, responsibility defaults to legal until the owner confirms) and the review-queue hook in `backend/pfm/investments/application/imports/service.py`
- [X] T044 [US1] Implement `HoldingDiscrepancy` creation from a CAS closing unit balance versus replayed quantity and the resolve endpoint (never an automatic adjustment) in `backend/pfm/investments/application/discrepancies.py`
- [x] T045 [US1] Add the import and discrepancy endpoints (`/investments/imports*`, `/investments/discrepancies*`) in `backend/pfm/investments/api/imports.py` and `backend/pfm/investments/api/discrepancies.py`
- [x] T046 [P] [US1] Build the Import screen (upload, gate rows per folio-scheme, new versus already recorded, confirm holders) in `frontend/src/app/investments/import/page.tsx`
- [x] T047 [P] [US1] Build the Discrepancies screen and the Unmatched cash legs screen in `frontend/src/app/investments/discrepancies/page.tsx` and `frontend/src/app/investments/cash-legs/page.tsx`
- [ ] T048 [US1] Playwright test with axe (light and dark) for import, confirm and cash-leg match in `frontend/tests/e2e/investments/import.spec.ts`

**Checkpoint**: US1 works end to end (needs F03's extension point).

---

## Phase 4: User Story 2 — Cost versus current value for every holding (Priority: P1)

**Goal**: every holding shows cost and value as separate figures with source, date, status and stale flag;
unvalued holdings are excluded and counted; past-date valuation is reproducible.

**Independent Test**: quickstart scenario 2.

### Tests for User Story 2 (write first)

- [x] T049 [P] [US2] Golden-file tests for the price adapters on stored anonymised files: AMFI NAV, exchange end-of-day, NPS NAV, in `backend/tests/integration/investments/test_price_adapters.py`
- [x] T050 [P] [US2] Test that a full price refresh makes only allow-listed requests and that none contains an instrument or household identifier, with a seeded canary (SC-008), in `backend/tests/integration/investments/test_price_privacy.py`
- [x] T051 [P] [US2] Property tests: valuation as of a past date is identical on repeated computation (SC-006); adding an unvalued holding changes no total, in `backend/tests/property/investments/test_valuation_properties.py`
- [x] T052 [P] [US2] Acceptance test for quickstart scenario 2 in `backend/tests/acceptance/investments/test_us2_cost_value.py`

### Implementation for User Story 2

- [x] T053 [US2] Implement the `PriceSource` port and the AMFI, exchange end-of-day (NSE with BSE fallback) and NPS adapters as complete-file fetches with schema and range checks and the day-on-day quarantine in `backend/pfm/investments/infrastructure/price_sources/` (research R6; verify sources in a spike and record in each adapter README, plan.md O-14)
- [X] T054 [US2] Implement the price store write (immutable, superseding rows per data-model.md `PublishedPrice.superseded_by_id`, only held instruments plus the watch window kept) and the bounded back-fill in `backend/pfm/investments/application/prices.py`
- [x] T055 [US2] Add the Celery beat jobs (post-publication fetch with retry, missed day tolerated) in `backend/pfm/investments/infrastructure/tasks.py` and the `load_prices` management command with `--sample`
- [X] T056 [US2] Implement the portfolio and holding read services (`portfolio_summary`, holding list with cost, valuation, gain, unvalued and stale counts, lots, FD and RD from F02 read-only per FR-028) in `backend/pfm/investments/application/portfolio.py`
- [X] T057 [US2] Implement the stated-value endpoint (data-model.md `StatedValue.source_kind`; data-model.md `StatedValue.basis_note` required for an owner estimate; audited) in `backend/pfm/investments/application/stated_values.py`
- [X] T058 [US2] Add the portfolio, holding detail, lots, valuation, prices and price-status endpoints in `backend/pfm/investments/api/portfolio.py` and `backend/pfm/investments/api/prices.py`
- [x] T059 [P] [US2] Build `LotTable` and the Freshness line wiring with Vitest tests in `frontend/src/components/investments/LotTable.tsx` and `frontend/tests/investments/LotTable.test.tsx`
- [x] T060 [P] [US2] Build the Portfolio screen and the Holding detail screen (tabs Summary, Lots, Transactions, Documents; unvalued and stale alerts) in `frontend/src/app/investments/page.tsx` and `frontend/src/app/investments/holdings/[id]/page.tsx`
- [x] T061 [P] [US2] Build the manual Holding create and edit screen (kind, instrument picker, identifier entry, holders with `ShareEditor`) in `frontend/src/app/investments/holdings/new/page.tsx` and `frontend/src/components/investments/HoldingForm.tsx`
- [x] T062 [P] [US2] Build the stated-value and owner-estimate form (basis note required for estimates; labelled "owner estimate") in `frontend/src/components/investments/StatedValueForm.tsx`
- [ ] T063 [US2] Playwright test with axe for the portfolio and holding screens in `frontend/tests/e2e/investments/portfolio.spec.ts`
- [ ] T064 [US2] Add performance tests with explicit timeouts for the portfolio summary (150 holdings, 15,000 transactions; target 3 s) and holding detail (500 ms), XIRR over 500 flows (100 ms) and the daily price refresh (5 minutes, against stored sample files) in `backend/tests/performance/investments/test_portfolio_perf.py`

**Checkpoint**: US1 and US2 give a correct, valued mutual fund portfolio.

---

## Phase 5: User Story 3 — Track stocks and ETFs (Priority: P1)

**Goal**: broker tradebooks and holdings statements import with FIFO cost, charges, dividends with TDS and
corporate actions; quantity differences become discrepancies.

**Independent Test**: quickstart scenario 3.

### Tests for User Story 3 (write first)

- [ ] T065 [P] [US3] Golden-file test for a household broker reader on the anonymised tradebook (buys, partial sell, 1:2 split, dividend with TDS) in `backend/tests/integration/investments/test_broker_reader.py`
- [x] T066 [P] [US3] Tests for charges treatment (purchase charges capitalised, sale charges reduce proceeds, TDS to `SYS-TDS`) and dividend posting (₹1,000.00 / ₹100.00 / ₹900.00) in `backend/tests/unit/investments/test_charges_dividends.py`
- [x] T067 [P] [US3] Tests for the re-allocation proposal after a back-dated purchase, including the locked-period block, in `backend/tests/integration/investments/test_reallocation.py`
- [x] T068 [P] [US3] Acceptance test for quickstart scenario 3 in `backend/tests/acceptance/investments/test_us3_stocks.py`

### Implementation for User Story 3

- [ ] T069 [US3] Implement the `broker_tradebook` and `broker_holdings` posting adapters in `backend/pfm/investments/application/imports/broker.py`, and create a sample household reader definition as a test fixture (household readers are stored per household and versioned by F03, not shipped in code) in `tests/fixtures/anonymised/f06/readers/broker_sample.json`
- [x] T070 [US3] Implement the `cas_demat` reader and adapter for depository statements in `backend/pfm/investments/infrastructure/readers/cas_demat/` and `backend/pfm/investments/application/imports/cas_demat.py`
- [x] T071 [US3] Implement the holdings-statement comparison producing discrepancies (FR-007) in `backend/pfm/investments/application/imports/holdings_compare.py`
- [X] T072 [US3] Implement corporate-action application across all holdings of an instrument (split, bonus, merger, name change, rights) in `backend/pfm/investments/application/corporate_actions.py`
- [X] T073 [US3] Implement dividend, interest and distribution income recording (income template wiring, reinvestment as a same-day inflow and outflow) in `backend/pfm/investments/application/income.py`, reusing the charge and TDS treatment from T026 without duplicating it
- [x] T074 [P] [US3] Build the Transactions tab with manual entry forms and the corporate action form, and the re-allocation proposal dialog, in `frontend/src/app/investments/holdings/[id]/transactions/page.tsx` and `frontend/src/components/investments/ReallocationDialog.tsx`
- [ ] T075 [US3] Playwright test with axe for tradebook import, split and re-allocation in `frontend/tests/e2e/investments/stocks.spec.ts`

---

## Phase 6: User Story 4 — Returns: XIRR, CAGR and absolute (Priority: P1)

**Goal**: honest returns per holding, asset class and portfolio, for all time and chosen periods, with the
cash flows shown; unknown when any input is unknown.

**Independent Test**: quickstart scenario 4.

### Tests for User Story 4 (write first)

- [x] T076 [P] [US4] Independent oracle in `backend/tests/oracles/xirr_oracle.py` (Fraction-exact bisection plus `pyxirr`) and a Hypothesis test that XIRR agrees within 0.01 percentage points and NPV(r) ≈ 0, in `backend/tests/property/investments/test_xirr_properties.py`
- [x] T077 [P] [US4] Unit tests for XIRR (24-instalment SIP), CAGR (11.87% over 1,095 days), absolute return, period returns with a missing start price, unknown on no sign change or non-convergence, aggregates excluding unvalued holdings, in `backend/tests/unit/investments/test_returns.py`
- [x] T078 [P] [US4] Acceptance test for quickstart scenario 4 in `backend/tests/acceptance/investments/test_us4_returns.py`

### Implementation for User Story 4

- [X] T079 [US4] Implement `xirr` (Decimal Newton with bisection fallback), `cagr` and `absolute_return` in `backend/pfm/investments/domain/returns.py` (research R8; actual/365)
- [X] T080 [US4] Implement the returns service (scopes holding, class, portfolio; periods all, this FY, 1/3/5 years, custom; INR and native basis; cash flows and values returned; the "computed from recorded facts and published prices" label) in `backend/pfm/investments/application/returns.py`
- [X] T081 [US4] Add the `/investments/returns` endpoint in `backend/pfm/investments/api/returns.py`
- [x] T082 [P] [US4] Build `ReturnBreakdown` with Vitest tests and the Returns screen with a period picker in `frontend/src/components/investments/ReturnBreakdown.tsx`, `frontend/tests/investments/ReturnBreakdown.test.tsx` and `frontend/src/app/investments/returns/page.tsx`
- [ ] T083 [US4] Playwright test with axe for the returns screen in `frontend/tests/e2e/investments/returns.spec.ts`

**Checkpoint**: all four P1 stories done: this is the first full release.

---

## Phase 7: User Story 5 — Gold and silver: physical, digital and SGBs (Priority: P2)

**Goal**: metal items valued on metal content, digital gold, SGBs with interest, pledges linked to F05.

**Independent Test**: quickstart scenario 5.

### Tests for User Story 5 (write first)

- [x] T084 [P] [US5] Golden-file test for the bullion adapter on a stored sample and a unit test of the purity-factor fallback in `backend/tests/integration/investments/test_bullion_adapter.py`
- [x] T085 [P] [US5] Unit tests: 40 g 22K at ₹7,150.00/g = ₹2,86,000.00 with making charges inside cost; purity unknown gives Unknown; inherited item has Unknown cost and gain; pledged item cannot be sold, in `backend/tests/unit/investments/test_metals.py`
- [X] T086 [P] [US5] Tests for SGB expected interest generation and matching an arriving ₹750.00 credit by reclassification, in `backend/tests/unit/investments/test_sgb.py`
- [x] T087 [P] [US5] Acceptance test for quickstart scenario 5 in `backend/tests/acceptance/investments/test_us5_gold.py`

### Implementation for User Story 5

- [X] T088 [US5] Create the `MetalItem` and `PledgeLink` tables (per data-model.md `MetalItem.purity`, `MetalItem.weight_grams`, `MetalItem.sold_at` blocked while pledged, `PledgeLink.closes_pledge_id`) with RLS in `backend/pfm/investments/infrastructure/models/metals.py` and migration `0004_metals.py`
- [x] T089 [US5] Implement the bullion rate adapter (publisher per plan.md O-02, with the owner-entered labelled fallback) in `backend/pfm/investments/infrastructure/price_sources/bullion.py`
- [X] T090 [US5] Implement metal item, digital gold and SGB services (terms, expected interest credits, interest match, redemption as a sale) in `backend/pfm/investments/application/metals.py` and `backend/pfm/investments/application/sgb.py`
- [X] T091 [US5] Implement pledge, release and the guard on sale or transfer, plus the F05-facing `pledge_status` and `pledged_items_value` and the `LoansPort` fake, in `backend/pfm/investments/application/pledges.py`
- [X] T092 [US5] Add the metal item and pledge endpoints in `backend/pfm/investments/api/metals.py`
- [x] T093 [P] [US5] Build the Gold and silver screen (items, value versus cost, pledge badge) in `frontend/src/app/investments/gold/page.tsx`
- [x] T094 [P] [US5] Build the metal item create and edit form (weight, purity, making charges, invoice link, pledge action) in `frontend/src/components/investments/MetalItemForm.tsx`
- [ ] T095 [US5] Playwright test with axe for the gold screen and pledge flow in `frontend/tests/e2e/investments/gold.spec.ts`

---

## Phase 8: User Story 6 — Retirement: EPF, PPF and NPS (Priority: P2)

**Goal**: EPF, PPF and NPS balances with as-of dates, contributions and interest this FY, dates and total;
no unconfirmed interest in balances.

**Independent Test**: quickstart scenario 6.

### Tests for User Story 6 (write first)

- [x] T096 [P] [US6] Golden-file tests for the EPF passbook and NPS statement readers in `backend/tests/integration/investments/test_epf_nps_readers.py`
- [X] T097 [P] [US6] Unit tests for the EPF/PPF balance gate (opening + contributions + interest − withdrawals = closing) and the retirement summary (labelled projection never added to balance) in `backend/tests/unit/investments/test_retirement.py`
- [x] T098 [P] [US6] Acceptance test for quickstart scenario 6 in `backend/tests/acceptance/investments/test_us6_retirement.py`

### Implementation for User Story 6

- [X] T099 [US6] Create the `RetirementAccount` table (per data-model.md `RetirementAccount.maturity_or_vesting_date`, `RetirementAccount.last_statement_date`) in `backend/pfm/investments/infrastructure/models/retirement.py` and migration `0005_retirement.py`
- [x] T100 [US6] Implement the built-in `epf_passbook` and `nps_statement` readers and the balance gate in `backend/pfm/investments/infrastructure/readers/epf_passbook/`, `backend/pfm/investments/infrastructure/readers/nps_statement/` and `backend/pfm/investments/domain/gates.py`
- [ ] T101 [US6] Implement the EPF, PPF and NPS posting adapters, PPF manual flow and Tier I/II handling in `backend/pfm/investments/application/imports/epf_nps.py` and `backend/pfm/investments/application/ppf.py`
- [X] T102 [US6] Implement `retirement_summary` (contributions this FY, interest, dates, projection) and the `/investments/retirement` endpoint in `backend/pfm/investments/application/retirement.py` and `backend/pfm/investments/api/retirement.py`
- [x] T103 [P] [US6] Build the Retirement screen in `frontend/src/app/investments/retirement/page.tsx`
- [ ] T104 [US6] Playwright test with axe for the retirement screen in `frontend/tests/e2e/investments/retirement.spec.ts`

---

## Phase 9: User Story 7 — Asset allocation (Priority: P2)

**Goal**: allocation by class on responsibility or legal view, unvalued listed separately, optional target
with drift as information.

**Independent Test**: quickstart scenario 7.

### Tests for User Story 7 (write first)

- [x] T105 [P] [US7] Unit and property tests: class percentages equal value over total and sum to exactly 100.00 (largest remainder); hybrid stays hybrid unless split; unvalued not counted at zero; drift in points and rupees with no advice wording, in `backend/tests/unit/investments/test_allocation.py` and `backend/tests/property/investments/test_allocation_properties.py`
- [x] T106 [P] [US7] Acceptance test for quickstart scenario 7 (50 / 16.67 / 23.83 / 9.5) in `backend/tests/acceptance/investments/test_us7_allocation.py`

### Implementation for User Story 7

- [X] T107 [US7] Create `TargetAllocation` and `AllocationSplit` (each version sums to exactly 100 per data-model.md `TargetAllocation.percent`) and the per-tenant settings in `backend/pfm/investments/infrastructure/models/allocation.py` and migration `0006_allocation.py`
- [X] T108 [US7] Implement the allocation and drift services (responsibility and legal views, owner-share allocation with the common allocator) in `backend/pfm/investments/domain/allocation.py` and `backend/pfm/investments/application/allocation.py`
- [X] T109 [US7] Add the allocation and target endpoints in `backend/pfm/investments/api/allocation.py`
- [x] T110 [P] [US7] Build `AllocationChart` (four series plus "Other classes", direct labels and patterns, "View as table") with Vitest tests in `frontend/src/components/investments/AllocationChart.tsx` and `frontend/tests/investments/AllocationChart.test.tsx`
- [x] T111 [P] [US7] Build the Allocation screen with the target editor and drift table in `frontend/src/app/investments/allocation/page.tsx`
- [ ] T112 [US7] Playwright test with axe in light and dark for the allocation screen in `frontend/tests/e2e/investments/allocation.spec.ts`

---

## Phase 10: User Story 8 — SIPs, unlisted shares and other investments (Priority: P3)

**Goal**: SIP plans linked to F10 obligations, unlisted shares at cost or an owner estimate, FDs and RDs
from F02 shown in the portfolio.

**Independent Test**: quickstart scenario 8.

### Tests for User Story 8 (write first)

- [X] T113 [P] [US8] Unit tests for SIP detection from CAS transactions, instalments made and missed, state transitions, in `backend/tests/unit/investments/test_sip.py`
- [x] T114 [P] [US8] Tests for the `ObligationsPort` fake and the no-op fallback note in `backend/tests/unit/investments/test_obligations_port.py`
- [x] T115 [P] [US8] Acceptance test for quickstart scenario 8 in `backend/tests/acceptance/investments/test_us8_sip_unlisted.py`

### Implementation for User Story 8

- [X] T116 [US8] Create the `SipPlan` table (per data-model.md `SipPlan.status`, `SipPlan.origin`, `SipPlan.day_of_month`, `SipPlan.amount`) in `backend/pfm/investments/infrastructure/models/sip.py` and migration `0007_sip.py`
- [X] T117 [US8] Implement SIP detection, create, confirm, pause, end and the `ObligationsPort` with its no-op adapter in `backend/pfm/investments/application/sips.py` and `backend/pfm/investments/application/ports.py`
- [X] T118 [US8] Implement unlisted-share and other manual holdings with an owner valuation labelled Inferred in `backend/pfm/investments/application/manual_holdings.py`
- [X] T119 [US8] Add the SIP endpoints in `backend/pfm/investments/api/sips.py`
- [x] T120 [P] [US8] Build the SIPs screen in `frontend/src/app/investments/sips/page.tsx`
- [ ] T121 [US8] Playwright test with axe for the SIPs screen in `frontend/tests/e2e/investments/sips.spec.ts`

---

## Phase 11: Added investment types and foreign holdings (FR-001, FR-002, FR-013a–c)

**Purpose**: the types added by the 2026-11-28 clarification. They extend US2 (valuation), US3 (transactions) and US4 (returns), so their tasks carry those stories.

- [x] T122 [P] [US2] Tests for the valuation rules of bonds (exchange close or face plus accrued interest), REITs and InvITs, post-office schemes, peer-to-peer outstanding principal less defaults and crypto, in `backend/tests/unit/investments/test_valuation_added_types.py`
- [X] T123 [US2] Implement those valuation rules in `backend/pfm/investments/domain/valuation_rules.py` and the post-office accrual from `PostOfficeRule`
- [x] T124 [P] [US3] Tests for bond coupon and maturity, REIT/InvIT distributions split into interest, dividend and capital repayment (repayment reduces cost), crypto transfers between own holdings (lots keep dates, no sale) and P2P principal/interest, default and write-off, in `backend/tests/unit/investments/test_added_transactions.py`
- [x] T125 [US3] Implement those transaction types and the matching posting-template usage in `backend/pfm/investments/application/transactions.py` and `backend/pfm/investments/domain/replay.py`
- [x] T126 [P] [US2] Tests for the foreign price/currency split (price effect + currency effect = INR gain exactly; unknown rate gives Unknown INR value) in `backend/tests/unit/investments/test_fx_split.py` and `backend/tests/property/investments/test_fx_split_properties.py`
- [x] T127 [US2] Implement foreign holdings: native-currency cost and price, INR through F02 rates at purchase and valuation dates, the split, and the foreign-asset flag in `backend/pfm/investments/domain/fx.py` and `backend/pfm/investments/application/foreign.py`
- [X] T128 [US4] Make returns computable in INR and in the holding's own currency (FR-013b) in `backend/pfm/investments/application/returns.py`
- [x] T129 [US2] Implement the crypto and foreign-stock price adapters (bulk endpoints; labelled owner-entered fallback per plan.md O-04) in `backend/pfm/investments/infrastructure/price_sources/crypto.py` and `backend/pfm/investments/infrastructure/price_sources/foreign_eod.py`
- [X] T130 [US2] Implement the `foreign_asset_statement` and `realised_gains` read models and their endpoints in `backend/pfm/investments/application/reports.py` and `backend/pfm/investments/api/reports.py`
- [x] T131 [P] [US2] Acceptance test for quickstart scenario 10 in `backend/tests/acceptance/investments/test_foreign_holdings.py`

---

## Phase 12: Polish & Cross-Cutting Concerns

- [X] T132 [P] Implement the `investments.application` public read DTOs for F05, F07, F10, F11, F12, F14, F17 and F18 per [contracts/ingestion-port.md](contracts/ingestion-port.md) section 5, and the `HoldingValuationInputsChanged` event, in `backend/pfm/investments/application/public.py` and `backend/pfm/investments/application/events.py`
- [x] T133 [P] Add audit records to every import, manual transaction, valuation override, corporate action and target change, and test each (FR-030), in `backend/tests/integration/investments/test_audit.py`
- [X] T134 [P] Add the nightly check that flags quantity drift and unmatched cash legs older than the setting, in `backend/pfm/investments/infrastructure/tasks.py`
- [x] T135 Run quickstart scenario 9 (cash legs, no double counting) and 11 (privacy, security, isolation) as acceptance tests in `backend/tests/acceptance/investments/test_cash_legs_and_security.py`
- [x] T136 [P] Extend the isolation suite so every F06 endpoint is tested for cross-tenant and cross-member access (SC-009) in `backend/tests/isolation/test_investments_isolation.py`
- [x] T137 [P] Add the contract-schema test that no full identifier field appears in any response except reveal-identifier in `backend/tests/contract/test_investments_no_identifiers.py`
- [x] T138 Verify the 100% line and branch coverage gate for `pfm/investments`, record any `pragma: no cover` with its justification, and fix gaps in `backend/pyproject.toml` and the affected tests
- [ ] T139 [P] Run the DESIGN_RULES.md pre-ship checklist and the accessibility checklist on every F06 screen and fix findings in `frontend/src/app/investments/`
- [ ] T140 Run the full quickstart in [quickstart.md](quickstart.md) end to end with explicit timeouts, and record estimate against actual in `specs/009-investment-portfolio/quickstart.md` notes

### Cross-feature follow-ups (documentation amendments, tracked here and made in the named feature)

- [X] T141 [P] Amend the F03 plan and tasks to provide `register_statement_kind` and the pluggable gate described in [contracts/ingestion-port.md](contracts/ingestion-port.md) (plan O-01), in `specs/004-statement-ingestion/plan.md` and `specs/004-statement-ingestion/tasks.md`
- [X] T142 [P] Amend the F14 plan to consume `realised_gains`, `income_summary`, `foreign_asset_statement` and `section_80c_contributions` from `investments.application` (plan O-06, O-11), in `specs/016-tax-planner/plan.md`
- [X] T143 [P] Amend the F04, F07 and F17 specs so reports treat the "Investment gains" income group separately and exclude it from the savings rate by default (plan O-13), in `specs/005-categorisation-budgets/spec.md`, `specs/010-net-worth-dashboard/spec.md` and `specs/011-financial-reports/spec.md`
- [X] T144 [P] Amend the F10 plan to accept `ObligationsPort` SIP obligations and report paid and missed status back (plan O-09), in `specs/008-bills-obligations/plan.md`; replace the no-op adapter then
- [X] T145 [P] Amend the F05 plan to call `pledge_items`, `release_pledge`, `pledge_status` and `pledged_items_value` from `investments.application` (plan R14), in `specs/007-loan-management/plan.md`

---

## Dependencies & Execution Order

- **Phase 1** (Setup) has no dependency. **Phase 2** (Foundational) depends on Phase 1 and on F01/F02 prerequisites; it blocks everything else.
- **US2 (Phase 4)** needs only Phase 2 and can be built before US1 on manual data. **US1 (Phase 3)** needs Phase 2 and F03's extension point (decided, O-01).
- **US3 (Phase 5)** needs Phase 2 and the F03 extension point for imports; manual entry and corporate actions need only Phase 2. **US4 (Phase 6)** needs US2's valuation and Phase 2's cash flows.
- **US5, US6, US7, US8** need Phase 2 and US2. US6 imports need F03. US7 needs US2 and F02's deposit read function (T008). US8 detection reads US1's CAS transactions.
- **Phase 11** extends US2, US3 and US4 and follows them. **Phase 12** is last.
- **Source verification (plan O-02, O-03, O-04, O-14, all resolved to the plan default)**: the price-source spike in T053 must finish before T089 and T129. A source the spike cannot verify uses the owner-approved labelled owner-entered fallback; nothing else waits on it.
- Within each story: tests first and failing, then domain, then application, then API, then UI.

## Parallel Execution Examples

- Phase 2: T009, T010, T014, T019, T021, T023 and T032 can run together once T007 and T008 exist.
- US2: T049, T050, T051 and T052 (tests) together; T059 and T060 (UI) together after T058.
- US4: T076, T077 and T078 together.
- After US2: US5, US6, US7 and US8 can proceed in parallel by different people.

## Implementation Strategy

1. **MVP**: Phase 1, Phase 2, then **US2** (manual holdings valued with cost, source and date), then **US1** (CAS import) and **US4** (returns). That is the owner's main need: mutual funds correctly imported, valued and measured. If F03's extension point is late, ship US2 and US4 on manual entry first.
2. Add US3 (stocks and ETFs) to complete the four P1 stories.
3. Add US5, US6, US7 in any order (gold, retirement, allocation), then US8.
4. Phase 11 (added types and foreign holdings) can be pulled earlier when the owner holds those types.
5. Close with Phase 12 and the coverage and accessibility gates.
