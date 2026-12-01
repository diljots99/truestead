# Data Model: Accounts & Reconciliation (F02)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

The conventions are the same as F01 ([../001-ledger-core/data-model.md](../001-ledger-core/data-model.md)):

- UUID v7 ids.
- `tenant_id UUID NOT NULL` with an RLS policy on every tenant-owned table.
- Money is `NUMERIC(19,4)` plus `currency CHAR(3)`.
- `created_at` and `created_by` on every table.
- Tables marked **append-only** reject `UPDATE` and `DELETE` by trigger.
- Every change listed under "Audit" writes an audit record in the same transaction.

References into other modules (ledger accounts, journal lines, entries, documents, people) are UUID
columns. Each has a database foreign key added with raw SQL in the migration, so integrity holds
without the module importing the other module's models (Principle VII).

**No table in this feature stores a live balance.** Balances, owner shares, INR values, coverage
and projections are always computed on read. Two kinds of stored amount are not balances:

- **Facts copied from a document**: a statement's opening and closing balances.
- **Point-in-time evidence**: `CashCount.ledger_balance`, `CashCount.difference` and
  `StatementEvent.difference` record what the ledger showed at the moment of a count or event, for
  the audit trail.

No balance, total or report query reads either kind as a current balance (Principle I).

---

## Shared reference data (not tenant-owned; read-only to the application role)

### Institution

| Field | Type | Rules |
|---|---|---|
| code | text PK | stable short code, for example `HDFC`, `SBI`, `ICICI` |
| name, short_name | text | |
| kind | enum `bank`, `small_finance_bank`, `payments_bank`, `card_issuer`, `nbfc`, `post_office`, `wallet_provider` | |
| ifsc_prefix | char(4) null | |
| active | bool | |
| dataset_version | text | for example `institutions_v1` (R14) |

### ExchangeRate

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| currency | char(3) | not `INR` |
| rate_date | date | the publication date |
| inr_per_unit | NUMERIC(20,10) | `> 0`; a cross rate via EUR for ECB data (R5) |
| source | enum `ecb` | |
| source_payload_ref | text | dataset file and date |
| fetched_at | timestamp | |
| superseded_by_id | UUID null | corrections add a row; rows are never edited |
| quarantined | bool | true when the day-on-day move is more than 10%, until reviewed |

Unique on (`currency`, `rate_date`, `source`) where `superseded_by_id IS NULL`.

---

## Identity module additions (`pfm.identity`)

### Person (extended from F01)

| Field | Type | Rules |
|---|---|---|
| relationship | enum `self`, `spouse`, `parent`, `child`, `sibling`, `other_family`, `friend`, `other` null | display only |
| in_household | bool | false for people outside the household, whose shares are excluded from the owner's figures (edge case) |

The `/people` endpoints let the owner create and rename people and set them inactive. A person
referenced by a holding share cannot be deleted (FR-010).

**Audit**: create, rename, deactivate.

---

## Ledger module additions (`pfm.ledger`, research R2)

### EntryReference (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id | UUID | |
| kind | enum `upi_rrn`, `utr`, `imps_ref`, `cheque_no`, `other` | |
| value | text | normalised: upper case, no separators; indexed (`tenant_id`, `value`) |
| source | enum `owner`, `extracted`, `import` | |

### EntryLink (extended)

| Field | Type | Rules |
|---|---|---|
| unlinks_link_id | UUID null → EntryLink | set on an unlink row. A link is current when no row unlinks it |

### New system accounts

`SYS-TDS` "Tax deducted at source" (asset) and `SYS-FX-RESULT` "Exchange gains and revaluation"
(equity).

### New starter-tree categories (`category_template_v2`)

- Income: Interest > Deposit interest; Unrecorded income.
- Expense: Bank charges > Transfer fees; Bank charges > Premature closure penalty; Bank charges >
  Currency exchange charges; Unrecorded spending.

Existing tenants receive the new nodes through a data migration that only adds nodes.

---

## Accounts module (`pfm.accounts`)

### CustomInstitution

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| name | text | unique per tenant (case-insensitive) |

