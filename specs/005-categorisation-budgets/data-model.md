# Data Model: Categorisation & Budgets (F05)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions are F01's (`specs/001-ledger-core/data-model.md`): `id` is a UUID v7; every tenant-owned
table has `tenant_id UUID NOT NULL`, a row-level security policy and is read only through tenant-scoped
managers; money is `NUMERIC(19,4)` with `currency CHAR(3)` (INR at 2 decimals); no floating-point column;
`created_at` and `created_by` on every table. Tables marked **append-only** reject `UPDATE` and `DELETE`
by trigger. Every change listed under "Audit" writes an F01 `audit_record` in the same transaction.
The F05 modules never read or write F01 or F02 tables: they use `ledger.application`,
`accounts.application`, `identity.application` and `audit.application` only (R1).

Shared reference data (not tenant data, versioned separately, read-only):
`starter_rules_v1.json` (R5). F01's `category_template_v2.json` supplies the `template_ref` values it
points to.

---

## Categorisation module (`pfm.categorisation`)

### CategorisationRule

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| name | text | owner-readable label, defaults to a description of the conditions |
| conditions | JSONB | validated list of conditions (R3): `payee_equals`, `payee_contains`, `upi_id_equals`, `narration_contains`, `account_is`, `direction_is`, `amount_between`; at least one; no duplicates of a kind except `narration_contains` |
| result_kind | enum `category`, `split` | |
| category_id | UUID null → F01 Category | required for `category`; active; kind matches the direction condition if present |
| split_parts | JSONB null | for `split`: parts as fixed amounts or percentages with a category each; the sum equals 100% or the line total (R9) |
| specificity | int | computed from conditions on save (R3); read-only |
| pinned_rank | int null | explicit order set by the owner (R3, Q3); unique per tenant when not null |
| origin | enum `owner`, `learned`, `assistant` | `assistant` rules exist only after the owner accepted a proposal |
| learned_from_correction_id | UUID null → Correction | |
| conflict_flag | bool | learned rules proposed against conflicting history (R4, R7); caps confidence at medium |
| enabled | bool | |
| usage_count | bigint | incremented in the transaction that applies the rule; shown on the rule (FR-016) |
| deleted_at | timestamp null | soft delete so audit and tag `rule_id` references stay valid |

**Validation**: a rule whose `category_id` is inactive is not applied (spec edge case); the category of a
rule cannot be deactivated through F01 while an enabled rule uses it (in-use port, R12).

**Audit**: create, edit, enable/disable, reorder, delete.

### StarterRuleSetting (tenant state for starter rules)

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | one row per tenant |
| starter_rules_enabled | bool | default `true` |
| version_seen | int | the starter file version last shown to the owner |

### StarterRuleOverride

| Field | Type | Rules |
|---|---|---|
| tenant_id, rule_key | UUID, text | unique together; `rule_key` is a key in the starter file |
| enabled | bool | `false` turns one starter rule off |

**Audit**: setting changes.

### Payee

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| display_name | text | the best-known readable name |
| is_person | bool | the owner marked it a person |
| person_id | UUID null → F01 Person | when set, `is_person` is implied |
| merged_into_id | UUID null → Payee | set by a merge; merged rows are not listed (R6) |

### PayeeAlias

| Field | Type | Rules |
|---|---|---|
| tenant_id, payee_id | UUID | |
| kind | enum `name`, `vpa` | |
| value_normalised | text | unique with `kind` per tenant (a variant belongs to one payee) |
| source | enum `parsed`, `owner`, `merge` | |

### PayeeMerge (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| surviving_payee_id, merged_payee_id | UUID | |
| moved_aliases | JSONB | alias ids and `entry_payee` row count moved, so an unmerge can restore them |
| undone_at | timestamp null | an unmerge adds a row of its own; the merge row is never edited |

**Audit**: merge, unmerge, person marking, rename.

### EntryPayee

The single home of the entry-to-payee relationship (R6). Derived, status `Derived`.

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id | UUID | entry from F01; unique with `version` |
| version | int | current = max; a correction adds a version |
| payee_id | UUID null → Payee | null when the line has no usable payee ("payee unknown", never guessed) |
| vpa_normalised | text null | |
| is_upi | bool | from parsed UPI details or the entry's own reference kind |
| entry_date | date | copy of an immutable fact of a posted entry, used only to filter by period |
| source | enum `parsed`, `owner`, `merge` | |

Index: (`tenant_id`, `is_upi`, `entry_date`); (`tenant_id`, `payee_id`). **Append-only.**

### CategorisationAttempt

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id, line_no | UUID, int | |
| ruleset_version | text | hash of the compiled rule set and the starter file version |
| outcome | enum `applied`, `suggested`, `none`, `skipped_transfer`, `blocked_locked`, `error` | `none` = nothing matched |
| rule_id | UUID null | the rule that decided, when any |
| candidates | JSONB | every rule that matched with its specificity, tier and category (so "why" can be shown, FR-004) |
| reason | text null | for `error` and `blocked_locked` |
| attempted_at | timestamp | |

