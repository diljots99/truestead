# Data Model: Statement & Email Ingestion (F03)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

The conventions are the same as F01 ([../001-ledger-core/data-model.md](../001-ledger-core/data-model.md)):

- UUID v7 ids.
- `tenant_id UUID NOT NULL` with an RLS policy on every tenant-owned table.
- Money is `NUMERIC(19,4)` plus `currency CHAR(3)` (the currency is on the statement).
- `created_at` and `created_by` on every table.
- Tables marked **append-only** reject `UPDATE` and `DELETE` by trigger.
- Every change listed under "Audit" writes an audit record in the same transaction.

References into other modules (documents, F02 accounts and statements, ledger entries, people) are UUID
columns. Each has a database foreign key added with raw SQL in the migration, so integrity holds without
the module importing the other module's models (Principle VII).

**This module stores no financial fact.** Staged lines and statement values are *evidence being read*;
facts live in the ledger once posted. Posted entries are never edited. Two kinds of stored amount exist
and neither is a balance: values **copied from a document** (a statement's opening and closing balances,
a line's running balance) and **gate expectations** recorded at the moment of a check. No balance, total
or report reads them (Principle I).

---

## Shared reference data (not tenant-owned; read-only to the application role)

### BuiltinReader

Shipped as versioned JSON in `pfm/ingestion/infrastructure/reference/readers/` and loaded at start-up.
There is no table; `reader_key`, `version` and `dataset_version` are recorded on each import.

| Field | Type | Rules |
|---|---|---|
| reader_key | text | `{institution}.{statement_type}.{input}`, for example `hdfc.bank_account.pdf` |
| version | int | increases with every shared change; earlier versions stay available |
| institution_code | text | an F02 `Institution.code` |
| statement_type | enum `bank_account`, `credit_card`, `alert` | |
| input | enum `pdf`, `sheet`, `email` | |
| definition | JSON | validated against `contracts/reader-spec.schema.json` |
| dataset_version | text | for example `readers_v1` |

The eight starting formats (HDFC Bank, SBI, ICICI Bank, IDFC FIRST Bank, Union Bank of India savings or
current; slice, OneCard, SBI Card credit card) each ship one reader per input kind the institution offers,
and each has a golden fixture (R18).

---

## Tenant tables

### Import

One attempt to ingest one original document (an alert email is also an import, of kind `alert`).

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| tenant_id | UUID | |
| document_id | UUID → Document | the vault original; **unique per tenant**, so the same document is one import |
| kind | enum `statement`, `alert` | |
| source | enum `upload`, `email` | |
| source_ref | JSON null | for email: mailbox id, provider message id, sender, received time; never subject or body |
| state | enum `received`, `reading`, `needs_review`, `ready`, `posting`, `posted`, `duplicate`, `failed`, `undone` | see state transitions |
| stage | text | the current stage name, for progress |
| progress | int | 0–100 |
| attempt | int | starts at 1; increases on re-run |
| account_id | UUID null → FinancialAccount | the matched or chosen account (F02) |
| reader_key, reader_version | text null, int null | recorded when a reader is selected (FR-009b) |
| reader_kind | enum `builtin`, `household`, `mapping`, `ai` null | |
| read_by | enum `reader`, `ai` | `ai` imports are never auto-posted |
| statement_id | UUID null → Statement (F02) | set when posted |
| supersedes_import_id | UUID null → Import | a replacement document for a failed import |
| issuer_hint | text null | from the mailbox sender rule, the file name or the owner; used for password lookup |
| auto_posted | bool | true when posted without a click |
| error | text null | plain-language reason for `failed`; never content |
| posted_at, posted_by | timestamptz null, text null | |
| undone_at, undone_by | timestamptz null, text null | |
| created_at, created_by | | |

**Constraints**: `UNIQUE (tenant_id, document_id)`; `account_id` is required before `posting`;
`statement_id` is set only when `state = posted`; `read_by = 'ai'` forbids `auto_posted`.

**Audit**: create, re-run, account chosen, post, auto-post, undo, fail, supersede.

### ExtractedStatement (1:1 with Import, kind `statement`)

| Field | Type | Rules |
|---|---|---|
| import_id | UUID PK | |
| institution_code | text null | |
| statement_type | enum `bank_account`, `credit_card` | |
| period_start, period_end | date null | null = could not be read |
| opening_balance, closing_balance | NUMERIC(19,4) null | natural sign of the account; null = not read |
| previous_balance, total_amount_due | NUMERIC(19,4) null | cards |
| currency | char(3) | equals the matched account's currency |
| account_last4 | char(4) null | masked identifier shown to the owner |
| account_number_index | bytea null | keyed blind index from the F02 function; **the number itself is never stored** (FR-036) |
| holder_name | text null | shown for the owner to check; never logged |
| balances_declared_by_owner | bool | true for sheets with no balances, entered by the owner (US6 scenario 2) |
| ocr_used | bool | true forces review (R3) |
| min_confidence | numeric(5,2) null | lowest OCR confidence of any numeric value |
| content_signature | char(64) | SHA-256 of the canonical lines (R11) |
| trimmed_start, trimmed_end | date null | the part of the period not already covered (R11) |
| trimmed_opening | NUMERIC(19,4) null | the opening balance of the trimmed period |
| gate_status | enum `not_run`, `pass`, `fail` | |
| gate_check | enum `chain`, `totals`, `card_totals` null | |
| gate_break_ordinal | int null | the first line where the chain breaks |
| gate_expected, gate_found | NUMERIC(19,4) null | expected and found balance (or total) at the break |
| gate_note | text null | for example "no lines between 12 Oct and 19 Oct: possible missing page" |
| opening_gap | NUMERIC(19,4) null | opening minus the account's previous statement closing (FR-012) |
| extraction_version | int | increases with each re-read |

### ExtractedLine

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| import_id | UUID | |
| ordinal | int | position within the statement, from 1; unique per import and extraction version |
| line_date | date null | null = could not be read unambiguously (forces review) |
| narration | text | the original, unchanged (FR-024) |
| description | text | what the entry will be called; defaults to the narration; the owner may correct it |
| amount | NUMERIC(19,4) | positive; direction carries the sign |
| direction | enum `debit`, `credit` | |
| running_balance | NUMERIC(19,4) null | where the statement shows it |
| reference | text null | cheque, UTR, UPI reference or other reference where shown |
| page | int null | location in the document (PDF) |
| bbox | JSON null | `[x0, y0, x1, y1]` as fractions of the page, for the overlay |
| sheet_row | int null | location in a sheet |
| upi_status | enum `not_upi`, `parsed`, `unparsed` | |
| upi | JSON null | `{payee, vpa, rrn, direction, bank}` where parsed; keys only for fields in the narration (FR-025) |
| line_signature | char(64) | hash of date, amount, direction, normalised narration, running balance and occurrence index |
| dup_status | enum `new`, `already_imported`, `proposed_match`, `matched_manual`, `matched_alert`, `ambiguous`, `outside_period` | |
| entry_id | UUID null → JournalEntry | the entry posted for this line, or the existing entry it was matched to |
| alert_state | enum `open`, `confirmed`, `discrepancy`, `dismissed` null | for alert imports only |
| confirmed_by_line_id | UUID null → ExtractedLine | the statement line that confirmed an alert entry |
| corrected | bool | true when an owner correction exists |

**Constraints**: `UNIQUE (import_id, extraction_version, ordinal)`; `UNIQUE (entry_id) WHERE entry_id IS
NOT NULL AND dup_status NOT IN ('matched_manual', 'matched_alert')` (one posted entry per line); at most
one line claims a given matched entry (`UNIQUE (entry_id) WHERE dup_status IN ('matched_manual',
'matched_alert')`).

### ExtractionCorrection (append-only)

| Field | Type | Rules |
|---|---|---|
| import_id | UUID | |
| line_id | UUID null | null = a statement-level value |
| field | text | for example `amount`, `line_date`, `direction`, `opening_balance`, `description` |
| before, after | text | exact values as text |
| reason | text | required (FR-013) |

**Audit**: every correction (who, what, why).

### LineMatch (duplicate decision)

| Field | Type | Rules |
|---|---|---|
| import_id, line_id, entry_id | UUID | |
| kind | enum `manual`, `alert` | what the existing entry is |
| score | int | the matching score (R11) |
| reasons | text[] | for example `same_date`, `date_within_3_days`, `same_reference` |
| state | enum `proposed`, `confirmed`, `rejected`, `auto_confirmed` | |
| decided_by, decided_at | text null, timestamptz null | |

**Constraints**: `UNIQUE (line_id, entry_id)`; a confirmed match claims the entry (see ExtractedLine
constraints). **Audit**: propose, confirm, reject, auto-confirm.

### ReviewItem

| Field | Type | Rules |
|---|---|---|
| import_id | UUID | |
| reason | enum `password_needed`, `account_needed`, `account_ambiguous`, `format_unrecognised`, `reader_needs_fix`, `gate_failed`, `duplicates_to_decide`, `locked_period`, `scanned_uncertain`, `overlap_mismatch`, `opening_gap`, `opening_balance_needed`, `lines_outside_period`, `alert_account_unknown`, `ai_read_review` | |
| detail | JSON | what the owner needs to see, for example the break line, the candidate accounts or the lock month |
| state | enum `open`, `resolved` | |
| resolved_by, resolved_at | text null, timestamptz null | |

An import is `needs_review` while any of its items is `open`. **Audit**: open, resolve.

### AlertDiscrepancy

A view of ExtractedLine rows with `alert_state = 'discrepancy'` joined to the statement that raised it; no
table. The owner's resolutions are `dismiss` (reverse the entry), `move` (reverse and re-post on another
account) or `keep`.

