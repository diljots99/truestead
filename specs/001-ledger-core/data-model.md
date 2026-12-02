# Data Model: Ledger Core (F01)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions for every table below:

- `id` is a UUID (v7, time-ordered). Every tenant-owned table has `tenant_id UUID NOT NULL`, is
  covered by a row-level security policy and is read only through tenant-scoped repositories (R7).
- Money: `amount NUMERIC(19,4)` with `currency CHAR(3)`; INR values are held at 2 decimals. No
  floating-point columns anywhere.
- `created_at`/`created_by` on every table; tables marked **append-only** (EntryLink, EntryStatus,
  CategoryTag, EntryNote, PeriodEvent, AuditRecord) reject `UPDATE` and `DELETE` by trigger, added in
  the migration that creates the table.
- Every change listed under "Audit" writes an `audit_record` in the same transaction.

---

## Identity module (`pfm.identity`)

### Tenant (household)

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| name | text | |
| time_zone | text | default `Asia/Kolkata` (R15) |
| reporting_currency | char(3) | `INR` |
| period_locking_enabled | bool | default `false` (FR-031) |

### User

Django user (allauth) with MFA devices (TOTP, WebAuthn). Not tenant-owned; linked through Membership.

### Membership

| Field | Type | Rules |
|---|---|---|
| tenant_id, user_id | UUID | unique together |
| role | enum `owner`, `member` | exactly one `owner` per tenant |
| person_id | UUID → Person | the member's own Person record |
| active | bool | |

### Person

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| display_name | text | |
| kind | enum `household_member`, `other` | `other` covers friends and counterparties |
| active | bool | |

---

## Ledger module (`pfm.ledger`)

### LedgerAccount

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| code | text | unique per tenant |
| name | text | |
| type | enum `asset`, `liability`, `equity`, `income`, `expense` | immutable once it has lines |
| parent_id | UUID → LedgerAccount | same type as parent |
| currency | char(3) | lines must use this currency |
| state | enum `active`, `closed` | delete refused if any line exists (FR-038) |
| is_system | bool | system accounts: Opening balance equity, Currency exchange, Uncategorised income/expense, Receivables from persons, Payables to persons, Tax deducted at source (`SYS-TDS`) and Exchange gains and revaluation (`SYS-FX-RESULT`), the last two added by F02 |
| external_ref | UUID null | link to an F02 financial account |

**Audit**: create, rename, close, reopen.

### LedgerAccountParty (visibility link, R7)

| Field | Type | Rules |
|---|---|---|
| tenant_id, ledger_account_id, person_id | UUID | unique together |
| relation | enum `holder`, `responsible` | maintained by F02; written directly only in F01 tests |

### JournalEntry

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| entry_date | date | not after household "today" when posting (FR-037); not in a locked period (trigger) |
| description | text | |
| kind | enum `income`, `expense`, `transfer`, `split`, `opening_balance`, `journal`, `adjustment`, `reversal`, `reclassification`, `exchange` | drives the posting template used |
| state | enum `draft`, `posted` | only transition `draft → posted` (R4) |
| posted_at, posted_by | timestamp, UUID | set at posting |
| source_type | enum `owner_entry`, `document`, `feature` | FR-012 |
| source_ref | JSON | user and time; or document id with page/row/reference; or feature name and record id |
| reverses_entry_id | UUID null → JournalEntry | unique partial index: an entry is reversed at most once (R9) |
| correction_group_id | UUID null | links original, reversal and replacement (FR-007) |
| reference_period_note | text null | for corrections posted in an open period referring to a locked one |

Repeat submissions are caught by the `IdempotencyKey` table (R9); the entry itself stores no key.

**Validation (domain + database)**: at least two lines; per currency Σdebit = Σcredit; total > 0;
INR amounts at most 2 decimals; all lines' currencies equal their accounts' currencies.

**State transitions**:

```text
draft ──post──▶ posted        (balance, date, period and visibility checks)
draft ──discard──▶ (deleted)  (drafts only; audited)
posted ──correct──▶ posted + reversal(posted) [+ replacement(posted)]  (new rows only)
```

**Audit**: create draft, edit draft, discard draft, post, reverse, correct, reclassify.

