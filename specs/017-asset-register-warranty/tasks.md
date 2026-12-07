---

description: "Task list for F15 Asset Register & Warranty Manager"
---

# Tasks: Asset Register & Warranty Manager (F15)

**Input**: Design documents from `specs/017-asset-register-warranty/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md)

**Tests**: Required. The constitution (Principle IX) makes automated tests mandatory, test-first for
the money core (capitalisation, cost components, depreciation, coverage, disposal arithmetic), with
100% line and branch coverage. In every story phase, write the test tasks first and confirm they fail
before implementing.

**Organization**: Tasks are grouped by user story (US1–US7 from spec.md) so each story can be built,
tested and demonstrated on its own after the foundation.

**UI work**: read [DESIGN_RULES.md](../../DESIGN_RULES.md) first (tokens only, inventory components
only, voice rules, pre-ship checklist). Plan R18 allows no new component.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: the user story the task belongs to (US1–US7)
- Field constraints are cited as `data-model.md Entity.field`; the data model is the source of truth.
- Dependencies on other features are reached only through ports with test stubs (plan.md), so no
  story waits for F03, F05, F10, F16, F18 or F19.

## Path Conventions

`backend/pfm/assets/{domain,application,infrastructure,api}/`, `backend/tests/{unit,property,integration,contract,isolation,acceptance}/assets/`,
`frontend/src/{app,components}/`, `frontend/tests/`, fixtures in `tests/fixtures/anonymised/f15/`.

---

## Phase 1: Setup

- [X] T001 Create the `pfm.assets` module skeleton with `domain/`, `application/`, `infrastructure/`, `api/` packages, `apps.py` and test directories under `backend/tests/*/assets/` per plan.md "Source Code" in `backend/pfm/assets/`
- [X] T002 [P] Add the import-linter contract: `assets` may import only `ledger.application`, `documents.application`, `identity.application`, `audit.application` and `pfm.common`; nothing imports `assets` internals, in `.importlinter`
- [ ] T003 [P] Create anonymised synthetic fixtures (invoices, seeded purchase history from quickstart.md "Setup", assistant proposal samples) in `tests/fixtures/anonymised/f15/`
- [ ] T004 [P] Create the frontend route folders and empty pages for `/assets`, `/assets/new`, `/assets/[id]`, `/assets/suggestions`, `/warranties`, `/settings/assets` in `frontend/src/app/`

---

## Phase 2: Foundational (blocks all stories)

**Purpose**: shared reference data, tables, ledger accounts and cross-module registrations

- [X] T005 Confirm the share allocator and field-encryption helper are in `pfm.common`; move them from `accounts` if not, keeping F02 tests green, in `backend/pfm/common/`
- [X] T006 [P] Add system accounts `SYS-ASSETS`, `SYS-ASSETS-PENDING`, `SYS-ASSET-DISPOSAL` (data-model.md "Ledger module additions") to the ledger reference seeding and a data migration for existing households in `backend/pfm/ledger/`
- [X] T007 [P] Write the shared datasets `depreciation_defaults_v1.json` and `durable_merchants_v1.json` and the loader per data-model.md `DepreciationDefault.rate_pct`, `DepreciationDefault.category`, `DurableMerchant.normalised_name` in `backend/pfm/assets/domain/reference/`
- [X] T008 Create the base models and migration for `Asset`, `AssetHoldingVersion`, `AssetHoldingShare`, `AssetPurchaseLink`, `AssetCostComponent`, `AssetFunding`, `AssetSettings`, `DepreciationOverride` with RLS, append-only triggers, the share-sum deferred trigger and the component-sum deferred trigger; cite data-model.md `Asset.category`, `Asset.capitalised`, `Asset.ledger_account_id`, `Asset.state`, `AssetHoldingShare.legal_pct`, `AssetHoldingShare.responsibility_pct`, `AssetPurchaseLink.amount`, `AssetCostComponent.amount`, `AssetSettings.capitalisation_threshold` in `backend/pfm/assets/infrastructure/models.py`
- [ ] T009 [P] Write migration and integration tests for the triggers (shares sum to 100, components equal cost, append-only, RLS fail-closed) in `backend/tests/integration/assets/test_triggers.py`
- [X] T010 Implement `ledger_gateway.py`, the only code calling `ledger.application` (create asset account, post reclassification, opening entry, reversal, close account, read line remaining and visibility) in `backend/pfm/assets/infrastructure/ledger_gateway.py`
- [X] T011 [P] Register vault link targets `asset`, `asset_cover`, `asset_claim` (with link roles) in `backend/pfm/assets/infrastructure/apps.py`, behind the F01 attachment port until F09 exists
- [X] T012 [P] Define DTOs, tenant-scoped repositories and the audit helper for the module in `backend/pfm/assets/application/` and `backend/pfm/assets/infrastructure/repositories.py`
- [X] T013 [P] Add the shared API plumbing (router, problem mapping, idempotency, cursor pagination, serializers rejecting unknown fields) in `backend/pfm/assets/api/urls.py` and `backend/pfm/assets/api/serializers.py`
- [ ] T014 [P] Add the contract test harness running schemathesis against `specs/017-asset-register-warranty/contracts/openapi.yaml` in `backend/tests/contract/test_assets_contract.py`
- [ ] T015 [P] Generate the typed API client and add shared frontend pieces (`AssetSummaryRow`, `ValueLabel`, `CoverageText`, money formatting) composed from inventory components in `frontend/src/components/assets/`
- [X] T016 Add `AssetSettings` and `DepreciationOverride` application services (cite data-model.md `AssetSettings.warranty_lead_days`, `AssetSettings.amc_lead_days`, `AssetSettings.expiry_lead_days`, `AssetSettings.expiring_window_days`, `AssetSettings.valuation_stale_months`, `AssetSettings.durable_category_ids`, `DepreciationOverride.rate_pct`, `DepreciationOverride.category`) plus `GET/PATCH /asset-settings` (owner only; property not depreciable, rate range) in `backend/pfm/assets/application/settings.py` and `backend/pfm/assets/api/views.py`
- [ ] T017 [P] Test `/asset-settings` and build the settings page (kept here because later stories read the settings; no story label by design) (threshold, lead times, depreciation rates; unit, contract, Vitest) in `backend/tests/unit/assets/test_settings.py` and `frontend/src/app/settings/assets/page.tsx`

**Checkpoint**: tables, accounts, gateway and API plumbing ready.

---

## Phase 3: User Story 1 - Register an asset from a purchase (P1) 🎯 MVP

**Goal**: register an asset from a posted purchase (full, partial, opening, warranty-only), move the
amount out of spending through a linked reclassification, with holders and documents.

**Independent test**: quickstart scenarios 1–4, 5 (stubs), 16, 17.

### Tests (write first)

- [X] T018 [P] [US1] Unit and Hypothesis tests for `capitalisable_remaining`, partial capitalisation and component-sum rules in `backend/tests/unit/assets/test_capitalise.py` and `backend/tests/property/assets/test_capitalise.py`
- [X] T019 [P] [US1] Integration tests: reclassification posting, original entry untouched, locked-period fallback, opening-balance entry at tracking start, loan clearing via `SYS-ASSETS-PENDING`, concurrent double capitalisation posts once, in `backend/tests/integration/assets/test_register.py`
- [X] T020 [P] [US1] Property test: registration lowers spending by exactly the capitalised amount and leaves net worth unchanged; cost equals the sum of components in `backend/tests/property/assets/test_registration_invariants.py`
- [ ] T021 [P] [US1] Contract and isolation tests for `/assets`, `/assets/{id}`, `/assets/{id}/purchases`, `/assets/{id}/holders`, `/assets/{id}/fundings`, `/purchase-candidates` in `backend/tests/contract/` and `backend/tests/isolation/test_assets_isolation.py`
- [ ] T022 [P] [US1] Acceptance test for US1 scenarios 1–7, the warranty-only edge case, the bought-for-someone-else (0% responsibility) default and the gold redirect in `backend/tests/acceptance/assets/test_us1.py`

### Implementation

- [X] T023 [P] [US1] Implement pure rules `capitalise.py` (remaining amount, partial split, component-sum validation) with `Decimal` only in `backend/pfm/assets/domain/capitalise.py`
- [X] T024 [US1] Implement `register.py` and `purchases.py`: modes `from_purchase`, `opening`, `warranty_only`, `loan_disbursal`; one transaction with ledger postings, purchase links, components, holding version and audit; row lock on the source line key; cite data-model.md `Asset.cost_source`, `Asset.acquired_for_person_id`, `Asset.purchase_date`, `AssetCostComponent.kind`, `AssetPurchaseLink.kind`, `AssetPurchaseLink.source_line_id` in `backend/pfm/assets/application/register.py`
- [X] T024a [US1] Implement the gold-jewellery redirect: refuse registration with `gold_belongs_in_investments` when the owner picks the "gold or silver jewellery" choice on the registration form or the name matches the shared keyword list in `backend/pfm/assets/domain/reference/gold_keywords_v1.json`, pointing to F06, in `backend/pfm/assets/application/register.py`
- [X] T025 [P] [US1] Implement holders and responsibility (cite data-model.md `AssetHoldingVersion.effective_from`; new version, shares, default 0%-responsibility to warranty-only rule, legal and responsibility views) in `backend/pfm/assets/application/holders.py`
- [X] T026 [P] [US1] Implement funding links (cite data-model.md `AssetFunding.kind`, `AssetFunding.external_id`; loan, card EMI; counted once) in `backend/pfm/assets/application/fundings.py`
- [X] T027 [P] [US1] Encrypt serial numbers with blind index and last-four masking; cite data-model.md `Asset.serial_number_enc`, `Asset.serial_blind_index` in `backend/pfm/assets/infrastructure/models.py`
- [X] T028 [US1] Implement register list with search and filters (name, brand, model, exact serial), totals with "excludes unknown" count, and `/purchase-candidates` in `backend/pfm/assets/application/queries.py`
- [X] T029 [US1] Implement the `AssetDocumentReader` port, the stub adapter and `POST /asset-document-readings` (stores nothing; shows total difference; clear message when no reader) in `backend/pfm/assets/application/readings.py`
- [X] T030 [US1] Implement API views for the endpoints in T021 and T029 in `backend/pfm/assets/api/views.py`
- [X] T031 [P] [US1] Build the register list page with search, filters and money/unknown formatting in `frontend/src/app/assets/page.tsx`
- [ ] T032 [P] [US1] Build the registration form (purchase picker, partial amounts, components, holders, document attach, reader suggestions to confirm, warranty-only choice) in `frontend/src/app/assets/new/page.tsx`
- [ ] T033 [US1] Build the asset detail page shell with Overview and Documents tabs (show asset value and outstanding loan separately and plainly when a loan exceeds the value; one invoice linkable to several assets)  and component tests, Playwright flow with axe in `frontend/src/app/assets/[id]/page.tsx` and `frontend/tests/e2e/assets-register.spec.ts`

**Checkpoint**: US1 delivers a usable register on its own (MVP).

---

## Phase 4: User Story 2 - Be told about likely assets (P1)

**Goal**: suggest durable purchases at or above the threshold; accept pre-fills registration; dismiss
is permanent.

**Independent test**: quickstart scenario 6.

- [X] T034 [P] [US2] Unit tests for `should_suggest` (threshold, category, merchant, capitalised, dismissed) in `backend/tests/unit/assets/test_suggest.py`
- [X] T035 [P] [US2] Integration tests for the `EntriesPosted` handler, the nightly sweep, post-hoc re-categorisation and threshold change in `backend/tests/integration/assets/test_suggestions.py`
- [ ] T036 [P] [US2] Contract, isolation and acceptance tests for `/asset-suggestions`, `/durable-merchants` and US2 scenarios 1–4 in `backend/tests/contract/` and `backend/tests/acceptance/assets/test_us2.py`
- [X] T037 [P] [US2] Implement the pure rule in `backend/pfm/assets/domain/suggest.py`
- [X] T037a [US2] Check the starter tree for Electronics, Appliances, Furniture and Vehicles nodes; add any missing nodes in `category_template_v2` by an additive data migration and resolve `AssetSettings.durable_category_ids` defaults from them, falling back to empty with a settings prompt if F04 changes the tree, in `backend/pfm/ledger/` and `backend/pfm/assets/application/settings.py`
- [X] T038 [US2] Add the `AssetSuggestion` model and migration; cite data-model.md `AssetSuggestion.state`, `AssetSuggestion.reason`, unique `AssetSuggestion.line_id` in `backend/pfm/assets/infrastructure/models.py`
- [X] T039 [US2] Implement the handler, nightly sweep task, stale marking, dismiss and prefill, and subscribe in `apps.py` in `backend/pfm/assets/application/suggestions.py` and `backend/pfm/assets/infrastructure/tasks.py`
- [X] T040 [US2] Implement suggestion and merchant endpoints in `backend/pfm/assets/api/views.py`
- [X] T041 [P] [US2] Build the suggestions page (accept to prefilled form, dismiss) in `frontend/src/app/assets/suggestions/page.tsx`

---

## Phase 5: User Story 3 - Track warranties and AMCs (P1)

**Goal**: record covers, show coverage status and chain, link costs as spending, expose reminders.

**Independent test**: quickstart scenarios 7–9.

- [X] T042 [P] [US3] Unit and Hypothesis tests for `coverage()` (chain text, expiring window, expired, unknown, monotone in date) and reminder dates in `backend/tests/unit/assets/test_coverage.py` and `backend/tests/property/assets/test_coverage.py`
- [ ] T043 [P] [US3] Integration, contract, isolation and acceptance tests for covers, payments, renew, `/coverage`, `/asset-reminders` and US3 scenarios 1–5, including a stub F10 consumer that reads `/asset-reminders` and creates a reminder 30 days before warranty end and an AMC renewal item 15 days before renewal (proves FR-009 within F15's boundary), in `backend/tests/integration/assets/test_covers.py` and `backend/tests/acceptance/assets/test_us3.py`
- [X] T044 [P] [US3] Implement `coverage.py` and `reminders.py` pure rules in `backend/pfm/assets/domain/`
- [X] T045 [US3] Add `AssetCover` and `AssetCoverPayment` models and migration; cite data-model.md `AssetCover.kind`, `AssetCover.start_date`, `AssetCover.end_date`, `AssetCover.visits_included`, `AssetCover.renewal_cost`, `AssetCover.reminder_lead_days`, `AssetCover.state` in `backend/pfm/assets/infrastructure/models.py`
- [X] T046 [US3] Implement `covers.py` (create with default extended start after manufacturer end, edit, cancel, renew, link payment as spending only) and `reminders.upcoming` feed in `backend/pfm/assets/application/covers.py` and `backend/pfm/assets/application/reminders.py`
- [X] T047 [US3] Implement cover, coverage and reminder endpoints in `backend/pfm/assets/api/views.py`
- [ ] T048 [P] [US3] Build the Cover tab (reader suggestions from a warranty card via `/asset-document-readings` shown for confirmation; when dates are unknown, show coverage "Unknown" with a prompt to add the warranty card) and the `/warranties` coverage view with filters and a "Due soon" list in `frontend/src/app/assets/[id]/` and `frontend/src/app/warranties/page.tsx`

---

## Phase 6: User Story 4 - Log warranty and AMC claims (P2)

**Goal**: claims with status events and cost; AMC visits used and remaining.

**Independent test**: quickstart scenario 10.

- [X] T049 [P] [US4] Unit tests for claim transitions and visit counts (used, remaining, extra) in `backend/tests/unit/assets/test_claims.py`
- [ ] T050 [P] [US4] Integration, contract, isolation and acceptance tests for claims, events, visits and US4 scenarios 1–2 in `backend/tests/integration/assets/test_claims.py` and `backend/tests/acceptance/assets/test_us4.py`
- [X] T051 [US4] Add `AssetClaim`, `AssetClaimEvent`, `AmcVisit` models and migration; cite data-model.md `AssetClaim.status`, `AssetClaim.cover_id`, `AssetClaim.claim_date`, `AssetClaim.cost_borne`, `AmcVisit.cover_id`, `AmcVisit.status` in `backend/pfm/assets/infrastructure/models.py`
- [X] T052 [US4] Implement `claims.py` (create, events with allowed transitions, documents needed with named gaps, cost link) and visit logging in `backend/pfm/assets/application/claims.py`
- [X] T053 [US4] Implement claim and visit endpoints in `backend/pfm/assets/api/views.py`
- [ ] T054 [P] [US4] Build the claims and visits section of the Cover tab and the History tab in `frontend/src/app/assets/[id]/`

---

## Phase 7: User Story 5 - Know what my assets are worth now (P2)

**Goal**: current value with method, source, date; depreciation estimate; owner valuations; assistant
propose-then-accept; unknown never zero; feed for net worth.

**Independent test**: quickstart scenarios 11–12.

- [X] T055 [P] [US5] Unit and Hypothesis tests for depreciation (₹60,000, 20%, 2 years = ₹38,400.00; non-increasing; no float), current-value selection, staleness, unknown in `backend/tests/unit/assets/test_depreciation.py` and `backend/tests/property/assets/test_valuation.py`
- [ ] T056 [P] [US5] Integration, contract, isolation and acceptance tests for valuations, research brief field set, proposals (assistant cannot accept), expiry, `/asset-values` and US5 scenarios 1–5 in `backend/tests/integration/assets/test_valuations.py` and `backend/tests/acceptance/assets/test_us5.py`
- [X] T057 [P] [US5] Implement `depreciation.py` and `valuation.py` pure rules (integer exponent, `ROUND_HALF_UP`) in `backend/pfm/assets/domain/`
- [X] T058 [US5] Add `AssetValuation` and `AssetValuationProposal` models and migration; cite data-model.md `AssetValuation.value`, `AssetValuation.method`, `AssetValuation.source`, `AssetValuation.value_date`, `AssetValuation.status`, `AssetValuationProposal.state` in `backend/pfm/assets/infrastructure/models.py`
- [X] T059 [US5] Implement `valuations.py` (owner entry, history, current value, brief with the closed field set, proposal create, accept for person sessions only, reject, 90-day expiry task, full audit) in `backend/pfm/assets/application/valuations.py`
- [X] T060 [US5] Implement `values.py` feed for F07 (value or unknown, cost, revaluation, unknown count) in `backend/pfm/assets/application/values.py`
- [X] T061 [US5] Implement valuation, brief, proposal and `/asset-values` endpoints in `backend/pfm/assets/api/views.py`
- [ ] T062 [P] [US5] Build the Value tab (labelled estimate, Freshness line for stale, history, proposal review with accept and reject) in `frontend/src/app/assets/[id]/`

---

## Phase 8: User Story 6 - Vehicles and property basics (P2)

**Goal**: vehicle and property details, expiry dates with reminders, property cost components, single
property record for F22.

**Independent test**: quickstart scenario 13.

- [ ] T063 [P] [US6] Integration, contract, isolation and acceptance tests for vehicle, property and expiries (encryption, masking, reminders, ₹80,55,000.00 flat, co-owners, category checks) and US6 scenarios 1–5 in `backend/tests/integration/assets/test_vehicle_property.py` and `backend/tests/acceptance/assets/test_us6.py`
- [X] T064 [US6] Add `VehicleDetails`, `PropertyDetails`, `AssetExpiry` models and migration with category check constraints; cite data-model.md `VehicleDetails.registration_enc`, `VehicleDetails.fuel_type`, `PropertyDetails.property_type`, `PropertyDetails.address_sealed`, `AssetExpiry.kind`, `AssetExpiry.reminder_lead_days`, `AssetExpiry.supersedes_id` in `backend/pfm/assets/infrastructure/models.py`
- [X] T065 [US6] Implement `vehicles.py`, `properties.py` and `expiries.py` (renewal supersedes, reminder feed items) in `backend/pfm/assets/application/`
- [X] T066 [US6] Implement vehicle, property and expiry endpoints in `backend/pfm/assets/api/views.py`
- [ ] T067 [P] [US6] Build the Vehicle and Property tabs with masked identifiers and expiry list in `frontend/src/app/assets/[id]/`

---

## Phase 9: User Story 7 - Sell, gift or write off an asset (P3)

**Goal**: close assets as sold, gifted, written off, returned or replaced with correct postings and
labelled figures.

**Independent test**: quickstart scenarios 14–15.

- [X] T068 [P] [US7] Unit and Hypothesis tests for disposal arithmetic (₹8,00,000 cost, ₹2,80,000 carried, ₹3,20,000 proceeds: ledger result −₹4,80,000, gain ₹40,000; account closes to zero; unknown carried value gives unknown gain) in `backend/tests/unit/assets/test_disposal.py` and `backend/tests/property/assets/test_disposal.py`
- [ ] T069 [P] [US7] Integration, contract, isolation and acceptance tests for sold (including pending proceeds), gifted, written off, returned (reversal), replaced and US7 scenarios 1–4 in `backend/tests/integration/assets/test_disposal.py` and `backend/tests/acceptance/assets/test_us7.py`
- [X] T070 [P] [US7] Implement `disposal.py` pure rules (ledger result, carried-value gain, labels) in `backend/pfm/assets/domain/disposal.py`
- [X] T071 [US7] Add the `AssetDisposal` model and migration; cite data-model.md `AssetDisposal.type`, `AssetDisposal.disposal_date`, `AssetDisposal.state`, `AssetDisposal.carried_value`, `AssetDisposal.ledger_result`, `AssetDisposal.gain_loss` in `backend/pfm/assets/infrastructure/models.py`
- [X] T072 [US7] Implement `disposal.py` application service (preview, record, proceeds match, return reversal, close account, reverse disposal) in one transaction with audit in `backend/pfm/assets/application/disposal.py`
- [X] T073 [US7] Implement disposal endpoints in `backend/pfm/assets/api/views.py`
- [ ] T074 [P] [US7] Build the disposal flow with preview panel and the closed-asset read-only view in `frontend/src/app/assets/[id]/` and `frontend/src/components/assets/DisposalPreviewPanel.tsx`

---

## Phase 10: Polish & Cross-Cutting

- [ ] T075 [P] Run the full quickstart scenarios 1–21 and record results in `specs/017-asset-register-warranty/checklists/quickstart-run.md`
- [ ] T076 [P] Bounded-time performance test (register list under 1 second for 200 seeded assets, suggestion sweep under 2 seconds for about 300 transactions; set explicit timeouts) and acceptance tests for SC-001 to SC-007 on a seeded household (suggestion precision, net worth unchanged, reminders at lead times, 15-second find, hand-computed depreciation and disposal, no unknown as zero, isolation) in `backend/tests/acceptance/assets/test_success_criteria.py`
- [X] T077 [P] Audit-completeness test (FR-020): every registration, reclassification, valuation, cover change, claim and disposal writes an audit record in the same transaction, in `backend/tests/integration/assets/test_audit.py`; and security tests: no serial or registration number beyond last four in responses, logs or audit; research brief schema closed; unknown fields rejected in `backend/tests/integration/assets/test_security.py`
- [ ] T078 [P] Playwright with axe in light and dark mode on all five routes, design-token lint and DESIGN_RULES.md pre-ship checklist in `frontend/tests/e2e/assets-a11y.spec.ts`
- [ ] T079 Verify 100% line and branch coverage, import-linter, mypy, ruff, and the OpenAPI contract diff (bounded timeouts per the constitution) in CI config `backend/` and `frontend/`
- [ ] T080 [P] Document handover changes for other features (F05 disbursal account, F10 feed, F07 values, F16 link, F22 property, F17 reports: show `SYS-ASSET-DISPOSAL` results and disposal gain or loss under "asset disposals", separate from income and spending, per the OQ1 outcome) and update `docs/architecture.md` in `docs/architecture.md`
- [ ] T081 [P] Amend F01 ledger plan/data model for the three system accounts and the same-type system-account reclassification exception for `SYS-ASSETS-PENDING` (OQ2) in `specs/001-ledger-core/data-model.md` notes or its follow-up amendment list
- [ ] T082 [P] Record the F05 amendment: a loan disbursed to a seller posts Dr `SYS-ASSETS-PENDING` / Cr loan, and F05 exposes the loan id for `AssetFunding` (OQ2) when `specs/007-loan-management/plan.md` is written
- [ ] T083 [P] Record hand-overs: F04 merchant identity and category names (OQ4, OQ13), F10 pulls `/asset-reminders` (OQ5), F19 EMI plan id, in the plans of `specs/005-categorisation-budgets/`, `specs/008-bills-obligations/` and `specs/006-credit-cards/` when they are written
- [ ] T084 [P] Record the F18 amendment (distinct read-mostly assistant principal; registration state code shareable in the research brief, OQ7) and the F03 `AssetDocumentReader` port (OQ8) in the plans of `specs/021-ai-financial-assistant/` and `specs/004-statement-ingestion/` when they are written

---

## Dependencies & Execution Order

- Phase 1 → Phase 2 (blocks everything) → stories → Phase 10.
- US1 is the MVP and has no story dependency. US2 depends on US1 (prefill registers an asset). US3
  depends on US1. US4 depends on US3. US5 depends on US1. US6 depends on US1 (and shares reminders
  with US3). US7 depends on US1 and uses US5 for carried value.
- US2, US3 and US5 can run in parallel after US1; US4 follows US3; US6 and US7 follow US1 and US5.
- Within a story: tests first (must fail), then pure domain rules, then models, services, endpoints,
  then UI.

## Parallel Examples

- Phase 2: T006, T007, T009, T011–T015 together after T005 and T008.
- US1 tests T018–T022 together; T023, T025–T027 together; T031 and T032 together.
- After US1: US2 (T034–T041), US3 (T042–T048) and US5 (T055–T062) in parallel by different people.

## Implementation Strategy

**MVP**: Phases 1–2 plus US1 (T001–T033). That gives a register that records assets from purchases,
removes them from spending and keeps invoices. Then add US2 and US3 (both P1) for suggestions and
warranties, validate with quickstart scenarios 1–9, then P2 stories (US5, US4, US6), then US7.

## Notes

- OQ2–OQ13 in plan.md are resolved (owner accepted the plan defaults, 2 Dec 2026). Only OQ1 (gain
  basis on disposal) is open: re-check T060, T068 and T072 when the owner answers.
- Do not commit real financial data; fixtures stay in `tests/fixtures/anonymised/f15/`.