### Reader (household readers and column mappings)

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| tenant_id | UUID | |
| key | text | unique per tenant |
| name | text | |
| kind | enum `household`, `mapping` | |
| institution_code | text null | |
| statement_type | enum `bank_account`, `credit_card`, `alert` | |
| account_id | UUID null | for mappings: the account the layout belongs to |
| layout_signature | char(64) null | for mappings: hash of the normalised header row |
| status | enum `active`, `needs_fix`, `retired` | |
| current_version | int | |

**Audit**: create, new version, needs-fix flag, retire.

### ReaderVersion (append-only)

| Field | Type | Rules |
|---|---|---|
| reader_id | UUID | |
| version | int | from 1; unique per reader |
| definition | JSON | validated against `contracts/reader-spec.schema.json` (size at most 200 KB, at most 500 patterns) |
| definition_sha256 | char(64) | of the canonical definition |
| schema_version | int | `1` |
| submitted_by | text | the user, or `assistant:{grant_id}` |
| samples_passed | int | the number of samples that passed when it was saved (all of them, FR-009d) |
| note | text | |

### ReaderSample

| Field | Type | Rules |
|---|---|---|
| reader_id, import_id | UUID | the sample statement stays in the vault and is linked to the reader |
| added_in_version | int | |
| role | enum `original`, `failing`, `new_month` | |
| expected_summary | JSON | opening, closing, line count, content signature of the saved read, so later versions are held to it |

