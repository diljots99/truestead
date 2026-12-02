# Data Model: Tax Planner (F14)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions (as in F01):

- `id` UUID v7. Every tenant table has `tenant_id UUID NOT NULL`, RLS, and is read only through
  tenant-scoped repositories.
- Money `NUMERIC(19,4)` with `currency CHAR(3)` (INR in practice). No float anywhere.
- `created_at` / `created_by` on every table. **Append-only** tables reject UPDATE and DELETE by
  trigger. Every change listed under "Audit" writes an audit record in the same transaction.
- `financial_year` is stored as the starting calendar year (2026 = FY 2026-27, AY 2027-28) with the
  assessment year derived, never typed.
- Source references (`source_refs`) are JSON arrays of `{module, kind, id, label}` pointing at
  transactions, documents, holdings or lots. Tax never stores another module's fact.

---

## Shared reference data (not tenant-owned; read-only to the application role)

### TaxRuleSetVersion (`tax_rule_set_version`) — immutable

| Field | Type | Rules |
|---|---|---|
| assessment_year | int | e.g. 2027 for AY 2027-28 |
| version | int | per assessment year, from 1 |
| content | jsonb | validated by `schema.json`; includes `sources` and `worked_examples` |
| content_hash | char(64) | SHA-256 of canonical JSON; unique with assessment_year |
| supersedes_id | UUID null | previous version of the same year |
| change_summary | text | what changed from the previous version |
| published_at | timestamptz | |
| published_by_ref | text | the publishing role or person label (no PII) |

Unique (assessment_year, version). Inserted only through a database function (R4). Never updated or
deleted.

---

## Tenant tables

### TaxProfile (`tax_profile`) — versioned by `valid_from`

| Field | Type | Rules |
|---|---|---|
| person_id | UUID → Person | household member; one current row per person |
| date_of_birth | date null | needed for age-based rules; unknown → age rules flagged |
| residential_status | enum `resident`, `other` | `other` → "flagged for your CA", no estimate (OQ-12) |
| pan_encrypted | bytea null | field-encrypted; masked in all responses |
| pan_last4 | char(4) null | for masked display |
| interest_basis | enum `receipt`, `accrual` | default `receipt` |
| valid_from | date | a change creates a new row (append-only) |

### OwnerEntry (`tax_owner_entry`) — append-only versions

Owner-entered facts with no source (FR-005 provisional salary, business income, other income,
carried-forward losses, landlord PAN; no formula-driven HRA in v1, OQ-4).

| Field | Type | Rules |
|---|---|---|
| person_id, financial_year | | |
| kind | enum `gross_salary`, `other_income`, `business_income`, `loss_carry_forward`, `exemption_input`, `rent_paid`, `landlord`, `foreign_flag_note` | |
| label | text | |
| amount | NUMERIC(19,4) null | |
| attrs | jsonb | e.g. loss year and head; landlord name |
| landlord_pan_encrypted | bytea null | only for `landlord` |
| supersedes_id | UUID null | edits create a new row |
| deleted | bool | tombstone version |

Status shown as **Owner-entered**.

### DeductionClassification (`tax_deduction_classification`) — append-only

| Field | Type | Rules |
|---|---|---|
| person_id, financial_year | | |
| source_ref | jsonb | the payment or holding being classified |
| source_key | text | stable key from the source ref, indexed |
| decision | enum `confirmed`, `rejected` | |
| section | text null | rule-set section id; required when confirmed |
| note | text null | |

Latest row per (person, year, source_key) wins. An item with no row and no known kind is
`possibly_eligible` (computed).

### TaxPayment (`tax_payment`) — classification of a ledger transaction

| Field | Type | Rules |
|---|---|---|
| person_id, financial_year | | |
| kind | enum `advance_tax`, `self_assessment`, `tds_other` | TDS from Form 16/AIS/ports is not stored here |
| ledger_entry_ref | jsonb | the matched ledger transaction (the amount lives there) |
| challan_document_id | UUID null | vault document; 1:1 |
| instalment_id | UUID null → AdvanceTaxInstalment | set for advance tax |

Unique (ledger_entry_ref). A payment counts as paid only when the ledger reference resolves.

### AdvanceTaxInstalment (`tax_advance_instalment`)

