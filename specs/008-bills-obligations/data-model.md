# Data Model: Bills, Obligations, Reminders & Subscriptions (008)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions are those of F01 [data-model.md](../001-ledger-core/data-model.md): UUID v7 ids, `tenant_id UUID
NOT NULL` with row-level security on every table, `NUMERIC(19,4)` money with `currency CHAR(3)`,
`created_at`/`created_by`, and tables marked **append-only** reject `UPDATE` and `DELETE` by trigger.
Nothing here stores a balance or a "paid" flag: paid, partly paid, overdue and paid in advance are
computed (research R4). Unknown amounts are `NULL`, never zero.

Cross-module references (ledger entries, financial accounts, persons, documents, loans, cards) are
stored as plain UUIDs with a `*_type` where needed and resolved only through other modules'
`application` interfaces (Principle VII). They are not database foreign keys across modules.

---

## Obligations module (`pfm.obligations`)

### Obligation

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| kind | enum `bill`, `emi`, `card_bill`, `premium`, `tax`, `fee`, `maintenance`, `subscription`, `other` | drives default reminder timing (FR-012) |
| payee_label | text | display name; not an identifier |
| payee_counterparty | text null | text used for matching against entry counterparties |
| category_id | UUID null | F01 category (cross-module id) |
| source | enum `manual`, `ledger_recurring`, `loan_emi`, `card_bill`, `subscription_proposal`, `document_expiry`, `bill_email` | FR-002 |
| source_ref | UUID null | the owning record (recurring item, loan, card, proposal, document) |
| owner_module | text null | set for `loan_emi`, `card_bill`: matching and status come from that module (FR-007); matcher skips these |
| linked_type / linked_id | text, UUID null | optional: account, loan, card, policy, asset, property, person, document |
| property_label | text null | free-text property name until F22 exists (spec assumption) |
| watched_sender / consumer_ref_index | text null, bytea null | bill routing (R6); consumer number is blind-indexed |
| notify_owner_when_overdue | bool | default `true` (FR-013a) |
| state | enum `active`, `ended`, `archived` | `archived` after duplicate merge |
| ended_on | date null | |

**Audit**: create, update (via terms), end, merge, archive.

### ObligationTerms (append-only, effective-dated)

| Field | Type | Rules |
|---|---|---|
| obligation_id | UUID | |
| effective_from | date | first occurrence date these terms apply to |
| amount | NUMERIC(19,4) null | null = "varies" |
| estimate | NUMERIC(19,4) null | optional guide for "varies"; never shown as a fact |
| currency | char(3) | |
| schedule_kind | enum `one_off`, `weekly`, `monthly`, `quarterly`, `half_yearly`, `yearly`, `every_n_months` | |
| interval_n | smallint null | required for `every_n_months` (1–60) |
| anchor_date | date | first due date; its day-of-month is the anchor (clamped to month end) |
| paying_account_id | UUID null | F02 financial account |
| payment_method | enum `manual`, `nach`, `upi_autopay`, `card_si` | FR-001 |
| responsible_person_id | UUID | household member or other person |
| reminder_offsets | smallint[] null | override of days before due; null = type rule or household default |
| amount_is_fixed | bool | selects exact vs 1%/₹10 tolerance in matching (FR-005) |

**Rules**: terms are never edited; a change appends a version. A one-off has one occurrence. The latest
version with `effective_from ≤ occurrence date` governs that occurrence.

### Occurrence

| Field | Type | Rules |
|---|---|---|
| obligation_id | UUID | |
| due_date | date | unique with `obligation_id` |
| period_start / period_end | date null | billing period when known |
| amount | NUMERIC(19,4) null | expected, estimated or received (see `amount_basis`) |
| amount_basis | enum `expected`, `estimated`, `received` | `expected` and `estimated` are never facts |
| state | enum `expected`, `received`, `waived`, `cancelled`, `skipped` | stored base state |
| waive_reason | text null | required when `waived` or `cancelled` |
| amount_after_due | NUMERIC(19,4) null | from the bill |
| terms_id | UUID | the ObligationTerms version used |

**Computed display status** (read model, research R4), evaluated in the tenant time zone:

1. `waived`, `cancelled`, `skipped` → as stored.
2. covered by active `AdvanceCoverageItem` → `paid_in_advance`.
3. active matches total ≥ amount (amount known) → `paid` (excess becomes a `PaymentCredit`).
4. active matches total > 0 and < amount → `partly_paid` with remainder.
5. no matches and `due_date < today` → `overdue` with `days_overdue`.
6. else `received` if state is `received`, otherwise `expected`.

An occurrence with unknown amount that has an active match is `paid` for the matched total.

### OccurrenceEvent (append-only)

| Field | Type | Rules |
|---|---|---|
| occurrence_id | UUID | |
| event | enum `generated`, `amount_received`, `amount_changed`, `skipped`, `waived`, `cancelled`, `restored`, `match_added`, `match_voided`, `coverage_added`, `coverage_voided` | |
| detail | jsonb | non-sensitive; no consumer numbers |
| at / by | timestamptz / UUID | |

### Bill

One per occurrence at most (FR-004b). Holds every detail a bill carries.

| Field | Type | Rules |
|---|---|---|
| occurrence_id | UUID | unique |
| document_id | UUID null | vault document (stored unaltered); link also registered via F03 target registry |
| reader_id / reader_version | text null | which deterministic reader produced it |
| origin | enum `email_reader`, `manual`, `assistant` | |
| bill_number | text null | |
| consumer_number_enc | bytea null | AES-256-GCM, per-tenant key (F02 pattern); shown masked |
| consumer_number_index | bytea null | keyed blind index |
| period_start / period_end | date null | |
| units_used | NUMERIC(19,4) null | |
| reading_previous / reading_current | NUMERIC(19,4) null | |
| previous_balance | NUMERIC(19,4) null | arrears |
| current_charges | NUMERIC(19,4) null | |
| taxes | NUMERIC(19,4) null | |
| rebates | NUMERIC(19,4) null | stored positive, subtracted |
| late_fees | NUMERIC(19,4) null | |
| amount_due | NUMERIC(19,4) | the occurrence amount |
| due_date | date | |
| amount_after_due | NUMERIC(19,4) null | |
| extras | jsonb | any other labelled field the bill carries, so no detail is lost |
| status | enum `read`, `needs_review`, `confirmed` | `needs_review` waits in the review queue |

**Rule**: when components are present, `previous_balance + current_charges + taxes + late_fees − rebates`
must equal `amount_due`, else the bill is `needs_review` (no guessed amount, Principle II).

### BillComponent

Optional itemised lines: `bill_id`, `label`, `amount`, `kind` (`charge`, `tax`, `rebate`, `fee`), `position`.

### ObligationMatch (links a posted ledger line to an occurrence)

| Field | Type | Rules |
|---|---|---|
| occurrence_id | UUID | |
| entry_id / line_id | UUID | F01 journal entry and the payment line (cross-module ids) |
| amount | NUMERIC(19,4) | portion of the line applied; > 0 |
| currency | char(3) | |
| how | enum `auto`, `confirmed_proposal`, `manual`, `cash_link` | |
| reasons | jsonb | explanation (payee, amount, date) shown to the owner |
| state | enum `active`, `voided` | `voided` set only through `MatchEvent` |

**Constraints**: a trigger rejects a match that makes Σ active amounts on one `line_id` exceed the line
amount (unique allocation, research R5). No match exists for occurrences whose obligation has
`owner_module` set; those take status from the owning module through `ObligationFeed` (FR-007).

### MatchEvent (append-only)

`match_id`, `event` (`created`, `voided`, `restored`), `cause` (`owner`, `ledger_reversal`, `coverage_removed`),
`at`, `by`. Reversal of the underlying entry voids the match through the ledger event handler (FR-008).

### MatchProposal

| Field | Type | Rules |
|---|---|---|
| occurrence_id, entry_id, line_id | UUID | |
| proposed_amount | NUMERIC(19,4) | |
| score / reasons | numeric / jsonb | explainable factors |
| ambiguity_group | UUID null | proposals competing for one line or one occurrence |
| state | enum `open`, `accepted`, `rejected`, `expired` | unique open per (occurrence, line) |

Accepting creates an `ObligationMatch(how = confirmed_proposal)` in one transaction.

### PaymentCredit

`payee_label`, `obligation_id`, `source_match_id`, `amount`, `state` (`open`, `assigned`, `dismissed`),
`assigned_to_occurrence_id` null. Excess from an overpayment (FR-006); never a ledger entry.

### AdvanceCoverage

| Field | Type | Rules |
|---|---|---|
| obligation_id | UUID | |
| match_id | UUID | the single payment covering several occurrences |
| total_paid | NUMERIC(19,4) | equals the match amount |
| periods_covered | smallint | ≥ 2 |
| offer_text | text null | "pay 11 months, get 1 free" |
| offer_paid_periods / offer_free_periods | smallint null | |
| effective_per_period | NUMERIC(19,4) | `total_paid ÷ periods_covered`, ROUND_HALF_UP to 2 places |
| state | enum `active`, `voided` | |

### AdvanceCoverageItem

`coverage_id`, `occurrence_id` (unique among active coverage), `allocated_amount` (NUMERIC; ₹0.00 for a free
period; the rounding remainder is placed on the last item so Σ allocated = total_paid), `is_free_period`.

### Mandate

`obligation_id`, `type` (`nach`, `upi_autopay`, `card_si`), `payee_label`, `paying_account_id`,
`max_amount` null, `frequency` (same enum as schedule), `reference_enc` null (mandate reference, field
encrypted), `state` (`active`, `ended`), `started_on`, `ended_on`. Information only (FR-029).

### Subscription

| Field | Type | Rules |
|---|---|---|
| obligation_id | UUID | unique; the obligation carries schedule and occurrences |
| provider | text | |
| plan | text null | |
| status | enum `trial`, `active`, `paused`, `cancelled` | |
| started_on | date null | |
| trial_ends_on | date null | |
| cancelled_on | date null | required when `cancelled` |
| payment_method_label | text null | "HDFC card" or "UPI autopay"; no identifiers |
| proposal_ref | UUID null | F05 recurring-payment proposal it came from |

### SubscriptionPriceVersion (append-only)

`subscription_id`, `effective_from`, `price`, `currency`, `source` (`owner`, `detected_charge`).
Annualised cost is computed (research R13), not stored.

### SubscriptionAlertState

`subscription_id`, `kind` (`price_change`, `charged_after_cancel`, `renewal_missing`), `occurrence_id` null,
`detail` jsonb, `state` (`open`, `acknowledged`, `resolved`), `owner_answer` (`cancelled`, `moved`, `ignored`) null.
Unique open per (subscription, kind, occurrence).

### ReminderRule

| Field | Type | Rules |
|---|---|---|
| scope | enum `household`, `kind`, `obligation` | resolution order obligation → kind → household |
| scope_ref | text/UUID null | kind name or obligation id |
| offsets_before | smallint[] | days before due, default `{7,2,0}` |
| overdue_offsets_after | smallint[] | default `{1}` |
| annual_renewal_days | smallint null | default 10 for yearly subscriptions |
| trial_days | smallint null | default 3 |

### HouseholdObligationSettings

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | one row per tenant |
| auto_match_mode | enum `auto_fixed_single`, `proposals_only` | default `auto_fixed_single` (owner decision on OQ-2); changes audited |

### DuplicateCandidate

`obligation_a`, `obligation_b`, `score`, `reasons` jsonb, `state` (`open`, `merged`, `dismissed`).
Unique per unordered pair.

### PendingChange (connector, FR-004d)

`kind` (`create_obligation`, `update_obligation`, `create_coverage`), `payload` jsonb (validated by the same
serializer as the UI), `proposed_by` (connector identity), `state` (`pending`, `confirmed`, `rejected`,
`expired`), `confirmed_by`, `result_ref`. Executes only on confirmation.

---

## Notifications module (`pfm.notifications`)

### NotificationChannel (one row per member and channel)

| Field | Type | Rules |
|---|---|---|
| tenant_id, member_id (person) | UUID | unique with `channel` |
| channel | enum `in_app`, `email`, `web_push`, `telegram`, `whatsapp`, `sms` | |
| availability | enum `available`, `coming_soon` | `coming_soon` for `whatsapp`, `sms` (FR-016) |
| enabled | bool | `in_app` always true and cannot be set false (FR-017) |
| verified | bool | unverified channels never send (FR-017, FR-021) |
| address_enc | bytea null | email, chat id or push subscription; field-encrypted |
| address_hint | text null | masked display ("j***@gmail.com") |
| include_amounts | bool | default false (FR-019) |
| verified_at | timestamptz null | |

**Rules**: changing `address_enc` sets `verified = false` and appends an audit record (FR-021). `enabled`
false cancels all queued attempts in the same transaction (FR-020).

### ChannelAlertType

`channel_id`, `alert_type` (enum `bill_reminder`, `overdue`, `low_balance`, `renewal_trial`, `subscription`,
`budget`, `unusual_spending`, `import_result`), `enabled`. Unique per pair. Defaults for in-app: all
true; for other channels: none until the member chooses.

### VerificationChallenge

`channel_id`, `code_hash`, `expires_at` (15 min), `attempts`, `used_at`. Single use; never stores the code.

### MemberPreferences

`member_id`, `quiet_start` (22:00), `quiet_end` (08:00), `time_zone`. Applies to non-in-app delivery only
(FR-015).

### Alert

| Field | Type | Rules |
|---|---|---|
| recipient_member_id | UUID | |
| alert_type | enum as above | |
| scheduled_for | timestamptz | after quiet-hours shift |
| originally_due | timestamptz | before the shift |
| items | jsonb | list of `{ref_type, ref_id}` (occurrences, subscriptions, accounts), no amounts or numbers |
| state | enum `scheduled`, `dispatched`, `cancelled` | |
| dedupe_key | text | unique per tenant, e.g. `reminder:<occurrence>:<offset>:<member>` |
| cancel_reason | text null | `paid`, `waived`, `covered`, `channel_disabled` |

Combined messages (FR-014) are built at dispatch from all `scheduled` alerts for the same member with
the same `scheduled_for`.

### Notification (in-app)

`member_id`, `alert_id` null, `title`, `body` (minimised), `deep_link`, `read_at` null, `created_at`.

### DeliveryAttempt (operational log; no full numbers, no raw provider payload)

| Field | Type | Rules |
|---|---|---|
| alert_id / batch_id | UUID | batch groups a combined message |
| channel_id | UUID | |
| attempt_no | smallint | 1–7 |
| status | enum `queued`, `sent`, `delivered`, `failed`, `skipped_preference`, `skipped_unverified`, `cancelled`, `deferred_cap` | |
| next_retry_at | timestamptz null | |
| error_class | text null | e.g. `provider_unavailable`, `bot_blocked`, `invalid_address` |
| rendered_preview | text | the minimised text that was sent |
| at | timestamptz | |

Retry chain ends at 6 hours after the first attempt (research R11).

### ChannelHealth

`channel_id`, `consecutive_failures`, `last_success_at`, `last_failure_at`, `notice_open` (bool). Reaches
the in-app notice at 3 (FR-023).

### ProviderUsage

`channel`, `month`, `sent_count`, `cap` null. A counter used for cap fallback (FR-024).

### MessageTemplate (code, not a table)

Versioned registry in the domain layer with an allow-list of placeholders (research R10). Not stored.

---

## State transitions

**Occurrence stored state**: `expected → received` (amount recorded or bill read) → back to `expected` only
by owner correction (`amount_changed`, audited); `expected|received → skipped | waived | cancelled`;
`skipped|waived|cancelled → expected` by `restored`. Display status is computed (see above).

**Match**: `active → voided` (owner un-match, ledger reversal, coverage removal); `voided → active` only by
re-accepting. Neither is deleted.

**Coverage**: `active → voided` voids its match link and returns covered occurrences to their computed status.

**Subscription**: `trial → active | cancelled`; `active ↔ paused`; `active|paused → cancelled`.
`cancelled → active` is a restart: a new price version and a `restored` obligation state, audited.

**Channel**: `unverified → verified` (challenge passed) → `unverified` (address change or provider
reports permanent failure); `enabled` toggles independently but sends only when verified.

**Alert**: `scheduled → dispatched | cancelled`.

## Relationships

```text
Obligation 1─* ObligationTerms
Obligation 1─* Occurrence 0..1─1 Bill 1─* BillComponent
Occurrence 1─* ObligationMatch *─1 (ledger entry line, other module)
Occurrence 0..1─* AdvanceCoverageItem *─1 AdvanceCoverage 1─1 ObligationMatch
Obligation 0..1─1 Subscription 1─* SubscriptionPriceVersion
Obligation 1─* Mandate
Member 1─* NotificationChannel 1─* ChannelAlertType
Alert 1─* DeliveryAttempt *─1 NotificationChannel
```

## Derived read models (computed, never stored)

- Upcoming list for a horizon: known-amount total plus count of unknown amounts, overdue first.
- Calendar month: occurrences grouped by day.
- Display status, days overdue, remainder, effective cost per period, annualised subscription cost.
- Low-balance check inputs: Σ autopay amounts due before the due date, per paying account.

## Cross-module events and ports

| Direction | Name | Purpose |
|---|---|---|
| in | `EntriesPosted`, `EntryReversed` (ledger) | run matching; void matches on reversal |
| in | `BillRead` (ingestion reader framework) | create bill and set occurrence received |
| in | `RecurringProposalFeed` (categorisation) | subscription proposals |
| in | `ObligationFeed` (loans, cards implement; F08 defines) | create obligations and push owner-module status |
| in | document expiry dates (vault) | create renewal obligations |
| out | `publish_alert(alert)` (notifications) | used by obligations and other features |
| port | `AccountBalances.balance_as_of(account, date)` (accounts) | low-balance check |
| port | `AccountVisibility` (ledger) | member visibility |
| port | `ChannelProvider`, `Clock` | adapters and time travel |
