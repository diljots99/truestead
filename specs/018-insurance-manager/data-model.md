# Data Model: Insurance Manager (F16)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions are the same as F01 ([../001-ledger-core/data-model.md](../001-ledger-core/data-model.md)) and
F02:

- UUID v7 ids; `tenant_id UUID NOT NULL` with an RLS policy on every tenant-owned table.
- Money is `NUMERIC(19,4)` plus `currency CHAR(3)` (INR only here, Q14); percentages `NUMERIC(9,6)`.
- `created_at` and `created_by` on every table.
- Tables marked **append-only** reject `UPDATE` and `DELETE` by trigger.
- References into other modules (ledger accounts, entries, documents, people, assets, obligations) are UUID
  columns with database foreign keys added in raw SQL, so integrity holds without importing the other
  module's models (Principle VII).
- Every change writes an audit record in the same transaction.

**No table stores a status derived from dates or payments, a coverage total, a remaining-cover figure or
a policy value that stands in for a balance.** Stored amounts are facts from the policy or insurer
(sum insured, premium, stated value) or point-in-time evidence (event proceeds).

Protected-identifier columns follow F02: `*_ciphertext` (AES-256-GCM), `*_last4`, `*_index` (blind index).

---

## Policy

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| predecessor_id | UUID null → Policy | previous term; renewal link (R3) |
| policy_type | enum | `term_life`, `endowment`, `money_back`, `ulip`, `health_individual`, `health_floater`, `health_top_up`, `health_super_top_up`, `group_health`, `group_life`, `personal_accident`, `critical_illness`, `motor`, `home`, `gadget`, `travel` |
| treatment | enum | `protection` or `savings`; derived from type at save and stored for query, validated against type by a check (savings only for endowment, money_back, ulip) |
| provider_kind | enum | `self_paid`, `employer`, `complimentary` |
| condition_text | text null | required when provider_kind is not self_paid (for example "valid while employed", "valid while card active") |
| insurer_name | text | |
| plan_name | text null | |
| number_ciphertext, number_last4, number_index | bytea, char(4), bytea | policy number, protected (R2) |
| proposer_person_id | UUID → Person | |
| original_start_date | date | first inception; basis for waiting periods when no continuity date |
| term_start_date, term_end_date | date null | this term; null if unknown (Unknown, excluded from totals) |
| renewal_date | date null | defaults to term_end_date + 1 day |
| policy_term_years, premium_paying_term_years | int null | life plans |
| sum_assured | NUMERIC(19,4) null | life; sum insured for others; null = Unknown |
| deductible | NUMERIC(19,4) null | top-up and super top-up |
| co_pay_percent | NUMERIC(9,6) null | |
| room_rent_limit_text | text null | |
| no_claim_bonus_percent, no_claim_bonus_amount | NUMERIC null | no-claim bonus carried (Q6) |
| exclusions_text | text null | key exclusions as written |
| grace_period_days | int null | from the policy terms; null = not recorded |
| illustrated_maturity_amount, illustrated_maturity_date | NUMERIC, date null | insurer's illustration only |
| ledger_account_id | UUID null → ledger account | policy asset account; set only when treatment = savings |
| notes | text null | |
| fact_status | enum | fact status (F01): `Confirmed`, `Inferred` (grantee entries), `Derived` |
| void_reason | text null | set instead of deletion when entered in error |

Checks: `term_end_date >= term_start_date`; `sum_assured >= 0`; `ledger_account_id` required when
`treatment = savings`; `condition_text` required unless `self_paid`; `provider_kind = self_paid` requires a
premium schedule unless the policy is closed. Unique (`tenant_id`, `number_index`, `term_start_date`) where
both are present, so the same number in the same term cannot be entered twice (a warning duplicate check is
also done in the application).

**Derived (never stored)**: status (R3), waiting-period end dates (R7), remaining cover (R9), asset value
and cost difference (R10), paid state of a due (R5).

## PolicyInsured

| Column | Type | Notes |
|---|---|---|
| policy_id | UUID → Policy | |
| person_id | UUID → Person | |
| role | enum | `life_insured`, `insured_member`, `owner_of_asset` (motor, home, gadget cover the asset) |
| continuity_date | date null | ported or continuous cover start; falls back to original_start_date |
| relationship_to_proposer | text | copied from Person at save for tax use; re-read from Person when shown |

Primary key (policy_id, person_id). Unique per policy and person.