| Field | Type | Rules |
|---|---|---|
| person_id, financial_year, sequence | | unique together |
| due_date | date | from the rule set |
| cumulative_percent | NUMERIC(7,4) | from the rule set |
| expected_amount | NUMERIC(19,4) | refreshed from the live estimate |
| obligation_ref | jsonb null | obligation in the obligations module |
| rule_set_version_id | UUID | |

Paid amount and shortfall are **computed** from matched `TaxPayment` rows, never stored.

### TaxEstimateSnapshot (`tax_estimate_snapshot`) — immutable

| Field | Type | Rules |
|---|---|---|
| person_id, financial_year | | |
| label | text | optional, e.g. "Before March review" |
| rule_set_version_id | UUID | shared table |
| rule_set_hash | char(64) | |
| rule_set_approval_state | enum `owner_approved`, `owner_approved_ca_verified` | at save time |
| engine_version | text | |
| inputs | jsonb | frozen facts with statuses and source refs; no PAN |
| result | jsonb | both regimes, lines by section, comparison, split actual/projected |
| basis_date | date | the "as of" date; defines actual vs projected |
| supersedes_id | UUID null | set by a refresh |
| result_hash | char(64) | SHA-256 of canonical `result`, used by the nightly reproduction check |

Immutable. Audit: saved, refreshed.

### TaxRuleSetDraft (`tax_rule_set_draft`)

| Field | Type | Rules |
|---|---|---|
| assessment_year | int | |
| content | jsonb | as submitted; not trusted |
| submitted_by | UUID | the owner session or assistant client identity |
| status | enum `submitted`, `invalid`, `checked_failed`, `checked_passed`, `published`, `withdrawn` | |
| check_report | jsonb | schema errors, example results with differences, missing sources |
| content_hash | char(64) | |
| published_version_id | UUID null | |

### TaxRuleSetApproval (`tax_rule_set_approval`) — append-only

| Field | Type | Rules |
|---|---|---|
| rule_set_version_id | UUID | shared |
| content_hash | char(64) | must equal the version's hash |
| approved_by, approved_at | | owner only; requires re-auth |
| revoked_at | timestamptz null | revoking is a new row of kind `revoked` |
| kind | enum `approved`, `revoked` | |

### CaVerification (`tax_ca_verification`) — append-only

| Field | Type | Rules |
|---|---|---|
| rule_set_version_id | UUID | |
| verifier_name | text | free text; the CA need not use the software |
| verified_on | date | |
| note | text null | |
| recorded_by | UUID | |

### AisImport (`tax_ais_import`)

| Field | Type | Rules |
|---|---|---|
| person_id, financial_year | | |
| document_id | UUID | vault document; unique per (tenant, document hash) |
| kind | enum `ais`, `form_26as` | |
| reader | text | reader name and version |
| status | enum `read`, `needs_review`, `failed` | only `read` when the document's own totals tie out |
| read_at | timestamptz | |

### AisItem (`tax_ais_item`)

| Field | Type | Rules |
|---|---|---|
| import_id | UUID | |
| category | text | information category as in the document |
| source_name | text | deductor or reporting entity |
| source_ref_hash | text | deductor identifier hashed; raw TAN/PAN not stored |
| period_from, period_to | date | |
| reported_amount | NUMERIC(19,4) | |
| reported_tds | NUMERIC(19,4) null | |
| match_status | enum `matched`, `differs`, `missing_in_platform` | computed on import and recomputed on request |
| matched_fact_ref | jsonb null | |
| platform_amount | NUMERIC(19,4) null | |
| suggestion | text null | where to look |

### AisItemNote (`tax_ais_item_note`) — append-only

| Field | Type | Rules |
|---|---|---|
| item_id | UUID | |
| state | enum `explained`, `reopened` | latest wins |
| note | text | required for `explained` |
| linked_fact_ref | jsonb null | |

Platform facts absent from AIS are **computed** on request, not stored.

### SummaryPack (`tax_summary_pack`)

| Field | Type | Rules |
|---|---|---|
| person_id, financial_year | | |
| snapshot_id | UUID null | set when built from a snapshot; otherwise `basis_date` is stored |
| basis_date | date | |
| pan_mode | enum `masked`, `full` | `full` needs the owner's explicit opt-in |
| status | enum `queued`, `building`, `ready`, `failed` | |
| xlsx_document_id, pdf_document_id | UUID null | vault documents |
| requested_by | UUID | |
| built_at | timestamptz null | |

Audit: requested, downloaded.

### WhatIf — not stored