### JournalLine

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id | UUID | |
| line_no | int | unique per entry |
| ledger_account_id | UUID | account must be `active` at posting |
| side | enum `D`, `C` | (R3) |
| amount | NUMERIC(19,4) | `> 0` |
| currency | char(3) | equals the account currency |
| original_amount, original_currency | NUMERIC(19,4), char(3), null | reference only (foreign-currency spend, FR-039) |
| exchange_rate | NUMERIC(20,10) null | on exchange legs |
| counterparty_person_id | UUID null → Person | for receivables/payables (split "owed to me by") |
| memo | text null | |

Immutable once the entry is posted (trigger).

### EntryLink (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, from_entry_id, to_entry_id | UUID | |
| link_type | enum `transfer_counterpart`, `reclassifies`, `replaces` | |
| unlinks_link_id | UUID null → EntryLink | added by F02: set on an unlink row. A link is current when no row unlinks it. Counterpart links may be undone and made again; the other types stay unique per pair |

A one-sided transfer is an entry of kind `transfer` posted against the system Transfer in transit
account until a `transfer_counterpart` link (and the counterpart entry) exists (FR-020).
Transfer in transit is typed as a liability for reporting, but its balance may be a debit (money sent,
not yet arrived) or a credit (money received, sender not yet recorded); a non-zero balance means
transfers are awaiting a counterpart, and it nets to zero once every pair is linked.

**Audit**: create link.

### EntryReference (append-only, added by F02)

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id | UUID | |
| kind | enum `upi_rrn`, `utr`, `imps_ref`, `cheque_no`, `other` | |
| value | text | normalised: upper case, no separators; indexed (`tenant_id`, `value`) |
| source | enum `owner`, `extracted`, `import` | |

The ledger also publishes the `EntriesPosted` event (entry id, kind, date and the ledger account
and date of each line) inside every posting transaction. Other modules subscribe in their own
composition root; the ledger imports none of them. The starter category tree is now version 2
(`category_template_v2.json`), which adds deposit interest, transfer fees, premature closure
penalty, currency exchange charges and the two "Unrecorded" categories; existing households get
the new nodes without changes to their own.

### EntryStatus (append-only history, R13)

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id | UUID | |
| status | enum `Verified`, `Derived`, `Inferred`, `Unknown` | current = latest row |
| reason | text | for example "statement line", "receipt attached", "cash count" |
| evidence_ref | JSON null | |

Owner entries get `Inferred` at posting; system-computed entries (reclassification) get `Derived`.
`Unknown` is used only for expected entries (never posted). Balance and report queries never read this
table (FR-013a).

**Audit**: every status row.

### Category

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| name | text | unique among siblings |
| parent_id | UUID null | |
| kind | enum `income`, `expense` | same as parent |
| is_uncategorised | bool | one per kind, cannot be deactivated |
| active | bool | delete refused if any tag references it (FR-038) |
| template_ref | text null | the starter-tree node it was copied from (shared reference data, R7) |

Seeded per tenant from the shared, versioned India starter tree (FR-015).

**Audit**: create, rename, move, deactivate.

### CategoryTag (versioned, append-only, R6)

| Field | Type | Rules |
|---|---|---|
| tenant_id, line_id | UUID | line must be on an `income` or `expense` account |
| version | int | unique with `line_id`; current = max |
| category_id | UUID | kind matches the line's account type |
| source | enum `owner`, `member`, `rule`, `import`, `assistant` | |
| rule_id, confidence | UUID null, NUMERIC(5,4) null | required when `source = rule` (Principle IV) |
| recorded_at, recorded_by | timestamp, UUID | |

Refused when the line's entry date falls in a locked period (FR-008). A line with no tag is reported
under its kind's Uncategorised category.

**Audit**: every version.

### EntryNote (versioned, append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id | UUID | |
| version | int | current = max |
| text | text | |

**Audit**: every version (FR-030).

### EntryAttachment (link)

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id, document_id | UUID | unique together |
| is_evidence | bool | when true and the entry is `Inferred`, prompts a `Verified` status row |

**Audit**: attach, detach (detach removes the link only; the document stays).

### RecurringItem

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| name | text | |
| kind | enum `income`, `expense`, `transfer` | |
| amount | NUMERIC(19,4) null | null = "amount varies" |
| currency | char(3) | |
| from_account_id / to_account_id | UUID | per kind |
| category_id | UUID null | |
| frequency | enum `weekly`, `monthly`, `quarterly`, `yearly`, `every_n_days`, `every_n_months` | |
| interval_n | int null | for `every_n_*` |
| anchor_day | int null | for example due on the 5th |
| start_date, end_date | date, date null | |
| occurrence_limit | int null | |
| state | enum `active`, `ended` | |

