---

description: "Task list for F22 Property Management (Full)"
---

# Tasks: Property Management (Full)

**Input**: Design documents from `specs/019-property-management/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[contracts/portal.openapi.yaml](contracts/portal.openapi.yaml), [quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory. Domain rules (schedule, escalation,
matching, ageing, late fee, utility billing, settlement, P&L, access) are written test-first and the
coverage gate is 100% line and branch. In every phase, write the test tasks first and confirm they fail
before you implement.

**Organization**: Tasks are grouped by user story (US1–US10 from spec.md) so each story can be built,
tested and demonstrated on its own once the foundation is in place. The guest portal and the access
grants serve US1 (co-owner), US10 (tenant) and US10.8 (manager); their shared infrastructure is Phase 3
and the story tasks that use it are labelled with their own story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US10).
- Field constraints are cited as `data-model.md Entity.field`; the data model is the source of truth.
  UI work follows [DESIGN_RULES.md](../../DESIGN_RULES.md) (tokens only, reuse components, voice rules,
  pre-ship checklist).

## Path Conventions

The F01 web-application layout from plan.md:

- Backend modules: `backend/pfm/<module>/{domain,application,infrastructure,api}/`
- Backend tests: `backend/tests/{unit,property,integration,contract,isolation,acceptance}/properties/`
- Frontend: `frontend/src/` and `frontend/tests/`
- Fixtures: `tests/fixtures/anonymised/f22/`

## Before you start: prerequisites in other features

F22 builds on behaviour that other features must expose first. `/speckit-tasks` for those features should
order them before the F22 phase that needs them.

| Prerequisite | What F22 needs | First F22 phase that needs it |
|---|---|---|
| F01 US2, US3, US6, US8, US9 (`001-ledger-core`) | Reclassification, EntryLink with a `property` target, entry tags, receivable accounts, recurring items, attachments, periods | Phase 2 |
| F02 (`002-account-management`) | Cash wallets, `pfm.common.allocation`, `EntriesPosted` event | Phase 2 |
| F09 vault (`003-document-vault`) | Documents, sensitive documents, link-target registry, reader framework | Phase 2 |
| F15 (`017-asset-register-warranty`) | Property asset, holders and shares, valuations, disposal event | Phase 4 (US1) |
| F10 (`008-bills-obligations`) | Obligation create, link, status; reminders; **new** external-recipient notification port (research R13) | Phase 5 (US2), Phase 13 (US10) |
| F05 (`007-loan-management`) | Loan interest read per property | Phase 11 (US8) |
| F16 (`018-insurance-manager`) | Property cover as obligations (link only) | Phase 9 (US5) |

**Ownership of cross-feature edits**: T012–T014 (ledger templates, categories, entry tag) and T154 (F10
external-recipient notification port) change modules owned by F01 and F10. They are written here for
completeness; when F01 or F10 implement the same capability, do not duplicate it: reuse theirs and keep
only the F22 template and category content. Coordinate through the owning feature's plan before editing.

**Open questions**: the owner accepted every plan default on 2 Dec 2026 (OQ-1 to OQ-15; OQ-14 as an interim
rule that can be revisited), so no task is blocked on a clarification. The defaults are recorded in
`plan.md` and implemented in T041, T080, T105, T139 and T153.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: module skeleton, boundary contracts, fixtures, CI wiring.

- [x] T001 Create the `backend/pfm/properties/{domain,application,infrastructure,api}/` skeleton with package files and register the app in `backend/pfm/settings/base.py`
- [x] T002 [P] Add import-linter contracts in `backend/importlinter.ini`: `pfm.properties` imports only other modules' `application` layers; `ledger`, `accounts`, `documents` never import `properties`
- [ ] T003 [P] Add the F22 variable names (names only: `PROPERTY_FIELD_KEY`, `PROPERTY_BLIND_KEY`, `GUEST_SESSION_SECRET`, `PORTAL_BASE_URL`) to `.env.example`
- [ ] T004 [P] Create synthetic fixtures in `tests/fixtures/anonymised/f22/` (flat co-owned 50/50 with value ₹80,00,000 and loan, building with a shop and two flats, three tenancies, meters, a main electricity bill, invoices, payment screenshots, a standard 11-month agreement) and a `load_f22_fixtures` management command in `backend/pfm/properties/infrastructure/management/commands/load_f22_fixtures.py`
- [ ] T005 [P] Add the `docker-compose` Mailpit service for notification checks in `docker-compose.yml`
- [ ] T006 [P] Copy both contracts into the CI OpenAPI diff list in `.github/workflows/ci.yml` and add a schemathesis job for `specs/019-property-management/contracts/*.yaml`
- [ ] T007 [P] Generate typed API clients for both contracts in `frontend/src/lib/api/` (owner client `properties`, portal client `portal`) via the existing openapi-typescript script

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: encrypted fields, ledger templates and categories, the access policy and the shared domain
helpers. No user story can start until this phase is done.

### Tests first

- [x] T008 [P] Unit and Hypothesis tests for money rounding helpers (`ROUND_HALF_UP` at paise, 4-decimal rates) in `backend/tests/unit/properties/test_money.py`
- [x] T009 [P] Hypothesis tests that `AccessPolicy.decide` defaults to deny and a grant never widens access (area, level, property, tenancy, expiry, role) in `backend/tests/property/properties/test_access_policy.py`
- [ ] T010 [P] Posting-template tests: each of `rent_receipt`, `advance_rent_received`, `advance_rent_release`, `deposit_received`, `deposit_settlement`, `recharge_billed`, `recharge_received`, `late_fee_received`, `staff_advance`, `staff_advance_recovery` balances per currency (research R2) in `backend/tests/unit/ledger/test_property_templates.py`
- [ ] T011 [P] Integration tests for RLS, fail-closed tenant managers and append-only triggers on the F22 tables in `backend/tests/integration/properties/test_rls_and_triggers.py`

### Implementation

- [ ] T012 Add the property category nodes (Rental income, Late fee income, Other property income, Property tax, Society and maintenance, Property utilities, Repairs and maintenance, Property staff, Property insurance, Property management fees, per-expense Recoveries) in `backend/pfm/ledger/infrastructure/reference/category_template_v3.json`
- [ ] T013 Add the ten posting templates in `backend/pfm/ledger/domain/templates.py` and system accounts `Rent received in advance` and `Security deposits held` in `backend/pfm/ledger/domain/system_accounts.py`
- [ ] T014 Add the `property` entry-tag dimension (with optional `unit_id`) and `property` link target to the ledger public interface in `backend/pfm/ledger/application/tags_port.py`
- [x] T015 [P] Implement the shared encrypted-identifier helper (ciphertext, last4, blind index with per-tenant key) in `backend/pfm/properties/infrastructure/crypto.py`
- [ ] T016 [P] Add reference files `backend/pfm/properties/infrastructure/reference/property_types_v1.json` and `meter_utilities_v1.json` (data-model.md "Shared reference data")
- [x] T017 Implement the pure `AccessPolicy` domain service with the closed area enum and read or write levels in `backend/pfm/properties/domain/access.py` (data-model.md PropertyGrant.areas, PropertyGrant.status, PropertyGrant.expires_on)
- [ ] T018 [P] Implement the port adapters for F15, F10, F05, F16, F09 and F02 in `backend/pfm/properties/application/ports.py` (calls other modules' `application` layers only)
- [ ] T019 Create migration `0001_foundation` with `PropertyGrant` and the shared columns, RLS policy and append-only trigger helpers in `backend/pfm/properties/infrastructure/migrations/0001_foundation.py` (data-model.md PropertyGrant)
- [ ] T020 [P] Implement the audit adapter (record names for every audited event in data-model.md "Audit") in `backend/pfm/properties/application/audit.py`
- [ ] T021 [P] Implement the cursor-paged repository base and tenant-scoped manager in `backend/pfm/properties/infrastructure/repositories/base.py`

**Checkpoint**: foundation ready; user-story phases can start.

---

## Phase 3: Guest principals and grant management (shared by US1, US10)

**Purpose**: external people (co-owners, managers, tenants) can be invited, enrol, sign in and are
confined by grants (research R10, R11). Needed by the co-owner part of US1 and by US10.

- [ ] T022 [P] [US1] Tests: guest enrolment, passkey or TOTP step, session separation, expiry and revocation on the next request in `backend/tests/integration/properties/test_guest_auth.py`
- [ ] T023 [P] [US1] Isolation tests: a guest session is rejected by every non-portal endpoint, a member session is rejected by every portal endpoint in `backend/tests/isolation/properties/test_guest_boundaries.py`
- [ ] T024 [US1] Add `GuestPrincipal` model and migration in `backend/pfm/identity/infrastructure/models/guest.py` (data-model.md GuestPrincipal.status, GuestPrincipal.email_blind)
- [ ] T025 [US1] Implement guest application services (invite, enrol, login, disable) in `backend/pfm/identity/application/guests.py` and routes in `backend/pfm/identity/api/guest_auth.py` (portal `/enrol`, `/me`)
- [ ] T026 [US1] Implement `GuestAuthentication` and `PortalPermission` (checks an active, unexpired grant at object level) in `backend/pfm/properties/api/portal/permissions.py` Every guest view and change writes an audit record (never sampled).
- [ ] T027 [US1] Implement grant services (create with invitation, revoke, expire job, manager-within-own-grant rule) in `backend/pfm/properties/application/grants.py`
- [ ] T028 [US1] Implement owner grant endpoints (`/properties/{id}/grants`, `/grants/{id}/revoke`) in `backend/pfm/properties/api/grants.py`
- [ ] T029 [US1] Add the Celery job that marks expired grants and kills their sessions in `backend/pfm/properties/infrastructure/tasks/grants.py`
- [ ] T030 [P] [US1] Build the `GrantEditor` component (area by read or read-write, expiry, status) with all states in `frontend/src/components/properties/GrantEditor.tsx`
- [ ] T031 [P] [US1] Guest sign-in and enrolment pages in `frontend/src/app/portal/enrol/page.tsx` and `frontend/src/app/portal/signin/page.tsx`

**Checkpoint**: an invited guest can sign in and see an empty portal; nothing else is reachable.

---

## Phase 4: User Story 1 - Set up properties, units and ownership (Priority: P1) 🎯 MVP

**Goal**: manage an F15 property, add units, record income and expense responsibility shares, mark
self-occupied, and share chosen areas with an outside co-owner.

**Independent Test**: enable management on an F15 property and add a building with three units; one
record each, shares as recorded, occupancy vacant; invite the sibling with read-only P&L and read-write
costs; they see only that and their added cost is Inferred.

### Tests first

- [ ] T032 [P] [US1] Unit and Hypothesis tests for share sets (sum to 100, effective dating, per-person figures sum to the whole) in `backend/tests/property/properties/test_shares.py`
- [ ] T033 [P] [US1] Integration test: enabling management twice returns `property_already_managed`; no duplicate of the F15 asset in `backend/tests/integration/properties/test_managed_property.py`
- [ ] T034 [P] [US1] Contract tests for `/properties`, `/properties/{id}`, `/properties/{id}/shares`, `/properties/{id}/units` in `backend/tests/contract/test_properties_contract.py`
- [ ] T035 [P] [US1] Co-owner access tests (areas, levels, expiry, revoke, Inferred pending entry posts nothing) in `backend/tests/isolation/properties/test_coowner_access.py`
- [ ] T181 [P] [US1] Isolation tests for member visibility (a member sees only properties they hold or bear; the owner sees all) in `backend/tests/isolation/properties/test_member_visibility.py`

### Implementation

- [x] T036 [US1] Models and migration `0002_properties_units` for `ManagedProperty`, `PropertyShareSet`, `Unit`, `PendingEntry` in `backend/pfm/properties/infrastructure/migrations/0002_properties_units.py` (data-model.md ManagedProperty.asset_id, ManagedProperty.use, PropertyShareSet.kind, PropertyShareSet.shares, Unit.status, Unit.asking_rent)
- [ ] T037 [US1] Implement share-set domain logic using `pfm.common.allocation` in `backend/pfm/properties/domain/shares.py`
- [ ] T038 [US1] Implement property application services (enable, update, change use, person in charge, tenant contact, occupancy computed from tenancies) in `backend/pfm/properties/application/properties.py`
- [ ] T039 [US1] Implement unit services in `backend/pfm/properties/application/units.py` Include `PATCH /units/{id}`.
- [ ] T040 [US1] Implement owner endpoints for properties, shares, units in `backend/pfm/properties/api/properties.py`
- [ ] T041 [US1] Implement pending co-owner entries (create as Inferred, owner confirm or reject, post through templates only on confirm) in `backend/pfm/properties/application/pending_entries.py` and `backend/pfm/properties/api/pending.py` Per the accepted interim default (OQ-14), pending entries are labelled Inferred, shown on the Access tab and in the co-owner's own view, and are not in the P&L; keep this rule behind one function so the final rule can change without a data migration.
- [ ] T180 [US1] Apply the F01 per-member visibility (FR-021, F01 FR-040a–c): the owner sees all properties; other household members see only properties they hold or are responsible for, in every owner endpoint query, in `backend/pfm/properties/application/visibility.py`
- [ ] T042 [US1] Implement co-owner portal endpoints `/shared/{propertyId}/costs` (read and write), `/tickets`, `/documents` in `backend/pfm/properties/api/portal/shared.py`
- [ ] T043 [P] [US1] Property list and property page shell (tabs, occupancy, arrears total) in `frontend/src/app/properties/page.tsx` and `frontend/src/app/properties/[id]/page.tsx`
- [ ] T044 [P] [US1] Share editor for income and expense sets reusing `ShareEditor` in `frontend/src/app/properties/[id]/shares/page.tsx`
- [ ] T045 [P] [US1] Units tab and "add building" flow in `frontend/src/app/properties/[id]/units/page.tsx`
- [ ] T046 [P] [US1] Access tab with `GrantEditor` and pending entries queue in `frontend/src/app/properties/[id]/access/page.tsx`
- [ ] T047 [P] [US1] Co-owner shared view in `frontend/src/app/portal/shared/[propertyId]/page.tsx`
- [ ] T048 [P] [US1] Playwright and axe tests for US1 screens in light and dark in `frontend/tests/e2e/properties-setup.spec.ts`

**Checkpoint**: US1 property, unit and share management works alone; its co-owner tasks also need Phase 3.

---

## Phase 5: User Story 2 - Record a tenancy and its rent schedule (Priority: P1)

**Goal**: record a tenancy with terms and escalation, deposit, agreement and collection details, and
generate the rent schedule and reminders.

**Independent Test**: 01-Dec-2026, ₹25,000.00 on the 5th, 5% every 12 months, ₹75,000.00 deposit;
monthly expected rent labelled expected, ₹26,250.00 from month 13, deposit held as liability, reminder
45 days before the end, masked identifiers.

### Tests first

- [x] T049 [P] [US2] Unit and Hypothesis tests for `build_schedule` and escalation (25,000 → 26,250.00; monotone; anchor dates; term versions) in `backend/tests/property/properties/test_schedule.py`
- [ ] T050 [P] [US2] Integration tests for the overlapping-tenancy exclusion constraint (refused unless `shared`) in `backend/tests/integration/properties/test_tenancy_overlap.py`
- [ ] T051 [P] [US2] Tests that tenant identifiers are stored encrypted, shown masked, and absent from logs and audit in `backend/tests/integration/properties/test_tenant_identifiers.py` Extend the same test to staff and vendor contacts and ID numbers (FR-005).
- [ ] T052 [P] [US2] Contract tests for `/properties/{id}/tenancies`, `/tenancies/{id}`, `/tenancies/{id}/rent`, `/tenancies/suggestions` in `backend/tests/contract/test_tenancies_contract.py`
- [ ] T053 [P] [US2] Reader tests: the built-in 11-month agreement reader returns suggestions only and nothing is saved until confirmed in `backend/tests/unit/properties/test_agreement_reader.py`

### Implementation

- [ ] T054 [US2] Models and migration `0003_tenancies` for `TenantParty`, `TenantVpa`, `Tenancy`, `TenancyTerm`, `RentDue`, `RentAdjustment` with `btree_gist` exclusion constraint in `backend/pfm/properties/infrastructure/migrations/0003_tenancies.py` (data-model.md Tenancy.status, Tenancy.shared, TenancyTerm.due_day, TenancyTerm.escalation_kind, TenancyTerm.escalation_interval_months, RentDue.period, RentDue.basis) Also cite data-model.md TenantParty.phone_ciphertext, data-model.md TenantParty.pan_ciphertext, data-model.md TenantParty.upi_vpa_blind, data-model.md Tenancy.collection_account_id, data-model.md TenancyTerm.base_rent, and data-model.md Tenancy "Constraints" (generated `occupancy_range` and the exclusion constraint).
- [x] T055 [US2] Implement `build_schedule` and escalation in `backend/pfm/properties/domain/schedule.py`
- [ ] T056 [US2] Implement tenancy services (create with deposit account, change terms as a new version, notice) in `backend/pfm/properties/application/tenancies.py`
- [ ] T057 [US2] Nightly schedule extension job (12 months ahead) in `backend/pfm/properties/infrastructure/tasks/schedule.py`
- [ ] T058 [US2] Agreement-end reminder (45 days, adjustable) and rent due obligations through the F10 port in `backend/pfm/properties/application/reminders.py`
- [ ] T059 [US2] Implement the agreement reader: built-in 11-month reader, connector and own-key paths per F03 reader rules in `backend/pfm/properties/infrastructure/readers/rent_agreement.py` and suggestions endpoint in `backend/pfm/properties/api/tenancies.py`
- [ ] T060 [US2] Implement tenancy and rent-schedule endpoints in `backend/pfm/properties/api/tenancies.py` Include `POST /tenancies/{id}/notice` and `PATCH /tenancies/{id}/details`.
- [ ] T061 [US2] Link agreement and ID-copy documents through F09 (ID copies sensitive) in `backend/pfm/properties/application/tenancy_documents.py`
- [ ] T062 [US2] Publish the initial rent schedule and expected rent to the forecast port in `backend/pfm/properties/application/outputs.py`
- [ ] T063 [P] [US2] Tenancy form with agreement suggestions to confirm in `frontend/src/app/properties/[id]/tenancies/new/page.tsx`
- [ ] T064 [P] [US2] Tenancy page (terms, schedule labelled expected, next escalation, masked identifiers) in `frontend/src/app/properties/[id]/tenancies/[tenancyId]/page.tsx`
- [ ] T065 [P] [US2] Playwright and axe tests for US2 screens in `frontend/tests/e2e/tenancy.spec.ts`

**Checkpoint**: US1 and US2 work together.

---

## Phase 6: User Story 3 - Collect rent and see arrears (Priority: P1)

**Goal**: match credits (bank, UPI, cash) to rent oldest first, show status, arrears by age and reminders,
and handle advance rent, waivers and late fees.

**Independent Test**: three months: full UPI payment, ₹15,000.00 partial, none; statuses, arrears of
₹10,000.00 and the unpaid month, an F10 reminder, ageing buckets; rent never received without a match.

### Tests first

- [x] T066 [P] [US3] Hypothesis tests for `allocate_payment` (oldest first, never exceeds the payment, surplus becomes advance) in `backend/tests/property/properties/test_allocation.py`
- [x] T067 [P] [US3] Hypothesis tests that ageing buckets partition the overdue amount in `backend/tests/property/properties/test_ageing.py`
- [x] T068 [P] [US3] Unit tests for late-fee computation (fixed, per day, percent, cap, grace, effective date, no rule means none) in `backend/tests/unit/properties/test_late_fee.py`
- [ ] T069 [P] [US3] Integration tests for matching: auto-match only for a sole candidate; reversal restores state; match is atomic in `backend/tests/integration/properties/test_matching.py` Include: one credit that could belong to several tenancies is never auto-matched, only manually (OQ-7).
- [ ] T070 [P] [US3] Contract tests for `/arrears`, `/rent-matches*`, `/rent-dues/{id}/adjustments`, `/tenancies/{id}/late-fee-rule` in `backend/tests/contract/test_rent_contract.py`
- [ ] T071 [P] [US3] Acceptance test SC-001 on seeded cases in `backend/tests/acceptance/properties/test_sc001_rent_status.py`

### Implementation

- [ ] T072 [US3] Models and migration `0004_rent_matching` for `PaymentAllocation`, `LateFeeRule`, `TenancyPaymentMethod` in `backend/pfm/properties/infrastructure/migrations/0004_rent_matching.py` (data-model.md PaymentAllocation.item_type, PaymentAllocation.status, LateFeeRule.basis, LateFeeRule.applies_from, TenancyPaymentMethod.kind) Also cite data-model.md PaymentAllocation.amount (allocations of one credit sum to at most its amount), data-model.md LateFeeRule.value, data-model.md LateFeeRule.cap, data-model.md TenancyPaymentMethod.details_ciphertext.
- [x] T073 [US3] Implement `allocate_payment` and rent status computation in `backend/pfm/properties/domain/allocation.py`
- [x] T074 [P] [US3] Implement arrears ageing in `backend/pfm/properties/domain/ageing.py`
- [x] T075 [P] [US3] Implement `compute_late_fee` in `backend/pfm/properties/domain/late_fee.py`
- [ ] T076 [US3] Implement the `EntriesPosted` subscriber that proposes matches (VPA blind index, payer, amount, date) in `backend/pfm/properties/application/match_proposals.py`
- [ ] T077 [US3] Implement the atomic match service (reclassify with templates, write allocations, advance rent, audit, reversal) in `backend/pfm/properties/application/matching.py`
- [ ] T078 [US3] Implement cash receipts against an F02 wallet in `backend/pfm/properties/application/cash_receipts.py`
- [ ] T079 [US3] Implement rent adjustments (waive or reduce with reason) in `backend/pfm/properties/application/rent_adjustments.py`
- [ ] T080 [US3] Implement late-fee rule versions and the nightly job adding fee lines to the next bill (idempotent) in `backend/pfm/properties/application/late_fees.py` and `backend/pfm/properties/infrastructure/tasks/late_fees.py`
- [ ] T186 [US3] Implement the nightly release of advance rent to income (`advance_rent_release`) in `backend/pfm/properties/infrastructure/tasks/advance_rent.py`, with a test that the liability reaches zero exactly as months arrive in `backend/tests/integration/properties/test_advance_rent_release.py` (data-model.md PaymentAllocation.item_type)
- [ ] T081 [US3] Overdue detection and F10 reminders in `backend/pfm/properties/infrastructure/tasks/overdue.py`
- [ ] T082 [US3] Implement rent-collection endpoints (arrears, proposals, matches, reverse, adjustments, late-fee rule, payment methods) in `backend/pfm/properties/api/rent.py`
- [ ] T083 [P] [US3] Build the `ArrearsAgeing` component (icon plus label buckets) in `frontend/src/components/properties/ArrearsAgeing.tsx`
- [ ] T084 [P] [US3] Arrears page and match-proposals queue in `frontend/src/app/properties/arrears/page.tsx`
- [ ] T085 [P] [US3] Record cash rent and manual match dialogs in `frontend/src/app/properties/[id]/rent/page.tsx`
- [ ] T086 [P] [US3] Late-fee rule and payment-method forms in `frontend/src/app/properties/[id]/tenancies/[tenancyId]/settings/page.tsx`
- [ ] T087 [P] [US3] Playwright and axe tests for US3 screens in `frontend/tests/e2e/rent.spec.ts`

**Checkpoint**: rent can be collected and arrears seen.

---

## Phase 7: User Story 4 - Security deposits and move-out (Priority: P1)

**Goal**: hold deposits as liabilities, settle at move-out atomically, and clear the liability exactly.

**Independent Test**: deposit ₹75,000.00, deductions ₹11,500.00, refund ₹63,500.00; liability ₹0.00,
deductions offset related costs, unit vacant; excess deductions become an amount owed by the tenant.

### Tests first

- [x] T088 [P] [US4] Hypothesis tests that the deposit ledger balance is zero after any valid settlement and the excess becomes a receivable in `backend/tests/property/properties/test_settlement.py`
- [ ] T089 [P] [US4] Integration tests for the atomic settle (failure leaves nothing) and the F10 refund obligation in `backend/tests/integration/properties/test_move_out.py`
- [ ] T090 [P] [US4] Contract tests for `/tenancies/{id}/deposit`, `/move-out`, `/move-out/settle` in `backend/tests/contract/test_deposit_contract.py` Also `/tenancies/{id}/deposit/receipts`.
- [ ] T091 [P] [US4] Acceptance test SC-002 (deposits never income; exact clear) in `backend/tests/acceptance/properties/test_sc002_deposits.py`

### Implementation

- [ ] T092 [US4] Models and migration `0005_deposits` for `DepositEvent`, `MoveOut` in `backend/pfm/properties/infrastructure/migrations/0005_deposits.py` (data-model.md DepositEvent.kind, DepositEvent.amount, MoveOut.status) Also cite data-model.md MoveOut.moved_out_on, data-model.md DepositEvent.link_type.
- [x] T093 [US4] Implement `settle_deposit` domain function in `backend/pfm/properties/domain/settlement.py`
- [ ] T094 [US4] Implement deposit receipt matching (cash wallet or credit, liability not income) in `backend/pfm/properties/application/deposits.py`
- [ ] T182 [US4] Implement `POST /tenancies/{id}/deposit/receipts` (deposit from a posted credit or a cash wallet, posts `deposit_received`, never income) in `backend/pfm/properties/api/deposits.py` (data-model.md DepositEvent.kind, DepositEvent.amount)
- [ ] T183 [US4] Implement the agreed lock-in penalty (`POST /tenancies/{id}/lock-in-penalty`: an `other` bill line owed by the tenant, income when received, or a move-out deduction) with a test in `backend/pfm/properties/application/lock_in_penalty.py` and `backend/tests/integration/properties/test_lock_in_penalty.py` (data-model.md TenantBillLine.kind)
- [ ] T095 [US4] Implement the move-out draft and atomic settle (posts, closes tenancy, vacates unit, creates refund obligation, arrears applied) in `backend/pfm/properties/application/move_out.py`
- [ ] T096 [US4] Block closing a tenancy with an open settlement or deposit balance, and block F15 disposal while a tenancy is active, in `backend/pfm/properties/application/guards.py`
- [ ] T097 [US4] Implement deposit and move-out endpoints in `backend/pfm/properties/api/deposits.py`
- [ ] T098 [P] [US4] Move-out wizard (inspection, photos, deductions, refund) in `frontend/src/app/properties/[id]/tenancies/[tenancyId]/move-out/page.tsx`
- [ ] T099 [P] [US4] Playwright and axe tests in `frontend/tests/e2e/move-out.spec.ts`

**Checkpoint**: all P1 stories complete.

---

## Phase 8: User Story 10 (part 1) - Meters and utility billing (Priority: P2)

**Goal**: record readings and compute tenant utility charges from units used and the rate.

**Independent Test**: readings 4,210 and 4,390 at ₹8.00 gives 180 units and ₹1,440.00 with source shown;
shared meter splits to the exact total; a lower reading is refused without a meter change.

### Tests first

- [x] T100 [P] [US10] Hypothesis tests for `bill_utility` (units × rate to paise, allocation parts sum to the total, estimated then corrected) in `backend/tests/property/properties/test_utility.py`
- [x] T101 [P] [US10] Integration tests for reading refusal, meter change and supersede in `backend/tests/integration/properties/test_meters.py`
- [ ] T102 [P] [US10] Contract tests for meters, readings, changes and `/utility-billing` in `backend/tests/contract/test_meters_contract.py`
- [ ] T103 [P] [US10] Acceptance test SC-009 in `backend/tests/acceptance/properties/test_sc009_utilities.py`

### Implementation

- [x] T104 [US10] Models and migration `0006_meters` for `Meter`, `MeterReading`, `MeterChange`, `UtilityBillingRun` in `backend/pfm/properties/infrastructure/migrations/0006_meters.py` (data-model.md Meter.kind, Meter.allocation, MeterReading.value, MeterReading.supersedes_id)
- [x] T105 [US10] Implement `bill_utility` and rate derivation (OQ-1 default; flat-rate override) in `backend/pfm/properties/domain/utility.py`
- [x] T106 [US10] Implement meter and reading services with the lower-reading rule in `backend/pfm/properties/application/meters.py`
- [x] T107 [US10] Implement the utility billing run (dry run, run, estimated lines) reading the main bill occurrence from F10 in `backend/pfm/properties/application/utility_billing.py`
- [ ] T108 [US10] Implement meter and billing endpoints in `backend/pfm/properties/api/meters.py`
- [ ] T109 [P] [US10] Build `MeterReadingEntry` (reading, photo, units used) in `frontend/src/components/properties/MeterReadingEntry.tsx`
- [ ] T110 [P] [US10] Meters and utility billing page in `frontend/src/app/properties/[id]/meters/page.tsx`

---

## Phase 9: User Story 5 - Property bills and obligations (Priority: P2)

**Goal**: property tax, society, utilities and insurance as F10 obligations with a payer; recharges net
against the owner's expense.

**Independent Test**: tax ₹12,000.00 a year in two halves; society ₹4,500.00 a month; tenant-paid
electricity tracked for dues only; owner items in F10 and the P&L.

### Tests first

- [ ] T111 [P] [US5] Integration tests: tenant-paid items are not owner spending; recharges net the expense; recovered part only in `backend/tests/integration/properties/test_obligations.py`
- [ ] T112 [P] [US5] Contract tests for `/properties/{id}/obligations` in `backend/tests/contract/test_obligations_contract.py`

### Implementation

- [ ] T113 [US5] Model and migration `0007_obligation_links` for `PropertyObligationLink` in `backend/pfm/properties/infrastructure/migrations/0007_obligation_links.py` (data-model.md PropertyObligationLink.kind, PropertyObligationLink.payer, PropertyObligationLink.recharge_to_tenant)
- [ ] T114 [US5] Implement obligation services (create through the F10 port, link existing, tag payments with the property, F16 insurance link) in `backend/pfm/properties/application/obligations.py`
- [ ] T115 [US5] Implement the recharge posting (receivable plus recovery) when an owner-paid charge is recharged in `backend/pfm/properties/application/recharges.py`
- [ ] T116 [US5] Implement obligation endpoints in `backend/pfm/properties/api/obligations.py`
- [ ] T117 [P] [US5] Bills tab per property and an all-properties bills list in `frontend/src/app/properties/[id]/bills/page.tsx`

---

## Phase 10: User Story 6 - Maintenance tickets (Priority: P2)

**Goal**: tickets with photos, vendor, quote, approval, invoice, matched payment and cost bearer.

**Independent Test**: ticket with photos, vendor, ₹2,400 quote and invoice, matched payment; lifecycle,
documents in the vault, cost in the P&L; tenant-borne cost becomes a billed reimbursement.

### Tests first

- [x] T118 [P] [US6] Unit tests for ticket state transitions and the invoice-versus-payment difference in `backend/tests/unit/properties/test_tickets.py`
- [ ] T119 [P] [US6] Integration tests for cost bearer postings in `backend/tests/integration/properties/test_ticket_costs.py`
- [ ] T120 [P] [US6] Contract tests for `/tickets*` in `backend/tests/contract/test_tickets_contract.py`

### Implementation

- [x] T121 [US6] Models and migration `0008_tickets` for `Ticket`, `TicketQuote`, `TicketInvoice` in `backend/pfm/properties/infrastructure/migrations/0008_tickets.py` (data-model.md Ticket.status, Ticket.priority, Ticket.cost_bearer)
- [x] T122 [US6] Implement ticket services and transitions in `backend/pfm/properties/application/tickets.py`
- [ ] T123 [US6] Implement the invoice reader (common vendor invoices, suggestions only) in `backend/pfm/properties/infrastructure/readers/vendor_invoice.py`
- [x] T124 [US6] Implement cost handling (owner repairs expense, or tenant-borne receivable queued for the next bill) in `backend/pfm/properties/application/ticket_costs.py` The tenant-borne path (billed reimbursement) needs Phase 13 (T151); until then it records the amount owed and queues it, and the US6 independent test for that path runs after Phase 13.
- [ ] T125 [US6] Implement ticket endpoints in `backend/pfm/properties/api/tickets.py` Include `GET /tickets/{id}`.
- [ ] T126 [P] [US6] Tickets list and ticket page in `frontend/src/app/properties/[id]/tickets/page.tsx`

---

## Phase 11: User Story 7 - Staff and vendors (Priority: P2)

**Goal**: staff pay, advances and cost shares; vendor directory.

**Independent Test**: caretaker ₹12,000 monthly on the 1st; advance ₹5,000 over two months; F10 obligation,
advance owed by staff, cost split by shares; vendor shows services, tickets and payments.

### Tests first

- [x] T127 [P] [US7] Hypothesis tests that staff shares sum to 100 and cost splits sum to the payment in `backend/tests/property/properties/test_staff_shares.py`
- [ ] T128 [P] [US7] Integration tests for advances and recoveries postings in `backend/tests/integration/properties/test_staff_advances.py`
- [ ] T129 [P] [US7] Contract tests for `/staff*`, `/vendors*` in `backend/tests/contract/test_staff_vendors_contract.py`

### Implementation

- [x] T130 [US7] Models and migration `0009_staff_vendors` for `StaffMember`, `StaffAssignment`, `StaffAdvance`, `StaffAdvanceRecovery`, `Vendor` in `backend/pfm/properties/infrastructure/migrations/0009_staff_vendors.py` (data-model.md StaffMember.pay_frequency, StaffAssignment.share_percent, Vendor.services) Also cite data-model.md StaffMember.pay_day, data-model.md StaffMember.status, data-model.md StaffAdvance.amount.
- [x] T131 [US7] Implement staff services (pay obligation via F10, payments tagged with property by share, cash payments) in `backend/pfm/properties/application/staff.py`
- [x] T132 [US7] Implement advances and recovery in `backend/pfm/properties/application/staff_advances.py`
- [x] T133 [US7] Implement vendor services in `backend/pfm/properties/application/vendors.py`
- [ ] T134 [US7] Implement staff and vendor endpoints (no messaging endpoints exist) in `backend/pfm/properties/api/staff.py` and `backend/pfm/properties/api/vendors.py` Include `PATCH /staff/{id}`, `POST /staff/{id}/payments` and `GET /vendors/{id}/payments`. Staff and vendor contacts and ID numbers use the encrypted-field helper (T015) and are returned masked; ID copies are linked as sensitive F09 documents (FR-005).
- [ ] T187 [US7] Implement the staff pay-record reader (suggestions only, owner confirms, FR-003a) in `backend/pfm/properties/infrastructure/readers/staff_pay_record.py` with a test in `backend/tests/unit/properties/test_staff_pay_reader.py`
- [ ] T135 [P] [US7] Staff and vendor screens in `frontend/src/app/staff/page.tsx` and `frontend/src/app/vendors/page.tsx`

---

## Phase 12: User Story 8 - P&L, NOI and yield per property (Priority: P2)

**Goal**: per-property P&L, NOI, yields and vacancy loss, total or by share, with drill-down.

**Independent Test**: rent ₹3,00,000, expenses ₹88,000, value ₹80,00,000, interest ₹1,80,000 gives NOI
₹2,12,000, gross 3.75%, net 2.65%, ₹32,000 after interest.

### Tests first

- [x] T136 [P] [US8] Unit and Hypothesis tests for `compute_pnl` (spec numbers, per-share sums, unknown value, vacancy loss unknown without rent) in `backend/tests/property/properties/test_pnl.py`
- [ ] T137 [P] [US8] Contract tests for `/properties/{id}/pnl` and `/pnl/lines` in `backend/tests/contract/test_pnl_contract.py`
- [ ] T138 [P] [US8] Acceptance test SC-003 in `backend/tests/acceptance/properties/test_sc003_pnl.py`

### Implementation

- [x] T139 [US8] Implement `compute_pnl`, yields and vacancy loss in `backend/pfm/properties/domain/pnl.py`
- [x] T140 [US8] Implement the P&L service (ledger lines by property tag, loan interest from F05, valuation from F15, per-share allocation) in `backend/pfm/properties/application/pnl.py`
- [ ] T141 [US8] Implement P&L and drill-down endpoints in `backend/pfm/properties/api/reports.py`
- [ ] T142 [US8] Add the co-owner portal P&L (own share only) in `backend/pfm/properties/api/portal/shared.py`
- [ ] T143 [P] [US8] P&L tab with period, view and drill-down in `frontend/src/app/properties/[id]/pnl/page.tsx`

---

## Phase 13: User Story 10 (part 2) - Tenant page, bills and payment proofs (Priority: P2)

**Goal**: issue tenant bills, notify tenants, show payment methods, accept proofs, match, and issue
receipts; tenants see only their own tenancy.

**Independent Test**: record readings, generate the ₹27,040.00 bill, upload a screenshot, post the
credit; lines, match, receipt; the tenant sees nothing outside their tenancy; the screenshot alone never
marks paid.

### Tests first

- [x] T144 [P] [US10] Hypothesis tests that bill totals equal the sum of lines and lines are immutable after issue in `backend/tests/property/properties/test_bills.py`
- [ ] T145 [P] [US10] Isolation tests for every portal endpoint (own tenancy only, other ids refused) in `backend/tests/isolation/properties/test_tenant_isolation.py`
- [ ] T146 [P] [US10] Integration tests for proofs (duplicate hash and reference, 7-day flag, confirm as Inferred, never paid alone) in `backend/tests/integration/properties/test_proofs.py`
- [ ] T147 [P] [US10] Integration tests for notifications (minimal content, own data only, logged) in `backend/tests/integration/properties/test_tenant_notifications.py`
- [ ] T148 [P] [US10] Contract tests for the owner bill and proof endpoints and all of `portal.openapi.yaml` in `backend/tests/contract/test_portal_contract.py`
- [ ] T149 [P] [US10] Acceptance test SC-010 in `backend/tests/acceptance/properties/test_sc010_tenant_access.py`

### Implementation

- [x] T150 [US10] Models and migration `0010_bills_proofs` for `TenantBill`, `TenantBillLine`, `PaymentProof` in `backend/pfm/properties/infrastructure/migrations/0010_bills_proofs.py` (data-model.md TenantBill.status, TenantBill.number, TenantBillLine.kind, TenantBillLine.computation, PaymentProof.status, PaymentProof.document_id) Also cite data-model.md TenantBill.total (equals the sum of lines, checked at issue), data-model.md TenantBillLine.amount, data-model.md TenantBillLine.source_type.
- [x] T151 [US10] Implement bill drafting from rent, utility runs, reimbursements and late fees, and issue (posts recharge receivables, immutable lines, gap-free number) in `backend/pfm/properties/application/bills.py`
- [x] T152 [US10] Implement bill void and late-fee line waiver in `backend/pfm/properties/application/bill_admin.py`
- [ ] T153 [US10] Implement proof upload, duplicate detection, matching hints, confirm-as-Inferred and the 7-day flag job in `backend/pfm/properties/application/proofs.py` and `backend/pfm/properties/infrastructure/tasks/proofs.py`
- [ ] T154 [US10] Add the external-recipient notification port to F10 and its adapter in `backend/pfm/obligations/application/notify_external.py` and `backend/pfm/properties/application/tenant_notifications.py`
- [ ] T155 [US10] Implement the detailed receipt PDF and storage in the vault in `backend/pfm/properties/infrastructure/pdf/bill_receipt.py` and `backend/pfm/properties/application/receipts.py`
- [ ] T156 [US10] Implement tenant portal endpoints (`/tenancy`, `/dues`, `/bills`, `/bills/{id}`, `/payment-methods`, `/proofs`, `/receipts`, `/documents`, `/deposit`) in `backend/pfm/properties/api/portal/tenant.py`
- [ ] T157 [US10] Implement owner bill and proof endpoints in `backend/pfm/properties/api/bills.py` and `backend/pfm/properties/api/proofs.py`
- [ ] T158 [US10] Implement the read-only state after move-out and its closing after settlement in `backend/pfm/properties/application/tenant_access_lifecycle.py`
- [ ] T159 [US10] Manager grant flow: scoped actions with audited identity in `backend/pfm/properties/application/manager_actions.py` A manager who is a household member keeps their member login and the same grant checks; an outside manager is a guest principal (OQ-6).
- [ ] T184 [US10] Implement tenant channel preferences (in-app always on; email verified at enrolment; WhatsApp and SMS off until enabled and verified, per alert type; a failed channel never blocks others) with tests in `backend/pfm/properties/application/channel_preferences.py`, `backend/pfm/properties/api/portal/preferences.py` and `backend/tests/integration/properties/test_channel_preferences.py` (data-model.md TenantChannelPreference.channel, TenantChannelPreference.alert_type, TenantChannelPreference.verified_at; Principle X)
- [ ] T185 [US10] Implement the per-tenancy notification schedule and `include_amounts` (versioned, audited, owner endpoints `/tenancies/{id}/notification-settings`) in `backend/pfm/properties/application/notification_settings.py` and `backend/pfm/properties/api/tenancies.py` (data-model.md TenancyNotificationSetting.schedule, TenancyNotificationSetting.include_amounts)
- [ ] T160 [P] [US10] Build `PaymentMethodCard` (bank, UPI ID, QR image with copy, bill number) in `frontend/src/components/properties/PaymentMethodCard.tsx`
- [ ] T161 [P] [US10] Tenant portal pages (dues, bills, bill detail, receipts, deposit, agreement) in `frontend/src/app/portal/**`
- [ ] T162 [P] [US10] Tenant proof upload with duplicate and status messages in `frontend/src/app/portal/bills/[billId]/proof/page.tsx`
- [ ] T163 [P] [US10] Owner bills and proofs screens in `frontend/src/app/properties/[id]/tenant-bills/page.tsx`
- [ ] T164 [P] [US10] Playwright and axe tests for owner and portal screens in `frontend/tests/e2e/portal.spec.ts`

---

## Phase 14: User Story 9 - Rent receipts and data for tax and forecast (Priority: P3)

**Goal**: rent receipts as PDFs; rental income per legal owner to the tax planner; expected rent to the
forecast.

**Independent Test**: annual receipt for FY 2026-27 equals matched rent; F14 gets rent and property tax
per legal share; F11 gets the schedule with escalations and end dates.

### Tests first

- [ ] T165 [P] [US9] Integration tests for receipt amounts equal matched rent and PAN only on choice in `backend/tests/integration/properties/test_rent_receipts.py`
- [ ] T166 [P] [US9] Contract tests for `/tenancies/{id}/rent-receipts` and `/properties/{id}/rental-income` in `backend/tests/contract/test_outputs_contract.py`

### Implementation

- [ ] T167 [US9] Implement rent receipt PDF generation with a gap-free numbering sequence in `backend/pfm/properties/infrastructure/pdf/rent_receipt.py` and `backend/pfm/properties/application/rent_receipts.py`
- [ ] T168 [US9] Extend `outputs.py` (started in T062) with rental income and property tax per legal owner and expected rent outputs in `backend/pfm/properties/application/outputs.py`
- [ ] T169 [US9] Implement the output endpoints in `backend/pfm/properties/api/reports.py` Also `GET /tenancies/{id}/rent-receipts` (list generated receipts).
- [ ] T170 [P] [US9] Receipt dialog on the tenancy page in `frontend/src/app/properties/[id]/tenancies/[tenancyId]/receipts/page.tsx`

---

## Phase 15: Polish & Cross-Cutting Concerns

- [ ] T171 [P] Isolation tests across households for every owner and portal endpoint (SC-007) in `backend/tests/isolation/properties/test_cross_household.py`
- [ ] T172 [P] Contract scan: no endpoint initiates or collects a payment, no staff or vendor messaging, no credential, OTP, PIN or CVV fields, no full identifier fields in any response schema in `backend/tests/contract/test_safety_scan.py`
- [ ] T173 [P] Performance tests: arrears for 30 units under 1 s, P&L for 10 properties under 1 s in `backend/tests/performance/properties/test_perf.py`
- [ ] T174 [P] Log allow-list and audit masking checks for identifiers in `backend/tests/integration/properties/test_log_masking.py`
- [ ] T188 [P] Acceptance test SC-005: agreement-end, property obligation and staff pay reminders are created at the configured lead times in `backend/tests/acceptance/properties/test_sc005_reminders.py`
- [ ] T189 [P] Audit test: every action listed in data-model.md "Audit" writes an audit record with the actor identity, and every guest view writes one (never sampled) in `backend/tests/integration/properties/test_audit_coverage.py`
- [ ] T175 Verify 100% line and branch coverage for `pfm.properties` and fix gaps
- [ ] T176 [P] Run the DESIGN_RULES.md pre-ship checklist and the token lint on all F22 screens; record results in `specs/019-property-management/checklists/ui.md`
- [ ] T177 Run the quickstart scenarios 1–26 and record actual times against the estimates in `specs/019-property-management/quickstart.md`
- [ ] T178 [P] Update `docs/architecture.md` with the `properties` module and the guest portal
- [ ] T179 Record the accepted open-question decisions (owner decision 2 Dec 2026: all plan defaults accepted; OQ-14 is an interim rule that can be revisited) in `specs/019-property-management/plan.md` and keep the defaults visible in the code comments and tests that implement them (T041, T080, T105, T139, T153)

---

## Dependencies & Execution Order

- Setup (Phase 1) → Foundational (Phase 2) → Guest principals and grants (Phase 3) → user stories.
- **US1 (Phase 4)** needs Phases 2 and 3 for its co-owner tasks; its property and unit tasks need only Phase 2.
- **US2 (Phase 5)** needs US1. **US3 (Phase 6)** needs US2. **US4 (Phase 7)** needs US2 and the matching service of US3.
- **US10 meters (Phase 8)** needs US1. **US5 (Phase 9)** needs US1 and F10. **US6 (Phase 10)** needs US1 and, for tenant-borne cost, the bills in Phase 13. **US7 (Phase 11)** needs US1.
- **US8 (Phase 12)** needs US3 (rent income), US5, US6 and US7 for full figures, but can ship with rent only.
- **US10 bills and portal (Phase 13)** needs US3, US5, Phase 8 and Phase 3.
- **US9 (Phase 14)** needs US3. Polish needs everything it checks.

## Parallel Opportunities

- Within Phase 2: T008–T011 together, then T015, T016, T018, T020, T021 in parallel.
- After US1: US5, US7 and meters (Phase 8) are independent of one another and can run in parallel.
- All frontend tasks marked [P] in a story run in parallel once that story's endpoints exist.
- Test tasks marked [P] in a phase run in parallel.

## Implementation Strategy

- **MVP = Phases 1–2, US1 (property, units, shares, without the co-owner portal) + US2 + US3**: the owner
  can set up a property, record tenancies and see rent and arrears. Add US4 for deposits and move-out
  to finish the P1 set; the guest-principal Phase 3 and US1's co-owner tasks follow before any outside
  person is invited.
- **Increment 2**: Phases 8, 9, 10, 11 and 12 (utilities, obligations, tickets, staff, P&L).
- **Increment 3**: Phase 3 and Phase 13 (guests, tenant portal, bills, proofs), then US9 and Polish.
- Stop at each checkpoint, run the story's independent test and the quickstart scenarios for it.
- Every long run uses an explicit timeout set from an estimate, per the constitution.
