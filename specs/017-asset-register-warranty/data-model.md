# Data Model: Asset Register & Warranty Manager (F15)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions are those of F01 and F02 ([F01](../001-ledger-core/data-model.md),
[F02](../002-account-management/data-model.md)):

- UUID v7 ids; `tenant_id UUID NOT NULL` and an RLS policy on every tenant table.
- Money is `NUMERIC(19,4)` plus `currency CHAR(3)` (INR in this feature; see OQ10). Rates are
  `NUMERIC(7,4)` percent a year.
- `created_at`, `created_by` on every table. Tables marked **append-only** reject `UPDATE` and
  `DELETE` by trigger.
- References into other modules (ledger accounts, lines, entries, documents, people, loans, card EMI
  plans, policies) are UUID columns. Foreign keys are added with raw SQL in the migration where the
  target table exists; F05, F19 and F16 ids carry no foreign key until those tables exist
  (Principle VII).
- Every change under "Audit" writes an audit record in the same transaction.

**No table stores a live value or balance.** Cost is the sum of posting links (R4). Estimated current
value, coverage status, visits remaining, expiry state and staleness are computed on read.
`AssetDisposal.carried_value` and `gain_loss` are point-in-time evidence (R16), never read as a
current balance.

---

## Shared reference data (not tenant-owned; read-only to the application role)

### DepreciationDefault

| Field | Type | Rules |
|---|---|---|
| category | enum `electronics`, `appliance`, `furniture`, `vehicle`, `property`, `other` | |
| rate_pct | NUMERIC(7,4) null | null means no default (property, other) |
| dataset_version | text | `depreciation_defaults_v1` |

### DurableMerchant

| Field | Type | Rules |
|---|---|---|
| normalised_name | text PK | upper case, punctuation and spaces collapsed |
| display_name | text | |
| suggested_category | enum (as above) null | pre-fills the registration |
| dataset_version | text | `durable_merchants_v1` |

---

## Assets module (`pfm.assets`)

### Asset

| Field | Type | Rules |
|---|---|---|
| tenant_id | UUID | |
| category | enum `electronics`, `appliance`, `furniture`, `vehicle`, `property`, `other` | immutable once capitalised. Gold jewellery is refused with a pointer to F06 |
| name | text | required |
| brand, model | text null | |
| serial_number_enc, serial_last4, serial_blind_index | bytes/text null | field-level encrypted (R15); unique per tenant on the blind index among non-closed assets (warning, not a block) |
| purchase_date | date null | null only when unknown; not in the future |
| seller | text null | |
| location_note | text null | |
| capitalised | bool | false means warranty-only (FR-005) |
| ledger_account_id | UUID null | required when `capitalised`, null otherwise; account type `asset`, child of `SYS-ASSETS` |
| cost_source | enum `purchase_transaction`, `owner_entered`, `loan_disbursal` | label shown on screen; `owner_entered` means an opening asset (FR-003) |
| state | enum `active`, `closing`, `closed` | `closing` = disposal saved with proceeds pending |
| acquired_for_person_id | UUID null | set when bought for someone else (R7) |
| replaced_by_asset_id | UUID null → Asset | |
| notes | text null | |

Cost is not a column. Category check: `vehicle` requires one VehicleDetails row, `property` one
PropertyDetails row, and no other category has either.

**State transitions**:

```text
active ──dispose(sold, proceeds matched)──────────▶ closed
active ──dispose(sold, proceeds pending)──▶ closing ──match proceeds──▶ closed
active ──dispose(gifted | written_off | returned | replaced)──▶ closed
closed: terminal (no reopen; a mistaken disposal is corrected by reversing its entries, which
        reopens the asset and is audited as "disposal reversed")
warranty-only active ──capitalise──▶ capitalised active (reclassification posted)
```

**Audit**: register, edit, capitalise, close, reopen on disposal reversal.

### AssetHoldingVersion (append-only) / AssetHoldingShare (append-only)

Same shape and validation as F02 `HoldingVersion` and `HoldingShare` with `asset_id` in place of
`account_id`. Per version, Σ`legal_pct` = 100 and Σ`responsibility_pct` = 100 (deferred constraint
trigger); responsibility defaults to legal. `shares_on(D)` is the latest version with
`effective_from ≤ D`. The first version's `effective_from` equals the purchase date or the tracking
start date, whichever is later.

