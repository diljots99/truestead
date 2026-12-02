# Feature Specification: Document Vault

**Feature Branch**: `003-document-vault` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F09 Document vault", drawn from
`docs/requirements/feature-catalogue.md` (F09), `docs/requirements/requirements-register.md` and
`.specify/memory/constitution.md`.

**Traces to**: R-022 ("Store invoices, loan agreements, policies and receipts"), R-003 (ingestion
stores originals here), R-036 (invoices and supporting documents for assets), R-039 (bureau reports),
B-001 (keep source references), B-003 (no external sharing without authorisation). Constitution
Principles II and III (primary), I, V, X, XI.

**Depends on**: F01 Ledger core (`specs/001-ledger-core`) and F02 Accounts
(`specs/002-account-management`) for the records documents link to. **Used by**: F03 Ingestion
(stores every imported original here), and later F05, F15, F16, F20 and F22.

## Overview

The document vault is the one place every household document lives: financial documents (bank and
card statements, receipts, invoices, loan agreements and sanction letters, insurance policies, tax
documents, warranty cards, bureau reports, property papers) and other personal documents (identity
documents, certificates, medical records, vehicle papers, education and employment papers). Each document is kept exactly as received,
encrypted, identified by a fingerprint of its content, and linked to the accounts, transactions,
loans, policies, assets or people it concerns. Because every fact in the platform must point to its
source (Principle II), the vault is the evidence store behind the whole ledger. Text is extracted so
the owner can search inside documents.

## Clarifications

### Session 2026-11-28

- Q: What should happen when the owner deletes a document that is the proof behind posted
  transactions? → A: Allow it with a warning: show the dependent records, require re-authentication
  and confirmation, then delete; dependent records keep a "source document deleted" marker with the
  document's fingerprint, type and date (FR-030 confirmed).
- Q: How much protection against losing stored documents is wanted? → A: Encrypted off-site backup at
  least daily (at most 24 hours of uploads lost), backups kept 90 days, and a restore tested every
  quarter.
- Q: Should the vault also hold personal documents that aren't financial? → A: Yes, all personal
  household documents (identity documents, certificates, medical records, vehicle, education,
  employment and legal papers), each typed and searchable; identity documents and medical records are
  sensitive by default, and expiry dates (passport, driving licence) can feed F10 reminders.
- Q: Besides English, which languages should text search work for inside scanned documents? → A:
  Hindi (Devanagari), Punjabi (Gurmukhi), Urdu and Pashto, alongside English.

## Scope boundaries

- **In scope**: financial and all other personal household documents (clarified 2026-11-28); upload,
  unaltered storage, de-duplication, metadata, linking to any record, text
  extraction for search, search and browse, viewing and downloading, password-protected files,
  superseding versions, deletion with evidence protection, full export.
- **Out of scope (other features)**: reading statement lines into transactions and the verification
  gate (F03); fetching documents from email (F03); reminders for expiry dates (F10); structured
  policy, asset, loan and bureau-report records (F16, F15, F05, F20).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Store a document exactly as received (Priority: P1)

The owner uploads a PDF loan agreement, a photo of a receipt taken on their phone, and an Excel
statement. Each file is stored unaltered and encrypted. The owner gives it (or accepts a suggested)
document type, date and issuer. If the same file has already been uploaded, the system says so and
does not store a second copy.

**Why this priority**: Every other part of the platform depends on originals being kept and
provable. F03 cannot be built without it.

**Independent Test**: Upload three files of different formats, download each and confirm it is
byte-for-byte identical to the upload; upload one again and confirm it is recognised as a duplicate.

**Acceptance Scenarios**:

1. **Given** the vault, **When** the owner uploads a 3-page PDF loan agreement, **Then** it is stored
   unaltered, shows its type, date, issuer, size, page count and upload details, and its
   fingerprint is recorded before anything else is done with it.
2. **Given** a file identical to one already stored, **When** it is uploaded again, **Then** the
   owner is told it already exists, shown the existing document, and no second copy is stored.
3. **Given** a file whose content differs by even one byte from an existing one, **When** uploaded,
   **Then** it is stored as a separate document.
4. **Given** an upload that is interrupted or fails, **When** the owner looks at the vault, **Then**
   no partial document exists and the owner sees that the upload failed and can retry.
5. **Given** a file of an unsupported type or above the size limit, **When** uploaded, **Then** it is
   refused with a clear reason.
6. **Given** a file found to contain malicious content, **When** uploaded, **Then** it is quarantined,
   never shown or opened, and the owner is told why.

