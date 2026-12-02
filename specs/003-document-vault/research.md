# Research: Document Vault (F09)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each decision follows the format Decision / Rationale / Alternatives considered. F01's decisions
(`specs/001-ledger-core/research.md`, R1–R17) and F02's (`specs/002-account-management/research.md`,
R1–R18) still apply. Versions, tooling, tenancy, audit, idempotency, re-authentication, fact status,
dates and the frontend stack are not repeated here.

**Naming**: the spec directory is `003-document-vault`; the feature is F09 in the catalogue and the
code lives in the existing `pfm.documents` module.

## R1. Module placement: grow `pfm.documents`, do not add a module

- **Decision**: The vault is the existing `pfm.documents` module (F01 R12 said it "grows into the
  vault"). It keeps its four layers and gains the vault's application services, models and API. It
  imports no other business module. Everything that needs to know about records (links, member
  visibility, labels) reaches them through a **link-target registry** (R3), registered by the owning
  modules at start-up.
- **Rationale**: Principle VII names `documents` as a bounded context. One module for one
  responsibility (keep, find, prove) is the smallest design (KISS). F01's callers (`entries`
  attachments) already use `pfm.documents.application`.
- **Alternatives considered**: a new `vault` module next to `documents` (two modules for one
  concept, plus a migration of F01's table across modules); putting search or extraction in
  separate modules (they change together with the document lifecycle and share its keys; split only
  on a measured need, Principle VII).

## R2. Document identity, lifecycle and immutability

- **Decision**:
  - `document` keeps F01's content columns (`sha256`, `media_type`, `size_bytes`, `storage_key`,
    `wrapped_data_key`) and gains `lifecycle` (`active`, `in_bin`, `purged`, `quarantined`),
    `source`, `page_count`, `is_locked`, and monitoring columns. Mutable details live in a 1:1
    `document_detail` table (R12).
  - **A database trigger rejects any `UPDATE` of the content columns** and **any `DELETE`** of any row
    (FR-004). Dismissing a quarantine record is the transition `quarantined` → `purged`, never a delete. Replacing content is impossible for every user and
    process, including future code.
  - The F01 unique constraint `(tenant_id, sha256)` becomes a **partial unique index** on
    `(tenant_id, sha256) WHERE lifecycle = 'active'`. A file in the bin and the same file uploaded
    again can then both exist; restoring the first merges into the second (R15, spec edge case).
  - **Storage keys use the document id** (`{tenant}/{document_id}`) for new documents, so two rows
    with one fingerprint never share an object. F01 documents keep their existing
    `{tenant}/{sha256}` key (the column stores the key).
  - A `purged` row is a **tombstone**: fingerprint, media type, document type, document date,
    deletion time and who deleted it survive (for the "source document deleted" marker, R15);
    everything else (object, text, search vector, details, filenames, notes) is removed. A
    `quarantined` row keeps the fingerprint and reason but never any bytes (R5).
- **Rationale**: Principle II (originals unaltered) enforced where it cannot be bypassed. Tombstones
  satisfy FR-030 without keeping the file.
- **Alternatives considered**: relying on application code alone for immutability (one bug would
  silently breach FR-004); hard-deleting purged rows (the evidence-deleted marker would lose its
  fingerprint, type and date); one shared storage key per fingerprint (breaks "bin plus re-upload").

## R3. Linking without cross-module imports: one table, a target registry

- **Decision**:
  - One append-friendly table `document_link(document_id, target_type, target_id, locator,
    is_evidence, state)` is the **single home** of every document-to-record relationship
    (Principle I). `target_type` is validated against a **registry** in
    `pfm.documents.application.targets`; the owning modules register a `LinkTarget` adapter in their
    `apps.py` (the composition root, already exempt from the layer rule). Initial registrations:
    `journal_entry`, `ledger_account` and `person` (all registered by ledger's `apps.py`, so
    `identity` stays a base module that imports nothing from `documents`; the vault depends on
    `identity.application` for the actor and re-authentication, as F01 already does), and
    `financial_account` and `statement` (accounts). Later features register `loan`, `credit_card`, `investment`,
    `insurance_policy`, `asset`, `property` the same way.
  - A `LinkTarget` has four operations: `exists(ids)`, `labels(ids)` (plain-language names for the
    UI), `visible_to(actor, ids)` (the F01 per-member visibility rule) and `kind` (display name).
  - "Related people" (FR-008) are links with `target_type = person`, not a separate column. The
    "person" filter is a link filter.
  - A link may carry a `locator` (`{page, row, reference}`), so one document can link to the same
    record at several places (FR-015).
  - Unlinking deletes the link row and writes an audit record (FR-017); the audit chain is the
    history.
  - An unregistered `target_type` is refused (`unknown_link_target`). A record type that is not yet
    built simply has no registered type yet; the document is stored and typed and linked later
    (spec US2 scenario 5).
  - Dependency direction: ledger, identity and accounts import `documents.application`; `documents`
    imports none of them. The existing `accounts-is-a-leaf` contract still holds.