**Audit**: each new version with before and after share sets.

### AssetPurchaseLink (append-only)

One row per posting that put cost into the asset.

| Field | Type | Rules |
|---|---|---|
| tenant_id, asset_id | UUID | |
| kind | enum `reclassification`, `opening_balance`, `loan_clearing`, `reversal` | |
| source_line_id | UUID null | the expense journal line capitalised (null for opening) |
| source_entry_id | UUID null | the source entry (also the loan disbursal entry for `loan_clearing`) |
| posting_entry_id | UUID | the F01 reclassification or opening entry that was posted |
| amount | NUMERIC(19,4) | `> 0`; a `reversal` row carries the amount reversed and `reverses_link_id` |
| reverses_link_id | UUID null → AssetPurchaseLink | |

Rules: Σ amount of non-reversed rows for one `source_line_id` ≤ the line's amount (domain check plus
a trigger that takes the row lock described in R17). Cost = Σ of `reclassification`, `opening_balance`
and `loan_clearing` amounts − Σ `reversal` amounts.

**Audit**: every row.

### AssetCostComponent

| Field | Type | Rules |
|---|---|---|
| tenant_id, asset_id | UUID | |
| kind | enum `item_price`, `tax`, `delivery`, `installation`, `stamp_duty`, `registration`, `other` | |
| amount | NUMERIC(19,4) | `> 0` |
| note | text null | |

Invariant (domain and deferred constraint trigger): Σ components = cost from AssetPurchaseLink.
Components are replaced as a set by a new registration step; they are not edited row by row.

**Audit**: set replaced, with before and after.

### AssetFunding

| Field | Type | Rules |
|---|---|---|
| tenant_id, asset_id | UUID | |
| kind | enum `loan`, `card_emi` | |
| external_id | UUID | F05 loan id or F19 EMI plan id; no foreign key until those exist |

An asset may have several fundings. Counted once because cost comes only from AssetPurchaseLink.

**Audit**: link, unlink.

### AssetCover (warranty, extended warranty or AMC)

| Field | Type | Rules |
|---|---|---|
| tenant_id, asset_id | UUID | |
| kind | enum `manufacturer_warranty`, `extended_warranty`, `amc` | |
| provider | text | required |
| start_date | date | |
| end_date | date null | null means unknown, so coverage is `unknown` (spec edge case) |
| coverage_notes | text null | |
| claim_contact | text null | |
| cost | NUMERIC(19,4) null | for extended warranty and AMC |
| visits_included | int null | AMC only, `≥ 0` |
| renewal_cost | NUMERIC(19,4) null | AMC only |
| reminder_lead_days | int null | overrides the household default |
| renewed_by_cover_id | UUID null → AssetCover | a renewal creates a new cover row |
| state | enum `active`, `cancelled` | cancelled covers are ignored by coverage |

Check: `end_date ≥ start_date`; `visits_included` and `renewal_cost` only when `kind = amc`.
**Audit**: create, edit, cancel.

### AssetCoverPayment

| Field | Type | Rules |
|---|---|---|
| tenant_id, cover_id, entry_id | UUID | unique together |
| line_id | UUID null | |

A link only. The cost stays spending and is never reclassified (spec US3 scenario 4).

### AssetClaim / AssetClaimEvent (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, asset_id | UUID | |
| cover_id | UUID null → AssetCover | |
| claim_date | date | |
| issue | text | |
| reference | text null | |
| status | enum `open`, `resolved`, `rejected` | current = latest event |
| cost_borne | NUMERIC(19,4) null | owner's cost |
| cost_entry_id | UUID null | linked transaction |

`AssetClaimEvent`: claim_id, status, note, recorded_at. Transitions: `open → resolved | rejected`;
`rejected → open` (re-opened on appeal); `resolved` is terminal. **Audit**: create and every event.

### AmcVisit

| Field | Type | Rules |
|---|---|---|
| tenant_id, cover_id | UUID | cover kind must be `amc` |
| visit_date | date | |
| note | text null | |
| cost_entry_id | UUID null | |
| status | enum `done`, `cancelled` | |

Derived: visits used = count of `done`; remaining = `visits_included − used`, never below 0 (a visit
beyond the allowance is allowed and shown as "extra").