### FinancialAccount

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| type | enum `savings`, `current`, `salary`, `cash_wallet`, `prepaid_wallet`, `credit_card`, `fixed_deposit`, `recurring_deposit` | immutable (FR-001) |
| institution_code | text null → Institution | exactly one of `institution_code` or `custom_institution_id` is set, except for `cash_wallet`, which may have neither (check constraint) |
| custom_institution_id | UUID null → CustomInstitution | |
| nickname | text | required; unique per tenant among non-closed accounts |
| currency | char(3) | immutable; equals the backing ledger account's currency (FR-005a) |
| ledger_account_id | UUID → LedgerAccount | unique; created with the account; asset for all types except `credit_card` (liability) |
| last4 | char(4) null | digits; the only form of the number ever serialised |
| number_ciphertext | bytea null | AES-256-GCM: nonce, ciphertext and tag (R4) |
| number_index | char(64) null | HMAC-SHA256 hex; indexed (`tenant_id`, `number_index`) |
| key_version | int null | the per-tenant data key version used |
| open_date | date | |
| close_date | date null | set when closed or replaced |
| opening_balance_known | bool | false until an opening entry or a reconciled first statement exists (FR-003, R12) |
| state | enum `open`, `active`, `dormant`, `closed`, `replaced` | the current state; the history is in AccountLifecycleEvent |
| successor_id | UUID null → FinancialAccount | set only when `replaced` |
| statements_expected | bool | default by type (R7) |
| notes | text null | |

Rules:

- When a full number is entered, `number_ciphertext`, `number_index`, `key_version` and `last4`
  are written together, and `last4` must equal the last 4 digits of the decrypted number (checked
  in the domain). When only the last 4 digits are entered, `last4` is set alone and the other three
  stay null (research R13). A check constraint enforces that `number_ciphertext`, `number_index`
  and `key_version` are all null or all set, and that `last4` is set whenever they are.
- The type is fixed at creation. A card upgrade or a bank migration creates a successor account.

**Audit**: create, update (nickname, notes, statements_expected), number set or changed (masked),
number revealed, state change.

### CreditCardDetails

| Field | Type | Rules |
|---|---|---|
| tenant_id, account_id | UUID | one per `credit_card` account |
| credit_limit | NUMERIC(19,4) | `≥ 0`; in the account currency (FR-005) |
| network | enum `visa`, `mastercard`, `rupay`, `amex`, `diners`, `other` null | |

Billing cycle, statements, EMIs and rewards are added by F19.

**Audit**: create, change limit.

### HoldingVersion (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, account_id | UUID | |
| effective_from | date | unique with `account_id`; the first version equals `open_date` |
| reason | text null | for example "joint holder added" |

### HoldingShare (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, version_id, person_id | UUID | unique (`version_id`, `person_id`) |
| legal_pct | NUMERIC(9,6) | `0 ≤ x ≤ 100` |
| responsibility_pct | NUMERIC(9,6) | `0 ≤ x ≤ 100`; defaults to `legal_pct` |

Validation, in the domain and by a deferred constraint trigger: per version, Σ`legal_pct` = 100 and
Σ`responsibility_pct` = 100. At least one person has `legal_pct > 0`. The error names the missing or
excess share (US1 scenario 4).

Derived on read (R3):

- `shares_on(D)` is the latest version with `effective_from ≤ D`.
- `my_amount(basis, D)` is the allocated share of the balance.
- `held_by_others(D)` is true when the viewer's person has no legal share.

**Audit**: each new version, with before and after share sets.

### DepositTerms

| Field | Type | Rules |
|---|---|---|
| tenant_id, account_id | UUID | one per FD or RD account |
| kind | enum `fd`, `rd` | matches the account type |
| principal | NUMERIC(19,4) null | FD: required, `> 0` |
| instalment | NUMERIC(19,4) null | RD: required, `> 0` |
| instalment_frequency | enum `monthly` null | RD |
| rate_pct | NUMERIC(7,4) | percent a year, `> 0` |
| compounding | enum `quarterly`, `monthly`, `half_yearly`, `yearly`, `simple` | default `quarterly` |
| payout | enum `cumulative`, `monthly`, `quarterly`, `half_yearly`, `yearly`, `on_maturity` | RD is always `cumulative` |
| start_date | date | |
| tenure_months, tenure_days | int, int | `maturity_date` is derived if absent |
| maturity_date | date | `> start_date` |
| linked_account_id | UUID → FinancialAccount | the funding and payout account; same currency |
| auto_renew | enum `none`, `principal`, `principal_and_interest` | |
| predecessor_id | UUID null → FinancialAccount | set on a renewal (FR-031) |
| recurring_item_id | UUID null → RecurringItem | RD instalments (FR-028) |

The projection is computed on read, not stored (R9).

**Audit**: create, change, renewal.

### Statement

| Field | Type | Rules |
|---|---|---|
| tenant_id, account_id | UUID | |
| period_start, period_end | date | `period_start ≤ period_end ≤ today` |
| opening_balance, closing_balance | NUMERIC(19,4) | natural sign of the account (R6) |
| currency | char(3) | equals the account currency |
| document_id | UUID null → Document | the optional source (FR-011) |
| state | enum `received`, `reconciled`, `broken`, `superseded` | the current state; the history is in StatementEvent |
| supersedes_id | UUID null → Statement | |
| chain_gap_amount | NUMERIC(19,4) null | opening minus the previous closing, when not zero (FR-014) |
| date_gap_days | int null | days missing between this statement and the previous one |
| source | enum `manual`, `import` | `import` is used by F03 |