- **Rationale**: Principle VII forbids documents from importing other modules' models. A registry
  inverts the dependency: later features (F05, F15, F16, F20) add themselves without touching the
  vault. One table answers both directions of FR-016.
- **Alternatives considered**: one link table per record kind (a new table and join for every
  future feature, and F09 would need a change each time); a Django generic foreign key (couples
  documents to the ORM content-type tables of other modules); storing links on the other modules'
  tables (the vault could not answer "which records does this document support").

## R4. Migrating F01 attachments into the vault (FR-018)

- **Decision**: A two-step backward-compatible migration (constitution: destructive changes need a
  multi-step plan).
  1. **This feature**: create `document_link`, copy every `entry_attachment` row into it
     (`target_type = journal_entry`, `is_evidence` preserved, `created_at/by` preserved), and change
     the ledger's attachment functions (`attach`, `detach`, `attachments_for`, `visible_document`)
     to call `documents.application.links`. `entry_attachment` stays in place, read-only, for one
     release as the rollback path.
  2. **A later release**: drop `entry_attachment`.
  - `visible_document` (F01) becomes a call to `documents.application.access.can_open(actor,
    document_id)`, which implements the member rule of FR-033 (R11) and keeps F01 behaviour for
    documents attached to entries the member can see.
  - F02's `Statement.document_id` stays as F02's own pointer; the F02 application creates the
    matching `statement` link in the same transaction through `documents.application.links.link`.
    This is a F02 task, listed under "Changes to other modules" in the plan.
- **Rationale**: One home for links (Principle I); existing attachments appear in the vault with
  their links intact (FR-018, US2 scenario 4).
- **Alternatives considered**: keep `entry_attachment` and union it with `document_link` at read
  time (two homes for one fact, and every query pays the union); migrate and drop in one release
  (no rollback).

## R5. Upload pipeline: scan first, store only clean bytes

- **Decision**: One synchronous request per file (a batch is up to 50 requests, sent by the client
  with a small concurrency). In order:
  1. Enforce the size limit (50 MB, a setting) while reading the body.
  2. **Sniff the real type from the content** (R6). A type outside the allowed list is refused (415).
  3. **SHA-256 of the exact bytes** (FR-002, Principle III: fingerprint before any processing).
  4. **Duplicate check** on `(tenant, sha256, active)`. A duplicate returns `200` with
     `deduplicated: true` and the existing document, records the extra file name in
     `document_filename` (spec edge case), and stores nothing. The duplicate attempt is audited.
  5. **Malware scan** with ClamAV (`clamd`, `INSTREAM`) over a local TCP socket (R7). Infected: no
     bytes are kept; a `quarantined` row records fingerprint, size, reason and time; the response is
     `422 file_quarantined` with a plain reason. Scanner unreachable: **fail closed**, `503
     scanner_unavailable`, nothing stored, the client may retry (FR-007).
  6. **Seal and store**: envelope encryption exactly as F01 (R12: per-document AES-256-GCM data key,
     wrapped by the tenant key; associated data binds tenant and fingerprint), then `put` to
     object storage.
  7. **Insert the row** in the same database transaction as its detail row, suggestions and audit
     record. If the insert fails the object is deleted (best effort), and an orphan sweep (R10)
     removes any survivor. A document is reported stored only after the object write returned
     success **and** the row committed (FR-002, edge case "storage failure").
  8. After commit, enqueue text extraction (R8).
- **Idempotency**: an upload is naturally idempotent by fingerprint, so it takes no
  `Idempotency-Key` (hashing a 50 MB body for the F01 idempotency fingerprint would double the
  cost). The contract states this.
- **Memory**: a request holds the plaintext and the ciphertext (about 2.2× the file). With 4
  concurrent uploads of 50 MB the peak is about 450 MB; the API container's memory limit and the
  worker pool size are set from this figure (documented in the quickstart).
- **Rationale**: Scanning before storage means no malicious bytes ever sit in storage or backups,
  and "quarantine" needs no special handling beyond a record. Synchronous steps keep FR-007
  all-or-nothing trivially true.
- **Alternatives considered**: store first and scan asynchronously (a window where an infected file
  is stored, backed up and openable unless every read path checks a state); direct-to-storage
  presigned upload (the server could not fingerprint, scan or encrypt the plaintext; Principle III
  says fingerprint first); keeping quarantined bytes in a separate bucket (retains malware for no
  owner benefit).

## R6. Accepted formats and content sniffing

- **Decision**: Extend F01's pure-Python `sniff_media_type` (`documents.domain.sniff`) to the FR-001
  list. Detection is by content; the file name is only a tiebreaker among the plain-text types.