### AccountImportSetting

| Field | Type | Rules |
|---|---|---|
| tenant_id, account_id | UUID | unique together |
| auto_post | bool | default true; false means manual one-click posting (FR-023) |
| default_issuer_hint | text null | used for saved-password lookup |

### MailboxConnection

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| tenant_id | UUID | |
| owner_person_id | UUID | whose mailbox it is (each member can connect their own) |
| provider | enum `gmail`, `outlook`, `imap` | |
| address | text | the mailbox address |
| status | enum `active`, `needs_reconnect`, `disconnected`, `error` | |
| credential_kind | enum `oauth_refresh`, `app_password` | never a main password (FR-030) |
| wrapped_credential | bytea | wrapped with the vault key service; never serialised |
| imap_host, imap_port | text null, int null | for `imap`; TLS required |
| start_date | date | the earliest mail that may be read |
| folders | text[] | folders or labels in scope |
| store_other_attachments | bool | default false |
| last_collected_at | timestamptz null | |
| last_error | text null | plain reason, no content |
| cursor | JSON | provider checkpoint |
| disconnected_at | timestamptz null | |

**Audit**: connect, scope change, disconnect, needs-reconnect, collection error.

### MailboxSender

| Field | Type | Rules |
|---|---|---|
| mailbox_id | UUID | |
| sender_address | text | an exact address (no wildcards); lower-cased |
| institution_code | text null | maps the sender to an institution for the issuer hint and detection |
| accepts | enum `statements`, `alerts`, `both` | |

Only mail from a listed sender is ever queried (R10). Unique (`mailbox_id`, `sender_address`).

### MailMessage (collection ledger)

| Field | Type | Rules |
|---|---|---|
| mailbox_id | UUID | |
| provider_message_id | text | unique per mailbox |
| sender | text | |
| received_at | timestamptz | |
| decision | enum `imported`, `alert`, `ignored`, `rejected_auth` | `rejected_auth` = failed sender authentication (R14) |
| import_id | UUID null | |

No subject or body is stored here; the original is in the vault.