---

### User Story 2 - Link documents to the records they prove (Priority: P1)

The owner links a receipt to the expense it supports, a statement to its bank account and
statement period, a loan agreement to the loan, and a policy to an insurance record. One document
can link to many records, and one record can have many documents. From any record the owner can see
its documents, and from any document the records it supports.

**Why this priority**: Linking is what turns stored files into provenance (Principle II: every
figure links to its source document).

**Independent Test**: Link one PDF to a transaction and an account, link a second document to the
same transaction, then confirm both directions show the links and that unlinking is audited.

**Acceptance Scenarios**:

1. **Given** a stored receipt and a posted expense, **When** the owner links them, **Then** the
   expense shows the receipt as its evidence and the receipt lists the expense.
2. **Given** a statement document, **When** it is linked to an account statement (F02), **Then** the
   link can record the page or row reference within the document.
3. **Given** a document linked to several records, **When** the owner unlinks one, **Then** only that
   link is removed and the change is audited.
4. **Given** an F01 entry attachment, **When** the vault is introduced, **Then** existing attachments
   appear in the vault as documents with their links intact.
5. **Given** a record type that is not yet built (for example a loan before F05), **When** the
   document is stored, **Then** it can still be stored and typed, and linked once that record
   exists.

---

### User Story 3 - Find a document fast (Priority: P1)

The owner needs "the HDFC home loan sanction letter" or "the receipt for the Samsung TV". They type
words that appear in the document or its details, or filter by type, issuer, date, linked account or
person, and get the right document within seconds.

**Why this priority**: A vault the owner cannot search is no better than a folder of files; finding
evidence quickly is the point.

**Independent Test**: With 1,000 sample documents loaded, search for words that appear only inside
one scanned receipt and confirm it is returned in the top 5 results.

**Acceptance Scenarios**:

1. **Given** a scanned receipt containing the words "Samsung" and "55 inch", **When** the owner
   searches "samsung 55", **Then** the receipt appears in the results with the matching text
   highlighted.
2. **Given** filters for type = insurance policy and issuer = HDFC ERGO, **When** applied, **Then**
   only matching documents are shown, newest first by document date.
3. **Given** a document whose text could not be extracted (for example a blurred photo), **When** it
   is listed, **Then** it is marked "no searchable text" and is still findable by its details.
4. **Given** a search, **When** results are shown, **Then** only documents of the owner's household
   appear.

---

### User Story 4 - View and download securely (Priority: P2)

The owner opens a document in the browser or on their phone to read it, or downloads the original.
Documents marked sensitive (for example PAN or Aadhaar copies) need re-authentication to open or
download.

**Why this priority**: Needed to use the vault day to day, after storing and finding.

**Independent Test**: Open a PDF and an image in the viewer, download both and compare fingerprints;
mark one as sensitive and confirm re-authentication is required and the access is audited.

**Acceptance Scenarios**:

1. **Given** a stored PDF, **When** the owner opens it, **Then** it is shown in the viewer page by
   page on desktop and phone without being altered.
2. **Given** any document, **When** the owner downloads it, **Then** the downloaded file is
   identical to the original upload.
3. **Given** a document marked sensitive, **When** the owner opens or downloads it, **Then**
   re-authentication is required and each access is recorded.

---

### User Story 5 - Handle password-protected files (Priority: P2)

Many Indian bank and card statements arrive as password-protected PDFs. The owner uploads one; the
vault stores it as received. To view it or extract its text, the owner enters the password. The
owner may choose to have the password remembered for that issuer, encrypted and never displayed.

**Why this priority**: Most statements the owner receives are protected (Principle III), so F03
depends on this, but the vault is usable for other documents without it.

**Independent Test**: Upload a protected PDF, confirm it is stored as received and marked
"locked", unlock it with the password, confirm text is extracted and searchable, and confirm the
password is not stored unless the owner opted in.

**Acceptance Scenarios**:

1. **Given** a password-protected PDF, **When** uploaded, **Then** the original protected file is
   stored unaltered and marked locked, and its fingerprint is of the original file.
2. **Given** a locked document, **When** the owner supplies the correct password, **Then** the
   document can be viewed and its text is extracted for search; the stored original stays the
   protected file.
3. **Given** the owner opts in to remember the password for "SBI Card statements", **When** the next
   SBI Card statement is uploaded, **Then** it is unlocked automatically, and the saved password is
   never shown to anyone, including the owner.
4. **Given** a wrong password, **When** entered, **Then** the owner is told it is wrong and nothing
   is stored about the attempt other than an audit record.