| Format | How it is recognised |
|---|---|
| PDF | `%PDF-` within the first 1 KB |
| JPEG, PNG, HEIC | magic bytes (HEIC: `ftyp` brand), as F01 |
| XLS, and legacy encrypted Office | OLE2 header `D0 CF 11 E0 A1 B1 1A E1`; `Workbook` / `Book` stream distinguishes XLS |
| XLSX, DOCX | ZIP header, then `[Content_Types].xml` names `spreadsheetml` or `wordprocessingml`. Macro-enabled types (`vnd.ms-excel.sheet.macroEnabled`, `.docm`) are refused |
| EML | text whose first header line is an RFC 5322 field name and which contains `From:` or `Date:` or `Subject:` within the first 8 KB |
| CSV, TXT | no NUL bytes, decodes as UTF-8 (with or without BOM), UTF-16 with BOM, or Windows-1252; the extension (`.csv` or `.txt`) chooses between the two |

  Archive safety: ZIP-based formats are checked for decompression-bomb limits (entry count, total
  uncompressed size, ratio) before anything opens them. A failed check is a refusal, not a
  quarantine.
- **Rationale**: Principle X and FR-005: never trust the name or declared type. Refusing macro
  types removes the most common Office attack vector without needing a policy question.
- **Alternatives considered**: `python-magic` (a native `libmagic` dependency and no knowledge of
  macro-enabled OOXML); trusting extensions (trivially spoofed).

## R7. Malware scanning: ClamAV daemon, own small client

- **Decision**: ClamAV runs as a Docker Compose service (`clamav/clamav`) reachable only on the
  internal network. A ~40-line stdlib client in `documents.infrastructure.scanner` speaks the
  `INSTREAM` protocol. Signature updates fetch the public signature database only; **no document
  content ever leaves the platform** (FR-034). Scanner version and scan time are stored on the
  document for the audit trail. The scanner is behind a `Scanner` protocol so tests use a fake and a
  socket-level integration test uses a tiny in-process fake `clamd`.
- **Rationale**: Principle X ("no external sharing") rules out cloud scanners (VirusTotal). ClamAV
  is the standard self-hosted engine. A hand-written client avoids a dependency for a trivial
  protocol.
- **Alternatives considered**: `pyclamd` (unmaintained, tiny benefit); cloud scanning services
  (sends content out, FR-034); YARA rules only (no signature feed).
- **Limit**: ClamAV detects known malware, not every malicious PDF. The viewer therefore never
  executes document content in the browser (R9), which is the second line of defence.

## R8. Text extraction: text layer first, OCR for the rest, in Celery

- **Decision**: A Celery task per document (`documents.extract_text`) on its own queue, so a large
  scan never delays other work. The task decrypts the document in memory, and for each page:
  - **PDF**: `pypdfium2` (Apache-2.0/BSD) reads the text layer. A page whose layer is empty or
    below a minimum character density is rendered to an image (max 300 DPI) and sent to OCR.
    Page count is read here.
  - **Images** (JPEG, PNG, HEIC via `pillow-heif`): EXIF orientation is applied to an in-memory
    copy, converted to grey, then OCR.
  - **Spreadsheets**: XLSX via `openpyxl` (read-only, values only, no formula evaluation), XLS via
    `xlrd`; sheet names and cell text are extracted. **DOCX**: `word/document.xml` parsed with
    `defusedxml`. **EML**: stdlib `email` with the default policy; headers (subject, from, date) and
    text parts (HTML stripped). **CSV and TXT**: decoded as in R6. EML attachments are not unpacked
    into the vault here (F03 does that).
  - **OCR engine**: Tesseract 5 with `tessdata_best` models for `eng`, `hin`, `pan`, `urd` and
    `pus`, run as a subprocess **fed over stdin and read from stdout** so no plaintext image or text
    touches disk, with a per-page timeout and no network. Pages are OCR'd in parallel across worker
    processes, so a 20-page scan finishes well inside SC-005's 2 minutes.
  - The OCR engine is behind a `TextRecognizer` port. This is the answer to the known weak spot:
    Tesseract's Urdu (Nastaliq) and Pashto accuracy is lower than English, Hindi and Gurmukhi. See
    the **accuracy gate** below.
  - **Statuses** (FR-019): `pending`, `done`, `partial` (some pages failed or were below the
    confidence floor; the pages are listed), `failed` (retryable), `no_text`, `locked` (R14).
    Extracted text is labelled a search aid everywhere and is never read by the ledger
    (FR-020).
  - **Large documents**: text is committed per batch of pages, so a 120-page scan becomes
    searchable progressively and shows `pending` with a page counter until it finishes.
- **Accuracy gate (SC-004, per language)**: before the extraction code is built out, an early task
  runs a **spike**: it builds the synthetic multi-script fixture set (R20) and measures known-item
  top-5 retrieval and word accuracy per language with Tesseract. The plan proceeds with Tesseract
  only if every language meets SC-004 on the fixture set. If Urdu or Pashto falls short, the
  `TextRecognizer` port is implemented with a different **local** engine for that script; no
  external service is used (FR-034). This is recorded as the main risk, not as an unresolved
  question: the decision to use a local engine behind a port is fixed.