Constraint: a trigger (per-account advisory lock, then an overlap check on `daterange(period_start,
period_end, '[]')`) refuses any period that overlaps a statement of the same account whose state is
not `superseded`. See research R6 for why this replaces a `btree_gist` exclusion constraint.

State transitions:

```text
received ──reconcile [closing = ledger balance on period_end AND every line in period marked]──▶ reconciled
reconciled ──EntriesPosted with entry_date ≤ period_end (or the nightly drift check)──▶ broken (cause entry recorded)
reconciled ──unreconcile (owner, reason)──▶ received
broken ──reconcile (same preconditions)──▶ reconciled
received|reconciled|broken ──superseded by a new statement──▶ superseded
```

**Audit**: create, attach document, reconcile, unreconcile, break, supersede (FR-018).

### StatementEvent (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, statement_id | UUID | |
| action | enum `created`, `reconciled`, `unreconciled`, `broken`, `superseded` | |
| cause_entry_id | UUID null → JournalEntry | for `broken` |
| difference | NUMERIC(19,4) null | the ledger balance minus closing at the time of the event |
| reason | text null | required for `unreconciled` |

### ClearedMark

| Field | Type | Rules |
|---|---|---|
| tenant_id, statement_id, journal_line_id | UUID | unique (`statement_id`, `journal_line_id`) |
| kind | enum `cleared`, `explained` | |
| reason | text null | required when `explained` |

Rules:

- The line must be on the statement account's ledger account, posted, and dated in
  `[period_start, period_end]`. Otherwise it is refused with `line_outside_period` (edge case).
- A partial unique index on `journal_line_id` among statements that are not superseded means a line
  is cleared on at most one live statement.
- Marks can be removed only while the statement is not `reconciled`. Removal deletes the row, which
  is a workflow mark and not a financial fact. The removal is audited.

**Audit**: mark, unmark, bulk mark (one record per line) (FR-018).

### CashCount

| Field | Type | Rules |
|---|---|---|
| tenant_id, account_id | UUID | `cash_wallet` accounts only |
| counted_on | date | not in the future |
| counted_amount | NUMERIC(19,4) | `≥ 0` |
| ledger_balance | NUMERIC(19,4) | the balance computed when the count was recorded, a snapshot for the record |
| difference | NUMERIC(19,4) | counted minus ledger |
| adjustment_entry_id | UUID null → JournalEntry | set when the adjustment is posted |
| state | enum `proposed`, `settled`, `outdated` | `outdated` when a later posting is dated on or before `counted_on` |

**Audit**: record, settle (with the adjustment) (FR-018).

### TransferProposal

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| outflow_line_id, inflow_line_id | UUID → JournalLine | unique pair |
| outflow_account_id, inflow_account_id | UUID → FinancialAccount | different |
| kind | enum `transfer`, `currency_exchange` | |
| fee_difference | NUMERIC(19,4) null | same currency only |
| implied_rate | NUMERIC(20,10) null | currency exchange only |
| reasons | JSON | a list of reason codes with values (R8) |
| state | enum `open`, `confirmed`, `dismissed`, `stale` | `stale` when either line is linked through another pair |

```text
open ──confirm──▶ confirmed (creates a TransferMatch)
open ──dismiss──▶ dismissed (never proposed again)
open ──other pair confirmed on either line──▶ stale
```

**Audit**: confirm, dismiss.

### TransferMatch

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| outflow_entry_id, inflow_entry_id | UUID → JournalEntry | |
| entry_link_id | UUID → EntryLink | the ledger link this match created |
| method | enum `auto`, `proposal`, `manual` | auto-links are listed for review (FR-022) |
| kind | enum `transfer`, `currency_exchange` | |
| proposal_id | UUID null | |
| fee_entry_id | UUID null → JournalEntry | |
| reclassification_entry_ids | UUID[] | the F01 reclassifications made while linking (FR-024) |
| realised_fx_entry_id | UUID null | |
| reviewed_at | timestamp null | an auto-link the owner has looked at and kept |
| state | enum `linked`, `unlinked` | |

### TransferMatchEvent (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, match_id | UUID | |
| action | enum `linked`, `reviewed`, `unlinked` | |
| unlink_entry_link_id | UUID null | |
| fee_reversal_entry_id | UUID null | |

**Audit**: auto-link, confirm, manual link, review, unlink (FR-023).

### Outside-transfer classification (no table)

