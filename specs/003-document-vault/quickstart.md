# Quickstart: validating the Document Vault (F09)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md)

This guide proves F09 works end to end once it is implemented. It lists the prerequisites, the
commands, and the scenarios with their expected results. It contains no implementation code. All
documents are synthetic (CLAUDE.md, "No real financial data"): they come from
`tests/fixtures/anonymised/f09/`.

## Prerequisites

- Everything in the F01 quickstart ([../001-ledger-core/quickstart.md](../001-ledger-core/quickstart.md)).
- F01 US8 (attachments) is implemented; F02 is needed only for the statement-link scenario.
- `.env` has the F09 variable names (names only in `.env.example`): `DOCUMENT_MASTER_KEY` (already
  present), `DOCUMENT_SEARCH_KEY` (per-tenant blind-token key source), `CLAMD_HOST`, `CLAMD_PORT`,
  `BACKUP_S3_ENDPOINT_URL`, `BACKUP_S3_BUCKET`, `BACKUP_S3_ACCESS_KEY_ID`,
  `BACKUP_S3_SECRET_ACCESS_KEY` and `BACKUP_AGE_RECIPIENT` (the **public** key only).
- The worker image contains `tesseract-ocr` with the `eng`, `hin`, `pan`, `urd` and `pus` models,
  `rclone`, `age` and `postgresql-client`. Local Windows development uses the Docker image; nothing is
  installed on the host.
- **Memory budget** (R5): the API container needs about 450 MB of headroom for 4 concurrent
  50 MB uploads.

## Setup

```powershell
docker compose up -d postgres redis minio clamav
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household
```

```powershell
cd backend; uv run python manage.py load_f09_fixtures --sample
```

```powershell
docker compose up -d worker
```

```powershell
cd frontend; pnpm install; pnpm generate:api; pnpm dev
```

`load_f09_fixtures --sample` uploads a small set of synthetic documents (one of each format, one per
language, one locked PDF) through the public application interface. `--corpus 10000` generates the
large search corpus used by the acceptance tests.

## Automated gates (all must pass)

Each command is started with an explicit timeout set from an estimate (constitution, Development
Workflow). Measure the small size first, then scale. Report the estimate and the actual time.

```powershell
cd backend; uv run pytest --cov --cov-branch --cov-fail-under=100
```

```powershell
cd backend; uv run lint-imports ../.importlinter; uv run ruff check; uv run mypy .
```

```powershell
cd backend; uv run pytest -m property --hypothesis-profile=nightly tests/property/documents
```

```powershell
cd backend; uv run pytest tests/acceptance/documents tests/isolation tests/contract
```

```powershell
cd frontend; pnpm lint; pnpm test --coverage; pnpm playwright test documents
```

## The accuracy spike (run first; it gates the OCR design)

```powershell
cd backend; uv run python manage.py documents_ocr_benchmark --languages eng,hin,pan,urd,pus
```

**Expected**: a table per language of word accuracy and known-item top-5 retrieval on the synthetic
fixture set. SC-004's 90% must hold for every language before text extraction is built out (research
R8). A language that fails is moved to a different local engine behind the `TextRecognizer` port.

## Scenario 1: store exactly as received (US1, SC-001, SC-002)

1. Upload a PDF, a phone-photo JPEG and an XLSX from the fixtures.
2. Download each. **Expected**: every download has the same SHA-256 as the upload.
3. Upload one of them again, under a different file name. **Expected**: `deduplicated: true`, the
   existing document is shown, the new name appears on the document, no second object in storage.
4. Change one byte of a file and upload it. **Expected**: stored as a separate document.
5. Upload a 51 MB file, a `.exe` renamed `.pdf`, a macro-enabled workbook, and the EICAR test file.
   **Expected**: refused with 413, 415, 415 and 422 `file_quarantined`; no row for the first three,
   a quarantine record (no bytes) for the last; nothing readable in storage.
6. Stop the scanner (`docker compose stop clamav`) and upload. **Expected**: 503
   `scanner_unavailable`, nothing stored. Start it again and retry; it succeeds.
7. Kill the API process during an upload of a large file. **Expected**: after restart there is no
   partial document, and the nightly orphan sweep removes any stray object.

## Scenario 2: link to the records documents prove (US2)

1. Link a receipt to a posted expense, and a statement PDF to an F02 statement with `page: 2`.
2. **Expected**: the expense and the statement list the document; the document lists both records
   with plain-language labels; a second document on the same expense appears alongside the first.