- **Rationale**: Principle III (extraction after fingerprint and storage) and FR-034 (nothing sent
  out). A text layer is exact and costs nothing; OCR only where needed keeps the 2-minute target.
  PyMuPDF is faster but AGPL-licensed, which does not fit this MIT project.
- **Alternatives considered**: cloud OCR (Google Vision, Textract: sends content out, forbidden
  without per-integration authorisation); EasyOCR or PaddleOCR (heavier, GPU-oriented, patchier
  Gurmukhi/Pashto models); PyMuPDF (licence); `pdfminer.six` (slow, no rendering for OCR).

### R8 measured results

**Status 2026-12-02: not yet measured.** The `documents_ocr_benchmark` command and the Tesseract
adapter are built and unit-tested with a fake process, but the machine that built them had no
Tesseract and no libraqm (which Pillow needs to draw Hindi, Punjabi, Urdu and Pashto), so no
per-language accuracy figure exists. Run `python manage.py documents_ocr_benchmark` in the worker
image before relying on SC-004 for image-only documents. Text-layer PDFs, spreadsheets, Word, email
and text files do not use OCR and are fully tested. The mutation-testing run (T134) has not been run
either: `mutmut` was not executed.

## R9. Viewing: server-rendered pages, nothing executed in the browser

- **Decision**: The viewer shows **page images rendered on the server**:
  - PDFs are rendered per page with `pypdfium2` to WebP at the requested width; images are
    re-encoded to a display-size WebP with EXIF orientation applied; HEIC is decoded with
    `pillow-heif`. The stored original is never touched (FR-023, spec edge case on orientation).
  - `POST /documents/{id}/open` is the audited access: it checks visibility, requires
    re-authentication for a sensitive document (R11), writes the `view` audit record and returns a
    signed **view token** valid 15 minutes and bound to the user and document. Page requests
    (`GET /documents/{id}/pages/{n}`) carry the token in an `X-View-Token` header (never in the URL, so it
    cannot reach access logs, history or Referer headers; the viewer fetches each page as a blob) and are not individually audited (one record
    per open, FR-025), which keeps a 120-page read from creating 120 audit rows.
  - Page responses are `Cache-Control: private, no-store`.
  - Spreadsheets, DOCX, EML, CSV and TXT have no in-app renderer: the detail page shows their
    details, the extracted-text preview and a Download button (FR-023 requires PDFs and images
    only).
- **Rationale**: A malicious PDF or crafted image never reaches the browser's PDF or image
  engines, and a password never leaves the server. Page-at-a-time loading suits a phone. Download
  always gives the byte-identical original (FR-024).
- **Alternatives considered**: `pdf.js` in the browser (ships the PDF to the client and any password
  with it, adds a large script, and exposes a client-side attack surface); iframe of the raw PDF
  (browser plug-in surface, sniffing risk).