## PolicyNominee

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| policy_id | UUID → Policy | |
| person_id | UUID null → Person | nominee need not be in the household |
| display_name | text | |
| relationship | text | |
| share_percent | NUMERIC(9,6) | |
| identifier_ciphertext, identifier_last4, identifier_index | bytea, char(4), bytea null | protected (R2) |

A deferred constraint trigger requires the nominee shares for a policy to sum to exactly 100 when any
exist. A life or accident policy may have none recorded (shown "no nominee recorded").

## PolicyRider and PolicySubLimit

| Table | Columns |
|---|---|
| PolicyRider | id, policy_id, name, sum_assured null, premium null, notes |
| PolicySubLimit | id, policy_id, label, amount null, percent null (exactly one of the two) |

## PolicyWaitingPeriod

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| policy_id | UUID → Policy | |
| person_id | UUID null → Person | null applies to all insured persons |
| kind | enum | `initial`, `pre_existing`, `specific_illness`, `maternity`, `other` |
| label | text null | for `other` and specific illnesses |
| duration_value | int | > 0 |
| duration_unit | enum | `days`, `months`, `years` |

End date and "running" are computed (R7).

## PolicyAsset

| Column | Type | Notes |
|---|---|---|
| policy_id | UUID → Policy | |
| asset_id | UUID | F15 asset (Q10) |
| asset_label | text null | used until F15 exists |

Primary key (policy_id, asset_id or asset_label).

## PremiumSchedule

| Column | Type | Notes |
|---|---|---|
| policy_id | UUID → Policy (unique) | one schedule per term |
| amount | NUMERIC(19,4) | per instalment |
| frequency | enum | `single`, `monthly`, `quarterly`, `half_yearly`, `yearly` |
| first_due_date | date | |
| default_payer_person_id | UUID null → Person | |
| payee_hint | text null | insurer text used for matching |
| change_reason | text null | reason the owner gives for a premium different from the predecessor's (FR-008) |
| obligation_id | UUID null | F10 obligation for the schedule |

## PremiumDue

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| policy_id | UUID → Policy | |
| period_label | text | for example "2026-27" |
| due_date | date | |
| amount | NUMERIC(19,4) | |
| grace_end_date | date null | due_date + grace_period_days when known |
| obligation_id | UUID null | F10 |
| skipped_reason | text null | premium holiday or paid-up policy, owner-entered through `PATCH /insurance/premium-dues/{dueId}`; a skipped due raises no alerts |

Generated by the application when a term is saved or renewed; unique (policy_id, due_date). Paid, in grace
and overdue are derived from payments, today and the dates.

## PremiumPayment

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| due_id | UUID → PremiumDue | |
| entry_id | UUID null → ledger entry | the matched posted entry |
| amount | NUMERIC(19,4) | |
| payer_person_id | UUID → Person | |
| matched_by | enum | `auto`, `owner` |
| declared_outside_records | bool | Q8; default false |
| receipt_document_id | UUID null | required when declared |
| voided_at, void_reason | timestamp null, text | a wrong match is voided, never deleted |

Check: `(entry_id IS NOT NULL) <> declared_outside_records`, so **a payment either references a posted
entry or is an explicit declaration, never neither** (SC-002). A trigger on insert verifies the entry is
posted and that its amount covers the payment. Unique (due_id, entry_id) among non-voided rows.

## PolicyEvent (append-only)

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| policy_id | UUID → Policy | |
| kind | enum | `lapse_confirmed`, `revived`, `matured`, `surrendered`, `cancelled`, `free_look_cancelled`, `survival_benefit`, `partial_withdrawal`, `renewed` |
| occurred_on | date | |
| amount | NUMERIC(19,4) null | proceeds, refund or revival payment |
| entry_id | UUID null | matched receiving or paying entry |
| notice_document_id | UUID null | insurer notice, required to confirm lapse unless the owner confirms by statement |
| successor_policy_id | UUID null | for `renewed` |
| notes | text null | |

Closing events (`matured`, `surrendered`, `cancelled`, `free_look_cancelled`) are terminal: a trigger
rejects any later event on that policy. A closing event entered in error is corrected by an owner-confirmed
void of the policy row (`void_reason`) and re-entry, with the audit log holding the history.

## PolicyValue (append-only)

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| policy_id | UUID → Policy | savings policies only |
| value_kind | enum | `surrender`, `fund` |
| amount | NUMERIC(19,4) | |
| as_of_date | date | |
| source | enum | `annual_statement`, `notice`, `owner_entry` |
| document_id | UUID null | |

Latest `as_of_date` is the stated value; a later correction is a new row.

