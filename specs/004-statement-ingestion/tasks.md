---

description: "Task list for F03 Statement and Email Ingestion"
---

# Tasks: Statement & Email Ingestion

**Input**: Design documents from `specs/004-statement-ingestion/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[contracts/reader-spec.schema.json](contracts/reader-spec.schema.json),
[contracts/assistant-connector.md](contracts/assistant-connector.md), [quickstart.md](quickstart.md)

**Tests**: Required (Principle IX). Write each test task before the code it covers and confirm it
fails first. Start every long command with an explicit timeout.

**Organization**: Grouped by user story (US1 to US9 from spec.md).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- Field constraints are cited as `data-model.md Entity.field`; the data model is their source of truth.

## Path Conventions

- Backend module: `backend/pfm/ingestion/{domain,application,infrastructure,api}/`
- Backend tests: `backend/tests/{unit,property,integration,contract,isolation,acceptance}/ingestion/`
- Frontend: `frontend/src/` and `frontend/tests/`
- Fixtures: `tests/fixtures/anonymised/f03/` (synthetic only; never real statements)

## Public interface that features 005 to 021 assumed (binding)

Other plans were written against F03, so `pfm.ingestion.application` MUST expose these (T014 to T019):

| Consumer | Interface |
|---|---|
| F07 loans, F06 investments, F16 tax | `kinds.register(kind)` and `kinds.register_statement_kind(kind, reader_set, gate, posting_adapter)`: a **statement kind** has `key`, `gate(extracted) -> GateResult`, `apply(extracted, import_id)` and a reader set; the pipeline (vault, reader selection, review queue, audit) is F03's |
| F04 categorisation | `facts.line_facts(entry_ids) -> {entry_id: LineFacts(payee, vpa, rrn, narration, reference)}` for parsed UPI fields per posted entry |
| F19 cards | `kinds` gate hook for card summaries: `card_summary.register(check_summary, record_statement)`; the card parsers emit a summary DTO and the pipeline calls them in the posting transaction |
| F15 assets, F18 insurance, F17 property, F16 tax, F20 credit | `readings.read_document(document_id, kind_key, hint) -> DocumentReading` (suggestions with confidence and page; stores nothing) and `readers.register_builtin(reader_definition)` |
| F20 credit, F10 bills | `routes.register_mail_route(sender_rule, handler)`: collected mail from a watched sender is routed to a module handler as a vault document |
| F08 reminders | events `ImportPosted`, `ImportNeedsReview`, `ImportFailed`, `MailboxNeedsReconnect`, `AlertDiscrepancyRaised` in `pfm.common` |

---

## Phase 1: Setup

- [X] T001 Add backend dependencies `google-re2`, `jsonschema`, `httpx`, `beautifulsoup4` to backend/pyproject.toml and refresh backend/uv.lock (research R20). `authlib`, `django-oauth-toolkit` and `mcp` are added in T086 with the connector.
- [X] T002 [P] Extend `.importlinter`: add `pfm.ingestion` to the layers and domain-pure contracts, allow it to import only `application` layers of ledger, accounts, documents, audit and identity, and forbid every other module from importing `pfm.ingestion` except `pfm.ingestion.application` (plan "Changes to other modules" item 5)
- [X] T003 [P] Add F03 variable names, no values, to .env.example: `MAIL_COLLECTION_INTERVAL_MINUTES`, `ASSISTANT_PUBLIC_URL`, `AI_READING_ENABLED_DEFAULT`
- [X] T004 [P] Create `tests/fixtures/anonymised/f03/` with a README and `tests/fixtures/anonymised/check_no_real_data.py` that fails on account-number-like digit runs and non-reserved names; add a unit test for it
- [X] T005 Create the `pfm.ingestion` package skeleton (domain, application, infrastructure, api, `apps.py`) and register it in `config/settings.py` and `config/urls.py`

## Phase 2: Foundational (blocks every story)

- [X] T006 [P] Write failing unit tests for the layout model in backend/tests/unit/ingestion/test_layout.py (words to lines, columns, locations as page fractions)
- [X] T007 [P] Implement `backend/pfm/ingestion/domain/layout.py`: `Word`, `Line`, `Layout` (pdf pages, sheet rows, email lines), line grouping, column bucketing and bbox fractions (plan: `layout.py`)
- [X] T008 [P] Write failing unit tests for reader-definition validation in backend/tests/unit/ingestion/test_reader_schema.py (limits 200 KB and 500 patterns, hooks rejected for household readers, RE2 compile failures, canonical hash)
- [X] T009 Implement `backend/pfm/ingestion/domain/reader_schema.py` against contracts/reader-spec.schema.json, copying the schema to `backend/pfm/ingestion/infrastructure/reference/reader-spec.schema.json` (`ReaderVersion.definition`, `ReaderVersion.definition_sha256`, `ReaderVersion.schema_version`)
- [X] T010 [P] Write failing unit and Hypothesis tests for the engine in backend/tests/unit/ingestion/test_engine.py and backend/tests/property/ingestion/test_engine_determinism.py (detection score, fields, `line_regex`, `columns`, `sheet_columns`, conventions, ambiguous dates, same input same output, adversarial patterns stay inside the time limit)
- [X] T011 Implement `backend/pfm/ingestion/domain/engine.py`: detect, fields, table modes, conventions, exact `Decimal` amounts built from strings, ambiguous-date flag, narration rules hook (research R4, R5)
- [X] T012 Add the models and migrations in `backend/pfm/ingestion/infrastructure/models.py` for every tenant table in data-model.md (`Import`, `ExtractedStatement`, `ExtractedLine`, `ExtractionCorrection`, `LineMatch`, `ReviewItem`, `Reader`, `ReaderVersion`, `ReaderSample`, `AccountImportSetting`, `MailboxConnection`, `MailboxSender`, `MailMessage`, `AssistantGrant`, `AiReadingSetting`, `AiReadingUsage`) with `tenant_id`, RLS, field types and enums exactly as in data-model.md (`ExtractedLine.amount`, `ExtractedLine.direction`, `ExtractedLine.dup_status`, `ExtractedStatement.gate_status`, `ExtractedStatement.currency`, `Reader.status`, `MailboxConnection.status`, `MailboxConnection.credential_kind`, `MailboxSender.accepts`, `MailMessage.decision`, `AssistantGrant.scopes`, `AssistantGrant.redaction`, `ReviewItem.reason`, `LineMatch.state`), raw-SQL foreign keys to other modules, append-only triggers (`ExtractionCorrection`, `ReaderVersion`) and the constraints in `Import`, `ExtractedLine` and `LineMatch`
- [X] T013 [P] Integration tests for the schema in backend/tests/integration/ingestion/test_schema.py: RLS isolation, `Import` unique (tenant, document), `ExtractedLine` one entry per line, append-only rejection, `Import.state` and `read_by = 'ai'` forbids `auto_posted`
- [X] T014 F01: add `backend/pfm/ledger/application/ingestion_port.py` (post statement lines in one transaction with `source_type = document`, status Verified or Inferred, `confirm_entry`, `reverse_entries`, `candidate_entries`, `is_locked`, uncategorised counter-account) with tests in backend/tests/integration/ledger/test_ingestion_port.py (research R13)
- [X] T015 F02: add `backend/pfm/accounts/application/ingestion_support.py` (statement for a trimmed period with `source = import`, find account by blind index or institution plus last4, prefill for account creation, bulk cleared marks) with tests in backend/tests/integration/accounts/test_ingestion_support.py
- [X] T016 F09: add `backend/pfm/documents/application/layout.py` (`layout(document)` returning words with boxes and confidence from the text layer, sheet cells and email text lines) and `passwords.try_unlock(document, issuer_hint, doc_type)`; allow document sources `email` and `ingestion`; tests in backend/tests/integration/documents/test_layout.py
- [X] T017 [P] Add the events `ImportPosted`, `ImportNeedsReview`, `ImportFailed`, `MailboxNeedsReconnect`, `AlertDiscrepancyRaised` to `backend/pfm/common/events.py` (or the existing events module) with a test
- [X] T018 Implement the public registries in `backend/pfm/ingestion/application/kinds.py` (`register`, `register_statement_kind`, `GateResult`, `StatementKind`), `card_summary.py`, `routes.py`, `readings.py` (`read_document`, `register_builtin`), `facts.py` (`line_facts`), per the interface table above, with null fallbacks and contract tests in backend/tests/contract/test_ingestion_public_interface.py
- [X] T019 Implement `backend/pfm/ingestion/domain/gate.py` as the pure gate: `chain`, `totals`, `card_totals`, first-break reporting, exact decimals; with failing-first unit tests in backend/tests/unit/ingestion/test_gate.py and Hypothesis tests in backend/tests/property/ingestion/test_gate_properties.py (any single altered amount is rejected; opening gap)
- [X] T020 [P] Implement `backend/pfm/ingestion/domain/review.py` (review reasons from `ReviewItem.reason` and the action each allows) with tests
- [X] T021 Implement `backend/pfm/ingestion/application/pipeline.py` (`Import.state` machine from data-model.md "State transitions", stage and progress, row locks, idempotent stages, and an audit record for every import action: create, re-run, account chosen, post, auto-post, undo, fail, supersede, FR-034) with tests in backend/tests/integration/ingestion/test_pipeline_states.py

**Checkpoint**: foundation ready.

## Phase 3: User Story 1 - Import a bank statement and post it after it is verified (P1)

**Goal**: upload, store original, read, verify, post atomically, undo.
**Independent test**: a synthetic statement uploaded posts its entries Verified and the F02 statement is created; failing nothing.

- [X] T022 [P] [US1] Acceptance tests for quickstart scenario 1 in backend/tests/acceptance/ingestion/test_us1_import_and_post.py (upload to posted, entries Verified with document link, statement `source = import`, auto-post and one-click setting, first statement not auto-posted)
- [X] T023 [US1] Implement `application/intake.py` (store through `documents.store(source=...)`, create `Import`, fingerprint-idempotent upload) and `application/reading.py` (reader selection by `detect` score, reader recorded: `Import.reader_key`, `Import.reader_version`, `Import.reader_kind`)
- [X] T024 [US1] Implement `application/accounts.py` (account matching by blind index or institution plus last4, `account_needed`, `account_ambiguous`, create from statement prefill; `ExtractedStatement.account_number_index` and `ExtractedStatement.account_last4` never store the number)
- [X] T025 [US1] Implement `application/posting.py`: the single posting transaction through `ledger.ingestion_port` (Verified for statement lines), F02 statement creation and bulk clearing, hand the new lines to F02 transfer matching after posting (FR-021), `Import.auto_posted` rules (`read_by = 'ai'`, scanned and first-statement imports never auto-post), `AccountImportSetting.auto_post`; and `application/undo.py` (reverse every entry in one transaction, `Import.state = undone`)
- [X] T026 [US1] Implement Celery tasks in `infrastructure/tasks.py` (read, post, re-run), progress (`Import.stage`, `Import.progress`) and the completion or failure events and in-app notification (FR-033) and the API: `api/` views, serializers and routes for `POST /imports`, `GET /imports`, `GET /imports/{id}`, `POST /imports/{id}/post`, `/undo`, `/rerun`, `/account`, `GET/PUT /accounts/{id}/import-settings` per contracts/openapi.yaml, with contract tests in backend/tests/contract/test_ingestion_us1.py
- [X] T027 [P] [US1] Isolation tests for the US1 endpoints in backend/tests/isolation/test_ingestion_us1.py
- [X] T028 [US1] Frontend: upload page `frontend/src/app/imports/page.tsx` and `frontend/src/components/imports/ImportStatusBadge.tsx` (status by icon and word, DESIGN_RULES.md), "posted today" list with undo, Vitest tests in frontend/tests/imports/

## Phase 4: User Story 2 - Failing statements go to review and post nothing (P1)

**Goal**: gate failures, review reasons, corrections, re-run.
**Independent test**: a statement with one altered amount posts nothing and names the first broken line.

- [X] T029 [P] [US2] Acceptance tests for quickstart scenario 2 in backend/tests/acceptance/ingestion/test_us2_review.py (gate_failed, opening_gap, missing page note, locked_period, atomic rollback on crash)
- [X] T030 [US2] Implement `application/review.py` and `application/corrections.py` (`ExtractionCorrection` with required reason, audited; corrections re-run the gate; posted entries never edited)
- [X] T031 [US2] Implement the review API: `GET /imports/review-queue`, `GET /imports/{id}/lines`, `PATCH /imports/{id}/lines/{lineId}`, `POST /imports/{id}/review-items/{item}/resolve`, supply-document and supersede flow (`Import.supersedes_import_id`), with contract and isolation tests
- [X] T032 [US2] Frontend: `ReviewSplitView` (with every state; written reason in design-system/components.md), `GateResultPanel`, `ReviewReasonCard`, route `frontend/src/app/imports/[id]/page.tsx`, Vitest tests; `DocumentViewer` overlay prop

## Phase 5: User Story 3 - Never count anything twice (P1)

**Goal**: four levels of duplicate detection.

- [X] T033 [P] [US3] Failing unit and Hypothesis tests in backend/tests/unit/ingestion/test_duplicates.py and backend/tests/property/ingestion/test_duplicates_properties.py (identical same-day lines never merge, overlap union posted once, no entry assigned twice)
- [X] T034 [US3] Implement `domain/duplicates.py` (content signature, `ExtractedLine.line_signature` with occurrence index, overlap trimming: `ExtractedStatement.trimmed_start`, `trimmed_end`, `trimmed_opening`) and `domain/matching.py` (one-to-one assignment to manual and alert entries within 3 days, `LineMatch.score`, `LineMatch.reasons`)
- [X] T035 [US3] Implement `application/duplicates.py`: duplicate document handling (`Import.state = duplicate`), `ExtractedLine.dup_status` assignment, `LineMatch` proposals and confirm or reject, manual matches always proposals; API `POST /imports/{id}/matches/{match}/decide`; integration and acceptance tests for quickstart scenario 3
- [X] T036 [US3] Frontend: duplicates-to-decide card in the review screen (`ReviewReasonCard`), Vitest test

## Phase 6: User Story 4 - The eight starting formats (P1)

- [X] T037 [P] [US4] Implement the reader loader `infrastructure/reference/loader.py` (versioned JSON, `dataset_version`, start-up validation) and `application/readers.py` read side, with tests
- [X] T038 [US4] Author built-in reader definitions as JSON in `backend/pfm/ingestion/infrastructure/reference/readers/` for HDFC Bank, SBI, ICICI Bank, IDFC FIRST Bank, Union Bank of India, slice, OneCard and SBI Card, built on **synthetic** layouts only (`BuiltinReader.reader_key`, `BuiltinReader.statement_type`, `BuiltinReader.input`), each with a synthetic golden fixture and golden JSON in tests/fixtures/anonymised/f03/ and golden-file tests in backend/tests/acceptance/ingestion/test_goldens.py
- [X] T039 [US4] Card statements: the three card readers emit the F19 summary DTO and call `card_summary` hooks (`card_totals` gate); test with a fake F19 hook (F19 now registers the real hooks in `backend/pfm/cards/application/ingestion_hook.py`; F19 task T115)
- [ ] T040 [US4] Replace synthetic fixtures with owner-supplied anonymised reference statements for the eight formats and measure SC-001 (needs the owner)

## Phase 7: User Story 7 - Understand UPI payments (P2)

- [X] T041 [P] [US7] Failing unit and Hypothesis tests in backend/tests/unit/ingestion/test_upi.py and backend/tests/property/ingestion/test_upi_properties.py (keys only for fields in the narration; original narration unchanged)
- [X] T042 [US7] Implement `domain/upi.py` (narration rules to payee, VPA, reference, direction, bank; `ExtractedLine.upi`, `ExtractedLine.upi_status`) and wire it into reading; `facts.line_facts` returns the parsed fields for posted entries
- [X] T043 [US7] Frontend: show UPI parts on the review screen lines; Vitest test

## Phase 8: User Story 6 - Spreadsheet in an unfamiliar format (P2)

- [X] T044 [P] [US6] Acceptance tests for quickstart scenario "mapping" in backend/tests/acceptance/ingestion/test_us6_mapping.py (column mapping saved per layout signature, owner-declared balances `ExtractedStatement.balances_declared_by_owner`)
- [X] T045 [US6] Implement `application/mappings.py` (`Reader.kind = mapping`, `Reader.layout_signature`, reuse on the next file, header row detection, sheet reading through `documents.layout`) and API `POST /imports/{id}/mapping`, `GET /readers`
- [X] T046 [US6] Frontend `ColumnMapper` component and mapping route, Vitest test

## Phase 9: User Story 5 - Collect statements from email (P2)

- [X] T047 [P] [US5] Write failing tests with a fake provider recording exactly which messages were fetched (SC-007) in backend/tests/integration/ingestion/test_collection.py and backend/tests/unit/ingestion/test_query_scope.py
- [X] T048 [US5] Implement the `MailboxClient` port in `infrastructure/mail/port.py` with `fake.py` and `imap.py` (TLS only; app password, `MailboxConnection.credential_kind`); `gmail.py` and `graph.py` adapters over `httpx` with `respx` tests
- [X] T049 [US5] Implement `application/mailboxes.py` (connect, scope in `MailboxSender` and `MailboxConnection.start_date`, `folders`, disconnect erases credentials, wrapped with the vault key service) and `application/collection.py` (server-side scope query, second sender check, `MailMessage` ledger, passwords via issuer hint, routes through `routes`)
- [X] T050 [US5] Implement alert emails: `domain/alerts.py`, `application/alerts.py` (sender authentication verdict, Inferred entries, `ExtractedLine.alert_state`, confirm or discrepancy, `AlertDiscrepancy` resolutions) and Celery beat every 15 minutes; tests for quickstart alert scenarios
- [X] T051 [US5] API for mailboxes and alerts per contracts/openapi.yaml with contract and isolation tests; frontend `frontend/src/app/settings/mailboxes/page.tsx`, Vitest tests

## Phase 10: User Story 8 - Add a reader through my assistant (P2)

- [X] T052 [P] [US8] Failing tests for household readers in backend/tests/unit/ingestion/test_household_readers.py and backend/tests/integration/ingestion/test_reader_acceptance.py (saved only if every sample passes the gate exactly and reads identically twice; `ReaderVersion` append-only; needs-fix flag on gate failure; fix must pass all samples: `ReaderSample.expected_summary`)
- [X] T053 [US8] Implement `application/readers.py` write side (create, new version, validate, retire, `Reader.status` transitions) and `domain/redaction.py` with failing-first tests (standard and strict masking)
- [X] T054 [US8] Implement `application/assistant.py` (`AssistantGrant`: scopes, redaction, expiry, revoke, audit of every call, redacted layout, scope checks) and the `/assistant/*` endpoints and grants API with contract and isolation tests
- [X] T055 [US8] Add `authlib`, `django-oauth-toolkit` and `mcp` and implement `infrastructure/oauth.py` and `mcp_server.py` (adapter calling only the public API), the `assistant-mcp` Docker Compose service, and `docs/reader-authoring-guide.md`
- [X] T056 [US8] Optional own-key AI reading: `application/ai_reading.py`, `infrastructure/ai/{port,anthropic,openai_compatible}.py`, `AiReadingSetting` and `AiReadingUsage` (never auto-posted; always review reason `ai_read_review`; key never returned), tests with fakes
- [X] T057 [US8] Frontend: `frontend/src/app/settings/readers/`, `assistant/`, `ai-reading/` and `ConnectorConsent`, Vitest tests

## Phase 11: User Story 9 - Month import status at a glance (P3)

- [X] T058 [P] [US9] Acceptance test for the overview in backend/tests/acceptance/ingestion/test_us9_overview.py
- [X] T059 [US9] Implement `application/overview.py` and `GET /imports/overview`, linking the F02 coverage map; frontend overview in `frontend/src/app/imports/page.tsx`

## Phase 12: Polish and cross-cutting

- [X] T060 [P] Contract tests: schemathesis smoke against contracts/openapi.yaml for ingestion paths; check no response schema carries an account number, credential or token; `backend/tests/contract/test_ingestion_schema.py`
- [X] T061 [P] Update `docs/architecture.md`, `docs/requirements`, `docs/roadmap.md` and record in specs/002-account-management and specs/003-document-vault the additions made (plan "Changes to other modules and docs" items 7 and 8)
- [X] T062 Run ruff, mypy, import-linter, the float-money check and the full backend test suite with coverage; fix failures
- [X] T063 Run frontend lint, typecheck and Vitest; regenerate the OpenAPI client types
- [ ] T064 [P] Playwright and axe tests for the import, review and settings screens in light and dark (needs a running stack)
- [ ] T065 [P] GreenMail IMAP integration test in CI and the fixture anonymisation CI step (needs GreenMail and CI)
- [ ] T066 [P] SC-002 and SC-009 timing runs on a scripted representative month (needs a running full stack)
- [ ] T067 [P] MCP authorisation spike against the owner's real assistant and Gmail token lifetime check (R18; needs the owner's accounts)
- [ ] T068 [P] Mutation testing of the gate, matching and trimming with mutmut; record in research R18 (long run)
- [ ] T069 Walk quickstart scenarios 1 to 12 on synthetic fixtures against the full stack and confirm the definition of done (needs a running full stack)

## Dependencies and order

Phase 1 → Phase 2 → US1 (MVP) → US2 → US3 → US4 → US7 → US6 → US5 → US8 → US9 → Polish. US2 to US9 each
need only Phase 2 and US1. Within a story, tests come first, then domain, application, API, frontend.

## Implementation strategy

MVP is Phases 1 to 3 plus the gate: a verified upload posts. Everything else is incremental. Tasks
that need external tooling, a running stack or people (T040, T064 to T069) are deferred and recorded in
docs/pending-work.md.

## Build notes (2 Dec 2026)

- T055: the connector is built with revocable bearer grants (the contract's documented fallback) and the
  MCP adapter; `django-oauth-toolkit` and the OAuth flow wait for T067. `mcp` was added, not `authlib`.
- T062: ruff, mypy, import-linter (9 contracts kept) and the float-money check pass. The full backend suite
  (excluding the `performance` marker) passes: 1118 tests, 100.00% line and branch coverage (14157 statements,
  3122 branches, 0 missed), meeting the constitution's gate.
- T063: frontend lint, typecheck and 296 Vitest tests pass.

## Analysis record (speckit-analyze, 2 Dec 2026)

Findings fixed in this file: FR-021 (transfer matching hand-off) added to T025; FR-033 (progress and
notification) added to T026; FR-034 (audit of every import action) added to T021; constrained-field
citations of `data-model.md` added to T012; stray env name removed from T003. No open question exists in
plan.md (its Technical Context records none). Owner decision 2 Dec 2026: accept plan default, for the
plan's stated defaults (R13 per-entry posting unless measured too slow; R18 spikes with fallbacks).
No constitution conflicts. Remaining coverage: SC-001 (T040), SC-002 and SC-009 (T066), SC-007 (T047),
SC-010 (isolation tests T013, T027, T031, T051, T054).

## Amendment from F06

- [x] T-F06 `register_statement_kind` and the pluggable per-kind gate exist and are used by
  `pfm.investments` (`application/imports/registration.py`). The investment reader definitions are
  still to be added once anonymised CAS, passbook and broker statements are available.

## Cross-feature follow-up (from F07, `specs/010-net-worth-dashboard`)

- [ ] T900 Register a `PayrollContributionSource` (`pfm.common.networth_contract`) from salary-slip and EPF/NPS statement parsing, via `registry.register_source("payroll", ...)`, so the dashboard's savings rate can count contributions. See `docs/networth-payroll-handover.md`