5. **Given** the owner removes a saved password, **When** confirmed, **Then** it is erased and later
   uploads from that issuer stay locked until a password is entered.

---

### User Story 6 - Keep newer versions without losing old ones (Priority: P3)

An insurance policy is renewed, or a lender issues a revised schedule. The owner uploads the new
document and marks it as superseding the earlier one. Both stay available; the newer one is shown by
default.

**Why this priority**: Keeps history complete (Principle I) for documents that change over time;
not needed for first use.

**Independent Test**: Upload a 2025 policy and a 2026 renewal, mark the second as superseding the
first, and confirm both are retained, linked, and the newer is the default.

**Acceptance Scenarios**:

1. **Given** a 2025 policy document, **When** the owner uploads the 2026 renewal and marks it as
   superseding, **Then** both are kept, linked as a version chain, and the 2026 one is shown by
   default with the older one one click away.
2. **Given** a document's details (type, date, issuer, tags, notes), **When** the owner corrects them,
   **Then** the details change, the original file does not, and the change is audited.
3. **Given** a stored original, **When** anyone tries to replace its content, **Then** the change is
   refused; a new file is always a new document.

---

### User Story 7 - Delete or export, with evidence protected (Priority: P3)

The owner deletes a document uploaded by mistake, or exports their whole vault. Deleting a document
that is evidence for posted ledger facts is allowed only after a clear warning and
re-authentication; the facts keep a record that their evidence was deleted.

**Why this priority**: The owner must control and be able to remove their data (Principle X), but
this is rare.

**Independent Test**: Delete an unlinked document and confirm it goes to the bin and is permanently
removed after the retention period; attempt to delete a document linked to posted entries and
confirm the warning, re-authentication and the evidence-deleted marker; export all and confirm the
archive matches the vault.

**Acceptance Scenarios**:

1. **Given** an unlinked document, **When** the owner deletes it, **Then** it moves to a bin,
   disappears from search, can be restored for 30 days, and is then permanently and verifiably
   removed.
2. **Given** a document that is the source for posted entries, **When** the owner deletes it,
   **Then** they are shown which records depend on it, must re-authenticate and confirm, and
   afterwards those records show "source document deleted" with the document's fingerprint, type and
   date retained.
3. **Given** the owner requests a full export, **When** it completes, **Then** they receive every
   stored original plus an index of each document's details and links, after re-authentication.
4. **Given** a document in the bin, **When** the owner chooses "delete permanently", **Then** they
   are warned it cannot be undone and the removal happens immediately.

---

### Edge Cases

- **Same content, different file name**: treated as the same document; the additional file name is
  recorded.
- **Same statement as PDF and as Excel**: different content, so two documents; the owner can link
  both to the same statement.
- **Very large multi-page scans** (for example a 120-page loan agreement): stored and viewable;
  text extraction may finish later, and the document shows "text pending" until it does.
- **Text extraction fails or is partial**: the document stays stored and usable; the status shows
  failed or partial, and the owner can retry.
- **Extracted text is wrong**: extracted text is a search aid only and is never treated as a fact;
  facts come from verified extraction in F03 or owner entry.
- **Phone photos with orientation data**: shown the right way up in the viewer without altering the
  stored original.
- **Document with no date**: allowed; the upload date is used for sorting and the document date
  shows as unknown, not as the upload date.
- **Password-protected file whose password is never supplied**: remains stored and locked,
  findable by its details, and listed among locked documents.
- **Restoring a document whose fingerprint now exists again** (re-uploaded while in the bin): the
  restore merges with the existing document and keeps all links.
- **Deleting a person or account a document is linked to**: not possible in F01/F02 (they are
  closed, not deleted), so links remain valid.
- **Storage failure after upload confirmation**: must not happen; a document is only shown as
  stored once it is durably stored.

## Requirements *(mandatory)*

### Functional Requirements

**Storing**

- **FR-001**: System MUST accept uploads of PDF, JPEG, PNG, HEIC, XLS, XLSX, CSV, EML, DOCX and TXT
  files up to 50 MB each, singly or in batches of up to 50 files, from desktop and phone.
- **FR-002**: System MUST store each uploaded file unaltered and compute its content fingerprint
  before any processing, and MUST show a document as stored only once it is durably stored.
- **FR-003**: System MUST de-duplicate documents by content fingerprint within a household: an
  identical file is never stored twice, and the owner is shown the existing document.
- **FR-004**: System MUST NOT allow the content of a stored original to be changed or replaced by any
  user or process.