3. Unlink one record. **Expected**: only that link goes; the audit chain shows both events.
4. After the F01 attachment migration, open an old entry. **Expected**: its attachments appear in
   the vault with the same links and the `is_evidence` flag intact.

## Scenario 3: find a document fast (US3, SC-003, SC-004)

1. Load the 10,000-document corpus. Search for words that appear only inside one scanned receipt in
   each language (English, Hindi, Punjabi, Urdu, Pashto).
2. **Expected**: the receipt is in the top 5 results at least 90% of the time per language, results
   return in under 2 seconds, and the matched words are highlighted. Urdu and Pashto snippets read
   right-to-left.
3. Apply `doc_type = insurance_policy` and `issuer = HDFC ERGO`. **Expected**: only matching
   documents, newest document date first.
4. Open a document with a blurred photo. **Expected**: marked "no searchable text" and still found
   by its details.
5. Sign in as a household member who is not the owner. **Expected**: only documents they uploaded or
   that link to records they can see appear in lists and search.

## Scenario 4: view and download securely (US4)

1. Open a PDF and an image on a phone-sized viewport. **Expected**: pages load one at a time,
   upright, and the stored file is unchanged.
2. Mark a document sensitive (identity documents already are). Open it without recent
   re-authentication. **Expected**: 401 `reauthentication_required`; after re-authenticating it
   opens, and the audit shows who opened it and when.
3. Search a word that is inside a sensitive document. **Expected**: the document is listed with
   "match in text, re-authenticate to see where" and no snippet until re-authentication.

## Scenario 5: password-protected statements (US5, SC-008)

1. Upload the locked fixture PDF. **Expected**: stored as received, marked locked, text status
   `locked`, fingerprint equals the protected file's.
2. Unlock it with a wrong password. **Expected**: refused; only an audit record exists.
3. Unlock with the right password and tick "remember for this issuer". **Expected**: text is
   extracted and searchable; the stored original is still protected.
4. Upload a second locked PDF with the same issuer and type. **Expected**: unlocked automatically;
   the saved password appears nowhere (screens, API responses, export, logs).
5. Remove the saved password and upload another. **Expected**: stays locked until a password is
   entered.

## Scenario 6: newer versions (US6)

1. Upload a 2025 policy and its 2026 renewal; mark the renewal as superseding.
2. **Expected**: both kept; the list shows the 2026 one; the detail page shows the chain.
3. Try to change a stored file's content through the API, the admin and a direct SQL `UPDATE`.
   **Expected**: refused every time (the database trigger rejects the SQL update).

## Scenario 7: delete, restore and export with evidence protected (US7, SC-009)

1. Delete an unlinked document. **Expected**: it is in the bin, gone from search, and restorable.
2. Delete a document linked to a posted entry. **Expected**: the dependent records are listed, the
   backup-retention sentence is shown, re-authentication and confirmation are required; afterwards
   the entry shows "source document deleted" with the fingerprint, type and date.
3. Re-upload the same file while another copy is in the bin, then restore the binned one.
   **Expected**: they merge and all links are kept.
4. Fast-forward 30 days (test clock). **Expected**: the purge task removes the object (confirmed by a
   storage `HEAD`), the text and the details; the tombstone and link markers remain.
5. Request an export and download it. **Expected**: every original (byte-identical), `index.json`,
   `index.csv` and `manifest.sha256` whose hashes match; no saved passwords; an audit record for the
   request and the completion.

## Scenario 8: backup and restore (SC-011)

```powershell
cd backend; uv run python manage.py documents_backup_run
```

```powershell
cd backend; uv run python manage.py backup_restore_test
```

**Expected**: the dump and any new objects appear in the second location; the restore test restores
into a scratch database, and 100% of documents older than 24 hours before the backup point are
byte-identical, with their details and links present. Both runs appear on the vault health panel.
Break the test on purpose (corrupt one object): the run fails and a visible alert appears.

## Scenario 9: isolation and storage inspection (SC-007, SC-010)

- The isolation suite asserts that no endpoint, search, export or viewer request returns another
  household's or another member's document.
- Inspect the storage bucket and a `pg_dump` of the database directly. **Expected**: no readable
  document content, no readable extracted text, no readable search words, no readable password.

## Definition of done for this feature

All gates above pass, the OCR benchmark meets SC-004 for all five languages, Scenarios 1–9 pass on the
synthetic fixtures, the F01 attachment migration is verified on the F01 dev data, the quarterly
restore-test schedule is registered, and the owner's offline key escrow (master key and backup
private key) is documented in the runbook.
