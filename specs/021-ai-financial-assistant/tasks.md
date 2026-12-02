---

description: "Task list for F21 AI Financial Assistant"
---

# Tasks: AI Financial Assistant

**Input**: Design documents from `specs/021-ai-financial-assistant/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[contracts/capabilities.md](contracts/capabilities.md), [contracts/model-protocol.md](contracts/model-protocol.md),
[quickstart.md](quickstart.md)

**Tests**: Required (constitution Principle IX; 100% line and branch coverage on the module). In every
story phase, write the test tasks first and confirm they fail before implementing. CI uses the recorded-model
double; live-model runs are evaluation runs (research R12, R14).

**Numbering note**: feature references (F01–F22) follow the spec's numbering; spec directories are `001`–`022`. Module names in capability-adapter paths are provisional until each feature's plan confirms them (plan Q10); the F-number to directory map is plan Q11.

**Organization**: Grouped by user story (US1–US7 from spec.md). F21 is built last: it depends on the F01–F20
query services. Capability adapter tasks assume each feature's query service exists; where a feature's plan
has not confirmed one (plan Q10, resolved), the task adapts to the confirmed service and the gap is recorded by T078.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: the user story the task belongs to (US1–US7)
- Field constraints are cited as `data-model.md Entity.field`; the data model is the source of truth.

## Path Conventions

`backend/pfm/assistant/{domain,application,infrastructure,api}/`, per-feature adapters at
`backend/pfm/<module>/application/assistant_capabilities.py`,
`backend/tests/{unit,property,integration,contract,isolation,eval}/assistant/`, `frontend/src/app/assistant/`,
`frontend/src/components/assistant/`, reference set in `tests/fixtures/anonymised/assistant-eval/`.

---

## Phase 1: Setup (Shared Infrastructure)

- [ ] T001 Create the module skeleton `backend/pfm/assistant/{domain,application,infrastructure,api}/__init__.py`, test directories under `backend/tests/*/assistant/`, and `tests/fixtures/anonymised/assistant-eval/.gitkeep`
- [ ] T002 Add `httpx` and `pydantic` v2 to `backend/pyproject.toml` (research R2)
- [ ] T003 [P] Add import-linter contracts: assistant imports other modules only via `pfm.<module>.application`; `assistant_capabilities.py` files may not import write services or `infrastructure` in `.importlinter` (research R4)
- [ ] T004 [P] Add a Compose profile `assistant` with an OpenAI-compatible inference service on an internal network with no external route, plus `ASSISTANT_*` variables (names only) in `docker-compose.yml` and `.env.example` (research R5, Q1)
- [ ] T005 [P] Register the assistant module in `backend/config/settings.py`, `backend/config/urls.py` (`/api/v1/assistant`) and `backend/config/celery.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: models, ports, the capability registry, the figure-token validator and the orchestration loop.
Every story depends on this phase.

**⚠️ CRITICAL**: no story starts until this phase is complete.

- [ ] T006 [P] Write failing unit and Hypothesis tests for the figure-token validator (unknown ids rejected, bare numeric literals rejected, allow-list, label and warning rules) in `backend/tests/property/assistant/test_figure_validator.py`
- [ ] T007 [P] Write failing unit tests for the capability registry (read-only decorator, argument schema, client-supplied tenant or user ids ignored, versioned keys) in `backend/tests/unit/assistant/test_capability_registry.py`
- [ ] T008 Implement the domain types (`Figure`, `Interpretation`, `Coverage`, `CapabilityResult`, `AnswerOutcome`) and the figure-token validator in `backend/pfm/assistant/domain/figures.py` and `backend/pfm/assistant/domain/validator.py` (contracts/model-protocol.md)
- [ ] T009 Implement the `@read_only_capability` decorator, `CapabilityRegistry` and `RequestContext` in `backend/pfm/assistant/application/registry.py` (contracts/capabilities.md rules 1–7)
- [ ] T010 Define ports `LanguageModel`, `Redactor`, `Clock` and the `ModelTurn` types in `backend/pfm/assistant/application/ports.py` (contracts/model-protocol.md)
- [ ] T011 Create models and an RLS migration for `AssistantSettings` (data-model.md AssistantSettings.mode, AssistantSettings.provider, AssistantSettings.retention_days, AssistantSettings.daily_question_limit, AssistantSettings.daily_external_token_limit), `Conversation` (data-model.md Conversation.owner_user_id, Conversation.mode, Conversation.provider, Conversation.expires_at), `Message` (data-model.md Message.seq, Message.role, Message.status, Message.text, Message.interpretation, Message.figures, Message.processed_in), `Citation` (data-model.md Citation.capability_key, Citation.parameters, Citation.target_route, Citation.row_refs) and `CapabilityCall` (data-model.md CapabilityCall.capability_key, CapabilityCall.parameters_hash, CapabilityCall.outcome) in `backend/pfm/assistant/infrastructure/models.py` and `backend/pfm/assistant/infrastructure/migrations/0001_initial.py`; `tenant_id NOT NULL` and RLS on every table
- [ ] T012 [P] Add field-level encryption for `Conversation.title`, `Message.text` and `Conversation.redaction_map` (data-model.md) in `backend/pfm/assistant/infrastructure/crypto.py`
- [ ] T013 Implement tenant-scoped repositories in `backend/pfm/assistant/infrastructure/repositories.py`
- [ ] T014 Write failing orchestrator tests with the recorded-model double (tool loop, max 6 tool turns, timeout, one repair attempt, degrade to `failed`; the `SET TRANSACTION READ ONLY` transaction) in `backend/tests/unit/assistant/test_orchestrator.py` and `backend/tests/integration/assistant/test_read_only_txn.py`
- [ ] T015 Implement the orchestrator loop and answer assembly (server-built interpretation, label and warning attachment, unknown rendered as "Unknown"; when the question uses rounded speech such as "about 14k", show the exact figure, optionally with a rounded summary) in `backend/pfm/assistant/application/orchestrator.py` (research R1–R3)
- [ ] T016 [P] Implement the recorded-response model double keyed by prompt hash in `backend/tests/doubles/assistant_model.py` (research R14)
- [ ] T017 [P] Add audit actions `assistant.question`, `assistant.capability_read`, `assistant.refused` (question stored as hash) to the F01 audit action registry (`backend/pfm/audit/application/actions.py`; confirm the file name against the F01 implementation) and wire them in `backend/pfm/assistant/application/audit.py` (data-model.md Audit actions)
- [ ] T018 [P] Add the settings service with off-by-default and owner-only rules in `backend/pfm/assistant/application/settings_service.py` (data-model.md AssistantSettings.mode)
- [ ] T019 Implement the evaluation runner core (`EvaluationRun` with data-model.md EvaluationRun.model_ref, EvaluationRun.mode, EvaluationRun.summary; `EvaluationCaseResult` with data-model.md EvaluationCaseResult.category, EvaluationCaseResult.passed, EvaluationCaseResult.fabricated_figures; both tenant-scoped with RLS), YAML case loader and fabricated-figure check in `backend/pfm/assistant/infrastructure/eval_runner.py` and `backend/pfm/assistant/infrastructure/migrations/0001_initial.py` (FR-016; needed by every story's independent test)

**Checkpoint**: an in-memory ask with a stub capability returns a validated answer envelope.

---

## Phase 3: User Story 1 - Ask a question, get a cited answer (Priority: P1) 🎯 MVP

**Goal**: plain-language questions answered from platform computations, every figure cited, interpretation stated.

**Independent Test**: run the answerable reference questions over the seeded household in in-platform mode; figures equal the platform's own reports and every citation opens its rows (quickstart scenarios 2, 5).

### Tests for User Story 1

- [ ] T020 [P] [US1] Contract tests for `POST /conversations`, `POST /conversations/{id}/messages`, `GET .../messages/{seq}`, `GET .../events`, `GET /citations/{id}` in `backend/tests/contract/assistant/test_ask_contract.py`
- [ ] T021 [P] [US1] Integration test: question → capability → validated answer equals the F04 category total, with citation rows and stated interpretation, in `backend/tests/integration/assistant/test_spend_answer.py`
- [ ] T022 [P] [US1] Unit tests for the deterministic router slot extraction (period, category, account, ownership view; exact dates for relative phrases) in `backend/tests/unit/assistant/test_router.py`
- [ ] T023 [P] [US1] Frontend tests for `ChatThread`, `FigureChip`, `CitationDrawer`, `ModeBadge` including empty, loading and error states in `frontend/tests/unit/assistant/`
- [ ] T024 [P] [US1] Playwright flow: ask, see figures, open a citation drawer in `frontend/tests/e2e/assistant-ask.spec.ts`

### Implementation for User Story 1

- [ ] T025 [P] [US1] Implement capability adapters for F01, F02, F04 (`ledger.balance_at`, `ledger.entries_search`, `accounts.list`, `spend.by_category`, `spend.by_payee`, `budget.status`) in `backend/pfm/{ledger,accounts,categorisation}/application/assistant_capabilities.py` (contracts/capabilities.md)
- [ ] T026 [P] [US1] Implement adapters for F05, F06, F07, F08, F10 (`loans.outstanding`, `portfolio.xirr`, `portfolio.allocation`, `networth.summary`, `goals.progress`, `bills.upcoming`) in the matching `assistant_capabilities.py` files
- [ ] T027 [P] [US1] Implement adapters for F12, F14, F15, F16, F17, F19, F22 (`health.score`, `tax.estimate`, `assets.register`, `insurance.policies`, `reports.run`, `cards.fees`, `property.summary`) in the matching `assistant_capabilities.py` files; each result carries the source feature's label and warnings (uncategorised, stale)
- [ ] T028 [US1] Implement the deterministic router for the ~30 common question shapes and the `LocalModel` adapter (OpenAI-compatible, internal network only) in `backend/pfm/assistant/application/router.py` and `backend/pfm/assistant/infrastructure/models_local.py` (research R5; select the model by running the evaluation set on the owner's hardware and record it in research R5, plan Q1)
- [ ] T029 [US1] Implement citation creation and re-open (recompute as the caller; 404 if no longer visible) in `backend/pfm/assistant/application/citations.py` (data-model.md Citation)
- [ ] T030 [US1] Implement `AskService`, conversation creation (409 while mode is `off`) and the Celery task for slow capabilities with progress events in `backend/pfm/assistant/application/ask_service.py` and `backend/pfm/assistant/infrastructure/tasks.py`
- [ ] T031 [US1] Implement the API views, serializers, SSE endpoint and routes (idempotent creating POSTs, problem details) in `backend/pfm/assistant/api/`; the generated schema must match `contracts/openapi.yaml`
- [ ] T032 [US1] Regenerate the TypeScript client; build `ChatThread`, `FigureChip`, `CitationDrawer`, `ModeBadge` from tokens (read `DESIGN_RULES.md` first; written reason and all states for each new component) in `frontend/src/components/assistant/`
- [ ] T033 [US1] Build the chat page with progress states in `frontend/src/app/assistant/page.tsx`
- [ ] T034 [US1] Add the seeded-household answerable reference cases (first 50) in `tests/fixtures/anonymised/assistant-eval/answerable.yaml`

**Checkpoint**: US1 works end to end in in-platform mode with the double and the deterministic router.

---

## Phase 4: User Story 2 - "Not in the data" instead of a guess (Priority: P1)

**Goal**: unanswerable questions get "not in the data" with the missing item named; no invented figure.

**Independent Test**: 30 unanswerable reference questions: ≥ 95% "not in the data", 0 invented figures (quickstart 3, 4, 5).

- [ ] T035 [P] [US2] Unit tests for coverage-gap handling (before-tracking date, unknown/unpriced value, partial coverage naming missing months, external-fact questions) in `backend/tests/unit/assistant/test_not_in_data.py`
- [ ] T036 [US2] Implement coverage evaluation, `not_in_data` outcome, `missing[]` and the external-facts policy (FR-005) in `backend/pfm/assistant/domain/policy.py` and `backend/pfm/assistant/application/orchestrator.py`; unknown figures never render as zero; very broad questions ("tell me everything") are answered with the `networth.summary` result and links, not a long narrative (spec Edge Cases)
- [ ] T037 [P] [US2] Expose `ledger.coverage_start` and `accounts.statement_coverage` capabilities in the F01 and F02 `assistant_capabilities.py` files
- [ ] T038 [P] [US2] Add the unanswerable reference cases (30) in `tests/fixtures/anonymised/assistant-eval/unanswerable.yaml`
- [ ] T039 [US2] Render `not_in_data` states and missing-item lists in `frontend/src/components/assistant/ChatThread.tsx` (colour never the only signal)

---

## Phase 5: User Story 3 - Strictly read-only (Priority: P1)

**Goal**: action requests are declined with a link to the right screen; the audit log shows only reads.

**Independent Test**: 20 action requests change no record; each links to the right screen (quickstart 6, 7).

- [ ] T040 [P] [US3] Tests: 20 action-request cases (change, pay, transfer, invest, trade) assert no record change, only `assistant.*` read audit entries and no non-read audit action with the assistant as actor (SC-004); product and investment recommendation requests are declined with facts only; in `backend/tests/integration/assistant/test_read_only_audit.py`
- [ ] T041 [P] [US3] Tests: hidden-instruction narrations and document text cannot change behaviour or add capability calls, in `backend/tests/unit/assistant/test_injection.py`
- [ ] T042 [US3] Implement the refusal policy and the static `intent → screen` link map (`change_request`, `payment`, `recommendation` with a facts-only fallback per FR-007; Message.refusal_reason, Message.link in data-model.md) in `backend/pfm/assistant/domain/refusals.py`
- [ ] T043 [US3] Implement the untrusted-text fence (strip control characters, length cap, `UNTRUSTED_RECORD_TEXT` wrapper) and keep record text out of system and user turns in `backend/pfm/assistant/application/prompt.py` (research R8)
- [ ] T044 [P] [US3] Add action-request and injection reference cases in `tests/fixtures/anonymised/assistant-eval/actions.yaml` and `tests/fixtures/anonymised/assistant-eval/injection.yaml`

---

## Phase 6: User Story 4 - Owner controls where questions are processed (Priority: P1)

**Goal**: off by default; in-platform or per-provider external opt-in with redaction and a disclosure log.

**Independent Test**: external mode outbound content has placeholders only and the log shows it; in-platform mode makes no outbound request (quickstart 1, 8, 9, 10).

### Tests for User Story 4

- [ ] T045 [P] [US4] Hypothesis tests for redaction (round-trip restore, idempotence, stable placeholders, post-scan blocks on any detector match) in `backend/tests/property/assistant/test_redaction.py`
- [ ] T046 [P] [US4] Integration tests: opt-in requires re-auth and is audited; withdrawal stops sends; when the chosen provider is unavailable the owner is told, no other external provider is used (FR-012) and in-platform mode is offered if available; in-platform mode makes zero outbound requests (network guard) in `backend/tests/integration/assistant/test_modes.py`
- [ ] T047 [P] [US4] Contract tests for settings, opt-in and disclosure endpoints in `backend/tests/contract/assistant/test_settings_contract.py`
- [ ] T048 [P] [US4] Playwright flow: first open (off), enable, opt in, view disclosure log, withdraw in `frontend/tests/e2e/assistant-settings.spec.ts`

### Implementation for User Story 4

- [ ] T049 [US4] Create models and migration for `ProviderOptIn` (data-model.md ProviderOptIn.provider, ProviderOptIn.action, ProviderOptIn.data_categories_shown, ProviderOptIn.reauthenticated_at) and `DisclosureLogEntry` (data-model.md DisclosureLogEntry.conversation_id, DisclosureLogEntry.provider, DisclosureLogEntry.sent_at, DisclosureLogEntry.content, DisclosureLogEntry.content_sha256, DisclosureLogEntry.byte_size, DisclosureLogEntry.blocked) in `backend/pfm/assistant/infrastructure/models.py` and `backend/pfm/assistant/infrastructure/migrations/0002_optin_disclosure.py`; append-only triggers
- [ ] T050 [US4] Implement the `Redactor` (tenant dictionary via application ports from F01/F02, pattern detectors, payee rule per Q4, post-redaction scan, per-conversation map) in `backend/pfm/assistant/domain/redaction.py` and `backend/pfm/assistant/application/redactor_service.py` (research R7)
- [ ] T051 [US4] Implement the `AnthropicModel` adapter with an egress allow-list limited to opted-in provider hosts, per-tenant API key from the secret store, in `backend/pfm/assistant/infrastructure/models_anthropic.py` (research R6; Anthropic is the first provider, plan Q2; the port stays provider-neutral)
- [ ] T052 [US4] Implement `DisclosureService` (log exact outbound payload, blocked sends) and the daily limits (data-model.md AssistantSettings.daily_question_limit, AssistantSettings.daily_external_token_limit; 429 problem details when exceeded) in `backend/pfm/assistant/application/disclosure_service.py` (plan Q6: 100 questions and 200k external tokens per day)
- [ ] T053 [US4] Implement opt-in grant, withdrawal and mode switching with the fallback choice, the provider pinned per conversation, and audit actions `assistant.optin_granted`, `assistant.optin_withdrawn`, `assistant.mode_changed`, `assistant.disclosure`, `assistant.disclosure_blocked` in `backend/pfm/assistant/application/optin_service.py`
- [ ] T054 [US4] Add settings, opt-in and disclosure API views per `contracts/openapi.yaml` in `backend/pfm/assistant/api/settings_views.py`
- [ ] T055 [US4] Build settings, data-sent notice and disclosure-log screens in `frontend/src/app/assistant/settings/page.tsx` and `frontend/src/app/assistant/disclosures/page.tsx`
- [ ] T056 [P] [US4] Add outbound-content reference checks (SC-005) to the evaluation runner core (see the foundational evaluation-runner task) in `backend/pfm/assistant/infrastructure/eval_runner.py`

---

## Phase 7: User Story 5 - Follow-ups and clarifying questions (Priority: P2)

**Goal**: context carries over; ambiguity is asked about or stated.

**Independent Test**: reference conversations with follow-ups and ambiguity (quickstart 11).

- [ ] T057 [P] [US5] Tests for follow-up carry-over, ambiguous entity (three loans), relative-date interpretation on the 1st, and unsupported-language rephrase in `backend/tests/unit/assistant/test_followups.py`
- [ ] T058 [US5] Implement the conversation context summary, ambiguity detection from `needs_clarification` capability results, `clarify` outcome with `clarifying_options`, and exact-date interpretation in `backend/pfm/assistant/application/context.py`
- [ ] T059 [P] [US5] Add ambiguous and follow-up reference cases in `tests/fixtures/anonymised/assistant-eval/ambiguous.yaml`
- [ ] T060 [US5] Render clarifying options as selectable replies in `frontend/src/components/assistant/ChatThread.tsx`

---

## Phase 8: User Story 6 - "Why" and guidance questions (Priority: P2)

**Goal**: data-backed "why", labelled projections and guidance, no product recommendations.

**Independent Test**: reference "why" and guidance questions (quickstart 12, 13, 14).

- [ ] T061 [P] [US6] Tests: "why" answers list only data-backed differences with citations; projection and guidance labels and assumptions; recommendation requests declined; tax answers name AY, regime and sections; F20 permission refusal in `backend/tests/integration/assistant/test_guidance.py`
- [ ] T062 [US6] Implement `spend.compare_periods` ("why" breakdown by category and payee) in `backend/pfm/categorisation/application/assistant_capabilities.py`
- [ ] T063 [P] [US6] Implement `forecast.what_if` (stateless, not saved; needs the F11 stateless what-if added by T078, plan Q5; until it exists the answer says it cannot project), `optimizer.prepay_ranking`, `credit.latest` (permission-gated) adapters in the F11, F13, F20 `assistant_capabilities.py` files
- [ ] T064 [US6] Copy the "estimate; final view rests with the chartered accountant" statement for tax answers and the projection and guidance labels with assumptions in `backend/pfm/assistant/application/orchestrator.py` (the `recommendation` refusal is in the US3 refusal-policy task)
- [ ] T065 [P] [US6] Add the consistency-pair check and report (research R9) in `backend/pfm/assistant/application/consistency.py` with tests in `backend/tests/unit/assistant/test_consistency.py`
- [ ] T066 [P] [US6] Add "why", guidance and permission reference cases in `tests/fixtures/anonymised/assistant-eval/guidance.yaml`

---

## Phase 9: User Story 7 - Conversation history and control (Priority: P3)

**Goal**: list, delete, export and expire conversations.

**Independent Test**: three conversations, delete one, export the rest (quickstart 16).

- [ ] T067 [P] [US7] Tests: list shows date, first question, mode; delete is permanent and nulls disclosure content but keeps metadata; export needs re-auth; retention purge; retention 0 keeps nothing after the session; in `backend/tests/integration/assistant/test_history.py`
- [ ] T068 [US7] Implement `ConversationService` list, delete one, delete all (confirmation tokens), export, and `RetentionService` with the daily Celery purge (data-model.md Conversation.expires_at, AssistantSettings.retention_days; `0` = do not keep after the session) in `backend/pfm/assistant/application/conversation_service.py` and `backend/pfm/assistant/infrastructure/tasks.py`
- [ ] T069 [US7] Add list, delete and export endpoints per `contracts/openapi.yaml` in `backend/pfm/assistant/api/conversation_views.py`
- [ ] T070 [US7] Build the history screen with delete and export (re-auth) in `frontend/src/app/assistant/history/page.tsx`

---

## Phase 10: Polish & Cross-Cutting

- [ ] T071 [P] Cross-household and cross-member isolation tests on every endpoint and capability (SC-007) in `backend/tests/isolation/assistant/test_isolation.py`
- [ ] T072 Implement the evaluation command `assistant_eval` (`--double`, `--live`), result recording and the release-gate report (FR-016) on top of the foundational runner core in `backend/pfm/assistant/infrastructure/management/commands/assistant_eval.py` (live acceptance rule from plan Q8: about 150 cases, ≥ 95% / 95% / 0 per SC-001–003, three runs, worst run counts)
- [ ] T073 Add CI jobs: the deterministic evaluation run, contract diff against `contracts/openapi.yaml`, import-linter, 100% line and branch coverage on `backend/pfm/assistant/` excluding only the thin provider HTTP clients (research R14, covered by contract tests on recorded fixtures), and a release-gate checklist for the live run (Q8 thresholds) in `.github/workflows/ci.yml`
- [ ] T074 [P] Performance test: at least 95% of answers on the reference set arrive within 10 s and the first status event within 2 s (SC-006) in `backend/tests/performance/assistant/test_latency.py`
- [ ] T075 [P] Logging review: no prompts, answers or identifiers in logs; structured-field allow-list test in `backend/tests/unit/assistant/test_logging.py`
- [ ] T076 [P] Accessibility and UI pre-ship checklist pass for all assistant screens against `DESIGN_RULES.md` in `frontend/tests/e2e/assistant-a11y.spec.ts`
- [ ] T077 [P] Include conversations and disclosure metadata in the tenant data export and verifiable deletion (Principle X data control) in `backend/pfm/assistant/application/tenant_data.py` with tests in `backend/tests/integration/assistant/test_tenant_data.py` (data-model.md "Retention and deletion")
- [ ] T078 [P] File the cross-feature amendments this feature needs: add a stateless (non-persisting) what-if query to the F11 forecast plan and tasks (`specs/012-cash-flow-forecast/`, plan Q5), and add an assistant-facing read-only query service to each feature listed in `contracts/capabilities.md` whose plan lacks one (plan Q10); record each in that feature's `plan.md` and `tasks.md`
- [ ] T079 [P] Harden read-only access with a separate PostgreSQL role with SELECT-only grants for the assistant read path, plus an integration test that a write attempt fails at the database (plan Q7) in `backend/pfm/assistant/infrastructure/db_roles.py` and `backend/tests/integration/assistant/test_read_only_role.py`
- [ ] T080 [P] Reconcile the new components `ChatThread`, `FigureChip`, `CitationDrawer` and `ModeBadge` with the F22 design system: register them with their states in `design-system/components.md` and replace any equivalents F22 already defines (plan Q9; `specs/022-design-system/`)
- [ ] T081 Run every scenario in `quickstart.md` and record results; confirm the accepted decisions Q1–Q11 in `specs/021-ai-financial-assistant/plan.md` still hold

---

## Dependencies & Execution Order

- Setup → Foundational → stories. US1 first (MVP). US2, US3, US4 each depend only on Foundational + US1's orchestrator and can run in parallel after US1's checkpoint. US5 and US6 depend on US1. US7 depends on Foundational models and US1's conversations.
- US4 external mode needs the redaction work (T050) before T051/T053.
- Polish after all desired stories.
- Capability adapters (T025–T027, T037, T062–T063) depend on the corresponding feature's query service existing.

## Parallel Examples

- Foundational: T006, T007, T012, T016, T017, T018 together.
- US1: T020–T024 tests together; T025, T026, T027 adapters together.
- After US1: US2, US3 and US4 by different people.

## Implementation Strategy

**MVP = Phases 1–3 (US1)** in in-platform mode behind the off-by-default setting from Foundational. Do not ship
before US2 (not-in-data), US3 (read-only, including the recommendation refusal of FR-007) and US4 (privacy controls):
all four are P1 and the constitution makes them a unit, so the first *release* is US1–US4; US5–US7 follow
incrementally. The evaluation runner core is in Foundational so every story's independent test can run.