- **Cost**: server CPU per page view (about 0.1–0.3 s per page). Acceptable for one household;
  page renders for a document are cached in memory for the length of the view token only, never
  persisted (a locked document's decrypted content must not be stored).

## R10. Durability checks: fixity and orphan sweep

- **Decision**: Two scheduled tasks (Celery beat):
  - **Fixity**: every document is re-read, decrypted and re-hashed at least every 30 days (oldest
    check first, rate-limited). The result is stored on the document (`fixity_checked_at`,
    `fixity_ok`). A mismatch raises a visible failure on the vault health panel (Principle V, no
    silent failures) and in the audit chain.
  - **Orphan sweep**: nightly, storage objects with no row older than 24 hours are deleted, and
    rows whose object is missing are reported.
- **Rationale**: SC-001 and Principle II (provable) want ongoing proof, not a one-time claim.
- **Alternatives considered**: trusting object-store checksums only (they prove transport, not that
  the decrypted content still equals the fingerprint).

## R11. Access control, sensitivity and re-authentication

- **Decision**:
  - **Household isolation**: tenant-scoped manager and PostgreSQL RLS on every new table
    (Principle XI), as in F01.
  - **Within the household** (FR-033): the owner sees everything. Another member sees a document if
    they uploaded it (`created_by`), **or** a registered `LinkTarget.visible_to(actor, ids)` says
    they can see any record the document is linked to. A single function
    `documents.application.access.can_open(actor, document_id)` and a batched
    `visible_ids(actor, document_ids)` implement this; every endpoint uses them. Listing for a
    member scans the candidate set in batches of 200 and checks links per target type with one
    batched call each; the owner path has no such filter. This stays fast for a household (at most a
    few thousand documents); a materialised visibility table is the documented escape if a measured
    need appears.
  - **Sensitive documents** (FR-011, FR-025): identity and medical types default to sensitive; the
    owner can change it. Open, download, unlock and snippet display need a **recent
    re-authentication** (allauth, 300 s, F01 R10). Without it the API answers
    `401 reauthentication_required`. Search still returns a sensitive document by its details and
    text, but withholds the matching snippet until re-authenticated.
  - **Everything else is audited**: every open, download, unlock (and failed unlock), export, link
    change, detail change, delete, restore and purge writes an audit record with the actor,
    including non-owner members (FR-032, FR-033).
- **Rationale**: Principle X (re-auth for sensitive actions, object-level checks on every request).
- **Alternatives considered**: ACL rows per document (a second permission system to keep in step
  with F01's record visibility); making every document owner-only (fails FR-033's member rule).

## R12. Details, suggestions and the document-type list

- **Decision**:
  - `document_detail` stores only **confirmed** values: `doc_type` (nullable = unknown),
    `document_date` (nullable = unknown, never defaulted to the upload date), `issuer_name`,
    `issuer_key` (case- and punctuation-folded, used for filters and saved-password scope),
    `is_sensitive`, `expires_on`, `renew_by`, `tags`, `notes`, `supersedes_id`.
  - **Suggestions are separate rows** (`document_suggestion(field, value, confidence, source)`),
    replaced whenever extraction finishes. The UI shows them as pre-filled, clearly marked choices
    the owner accepts or changes. Nothing becomes a detail without a confirm, and verified features
    (F03) set details through the public application function with their own audit source (FR-009).
  - Suggestion rules are deterministic and versioned: file-name patterns, type keywords in the
    extracted text in the five supported languages, issuer matched against a list of known
    issuers, and dates found near trigger phrases ("statement date", "issued on", and so on). No
    model and no external call.
  - **Document types** are shared, versioned reference data
    (`reference/document_types_v1.json`: code, label, group `financial` or `personal`,
    `sensitive_default`, `has_expiry`), like F02's institutions. The FR-008 list is the first
    version. There are no per-household custom types; `other` plus tags covers the rest.
  - **Issuer is free text** with an auto-complete fed on the client by F02's `GET /institutions` and
    the issuers already used in the vault. The documents module does not import accounts.
  - Expiry and renewal dates (FR-013) are exposed through a public query
    `documents.application.expiry.upcoming(until)` for F10; the vault sends no reminders.
- **Rationale**: Principle II (status): a suggestion is never stored as a fact. A single source of
  confirmed values keeps filters and exports honest. Unknown stays unknown (Principle I).
- **Alternatives considered**: storing suggested values in the same columns with a flag (every
  query must remember to exclude them); an ML classifier (heavier, hard to explain, and the owner
  cannot reproduce a result: Principle VI); free-form document types (unsearchable, no sensitivity
  default).

## R13. Search: PostgreSQL, tokenised in Python, blind-indexed

- **Decision**:
  - **Why not the built-in text-search configurations**: PostgreSQL ships none for Hindi, Punjabi,
    Urdu or Pashto, and its default parser's handling of combining marks (Devanagari and Gurmukhi
    vowel signs, Arabic diacritics) depends on the database locale.
  - **Own tokeniser** (pure Python, `documents.domain.tokenise`): Unicode NFKC; case folding; removal
    of zero-width characters; Arabic-script folding (Arabic Yeh and Kaf to the Urdu/Persian forms,
    Heh variants, removal of harakat and tatweel); digit folding (Arabic-Indic, extended
    Arabic-Indic, Devanagari and Gurmukhi digits to ASCII); Devanagari nukta normalisation; word
    breaks on Unicode word boundaries plus the danda. The folding tables are data files with an
    `index_version`; changing them triggers a background re-index.
  - **Blind tokens**: each token is replaced by a keyed hash (HMAC-SHA-256 with a per-tenant
    search key, truncated to 128 bits, base32) before it reaches the database. The `tsvector` is
    built from these hashes as a literal (`'hash':pos …`), which PostgreSQL parses without using any
    language-dependent parser; the query side builds a `tsquery` literal the same way. A GIN index on
    the vector serves queries; `ts_rank_cd` ranks by weight classes (A: type, issuer, tags, file
    name; B: notes; D: body text).
  - **Extracted text is stored sealed** in `document_text` (AES-256-GCM under the document's data
    key) and is decrypted only to produce snippets for the 25 results on screen, and only after
    re-authentication for sensitive documents. A database dump therefore contains no readable
    document text and no readable word list (Principle X; the PAN on an identity document must not
    sit in plaintext in a text column).
  - **Highlighting** is done in Python: the matched tokens' character offsets are found by
    re-tokenising the snippet text, so highlighting is correct in every script and
    right-to-left text keeps its direction (`dir="auto"` on every snippet).
  - **Query language**: space-separated terms are AND-ed; quotes make a phrase (`<->` on stored
    positions); filters are separate parameters.
  - **Trade-off, stated plainly**: blind tokens match **whole words only** (no prefix or typo
    tolerance). "samsung 55" finds "Samsung 55 inch"; "sams" does not. If SC-004 on OCR text shows a
    recall gap, the documented remedies are a per-tenant vocabulary table with trigram expansion of
    query terms, or storing n-gram hashes. Neither is built now (YAGNI).
- **Rationale**: Locale-independent, works for all five scripts, uses only PostgreSQL (mandated),
  and keeps document words out of the database in readable form.
