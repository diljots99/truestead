# Implementation Plan: Document Vault

**Branch**: `003-document-vault` (spec directory; no git branch created) | **Date**: 2026-12-01 |
**Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/003-document-vault/spec.md`

## Summary

F09 is the one place every household document lives: statements, receipts, loan agreements,
policies, identity papers and more. Each document is stored exactly as received, encrypted,
identified by a content fingerprint, scanned for malware, linked to the records it proves, and made
searchable in English, Hindi, Punjabi, Urdu and Pashto. It is the evidence store behind the ledger
(Principle II) and the place F03 ingestion puts every original.

The approach (see [research.md](research.md)):

- It grows the existing `pfm.documents` module (F01 R12), which imports no other business module.
  A **database trigger makes stored content immutable**; a partial unique index de-duplicates active
  documents by fingerprint; new documents are stored under their own id so "in the bin plus
  uploaded again" works.
- **One link table is the single home of every document-to-record relationship.** Record types are
  added through a small **link-target registry** that the owning modules register in their `apps.py`,
  so the vault never imports ledger, accounts or any later module. F01's attachments migrate into
  it in two backward-compatible steps.
- **Upload is scan-then-store**, one file per request: type by content, SHA-256 first, duplicate
  check, ClamAV, envelope encryption, one transaction. An infected file leaves only a quarantine
  record with no bytes. A scanner outage fails closed.
- **Text** comes from the PDF text layer where there is one and from local **Tesseract** OCR
  (`eng`, `hin`, `pan`, `urd`, `pus`) elsewhere, in Celery, behind a `TextRecognizer` port. An early
  benchmark spike proves SC-004 per language before the extraction code is built out.
- **Search is PostgreSQL**, with a pure-Python multi-script tokeniser and **keyed-hash ("blind")
  tokens**: no readable word or sealed text ever sits in the database, matching is whole-word, and
  snippets are decrypted only for the results on screen.
- **Viewing is server-rendered page images** (no PDF or image engine in the browser, and passwords
  never leave the server). Sensitive documents need recent re-authentication; every open,
  download, unlock and export is audited.
- **Password-protected files** are stored as received. An unlock grant lives briefly on the server; a
  password is saved only on opt-in, wrapped, scoped to issuer and type, and **no endpoint can ever
  return it**.
- **Deletion** goes to a 30-day bin; deleting evidence needs re-auth and confirmation and leaves a
  "source document deleted" marker with fingerprint, type and date; purge is verified.
- **Export streams a ZIP** without staging a copy. **Backup** is a daily encrypted dump plus an
  object copy to a second location, 90-day retention, a quarterly full restore test, and a visible
  health panel.
- The API contract comes first, in [contracts/openapi.yaml](contracts/openapi.yaml).

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript 5 `strict` on Node 22 LTS (frontend). Same as
F01 and F02.

**Primary Dependencies**:
- Backend: Django 5.2 LTS, DRF 3.16, drf-spectacular, django-allauth (re-auth), Celery 5 and Redis 7
  (extraction, purge, fixity, backup), `cryptography`, `boto3`, `defusedxml`. **New** (research R21):
  `pypdfium2`, `Pillow`, `pillow-heif`, `openpyxl`, `xlrd`, `msoffcrypto-tool`. System tools in the
  worker image: Tesseract 5 with `tessdata_best` (`eng`, `hin`, `pan`, `urd`, `pus`), `rclone`, `age`,
  `postgresql-client`. A ClamAV service in Docker Compose.
- Frontend: Next.js 16, React 19, openapi-typescript and openapi-fetch, React Hook Form with Zod,
  and the Truestead design system. **No new dependency.**

**Storage**: PostgreSQL 17 (details, links, sealed text, search vectors with GIN, saved-password
ciphertext) with row-level security on every tenant table; S3-compatible object storage (MinIO in
development) for envelope-encrypted originals; Redis for unlock grants. A second S3-compatible
location for backups.

**Testing**: pytest, pytest-django, pytest-cov (100% line and branch), Hypothesis (round trip,
de-duplication, tokeniser, blind-token search, version chains), Testcontainers-Postgres and MinIO, a
fake `clamd`, real Tesseract in CI, schemathesis, import-linter; Vitest with Testing Library and
Playwright with axe (frontend).

**Target Platform**: Linux containers (Docker Compose); mobile-friendly PWA.

**Project Type**: Web application (Django API + Next.js frontend in one repository), as in F01.

**Performance Goals** (from the spec's success criteria):
- Batch of 20 statement files stored in under 1 minute (SC-006): about 3 s per file of hashing,
  scanning, sealing and storing, four in parallel.
- Text extraction finished within 2 minutes for 95% of documents up to 20 pages (SC-005): text layer
  first, OCR pages in parallel.
- Known-item search over 10,000 documents returns in under 2 seconds with the target in the top 5 at
  least 90% of the time, per language (SC-004).
- A page view renders in about 0.3 s or less.
- Owner finds a known document within 30 seconds in 90% of attempts in a 1,000-document vault
  (SC-003).

**Constraints**:
- Original content is never altered or replaced, enforced in the database.
- Nothing readable (content, text, words, passwords) in object storage or a database dump (SC-007).
- No document content leaves the platform: no external OCR, scanner, search or AI service (FR-034).
- Passwords are never returned by any endpoint, export or log (SC-008).
- Every open, download, unlock, delete, restore, export and link change is audited (SC-009).
- At most 24 hours of uploads lost; backups kept 90 days; restore tested quarterly (SC-011).
- 100% coverage gate. OWASP ASVS Level 2.

**Scale/Scope**: One household; 1,000 documents in the first year, up to 10,000 in the test corpus;
files up to 50 MB; batches of 50; five languages; four frontend routes (library, detail, bin, vault
settings) and the reworked attachments panel.

**Dependency on F01 and F02**: F01 US8 (attachments) is implemented and is migrated, not replaced.
F02 is needed only for the `financial_account` and `statement` link targets; the vault works with
the F01 targets alone, and F02 tasks register theirs. `/speckit-tasks` must order the F02
registration after F02's account and statement tables exist.

No item in this section is left as NEEDS CLARIFICATION; decisions are recorded in research.md
(R1–R21). The one genuine unknown, OCR accuracy for Urdu and Pashto, is handled by a measurable
gate (R8), not left open.

## Requirements coverage

| Requirements | Where it is designed |
|---|---|
| FR-001 formats and limits | R5, R6; `POST /documents` |
| FR-002, FR-004 fingerprint first, unaltered, immutable | R2 (trigger), R5; data-model `Document` constraints |
| FR-003 de-duplication | R2 (partial unique index), R5 step 4 |
| FR-005 malware | R5, R7 |
| FR-006 encryption | R5 step 6 (F01 envelope scheme), R13 (sealed text) |
| FR-007 all-or-nothing | R5 steps 6–7, R10 orphan sweep |
| FR-008–FR-013 details, suggestions, sensitivity, versions, expiry | R12, R11, R15; `DocumentDetail`, `DocumentSuggestion` |
| FR-014–FR-018 linking and F01 attachments | R3, R4; `DocumentLink`, `/records/{type}/{id}/documents` |
| FR-019, FR-020 extraction and languages | R8, R13; `DocumentText` |
| FR-021, FR-022 search and filters | R13; `GET /documents` |
| FR-023–FR-025 viewing, download, re-auth, access audit | R9, R11, R18 |
| FR-026–FR-028 password-protected files | R14; `SavedFilePassword`, `/unlock` |
| FR-029–FR-032c deletion, export, audit, backup | R15, R16, R17, R18 |
| FR-033, FR-034 access and no external sharing | R11, R7, R8 |

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | How F09 complies | Result |
|---|---|---|
| I. Single source of truth | One link table is the only home of document-to-record relationships; related people are links, not a second column (R3). Confirmed details live in one table; suggestions are separate and never read as facts (R12). Unknown type and unknown document date are null, never defaulted to the upload date. The version chain, expiry dates and the "needs details" queue make gaps visible. | Pass |
| II. Facts accurate and provable | The vault is the provenance store: every link can carry a page, row or reference (R3); every original is immutable by database trigger (R2); ongoing fixity checks re-hash every document at least every 30 days (R10); evidence deletion leaves a marker with fingerprint, type and date (R15). Extracted text is a search aid and no query that produces a figure reads it (FR-020). The vault stores no money. | Pass |
| III. Evidence-first ingestion | Fingerprint of the exact bytes before any processing; original stored unaltered; duplicates detected; password-protected files stored as received with the fingerprint of the protected file (R5, R14). The verification gate and statement parsing are F03. | Pass (scope) |
| IV. Categorise everything | Not applicable: the vault holds no transactions. Document types are a maintained, shared list (R12). | Pass (n/a) |
| V. Works, easy to use | Batch upload with per-file results; "needs details" queue with accept-in-one-click suggestions; search finds a known document in under 30 seconds (SC-003); failures are visible: failed or partial extraction with retry, scanner outage, backup or restore failure and integrity failure all raise visible alerts. Multi-step operations (store, link marker flip, restore merge, purge) are atomic or verified. | Pass |
| VI. Guidance never acts | Suggestions wait for the owner. Nothing is deleted, linked or changed by a suggestion. The vault initiates no payment or record change. | Pass |
| VII. Modular monolith | Grows `pfm.documents`; four layers; it imports no business module. Ledger, accounts and later features register link targets and call `documents.application`. The earlier `documents.api` import of `ledger.application.entries` is removed (visibility moves to `documents.application.access`), which breaks the F01 ledger-and-documents cycle. import-linter gains contracts: `documents` may import only `pfm.common`, `pfm.audit.application` and `pfm.identity.application`; no module imports `documents` internals. Domain code (tokeniser, sniffing, suggestion rules, version-chain and impact rules, retention arithmetic) is plain Python. Celery tasks and views are thin adapters. | Pass |
| VIII. API-first | [contracts/openapi.yaml](contracts/openapi.yaml) is written before the UI and reuses F01's Problem, Cursor and Idempotency-Key. Creating POSTs other than upload take an Idempotency-Key; upload is idempotent by fingerprint and says so. The frontend uses the generated client only. | Pass |
| IX. Test-proven correctness | Test-first for fingerprinting, de-duplication, sniffing, tokeniser and link rules. Hypothesis properties: byte-for-byte round trip; identical files never stored twice and different files never merged; blind-token search is complete and sound; version chains are acyclic; heavy delete flips every link. Real PostgreSQL, MinIO, Tesseract and a fake `clamd` in integration tests. Contract, isolation, boundary and acceptance suites (R20). 100% line and branch coverage, adapters included. | Pass |
| X. Security and privacy | Envelope-encrypted originals; sealed text; blind search tokens; saved passwords wrapped and never displayable; re-auth for sensitive open, download, unlock, heavy delete, permanent delete and export; audit on every access including members; malware scanning with fail-closed; no external service sees content; verifiable purge; encrypted off-site backups with keys held apart; no credential fields accepted. Threat assessment below. | Pass |
| XI. Multi-tenancy ready | `tenant_id NOT NULL` and RLS on every tenant table; the per-tenant search key and tenant KEK are derived per household; document types are shared, versioned reference data. The two backup tables are operational and single-deployment, stated in the data model (a SaaS spec would scope them). | Pass |
| XII. UI and brand consistency | Screens use the design-system inventory. Two new components, each with a written reason and every state in R19: `UploadDropzone` and `DocumentViewer`. Other pieces (`ExtractionStatusBadge`, `LinkPicker`, `SearchSnippet`, `DeletionImpactDialog`) are compositions of inventory components. Status is shown by icon and word, never colour alone. `dir="auto"` on every text container for Urdu and Pashto. Playwright runs axe in light and dark mode. | Pass |
| Money & Ledger Rules | The vault holds no monetary value, rate or posting. | Pass (n/a) |
| Technology stack | PostgreSQL, Django, DRF, Celery and Redis, S3-compatible storage, Next.js: the mandated stack. New libraries and system tools are additions, not replacements, and each is justified in R21. `age`, `rclone` and ClamAV are deployment tools, not application dependencies. | Pass |

**Gate result**: Pass. One item is recorded in Complexity Tracking.

### Threat assessment (Principle X)

| Threat | Mitigation |
|---|---|
| Malicious file uploaded (malware, crafted PDF or image, macro document, zip bomb) | Type by content; macro-enabled types and unsafe archives refused; ClamAV scan before anything is stored, fail-closed; nothing is executed or rendered in the browser (server-rendered page images); responses use `nosniff`, attachment disposition and `no-store`; OCR and parsers run in the worker with timeouts and no network |
| Document content or words readable from storage, a backup or a database dump | Per-document AES-256-GCM data keys wrapped by a per-tenant key held outside the database; text sealed; search tokens are keyed hashes; backups are `age`-encrypted to a public key; the object copy is already ciphertext; a test inspects storage and a dump (SC-007) |
| Saved passwords exposed | Wrapped with a purpose-bound key; no API field, export, log or audit field carries one; no endpoint decrypts one for display; only the worker's auto-unlock path can use it; unlock grants expire in 30 minutes; 10 wrong attempts per hour per document; a contract test scans every schema (SC-008) |
| Sensitive document viewed or downloaded without authority | Object-level visibility check on every request; recent re-authentication for sensitive documents; snippets withheld until re-authentication; view tokens bound to user and document, 15 minutes; every access audited, members included |
| A member sees documents they should not | One `can_open` and batched `visible_ids` path used by every endpoint, built on the F01 per-record visibility rule through the registry; isolation tests per endpoint and per role |
| Cross-household access | Fail-closed tenant managers, RLS on every table, per-tenant keys, tenant-bound view and export tokens, isolation tests on every endpoint and stream (SC-010) |
| Silent tampering with or loss of an original | Immutability trigger; monthly fixity re-hash with visible failure; orphan sweep; durable-write-before-commit rule; backups and a quarterly 100% restore test |
| Evidence destroyed without the owner understanding the effect | Impact preview with an impact token the delete must echo; re-auth; marker with retained fingerprint, type and date; 30-day bin; purge verified and audited |
| Stolen server used to read or alter backups | The server holds only the backup public key; the master key and backup private key are offline owner escrow; 90-day retention with tombstone-driven deletion |
| Search used to probe a sensitive document's content | Sensitive matches show the document but withhold snippets until re-authentication; blind tokens prevent offline word guessing without the per-tenant key |
| Credential capture by mistake | No field accepts a net-banking credential, OTP, PIN or CVV; schemas reject unknown fields; contract test asserts no such names (FR-028) |
| Export used to exfiltrate | Re-auth to request, 10-minute single-user token, audit of request and completion, no passwords and no text in the archive |
| Residual risk: filename and tags are plaintext columns | Accepted: they are needed for lists and filters, are masked in audit, and are not identifiers by design; the UI warns not to put account numbers in tags or notes |

## Project Structure

### Documentation (this feature)

```text
specs/003-document-vault/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R21
├── data-model.md        # Phase 1: tables, rules, state transitions, cross-module effects
├── quickstart.md        # Phase 1: setup and validation scenarios
├── contracts/
│   └── openapi.yaml     # Phase 1: /api/v1 vault contract (reuses F01 components)
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
backend/pfm/
├── identity/                        # unchanged (stays a base module)
├── ledger/                          # F01; changed
│   ├── application/entries.py       # visible_document -> documents.application.access; attach/detach -> documents links
│   ├── application/evidence.py      # attachments_for -> documents.application.links (returns markers)
│   └── infrastructure/apps.py       # registers LinkTargets: journal_entry, ledger_account, person
├── accounts/                        # F02; registers financial_account and statement; creates statement links
└── documents/                       # F01 module, grown into the vault
    ├── domain/
    │   ├── sniff.py                 # extended: all FR-001 formats, macro refusal, archive limits
    │   ├── tokenise.py              # NEW: multi-script normalisation and tokenisation (pure Python)
    │   ├── suggest.py               # NEW: deterministic type, date, issuer, expiry suggestions
    │   ├── versions.py              # NEW: chain and cycle rules
    │   ├── impact.py                # NEW: deletion-impact and heavy-delete rule
    │   ├── retention.py             # NEW: bin and backup retention arithmetic
    │   └── reference/document_types_v1.json
    ├── application/
    │   ├── keys.py                  # existing: key wrapping for other modules
    │   ├── services.py              # existing upload/read, extended (scan, lifecycle, filenames)
    │   ├── targets.py               # NEW: LinkTarget protocol and registry
    │   ├── links.py                 # NEW: link, unlink, for_target, markers
    │   ├── access.py                # NEW: can_open, visible_ids, re-auth rules
    │   ├── details.py               # NEW: details, suggestions, versions
    │   ├── search.py                # NEW: query parsing, ranking, snippets, filters
    │   ├── viewing.py               # NEW: open, view tokens, page rendering
    │   ├── passwords.py             # NEW: unlock grants, saved passwords, auto-unlock
    │   ├── bin.py                   # NEW: delete, impact, restore, merge, purge
    │   ├── export.py                # NEW: streaming export
    │   ├── expiry.py                # NEW: upcoming() for F10
    │   └── health.py                # NEW: vault health and alerts
    ├── infrastructure/
    │   ├── models.py, migrations/   # tables, trigger, partial unique index, RLS, entry_attachment copy
    │   ├── crypto.py, storage.py    # existing
    │   ├── scanner.py               # NEW: clamd INSTREAM client + Scanner port
    │   ├── recognizer.py            # NEW: TextRecognizer port, Tesseract adapter, PDF text-layer reader
    │   ├── extractors/              # NEW: spreadsheet, docx, eml, text readers
    │   ├── renderer.py              # NEW: pdfium and Pillow page rendering
    │   ├── unlockers.py             # NEW: PDF and Office password verification
    │   ├── backup.py                # NEW: dump, copy, retention, restore test
    │   ├── tasks.py                 # NEW: Celery tasks (extract, purge, fixity, orphan sweep, backup)
    │   └── management/commands/     # load_f09_fixtures, documents_backup_run, backup_restore_test, documents_ocr_benchmark
    └── api/
        └── views.py, serializers.py, urls.py   # all contract endpoints; the old download view moves here