Unique (`tenant_id`, `entry_id`, `line_no`, `ruleset_version`) makes handling idempotent (R2).
**Append-only.** Retained 13 months.

### CategorisationQueueItem (outbox)

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id | UUID | unique together |
| enqueued_at | timestamp | |
| processed_at | timestamp null | the sweep re-enqueues rows unprocessed after 1 minute |

### Suggestion

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id, line_no | UUID, int | |
| category_id | UUID | active; kind fits the line |
| source | enum `rule`, `starter_rule`, `ai`, `assistant` | |
| rule_id | UUID null | |
| confidence | enum `high`, `medium`, `low` | stored with the numeric mapping in R4 |
| state | enum `pending`, `accepted`, `dismissed`, `superseded` | `superseded` when a tag is written another way or a newer attempt replaces it |
| split_parts | JSONB null | for split-rule suggestions (R9) |
| decided_by, decided_at | UUID, timestamp null | |

A pending suggestion never changes a tag. Accepting writes the tag through
`ledger.application.categorisation.assign` with `source = rule` for rule and starter suggestions and
`assistant` or `owner` as stated in R10 and R11.

### Correction (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, entry_id, line_no | UUID, int | |
| tag_version | int | the F01 tag version created by the owner or member |
| payee_id | UUID null | |
| direction | enum `debit`, `credit` | |
| amount | NUMERIC(19,4) | the line amount at the time, for amount-conditioned proposals |
| from_category_id, to_category_id | UUID | |
| corrected_by | UUID | |

Created by the `CategoryTagged` handler (R7). No tag is changed.

### RuleProposal

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| source | enum `learned`, `assistant` | |
| proposed_conditions, proposed_result | JSONB | same shape as a rule |
| conflict_flag | bool | |
| basis | JSONB | the corrections or the assistant's stated reason shown to the owner |
| correction_id | UUID null | |
| state | enum `pending`, `accepted`, `dismissed`, `expired` | `expired` after 90 days |
| resulting_rule_id | UUID null | set on accept |

**State transitions**: `pending → accepted | dismissed | expired`.
**Audit**: create (including by the connector, channel `assistant`), accept, dismiss.

### RuleApplicationPreview

| Field | Type | Rules |
|---|---|---|
| tenant_id, rule_id | UUID | the rule, or null for a bulk-by-selector preview |
| selector | JSONB | rule id, or payee/search/period, or an explicit line list |
| line_set_hash | text | hash of the sorted (entry, line, current category) set, the **impact token** |
| line_count, total_amount | int, NUMERIC | |
| months | JSONB | counts per month |
| locked_lines | JSONB | the lines in locked periods, listed and left unchanged |
| expires_at | timestamp | 15 minutes |
| applied_at | timestamp null | set on apply; a token applies once |

### AiProviderCredential

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | one row per tenant |
| provider | enum `anthropic` | one value now (Q8) |
| key_ciphertext | bytea | wrapped with the per-tenant key; no readable column; never returned (R10) |
| daily_group_cap | int | default 200 |
| enabled | bool | default `false` until a key is saved |
| last_used_at | timestamp null | |

**Audit**: save (key never logged), revoke, every AI call (counts and a hash of the redacted text).

### CategorisationSettings

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| auto_apply_high | bool | default `true`; `false` sends every result to triage as a suggestion |

---

## Budgets module (`pfm.budgets`)

### Budget

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| scope | enum `household`, `personal` | |
| owner_person_id | UUID null → F01 Person | null for household; the member for personal |
| category_id | UUID → F01 Category | a leaf or a parent |
| kind | enum `expense`, `income_target` | matches the category kind |
| period_kind | enum `month`, `financial_year`, `calendar_year` | |
| period_start | date | 1st of month; 1 April; 1 January |
| amount | NUMERIC(19,4) | `>= 0` |
| currency | char(3) | `INR` |
| shared_with_members | bool | household budgets only |
| warn_percent | int | default 80 |
| over_percent | int | default 100; `over_percent >= warn_percent` |
| alerts_enabled | bool | default `true` |

Unique (`tenant_id`, `scope`, `owner_person_id`, `category_id`, `period_kind`, `period_start`). A
personal budget's owner must be a member who can see at least one account; a household budget is created
by the owner only. A budget is a **plan**: it is stored here and never posted anywhere (Principle IV).

**Audit**: create, edit (before and after), delete, share and unshare.

### RolloverRule (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| scope, owner_person_id | enum, UUID null | as in Budget |
| category_id | UUID null | null = the default for all this owner's budgets |
| mode | enum `roll_over`, `never` | |
| effective_from_period | date | the first period start the change applies to (the next period, R14) |

The mode in force for a period is the latest rule with `effective_from_period` ≤ that period, a
category-specific rule beating the default. With no rule the mode is `never`.

### BudgetAlert

| Field | Type | Rules |
|---|---|---|
| tenant_id, budget_id | UUID | |
| threshold | enum `warn`, `over` | |
| period_start | date | the period it was raised in |
| actual, budget_amount | NUMERIC(19,4) | the figures at the crossing |
| percent_used | NUMERIC(7,2) | |
| days_left | int | in the household time zone |
| raised_at | timestamp | |
| seen_at, dismissed_at | timestamp null | the owner's action; changes nothing about arming |