## Claim

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| policy_id | UUID → Policy | |
| person_id | UUID null → Person | claim about a person |
| asset_id | UUID null | claim about an asset (motor, gadget) |
| event_date | date | |
| claim_kind | enum | `cashless`, `reimbursement` |
| provider_name | text null | hospital, workshop |
| claimed_amount | NUMERIC(19,4) | |
| insurer_paid_amount | NUMERIC(19,4) null | cashless |
| claim_reference_ciphertext, claim_reference_last4 | bytea, char(4) null | insurer claim number, protected |
| receivable_posted_entry_id | UUID null | the `claim_receivable` posting |

Check: exactly one of `person_id`, `asset_id` set, or both null for a policy-level claim.

## ClaimEvent (append-only)

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| claim_id | UUID → Claim | |
| kind | enum | `filed`, `queried`, `approved`, `settled`, `rejected`, `closed` |
| occurred_on | date | |
| amount | NUMERIC(19,4) null | approved or settled amount |
| deduction_amount | NUMERIC(19,4) null | disallowed |
| deduction_reason | text null | |
| settlement_entry_id | UUID null | matched bank credit |
| writeback_entry_id | UUID null | `claim_writeback` posting |
| document_id | UUID null | |

Claim status is derived from the latest event. `settled` requires `settlement_entry_id` for reimbursement
claims and amount ≤ claimed (reason required otherwise).

## ClaimExpenseLink

| Column | Type | Notes |
|---|---|---|
| claim_id | UUID → Claim | |
| entry_id | UUID | expense entry, owner-linked |
| amount | NUMERIC(19,4) | portion of the entry attributed to the claim |

Primary key (claim_id, entry_id). Sum of linked amounts per entry cannot exceed the entry amount across
claims (checked by trigger).

## PreventiveCheckup

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| person_id | UUID → Person | |
| policy_id | UUID null | |
| checkup_date | date | |
| amount | NUMERIC(19,4) | |
| payer_person_id | UUID → Person | |
| entry_id | UUID null | matched entry |

## CoverageRule (settings, per tenant)

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| cover_type | enum | `life`, `health`, `critical_illness`, `personal_accident` |
| label | text | "common rule of thumb" text shown to the owner |
| basis | enum | `income_multiple`, `income_multiple_plus_loans`, `fixed_amount_per_family`, `fixed_amount_per_person` |
| min_value, max_value | NUMERIC(19,4) | multiples or amounts |
| active | bool | |

Seeded from `rules_of_thumb_v1.json` on tenant creation; editable.

## CoverageTarget

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| cover_type | enum | as above |
| scope | enum | `person`, `family` |
| person_id | UUID null → Person | for person scope |
| basis | enum | as CoverageRule |
| parameter | NUMERIC(19,4) | the multiple or amount chosen, within the rule's range when adopted |
| source | enum | `owner`, `rule_of_thumb` |
| rule_id | UUID null → CoverageRule | |
| rule_label_snapshot | text null | label and basis kept as adopted |
| adopted_at | timestamp | |
| retired_at | timestamp null | targets are retired, not deleted |

No target exists until the owner creates or adopts one. The target **amount** is computed, never stored.

## InsuranceSettings

One row per tenant: `renewal_reminder_days int[]` (default 30, 7), `urgent_days_before_grace_end` (7),
`stale_value_months` (15), `match_tolerance_amount`, `match_window_days`, `share_coverage_view_with_members`
bool, `default_grace_days_by_type jsonb` (empty).

## PolicyAccessGrant

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| grantee_person_id | UUID → Person | household member or guest member (Q2) |
| granted_by | UUID | owner |
| expires_at | timestamp null | default 90 days for guests |
| status | enum | `active`, `expired`, `revoked` (expired derived; revoked stored) |
| revoked_at, revoked_by | timestamp, UUID null | |

## PolicyAccessGrantArea

| Column | Type | Notes |
|---|---|---|
| grant_id | UUID → PolicyAccessGrant | |
| policy_id | UUID → Policy | grant applies to listed policies |
| area | enum | `details`, `premiums`, `claims`, `documents`, `nominees` |
| access | enum | `read`, `read_write` |

Primary key (grant_id, policy_id, area). Revocation changes `status`; rows stay as the record of what was
shared. Grant creation, change, revoke and every view of a grant-limited area are audited.

## PolicySuggestion