**Audit**: create, change, end.

### ExpectedEntry

| Field | Type | Rules |
|---|---|---|
| tenant_id, recurring_item_id | UUID | |
| occurrence_date | date | unique with `recurring_item_id` (R11) |
| expected_amount | NUMERIC(19,4) null | null = Unknown (shown as unknown, never zero) |
| state | enum `upcoming`, `fulfilled`, `skipped` | overdue = `upcoming` and date passed |
| fulfilled_entry_id | UUID null → JournalEntry | set on confirm |
| difference | NUMERIC(19,4) null | actual − expected, when both known |

```text
upcoming ──confirm(actual entry)──▶ fulfilled
upcoming ──skip──▶ skipped
upcoming ──series changed/ended──▶ regenerated / removed (upcoming rows only)
```

Never part of any balance, total or fact report (FR-025).

**Audit**: confirm, skip.

### Period

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| month | char(7) `YYYY-MM` | unique per tenant |
| state | enum `open`, `locked` | lock only when `period_locking_enabled`; only the owner (FR-032) |
| reconciled_prompted_at | timestamp null | |

**PeriodEvent** (append-only): period, action (`lock`, `unlock`), by, reason (required for unlock),
re-authenticated at.

**Audit**: lock, unlock, setting change.

---

## Common, documents and audit modules

### IdempotencyKey (`pfm.common`)

tenant, key (unique per tenant), request fingerprint (SHA-256), response status and body, expires at
(24 h). See R9.

### Document (`pfm.documents`)

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| sha256 | char(64) | unique per tenant (de-duplication, FR-029) |
| media_type | text | PDF, JPEG, PNG, HEIC (content-sniffed) |
| size_bytes | bigint | ≤ 50 MB (`DOCUMENT_MAX_BYTES`, raised by F09 from 25 MB) |
| storage_key | text | object key in S3-compatible storage |
| wrapped_data_key | bytea | envelope encryption (R12) |
| original_filename | text | |

Stored bytes are never modified.

### AuditRecord (`pfm.audit`, append-only, hash-chained)

tenant, sequence (gap-free per tenant), actor type and id, action, object type and id, before and
after (JSON, identifiers masked), channel (`web`, `api`, `system`, `assistant`), request id, recorded
at, prev_hash, hash. See R8.

---

## Relationships

```text
Tenant 1─* Membership *─1 User          Membership *─1 Person
Tenant 1─* LedgerAccount (tree)         LedgerAccount *─* Person (LedgerAccountParty)
JournalEntry 1─* JournalLine *─1 LedgerAccount
JournalEntry 1─* EntryStatus | EntryNote | EntryAttachment *─1 Document
JournalEntry *─* JournalEntry (reverses_entry_id, EntryLink, correction_group_id)
JournalLine 1─* CategoryTag *─1 Category (tree)
RecurringItem 1─* ExpectedEntry 0..1─1 JournalEntry
Tenant 1─* Period 1─* PeriodEvent
every change ─▶ AuditRecord
```

## Posting templates (one per accounting event, Principle VII)

| Template | Lines (side → account) |
|---|---|
| Expense | D expense account (+ category tag) / C asset or liability account paid from |
| Income | D asset account / C income account (+ category tag) |
| Transfer | D receiving account / C sending account (or transfer-in-transit when one-sided) |
| Card bill payment | D card liability / C savings |
| Loan payment | D loan liability (principal) + D interest expense / C savings (FR-019) |
| Split | one C (or D) line for the total; one line per part (expense with tag, or receivable from person) |
| Opening balance | asset: D account / C opening-balance equity; liability: D opening-balance equity / C account |
| Reversal | every original line with its side flipped, same date unless the period is locked |
| Reclassification | C the old account / D the new account, `Derived`, linked to the original |
| Fee (F02) | D expense account (+ category tag) / C Transfer in transit, or the account it was charged to |
| Interest credit (F02) | D receiving account (net) + D Tax deducted at source / C income account (gross, with its category) |
| Currency exchange | per-currency pairs through the currency-exchange account, rate on both legs |
| Adjustment / manual journal | owner-supplied balanced lines with a reason |
