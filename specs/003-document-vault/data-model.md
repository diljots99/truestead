# Data Model: Document Vault (F09)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

The conventions are the same as F01 ([../001-ledger-core/data-model.md](../001-ledger-core/data-model.md)):

- UUID v7 ids.
- `tenant_id UUID NOT NULL` with an RLS policy on every tenant-owned table.
- `created_at` and `created_by` on every table.
- Tables marked **append-only** reject `UPDATE` and `DELETE` by trigger.
- Every change listed under "Audit" writes an audit record in the same transaction.

References into other modules (ledger entries and accounts, people, F02 accounts and statements) are
`target_id` UUID columns on `document_link`. They have **no database foreign key**, because the
target table depends on `target_type` and the vault must not know other modules' tables. Integrity is
kept by the link-target registry (`exists` is checked when a link is made; F01 and F02 never delete
those records, they close or reverse them).

**No table in this feature stores a financial figure.** Document text, details and suggestions are
search aids and evidence metadata, never facts about money (FR-020).

---

## Shared reference data (not tenant-owned; read-only to the application role)

### DocumentType

Loaded from `reference/document_types_v1.json`. Versioned separately from tenant data.

| Field | Type | Rules |
|---|---|---|
| code | text PK | for example `bank_statement`, `loan_agreement`, `identity_document`, `other` |
| label | text | plain-language name |
| group | enum `financial`, `personal` | |
| sensitive_default | bool | true for identity documents and medical records (FR-011) |
| has_expiry | bool | the UI offers an expiry date (FR-013) |
| dataset_version | text | `document_types_v1` |

The first version holds the FR-008 list: financial (bank statement, card statement, receipt, invoice,
loan agreement, sanction letter, loan statement of account, insurance policy, premium receipt, tax
document, warranty card, bureau report, property paper) and personal (identity document, certificate,
medical record, vehicle paper, employment paper, legal document, other). Sub-kinds such as PAN or
passport are tags or the issuer, not types.

---

## Tenant tables

### Document (`document`, extended from F01)

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| tenant_id | UUID | |
| sha256 | char(64) | fingerprint of the original bytes; set before anything else (FR-002) |
| media_type | text | sniffed, never from the file name (R6) |
| size_bytes | bigint | `<= 50 MB` (setting) |
| storage_key | text null | `{tenant}/{document_id}` for new documents; F01 keys are kept as they are; null only for `purged` and `quarantined` |
| wrapped_data_key | bytea null | per-document key wrapped by the tenant key; null only for `purged` and `quarantined` |
| original_filename | text | the first name seen (more in `document_filename`) |
| lifecycle | enum `active`, `in_bin`, `purged`, `quarantined` | see state transitions |
| source | text | `manual_upload`, or the feature name that stored it (`ingestion`, `ledger`, …) |
| page_count | int null | read at upload for PDFs, set to 1 for single images, filled by extraction for other formats; null = unknown |
| is_locked | bool | password-protected original (R14); false once known to open without a password |
| scan_engine, scanned_at | text, timestamptz | scanner name and version, and when |
| quarantine_reason | text null | only for `quarantined` |
| binned_at, binned_by | timestamptz, text | set while `in_bin` |
| purged_at | timestamptz null | set when `purged` |
| fixity_checked_at | timestamptz null | last re-hash (R10) |
| fixity_ok | bool null | null = never checked |
| created_at, created_by | | upload time and uploader (drives member visibility, R11) |

**Constraints**

- `UNIQUE (tenant_id, sha256) WHERE lifecycle = 'active'` (FR-003). Replaces F01's unconditional
  unique constraint.
- `CHECK (lifecycle IN ('purged','quarantined') OR (storage_key IS NOT NULL AND wrapped_data_key IS
  NOT NULL))`.
- **Immutability trigger**: any `UPDATE` that changes `sha256`, `media_type`, `size_bytes`,
  `storage_key`, `wrapped_data_key`, `created_at` or `created_by` is rejected, except the one
  transition to `purged` (which nulls `storage_key` and `wrapped_data_key`). `DELETE` is rejected
  for every row, including quarantined ones. (FR-004)

**Audit**: upload, duplicate upload, quarantine, delete, restore, purge, fixity failure.

### DocumentFilename (`document_filename`)

Every name a document arrived under (spec edge case: same content, different name).

| Field | Type | Rules |
|---|---|---|
| document_id | UUID | |
| filename | text | up to 255 characters; unique per document |
| first_seen_at | timestamptz | |

Removed on purge.

### DocumentDetail (`document_detail`, 1:1 with Document)

Only **confirmed** values. Unknown is null, never a default.