- **Alternatives considered**: PostgreSQL `simple` configuration (parser and locale risk for combining
  marks); `pg_trgm` (same locale dependence, and trigrams would also be readable); a search
  engine such as Meilisearch or OpenSearch (a new stateful service to secure, back up and keep in
  step with the vault, against KISS and the stack table); plaintext vectors with disk encryption only
  (leaves identifiers readable in a dump).

## R14. Password-protected files

- **Decision**:
  - **Detection**: at upload, a PDF that cannot be opened without a user password (pdfium reports a
    password error) or an encrypted OOXML/OLE file (`msoffcrypto-tool`) is stored as received and
    marked `is_locked`. A PDF that opens without a password (owner-password only) is not locked. The
    fingerprint is always of the original protected bytes (FR-026).
  - **Unlock** (`POST /documents/{id}/unlock`): the owner enters the password; the server verifies
    it in memory, stores nothing about a wrong attempt except an audit record, and on success
    creates a **server-held unlock grant** (the password sealed under the tenant key, 30-minute
    TTL, in Redis, keyed to the user and document). The grant is used by the extraction task and by
    page rendering; it is deleted at expiry or logout. The password never reaches the browser
    again, never appears in any response, log or audit record.
  - **Remember** (opt-in, FR-027): `saved_file_password(issuer_key, doc_type, label, wrapped_secret)`.
    The secret is wrapped with `documents.application.keys.wrap(purpose="file-password")`, is never
    returned by any API, never exported and never logged. There is **no endpoint that decrypts a
    saved password for display**; only the auto-unlock code path in the worker can use it. Up to 5 saved
    passwords per scope, each with an owner-chosen label (for example "Mine", "Spouse"), tried
    most-recently-successful first.
  - **Auto-unlock**: when a locked document has both an issuer and a document type (supplied by the
    uploader, by F03, or confirmed by the owner), the worker tries the matching saved passwords
    before extraction. A document without that scope stays locked until details are confirmed, then
    the attempt runs automatically.
  - **Removal** deletes the row (audited) and nothing else; later uploads from that issuer stay
    locked until a password is entered.
  - **Brute-force limit**: 10 wrong attempts per document per hour, then `429`.
  - Net-banking credentials, OTPs, PINs and CVVs: no field exists for them and request schemas
    reject unknown fields (FR-028), asserted by a contract test as in F02.
- **Rationale**: Principle X ("statement passwords may be stored only on opt-in, encrypted, and
  never displayed"). Scoping to issuer and type matches how Indian statement passwords work.
- **Alternatives considered**: sending the password to the browser for client-side decryption (the
  secret leaves the server and could be cached); storing decrypted copies of locked documents (the
  issuer's protection would be silently removed at rest); one password per issuer only (households
  have several holders with different passwords at one bank).

## R15. Versions, deletion, restore and the evidence-deleted marker

- **Decision**:
  - **Version chain** (FR-012): `document_detail.supersedes_id`, unique (a document is superseded
    by at most one) and cycle-checked in the domain. The default list shows only chain heads; the
    detail page shows the whole chain. A binned member is skipped on read; purging bridges its
    neighbours. Marking and unmarking are audited detail changes.
  - **Delete** moves the document to `in_bin` (`binned_at`, `binned_by`); it leaves search and lists
    at once (FR-022), is restorable for 30 days, and a daily task purges when due.
  - **Impact preview**: `GET /documents/{id}/deletion-impact` lists the linked records (labels via
    the registry), flags links marked evidence, and states the backup-retention sentence (FR-032c).
  - **Heavy delete** (any link other than `person`, FR-030): requires recent re-authentication and a
    `confirm_impact` flag echoing the impact preview's token (so the owner confirmed what they were
    shown). An unlinked or person-only document needs neither.
  - **Marker**: on a heavy delete every `document_link` of that document flips to
    `state = document_deleted` and snapshots fingerprint, document type, document date, `deleted_at`
    and `deleted_by` onto the link row. Records read their evidence through
    `documents.application.links.for_target(type, id)`, which returns the marker, so the entry,
    account or statement shows "source document deleted" with the retained facts. Restore flips
    them back; purge makes the marker permanent and removes everything else (R2).
  - **Purge** (30 days or "delete permanently" from the bin, which needs re-authentication and a
    warning): delete the object, confirm it is gone with a `HEAD`, delete text, search vector,
    suggestions, filenames and details, write the tombstone, and write an audit record containing
    the verification result (**verifiable removal**, Principle X).
  - **Restore with a duplicate** (spec edge case): if an active document now has the same
    fingerprint, restore merges: links and filenames move to the active document (duplicates
    dropped), version-chain pointers are repointed, and the binned copy is purged.
- **Rationale**: Principle II (provenance survives deletion as a retained marker), Principle X (owner
  control, verifiable deletion), spec clarifications of 2026-11-28.
- **Alternatives considered**: forbidding deletion of evidence (rejected by the owner in
  clarification); deleting links on document deletion (the ledger would silently lose its proof
  trail).