### AssetValuation (append-only)

| Field | Type | Rules |
|---|---|---|
| tenant_id, asset_id | UUID | |
| value | NUMERIC(19,4) | `≥ 0` |
| currency | char(3) | INR |
| method | enum `owner_valuation`, `owner_market_quote`, `assistant_estimate` | depreciation estimates are never stored (R11) |
| source | text | required, for example "resale listing" |
| value_date | date | the date the value applies to |
| status | enum `Inferred` | owner and assistant estimates are Inferred, never Verified |
| proposal_id | UUID null → AssetValuationProposal | set for `assistant_estimate` |
| document_id | UUID null | optional valuer's report or quote |

Current value on D = latest row with `value_date ≤ D` (ties: latest `created_at`), else the
depreciation estimate, else unknown. Stale when `D − value_date > 12 months` (FR-015).
**Audit**: every row.

### AssetValuationProposal

| Field | Type | Rules |
|---|---|---|
| tenant_id, asset_id | UUID | |
| proposed_value | NUMERIC(19,4) | `≥ 0` |
| method_note | text | how the assistant arrived at it |
| source | text | named source or URL |
| source_date | date | |
| submitted_by_principal | text | the connector client, never a person |
| state | enum `pending`, `accepted`, `rejected`, `expired` | `pending → accepted | rejected | expired` (90 days) |
| decided_by, decided_at | UUID null, timestamp null | a human session only |

**Audit**: submission, accept, reject, expiry, and every brief served (R12).

### VehicleDetails

| Field | Type | Rules |
|---|---|---|
| tenant_id, asset_id | UUID | unique per asset |
| registration_enc, registration_last4, registration_blind_index | bytes/text | encrypted |
| registration_state_code | char(2) null | the only registration-derived value shared with the assistant |
| fuel_type | enum `petrol`, `diesel`, `cng`, `electric`, `hybrid`, `other` | |
| variant, manufacture_year | text null, int null | |
| odometer_km | int null | owner-entered; dated by `odometer_date` |
| insurance_policy_id | UUID null | F16, no foreign key until it exists |

### PropertyDetails

| Field | Type | Rules |
|---|---|---|
| tenant_id, asset_id | UUID | unique per asset |
| property_type | enum `flat`, `house`, `plot`, `commercial`, `agricultural`, `other` | |
| address_sealed | bytes | sealed text; city and locality are separate plain columns for valuation and filters |
| city, locality, pin_code | text | plain, used in the research brief |
| area_sqft | NUMERIC(12,2) null | |
| insurance_policy_id | UUID null | F16 |

F22 adds its own tables keyed by `asset_id`. It never creates a second property record (FR-017).

### AssetExpiry (append-only history)

| Field | Type | Rules |
|---|---|---|
| tenant_id, asset_id | UUID | |
| kind | enum `insurance`, `pollution`, `registration`, `fitness`, `other` | vehicle-focused; `other` allowed for property |
| due_date | date | |
| reminder_lead_days | int null | default 15 |
| supersedes_id | UUID null → AssetExpiry | a renewal adds a row and supersedes the old |
| document_id | UUID null | the certificate (also linked in the vault) |

Current = a row no other row supersedes. **Audit**: create, renew.

### AssetDisposal

| Field | Type | Rules |
|---|---|---|
| tenant_id, asset_id | UUID | unique per asset |
| type | enum `sold`, `gifted`, `written_off`, `returned`, `replaced` | |
| disposal_date | date | not before the purchase date |
| state | enum `pending_proceeds`, `completed`, `reversed` | |
| proceeds | NUMERIC(19,4) null | sold: required when completed; returned: the refund |
| proceeds_entry_id, proceeds_line_id | UUID null | the receipt linked |
| recipient_person_id, recipient_text | UUID null, text null | gifted |
| replacement_asset_id | UUID null | replaced |
| carried_value | NUMERIC(19,4) null | snapshot; null if value was unknown at disposal (gain then unknown) |
| carried_value_method, carried_value_date | enum, date null | the valuation or estimate used |
| ledger_result | NUMERIC(19,4) | proceeds − cost; the ledger fact |
| gain_loss | NUMERIC(19,4) null | proceeds − carried_value; null when carried value unknown |
| closing_entry_id, reclass_entry_id | UUID null | postings |
| insurance_claim_note | text null | link to F16 later |