- **FR-005**: System MUST check every upload for malicious content before it can be viewed and
  quarantine any file that fails.
- **FR-006**: System MUST store every document encrypted, such that access to the storage alone does
  not reveal any document's content.
- **FR-007**: Uploads MUST be all-or-nothing per file: a failed upload leaves no partial document and
  is reported to the owner.

**Details and organisation**

- **FR-008**: Each document MUST have details: type (from a maintained list including bank
  statement, card statement, receipt, invoice, loan agreement, sanction letter, loan statement of
  account, insurance policy, premium receipt, tax document, warranty card, bureau report, property
  paper; and personal types: identity document (PAN, Aadhaar, passport, voter ID, driving licence),
  certificate (birth, marriage, education), medical record, vehicle paper (registration, pollution
  certificate), employment paper (offer letter, payslip), legal document (will, deed), other), document date (or unknown), issuer, related people, tags,
  notes, original file name(s), size, page count, source (manual upload, or the feature that added
  it) and upload time.
- **FR-009**: System MUST suggest type, date and issuer from the document's content or file name
  where it can, for the owner to accept or change; suggestions are never applied as facts without
  the owner or a verified feature confirming them.
- **FR-010**: Changes to document details MUST be allowed and audited, and MUST never alter the
  original file.
- **FR-011**: System MUST let the owner mark documents as sensitive; identity documents and medical
  records MUST be sensitive by default.
- **FR-012**: System MUST let the owner record that one document supersedes another, keeping both in
  a version chain with the newest shown by default.
- **FR-013**: System MUST let the owner record an expiry or renewal date on a document, available to
  other features (for example F10 reminders).

**Linking**

- **FR-014**: System MUST let a document link to any number of records (account, account statement,
  transaction/journal entry, loan, credit card, investment, insurance policy, asset, property,
  person) and a record link to any number of documents.
- **FR-015**: A link MAY record a location within the document (page, row or reference).
- **FR-016**: System MUST show a record's documents from the record and a document's records from the
  document.
- **FR-017**: Linking and unlinking MUST be audited.
- **FR-018**: Attachments created under F01 MUST be vault documents, with no change to their links.

**Text and search**

- **FR-019**: System MUST extract text from every document it can read (including scanned images and
  photos), store it alongside the document, and show its extraction status (pending, done, partial,
  failed, no text, locked). Text recognition MUST support English, Hindi (Devanagari), Punjabi
  (Gurmukhi), Urdu and Pashto (both right-to-left scripts), including documents that mix these
  languages; search MUST work in each of these scripts and display right-to-left text correctly.
- **FR-020**: Extracted text MUST be used only for search and suggestions and MUST NOT be treated as
  a financial fact.
- **FR-021**: System MUST let the owner search across document text and details, and filter by type,
  issuer, document date range, linked account, linked record, person, tag, sensitivity and lock
  status, with matched text highlighted.
- **FR-022**: Search MUST return only the owner's household's documents, and MUST exclude documents
  in the bin.

**Viewing and downloading**

- **FR-023**: System MUST let the owner view PDFs and images in the app on desktop and phone, page by
  page, without altering the original.
- **FR-024**: System MUST let the owner download any original, identical to what was uploaded.
- **FR-025**: Opening or downloading a sensitive document MUST require re-authentication, and every
  open and download of any document MUST be recorded.

**Password-protected files**

- **FR-026**: System MUST store password-protected files as received, mark them locked, and let the
  owner unlock them for viewing and text extraction by entering the password.
- **FR-027**: System MUST store a file password only when the owner opts in, scoped to an issuer and
  document type, encrypted, and never displayed to anyone; the owner MUST be able to remove a saved
  password at any time.
- **FR-028**: System MUST NOT store net-banking credentials, OTPs, PINs or CVVs, and MUST NOT ask for
  them.

**Deletion and export**

- **FR-029**: Deleting a document MUST move it to a bin from which it can be restored for 30 days,
  after which it is permanently and verifiably removed; the owner MAY permanently delete from the bin
  sooner after a warning.
- **FR-030**: Deleting a document that is the source for posted ledger entries or other records MUST
  show the dependent records and require re-authentication and confirmation; those records MUST
  then show "source document deleted" with the document's fingerprint, type and date retained.
- **FR-031**: System MUST let the owner export all documents (originals plus an index of details and
  links), after re-authentication.
- **FR-032**: Every store, detail change, link change, view, download, unlock, delete, restore and
  export MUST write an audit record.

**Backup and recovery**