| Column | Type | Notes |
|---|---|---|
| id | UUID | |
| document_id | UUID | vault document |
| document_kind | enum | `policy_schedule`, `premium_notice`, `renewal_notice`, `yearly_statement` |
| reader | text | reader name and version |
| payload_ciphertext | bytea | extracted fields, encrypted (they include numbers) |
| matched_policy_id | UUID null | policy it applies to |
| status | enum | `pending`, `confirmed`, `dismissed` |
| decided_at, decided_by | timestamp, UUID null | |

## Ledger and identity additions

| Module | Addition |
|---|---|
| ledger | System account `SYS-INSURER-RECEIVABLE` (Receivables from insurers); templates `claim_receivable`, `claim_settlement`, `claim_writeback`; starter-tree v3 nodes: Insurance › (life, health, motor, home, accident, travel, gadget), income "Insurance maturity gain", expense "Surrender charge", medical "Out-of-pocket after claim" |
| identity | Guest membership role (Q2): can read only what the insurance resolver (and later features) allow |
| common | `fieldcrypto` helper moved from accounts (Q9) |

## Relationships

```text
Policy 1—0..1 Policy (predecessor)
Policy 1—n PolicyInsured, PolicyNominee, PolicyRider, PolicySubLimit, PolicyWaitingPeriod, PolicyAsset
Policy 1—0..1 PremiumSchedule 1—n PremiumDue 1—n PremiumPayment —> ledger entry
Policy 1—n PolicyEvent, PolicyValue, Claim
Claim 1—n ClaimEvent, ClaimExpenseLink —> ledger entry
Policy 0..1 —> ledger account (savings only)
PolicyAccessGrant 1—n PolicyAccessGrantArea —> Policy
```

## State transitions

Derived status (R3), evaluated top to bottom:

| State | Condition |
|---|---|
| matured / surrendered / cancelled | latest closing event |
| lapsed | `lapse_confirmed` with no later `revived` |
| may have lapsed | latest due unpaid, today > grace end |
| in grace | latest due unpaid, due date < today ≤ grace end |
| expired | term end passed, no renewal, no closing event |
| active | otherwise |

```text
active ──(due passes, unpaid)──> in grace ──(grace passes)──> may have lapsed ──(owner confirms or notice)──> lapsed ──(revival recorded)──> active
in grace / may have lapsed ──(matching payment)──> active
active ──(maturity | surrender | cancel | free look)──> closed (terminal)
claim: filed → queried* → approved → settled → closed ;  filed|queried → rejected → closed
```

## Posting templates used (one per accounting event)

| Event | Template | Lines |
|---|---|---|
| Protection premium | none; the matched bank or card entry stays spending in Insurance category | — |
| Savings or ULIP premium | F01 `reclassification` | D policy asset / C the premium's expense line, Derived |
| Claim filed (reimbursement) | `claim_receivable` (new) | D `SYS-INSURER-RECEIVABLE` / C linked expense category, claimed amount |
| Claim settled | `claim_settlement` (new) | D uncategorised income (the bank credit) / C `SYS-INSURER-RECEIVABLE` |
| Disallowed or rejected | `claim_writeback` (new) | D expense category / C `SYS-INSURER-RECEIVABLE` |
| Maturity, survival benefit, surrender | F01 `transfer` for the cost portion, plus `fee` or interest-style gain posting | D bank / C policy asset (to cost); excess to "Insurance maturity gain"; shortfall to "Surrender charge" (Q3) |
| Free-look refund | Savings policy: F01 `transfer`, D bank (refund) / C policy asset up to cost; any shortfall (stamp or medical charges the insurer deducts) to "Surrender charge". Protection policy: the refund credit is reclassified by F01 `reclassification`, D uncategorised income / C the Insurance expense category, so net spending falls by the refund. The `free_look_cancelled` event carries `entry_id` of the refund credit. | D bank / C policy asset; or D income / C expense |
| Revival payment | Matched to the `revived` event's `entry_id`; same treatment as a premium for the policy's treatment (savings: reclassified into the policy asset; protection: stays spending). | as a premium |

## Derived read models (computed, never stored)

| Read model | Inputs | Notes |
|---|---|---|
| Policy status | events, dues, payments, today | R3 |
| Waiting-period end | duration, continuity or original start | R7 |
| Remaining sum insured | sum assured, bonus, claim events in the term | R9 |
| Asset value and difference | latest PolicyValue, ledger cost | Unknown if none; Stale after 15 months |
| Coverage per person and asset | visible policies | R12 |
| Target amount and difference | CoverageTarget, income, loans | Unknown inputs shown as Unknown |
| Upcoming renewals | term dates, settings | |
| Tax feed | matched payments, policy type, insured, FY | R18 |