**Audit**: record, complete, reverse.

### AssetSuggestion

| Field | Type | Rules |
|---|---|---|
| tenant_id, line_id | UUID | unique per (`tenant_id`, `line_id`) |
| entry_id | UUID | |
| amount, entry_date, merchant_text | NUMERIC(19,4), date, text | copied for display |
| reason | enum `category`, `merchant`, `category_and_merchant` | |
| state | enum `open`, `accepted`, `dismissed`, `stale` | `stale` when the line is capitalised elsewhere or reversed |
| asset_id | UUID null | set on accept |
| decided_at | timestamp null | |

Transitions: `open → accepted | dismissed | stale`; `dismissed` is terminal for suggestions (manual
registration stays possible). **Audit**: accept, dismiss.

### AssetSettings (one row per tenant)

| Field | Type | Rules |
|---|---|---|
| capitalisation_threshold | NUMERIC(19,4) | default 10000.0000, `> 0` |
| durable_category_ids | UUID[] | defaults resolved from template_ref at first use |
| warranty_lead_days | int | 30 |
| amc_lead_days | int | 15 |
| expiry_lead_days | int | 15 |
| expiring_window_days | int | 60 |
| valuation_stale_months | int | 12 |

### DepreciationOverride

| Field | Type | Rules |
|---|---|---|
| tenant_id, category | | unique together; category not `property` |
| rate_pct | NUMERIC(7,4) | `0 ≤ x < 100` |

**Audit**: change.

---

## Ledger module additions (`pfm.ledger`)

New system accounts: `SYS-ASSETS` (asset, parent of per-asset accounts), `SYS-ASSETS-PENDING`
("Assets awaiting registration", asset; R6, Provisional) and `SYS-ASSET-DISPOSAL` ("Asset
disposals", equity, labelled "not income or spending"). No new entry kind and no schema change: the
postings use `reclassification`, `opening_balance`, `adjustment` and `reversal`.

## Documents module additions

Link targets registered by `assets` in its `apps.py`: `asset`, `asset_cover`, `asset_claim`. Roles in
the link locator: `invoice`, `warranty_card`, `policy`, `certificate`, `valuation_report`, `other`.

## Relationships

```text
Asset 1─* AssetHoldingVersion 1─* AssetHoldingShare ─▶ Person
Asset 1─* AssetPurchaseLink ─▶ ledger line / entry (UUIDs)
Asset 1─* AssetCostComponent        Asset 1─* AssetFunding
Asset 1─* AssetCover 1─* AmcVisit   AssetCover 1─* AssetCoverPayment
Asset 1─* AssetClaim 1─* AssetClaimEvent
Asset 1─* AssetValuation ◀─ AssetValuationProposal
Asset 0..1─ VehicleDetails | PropertyDetails;  Asset 1─* AssetExpiry
Asset 0..1─ AssetDisposal;  Asset ─ ledger account (capitalised only)
AssetSuggestion ─▶ ledger line (unique)
```

## Posting templates used (one per accounting event, in `ledger.domain`)

| Event | Template | Lines |
|---|---|---|
| Capitalise an expense line | `reclassification` | Dr asset account; Cr the line's expense account |
| Capitalise a loan disbursal | `reclassification` (system exception) | Dr asset account; Cr `SYS-ASSETS-PENDING` |
| Opening asset | `opening_balance` | Dr asset account; Cr Opening balance equity |
| Sale proceeds not income | `reclassification` | Dr the receipt's income account; Cr asset account (proceeds) |
| Close remaining cost | `adjustment` | cost − proceeds: loss Dr `SYS-ASSET-DISPOSAL`, gain Cr; always Cr asset account for the remainder |
| Return of an asset | `reversal` of the registration entry | automatic F01 reversal |

## Derived read models (computed, never stored)

- `cost(asset)`, `my_cost(asset, basis, D)` from links and shares.
- `current_value(asset, D)`: value, method, source, value_date, stale flag, or unknown with reason.
- `coverage(asset, D)`: status, chain text, next expiry.
- `visits(cover)`: used, remaining, extra.
- `capitalisable_remaining(line)`.
- `values(as_of, basis)` for F07: per asset value or unknown, cost, revaluation (value − cost).
- `reminders.upcoming(from, to)` for F10.