Classifying a one-sided transfer to or from an untracked account (FR-026, research R8) stores
nothing in this module. It is recorded entirely by the F01 reclassification entry, linked to the
original through `EntryLink` (`reclassifies`), and that entry's link holds the choice.

**Audit**: classify (choice, category or person, and the reclassification entry id).

### AccountLifecycleEvent (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, account_id | UUID | |
| from_state, to_state | enum | per the transitions below |
| effective_date | date | |
| reason | text null | required for reopen (FR-034) and dormant |
| successor_id | UUID null | for `replaced` |
| final_entry_id | UUID null | the final transfer or write-off posted in the same call |

```text
open ──first movement──▶ active
active ⇄ dormant
open|active|dormant ──close [balance = 0 on date, no later entries]──▶ closed
open|active|dormant ──replace(successor) [balance moved first]──▶ replaced
closed ──reopen(reason)──▶ active
```

### HouseholdRate

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| currency, rate_date | char(3), date | unique per tenant |
| inr_per_unit | NUMERIC(20,10) | `> 0` |
| note | text null | |

Used only when no ECB rate exists for the currency (R5). Labelled `source: owner`.

**Audit**: create.

### AccountSettings

One row per tenant: `transfer_window_days` (int, 0–10, default 3), `fee_tolerance_amount` (NUMERIC,
default 500.00 INR), `fee_tolerance_pct` (NUMERIC(5,2), default 1.00), `fx_tolerance_pct`
(NUMERIC(5,2), default 3.00) (R18).

**Audit**: change.

---

## Relationships

```text
Institution 1─* FinancialAccount *─0..1 CustomInstitution
FinancialAccount 1─1 LedgerAccount (F01)
FinancialAccount 1─* HoldingVersion 1─* HoldingShare *─1 Person (identity)
FinancialAccount 1─0..1 CreditCardDetails | DepositTerms (DepositTerms ─▶ linked FinancialAccount, predecessor, RecurringItem)
FinancialAccount 1─* Statement 1─* ClearedMark *─1 JournalLine (F01)
Statement 1─* StatementEvent; Statement 0..1─1 Document (F01); Statement ─▶ supersedes Statement
FinancialAccount 1─* CashCount 0..1─1 JournalEntry
TransferProposal *─2 JournalLine;  TransferMatch ─▶ 2 JournalEntry, 1 EntryLink, fee / reclass / fx entries
FinancialAccount 1─* AccountLifecycleEvent; FinancialAccount ─▶ successor FinancialAccount
every change ─▶ AuditRecord (F01)
```

## Posting templates used (one per accounting event)

| Event | Template | Lines (side → account) |
|---|---|---|
| Opening balance (FR-003) | F01 `opening_balance` | asset: D account / C opening-balance equity; card: D opening-balance equity / C card |
| Own-account transfer, card bill payment, ATM withdrawal, deposit funding, maturity (FR-025) | F01 `transfer` | D receiving / C sending (or Transfer in transit while one-sided) |
| Correcting a categorised side when linking (FR-024) | F01 `reclassification` | C income or expense account / D Transfer in transit (or the reverse), `Derived` |
| Transfer fee difference, exchange charges, premature-closure penalty | `fee` (new) | D expense (category) / C Transfer in transit or the deposit account |
| Interest credit with TDS (FR-030) | `interest_credit` (new) | D receiving account (net) + D `SYS-TDS` (TDS) / C interest income (category) |
| Cash count difference (FR-017) | `cash_adjustment` (new) | shortfall: D expense (category) / C cash; surplus: D cash / C income (category) |
| Write-off before closing (FR-033) | F01 `adjustment` | owner-supplied balanced lines with a reason |
| Currency exchange (FR-005c) | F01 `exchange` | per-currency pairs through `SYS-FX`, with the rate on both legs |
| Realised exchange gain or loss (FR-005b) | `realised_fx` (new) | gain: D `SYS-FX` (INR) / C `SYS-FX-RESULT`; loss: the reverse; `Derived` |

## Derived read models (computed, never stored)

| Read model | Inputs | Notes |
|---|---|---|
| Account balance on date D | ledger lines ≤ D | Unknown if `opening_balance_known` is false (R12) |
| My share (responsibility or legal) | balance, `shares_on(D)`, viewer person | largest-remainder allocation |
| INR value | balance, rate for D (ECB, then household rate) | Unknown if there is no rate; shows the rate date and source |
| Revaluation for a period | INR values at both ends, movements at their dates' rates | outside income and spending |
| Coverage per account-month | statements (non-superseded), open and close dates, today | R7 states |
| Deposit projection | DepositTerms, credited interest | labelled "Projection", with rate, compounding and method |
| Reconciliation summary | statement, ledger balance on `period_end`, marks | difference, unmarked lines, boundary lines |