| Field | Type | Rules |
|---|---|---|
| document_id | UUID PK | |
| doc_type | text null → DocumentType | null = unknown ("needs details") |
| document_date | date null | null = unknown; never set to the upload date |
| issuer_name | text null | free text |
| issuer_key | text null | casefolded, punctuation-stripped `issuer_name`; used for filters and password scope |
| is_sensitive | bool | defaults from the type's `sensitive_default` when the type is set; the owner can override |
| expires_on | date null | FR-013 (passport, licence, policy end) |
| renew_by | date null | FR-013; must be `<= expires_on` when both are set |
| tags | text[] | lower-cased, up to 20, each up to 40 characters |
| notes | text | up to 2,000 characters |
| supersedes_id | UUID null → Document | the older document this one replaces (FR-012) |
| details_version | int | bumped on every change (optimistic concurrency) |

**Constraints**

- `UNIQUE (supersedes_id) WHERE supersedes_id IS NOT NULL`: a document is superseded by at most one.
- Cycle and cross-tenant checks in the domain; a deferred trigger rejects `supersedes_id =
  document_id`.

**Audit**: every change with before and after (FR-010, FR-032).

### DocumentSuggestion (`document_suggestion`)

Suggested values for the owner to accept (FR-009). Replaced as a set each time extraction finishes.

| Field | Type | Rules |
|---|---|---|
| document_id | UUID | |
| field | enum `doc_type`, `document_date`, `issuer`, `expires_on` | |
| value | text | |
| confidence | enum `high`, `medium`, `low` | |
| source | text | for example `filename`, `text:keyword`, `text:date_near_phrase` |
| rules_version | text | the suggestion rule set that produced it |

Never read by any query as a fact. Removed on purge.

### DocumentText (`document_text`, 1:1 with Document)

| Field | Type | Rules |
|---|---|---|
| document_id | UUID PK | |
| status | enum `pending`, `done`, `partial`, `failed`, `no_text`, `locked` | FR-019 |
| sealed_text | bytea null | AES-256-GCM under the document's data key (R13); null until text exists |
| pages_done, pages_total | int null | progress for large scans |
| failed_pages | int[] | pages that could not be read, for the `partial` status |
| engine, engine_version | text | for example `pdf-text`, `tesseract 5.x` |
| languages | text[] | recognition models used (`eng`, `hin`, `pan`, `urd`, `pus`) |
| mean_confidence | numeric(5,2) null | OCR confidence, 0–100 |
| error | text null | plain reason for `failed` (no content) |
| updated_at | timestamptz | |

Extracted text is a search aid only (FR-020). The ledger and every report never read it.

### DocumentSearch (`document_search`, 1:1 with Document)

| Field | Type | Rules |
|---|---|---|
| document_id | UUID PK | |
| vector | tsvector | blind-token lexemes with positions and weights (R13) |
| index_version | int | tokeniser and folding-table version; a mismatch queues a re-index |

GIN index on `vector`. Contains no readable word. Removed on purge. Rows for `in_bin` documents are
kept, but every search query joins `document.lifecycle = 'active'` (FR-022).

### DocumentLink (`document_link`)

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| tenant_id, document_id | UUID | |
| target_type | text | must be registered (R3): `journal_entry`, `ledger_account`, `person`, `financial_account`, `statement`, and later `loan`, `credit_card`, `investment`, `insurance_policy`, `asset`, `property` |
| target_id | UUID | |
| locator | jsonb null | `{page?: int, row?: int, reference?: text}` (FR-015) |
| is_evidence | bool | the document is the proof for the record (F01 `is_evidence`, and F03 source links) |
| state | enum `active`, `document_deleted` | |
| marker_sha256, marker_doc_type, marker_document_date | char(64), text, date | snapshot, set when the document is deleted (FR-030) |
| marker_deleted_at, marker_deleted_by | timestamptz, text | |
| created_at, created_by | | |

**Constraints**

- `UNIQUE (tenant_id, document_id, target_type, target_id, COALESCE(locator, '{}'::jsonb))`: the
  same document can link to the same record at several places, never twice at the same one.
- Links are created only for an `active` document.
- `state = document_deleted` rows keep their snapshot even after the document is `purged`.

**Audit**: link, unlink, marker set, marker cleared (restore).

### SavedFilePassword (`saved_file_password`)

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| tenant_id | UUID | |
| issuer_key | text | scope: the issuer (R12) |
| doc_type | text | scope: the document type |
| label | text | owner-chosen, not secret (for example "Mine", "Spouse") |
| wrapped_secret | bytea | `keys.wrap(purpose="file-password")`; never serialised, exported or logged |
| last_success_at | timestamptz null | orders the try list |
| created_at, created_by | | |