backend/tests/
├── unit/documents/                  # domain with fakes
├── property/documents/              # round trip, dedupe, tokeniser, search, chains
├── integration/documents/           # PostgreSQL, MinIO, fake clamd, Tesseract, backup and restore
├── contract/                        # schemathesis against contracts/openapi.yaml
├── isolation/                       # cross-household and cross-member for every endpoint and stream
└── acceptance/documents/            # SC-001 to SC-011 on the generated corpus

frontend/src/
├── app/documents/                   # library, [id] detail, bin
├── app/settings/vault/              # saved passwords, health, export
└── components/documents/            # UploadDropzone, DocumentViewer, ExtractionStatusBadge, LinkPicker, SearchSnippet, DeletionImpactDialog
    (components/Attachments.tsx is rewritten to use the vault API)

tests/fixtures/anonymised/f09/       # synthetic documents in five scripts and every format, locked PDF, EICAR
docker-compose.yml                   # + clamav service; worker image gains tesseract, rclone, age, pg client
```

**Structure Decision**: The F01 web-application layout, with the vault inside the existing
`documents` module because that is where Principle VII and F01's R12 put it. All cross-module
knowledge goes through the link-target registry and `documents.application`, so the dependency points
one way (ledger, accounts and later modules → documents).

## Changes to other modules and docs (for `/speckit-tasks`)

1. **F01 ledger**: migrate `entry_attachment` into `document_link`; switch attachment functions and
   `visible_document` to `documents.application`; register link targets; remove the
   `documents.api` import of `ledger.application`. A later release drops `entry_attachment`.
2. **F02 accounts**: register `financial_account` and `statement` targets; create the `statement` link
   in the same transaction as attaching a statement document.
3. **F03 (later)**: stores originals through `documents.application.store`, then creates an evidence
   link with a locator for every posted entry; a failed link rolls the posting back.
4. **F10 (later)**: reads `GET /document-vault/expiries` or `expiry.upcoming`.
5. **design-system (022)**: add script-specific font fallbacks (Devanagari, Gurmukhi, Naskh and
   Nastaliq) as a token change; add `UploadDropzone` and `DocumentViewer` to `components.md`.
6. **Infrastructure and docs**: ClamAV service and worker image tools in Docker Compose and the CI
   image; `.env.example` variable names; a backup and key-escrow runbook in `docs/`; update
   `docs/architecture.md` for the vault's boundaries.
7. **import-linter**: add the contracts named in the Principle VII row above.

### Dated follow-ups (not done in this feature)

- **2026-12-02 follow-up, next release:** remove the F01 download alias
  `GET /documents/{id}/content` (kept as an alias of `/download`).
- **2026-12-02 follow-up, next release:** drop the read-only `entry_attachment` table once the
  vault links have been in use for one release (migration `ledger 0013` copied the rows).

## Post-Design Constitution Re-check

The Phase 1 artifacts were checked again against Principles I–XII:

- **data-model.md**: every tenant table has `tenant_id` and RLS; the immutability trigger and the
  partial unique index are specified; no table stores a financial figure; extracted text is sealed
  and the search vector holds only keyed hashes; saved passwords are ciphertext with no readable
  column; reference data (document types) is separate from tenant data; the two operational tables
  are named as single-deployment.
- **contracts/openapi.yaml**: no response schema carries a password, a full extracted text, or a
  storage key; `SavedPassword` has no secret field; `UnlockRequest.password` is write-only;
  Idempotency-Key on every creating POST except fingerprint-idempotent upload; cursor pagination;
  problem details; re-authentication named on every sensitive operation; no endpoint deletes a link's
  history (unlink is audited) and no endpoint replaces content.
- **quickstart.md**: covers the non-negotiable scenarios: byte-identical round trip, de-duplication,
  quarantine, scanner outage, links and migration, per-language search, re-authentication, locked
  files and the saved-password check, version chain and trigger, evidence deletion and marker,
  verified purge, export contents, backup and restore, isolation, and storage inspection.

Result: **Pass**, with the single recorded complexity item below.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Keyed-hash ("blind") search tokens with a custom multi-script tokeniser, instead of plain PostgreSQL full-text search | PostgreSQL has no Hindi, Punjabi, Urdu or Pashto configuration and its parser handles combining marks by database locale; and a plaintext vector would leave identifiers (PAN, account numbers) readable in a dump, against Principle X | The `simple` configuration and `pg_trgm` are locale-dependent for these scripts and store readable words. A separate search engine adds a stateful service to secure and back up. The cost accepted: whole-word matching only, with documented remedies if SC-004 shows a gap (R13) |

## Update from F03 (statement ingestion, 2 Dec 2026)

F03 asked for three F09 additions, now built: `documents.application.layout.layout(document)` (words with
page boxes from the text layer or OCR lines, sheet rows, e-mail text), `passwords.try_unlock(document,
audit, issuer_hint, doc_type)` (saved-password lookup by the sender or file name), and an `overlay` prop
on the `DocumentViewer` component. Document sources `email` and `ingestion` are used for collected and
uploaded statements. See `specs/004-statement-ingestion/plan.md`.