## R16. Export

- **Decision**: `POST /document-exports` requires recent re-authentication and returns a signed,
  single-user token valid 10 minutes (and audits the request). `GET /document-exports/{token}`
  **streams a ZIP**: each original is decrypted one at a time and written as it is read (stdlib
  `zipfile` on a non-seekable stream), followed by `index.json` and `index.csv` (details, links
  with labels, version chain, lifecycle, extraction status) and a `manifest.sha256` listing every
  file's fingerprint so the owner can verify the archive. No export ever contains a saved password
  (SC-008) or extracted text. Active documents are exported; bin and quarantine are not. The
  completion (count, bytes) is audited.
- **Rationale**: No staging copy of the whole vault is ever written (nothing plaintext at rest),
  memory is bounded by one 50 MB file, and no extra job table is needed.
- **Alternatives considered**: build the ZIP in a Celery job and store it (a second full plaintext
  or separately encrypted copy of the vault, cleanup, and chunked encryption); returning a link per
  file (not an archive the owner can keep).
- **Operational note**: the export route uses a longer gunicorn timeout than the rest of the API.

## R17. Backup, restore tests and retention (FR-032a–c, SC-011)

- **Decision**:
  - **What is backed up**: the whole PostgreSQL database (details, links, sealed text, saved-password
    ciphertext, the audit chain, everything the vault needs to be restored consistently) and every
    storage object. The objects are already envelope-encrypted; the database dump is encrypted
    before it leaves the server.
  - **How** (a Celery beat task `documents.backup_run`, daily, using binaries in the worker image):
    `pg_dump -Fc` piped through `age` encryption to the **second location** (a separate
    S3-compatible bucket in a different account or provider), named `db-YYYY-MM-DD.dump.age`;
    `rclone copy --immutable` of new storage objects to the second bucket (objects are write-once, so
    "copy what is missing" is exact). The server holds only the `age` **public** key: a stolen
    server cannot read or tamper with past backups.
  - **Retention (90 days)**: dumps older than 90 days are deleted. Object copies are deleted when
    the document was purged more than 90 days ago (the purge writes the object key and time to
    `backup_tombstone`); this makes a permanently deleted document disappear from backups after at most 90
    days, as FR-032c requires, and the delete dialog says so.
  - **Keys**: backups are useless without the master key. The runbook makes the `DOCUMENT_MASTER_KEY`
    and the `age` private key an **offline, owner-held escrow**; the quarterly restore test uses
    only the backup plus those two escrowed secrets.
  - **Restore test** (`manage.py backup_restore_test`, scheduled quarterly, runnable any time):
    restore the latest dump into a scratch database, fetch every object, decrypt, hash and compare
    against the fingerprint for **every** document older than 24 hours before the backup point, and
    verify details and links counts. The result goes into `backup_run`.
  - **Visibility** (FR-032b): `backup_run(kind, status, started_at, finished_at, documents_checked,
    failures, reason)` is shown on the vault health panel; a failed backup, a failed restore test or
    a missing backup in the last 36 hours raises a visible banner. `backup_run` and `backup_tombstone` are
    operational tables for the single deployment, not tenant data (the first deployment is
    single-tenant; a SaaS spec would scope them per tenant).
- **Rationale**: RPO 24 hours, 90-day retention and a tested restore, with the encryption keys
  separated from the data they protect. `rclone` and `age` are small, widely used and need no
  platform-specific API.
- **Alternatives considered**: `restic` for everything (excellent, but it cannot read an S3
  source directly, so it needs an intermediate copy of the vault); cloud-provider bucket
  replication (ties the design to one provider and does not cover the database); WAL archiving
  (finer RPO than required, more moving parts); backups encrypted with the master key on the server
  (a compromised server could read and rewrite them).
- **Limit**: the backup scheduler and the second location are deployment choices. The plan delivers
  the commands, schedule, runbook and the visible status; it does not choose the provider.

## R18. Audit vocabulary and privacy of the audit

- **Decision**: reuse `pfm.audit.application.record_audit`. Actions: `upload`, `duplicate_upload`,
  `quarantine`, `update_details`, `link`, `unlink`, `supersede`, `open`, `download`, `unlock`,
  `unlock_failed`, `save_password`, `remove_password`, `delete`, `restore`, `purge`, `export_request`,
  `export_complete`, `retry_extraction`, `fixity_failed`. Object type `document` (and `file_password`,
  `export`). Before and after values are masked by the audit module's mask; the audit never contains
  a password, extracted text, or a full file name (it records the fingerprint prefix and media
  type instead, since file names often hold account numbers).
- **Rationale**: SC-009 and SC-008; Principle X (no PII or account numbers in logs).

## R19. Front-end