What-if is a pure computation with request-supplied hypothetical items. There is no table. A user may
save a result only by saving a normal snapshot labelled "scenario", and this stores `inputs.scenario =
true` and the hypothetical items; it never changes records.

---

## Rule-set document (shape; values are data)

```text
{
  "assessment_year": 2027,
  "financial_year": 2026,
  "schema_version": 1,
  "rounding": [ {step, mode, to} ... ],              // only where the law states a rounding step
  "regimes": {
    "old": { "slabs_by_age_band": {...}, "standard_deduction": {...},
             "rebate": {threshold, max, marginal_relief}, "surcharge": [...], "cess": {...} },
    "new": { ... }
  },
  "sections": {
    "<id>": { "name", "limit", "group": "<id>|null", "regimes": ["old"],
              "qualifying_kinds": [...], "age_variants": {...}, "needs_classification": bool }
  },
  "exemptions": [ ... ],                                // from a Form 16 or owner-entered figure; formula-driven (e.g. HRA) is flagged for the CA in v1 (OQ-4)
  "foreign_reporting": { "fields": [...], "dates": [...] },   // what to list for foreign holdings and accounts; no tax rule
  "house_property": { "self_occupied_interest_limit": {...}, "let_out_standard_deduction": {...} },
  "capital_gains": [ {id, asset_type, effective_from, effective_to, holding_months, rate,
                      exemption, setoff_order} ... ],
  "advance_tax": { "threshold", "instalments": [ {date, cumulative_percent} ], "interest": {...}|null },
  "sources": { "<rule id>": [ {url, reference} ... ] },
  "worked_examples": [ {name, profile, expected: {old: {...}, new: {...}}} ... ]
}
```

Every rule id must appear in `sources`. A rule kind not in `schema.json` is rejected.

---

## State transitions

### Rule-set draft
`submitted` → (schema fail) `invalid` | (examples fail) `checked_failed` | (all pass) `checked_passed`
→ (owner approves, re-auth) `published` + approval row. `withdrawn` from any state before approval.
A published version never changes; a correction is a new draft → new version, and
`supersedes_id` links them. Owner revoking an approval returns the year to "no estimate" until
another version is approved.

### Estimate
`live` (computed on read) → `snapshot` (saved; immutable) → `superseded by refresh` (new snapshot
pointing back). A year with no owner-approved rule set has no estimate at all.

### Summary pack
`queued` → `building` → `ready` | `failed`. Retry creates a new pack.

### AIS item
`matched` | `differs` | `missing_in_platform`; owner notes move a mismatch between `unexplained` and
`explained` without changing the match status.

---

## Cross-module effects

| Module | What tax reads or registers |
|---|---|
| ledger | Salary credits, categorised payments, tax-payment transactions (read); link target `tax_challan` (document link) |
| accounts | Interest credited and accrued, TDS on deposits, legal shares, foreign-currency accounts (read) |
| loans (007) | Interest and principal paid, interest certificates (read) |
| investments (009) | Realised gains with lots and holding periods, dividends, EPF/PPF/NPS, SGB interest, foreign holdings (read) |
| documents (003) | Stores Form 16, AIS, 26AS, challans, packs; link targets `tax_ais_import`, `tax_summary_pack` |
| ingestion (004) | Hosts the built-in, household and optional AI readers; emits the tax document DTOs (OQ-1) |
| obligations (008) | Receives advance-tax instalments as expected obligations |
| forecast (012) | Provides projected income for the rest of the year |
| EMI optimizer (015) | Reads `planning-facts`: regime, marginal rate, remaining room per section |
| audit | Receives records for approvals, snapshots, exports, imports, classifications |

## Relationships

```text
Person 1—1 TaxProfile
Person 1—* OwnerEntry, DeductionClassification, TaxPayment, AdvanceTaxInstalment,
           TaxEstimateSnapshot, AisImport, SummaryPack            (per financial year)
TaxRuleSetVersion 1—* TaxEstimateSnapshot, AdvanceTaxInstalment
TaxRuleSetVersion 1—* TaxRuleSetApproval, CaVerification (per tenant)
AisImport 1—* AisItem 1—* AisItemNote
AdvanceTaxInstalment 1—* TaxPayment
```

## Derived read models (computed, never stored)

Live estimate and both-regime comparison; income by head; deduction room per section; TDS by source;
paid and shortfall per instalment; platform items missing from AIS; clubbing flags; regime, marginal
rate and room for the EMI optimizer.
