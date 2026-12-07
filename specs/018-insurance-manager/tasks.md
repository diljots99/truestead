---

description: "Task list for F16 Insurance Manager"
---

# Tasks: Insurance Manager

**Input**: Design documents from `specs/018-insurance-manager/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[contracts/module-ports.md](contracts/module-ports.md), [quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory, and the coverage gate is 100% line
and branch. In every phase, write the test tasks first and confirm they fail before you implement.

**Organization**: Tasks are grouped by user story (US1–US7 from spec.md). Two cross-cutting
capabilities that belong to no single story have their own phases and carry the story they extend:
document reading (FR-001a, Phase 10) and access grants (FR-022, Phase 11).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US7).
- Field constraints are cited as `data-model.md Entity.field`. The data model is the source of truth
  for them; tasks do not restate them.

## Path Conventions

The F01 web-application layout from plan.md:

- Backend module: `backend/pfm/insurance/{domain,application,infrastructure,api}/`
- Ports: `backend/pfm/insurance/application/ports/`
- Backend tests: `backend/tests/{unit,property,integration,contract,isolation,acceptance}/insurance/`
- Frontend: `frontend/src/app/insurance/`, `frontend/src/components/insurance/`, `frontend/tests/`
- Fixtures: `tests/fixtures/anonymised/f16/`

## Before you start: prerequisites from other features

| Needed | What F16 needs | First phase that needs it |
|---|---|---|
| F01 US2 (reclassification, EntryLink) | Premium reclassification into a policy asset; claim postings | Phase 2 (T016), Phase 4 (US2) |
| F01 US8 (documents), US9 (periods) | Per-tenant key wrapping for field encryption; vault links | Phase 2 (T010) |
| F02 | People, `AccountVisibility` party links, field-encryption helper to move | Phase 2 (T010) |
| F10 obligations (008, not yet planned) | `ObligationsPort` real adapter | Phase 4 (US2); a stub adapter (T019) lets everything else proceed |
| F15 assets (017, not yet planned) | `AssetsPort` real adapter | Phase 6 (US4); a free-text asset label is the fallback |
| F03 readers (004, not yet planned) | `ReaderPort` real adapter | Phase 10; manual entry never depends on it |
| F05 loans (007), F07 net worth (010) | Rule-of-thumb inputs | Phase 6 (US4); targets show Unknown until built |

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: the `insurance` module skeleton, boundary contracts, reference files and fixtures.

- [x] T001 Create the module skeleton `backend/pfm/insurance/{domain,application,infrastructure,api}/` with `application/ports/`, register the app in `backend/config/settings` and mount `/api/v1/insurance` in `backend/config/urls.py`
- [x] T002 [P] Add import-linter contract `insurance-isolation` (domain imports nothing from Django or other modules; application imports other modules only under `ports`; adapters import only another module's `application`) in `backend/pyproject.toml`
- [x] T003 [P] Create reference files `backend/pfm/insurance/infrastructure/reference/rules_of_thumb_v1.json` (life 10–15× income plus loans, health ₹10–25 lakh per family, critical illness 3× income; plan R11) and `premium_tax_classes_v1.json` (plan R18)
- [x] T004 [P] Create synthetic fixtures under `tests/fixtures/anonymised/f16/`: five policies of US1, a lapse scenario, a maturity, a reimbursement claim, and policy schedule, premium notice, renewal notice and yearly statement samples (no real data); add the `seed_f16_fixture` management command the quickstart uses in `backend/pfm/insurance/management/commands/seed_f16_fixture.py`
- [x] T005 [P] Add the insurance routes and component folders to `frontend/src/app/insurance/` and `frontend/src/components/insurance/`, and regenerate the typed client from `contracts/openapi.yaml`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: tables, shared helpers, ledger additions, the access resolver and ports that every story uses.

**CRITICAL**: no user story work begins until this phase is complete.

### Tests first

- [x] T006 [P] Write failing integration tests for RLS, append-only triggers (`PolicyEvent`, `PolicyValue`, `ClaimEvent`), and the nominee-share trigger citing `data-model.md PolicyNominee.share_percent` in `backend/tests/integration/insurance/test_schema.py`
- [ ] T007 [P] Write failing property tests for the access resolver (owner sees all; member sees only proposer, payer or insured policies; nominees only owner and proposer; grants add exactly their areas; expired and revoked grants add nothing) in `backend/tests/property/insurance/test_access_resolver.py`
- [ ] T008 [P] Write failing tests for field encryption reuse: ciphertext, last 4 and blind index for `data-model.md Policy.number_ciphertext`, `PolicyNominee.identifier_ciphertext` and `Claim.claim_reference_ciphertext`, in `backend/tests/integration/insurance/test_identifiers.py`
- [ ] T009 [P] Write failing import-boundary and "no full number in any response schema" contract tests, plus a test that the API exposes no endpoint to buy, renew or pay a policy (FR-019), in `backend/tests/contract/test_insurance_schema_safety.py`
- [x] T105 [P] Write failing integration tests that the new ledger templates `claim_receivable`, `claim_settlement` and `claim_writeback` post balanced entries and that `SYS-INSURER-RECEIVABLE` nets to zero after settlement plus write-back (these exist before T016 and T078 rely on them) in `backend/tests/integration/insurance/test_ledger_templates.py`

### Implementation

- [x] T010 Move the AES-256-GCM and blind-index helper from `backend/pfm/accounts/infrastructure/` to `backend/pfm/common/fieldcrypto.py` and update F02 imports and tests (plan Q9, resolved)
- [x] T011 Create migrations and models for `Policy`, `PolicyInsured`, `PolicyNominee`, `PolicyRider`, `PolicySubLimit`, `PolicyWaitingPeriod`, `PolicyAsset`, `PolicyEvent`, `InsuranceSettings` with `tenant_id`, RLS, and the checks and enums in `data-model.md Policy.policy_type`, `Policy.provider_kind`, `Policy.treatment`, `Policy.ledger_account_id`, `Policy.condition_text`, `Policy.term_end_date`, `Policy.sum_assured`, `PolicyInsured.role`, `PolicySubLimit.amount`, `PolicySubLimit.percent`, `PolicyNominee.share_percent`, in `backend/pfm/insurance/infrastructure/models/policy.py` and `migrations/0001_policy.py`
- [ ] T012 [P] Create migrations and models for `PremiumSchedule`, `PremiumDue`, `PremiumPayment` with `data-model.md PremiumSchedule.frequency`, `PremiumDue.due_date` (unique per policy) and the check on `PremiumPayment.entry_id` and `PremiumPayment.declared_outside_records` (the declared branch stays disabled until plan.md Q8 is decided; Q8 is still open), in `backend/pfm/insurance/infrastructure/models/premium.py`
- [x] T013 [P] Create migrations and models for `PolicyValue`, `Claim`, `ClaimEvent`, `ClaimExpenseLink`, `PreventiveCheckup` per `data-model.md`, including the checks in `Claim.person_id` and `Claim.asset_id` (at most one set) and `ClaimEvent.kind`, in `backend/pfm/insurance/infrastructure/models/claims.py`
- [x] T106 [P] Create migrations and models for `CoverageRule`, `CoverageTarget`, `PolicyAccessGrant` (with `data-model.md PolicyAccessGrant.status`), `PolicyAccessGrantArea` and `PolicySuggestion` per `data-model.md` in `backend/pfm/insurance/infrastructure/models/coverage_access.py`
- [x] T014 Implement tenant-scoped repositories and an audit-writing unit of work in `backend/pfm/insurance/infrastructure/repositories.py`
- [x] T015 Implement the pure `PolicyAccessResolver` (domain) plus its application service that every query and serializer must use, in `backend/pfm/insurance/domain/access.py` and `backend/pfm/insurance/application/access.py`
- [x] T016 Extend the ledger: system account `SYS-INSURER-RECEIVABLE`, templates `claim_receivable`, `claim_settlement`, `claim_writeback`, and starter-tree v3 nodes (Insurance by type, maturity gain, surrender charge, out-of-pocket after claim), making the failing tests of T105 pass, in `backend/pfm/ledger/domain/templates.py`, `system_accounts.py` and `infrastructure/reference/category_template_v3.json` (data-model "Ledger and identity additions")
- [x] T017 [P] Define the port protocols and DTOs in `backend/pfm/insurance/application/ports/` per `contracts/module-ports.md` (`LedgerPort`, `ObligationsPort`, `DocumentsPort`, `AssetsPort`, `ReaderPort`, `LoansPort`, `IncomePort`, `PeoplePort`, `Clock`)
- [x] T018 [P] Implement the ledger and documents adapters in `backend/pfm/insurance/infrastructure/adapters/ledger.py` and `documents.py`
- [x] T019 [P] Implement stub adapters (`StubObligationsAdapter`, `StubAssetsAdapter`, `StubReaderAdapter`, `StubLoansAdapter`, `StubIncomeAdapter`) in `backend/pfm/insurance/infrastructure/adapters/stubs.py`
- [x] T107 [P] Seed the per-tenant `CoverageRule` rows from `rules_of_thumb_v1.json` (T003) when a tenant is created, editable afterwards (FR-016a), with a test, in `backend/pfm/insurance/application/seed.py` and `backend/tests/integration/insurance/test_rule_seeding.py`
- [x] T021 [P] Implement the re-auth reveal helper (rate limit 5 per hour, `no-store`, audit) for policy numbers and nominee identifiers in `backend/pfm/insurance/api/reveal.py`
- [x] T022 [P] Implement the insurance settings service and `GET/PATCH /insurance/settings` in `backend/pfm/insurance/application/settings.py` and `api/settings.py`
- [ ] T023 [P] Add frontend primitives: shared policy-type labels, access-aware layout and `MaskedNumber` reuse in `frontend/src/components/insurance/policy-labels.ts` and `layout.tsx`

**Checkpoint**: schema, access resolver, ledger templates and ports are ready.

---

## Phase 3: User Story 1 - Record every policy with what it covers (Priority: P1) MVP

**Goal**: add, view and edit policies of every type with insured persons, nominees, cover terms, waiting
periods and documents; totals by type.

**Independent Test**: add the five policies of spec US1; confirm cover, insured persons, nominees, dates,
documents in the vault, masked identifiers and the cover totals by type.

### Tests for User Story 1

- [x] T024 [P] [US1] Write failing unit tests for waiting-period end dates (month-end clamp, leap day, continuity date, running flag) in `backend/tests/unit/insurance/test_waiting_periods.py`
- [x] T025 [P] [US1] Write failing unit tests for policy validation (type to treatment mapping, nominee shares to 100%, employer or complimentary needs a condition, unknown sum insured excluded from totals) in `backend/tests/unit/insurance/test_policy_rules.py`
- [x] T026 [P] [US1] Write failing contract tests for `/insurance/policies` endpoints and the reveal endpoints in `backend/tests/contract/test_insurance_policies.py`
- [x] T027 [P] [US1] Write failing isolation tests (cross-tenant, member, nominee area) for the policy endpoints in `backend/tests/isolation/insurance/test_policies.py`
- [ ] T028 [P] [US1] Write failing Playwright tests for adding the five policies, masked numbers and reveal re-auth in `frontend/tests/e2e/insurance-policies.spec.ts`

### Implementation for User Story 1

- [x] T029 [P] [US1] Implement the waiting-period domain function per research R7 using `data-model.md PolicyWaitingPeriod.duration_value` (greater than zero) and `PolicyWaitingPeriod.duration_unit` in `backend/pfm/insurance/domain/waiting_periods.py`
- [x] T030 [P] [US1] Implement policy domain rules and totals-by-type in `backend/pfm/insurance/domain/policy.py`
- [x] T031 [US1] Implement the policy application service (create, update, void, list, detail, applying the access resolver, audit, duplicate warning by number index, vault document links, free-text asset label fallback, refusing non-INR premiums with a clear message (Q14)) in `backend/pfm/insurance/application/policies.py`
- [x] T032 [US1] Implement serializers that omit hidden areas and never include full numbers in `backend/pfm/insurance/api/serializers/policies.py`
- [x] T033 [US1] Implement views and routes for `/insurance/policies`, `/policies/{id}`, `/void`, `/reveal-number`, `/nominees/{id}/reveal` in `backend/pfm/insurance/api/policies.py`
- [x] T034 [P] [US1] Build `PolicyCard` and `WaitingPeriodTimeline` (design-system inventory only, text states) in `frontend/src/components/insurance/`
- [x] T035 [US1] Build the policy list with cover totals and "who is covered" in `frontend/src/app/insurance/page.tsx`
- [x] T036 [US1] Build the policy form (nominee `ShareEditor`, waiting periods, documents) and detail page in `frontend/src/app/insurance/new/page.tsx` and `[id]/page.tsx`

**Checkpoint**: the household's policy register works without premiums or claims (MVP slice 1).

---

## Phase 4: User Story 2 - Premiums matched to payments, and lapse warnings (Priority: P1)

**Goal**: premiums are obligations matched to real payments; unmatched premiums raise grace and lapse alerts.

**Independent Test**: annual premium due 15-Dec with 30-day grace, no payment: alerts on 15-Dec and 7 days before grace ends; a matching payment makes it paid and stops alerts.

### Tests for User Story 2

- [x] T037 [P] [US2] Write failing unit tests for the status derivation table in `data-model.md` "State transitions" in `backend/tests/unit/insurance/test_status.py`
- [x] T038 [P] [US2] Write failing unit tests for alert scheduling with a fake clock (due date, grace end minus 7, short grace, dedupe key, cancel on match) and that every alert DTO handed to `ObligationsPort.raise_alert` carries no policy number and no amount by default (Principle X, research R14) in `backend/tests/unit/insurance/test_alerts.py`
- [ ] T039 [P] [US2] Write failing Hypothesis properties: a payment always references a posted entry; no alert after a matching payment; every unpaid due alerts once per type, in `backend/tests/property/insurance/test_premiums.py`
- [x] T040 [P] [US2] Write failing integration tests for the `PremiumPayment` constraint and entry-posted trigger in `backend/tests/integration/insurance/test_premium_payment.py`
- [x] T041 [P] [US2] Write failing contract and isolation tests for the premium endpoints in `backend/tests/contract/test_insurance_premiums.py` and `backend/tests/isolation/insurance/test_premiums.py`

### Implementation for User Story 2

- [x] T042 [P] [US2] Implement premium due generation (frequency, grace end, instalments) in `backend/pfm/insurance/domain/premiums.py`
- [x] T043 [P] [US2] Implement the pure status derivation in `backend/pfm/insurance/domain/status.py`
- [x] T044 [P] [US2] Implement the alert planner in `backend/pfm/insurance/domain/alerts.py`
- [ ] T045 [US2] Implement the premium application service (schedule, dues, candidate proposals with reasons, match against the card purchase entry for card-EMI premiums (Q12), void, declared-outside-records per plan Q8 (still open), payer recording, change display with reason) using `data-model.md PremiumSchedule.change_reason` and `PremiumDue.skipped_reason`, in `backend/pfm/insurance/application/premiums.py`
- [x] T046 [US2] Implement lapse confirmation and revival events with owner-only confirmation and optional insurer notice, and a revival payment matched to the event through `data-model.md PolicyEvent.entry_id` and treated like a premium of that policy, in `backend/pfm/insurance/application/events.py`
- [x] T047 [US2] Implement the daily Celery task `evaluate_insurance` (idempotent per tenant) in `backend/pfm/insurance/infrastructure/tasks.py`
- [ ] T048 [US2] Wire the F10 `on_match` callback and the alert types through `ObligationsPort` in `backend/pfm/insurance/infrastructure/adapters/obligations.py` (stub until F10)
- [x] T049 [US2] Implement views and routes for premiums, dues (including `PATCH /premium-dues/{dueId}` for `data-model.md PremiumDue.skipped_reason`), proposals, payments and void in `backend/pfm/insurance/api/premiums.py`
- [x] T108 [P] [US2] Implement `upcoming_premiums(window)` for F11 and F10 (due date, amount, policy label, payer, never the number) with a unit test in `backend/pfm/insurance/application/public.py` and `backend/tests/unit/insurance/test_public_upcoming.py`
- [ ] T050 [P] [US2] Build `PremiumStatus` and the premium tab with old and new amounts in `frontend/src/components/insurance/PremiumStatus.tsx` and `frontend/src/app/insurance/[id]/premiums/page.tsx`
- [ ] T051 [US2] Build the match-candidate dialog and lapse confirm flow with the "may have lapsed — confirm with the insurer" wording in `frontend/src/app/insurance/[id]/premiums/match-dialog.tsx`

**Checkpoint**: premiums are matched or alerted (MVP slice 2).

---

## Phase 5: User Story 3 - Renewals, maturities and other policy events (Priority: P1)

**Goal**: renewal reminders, renewals linked to the previous term, and maturity, surrender, cancellation and free-look events with matched proceeds.

**Independent Test**: motor policy ending in 35 days gets reminders and a linked renewal; a savings plan maturity matches proceeds as a transfer with the difference shown.

### Tests for User Story 3

- [x] T052 [P] [US3] Write failing unit tests for renewal carry-over (insured, nominees, continuity, bonus), reminders at 30 and 7 days, and expired state in `backend/tests/unit/insurance/test_renewal.py`
- [x] T053 [P] [US3] Write failing integration tests for maturity, surrender and free-look postings (transfer to cost, gain or charge, terminal-event trigger) in `backend/tests/integration/insurance/test_policy_events.py`
- [x] T054 [P] [US3] Write failing contract tests for `/renew`, `/renewals` and `/events` in `backend/tests/contract/test_insurance_events.py`

### Implementation for User Story 3

- [x] T055 [P] [US3] Implement renewal domain logic in `backend/pfm/insurance/domain/renewal.py`
- [x] T056 [US3] Implement renewal and the upcoming-renewals read model in `backend/pfm/insurance/application/renewals.py`
- [x] T057 [US3] Extend events for maturity, survival benefit, partial withdrawal, surrender, cancellation and free-look with matched proceeds, `LedgerPort.post_policy_proceeds`, and difference from stated value, using `data-model.md PolicyEvent.kind` and `PolicyEvent.notice_document_id` and the free-look and revival postings in data-model.md "Posting templates used", in `backend/pfm/insurance/application/events.py`
- [x] T058 [US3] Implement views and routes for `/policies/{id}/renew`, `/renewals` and `/events` in `backend/pfm/insurance/api/events.py`
- [x] T059 [P] [US3] Build the renewals page and the renew and record-event dialogs in `frontend/src/app/insurance/renewals/page.tsx` and `[id]/events/`

**Checkpoint**: the P1 stories are complete (MVP).

---

## Phase 6: User Story 4 - See my coverage, and the gaps, as facts (Priority: P2)

**Goal**: cover per person and per asset against owner targets, facts only.

**Independent Test**: income ₹21,60,000 and a ₹1 crore term plan with a 10× target shows a ₹1,16,00,000 difference; an asset with expired motor insurance is listed uninsured.

### Tests for User Story 4

- [x] T060 [P] [US4] Write failing unit tests with the hand-computed figures of spec US4 scenarios 1, 2, 5a and Unknown inputs in `backend/tests/unit/insurance/test_coverage.py`
- [ ] T061 [P] [US4] Write failing tests that scan every coverage response string for product, insurer or amount-to-buy text (SC-004) in `backend/tests/contract/test_coverage_no_advice.py`
- [x] T062 [P] [US4] Write failing contract and isolation tests for `/coverage`, `/coverage/rules`, `/coverage/targets` in `backend/tests/contract/test_insurance_coverage.py`

### Implementation for User Story 4

- [x] T063 [P] [US4] Implement the coverage and target domain functions (never summing base, top-up and employer cover) in `backend/pfm/insurance/domain/coverage.py`
- [x] T064 [US4] Implement the coverage application service (visible policies, `AssetsPort`, `IncomePort`, `LoansPort`, excluded-policies note, member sharing setting) in `backend/pfm/insurance/application/coverage.py`
- [x] T065 [US4] Implement target adoption within a rule's range, retirement, and rule editing using `data-model.md CoverageTarget.parameter` and `CoverageRule.min_value`, in `backend/pfm/insurance/application/targets.py`
- [x] T066 [US4] Implement views and routes for coverage, rules and targets in `backend/pfm/insurance/api/coverage.py`
- [ ] T067 [P] [US4] Build `CoverageBar` with every state in `frontend/src/components/insurance/CoverageBar.tsx`
- [x] T068 [US4] Build the coverage page, rule-of-thumb offer and target dialog in `frontend/src/app/insurance/coverage/page.tsx`
- [x] T069 [US4] Implement `cover_for_asset` for F15 in `backend/pfm/insurance/application/public.py` with a unit test
- [x] T109 [P] [US4] Implement `coverage_summary()` (read-only facts for F12 and F18, restricted by the caller's access, never advice) with a unit test in `backend/pfm/insurance/application/public.py` and `backend/tests/unit/insurance/test_public_coverage.py`

---

## Phase 7: User Story 5 - Savings and unit-linked policies as assets (Priority: P2)

**Goal**: premiums are transfers into a policy asset, valued at the latest stated value.

**Independent Test**: a ULIP with ₹1,00,000 of premiums and a ₹1,12,400 statement value shows value, cost and difference; premiums do not count as spending.

### Tests for User Story 5

- [x] T070 [P] [US5] Write failing integration tests for premium reclassification into the policy asset versus protection premiums staying spending in `backend/tests/integration/insurance/test_treatment.py`
- [x] T071 [P] [US5] Write failing unit tests for stated value, Unknown, stale after 15 months and difference in `backend/tests/unit/insurance/test_values.py`
- [x] T072 [P] [US5] Write failing contract tests for `/values` in `backend/tests/contract/test_insurance_values.py`

### Implementation for User Story 5

- [x] T073 [P] [US5] Implement value domain logic using `data-model.md PolicyValue.as_of_date` in `backend/pfm/insurance/domain/values.py`
- [x] T074 [US5] Create the policy asset ledger account on first save of a savings policy and reclassify matched premiums in `backend/pfm/insurance/application/premiums.py` and `policies.py`
- [x] T075 [US5] Implement the values application service, stale alert, and `policy_values` for F07 in `backend/pfm/insurance/application/values.py` and `public.py`
- [x] T076 [US5] Implement views and routes for values in `backend/pfm/insurance/api/values.py`
- [ ] T077 [P] [US5] Build the value panel (stated value, source, date, cost, difference, insurer illustration label) in `frontend/src/app/insurance/[id]/values/page.tsx`

---

## Phase 8: User Story 6 - Log claims and reimbursements (Priority: P2)

**Goal**: claims with receivable, settlement matching, deductions and remaining cover.

**Independent Test**: a ₹62,000 reimbursement claim settled at ₹55,500 clears the receivable, shows ₹6,500 out-of-pocket and reduces remaining cover by ₹55,500.

### Tests for User Story 6

- [x] T078 [P] [US6] Write failing integration tests for the receivable, settlement and write-back postings balancing to zero in `backend/tests/integration/insurance/test_claim_postings.py`
- [ ] T079 [P] [US6] Write failing Hypothesis properties: receivable clears exactly on settlement; remaining cover never negative, in `backend/tests/property/insurance/test_claims.py`
- [x] T080 [P] [US6] Write failing unit tests for cashless claims (no postings, reduces remaining cover) and no-claim bonus change on renewal in `backend/tests/unit/insurance/test_claims.py`
- [x] T081 [P] [US6] Write failing contract and isolation tests for `/claims` (members see only claims about themselves or about assets they hold) in `backend/tests/contract/test_insurance_claims.py`

### Implementation for User Story 6

- [x] T082 [P] [US6] Implement claim domain rules (derived status, remaining cover per research R9) in `backend/pfm/insurance/domain/claims.py`
- [x] T083 [US6] Implement the claim application service (log, link expenses, events, settle with `claim_receivable`, `claim_settlement`, `claim_writeback`) using `data-model.md ClaimEvent.settlement_entry_id` and `ClaimExpenseLink.amount` in `backend/pfm/insurance/application/claims.py`
- [x] T084 [US6] Implement views and routes for claims in `backend/pfm/insurance/api/claims.py`
- [x] T085 [P] [US6] Build `ClaimTimeline` and the claims pages in `frontend/src/components/insurance/ClaimTimeline.tsx` and `frontend/src/app/insurance/claims/`

---

## Phase 9: User Story 7 - Premiums for tax (Priority: P3)

**Goal**: matched premiums per financial year and person for F14.

**Independent Test**: the per-person split returned equals the matched premium payments for the FY.

- [x] T086 [P] [US7] Write failing tests for the tax feed totals, relationship split, age on FY start and section hints in `backend/tests/unit/insurance/test_tax_feed.py`
- [x] T087 [P] [US7] Write failing contract test for `/insurance/tax/premiums` and `/insurance/checkups` in `backend/tests/contract/test_insurance_tax.py`
- [x] T088 [US7] Implement `premiums_for_tax` (including `premium_to_sum_assured_ratio` for savings plans) and preventive check-ups in `backend/pfm/insurance/application/tax.py` and `public.py`
- [x] T089 [US7] Implement views and routes for the tax feed and check-ups in `backend/pfm/insurance/api/tax.py`

---

## Phase 10: Reading policy documents (FR-001a) [US1]

**Goal**: policy schedules, notices and yearly statements read into suggestions, saved only on confirmation.

- [x] T090 [P] [US1] Write failing tests: nothing saved before confirm; suggestion payload encrypted per `data-model.md PolicySuggestion.payload_ciphertext`; confirm uses the manual-entry service; a notice updates the schedule only on confirmation, in `backend/tests/integration/insurance/test_suggestions.py`
- [x] T091 [US1] Implement the suggestion service and `ReaderPort` use in `backend/pfm/insurance/application/suggestions.py`
- [x] T092 [US1] Implement views and routes for suggestions in `backend/pfm/insurance/api/suggestions.py`
- [ ] T093 [P] [US1] Build the suggestion review beside the policy form in `frontend/src/app/insurance/new/suggestion.tsx`

---

## Phase 11: Access grants (FR-022) [US1]

**Goal**: owner-issued, area-limited, expiring and revocable grants, audited with identity.

- [x] T020 [P] [US1] Add a guest-member role to `backend/pfm/identity/` that can read only what the access resolver allows (plan Q2, resolved: limited guest membership in the household tenant; amends F01's identity module) with tests in `backend/tests/unit/identity/test_guest_role.py`
- [x] T094 [P] [US1] Write failing tests: grantee sees and changes only listed areas; entries marked Inferred; revoke and expiry take effect immediately; every view audited, in `backend/tests/isolation/insurance/test_grants.py`
- [x] T095 [US1] Implement the grants service using `data-model.md PolicyAccessGrantArea.area` and `PolicyAccessGrant.expires_at` (90-day guest default) in `backend/pfm/insurance/application/grants.py`
- [x] T096 [US1] Implement views and routes for `/grants`, `/grants/{id}`, `/revoke`, `/my-access` in `backend/pfm/insurance/api/grants.py`
- [x] T097 [P] [US1] Build `GrantEditor` and the access page in `frontend/src/components/insurance/GrantEditor.tsx` and `frontend/src/app/insurance/access/page.tsx`

---

## Phase 12: Polish & Cross-Cutting Concerns

- [x] T098 [P] Write the acceptance test running every quickstart scenario in `backend/tests/acceptance/insurance/test_quickstart.py` (SC-001 to SC-008)
- [x] T110 [P] Write audit-record assertions for policy changes, premium matches, lapse confirmations, claims, grants and reveals (FR-020) in `backend/tests/integration/insurance/test_audit.py`
- [x] T111 [P] Add performance tests for the plan.md goals (policy list with 40 policies under 1 s, coverage view for 8 people and 20 assets under 1 s, daily evaluation of 40 policies under 30 s) in `backend/tests/performance/insurance/test_insurance_perf.py`, each with an explicit timeout
- [ ] T112 [P] Add a timed Playwright check that "who is covered for health, by which policy, for how much?" is answerable in 15 s of scripted steps (SC-003) in `frontend/tests/e2e/insurance-sc003.spec.ts`
- [x] T113 [P] Register the insurance tables with the owner's full data export and verifiable delete (Principle X) in `backend/pfm/insurance/infrastructure/export.py`, or record in the PR that F01's generic mechanism already covers them, with a test
- [x] T099 [P] Add module-level domain events (`PolicyStatusChanged`, `PremiumMatched`, `PolicyClosed`, `ClaimSettled`) published after commit in `backend/pfm/insurance/application/events_out.py`
- [x] T100 [P] Add the nightly job that re-verifies referenced entries of `PremiumPayment` rows are still posted, in `backend/pfm/insurance/infrastructure/tasks.py`
- [ ] T101 [P] Run axe in light and dark on every insurance route and fix violations in `frontend/tests/e2e/insurance-a11y.spec.ts`
- [ ] T102 Verify the pre-ship UI checklist in `DESIGN_RULES.md` against every insurance screen and record the result in the PR notes
- [ ] T103 Confirm the 100% line and branch coverage gate, import-linter, OpenAPI diff and schemathesis pass; record timings against the performance goals in plan.md
- [ ] T114 Record amendments in the other features' own docs when their plans are written, as implied by the accepted decisions: F01 (guest membership role in identity, Q2), F02 (field-encryption helper moves to `pfm.common`, Q9), F10 (provide `ObligationsPort`, Q1), F15 (provide `AssetsPort` and consume `cover_for_asset`, Q10), F03 (provide `ReaderPort`, Q11), F14 (consume `premiums_for_tax`, own the 80C and 80D rules, Q7) and F07 (consume `policy_values`); list each in the PR notes
- [ ] T104 Replace the stub adapters with the real F10, F15 and F03 adapters when those features are built; update `contracts/module-ports.md` if their interfaces differ (plan Q1, Q10, Q11, resolved)

---

## Dependencies & Execution Order

- Phase 1 → Phase 2 → stories. Phase 2 blocks everything.
- US1 (Phase 3) is first; US2 needs US1; US3 needs US2 (due and payment model); US4 needs US1 (and F15/F05/F07 only for real inputs); US5 needs US2 and US3 (premium matching, events); US6 needs US1 and the Phase 2 ledger templates; US7 needs US2.
- Phase 10 needs US1; Phase 11 needs Phase 2 and US1; Phase 12 last.
- Within a story: tests, then domain, then application, then API, then frontend.

## Parallel Opportunities

- Phase 2: T006–T009 and T105 together; T012, T013, T106, T107, T017–T019 and T021–T023 once T011 is done.
- US1: T024–T028, then T029 and T030 and T034 together.
- US2: T037–T041, then T042–T044 together.
- After US2: US4, US6 and US7 can proceed in parallel (different files).

## Implementation Strategy

- **MVP**: Phases 1, 2 and US1 to US3 (Phases 3–5). That gives the register, matched premiums with lapse alerts, and renewals and events, which is R-019 and R-015.
- **Increment 2**: US4 coverage, US5 savings assets, US6 claims.
- **Increment 3**: US7 tax feed, document reading (Phase 10), access grants (Phase 11); these can be pulled forward if the household needs shared access sooner.
- **Open questions**: Q1–Q7 and Q9–Q14 are resolved (owner decision 2 Dec 2026: accept plan default), so no task is gated on them. Only **Q8** is open: T045 and the declared branch of T012 stay gated on it, because it conflicts with spec FR-005 and SC-002.
