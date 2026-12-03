---

description: "Task list for F05 Categorisation & Budgets"
---

# Tasks: Categorisation & Budgets

**Input**: Design documents from `specs/005-categorisation-budgets/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory. Matching, confidence, share
allocation, rollover and alert-state code is written test-first, and the coverage gate is 100% line and
branch. In every phase, write the test tasks first and confirm they fail before you implement.

**Organization**: Tasks are grouped by user story (US1–US8 from spec.md), so each story can be built,
tested and demonstrated on its own once the foundation is in place.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US8).
- Field constraints are cited as `data-model.md Entity.field`. The data model is the source of truth
  for them; tasks do not restate unchanged constraints.
- Decision references (R1–R26) point to [research.md](research.md); Q1–Q14 are the plan's questions (Q2–Q14 resolved by the owner on 2 Dec 2026 as "accept plan default"; only Q1 is open)
  questions. Where a task depends on an unanswered question, it says which default it builds.

## Path Conventions

The F01 web-application layout from plan.md:

- Backend modules: `backend/pfm/{categorisation,budgets,insights}/{domain,application,infrastructure,api}/`
- Backend tests: `backend/tests/{unit,property,integration,contract,isolation,acceptance,performance}/`
- Frontend: `frontend/src/` and `frontend/tests/`
- Shared fixtures: `tests/fixtures/anonymised/f05/` (synthetic only, never real data)

## Before you start: prerequisites in other features

F05 builds on behaviour from F01 and F02 (implemented) and F03 (not yet planned).

| Needs | From | First F05 phase that needs it |
|---|---|---|
| Category tags and the `assign` function (`ledger/application/categorisation.py`), categories and `template_ref`, review list | F01 | Phase 2 |
| `EntriesPosted` event and the in-transaction dispatcher in `pfm.common.events` | F02 | Phase 2 |
| Responsibility shares, transfer matching, `AccountVisibility` | F02 | Phase 2, US2, US4 |
| Parsed UPI details per posted line | F03 (Q1) | Phase 2 (a fallback adapter is built, T022) |
| Assistant connector transport and scopes | F03 (Q9) | US3 (T074 only defines scopes and endpoints) |
| `BudgetMeter` and `TriageCard` in the component inventory | design-system 022 | US2, US4 |

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: three module skeletons, boundary contracts, fixtures and CI wiring.

- [X] T001 Create the module skeletons with `domain`, `application`, `infrastructure` and `api` layers for `backend/pfm/categorisation/`, `backend/pfm/budgets/` and `backend/pfm/insights/`, register them in `backend/config/settings` and add their URL includes under `/api/v1` (R1)
- [X] T002 [P] Extend `.importlinter` with contracts from plan.md Constitution Check VII: `categorisation.domain` imports only `pfm.common`; `budgets` and `insights` may not import each other's internals or `categorisation` internals; `ledger` and `accounts` import none of the three modules
- [X] T003 [P] Add the `httpx` dependency (used only by the provider adapter) in `backend/pyproject.toml` and the provider default-model variable name to `.env.example` (names only, no values)
- [X] T004 [P] Add Celery beat entries for the 5-minute `sweep_uncategorised` task and the nightly detection tasks in `backend/config/celery.py`
- [X] T005 [P] Create the synthetic month generator and oracle in `backend/pfm/categorisation/infrastructure/management/commands/load_f05_fixtures.py` and `tests/fixtures/anonymised/f05/` (about 300 lines over 8 accounts, owner rule set, planted recurring payments, a duplicate charge, a new large payee, a doubled category month, a fee spike; prints the oracle totals per quickstart.md)
- [X] T006 [P] Add the frontend route folders and empty page shells for `/triage`, `/rules`, `/rules/proposals`, `/budgets`, `/budgets/[id]`, `/insights`, `/upi`, `/alerts` and `/settings/categorisation` in `frontend/src/app/` and regenerate the OpenAPI client from `contracts/openapi.yaml`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: ledger and accounts additions, the shared rule data and payee tables, and the categorisation
pipeline that every story uses. No user story can start before this phase is done.

### Changes in F01 and F02 (plan: "Changes to other modules")

- [X] T007 [P] Write unit and integration tests for `CategoryTagged`: published inside every tag insert, carries tenant, entry, line, old and new category, source and recorder, and is published once per line in a bulk assign in `backend/tests/integration/ledger/test_category_tagged_event.py`
- [X] T008 Add the `CategoryTagged` event to `backend/pfm/ledger/application/events.py` and publish it from `tag_line` in `backend/pfm/ledger/application/categories.py` (depends on T007)
- [X] T009 [P] Write integration tests for the F01 tag write path used by the engine in `backend/tests/integration/ledger/test_tag_rule_source.py`: `tag_line` and `assign` accept source `rule` with `rule_id` and `confidence` (both required when the source is `rule`, per `data-model.md` F01 CategoryTag), a system actor may tag single lines it is allowed to see, tagging more than one line stays owner only, and chunks of 500 inside one transaction work (analysis C1)
- [X] T010 Extend `tag_line` in `backend/pfm/ledger/application/categories.py` and `assign` in `backend/pfm/ledger/application/categorisation.py` to carry `rule_id` and `confidence` and to accept the system actor for single-line rule tags (depends on T009)
- [X] T011 [P] Write integration and property tests for `category_actuals` in `backend/tests/integration/ledger/test_category_actuals.py`: current tag only, refunds net against the category, reversal pairs net to zero, transfers, card payments, loan principal and asset purchases never appear, untagged lines come back under Uncategorised, income categories return income actuals for income targets (FR-018), funding-account attribution pro rata over several counter lines (R13, Q4)
- [X] T012 Add `category_actuals(period_from, period_to, category_ids, funding_accounts)` (expense and income categories) and `entry_cash_flow(entry_ids)` to `backend/pfm/ledger/application/queries.py`, plus the index on (current tag, line date, account) in a new migration under `backend/pfm/ledger/infrastructure/migrations/` (depends on T011)
- [X] T013 [P] Write tests and add the filters (payee, search, month, account, sort) to the uncategorised review list in `backend/pfm/ledger/application/queries.py` and `backend/tests/integration/ledger/test_uncategorised_lines.py`, returning lines whose current tag is the Uncategorised category as well as untagged ones (R8)
- [X] T014 [P] Write tests and add `link_past_occurrences(recurring_item, entry_ids)` to `backend/pfm/ledger/application/recurring.py` so a created recurring item can have past payments linked as fulfilled expected entries (R18)
- [X] T015 [P] Write tests and add the category in-use port to `backend/pfm/ledger/application/categories.py`: deactivation is refused with a list of rules and budgets that use the category, through a registry the new modules fill in their `apps.py` (spec edge case, R12)
- [X] T016 [P] Write tests and add public `responsibility_share(account, person, on_date)` and `mark_line_as_transfer(entry, line)` to `backend/pfm/accounts/application/` (`holdings.py` and `transfers.py`), with tests in `backend/tests/integration/accounts/test_f05_public_functions.py`
- [X] T017 [P] Add the connector scope names `categorisation.queue.read` and `categorisation.propose` to the identity scope registry in `backend/pfm/identity/application/` (Q9)

### Reference data, tables and the engine

- [X] T018 [P] Write the starter rule set loader tests in `backend/tests/unit/categorisation/test_starter_rules.py`: every rule has a `key`, conditions and a `category_ref` that exists in `category_template_v2.json`; keys are unique; the deterministic UUIDv5 rule id is stable across loads (R5)
- [X] T019 Create `backend/pfm/categorisation/infrastructure/reference/starter_rules_v1.json` (about 150 rules across the families in R5; the owner reviews the list when this task is done, Q12) and its loader in `backend/pfm/categorisation/application/starter.py` (depends on T018)
- [X] T020 Create the categorisation models and a migration with `tenant_id`, RLS policies and append-only triggers in `backend/pfm/categorisation/infrastructure/models.py` and `migrations/`: `CategorisationRule` (constraints on `data-model.md CategorisationRule.conditions`, `.category_id`, `.pinned_rank`; also cite `data-model.md Suggestion.state`, `data-model.md Suggestion.confidence`, `data-model.md Suggestion.source`, `data-model.md CategorisationAttempt.outcome`, `data-model.md CategorisationAttempt.ruleset_version`, `data-model.md Correction.direction`, `data-model.md Correction.to_category_id`, `data-model.md RuleProposal.state`, `data-model.md RuleProposal.source`, `data-model.md RuleApplicationPreview.expires_at`, `data-model.md PayeeMerge.moved_aliases`, `data-model.md StarterRuleOverride.rule_key`, `data-model.md CategorisationQueueItem.processed_at`), `StarterRuleSetting`, `StarterRuleOverride`, `Payee`, `PayeeAlias` (uniqueness on `data-model.md PayeeAlias.value_normalised`), `PayeeMerge`, `EntryPayee`, `CategorisationAttempt`, `CategorisationQueueItem`, `Suggestion`, `Correction`, `RuleProposal`, `RuleApplicationPreview`, `CategorisationSettings`
- [X] T021 [P] Write RLS, append-only and tenant-isolation tests for every table created in T020 in `backend/tests/integration/categorisation/test_models_rls.py`
- [X] T022 [P] Define the `LineFactsProvider` port in `backend/pfm/categorisation/application/facts.py` and build its adapter in `backend/pfm/categorisation/infrastructure/facts_adapter.py` using the ledger (amount, account, kind, description) and, when F03 exposes it, parsed UPI fields; the fallback uses the entry description and a VPA pattern (R2, Q1). Tests in `backend/tests/unit/categorisation/test_facts_adapter.py`
- [X] T023 [P] Write unit tests, then implement text normalisation and VPA parsing in `backend/pfm/categorisation/domain/normalise.py` (upper-case, NFKC, punctuation and suffix removal; whole-token matching helper) (R3)
- [X] T024 [P] Write unit and property tests for matching in `backend/tests/unit/categorisation/test_matching.py` and `backend/tests/property/categorisation/test_matching_properties.py`: specificity scores per R3, owner tier beats starter tier, pinned rank beats specificity (Q3), ties with different categories apply nothing and list every candidate, ties with the same category are not a conflict, unpinned order never matters
- [X] T025 Implement conditions, specificity and resolution in `backend/pfm/categorisation/domain/matching.py` (depends on T023, T024)
- [X] T026 [P] Write tests, then implement the confidence levels and the fixed numeric mapping high 0.9500, medium 0.7000, low 0.4000 in `backend/pfm/categorisation/domain/confidence.py`, with a test that fails if the mapping changes (R4)
- [X] T027 Implement the payee resolver in `backend/pfm/categorisation/application/payees.py`: look up an alias by VPA then by normalised name, create payee and aliases when none exist, write `EntryPayee` versions (`data-model.md EntryPayee.version`, `data-model.md EntryPayee.source`), leave the payee null when facts are unusable (R6). Tests in `backend/tests/integration/categorisation/test_payee_resolution.py`
- [X] T028 Implement the rule-set compiler and per-tenant cache keyed by rule-set version in `backend/pfm/categorisation/application/engine.py` (cache rebuilt on any rule change; inactive-category rules, disabled rules and switched-off starter rules discarded) (R3)
- [X] T029 Implement the categorise-entry pipeline in `backend/pfm/categorisation/application/engine.py`: skip own-account transfers, resolve payee, match, write the attempt idempotently, apply only high confidence through `ledger.application.categorisation.assign` with source `rule`, rule id and the numeric confidence, store other results as `Suggestion` rows, skip locked periods as `blocked_locked`, record `error` with a reason on failure (R2, R4, FR-001, FR-005, FR-006). Depends on T010. In the same transaction increment the applied rule's `usage_count` (`data-model.md CategorisationRule.usage_count`) and mark earlier pending suggestions for the line `superseded` (`data-model.md Suggestion.state`)
- [X] T030 Subscribe the outbox to `EntriesPosted` in `backend/pfm/categorisation/apps.py` and write the Celery tasks `categorise_entries` (batches of 200, one transaction per entry) and `sweep_uncategorised` (re-enqueue rows older than one minute) in `backend/pfm/categorisation/infrastructure/tasks.py` (R2). Tests in `backend/tests/integration/categorisation/test_outbox_and_sweep.py` prove posting never fails because of categorisation and a lost message is recovered
- [X] T031 [P] Write the test and the beat task `purge_categorisation_attempts` that deletes `CategorisationAttempt` rows older than 13 months (`data-model.md CategorisationAttempt` retention note) in `backend/pfm/categorisation/infrastructure/tasks.py` and `backend/tests/integration/categorisation/test_attempt_retention.py` (analysis U1); register it in `backend/config/celery.py`

**Checkpoint**: a posted line is considered by the engine, categorised when confident, and otherwise left visible. Verify with the F01 and F02 suites still green.

---

## Phase 3: User Story 1 — New transactions are categorised automatically (Priority: P1) 🎯 MVP

**Goal**: most posted lines get a category at once, each showing its rule and confidence; the rest stay
visible.

**Independent Test**: quickstart scenario 1 on the synthetic month: automatic share at high confidence,
each tag shows its rule and confidence, low-confidence lines stay uncategorised, transfers are skipped.

### Tests for User Story 1 (write first, confirm they fail)

- [X] T032 [P] [US1] Contract tests for `/categorisation/rules` (GET, POST), `/categorisation/rules/{ruleId}`, `/categorisation/rules/test`, `/categorisation/starter-rules`, `/categorisation/starter-rules/{ruleKey}`, `/categorisation/settings` and `/entries/{entryId}/categorisation` in `backend/tests/contract/test_f05_contract.py`
- [X] T033 [P] [US1] Acceptance tests for the five US1 scenarios and the owner-tier, starter-tier and tie cases in `backend/tests/acceptance/f05/test_us1_auto_categorisation.py`
- [X] T034 [P] [US1] Unit tests for the rule editor service: condition validation (at least one condition, kinds and bounds), result validation (active category whose kind fits the direction), specificity recomputed on save in `backend/tests/unit/categorisation/test_rules_service.py`
- [X] T035 [P] [US1] Isolation and permission tests: owner-only rule changes, members see the explanation of lines they can see only, cross-household 404 in `backend/tests/isolation/test_f05_isolation.py` (rules section)
- [X] T036 [P] [US1] Unit tests for split rules in `backend/tests/unit/categorisation/test_splits.py`: parts as fixed amounts or percentages must sum to the line total with the F01 largest-remainder allocator, a split result is only ever stored as a suggestion (Q2 default) and never applied automatically (FR-002, R9)
- [X] T037 [P] [US1] Unit and acceptance tests for refund suggestions in `backend/tests/unit/categorisation/test_refunds.py`: a credit from a payee with an earlier debit of at least the refund amount within 90 days gets that purchase's category as a medium-confidence suggestion, never applied automatically, and no suggestion otherwise (Q14 default; spec edge case "Refunds")
- [ ] T038 [P] [US1] Vitest tests for `RuleEditor`, `StarterRules` and the rules and settings pages (all eight states) and a Playwright axe scan in light and dark mode in `frontend/tests/unit/rules/` and `frontend/tests/e2e/f05/rules.spec.ts` (Principles IX and XII; analysis C3)

### Implementation for User Story 1

- [X] T039 [US1] Implement rule CRUD, enable and disable, soft delete (`data-model.md CategorisationRule.origin`, `data-model.md CategorisationRule.conflict_flag`) in `backend/pfm/categorisation/application/rules.py`, with audit records for create, edit, enable and delete (FR-016, FR-004)
- [X] T040 [US1] Implement starter on/off at household and per-rule level in `backend/pfm/categorisation/application/starter.py` and the settings function in `backend/pfm/categorisation/application/settings.py` (`CategorisationSettings.auto_apply_high`, `StarterRuleSetting.starter_rules_enabled`) (FR-003)
- [X] T041 [US1] Implement the rule dry run (`/categorisation/rules/test`) and the per-line explanation read model combining the F01 tag, rule, confidence, candidates and tag history in `backend/pfm/categorisation/application/explain.py` (FR-004)
- [X] T042 [US1] Implement access rules for owner and member in `backend/pfm/categorisation/application/access.py` (R22, FR-035)
- [X] T043 [US1] Implement serializers, views and URLs for the US1 endpoints in `backend/pfm/categorisation/api/` matching `contracts/openapi.yaml`
- [X] T044 [US1] Implement split rules in `backend/pfm/categorisation/domain/splits.py` and the "Suggested split" suggestion path in `backend/pfm/categorisation/application/engine.py`: validate parts with `pfm.common.allocation`, store them in `Suggestion.split_parts`, and accepting returns the parts to pre-fill the F01 split form (R9, FR-002, Q2 default; depends on T036)
- [X] T045 [US1] Implement refund suggestions in `backend/pfm/categorisation/application/engine.py` using only the payee's earlier posted debits (Q14 default; depends on T037)
- [X] T046 [US1] Register the category in-use check for rules in `backend/pfm/categorisation/apps.py` so F01 refuses to deactivate a category an enabled rule uses and lists the rules; test in `backend/tests/integration/categorisation/test_category_in_use.py` (spec edge case "Category deactivated"; analysis C7)
- [X] T047 [P] [US1] Build the rules list and the rule editor (conditions, result, "Automatic" explanation text) in `frontend/src/app/rules/page.tsx` and `frontend/src/components/rules/RuleEditor.tsx` using inventory components only (R24)
- [X] T048 [P] [US1] Build the starter rules view with on/off switches in `frontend/src/app/settings/categorisation/page.tsx` and `frontend/src/components/rules/StarterRules.tsx`
- [X] T049 [P] [US1] Show "Automatic · rule name · confidence" versus "You chose" on entries in `frontend/src/components/entries/CategoryProvenance.tsx` with icon and text, never colour alone; Vitest tests for every state
- [X] T050 [US1] Write the accuracy report command `f05_accuracy_report` in `backend/pfm/categorisation/infrastructure/management/commands/f05_accuracy_report.py` printing the automatic share and the unchanged share for SC-001 and SC-002 (Q13), with a test in `backend/tests/acceptance/f05/test_sc001_sc002_report.py`

**Checkpoint**: US1 works alone. Run quickstart scenario 1.

---

## Phase 4: User Story 2 — Triage what is left, fast (Priority: P1)

**Goal**: decide uncategorised and suggested lines in under 3 seconds each, with bulk actions.

**Independent Test**: quickstart scenario 2: 100 items, median decision under 3 seconds, 20 lines of one
payee in one action, transfer handoff, uncategorised total included in totals.

### Tests for User Story 2

- [X] T051 [P] [US2] Contract tests for `/triage/summary`, `/triage/items`, `/triage/decisions`, `/triage/bulk-preview` and `/triage/bulk-apply` in `backend/tests/contract/test_f05_contract.py`
- [X] T052 [P] [US2] Integration tests: decisions write F01 tag versions with audit and no entry change; locked-period items are read-only; undo restores the previous category as a new version; decision requests are idempotent; stale preview token returns `409 impact_changed`; cap of 2,000 lines in `backend/tests/integration/categorisation/test_triage.py`
- [X] T053 [P] [US2] Acceptance tests for the US2 scenarios (type-ahead choices include parent paths, split hand-off, transfer hand-off, summary count and total) in `backend/tests/acceptance/f05/test_us2_triage.py`
- [X] T054 [P] [US2] Performance test: decision p95 under 150 ms, `GET /triage/items` p95 under 300 ms, bulk apply of 2,000 lines under 5 s on the generated 50,000-entry ledger, with an explain-plan guard on the index from T012, in `backend/tests/performance/f05/test_triage_perf.py` (run with an explicit timeout and report estimate and actual)
- [X] T055 [P] [US2] Frontend tests for `TriageCard` in all eight states (default, hover, focus-visible, active, disabled/locked, loading, error, empty) and the keyboard flow in `frontend/tests/unit/triage/TriageCard.test.tsx`

### Implementation for User Story 2

- [X] T056 [US2] Implement the triage read model in `backend/pfm/categorisation/application/triage.py`: lines from the ledger review list joined to `Suggestion` rows, sort modes, ranked choices (payee history then overall use, at most five), same-payee count, locked and error states, month summary including uncategorised total (R8, FR-008, FR-009)
- [X] T057 [US2] Implement decisions in `backend/pfm/categorisation/application/triage.py`: accept suggestion, set category, mark transfer through `accounts.application.mark_line_as_transfer`, undo; all through the single F01 write path; members one line at a time (Q5, FR-010). When a tag is written by any other path, mark the line's pending suggestions `superseded` (`data-model.md Suggestion.state`)
- [X] T058 [US2] Implement bulk selectors, `RuleApplicationPreview` creation with the impact token hash (`data-model.md RuleApplicationPreview.line_set_hash`) and bulk apply in one transaction chunked by 500 inside it, owner only, locked lines listed and left unchanged, in `backend/pfm/categorisation/application/triage.py` (R7, R8, FR-011)
- [X] T059 [US2] Implement the serializers, views and URLs for the triage endpoints in `backend/pfm/categorisation/api/` matching the contract
- [X] T060 [US2] Build the `TriageCard` component in `frontend/src/components/triage/TriageCard.tsx` composing Card, Combobox, Badge and Button, with the keyboard model (`Enter`, type-ahead, `S`, `T`, `K`, `Z`), shortcut help popover, optimistic save with a 5-second undo and next-page prefetch when 10 items remain (R8, R24)
- [X] T061 [US2] Build the `/triage` page with the month summary, "all from this payee" bulk action and preview dialog, split hand-off to the F01 split form and the empty state in `frontend/src/app/triage/page.tsx`
- [ ] T062 [P] [US2] Playwright test of the timed keyboard flow over 100 items with axe in light and dark mode in `frontend/tests/e2e/f05/triage.spec.ts` (SC-003, SC-004)
- [X] T063 [P] [US2] Show the labelled uncategorised row in the F01 category totals view in `frontend/src/components/reports/CategoryTotals.tsx` (FR-009, SC-009). F05 owns only these totals and the budgets overview; later features that show spending totals must reuse the same labelled uncategorised row (SC-009)

**Checkpoint**: US1 and US2 together deliver the categorise-fast loop. Run quickstart scenario 2.

---

## Phase 5: User Story 3 — The system learns from corrections (Priority: P1)

**Goal**: corrections become proposed rules the owner accepts; rules can be applied to the past safely;
payees can be linked.

**Independent Test**: quickstart scenario 3.

### Tests for User Story 3

- [X] T064 [P] [US3] Contract tests for `/categorisation/rule-proposals` (and accept, dismiss), `/categorisation/rules/order`, `/categorisation/rules/{ruleId}/apply-preview`, `/categorisation/rules/{ruleId}/apply`, `/payees`, `/payees/{payeeId}`, `/payees/{payeeId}/merge` and `/payees/merges/{mergeId}/undo` in `backend/tests/contract/test_f05_contract.py`
- [X] T065 [P] [US3] Unit and property tests for learning in `backend/tests/unit/categorisation/test_learning.py`: consistent history proposes a learned rule, conflicting history proposes none automatically and offers an amount-conditioned rule when the bands do not overlap or a majority rule with the conflict flag, which caps confidence at medium (FR-015, R7)
- [X] T066 [P] [US3] Integration tests: `CategoryTagged` creates a `Correction` only for owner or member tags that replace an earlier tag or Uncategorised; accepting a proposal creates a learned rule linked to the correction; apply-to-past adds tag versions with audit and skips locked periods; rule edits do not change past tags in `backend/tests/integration/categorisation/test_learning_flow.py`
- [X] T067 [P] [US3] Integration tests for payee merge and unmerge: aliases and `EntryPayee` rows move and are restored, rules naming the merged payee keep working in `backend/tests/integration/categorisation/test_payee_merge.py`
- [X] T068 [P] [US3] Acceptance tests for the US3 scenarios in `backend/tests/acceptance/f05/test_us3_learning.py`
- [ ] T069 [P] [US3] Vitest tests for `LearnRulePrompt`, `ApplyPreviewDialog`, `RuleOrder`, the proposals screen and the payee screen (all eight states) and the Playwright axe scan in light and dark mode in `frontend/tests/unit/rules/` (Principles IX and XII; analysis C3)

### Implementation for User Story 3

- [X] T070 [US3] Implement the learning domain (history evaluation, proposal and alternatives, conflict flag) in `backend/pfm/categorisation/domain/learning.py`
- [X] T071 [US3] Subscribe to `CategoryTagged` in `backend/pfm/categorisation/apps.py` and implement the handler, proposal creation, accept (with optional edits) and dismiss (`data-model.md RuleProposal.state` transitions) with a 90-day expiry task in `backend/pfm/categorisation/application/learning.py` (R7, FR-013)
- [X] T072 [US3] Implement apply-to-past preview and apply (impact token echo, 2,000-line cap, locked lines listed, usage count updated, one transaction; `data-model.md RuleApplicationPreview.expires_at` of 15 minutes and single use) in `backend/pfm/categorisation/application/learning.py` (FR-014)
- [X] T073 [US3] Implement rule reordering (pinned ranks, `data-model.md CategorisationRule.pinned_rank` unique per tenant) and its audit in `backend/pfm/categorisation/application/rules.py` (FR-016, Q3)
- [X] T074 [US3] Implement assistant proposals: create `RuleProposal` rows with source `assistant` through the same endpoint with the `categorisation.propose` scope, audited with channel `assistant`; the accept path is shared with learned rules, and nothing takes effect before the owner accepts (R11, FR-007b, Q9)
- [X] T075 [US3] Implement payee list, rename, person marking and linking, merge and unmerge with `PayeeMerge` records (`data-model.md PayeeMerge.moved_aliases`, `data-model.md Payee.is_person`, `data-model.md Payee.person_id`) and audit in `backend/pfm/categorisation/application/payees.py` (FR-017)
- [X] T076 [US3] Implement serializers, views and URLs for the US3 endpoints in `backend/pfm/categorisation/api/`
- [X] T077 [P] [US3] Build the learning prompt ("Always use this for this payee"), the apply-to-past preview dialog and the proposals screen in `frontend/src/components/rules/LearnRulePrompt.tsx`, `frontend/src/components/rules/ApplyPreviewDialog.tsx` and `frontend/src/app/rules/proposals/page.tsx`
- [X] T078 [P] [US3] Build the rule ordering control and the payee linking screen in `frontend/src/components/rules/RuleOrder.tsx` and `frontend/src/app/rules/payees/page.tsx`
- [ ] T079 [P] [US3] Playwright test: correct a line, accept the rule, import the payee again, apply to the past, with axe, in `frontend/tests/e2e/f05/learning.spec.ts`

**Checkpoint**: the P1 categorisation loop is complete (US1–US3). Run quickstart scenario 3.

---

## Phase 6: User Story 4 — Set budgets and see budget versus actual (Priority: P1)

**Goal**: monthly and annual budgets, household and personal, with exact budget-versus-actual figures,
roll-ups and unbudgeted spending, proposals for new periods, rollover and a period-end summary.

**Independent Test**: quickstart scenarios 4 and 5.

### Tests for User Story 4

- [X] T080 [P] [US4] Contract tests for `/budgets`, `/budgets/{budgetId}`, `/budgets/overview`, `/budgets/{budgetId}/transactions`, `/budgets/proposals`, `/budgets/bulk`, `/budgets/rollover`, `/budgets/period-summary` and `/budgets/period-summary/acknowledge` in `backend/tests/contract/test_f05_contract.py`
- [X] T081 [P] [US4] Unit and property tests for budget domain code in `backend/tests/unit/budgets/` and `backend/tests/property/budgets/`: period start rules for month, financial year and calendar year; roll-up equals the sum of leaf actuals; `unallocated + allocated = parent`; member shares across all members of an account sum to the household actual to the paisa; rollover chain with gaps resetting the carry; negative carry when overspent; drafts from copy and averages round half up
- [X] T082 [P] [US4] Oracle acceptance tests: budget-versus-actual figures equal hand-computed values to the paisa for roll-ups, refunds and exclusions (SC-005), and changing a budget never changes an actual, in `backend/tests/acceptance/f05/test_us4_budgets.py`
- [X] T083 [P] [US4] Isolation and permission tests: members create only their own personal budgets, household budgets stay hidden until shared, drill-down shows only visible lines, in `backend/tests/isolation/test_f05_isolation.py` (budgets section)
- [X] T084 [P] [US4] Performance test: budgets overview over 12 months on 50,000 entries under 1 s in `backend/tests/performance/f05/test_budgets_perf.py`
- [X] T085 [P] [US4] Frontend tests for `BudgetMeter` in all eight states in `frontend/tests/unit/budgets/BudgetMeter.test.tsx`
- [X] T086 [P] [US4] Vitest tests for the budgets pages, `NewPeriodDialog`, `RolloverSettings` and `PeriodSummaryCard` (all eight states) in `frontend/tests/unit/budgets/` (Principles IX and XII; analysis C3)

### Implementation for User Story 4

- [X] T087 [US4] Create the budgets models and migration with RLS in `backend/pfm/budgets/infrastructure/models.py`: `Budget` (constraints on `data-model.md Budget.period_start`, `.amount`, `.warn_percent`, `.over_percent`; uniqueness across `Budget.scope`, `.owner_person_id`, `.category_id`, `.period_kind`, `.period_start`), `RolloverRule` (append-only, `data-model.md RolloverRule.effective_from_period`), `BudgetAlert`, `BudgetAlertState` (`data-model.md BudgetAlertState.state`), `PeriodSummaryAck`; also cite `data-model.md Budget.kind`, `data-model.md Budget.shared_with_members`, `data-model.md Budget.currency`, `data-model.md BudgetAlert.threshold`
- [X] T088 [P] [US4] Implement period arithmetic and the roll-up in `backend/pfm/budgets/domain/periods.py` and `backend/pfm/budgets/domain/rollup.py` (R12, R13)
- [X] T089 [P] [US4] Implement the member share calculation in `backend/pfm/budgets/domain/shares.py` using `pfm.common.allocation` largest-remainder rounding (R13, FR-018a)
- [X] T090 [P] [US4] Implement the rollover chain in `backend/pfm/budgets/domain/rollover.py` (R14)
- [X] T091 [US4] Implement budget CRUD with audit (before and after), the one-budget-per-key rule, personal-versus-household permissions and sharing in `backend/pfm/budgets/application/budgets.py`; register the category in-use check from T015 in `backend/pfm/budgets/apps.py` (FR-018, FR-018a, FR-025)
- [X] T092 [US4] Implement the overview use case in `backend/pfm/budgets/application/overview.py`: one `category_actuals` call, roll-ups, unallocated, annual year-to-date and monthly series, unbudgeted and uncategorised rows, member visibility and hidden household totals (FR-019 to FR-023). Depends on T012. Income-target budgets use income actuals (FR-018)
- [X] T093 [US4] Implement budget drill-down transactions and the single-budget figures in `backend/pfm/budgets/application/overview.py` (FR-023)
- [X] T094 [US4] Implement budget proposals (copy, 3 and 6 month averages) and bulk save in `backend/pfm/budgets/application/proposals.py` (R17, FR-024)
- [X] T095 [US4] Implement rollover settings read and change (applies from the next period, past periods keep the setting) and the period-end summary with acknowledgement in `backend/pfm/budgets/application/rollover.py` and `summary.py` (`data-model.md RolloverRule.mode`; R14, R15, FR-025a, FR-025b; Q10 default)
- [X] T096 [US4] Implement serializers, views and URLs for the US4 endpoints in `backend/pfm/budgets/api/`
- [X] T097 [P] [US4] Build the `BudgetMeter` component in `frontend/src/components/budgets/BudgetMeter.tsx` (plan versus actual distinct by shape and label, remaining text, over-budget state by icon and word) (R24)
- [X] T098 [US4] Build the `/budgets` overview and `/budgets/[id]` detail pages with the Plan and Actual labels, scope switcher, drill-down to transactions and the unbudgeted and uncategorised rows in `frontend/src/app/budgets/`
- [X] T099 [P] [US4] Build the new-period flow ("Copy from last month", "3-month average" as labelled suggestions), rollover settings and the period-end summary in `frontend/src/components/budgets/NewPeriodDialog.tsx`, `RolloverSettings.tsx` and `PeriodSummaryCard.tsx`
- [ ] T100 [P] [US4] Playwright test: set budgets, post spending, see figures and drill-down, with axe in light and dark mode, in `frontend/tests/e2e/f05/budgets.spec.ts`

**Checkpoint**: the four P1 stories deliver the MVP. Run quickstart scenarios 4 and 5.

---

## Phase 7: User Story 5 — Be warned when spending runs ahead of budget (Priority: P2)

**Goal**: one in-app alert at 80% and one over budget, re-arming after a fall.

**Independent Test**: quickstart scenario 6.

### Tests for User Story 5

- [X] T101 [P] [US5] Contract tests for `/budget-alerts` and `/budget-alerts/{alertId}/seen` in `backend/tests/contract/test_f05_contract.py`
- [X] T102 [P] [US5] Unit and property tests for the alert state machine in `backend/tests/unit/budgets/test_alert_state.py` and `backend/tests/property/budgets/test_alert_properties.py`: fires once per crossing, re-arms below the threshold, no alert for past periods, per-category switch, changed thresholds
- [X] T103 [P] [US5] Acceptance tests for the US5 scenarios including the exact message text in `backend/tests/acceptance/f05/test_us5_alerts.py`
- [ ] T104 [P] [US5] Vitest tests for `AlertsBadge` and the alerts page (all eight states) and a Playwright axe scan in light and dark mode in `frontend/tests/unit/alerts/` and `frontend/tests/e2e/f05/alerts.spec.ts` (analysis C3)

### Implementation for User Story 5

- [X] T105 [US5] Implement the alert state machine in `backend/pfm/budgets/domain/alerts.py` (R16)
- [X] T106 [US5] Subscribe to `EntriesPosted` and `CategoryTagged` in `backend/pfm/budgets/apps.py`, implement the debounced per-tenant `evaluate_budget_alerts` task in `backend/pfm/budgets/infrastructure/tasks.py` and the evaluation use case in `backend/pfm/budgets/application/alerts.py`, publishing `BudgetThresholdCrossed` for F10 (`data-model.md BudgetAlertState.state`; R16, R21, FR-026, FR-027)
- [X] T107 [US5] Implement alert listing, seen and dismiss and the API in `backend/pfm/budgets/application/alerts.py` and `backend/pfm/budgets/api/`
- [X] T108 [P] [US5] Build the alerts badge in the topbar (merging budget and unusual-spending alerts client-side, Q7) and the alerts list in `frontend/src/components/alerts/AlertsBadge.tsx` and `frontend/src/app/alerts/page.tsx`

**Checkpoint**: run quickstart scenario 6.

---

## Phase 8: User Story 6 — Spot recurring payments (Priority: P2)

**Goal**: propose recurring payments with evidence and create F01 recurring items on accept.

**Independent Test**: quickstart scenario 7.

### Tests for User Story 6

- [X] T109 [P] [US6] Contract tests for `/recurring-proposals`, `/recurring-proposals/run`, accept and dismiss in `backend/tests/contract/test_f05_contract.py`
- [X] T110 [P] [US6] Unit and property tests for detection in `backend/tests/unit/insights/test_recurring.py`: weekly, monthly, quarterly and yearly bands, at least 3 occurrences, one missed month tolerated, stable versus varying amount classes, no proposal for chaotic gaps, next expected date, signature change for dismissed proposals (R18)
- [X] T111 [P] [US6] Acceptance tests with the planted series: at least 90% proposed and at most 1 in 10 false positives (SC-006) in `backend/tests/acceptance/f05/test_us6_recurring.py`
- [X] T112 [P] [US6] Integration tests: accept creates the F01 item and links the past payments as fulfilled; dismiss suppresses re-proposal in `backend/tests/integration/insights/test_recurring_flow.py`
- [ ] T113 [P] [US6] Vitest tests for `RecurringProposals` and the Insights page (all eight states) and a Playwright axe scan in `frontend/tests/unit/insights/` and `frontend/tests/e2e/f05/insights.spec.ts` (analysis C3)

### Implementation for User Story 6

- [X] T114 [US6] Create the insights models and migration with RLS in `backend/pfm/insights/infrastructure/models.py`: `RecurringProposal` (`data-model.md RecurringProposal.frequency`, `.amount_class`, `.signature`), `SpendingAlert`, `SpendingAlertEntry`, `AlertSuppression`, `InsightSettings` (cite `data-model.md SpendingAlert.type`, `data-model.md SpendingAlert.state`, `data-model.md SpendingAlert.pattern_key`, `data-model.md AlertSuppression.pattern_key`, `data-model.md AlertSuppression.amount_min`, and the defaults `data-model.md InsightSettings.new_payee_threshold`, `data-model.md InsightSettings.duplicate_window_hours`, `data-model.md InsightSettings.category_band_percent`, `data-model.md InsightSettings.category_band_floor`, `data-model.md InsightSettings.fee_band_percent`, `data-model.md InsightSettings.min_history_months`, `data-model.md InsightSettings.detectors_enabled`)
- [X] T115 [US6] Implement detection as a pure function in `backend/pfm/insights/domain/recurring.py` (R18)
- [X] T116 [US6] Implement the detection use case, nightly and after-import tasks, accept (through the F01 recurring-item function and `link_past_occurrences`) and dismiss in `backend/pfm/insights/application/recurring.py` and `backend/pfm/insights/infrastructure/tasks.py` (FR-028, FR-029; Q11 default)
- [X] T117 [US6] Implement serializers, views and URLs for the recurring endpoints in `backend/pfm/insights/api/`
- [X] T118 [P] [US6] Build the Recurring tab with evidence list, accept and dismiss in `frontend/src/app/insights/page.tsx` and `frontend/src/components/insights/RecurringProposals.tsx`

**Checkpoint**: run quickstart scenario 7.

---

## Phase 9: User Story 7 — Flag unusual spending (Priority: P2)

**Goal**: four explained detectors with history guards, dismiss and "expected" suppression.

**Independent Test**: quickstart scenario 8.

### Tests for User Story 7

- [X] T119 [P] [US7] Contract tests for `/spending-alerts`, dismiss, expected and `/insights/settings` in `backend/tests/contract/test_f05_contract.py`
- [X] T120 [P] [US7] Unit and property tests for the four detectors in `backend/tests/unit/insights/test_detectors.py`: thresholds and bands, 90-day history and 35-day recency guards for new-payee, same payee and amount and account within 24 hours, transfers excluded, three-month history guard for category and fee checks, a second alert never raised for the same case (R19)
- [X] T121 [P] [US7] Acceptance tests: every planted case alerts exactly once and normal history raises fewer than 3 alerts a month (SC-007) in `backend/tests/acceptance/f05/test_us7_unusual.py`
- [X] T122 [P] [US7] Integration tests for "expected" suppression keys per type (Q6 default), dismiss, and threshold changes in `backend/tests/integration/insights/test_spending_alerts.py`
- [ ] T123 [P] [US7] Vitest tests for `SpendingAlerts` and the thresholds settings (all eight states) and a Playwright axe scan in `frontend/tests/unit/insights/` and `frontend/tests/e2e/f05/insights.spec.ts` (analysis C3)

### Implementation for User Story 7

- [X] T124 [US7] Implement the detectors in `backend/pfm/insights/domain/detectors.py` (R19)
- [X] T125 [US7] Implement the evaluation use cases, subscriptions to `EntriesPosted`, the nightly month-to-date task, suppression and the `UnusualSpendingRaised` event in `backend/pfm/insights/application/spending_alerts.py` and `backend/pfm/insights/infrastructure/tasks.py` (`data-model.md SpendingAlert.state`; FR-030 to FR-032, R21)
- [X] T126 [US7] Implement settings read and change with audit in `backend/pfm/insights/application/settings.py` and the serializers, views and URLs in `backend/pfm/insights/api/`
- [X] T127 [P] [US7] Build the Unusual spending tab (explained alert cards with rule text and figures, Dismiss, Mark expected) and the thresholds settings in `frontend/src/components/insights/SpendingAlerts.tsx` and `frontend/src/app/settings/categorisation/insights.tsx`

**Checkpoint**: run quickstart scenario 8.

---

## Phase 10: User Story 8 — See where UPI money goes (Priority: P3)

**Goal**: UPI outflow and inflow by payee, UPI ID, category and account, people apart from merchants.

**Independent Test**: quickstart scenario 9.

### Tests for User Story 8

- [X] T128 [P] [US8] Contract tests for `/upi/summary`, `/upi/breakdown` and `/upi/transactions` in `backend/tests/contract/test_f05_contract.py`
- [X] T129 [P] [US8] Unit and property tests for UPI aggregation in `backend/tests/unit/insights/test_upi.py`: totals equal the sum of UPI-marked lines in every breakdown, own-account transfers excluded and listed apart, people separated from merchants, member visibility filter
- [X] T130 [P] [US8] Acceptance and performance tests (month view under 500 ms) in `backend/tests/acceptance/f05/test_us8_upi.py` and `backend/tests/performance/f05/test_upi_perf.py`
- [ ] T131 [P] [US8] Vitest tests for `UpiBreakdown` and the UPI page (all eight states) and a Playwright axe scan in `frontend/tests/unit/insights/` and `frontend/tests/e2e/f05/upi.spec.ts` (analysis C3)

### Implementation for User Story 8

- [X] T132 [US8] Implement UPI aggregation in `backend/pfm/insights/domain/upi.py` and the use cases (filter `EntryPayee` by period, chunked `entry_cash_flow`, group by payee, VPA, category and account) in `backend/pfm/insights/application/upi.py` (R20, FR-033, FR-034)
- [X] T133 [US8] Implement serializers, views and URLs for the UPI endpoints in `backend/pfm/insights/api/`
- [X] T134 [P] [US8] Build the `/upi` page with the summary, top payees, breakdown tabs and people versus merchants split in `frontend/src/app/upi/page.tsx` and `frontend/src/components/insights/UpiBreakdown.tsx`

**Checkpoint**: run quickstart scenario 9.

---

## Phase 11: Optional AI suggestions (cross-cutting, FR-007a)

**Purpose**: the opt-in provider path. It spans the engine and settings, so it has its own phase and
does not block any story.

- [X] T135 [P] Write unit and property tests for redaction in `backend/tests/unit/categorisation/test_redact.py` and `backend/tests/property/categorisation/test_redact_properties.py`: the output never holds five or more consecutive digits, e-mail addresses or phone numbers; a VPA local part is reduced to two characters (R10)
- [X] T136 [P] Write integration tests: no key means no network call (network blocked in the test), one request per distinct payee, replies outside the category list are discarded, results are low-confidence suggestions never applied, the daily cap is respected, every call is audited without the redacted text, the key is never returned by any endpoint or schema, in `backend/tests/integration/categorisation/test_ai_suggester.py`
- [X] T137 [P] Vitest tests for `AiProviderCard` (all eight states; the key field is write-only and never re-displayed) in `frontend/tests/unit/settings/AiProviderCard.test.tsx` (analysis C3)
- [X] T138 Implement `backend/pfm/categorisation/domain/redact.py` (depends on T135)
- [X] T139 Create the `AiProviderCredential` model (key ciphertext only, `data-model.md AiProviderCredential.key_ciphertext`, `data-model.md AiProviderCredential.provider`, `data-model.md AiProviderCredential.daily_group_cap`, `data-model.md AiProviderCredential.enabled`) and migration, and implement the `CategorySuggester` port, the grouping and cap logic in `backend/pfm/categorisation/application/ai.py`
- [X] T140 Implement the Anthropic adapter in `backend/pfm/categorisation/infrastructure/ai_provider.py` and the `suggest_with_ai` task in `backend/pfm/categorisation/infrastructure/tasks.py` (Q8 default)
- [X] T141 Implement `/categorisation/ai-provider` (status, save with recent re-authentication, revoke) in `backend/pfm/categorisation/api/` and a contract test that scans every schema for any field able to carry the key
- [X] T142 [P] Build the AI provider settings card (off by default, "Your key, your data" explanation, revoke) in `frontend/src/components/settings/AiProviderCard.tsx`

---

## Phase 12: Polish & Cross-Cutting Concerns

- [X] T143 [P] Run and complete the isolation suite for every F05 endpoint (cross-household and cross-member) in `backend/tests/isolation/test_f05_isolation.py` (SC-010)
- [X] T144 [P] Write the immutability and audit test (quickstart 12): no posted entry or line changed, every category change is a tag version with an audit record, no ledger entry posted by a category change (SC-008) in `backend/tests/acceptance/f05/test_sc008_immutability.py`
- [X] T145 [P] Write the acceptance report test that prints SC-001 to SC-010 with measured values in `backend/tests/acceptance/f05/test_success_criteria_report.py`
- [X] T146 [P] Add the rule-evaluation performance test (under 1 ms per line with 500 rules; 300 lines in under 5 s) in `backend/tests/performance/f05/test_engine_perf.py`
- [X] T147 [P] Add `BudgetMeter` and `TriageCard` to `design-system/components.md` with all eight states (plan: "Changes to other modules" item 5)
- [X] T148 [P] Update `docs/architecture.md` with the three modules and the event flow; list `GET /budgets/period-summary` and the events `BudgetThresholdCrossed` and `UnusualSpendingRaised` as F05 outputs in the "Changes to other modules" note of `specs/005-categorisation-budgets/plan.md` for F08 and F10 to pick up (no edits to other features' files)
- [ ] T149 Verify the import-linter contracts and the OpenAPI diff are clean, and the 100% line and branch coverage gate holds for backend and frontend; fix any gap
- [ ] T150 Run quickstart.md scenarios 1–12 end to end with explicit timeouts and record estimates against actual times

---

## Dependencies & Execution Order

### Phase dependencies

- **Phase 1 (Setup)**: no dependencies.
- **Phase 2 (Foundational)**: after Phase 1; blocks every story. Inside it, T007→T008, T011→T012, T018→T019, T023 and T024→T025, T020→T021 and the pipeline T027–T030 follow the models and the engine.
- **US1 (Phase 3)** needs Phase 2. **US2 (Phase 4)** needs US1's engine outputs (suggestions) and T013. **US3 (Phase 5)** needs US2's bulk preview (T058) and T008.
- **US4 (Phase 6)** needs T012, T016 and T015 only, so it can run in parallel with US1–US3 once Phase 2 is done.
- **US5 (Phase 7)** needs US4 and T008. **US6 and US7 (Phases 8 and 9)** need Phase 2 and T114; US7 also reads US6's models. **US8 (Phase 10)** needs T012 and the payee resolver (T027).
- **Phase 11 (AI)** needs the engine (T029) and the suggestion table; it can wait until after the MVP.
- **Phase 12** needs the stories it measures.

### Parallel opportunities

- Phase 1: T002–T006 together.
- Phase 2: the F01 and F02 changes (T007–T017) are independent of the categorisation tables (T018–T026).
- After Phase 2, one stream takes US1 → US2 → US3 and another takes US4 → US5; a third takes US6 → US7 → US8.
- Within a story, every `[P]` test task can run together; frontend tasks run in parallel with backend tasks once the contract exists.

### Story independence and checkpoints

Each story ends with a quickstart scenario that can be run alone. US1 alone gives automatic categorisation;
US4 alone gives budgets over manually categorised data; US6 to US8 add insight without changing the others.

---

## Implementation Strategy

### MVP first

1. Phase 1 and Phase 2.
2. US1 (automatic categorisation), then US2 (triage) and US3 (learning): the categorise-fast loop that makes
   the 30-minute monthly close possible.
3. US4 (budgets with rollover and period summary) in parallel on a second stream.
4. Stop and validate with quickstart scenarios 1 to 5 and the accuracy and oracle tests. This is the MVP: all
   four P1 stories.

### Incremental delivery

5. US5 (budget alerts), US6 (recurring) and US7 (unusual spending), in that order of value.
6. US8 (UPI views).
7. Phase 11 (optional AI), only when the owner wants it.
8. Phase 12 polish and the full acceptance report.

### Notes

- Tag writes always go through F01's `assign`; never add a second write path (R23).
- Q2–Q14 are resolved in plan.md (owner decision 2 Dec 2026: accept plan default); Q1 is still open and
  the Q1 fallback adapter is built. The task that depends
  on one names it (T022 and Q1, T058 and Q5, T073 and Q3, T074 and Q9, T095 and Q10, T116 and Q11, T122 and
  Q6, T140 and Q8, T019 and Q12, T050 and Q13).
- Commit after each task or logical group, using the repository owner's git identity only.