- **FR-032a**: Stored documents, their details, links and extracted text MUST be backed up, encrypted,
  at least once a day to a second location separate from primary storage, so that at most 24 hours of
  uploads can be lost; backups MUST be kept for 90 days.
- **FR-032b**: A full restore from backup MUST be tested at least once a quarter, and the result
  recorded; a failed backup or restore test MUST be visible to the owner.
- **FR-032c**: A document permanently deleted (FR-029, FR-030) MUST also disappear from backups once
  the 90-day backup retention has passed, and the owner MUST be told this when deleting.

**Access and sharing**

- **FR-033**: Documents MUST be accessible only to authenticated members of the owning household and
  isolated from every other household. Within the household, the owner MUST be able to see
  everything; other members MUST see only documents they uploaded or that link to records they hold
  or are responsible for (F01 FR-040a), and every member's access MUST be audited.
- **FR-034**: System MUST NOT send document content to any external service (including external text
  recognition) without the owner's explicit, per-integration authorisation.

### Key Entities *(include if feature involves data)*

- **Document**: one stored original (fingerprint, encrypted content, size, page count, format,
  original file names, upload time and source, lifecycle: active, in bin, deleted, quarantined).
- **Document details**: type, document date, issuer, people, tags, notes, sensitivity, expiry or
  renewal date, suggested-versus-confirmed flags.
- **Extracted text**: the searchable text of a document with its extraction status; a search aid,
  never a fact.
- **Document link**: a link between a document and a record of any supported kind, with an optional
  location in the document.
- **Version chain**: the supersedes/superseded-by relationship between documents.
- **Saved file password**: an opted-in, encrypted, never-displayed password scoped to an issuer and
  document type.
- **Deleted-evidence marker**: what remains on a dependent record after its source document is
  deleted (fingerprint, type, date, deletion time and who deleted it).
- **Access record**: the audit of views, downloads, unlocks and exports.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of downloaded originals are byte-for-byte identical to their uploads across a test
  set of at least 500 documents in every supported format.
- **SC-002**: 100% of exact duplicate uploads are recognised and not stored twice; 0 different files
  are wrongly merged.
- **SC-003**: The owner finds a known document in under 30 seconds in at least 90% of attempts, with
  a vault of 1,000 documents, measured with at least 5 participants.
- **SC-004**: For known-item text searches over 10,000 documents, the target document appears in the
  top 5 results at least 90% of the time, and results appear in under 2 seconds; this holds
  separately for each supported language (English, Hindi, Punjabi, Urdu, Pashto) in the test set.
- **SC-005**: Text extraction completes for 95% of documents of up to 20 pages within 2 minutes of
  upload.
- **SC-006**: A batch of 20 statement files uploads and is stored in under 1 minute on a home broadband
  connection of 50 Mbit/s upload, with files averaging 2 MB.
- **SC-007**: Inspecting the underlying storage directly reveals no readable document content in
  100% of checks.
- **SC-008**: Saved file passwords are never displayed or exported, verified across every screen,
  export and log.
- **SC-009**: 100% of views, downloads, unlocks, deletions and exports have an audit record.
- **SC-010**: Cross-household access attempts to documents are refused in 100% of automated
  isolation tests.
- **SC-011**: In each quarterly restore test, 100% of documents stored more than 24 hours before the
  backup point are restored byte-for-byte identical, with their details and links.

## Assumptions

- **Built alongside F03**: F03 stores every imported original in the vault and adds its own
  structured extraction; the vault's text extraction is for search only.
- **Text recognition runs inside the platform** by default; any external recognition service is off
  until the owner authorises it per integration (Principle X).
- **Languages (clarified 2026-11-28)**: English, Hindi, Punjabi (Gurmukhi), Urdu and Pashto from the
  start; documents in other languages are still stored and findable by their details, and more
  languages can be added later. Recognition accuracy for Pashto and Urdu scans may be lower than for
  English; the extraction status shows partial results honestly.
- **Limits**: 50 MB per file and 50 files per batch are defaults for a single household and can be
  changed.
- **Bin retention**: 30 days, a common default; the owner can empty the bin sooner.
- **Saved passwords** are scoped to issuer and document type because Indian statement passwords
  are typically a fixed pattern per issuer (for example name plus date of birth); the owner enters
  the resulting password, not the pattern.
- **Users (aligned with F01 clarification, 2026-11-28)**: the owner sees all documents; other members
  see only documents they uploaded or that link to records they hold or are responsible for.
- **Reminders** for expiry and renewal dates are sent by F10, which reads the dates recorded here.