**Constraints**: at most 5 rows per `(tenant_id, issuer_key, doc_type)` (enforced in the application
and by a trigger); `UNIQUE (tenant_id, issuer_key, doc_type, label)`. Removing a password deletes the
row.

**Audit**: save password, remove password, auto-unlock success and failure (never the secret).

### Unlock grant (not a table)

A short-lived server-side record in Redis (`unlock:{user}:{document}`, 30-minute TTL): the password
sealed under the tenant key. Created by `POST /documents/{id}/unlock`, used by extraction and page
rendering, deleted on expiry or logout. It is never returned by any API.

### View token (not stored)

A signed, timestamped token (Django signing) binding user, document and an expiry of 15 minutes,
issued by `POST /documents/{id}/open`. It carries no secret.

---

## Operational tables (single-deployment, not tenant-owned)

### BackupRun (`backup_run`)

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| kind | enum `backup`, `restore_test` | |
| status | enum `running`, `succeeded`, `failed` | |
| started_at, finished_at | timestamptz | |
| db_dump_name | text null | `db-YYYY-MM-DD.dump.age` |
| objects_copied, documents_checked | int null | |
| failures | int | restore test: documents whose hash did not match, or whose details or links were missing |
| reason | text null | plain-language failure reason, no content |

The vault health panel reads the latest rows (FR-032b). A first deployment is single-tenant; a SaaS
spec would add `tenant_id` and per-tenant views.

### BackupTombstone (`backup_tombstone`)

| Field | Type | Rules |
|---|---|---|
| storage_key | text PK | an object that was purged |
| purged_at | timestamptz | the backup job deletes the object copy once `purged_at` is more than 90 days old (FR-032c) |
| copy_deleted_at | timestamptz null | |

---

## State transitions

### Document lifecycle

```text
                upload (clean)               delete                 30 days, or "delete permanently"
 (none) ───────────────────────▶ active ───────────────▶ in_bin ─────────────────────────────────▶ purged
    │                              ▲                        │
    │  infected                    └──── restore ───────────┘   (merge into an active copy if one exists)
    └────────────────────▶ quarantined ──── dismiss ────────▶ (owner dismisses: row becomes a `purged` tombstone; no bytes ever kept)
```

- A document is `active` only once the object is durably stored and the row has committed (FR-002).
- `in_bin → active` is blocked only if the bin retention has passed (the purge task runs daily;
  restoring on the last day is allowed).
- `purged` is terminal. Its tombstone keeps fingerprint, media type, document type, document date,
  `purged_at` and who deleted it.
- `quarantined` rows hold no bytes, no text and no links; the owner can dismiss the record, which turns it into a `purged` tombstone (rows are never deleted).

### Extraction status

```text
pending ──▶ done
   │   └──▶ partial ──(retry)──▶ pending
   │   └──▶ failed  ──(retry)──▶ pending
   │   └──▶ no_text
   └──▶ locked ──(unlock, or auto-unlock)──▶ pending
```

`done` and `no_text` can be re-run by "retry extraction" (for example after a model update).

### Link state

```text
active ──(document deleted, heavy path)──▶ document_deleted ──(restore)──▶ active
```

### Locked documents

```text
upload ──▶ is_locked = true, text status = locked
       ──▶ (saved password matches, or owner unlocks) ──▶ text extracted; the stored original stays protected
```

---

## Cross-module effects

| Module | Change | Why |
|---|---|---|
| `ledger` | `entry_attachment` rows copied into `document_link` (`target_type = journal_entry`); `attachments_for`, `attach`, `detach`, `visible_document` call `documents.application`; registers `LinkTarget` for `journal_entry`, `ledger_account` and `person` (identity stays a base module) | R4, FR-018 |
| `accounts` (F02) | registers `financial_account` and `statement`; creates the `statement` link when a statement document is attached | R3, R4 |
| `ingestion` (F03, later) | stores originals with `documents.application.store(...)`, then creates an evidence link with a locator for every posted entry | R3, spec "Used by" |
| `reminders` (F10, later) | reads `documents.application.expiry.upcoming(until)` | FR-013 |

## Relationships

```text
Tenant 1─* Document 1─1 DocumentDetail        Document 1─0..1 DocumentText
Document 1─0..1 DocumentSearch                Document 1─* DocumentFilename
Document 1─* DocumentSuggestion               Document 1─* DocumentLink ─▶ (record in another module, by registry)
Document 0..1─1 Document (supersedes_id)      Tenant 1─* SavedFilePassword (scoped by issuer_key + doc_type)
DocumentDetail *─1 DocumentType (shared reference data)
```