- **Decision**: Routes under `frontend/src/app/documents/`: the library (search, filters, list,
  upload), a document detail page (viewer, details, links, versions, history), the bin, and
  `settings/vault` (saved passwords, backup and integrity health, export). Existing
  `components/Attachments.tsx` is rewritten to use the vault API (link existing document or upload
  and link in one step). Components are composed from the design-system inventory (Table, Card,
  Badge, Dialog, Drawer, Combobox, Tabs, Alert, Empty State, Skeleton, Toast, Input, Select,
  Switch, Popover). **Two new components**, each with a written reason and every state (Principle
  XII, DESIGN_RULES.md):
  - `UploadDropzone`: drag-and-drop and a camera/file picker on phones, per-file progress and
    result (stored, already exists, refused with reason, quarantined, retry). No inventory
    component accepts files or reports per-file progress.
  - `DocumentViewer`: page-by-page image viewer with zoom, previous/next, and its own locked,
    re-authentication-needed and error states. Nothing in the inventory shows paged content.
  - Feature compositions of inventory components only: `ExtractionStatusBadge` (icon plus word,
    never colour alone), `LinkPicker` (Combobox in a Dialog), `SearchSnippet` (`<bdi dir="auto">`
    with highlighted `<mark>`), `DeletionImpactDialog`.
  - **Scripts**: all text containers set `dir="auto"` so right-to-left Urdu and Pashto display
    correctly in lists, snippets and detail fields; the font stack adds script-specific system
    fallbacks (Devanagari, Gurmukhi, Naskh/Nastaliq) as a design-token change, listed as a
    follow-up for the design system plan. Playwright checks a snippet in each script in light and
    dark mode.
  - No `pdf.js` and no client-side file parsing: the browser only uploads bytes and shows images
    (R9).
- **Rationale**: Principle XII and API-first (Principle VIII): the UI uses the generated client for
  everything.

## R20. Test strategy and fixtures

- **Decision**:
  - **Fixtures** under `tests/fixtures/anonymised/f09/`: fully synthetic documents generated by a
    checked-in script from open fonts (Noto): receipts, statements, letters and identity-style cards
    in English, Hindi, Punjabi, Urdu and Pashto, as clean PDFs with a text layer, as image-only
    PDFs, and as phone-photo-like images (skew, noise, EXIF rotation); a password-protected PDF with
    a known test password; one file of each format; an EICAR test string for the scanner. No real
    document is ever used.
  - **Unit** (domain, with fakes): sniffing, tokeniser (every script and the folding tables),
    suggestion rules, version-chain cycle check, link validation, impact rules, backup retention
    arithmetic.
  - **Property** (Hypothesis): byte-for-byte round trip for arbitrary bytes (seal then open equals
    input); an identical file is never stored twice and a differing file is never merged; the
    tokeniser is idempotent and stable under diacritic and digit variants; the blind-token query
    finds every document containing the term and no document lacking it; a version chain never
    contains a cycle; heavy-delete always flips every link.
  - **Integration** (real PostgreSQL, MinIO, a fake `clamd` socket, a real Tesseract with the five
    models): the immutability trigger, the partial unique index, RLS on every table, orphan sweep,
    purge verification, the whole upload-scan-store-extract-search path, backup and restore
    against a scratch database.
  - **Contract**: schemathesis against `contracts/openapi.yaml`; a test asserts the schema has no
    field named like a secret in any response and that the saved-password schema exposes none.
  - **Isolation**: every endpoint and the search and export streams for cross-household and
    cross-member access.
  - **Acceptance** (`tests/acceptance/documents`): SC-001 (500-document round trip), SC-002, SC-004
    per language over a generated 10,000-document corpus, SC-005, SC-006, SC-007 (raw storage and a
    database dump contain no readable content or words), SC-008, SC-009, SC-010, SC-011.
  - **Coverage**: 100% line and branch. The S3 adapter and the Tesseract subprocess wrapper are
    exercised in CI containers (the CI image installs `tesseract-ocr` and the five models, and runs
    MinIO), not excluded.
- **Rationale**: Principle IX; the only way to prove SC-004 across five scripts is to measure it on
  a repeatable corpus.

## R21. New dependencies, all justified

| Dependency | Why | Licence |
|---|---|---|
| `pypdfium2` | PDF text layer, page count, password check, page rendering for viewer and OCR | Apache-2.0 / BSD-3 |
| `Pillow`, `pillow-heif` | image decoding, EXIF orientation, HEIC support, WebP output | HPND, BSD-3 |
| `openpyxl`, `xlrd` | read XLSX and XLS cell text | MIT, BSD |
| `msoffcrypto-tool` | verify a password for encrypted Office files and read them in memory | MIT |
| Tesseract 5 and `tessdata_best` (eng, hin, pan, urd, pus) | local OCR (system package in the worker image) | Apache-2.0 |
| ClamAV (`clamav/clamav` service) | malware scanning | GPL-2.0 (separate process) |
| `rclone`, `age`, `postgresql-client` | backup copy, encryption, dump (worker image tools) | MIT, BSD-3, PostgreSQL |

Already present and reused: `cryptography`, `defusedxml`, `boto3`, Celery and Redis. The frontend
gets **no new dependency**.
