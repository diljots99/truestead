---

description: "Task list for F09 Document Vault"
---

# Tasks: Document Vault

**Input**: Design documents from `specs/003-document-vault/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md)

**Tests**: Required. Principle IX makes automated tests mandatory, and the coverage gate is 100% line
and branch, adapters included. In every phase, write the test tasks first and confirm they fail before
you implement. Every test, performance run, build and long command is started with an explicit timeout
set from an estimate (constitution, Development Workflow); report the estimate and the actual time.

**Organization**: Tasks are grouped by user story (US1–US7 from spec.md), so each story can be built,
tested and demonstrated on its own once the foundation is in place. Backup and recovery
(FR-032a–FR-032c) and vault health are not a user story, so they have their own phase (Phase 10).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[Story]**: the user story the task belongs to (US1–US7).
- Field constraints are cited as `data-model.md Entity.field`. The data model is the source of truth
  for them.

## Path Conventions

The F01 web-application layout from plan.md:

- Backend module: `backend/pfm/documents/{domain,application,infrastructure,api}/`
- Backend tests:
  `backend/tests/{unit,property,integration,contract,isolation,acceptance}/documents/` (contract and
  isolation tests sit directly in `backend/tests/contract/` and `backend/tests/isolation/`)
- Frontend: `frontend/src/` and `frontend/tests/`
- Shared fixtures: `tests/fixtures/anonymised/f09/`

## Before you start: prerequisites

- **F01 US8 (attachments)** is implemented; F09 migrates it (T050–T053), it does not replace it.
- **F02** is needed only for T055 (registering `financial_account` and `statement` link targets).
  Do T055 when F02's account and statement tables exist; every other task works on F01 alone.
- Docker Compose must be able to run `postgres`, `redis`, `minio` and the new `clamav` service
  (T005).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: new dependencies, boundary contracts, services, CI wiring and the synthetic fixture set.

- [X] T001 Add the F09 backend dependencies `pypdfium2`, `Pillow`, `pillow-heif`, `openpyxl`, `xlrd` and `msoffcrypto-tool` to backend/pyproject.toml and refresh backend/uv.lock (research.md R21)
- [X] T002 [P] Extend the import-linter contracts in .importlinter (plan.md Constitution Check, Principle VII):
  - allow `pfm.documents` to import only `pfm.common`, `pfm.audit.application` and `pfm.identity.application`;
  - forbid every other module from importing `pfm.documents.domain`, `pfm.documents.infrastructure` or `pfm.documents.api`;
  - keep `pfm.documents.domain` in the domain-pure sources (no Django or DRF imports).
- [X] T003 [P] Add the F09 variable names, with no values, to .env.example: `DOCUMENT_SEARCH_KEY`, `DOCUMENT_MAX_BYTES`, `CLAMD_HOST`, `CLAMD_PORT`, `BACKUP_S3_ENDPOINT_URL`, `BACKUP_S3_BUCKET`, `BACKUP_S3_ACCESS_KEY_ID`, `BACKUP_S3_SECRET_ACCESS_KEY`, `BACKUP_AGE_RECIPIENT` (research.md R7, R17)
- [X] T004 [P] Raise the upload limit from 25 MB to 50 MB and read it from the `DOCUMENT_MAX_BYTES` setting in backend/config/settings.py (and read the limit in the refusal message from it; update specs/001-ledger-core/data-model.md Document.size_bytes and the F01 contract from 25 MB to 50 MB); add the F09 settings (clamd address, search key, 30-minute unlock-grant TTL, 15-minute view-token TTL, 10-minute export-token TTL, 30-day bin retention, 90-day backup retention) (research.md R5, R14, R15, R17)
- [X] T005 [P] Add a `clamav` service to docker-compose.yml, reachable only on the internal network. Extend the worker image in backend/Dockerfile with `tesseract-ocr` plus the `tessdata_best` models `eng`, `hin`, `pan`, `urd` and `pus`, and with `rclone`, `age` and `postgresql-client` (research.md R7, R8, R17)
- [X] T006 [P] Extend .github/workflows/ci.yml: install Tesseract with the five models, start MinIO and a ClamAV (or fake `clamd`) service for the integration job, and add the F09 contract to the bundled OpenAPI diff next to F01 and F02 (plan.md "Changes to other modules" item 6)
- [X] T007 [P] Create tests/fixtures/anonymised/f09/README.md describing the fixtures F09 adds: one file of each supported format, receipts, statements, letters and identity-style cards in English, Hindi, Punjabi, Urdu and Pashto (text-layer PDFs, image-only PDFs, phone-photo-like images with skew, noise and EXIF rotation), a locked PDF with a known test password, a macro-enabled workbook, an oversized file recipe, and the EICAR test string. Synthetic only, no real data (CLAUDE.md; research.md R20)
- [X] T008 Write the fixture generator in tests/fixtures/anonymised/f09/generate.py, using open Noto fonts for the five scripts, and generate the set described in T007 deterministically from a fixed seed. Add `backend/tests/conftest.py` fixtures that load them (research.md R20)
- [X] T009 [P] Update the frontend client generation so `pnpm generate:api` builds from the bundled F01 + F02 + F09 schema, in frontend/package.json, and regenerate frontend/src/lib/api/schema.d.ts

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: the extended document table with its immutability trigger and partial unique index, the
detail, filename and link tables, document types, the link-target registry, the access rules, the
audit vocabulary, and the OCR accuracy gate. Every user story depends on this phase, except that the
OCR gate (T024) blocks only text extraction in US3.

**⚠️ CRITICAL**: no user story work starts until this phase is complete.

### Tests first (must fail before implementation)

- [X] T010 [P] Integration tests for the document schema in backend/tests/integration/documents/test_document_schema.py:
  - an `UPDATE` of `sha256`, `media_type`, `size_bytes`, `storage_key`, `wrapped_data_key`, `created_at` or `created_by` is rejected, except the single transition to `purged` (data-model.md Document constraints);
  - any `DELETE` of a document row is rejected, and dismissing a quarantined row turns it into a `purged` tombstone instead;
  - the partial unique index allows a binned and an active document with one fingerprint but not two active ones (data-model.md Document.lifecycle);
  - the content-present check rejects a non-`purged`, non-`quarantined` row without a storage key or wrapped key;
  - RLS on every new table.
- [X] T011 [P] Integration tests in backend/tests/integration/documents/test_detail_schema.py:
  - `document_detail.supersedes_id` is unique and cannot equal the row's own document id (data-model.md DocumentDetail.supersedes_id);
  - `renew_by` must not be after `expires_on` (data-model.md DocumentDetail.renew_by);
  - `tags` and `notes` limits (data-model.md DocumentDetail.tags, DocumentDetail.notes);
  - a document link is unique per document, target and locator (data-model.md DocumentLink.locator).
- [X] T012 [P] Unit tests for the link-target registry in backend/tests/unit/documents/test_targets.py: registering a type, refusing an unregistered `target_type`, refusing a duplicate registration, `exists`, `labels` and `visible_to` called with batched ids.
- [X] T013 [P] Unit tests for access rules in backend/tests/unit/documents/test_access.py with a fake registry: the owner sees everything; a member sees what they uploaded; a member sees a document linked to a record the registry says is visible; a member sees nothing else; a quarantined or purged document is never visible (FR-033).
- [X] T014 [P] Unit tests for document-type reference data in backend/tests/unit/documents/test_document_types.py: the FR-008 list is complete, sensitive defaults are set for identity documents and medical records (data-model.md DocumentType.sensitive_default), and expiry flags are set (data-model.md DocumentType.has_expiry).
- [X] T015 [P] Unit tests for the per-tenant search key in backend/tests/unit/documents/test_search_key.py: the key is derived deterministically from `DOCUMENT_SEARCH_KEY` and the tenant id, differs across tenants, is never stored, and blind tokens differ across tenants for the same word (research.md R13; Principle XI)

### Implementation

- [X] T016 Extend the Document model and write the migration in backend/pfm/documents/infrastructure/models.py and backend/pfm/documents/infrastructure/migrations/0002_vault_document.py:
  - the new columns (data-model.md Document.lifecycle, Document.source, Document.page_count, Document.is_locked, Document.scan_engine, Document.scanned_at, Document.quarantine_reason, Document.binned_at, Document.binned_by, Document.purged_at, Document.fixity_checked_at, Document.fixity_ok);
  - `storage_key` and `wrapped_data_key` nullable under the content-present check;
  - replace the unconditional unique constraint with the partial unique index on active documents;
  - the immutability trigger and the delete-rejecting trigger (research.md R2).
  Keep F01 rows valid: existing storage keys stay as they are, lifecycle defaults to `active`.
- [X] T017 Add DocumentFilename (data-model.md DocumentFilename.filename) and DocumentDetail (data-model.md DocumentDetail.doc_type, DocumentDetail.document_date, DocumentDetail.issuer_name, DocumentDetail.issuer_key, DocumentDetail.is_sensitive, DocumentDetail.expires_on, DocumentDetail.renew_by, DocumentDetail.tags, DocumentDetail.notes, DocumentDetail.supersedes_id, DocumentDetail.details_version) with RLS in backend/pfm/documents/infrastructure/models.py and backend/pfm/documents/infrastructure/migrations/0003_detail_filename.py, backfilling a detail row and a filename row for every existing document
- [X] T018 Add DocumentLink (data-model.md DocumentLink.target_type, DocumentLink.target_id, DocumentLink.locator, DocumentLink.is_evidence, DocumentLink.state, DocumentLink.marker_sha256, DocumentLink.marker_doc_type, DocumentLink.marker_document_date, DocumentLink.marker_deleted_at, DocumentLink.marker_deleted_by) with RLS and the uniqueness constraint in backend/pfm/documents/infrastructure/models.py and backend/pfm/documents/infrastructure/migrations/0004_document_link.py. No database foreign key on `target_id` (data-model.md preamble).
- [X] T019 Add the shared DocumentType reference data (data-model.md DocumentType.code, DocumentType.label, DocumentType.group, DocumentType.sensitive_default, DocumentType.has_expiry, DocumentType.dataset_version), SELECT-only to the application role, seeded from backend/pfm/documents/domain/reference/document_types_v1.json by a data migration backend/pfm/documents/infrastructure/migrations/0005_document_types.py (research.md R12)
- [X] T020 Implement the link-target registry in backend/pfm/documents/application/targets.py: the `LinkTarget` protocol (`kind`, `exists`, `labels`, `visible_to`), `register`, `get`, and a registry reset helper for tests (research.md R3)
- [X] T021 Implement access rules in backend/pfm/documents/application/access.py: `can_open(actor, document_id)` and batched `visible_ids(actor, document_ids)` using upload ownership and registered link targets in batches of 200, and `require_recent_reauth` reusing F01's `RequiresRecentReauth` (research.md R11; FR-033, FR-025)
- [X] T022 Define the vault's audit vocabulary and a single `audit_document(actor, action, document, ...)` helper in backend/pfm/documents/application/audit.py. Allowed actions are the list in research.md R18; the helper masks file names and never accepts a password or text argument (SC-008, SC-009)
- [X] T023 Derive the per-tenant search key with HKDF in backend/pfm/documents/infrastructure/crypto.py and expose `search_key(tenant_id)` and `blind_token(tenant_id, token)` in backend/pfm/documents/application/keys.py (research.md R13)
- [ ] T024 **OCR accuracy gate (research.md R8, SC-004)**: implement the `TextRecognizer` port with the Tesseract stdin/stdout adapter in backend/pfm/documents/infrastructure/recognizer.py, and the `documents_ocr_benchmark` management command in backend/pfm/documents/infrastructure/management/commands/documents_ocr_benchmark.py that prints, per language, word accuracy and known-item top-5 retrieval over the T008 fixtures. Record the result in research.md R8. Text extraction in US3 starts only when every language meets 90%; for any that does not, add a second local adapter behind the port first. Depends on T005, T008.
- [X] T025 Move the document download view out of the ledger dependency: in backend/pfm/documents/api/views.py replace the `pfm.ledger.application.entries.visible_document` call with `access.can_open`, and in backend/pfm/ledger/application/entries.py make `visible_document` a thin call to `documents.application.access` (research.md R4). Existing F01 tests for download must pass unchanged.
- [X] T026 [P] Wire the module in backend/pfm/documents/infrastructure/apps.py (registry reset on startup in tests only) and backend/pfm/documents/api/urls.py, and mount the documents URLs under `/api/v1` in backend/config/urls.py
- [X] T027 Update the design system before any UI is built (Principle XII): add `UploadDropzone` and `DocumentViewer` with every state to design-system/components.md, and add script-specific font fallbacks (Devanagari, Gurmukhi, Naskh, Nastaliq) to design-system/tokens/tokens.json and its generated CSS (research.md R19)

**Checkpoint**: the schema, registry, access rules and audit helper exist; the F01 attachment flow still works unchanged.

---

## Phase 3: User Story 1 - Store a document exactly as received (Priority: P1) 🎯 MVP

**Goal**: upload PDFs, photos and spreadsheets; each is stored unaltered, encrypted and fingerprinted;
duplicates are recognised; refused, infected and failed uploads leave nothing behind.

**Independent Test**: upload three files of different formats, download each and confirm they are
byte-for-byte identical; upload one again and confirm it is recognised as a duplicate (quickstart
Scenario 1).

### Tests for User Story 1 (write first, confirm they fail)

- [X] T028 [P] [US1] Unit tests for content sniffing in backend/tests/unit/documents/test_sniff.py: every FR-001 format is recognised by content; a renamed `.exe` is refused; macro-enabled OOXML is refused; a zip bomb is refused by entry-count, total-size and ratio limits; CSV, TXT and EML are told apart; UTF-8, UTF-16 and Windows-1252 text is accepted and a file with NUL bytes is not (research.md R6)
- [X] T029 [P] [US1] Unit tests for the scanner client in backend/tests/unit/documents/test_scanner.py against an in-process fake `clamd` socket: a clean verdict, an infected verdict with a signature name, a timeout, a refused connection, and a stream larger than the chunk size (research.md R7)
- [X] T030 [P] [US1] Property tests in backend/tests/property/documents/test_roundtrip.py (Hypothesis): for arbitrary bytes, seal then open returns the input; storing the same bytes twice yields one active document; two inputs differing by one byte never merge (SC-001, SC-002)
- [X] T031 [P] [US1] Integration tests in backend/tests/integration/documents/test_upload.py with MinIO and a fake `clamd`:
  - a PDF, JPEG, PNG, HEIC, XLS, XLSX, CSV, EML, DOCX and TXT are stored, and each download hash equals the upload hash;
  - the fingerprint is recorded before any later step (the scanner is called with already-hashed input);
  - a duplicate returns `deduplicated: true`, records the extra file name, stores no second object, and is audited;
  - a 51 MB file, an unsupported type and a macro workbook are refused with 413, 415 and 415 and no row;
  - an infected file leaves a `quarantined` row with no bytes and no object, and returns `file_quarantined`;
  - a scanner outage returns 503 and stores nothing (fail closed);
  - a storage failure and a database failure each leave no row and no stray object (FR-007);
  - the stored object and the database contain no plaintext (SC-007).
- [X] T032 [P] [US1] Contract tests in backend/tests/contract/test_documents_us1.py against contracts/openapi.yaml for `POST /documents`, `GET /documents/{id}`, `PATCH /documents/{id}` (basic details), `GET /document-types`, `GET /documents` (unfiltered) and `DELETE /document-quarantine/{id}`, including the problem codes in the contract
- [X] T033 [P] [US1] Isolation tests in backend/tests/isolation/test_documents_us1.py: another household cannot read, list or de-duplicate against this household's documents, and a non-owner member lists and opens only documents they uploaded or that link to records they can see (SC-010, FR-033)
- [X] T034 [P] [US1] Integration tests for durability jobs in backend/tests/integration/documents/test_fixity.py: the fixity task re-hashes the oldest-checked documents first, records `fixity_ok`, flags a corrupted object as a failure with an audit record, and the orphan sweep deletes unreferenced objects older than 24 hours and reports rows whose object is missing (research.md R10)

### Implementation for User Story 1

- [X] T035 [US1] Extend content sniffing in backend/pfm/documents/domain/sniff.py to the full FR-001 list with macro refusal and archive limits, returning a media type or a refusal reason (research.md R6; data-model.md Document.media_type)
- [X] T036 [P] [US1] Implement the `Scanner` port and the stdlib `INSTREAM` client in backend/pfm/documents/infrastructure/scanner.py with timeouts and chunked streaming; add a settings-driven factory and a test double (research.md R7)
- [X] T037 [US1] Rework `upload` in backend/pfm/documents/application/services.py to the pipeline in research.md R5: size limit (data-model.md Document.size_bytes), sniff, SHA-256 first, duplicate check on active documents, scan, seal, store under `{tenant}/{document_id}` (data-model.md Document.storage_key), insert the document, detail and filename rows and the audit record in one transaction, read the PDF page count at upload with pypdfium2 (data-model.md Document.page_count), and best-effort object delete on failure. Return the existing document for a duplicate and record the new file name (data-model.md DocumentFilename.filename). A `quarantined` row stores the fingerprint and reason only.
- [X] T038 [US1] Add the public `store(...)` function in backend/pfm/documents/application/services.py for other modules (F03, ledger): the same pipeline with an explicit `source` and optional confirmed details, no HTTP types
- [X] T039 [US1] Implement the `load_f09_fixtures` management command in backend/pfm/documents/infrastructure/management/commands/load_f09_fixtures.py: `--sample` uploads the T008 fixtures through `documents.application.store`; `--corpus N` generates N synthetic documents across the five languages with known items for the search acceptance tests (quickstart Setup; used by the SC-004 and SC-005 tests)
- [X] T040 [US1] Implement basic details in backend/pfm/documents/application/details.py (`update_details` with optimistic `details_version`, sensitivity defaulting from the type, owner-only sensitivity override, audit before and after; data-model.md DocumentDetail.is_sensitive, DocumentDetail.details_version), `PATCH /documents/{id}` and `GET /document-types` in backend/pfm/documents/api/views.py (contracts/openapi.yaml). Suggestions and `accept_suggestions` come in US3.
- [X] T041 [P] [US1] Implement the Celery tasks `documents.fixity_check` and `documents.orphan_sweep` in backend/pfm/documents/infrastructure/tasks.py with their beat schedules (research.md R10)
- [X] T042 [US1] Implement the upload, detail, list (newest first, filtered through `access.visible_ids` for non-owner members) and quarantine-dismiss endpoints with serializers in backend/pfm/documents/api/views.py and backend/pfm/documents/api/serializers.py (contracts/openapi.yaml `/documents`, `/documents/{documentId}`, `/document-quarantine/{documentId}`). Reject unknown multipart fields (FR-028); no `Idempotency-Key` on upload (research.md R5)
- [X] T043 [P] [US1] Frontend: build the `UploadDropzone` component with every state from DESIGN_RULES.md (default, drag-over, uploading with per-file progress, stored, already exists, refused with reason, quarantined, retry, disabled) in frontend/src/components/documents/UploadDropzone.tsx, with tests in frontend/tests/documents/UploadDropzone.test.tsx. Uploads run up to 4 at a time and up to 50 per batch (FR-001).
- [X] T044 [US1] Frontend: add the library page with the upload area, the plain list and the empty state in frontend/src/app/documents/page.tsx, and a navigation entry, using the generated client only
- [X] T045 [US1] Frontend: the detail page shell with the details form (type, date, issuer, tags, notes, sensitivity) in frontend/src/app/documents/[id]/page.tsx, with tests; later stories add tabs to it
- [X] T046 [US1] Run quickstart Scenario 1 and the US1 acceptance check for SC-001, SC-002 and SC-006 (500-document round trip; 20 files averaging 2 MB stored in under 1 minute at a simulated 50 Mbit/s upload) in backend/tests/acceptance/documents/test_us1_store.py

**Checkpoint**: User Story 1 works on its own: files stored unaltered, deduplicated, scanned, with the original recoverable byte-for-byte.

---

## Phase 4: User Story 2 - Link documents to the records they prove (Priority: P1)

**Goal**: link a document to any registered record, in both directions, with an optional page or row;
F01 attachments appear in the vault with their links intact.

**Independent Test**: link one PDF to a transaction and an account, link a second document to the same
transaction, confirm both directions show the links and that unlinking is audited (quickstart
Scenario 2).

### Tests for User Story 2 (write first, confirm they fail)

- [X] T047 [P] [US2] Unit tests for link rules in backend/tests/unit/documents/test_links.py: an unknown target type is refused; a non-active document cannot be linked; the same document may link to one record at two locators but not twice at one; a locator accepts only `page`, `row` and `reference` (data-model.md DocumentLink.locator); unlinking removes one link only
- [X] T048 [P] [US2] Integration tests in backend/tests/integration/documents/test_links.py: link and unlink are audited; `for_target` returns links in both directions with labels from a registered fake target; a link to a record the caller cannot see is refused as not found
- [X] T049 [P] [US2] Integration tests for the F01 migration in backend/tests/integration/ledger/test_attachment_migration.py: every `entry_attachment` row becomes a `document_link` with `target_type = journal_entry`, `is_evidence`, `created_at` and `created_by` preserved; re-running the migration copies nothing twice; an entry's attachments read through the vault equal the pre-migration list; the ledger's attach and detach now write and remove vault links (FR-018)
- [X] T050 [P] [US2] Contract and isolation tests in backend/tests/contract/test_documents_us2.py and backend/tests/isolation/test_documents_us2.py for `/documents/{id}/links`, `/document-links/{id}` and `/records/{type}/{id}/documents`, including a member who cannot see the record

### Implementation for User Story 2

- [X] T051 [US2] Implement link services in backend/pfm/documents/application/links.py: `link`, `unlink`, `links_for_document`, `for_target` (returns links with state and marker), `labels` through the registry, all audited (research.md R3; FR-014–FR-017)
- [X] T052 [US2] Write the data migration copying `entry_attachment` into `document_link` in backend/pfm/ledger/infrastructure/migrations/0013_attachments_to_vault.py (depends on T018 and on the F02 ledger migrations 0010–0012 for its number, otherwise number it next; reversible; leaves `entry_attachment` read-only in place for one release) (research.md R4)
- [X] T053 [US2] Switch the ledger to the vault in backend/pfm/ledger/application/evidence.py and backend/pfm/ledger/application/entries.py: `attach`, `detach` and `attachments_for` call `documents.application.links` and return the marker for deleted sources. Keep the F01 API response shape for `/entries/{id}/attachments` unchanged. Update specs/001-ledger-core/data-model.md EntryAttachment to say it is read-only after this migration.
- [X] T054 [US2] Register the ledger's link targets (`journal_entry`, `ledger_account`, `person`) with `exists`, `labels` and `visible_to` built on the F01 per-member visibility rule, in backend/pfm/ledger/infrastructure/apps.py (research.md R3; `identity` stays a base module)
- [X] T055 [US2] Register the F02 targets `financial_account` and `statement` in backend/pfm/accounts/infrastructure/apps.py, and make the F02 statement-attach application function in backend/pfm/accounts/application/ create the `statement` link (evidence, with the page or row reference) in the same transaction. **Do this when F02's account and statement tables exist.** (plan.md "Changes to other modules" item 2)
- [X] T056 [US2] Implement the link endpoints in backend/pfm/documents/api/views.py: `GET/POST /documents/{id}/links`, `DELETE /document-links/{id}`, `GET /records/{targetType}/{targetId}/documents` (contracts/openapi.yaml; creating POST takes an Idempotency-Key)
- [X] T057 [P] [US2] Frontend: `LinkPicker` (a Combobox inside a Dialog composed from the inventory) in frontend/src/components/documents/LinkPicker.tsx, and the links tab on the detail page (shell from the US1 details task) in frontend/src/app/documents/[id]/page.tsx showing each record's label, page or row, and evidence flag
- [X] T058 [US2] Frontend: rewrite frontend/src/components/Attachments.tsx to use the vault API (upload and link in one step, or link an existing document) and show the "source document deleted" marker; update its existing tests
- [X] T059 [US2] Run quickstart Scenario 2 in backend/tests/acceptance/documents/test_us2_links.py

**Checkpoint**: Stories 1 and 2 work; F01 attachments live in the vault with their links.

---

## Phase 5: User Story 3 - Find a document fast (Priority: P1)

**Goal**: confirmed details with suggestions, text extraction in five languages, and search and filters
that find the right document in seconds, with highlighted matches.

**Independent Test**: with 1,000 sample documents loaded, search for words that appear only inside one
scanned receipt and confirm it is returned in the top 5 (quickstart Scenario 3).

### Tests for User Story 3 (write first, confirm they fail)

- [X] T060 [P] [US3] Unit tests for the tokeniser in backend/tests/unit/documents/test_tokenise.py with fixtures in all five scripts: NFKC and case folding, removal of zero-width characters, Arabic Yeh/Kaf/Heh folding, harakat and tatweel removal, digit folding from Arabic-Indic, Devanagari and Gurmukhi digits, Devanagari nukta, the danda as a word break, and idempotence (research.md R13)
- [X] T061 [P] [US3] Unit tests for suggestion rules in backend/tests/unit/documents/test_suggest.py: type from file name and keywords in each language; the document date near trigger phrases; the issuer from a known-issuer list; every suggestion carries `field`, `confidence`, `source` and rules version (data-model.md DocumentSuggestion.field, DocumentSuggestion.confidence); nothing is returned as a confirmed value
- [X] T062 [P] [US3] Property tests in backend/tests/property/documents/test_search.py (Hypothesis): the blind-token query finds every document containing a term in any folded variant and no document lacking it; a phrase query requires adjacency; the tokeniser is stable under diacritic and digit variants; a different tenant key yields different tokens
- [X] T063 [P] [US3] Integration tests for extraction in backend/tests/integration/documents/test_extraction.py with real Tesseract and the T008 fixtures: a text-layer PDF uses the layer and no OCR; an image-only PDF and a phone-photo image are OCR'd per page; XLSX, XLS, DOCX, EML, CSV and TXT yield text; a blurred photo ends `no_text`; a page failure ends `partial` with `failed_pages`; a failure ends `failed` and is retryable; the text is stored sealed and the search vector holds no readable word; large documents commit per batch of pages (data-model.md DocumentText.status, DocumentText.sealed_text, DocumentText.failed_pages)
- [X] T064 [P] [US3] Integration tests for search and details in backend/tests/integration/documents/test_search_api.py: ranking by weight class; filters by type, issuer, date range, tag, sensitivity, lock status, linked record and person; bin documents never appear (FR-022); a member's results are limited by access rules; a sensitive document's matching snippet is withheld without re-authentication; right-to-left snippets keep their order; `PATCH` details applies `accept_suggestions`, enforces `details_version`, audits before and after, and never changes the stored file (FR-010)
- [X] T065 [P] [US3] Contract and isolation tests in backend/tests/contract/test_documents_us3.py and backend/tests/isolation/test_documents_us3.py for `GET /documents` with every filter, `PATCH /documents/{id}`, `POST /documents/{id}/extraction` and `GET /document-types`; cross-household and cross-member search never leak a result or a snippet
- [X] T066 [P] [US3] Acceptance test in backend/tests/acceptance/documents/test_us3_search.py on the generated 10,000-document corpus (`load_f09_fixtures --corpus 10000`): for each of the five languages the known item is in the top 5 at least 90% of the time and results return in under 2 seconds (SC-004); 95% of documents of up to 20 pages finish extraction within 2 minutes (SC-005)

### Implementation for User Story 3

- [X] T067 [US3] Implement the tokeniser in backend/pfm/documents/domain/tokenise.py with its folding tables as data in backend/pfm/documents/domain/reference/folding_v1.json and an `INDEX_VERSION` constant (research.md R13)
- [X] T068 [P] [US3] Implement suggestion rules in backend/pfm/documents/domain/suggest.py with a versioned rule set in backend/pfm/documents/domain/reference/suggestion_rules_v1.json (research.md R12)
- [X] T069 [P] [US3] Add DocumentSuggestion (data-model.md DocumentSuggestion.field, DocumentSuggestion.value, DocumentSuggestion.confidence, DocumentSuggestion.source, DocumentSuggestion.rules_version), DocumentText (data-model.md DocumentText.status, DocumentText.sealed_text, DocumentText.pages_done, DocumentText.pages_total, DocumentText.engine, DocumentText.languages, DocumentText.mean_confidence, DocumentText.error) and DocumentSearch (data-model.md DocumentSearch.vector, DocumentSearch.index_version) with RLS and the GIN index in backend/pfm/documents/infrastructure/models.py and backend/pfm/documents/infrastructure/migrations/0006_text_search.py
- [X] T070 [US3] Implement the text readers in backend/pfm/documents/infrastructure/recognizer.py and backend/pfm/documents/infrastructure/extractors/ (`pdf.py` with pypdfium2 text layer and page rendering, `image.py` with EXIF orientation and HEIC, `spreadsheet.py` with openpyxl and xlrd, `docx.py` and `eml.py` with defusedxml and the stdlib, `text.py` for CSV and TXT). Everything works on in-memory bytes; OCR goes over stdin and stdout (research.md R8)
- [X] T071 [US3] Implement the `documents.extract_text` Celery task on its own queue in backend/pfm/documents/infrastructure/tasks.py and the application service in backend/pfm/documents/application/extraction.py: per-page text layer then OCR, parallel pages, commit per batch, seal the text under the document's data key, build the blind-token `tsvector` with weights (A: type, issuer, tags, file name; B: notes; D: body), replace the suggestions, and set page count and status. Enqueue it after upload commit in `services.upload` (T037).
- [X] T072 [US3] Implement search in backend/pfm/documents/application/search.py: query parsing (AND terms, quoted phrases), HMAC query tokens with the per-tenant search key, `tsquery` literals, `ts_rank_cd`, all filters, cursor pagination, access filtering through `access.visible_ids` for members, and snippet generation by decrypting only the result page's text and re-tokenising to find highlight ranges, withheld for sensitive documents without recent re-authentication (research.md R11, R13; FR-021, FR-022)
- [X] T073 [US3] Extend details in backend/pfm/documents/application/details.py (the basic `update_details` exists from US1): add optimistic `details_version`, `accept_suggestions`, sensitivity defaulting from the type and owner-only override, audit with before and after, and the "needs details" flag (data-model.md DocumentDetail.is_sensitive; FR-008–FR-011)
- [X] T074 [US3] Implement the endpoints in backend/pfm/documents/api/views.py: the filtered `GET /documents`, `PATCH /documents/{id}` with `accept_suggestions`, `POST /documents/{id}/extraction` (retry), and the extended `GET /documents/{id}` (suggestions, extraction, text preview) (contracts/openapi.yaml)
- [X] T075 [US3] Add the scheduled re-index task `documents.reindex` in backend/pfm/documents/infrastructure/tasks.py that rebuilds vectors when `index_version` differs from `INDEX_VERSION` (research.md R13)
- [X] T076 [P] [US3] Frontend: `ExtractionStatusBadge` (icon plus word, never colour alone) and `SearchSnippet` (`<bdi dir="auto">` with `<mark>`) in frontend/src/components/documents/, with tests including an Urdu and a Pashto snippet
- [X] T077 [US3] Frontend: search box, filter drawer, results list with snippets, "needs details" queue, and the details form with accepted suggestions on the detail page, in frontend/src/app/documents/page.tsx and frontend/src/app/documents/[id]/page.tsx. Every text container sets `dir="auto"` (research.md R19)
- [ ] T078 [P] [US3] Playwright tests with axe in light and dark mode in frontend/tests/e2e/documents-search.spec.ts: search in each script, filters, a document with no searchable text, and a right-to-left snippet
- [ ] T079 [US3] Run quickstart Scenario 3 and the benchmark (T024) once more on the final extraction code; record the figures in research.md R8

**Checkpoint**: Stories 1–3 work: store, link and find, in five languages.

---

## Phase 6: User Story 4 - View and download securely (Priority: P2)

**Goal**: open a document page by page on desktop and phone, download the identical original, and
require re-authentication for sensitive documents, with every access recorded.

**Independent Test**: open a PDF and an image, download both and compare fingerprints; mark one
sensitive and confirm re-authentication is required and the access is audited (quickstart Scenario 4).

### Tests for User Story 4 (write first, confirm they fail)

- [X] T080 [P] [US4] Unit tests for view tokens in backend/tests/unit/documents/test_view_tokens.py: a token is bound to user and document, expires after 15 minutes, and is rejected when tampered or used for another document
- [X] T081 [P] [US4] Integration tests in backend/tests/integration/documents/test_viewing.py: a PDF page and an image render as WebP at the requested width; a HEIC document is decoded; EXIF orientation is applied to the rendering but the stored bytes are unchanged; a spreadsheet returns `not_viewable_in_app`; page responses are `private, no-store`; download returns the original bytes with `nosniff` and an attachment disposition; a sensitive document without recent re-authentication returns `reauthentication_required` on open and download; every open and download writes an audit record, including for a non-owner member; opening a locked document returns `document_locked` (FR-023–FR-025)
- [X] T082 [P] [US4] Contract and isolation tests in backend/tests/contract/test_documents_us4.py and backend/tests/isolation/test_documents_us4.py for `/documents/{id}/open`, `/documents/{id}/pages/{page}` and `/documents/{id}/download`, including cross-household and cross-member requests and a stolen view token used by another user
- [X] T083 [P] [US4] Acceptance test in backend/tests/acceptance/documents/test_us4_view.py for SC-001 (download hash equals upload hash across all formats) and SC-009 (every open and download audited)

### Implementation for User Story 4

- [X] T084 [P] [US4] Implement page rendering in backend/pfm/documents/infrastructure/renderer.py with pypdfium2 and Pillow (WebP output, width limits 200–2400, EXIF transpose, `pillow-heif`), working on in-memory bytes (research.md R9)
- [X] T085 [US4] Implement `open` and view tokens in backend/pfm/documents/application/viewing.py: visibility check, re-authentication for sensitive documents, the `open` audit record, a Django-signing token bound to user and document with a 15-minute expiry, accepted only in the `X-View-Token` header, and page rendering that never persists a rendering (research.md R9, R11)
- [X] T086 [US4] Implement download in backend/pfm/documents/application/viewing.py and the endpoints `POST /documents/{id}/open`, `GET /documents/{id}/pages/{page}` and `GET /documents/{id}/download` in backend/pfm/documents/api/views.py, replacing the F01 download view and keeping its URL working as an alias for one release
- [X] T087 [US4] Frontend: build the `DocumentViewer` component (page images, previous and next, zoom, prefetch of the next page; each page is fetched as a blob with the header) with every state (loading, error, locked, re-authentication needed, not viewable) in frontend/src/components/documents/DocumentViewer.tsx, and wire it with a re-authentication prompt and the Download button into frontend/src/app/documents/[id]/page.tsx
- [ ] T088 [P] [US4] Playwright tests with axe, light and dark mode and a phone viewport, in frontend/tests/e2e/documents-viewer.spec.ts
- [X] T089 [US4] Run quickstart Scenario 4

**Checkpoint**: Stories 1–4 work: documents can be opened and downloaded safely.

---

## Phase 7: User Story 5 - Handle password-protected files (Priority: P2)

**Goal**: store protected statements as received, unlock them to view and search, and optionally
remember the password per issuer and type without ever displaying it.

**Independent Test**: upload a protected PDF, confirm it is stored as received and marked locked,
unlock it, confirm text is extracted and searchable, and confirm the password is not stored unless
the owner opted in (quickstart Scenario 5).

### Tests for User Story 5 (write first, confirm they fail)

- [X] T090 [P] [US5] Unit tests in backend/tests/unit/documents/test_unlockers.py: a user-password PDF is detected as locked; an owner-password-only PDF is not; encrypted OOXML and OLE files are detected; a wrong password raises a typed error; a right one returns the readable bytes in memory only
- [X] T091 [P] [US5] Integration tests in backend/tests/integration/documents/test_passwords.py with Redis:
  - a locked PDF is stored as received with the fingerprint of the protected bytes and status `locked`;
  - a wrong password stores nothing but an audit record, and 10 wrong attempts per hour per document return 429;
  - a right password creates a 30-minute grant, queues extraction, and searches find the text, while the stored original stays protected;
  - `remember` stores a wrapped secret scoped to issuer and type with a label (data-model.md SavedFilePassword.issuer_key, SavedFilePassword.doc_type, SavedFilePassword.label, SavedFilePassword.wrapped_secret); a sixth password for one scope is refused;
  - the next upload with the same issuer and type is unlocked automatically; one without a known scope stays locked until details are confirmed, then unlocks;
  - removing a saved password deletes the row and later uploads stay locked;
  - the password appears in no response, audit record, log line, export or database column (SC-008).
- [X] T092 [P] [US5] Contract tests in backend/tests/contract/test_documents_us5.py for `/documents/{id}/unlock` and `/file-passwords*`, plus a schema scan asserting no response schema has a password-like field and no request schema accepts net-banking credentials, OTPs, PINs or CVVs (FR-028, SC-008); and isolation tests in backend/tests/isolation/test_documents_us5.py

### Implementation for User Story 5

- [X] T093 [P] [US5] Add SavedFilePassword with RLS, the label uniqueness, and the five-per-scope trigger in backend/pfm/documents/infrastructure/models.py and backend/pfm/documents/infrastructure/migrations/0007_saved_file_password.py (data-model.md SavedFilePassword.issuer_key, SavedFilePassword.doc_type, SavedFilePassword.label, SavedFilePassword.last_success_at)
- [X] T094 [US5] Implement the unlockers in backend/pfm/documents/infrastructure/unlockers.py: PDF password check with pypdfium2 and Office password check with `msoffcrypto-tool`, in memory only (research.md R14)
- [X] T095 [US5] Implement passwords in backend/pfm/documents/application/passwords.py: lock detection at upload (set `is_locked`, text status `locked`), the unlock grant in Redis sealed under the tenant key with a 30-minute TTL and cleanup on logout, wrong-attempt rate limiting, `remember` through `documents.application.keys.wrap(purpose="file-password")`, scoped auto-unlock with the most recent success first, and removal. There is no function that returns a saved password (research.md R14; FR-026, FR-027)
- [X] T096 [US5] Make extraction and rendering use the unlock grant or an auto-unlock in backend/pfm/documents/application/extraction.py and backend/pfm/documents/application/viewing.py, make extraction record status `locked` and stop for a locked document with no grant, and re-run auto-unlock when issuer and type are confirmed in `update_details` (T073)
- [X] T097 [US5] Implement `POST /documents/{id}/unlock` and `GET /file-passwords`, `DELETE /file-passwords/{id}` in backend/pfm/documents/api/views.py (contracts/openapi.yaml; `password` is write-only; audit never records it)
- [X] T098 [P] [US5] Frontend: the unlock dialog with the "remember for this issuer" option on the detail page, the locked state in the list, and the saved-passwords list (labels and scope only, remove button) in frontend/src/app/settings/vault/page.tsx
- [X] T099 [US5] Run quickstart Scenario 5 and the SC-008 check across every screen, API response, export and log in backend/tests/acceptance/documents/test_us5_passwords.py

**Checkpoint**: Stories 1–5 work: protected statements are usable without weakening their protection.

---

## Phase 8: User Story 6 - Keep newer versions without losing old ones (Priority: P3)

**Goal**: mark a document as superseding another, keep both, show the newest by default, correct
details without touching the file, and expose expiry dates for reminders.

**Independent Test**: upload a 2025 policy and a 2026 renewal, mark the second as superseding the
first, and confirm both are retained, linked, and the newer is the default (quickstart Scenario 6).

### Tests for User Story 6 (write first, confirm they fail)

- [X] T100 [P] [US6] Unit tests for version chains in backend/tests/unit/documents/test_versions.py: a chain is linear; a cycle is refused; a document cannot supersede itself or a document of another household; a binned member is skipped when reading a chain; bridging on purge keeps the chain linear
- [X] T101 [P] [US6] Property tests in backend/tests/property/documents/test_version_chains.py (Hypothesis): any sequence of supersede and unsupersede operations leaves every chain acyclic, with at most one successor per document
- [X] T102 [P] [US6] Integration tests in backend/tests/integration/documents/test_versions.py: the list shows only chain heads by default and all versions with `include_superseded=true`; the detail page returns the whole chain oldest first; supersede and unsupersede are audited; an attempt to replace stored content by the API or by a direct `UPDATE` is refused; `GET /document-vault/expiries` returns documents with `expires_on` or `renew_by` up to a date and never returns bin documents (FR-012, FR-013, FR-004)
- [X] T103 [P] [US6] Contract and isolation tests in backend/tests/contract/test_documents_us6.py and backend/tests/isolation/test_documents_us6.py for `supersedes_id` in `PATCH /documents/{id}` and `GET /document-vault/expiries`

### Implementation for User Story 6

- [X] T104 [US6] Implement chain rules in backend/pfm/documents/domain/versions.py (cycle check, head, chain order, bridging) (research.md R15; data-model.md DocumentDetail.supersedes_id)
- [X] T105 [US6] Apply supersede and unsupersede in `update_details` in backend/pfm/documents/application/details.py, add `is_latest_version`, `superseded_by_id` and `versions` to the detail response, and default the list to chain heads in backend/pfm/documents/application/search.py
- [X] T106 [P] [US6] Implement `upcoming(until)` in backend/pfm/documents/application/expiry.py and `GET /document-vault/expiries` in backend/pfm/documents/api/views.py (research.md R12; FR-013)
- [X] T107 [P] [US6] Frontend: the versions tab and the "this replaces…" action on the detail page, and the expiry and renewal fields on the details form, in frontend/src/app/documents/[id]/page.tsx
- [X] T108 [US6] Run quickstart Scenario 6

**Checkpoint**: Stories 1–6 work: history of changing documents is kept and visible.

---

## Phase 9: User Story 7 - Delete or export, with evidence protected (Priority: P3)

**Goal**: delete a document to a restorable bin, protect evidence with a preview, re-authentication
and a retained marker, purge verifiably, and export the whole vault.

**Independent Test**: delete an unlinked document and confirm it goes to the bin and is permanently
removed after the retention period; delete one linked to posted entries and confirm the warning, the
re-authentication and the evidence-deleted marker; export everything and confirm the archive matches
the vault (quickstart Scenario 7).

### Tests for User Story 7 (write first, confirm they fail)

- [X] T109 [P] [US7] Unit tests for impact and retention rules in backend/tests/unit/documents/test_impact.py and backend/tests/unit/documents/test_retention.py: a person-only or unlinked document is a light delete; any other link makes it a heavy delete; the impact token changes when links change; purge-due and backup-retention dates are computed correctly (research.md R15; data-model.md Document.binned_at)
- [X] T110 [P] [US7] Property test in backend/tests/property/documents/test_heavy_delete.py (Hypothesis): after a heavy delete every link of the document is `document_deleted` with its snapshot, and restore returns every link to `active`
- [X] T111 [P] [US7] Integration tests in backend/tests/integration/documents/test_bin.py:
  - delete moves the document to the bin, removes it from search and lists, and records `binned_at` and `binned_by`;
  - the impact preview lists linked records with labels, flags evidence, and carries the backup-retention days (FR-032c);
  - a heavy delete without re-authentication, without the impact token, or with a stale token is refused;
  - links flip to `document_deleted` and `for_target` returns the marker with fingerprint, type and date;
  - restore reverses it; restore while an active copy exists merges links and filenames and repoints chains, then purges the binned copy;
  - the daily purge removes the object (confirmed by a `HEAD`), text, vector, suggestions, filenames and details, writes the tombstone, and audits the verification;
  - permanent delete from the bin needs re-authentication and the retention acknowledgement;
  - a purge writes a backup tombstone (data-model.md BackupTombstone.storage_key, BackupTombstone.purged_at).
- [X] T112 [P] [US7] Integration tests for export in backend/tests/integration/documents/test_export.py: the request needs re-authentication; the token expires after 10 minutes and is bound to one user; the streamed ZIP holds every active original byte-identical, `index.json`, `index.csv` and a `manifest.sha256` whose hashes verify; bin and quarantined documents, saved passwords and extracted text are absent; request and completion are audited with count and bytes (FR-031, SC-008)
- [X] T113 [P] [US7] Contract and isolation tests in backend/tests/contract/test_documents_us7.py and backend/tests/isolation/test_documents_us7.py for `DELETE /documents/{id}`, `/documents/{id}/deletion-impact`, `/document-bin*`, `/document-exports*` and `/document-quarantine/{id}`

### Implementation for User Story 7

- [X] T114 [P] [US7] Implement impact and retention rules in backend/pfm/documents/domain/impact.py and backend/pfm/documents/domain/retention.py
- [X] T115 [P] [US7] Add BackupTombstone (data-model.md BackupTombstone.storage_key, BackupTombstone.purged_at, BackupTombstone.copy_deleted_at), an operational table not tenant-owned, in backend/pfm/documents/infrastructure/models.py and backend/pfm/documents/infrastructure/migrations/0008_backup_tombstone.py
- [X] T116 [US7] Implement the bin in backend/pfm/documents/application/bin.py: `deletion_impact`, `delete` (light and heavy paths, marker flip in one transaction), `restore` with duplicate merge, `purge` with storage verification and tombstones, and `purge_now` from the bin (research.md R15; FR-029, FR-030)
- [X] T117 [US7] Implement the Celery task `documents.purge_due` in backend/pfm/documents/infrastructure/tasks.py with a daily beat schedule, and make `for_target` and the ledger's attachment read return markers (links.py from T051)
- [X] T118 [US7] Implement streaming export in backend/pfm/documents/application/export.py (signed 10-minute token, one original decrypted at a time into a non-seekable `zipfile`, index and manifest) and the endpoints `DELETE /documents/{id}`, `GET /documents/{id}/deletion-impact`, `GET /document-bin`, `POST /document-bin/{id}/restore`, `DELETE /document-bin/{id}`, `POST /document-exports` and `GET /document-exports/{token}` in backend/pfm/documents/api/views.py. Give the export route a longer gunicorn timeout in the deployment settings (research.md R16)
- [X] T119 [P] [US7] Frontend: `DeletionImpactDialog` (affected records, evidence count, backup-retention sentence, re-authentication and confirmation), the bin page with restore and "delete permanently" in frontend/src/app/documents/bin/page.tsx, and the export action in frontend/src/app/settings/vault/page.tsx
- [ ] T120 [P] [US7] Playwright tests with axe in light and dark mode in frontend/tests/e2e/documents-delete.spec.ts: light delete, heavy delete with confirmation, restore, permanent delete warning, and the marker shown on an entry
- [X] T121 [US7] Run quickstart Scenario 7 in backend/tests/acceptance/documents/test_us7_delete_export.py

**Checkpoint**: all seven user stories work.

---

## Phase 10: Backup, recovery and vault health (FR-032a–FR-032c, SC-011)

**Purpose**: encrypted off-site backups, retention, the tested restore, and a visible health panel.
Not a user story; it depends on purge tombstones (T115) and applies to everything stored.

- [X] T122 [P] Unit tests for backup retention in backend/tests/unit/documents/test_backup_retention.py: dumps older than 90 days are selected for deletion; an object copy is selected only when its tombstone is older than 90 days (research.md R17; FR-032c)
- [X] T123 [P] Integration tests in backend/tests/integration/documents/test_backup.py against a second MinIO bucket and a scratch database: `documents_backup_run` writes an `age`-encrypted dump named `db-YYYY-MM-DD.dump.age` and copies only missing objects; the server never holds the private key; retention deletes old dumps and tombstoned object copies; `backup_restore_test` restores the dump into a scratch database, fetches every object, decrypts, hashes, and reports 100% of documents older than 24 hours before the backup point byte-identical with their details and links present; a corrupted object makes the run fail with a reason (SC-011)
- [X] T124 [P] Add BackupRun (data-model.md BackupRun.kind, BackupRun.status, BackupRun.started_at, BackupRun.finished_at, BackupRun.db_dump_name, BackupRun.objects_copied, BackupRun.documents_checked, BackupRun.failures, BackupRun.reason), an operational table not tenant-owned, in backend/pfm/documents/infrastructure/models.py and backend/pfm/documents/infrastructure/migrations/0009_backup_run.py
- [X] T125 Implement backup in backend/pfm/documents/infrastructure/backup.py (`pg_dump -Fc` piped through `age` to the second location, `rclone copy --immutable` of new objects, retention and tombstone deletion, restore test) and the management commands `documents_backup_run` and `backup_restore_test` in backend/pfm/documents/infrastructure/management/commands/; schedule the daily backup and the quarterly restore test as Celery beat tasks in backend/pfm/documents/infrastructure/tasks.py (research.md R17)
- [X] T126 Implement vault health in backend/pfm/documents/application/health.py and `GET /document-vault/health` in backend/pfm/documents/api/views.py: counts, extraction status counts, last backup and restore test, integrity figures, and alerts for a backup older than 36 hours, a failed backup or restore test, and any fixity failure (FR-032b; contracts/openapi.yaml `VaultHealth`)
- [X] T127 [P] Frontend: the vault health panel and alert banner in frontend/src/app/settings/vault/page.tsx and the library page header, composed from Alert, Card and Badge
- [X] T128 [P] Write the backup and key-escrow runbook in docs/operations/document-vault-backup.md: where the second location is, the offline escrow of `DOCUMENT_MASTER_KEY` and the `age` private key, how to restore from backup plus escrow only, and how often the owner checks the health panel
- [X] T129 Run quickstart Scenario 8 in backend/tests/acceptance/documents/test_backup.py

---

## Phase 11: Polish & Cross-Cutting Concerns

- [X] T130 [P] Write the SC-007 inspection test in backend/tests/acceptance/documents/test_storage_inspection.py: scan the object bucket and a `pg_dump` for readable document content, extracted text, search words and saved passwords across a corpus covering every format and an identity-style document; none may be found
- [X] T131 [P] Write the SC-010 isolation sweep in backend/tests/isolation/test_documents_all_endpoints.py: every documents endpoint, the page stream, the export stream and search are exercised across households and across member roles, and the test fails if a new route is not covered
- [X] T132 [P] Write the FR-034 test in backend/tests/acceptance/documents/test_no_external_calls.py: with all outbound network access blocked except the internal Postgres, Redis, object-store and `clamd` hosts, upload, extraction, viewing, unlock, export and backup all succeed and no other connection is attempted
- [ ] T133 [P] Add the SC-003 usability script and a recorded checklist in specs/003-document-vault/checklists/usability.md (5 participants, 1,000-document vault, 30-second target)
- [ ] T134 [P] Mutation-test the tokeniser and the access rules with mutmut and record the result in specs/003-document-vault/research.md R20 (recommended by Principle IX)
- [X] T135 [P] Update docs/architecture.md for the vault's module boundaries, the link-target registry, and the backup design; update docs/requirements/requirements-register.md and docs/requirements/feature-catalogue.md F09 status
- [X] T136 Record the F01 download alias (T086) removal and the `entry_attachment` table removal as dated follow-ups for the release after this one, in specs/003-document-vault/plan.md "Changes to other modules" (they are not done in this feature)
- [ ] T137 Run the full gate set in order and report estimate versus actual time for each: `pytest --cov --cov-branch --cov-fail-under=100`, `lint-imports ../.importlinter`, `ruff check`, `mypy .`, the nightly property profile, `pytest tests/acceptance/documents tests/isolation tests/contract`, `pnpm lint`, `pnpm test --coverage`, `pnpm playwright test documents` (quickstart "Automated gates")
- [ ] T138 Walk through quickstart Scenarios 1–9 end to end on the synthetic fixtures and confirm the "Definition of done" list in quickstart.md

---

## Dependencies & Execution Order

### Phase dependencies

- **Phase 1 (Setup)**: no dependencies. T005 needs Docker; T008 needs T001.
- **Phase 2 (Foundational)**: depends on Phase 1. Blocks every user story. Only T024 (the OCR gate)
  is allowed to finish later, because it blocks only text extraction in US3 (T070–T071).
- **US1 (Phase 3)**: depends on Phase 2. The MVP.
- **US2 (Phase 4)**: depends on Phase 2 and US1 (it needs stored documents). T055 also needs F02.
- **US3 (Phase 5)**: depends on US1. Its details and search parts do not need US2, but member
  visibility in search (T072) uses the registry and links from US2, so finish US2 first.
- **US4 (Phase 6)**: depends on US1. Locked-document handling in T085 is completed by US5.
- **US5 (Phase 7)**: depends on US1 and US3 (extraction) and US4 (viewing).
- **US6 (Phase 8)**: depends on US3 (details and list).
- **US7 (Phase 9)**: depends on US2 (links and markers) and US3 (search exclusion). Uses US4 for
  re-authentication helpers.
- **Phase 10 (Backup)**: depends on T115 (tombstones) and US1; best done after US7.
- **Phase 11 (Polish)**: depends on all the phases you want shipped.

### Within each user story

- Tests first, and confirm they fail.
- Domain and migrations, then application services, then API endpoints, then frontend.
- Frontend tasks need `pnpm generate:api` (T009) re-run after backend contract changes.

### Parallel opportunities

- Phase 1: T002–T007 and T009 can run together after T001.
- Phase 2 tests T010–T014 together; T017, T018, T019 and T026 together once T016 is done.
- US1: T028–T034 (tests) together; T036, T041 and T043 together.
- US3: T060–T066 (tests) together; T068, T069, T076 and T078 together; the OCR gate (T024) can run in
  the background while US1 and US2 are built.
- US4 and US6 can proceed in parallel after US3; US5 follows US4.

#### Parallel example: User Story 1

```text
Task: "T028 Sniffing unit tests in backend/tests/unit/documents/test_sniff.py"
Task: "T029 Scanner client unit tests"
Task: "T030 Round-trip property tests"
Task: "T031 Upload integration tests"
Task: "T036 Scanner client in backend/pfm/documents/infrastructure/scanner.py"
Task: "T043 UploadDropzone component"
```

#### Parallel example: User Story 3

```text
Developer A: T067, T070–T072 (tokeniser, extraction, search)
Developer B: T068, T069, T073, T076–T078 (suggestions, details, frontend)
Shared files to coordinate: backend/pfm/documents/infrastructure/models.py (T069), tasks.py (T071, T075), views.py (T074)
```

---

## Implementation Strategy

### MVP first (US1 only)

1. Phase 1: Setup. Start T024's fixtures (T008) early.
2. Phase 2: Foundational (the OCR gate can wait).
3. Phase 3: US1.
4. Stop and validate with quickstart Scenario 1 and the gates. F03 can already store its originals.

### Incremental delivery

1. MVP (US1) → US2 links (F01 attachments move into the vault) → US3 search. These are the P1
   stories: evidence is kept, linked and findable.
2. US4 viewing and US5 locked statements: the P2 stories, needed before F03 handles protected
   statements.
3. US6 versions and US7 delete and export: the P3 stories, for completeness and owner control.
4. Phase 10 backup and recovery, then Phase 11 polish. Do Phase 10 before relying on the vault for
   real documents.

---

## Notes

- Every test task must fail before its implementation task starts (Principle IX).
- Commit after each task or logical group, and keep migrations reversible (the F01 attachment copy is
  reversible and leaves `entry_attachment` in place).
- Never put real documents, statements, account numbers or names in the repository. Fixtures go only
  in tests/fixtures/anonymised/f09/ and are fully synthetic.
- UI tasks follow DESIGN_RULES.md: tokens only, components first, icon plus label for status, and
  `dir="auto"` on text that can be right-to-left.
- Never add a field that can carry a net-banking credential, OTP, PIN or CVV, and never add an API
  that returns a saved file password.