### BudgetAlertState

| Field | Type | Rules |
|---|---|---|
| tenant_id, budget_id, threshold | UUID, UUID, enum | unique together |
| state | enum `armed`, `fired` | `armed → fired` on crossing; `fired → armed` when the actual falls below the threshold (R16) |

State transitions:

```text
armed ──actual ≥ threshold──▶ fired      (creates one BudgetAlert)
fired ──actual < threshold──▶ armed      (a reversal, a retag, or a budget increase)
```

### PeriodSummaryAck

| Field | Type | Rules |
|---|---|---|
| tenant_id, scope, owner_person_id, period_start | | unique together |
| acknowledged_at | timestamp | |

---

## Insights module (`pfm.insights`)

### RecurringProposal

| Field | Type | Rules |
|---|---|---|
| tenant_id, payee_id | UUID | |
| direction | enum `debit`, `credit` | |
| funding_account_id | UUID | F02 financial account's ledger account id |
| frequency | enum `weekly`, `monthly`, `quarterly`, `yearly` | |
| amount_class | enum `stable`, `varies` | |
| typical_amount | NUMERIC(19,4) | the median |
| amount_min, amount_max | NUMERIC(19,4) | observed range |
| next_expected_date | date | |
| signature | text | frequency + class + rounded typical amount (R18) |
| evidence_entry_ids | UUID[] | the past payments listed to the owner |
| state | enum `proposed`, `accepted`, `dismissed` | |
| created_recurring_item_id | UUID null | the F01 recurring item on accept |

State transitions: `proposed → accepted | dismissed`; a `dismissed` row suppresses a new proposal for the
same payee and funding account unless the signature changes materially (R18, Q11).
**Audit**: accept, dismiss.

### SpendingAlert

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| type | enum `new_payee_large`, `possible_duplicate`, `higher_than_usual`, `fee_spike` | |
| rule_text | text | the rule that triggered it, in plain words (FR-031) |
| figures | JSONB | the numbers compared and the threshold used, as decimal strings |
| payee_id | UUID null | |
| category_id | UUID null | for (c) and (d) |
| period_month | char(7) null | for (c) and (d) |
| state | enum `open`, `dismissed`, `expected` | |
| pattern_key | text | the suppression key for this type (R19) |
| raised_at | timestamp | |
| decided_by, decided_at | UUID, timestamp null | |

### SpendingAlertEntry

Links an alert to the entries behind it: (`tenant_id`, `alert_id`, `entry_id`), unique together.
**Append-only.**

### AlertSuppression

| Field | Type | Rules |
|---|---|---|
| tenant_id, type, pattern_key | | unique together |
| amount_min, amount_max | NUMERIC null | the ±5% band for duplicate alerts |
| created_from_alert_id | UUID | |

### InsightSettings

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | one row |
| new_payee_threshold | NUMERIC(19,4) | default 5000.00 |
| duplicate_window_hours | int | default 24 |
| category_band_percent | int | default 50 |
| category_band_floor | NUMERIC(19,4) | default 1000.00 |
| fee_band_percent | int | default 50 |
| min_history_months | int | default 3 |
| detectors_enabled | JSONB | per type, default all `true` |

**Audit**: settings changes.

---

Note on spec terms: the spec's **Categorisation record** is the F01 `CategoryTag` (category, rule id, confidence, version) together with `CategorisationAttempt` (candidates and outcome); no separate table is kept.

## Changes F05 needs in other modules (see plan)

| Module | Addition | Why |
|---|---|---|
| ledger | `tag_line` and `assign` accept `rule_id`, `confidence` and the system actor for single-line rule tags | the engine's automatic tags (R4) |
| ledger | publishes `CategoryTagged` | learning (R7), budget alerts (R16) |
| ledger | `category_actuals(...)` and `entry_cash_flow(...)` application functions | budgets and UPI views (R13, R20) |
| ledger | `link_past_occurrences(recurring_item, entry_ids)` | accepting a recurring proposal (R18) |
| ledger | in-use check port for category deactivation | spec edge case |
| accounts | `responsibility_share(account, person, on_date)` and `mark_line_as_transfer(entry, line)` public functions | personal budgets, triage transfer action |

## Relationships

```text
Tenant 1─* CategorisationRule 0..* ◀─ Correction ─▶ RuleProposal
CategorisationRule 1─* Suggestion *─1 F01 JournalLine
JournalLine 1─* CategoryTag (F01) ◀─ rule_id (CategorisationRule | starter UUIDv5)
Payee 1─* PayeeAlias ; Payee 1─* EntryPayee *─1 F01 JournalEntry
Budget *─1 F01 Category ; Budget 1─* BudgetAlertState 1─* BudgetAlert
RolloverRule (scope, owner, category?) ─ effective-dated
RecurringProposal *─1 Payee ; SpendingAlert 1─* SpendingAlertEntry
```