### AssistantGrant

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| tenant_id | UUID | |
| client_name | text | the assistant as shown to the owner |
| scopes | text[] | `readers:read`, `statements:read_for_review`, `readers:validate`, `readers:submit`, `imports:rerun` |
| redaction | enum `standard`, `strict` | `standard` masks identifiers; `strict` also masks names |
| granted_by, granted_at | | |
| expires_at | timestamptz | |
| revoked_at | timestamptz null | takes effect at once |
| last_used_at | timestamptz null | |

OAuth client and token rows belong to `django-oauth-toolkit`; the grant links to them by id and stores no
secret. **Audit**: grant, revoke, and every tool call (channel `assistant`).

### AiReadingSetting and AiReadingUsage

| Field | Type | Rules |
|---|---|---|
| (setting) tenant_id | UUID | unique |
| enabled | bool | default false |
| provider | enum `anthropic`, `openai_compatible` | |
| base_url | text null | for `openai_compatible` |
| model | text | configurable |
| wrapped_api_key | bytea null | never serialised or displayed |
| (usage) import_id, provider, model | | |
| input_tokens, output_tokens | int | |
| redactions_applied | int | |

---

## State transitions

### Import

```text
received ──▶ reading ──▶ ready ──auto-post or one click──▶ posting ──▶ posted ──undo──▶ undone
                │  ▲         │                                  │
                ▼  │         └─ review reason opens ──▶ needs_review
          needs_review ◀────────────────────────────────────────┘ (posting rolled back; nothing posted)
                │
                ├── owner resolves, corrects or supplies a document ──▶ reading
                ├── all lines already imported ─────────────────────▶ duplicate
reading ──unrecoverable error──▶ failed ──re-run──▶ received
undone ──re-import (attempt + 1)──▶ received
```

- `posting` is entered and left inside one database transaction; a crash leaves `ready` or
  `needs_review`, never a half-posted import.
- `posted → undone` reverses every entry by F01 reversal in one transaction.

### Reader

```text
active ──a statement fails the gate with it──▶ needs_fix ──a fix passes all samples──▶ active
active|needs_fix ──owner retires──▶ retired
```

### Mailbox

```text
active ──grant expired or revoked, repeated errors──▶ needs_reconnect ──owner reconnects──▶ active
active|needs_reconnect|error ──owner disconnects──▶ disconnected
```

### Alert line

```text
open ──a statement line matches──▶ confirmed
open ──a posted statement covers its date with no matching line──▶ discrepancy ──owner resolves──▶ dismissed | confirmed (kept)
```

---

## Cross-module effects

| Module | Change | Why |
|---|---|---|
| `ledger` | new application port `ingestion_port`: post statement lines (one transaction, `source_type = document`, status `Verified` or `Inferred`), confirm an existing entry as `Verified` with evidence, reverse an import's entries, find unclaimed candidate entries (same account, amount, direction, date window), check locked periods, add the Uncategorised counter-account | R13, R11 |
| `accounts` | create a statement with `source = import` for a trimmed period; account lookup by blind index, by institution plus last four, and create-from-statement prefill; bulk cleared marks | R8, R11, R13 |
| `documents` | `store(source=…)` already exists (F09); add `layout(document)` (words with boxes and confidence), `passwords.try_unlock(document, issuer_hint, doc_type)`, and page-overlay support in the viewer | R3, R10 |
| `identity` | none; the mailbox owner is a Person | |
| `common` | `ImportPosted`, `ImportNeedsReview`, `ImportFailed`, `MailboxNeedsReconnect`, `AlertDiscrepancyRaised` events for F10 | R15 |

## Relationships

```text
Document 1─0..1 Import 1─0..1 ExtractedStatement        Import 1─* ExtractedLine *─0..1 JournalEntry
Import 1─* ReviewItem        Import 1─* ExtractionCorrection        ExtractedLine 1─* LineMatch *─1 JournalEntry
Import *─0..1 FinancialAccount (F02)        Import 0..1─0..1 Statement (F02)        Import *─0..1 Reader (by key and version)
Reader 1─* ReaderVersion        Reader 1─* ReaderSample *─1 Import
MailboxConnection 1─* MailboxSender        MailboxConnection 1─* MailMessage ─▶ Import
AssistantGrant ─▶ OAuth application and tokens (django-oauth-toolkit)
Tenant 1─* AccountImportSetting (per F02 account)        Tenant 1─0..1 AiReadingSetting 1─* AiReadingUsage
```
