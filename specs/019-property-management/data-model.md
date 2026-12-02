# Data Model: Property Management (F22)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Conventions are those of F01 ([../001-ledger-core/data-model.md](../001-ledger-core/data-model.md)):

- UUID v7 ids; `tenant_id UUID NOT NULL` with an RLS policy on every table; `created_at` and
  `created_by` on every table.
- **Append-only** tables reject `UPDATE` and `DELETE` by trigger. **Versioned** tables hold
  effective-dated rows; a change inserts a new row.
- Money `NUMERIC(19,4)`; percentages `NUMERIC(9,6)`; meter units `NUMERIC(14,4)`; unit rates
  `NUMERIC(12,4)`. Every money column has a `currency` (ISO 4217, default `INR`).
- Every change listed under "Audit" writes an audit record in the same transaction.
- References into other modules (F15 asset, F10 obligation, F09 document, F01 entry and account,
  Person) are UUID columns **without database foreign keys**; integrity is kept through each module's
  application port.
- **No table stores a balance, status derived from payments, ageing, P&L or yield.** Those are computed
  on read (research R3, R6).

Identifiers (phone, PAN, ID number, UPI ID, bank account number, email) use the encrypted-field
pattern of F02: `*_ciphertext`, `*_last4` (or masked form) and, where lookup is needed, `*_blind`
(HMAC-SHA256 with a per-tenant key).

---

## Shared reference data (not tenant-owned)

- Category template v3 adds the property nodes listed in research R5.
- `reference/property_types_v1.json`: house, flat, shop, office, plot, building, room, parking.
- `reference/meter_utilities_v1.json`: electricity, water, gas, other.

---

## Properties and units

### ManagedProperty (`managed_property`)

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| asset_id | UUID | the F15 property; `UNIQUE (tenant_id, asset_id)` (SC-006) |
| use | enum `self_occupied`, `let_out`, `partly_let`, `vacant` | `let_out` and `partly_let` computed as a hint from units, stored as the owner's choice |
| person_in_charge_id | UUID | Person; the owner by default |
| contact_for_tenants | jsonb null | name and contact the person in charge chooses to show (FR-028) |
| settings | jsonb | rent_overdue_grace_days (default 5), agreement_end_reminder_days (45) |
| created_at, created_by | | |

Audit: enable, change of use, person in charge, settings.

### PropertyShareSet (`property_share_set`) — versioned, append-only

| Field | Type | Rules |
|---|---|---|
| id, property_id | UUID | |
| kind | enum `income`, `expense` | two independent sets |
| effective_from | date | |
| shares | jsonb | `[{person_id, percent}]`, sum exactly 100; defaults to F15 legal shares when no row exists |
| reason | text | |

Constraint: `UNIQUE (property_id, kind, effective_from)`. The set in force at a date is the latest
`effective_from <= date`.

### Unit (`unit`)

| Field | Type | Rules |
|---|---|---|
| id, property_id | UUID | |
| name | text | unique per property |
| type | text | from `property_types_v1` |
| area_sqft | numeric(10,2) null | null = unknown; serialised as a decimal string |
| asking_rent | numeric(19,4) null | used for vacancy loss (OQ-2); null = unknown |
| status | enum `active`, `retired` | occupancy is computed from tenancies, not stored |

---

## Tenants and tenancies

### Renter (`tenant_party`)

The person renting a unit. The table is `tenant_party` because "tenant" elsewhere in the platform means
the household (`tenant_id`). In specs and screens the renter is "the tenant"; in code and this data model
use `tenant_party` or "renter".

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| person_id | UUID | F01 Person |
| phone_ciphertext, phone_last4 | | |
| pan_ciphertext, pan_last4 | | |
| id_number_ciphertext, id_number_last4 | | |
| upi_vpa_ciphertext, upi_vpa_blind | | used for rent matching (R4); may be several (child table `tenant_vpa`) |
| email_ciphertext | bytea null | for portal enrolment and notices |

### Tenancy (`tenancy`)

| Field | Type | Rules |
|---|---|---|
| id, unit_id | UUID | |
| primary_tenant_id | UUID → tenant_party | |
| co_tenant_names | text[] | names only (OQ-10) |
| start_date, end_date | date | `end_date` null = open-ended; move-out sets `moved_out_on` |
| moved_out_on | date null | |
| collection_account_id | UUID | F02 account the rent is paid into |
| collecting_person_id | UUID | |
| inclusions | text[] | `utilities`, `maintenance`, … |
| lock_in_months, notice_days | int | |
| agreement_document_ids | UUID[] | F09 documents |
| status | enum `upcoming`, `active`, `notice`, `closed` | `closed` only through move-out settlement |
| shared | bool | permits an overlapping tenancy on the same unit |

**Constraints**

- A generated column `occupancy_range = daterange(start_date, coalesce(moved_out_on, end_date) + 1,
  '[)')` (an open-ended tenancy has an unbounded upper end). Exclusion constraint
  `EXCLUDE USING gist (unit_id WITH =, occupancy_range WITH &&) WHERE (shared = false)` using
  `btree_gist`: two non-shared tenancies on one unit cannot overlap, closed ones included, because they
  keep their real range. A shared tenancy is outside the constraint; the application refuses a
  non-shared tenancy that overlaps a shared one unless the owner marks it shared (edge case "shared
  tenancy"). The move-out date narrows the range when the tenancy closes.
- A tenancy cannot be closed while a deposit balance or an open settlement exists.

### TenancyTerm (`tenancy_term`) — versioned, append-only

| Field | Type | Rules |
|---|---|---|
| id, tenancy_id | UUID | |
| effective_from | date | |
| base_rent | numeric(19,4) | the contract rent at that date |
| due_day | smallint | 1–28 |
| escalation_kind | enum `none`, `percent`, `amount` | |
| escalation_value | numeric(19,6) null | percent or amount |
| escalation_interval_months | smallint null | |
| escalation_anchor | date null | explicit date of first escalation (edge case) |
| rent_grace_days | smallint null | overrides the property setting |
| reason | text | |

### SecurityDeposit / DepositEvent (`deposit_event`) — append-only

| Field | Type | Rules |
|---|---|---|
| id, tenancy_id | UUID | |
| kind | enum `received`, `deduction`, `refund`, `applied_to_arrears`, `shortfall_receivable` | |
| amount | numeric(19,4) > 0 | |
| link_type, link_id | text, UUID null | the cost, ticket, bill or arrears item a deduction recovers |
| entry_id | UUID null | F01 posted entry |
| occurred_on | date | |
| note | text null | |

The deposit **balance** is the ledger balance of the tenancy's deposit sub-account, never stored.
Invariant (domain and test): at settlement, received − Σdeductions − Σapplied − refund = 0, else a
`shortfall_receivable` equals the excess.

### MoveOut (`move_out`)

| Field | Type | Rules |
|---|---|---|
| id, tenancy_id | UUID | one per tenancy |
| moved_out_on | date | |
| inspection_notes | text | |
| photo_document_ids | UUID[] | |
| status | enum `draft`, `settled` | `settled` is one atomic transaction (R4) |
| refund_obligation_id | UUID null | F10 obligation when the refund is unpaid |

### LateFeeRule (`late_fee_rule`) — versioned, append-only

| Field | Type | Rules |
|---|---|---|
| id, tenancy_id | UUID | |
| covers | text[] | `rent`, `utilities`, `other` |
| grace_days | smallint | |
| basis | enum `fixed`, `per_day`, `percent_of_overdue` | |
| value | numeric(19,6) | amount or percent |
| cap | numeric(19,4) null | |
| applies_from | date | the fee never applies to periods before this |
| active | bool | `false` row ends the rule |

### TenancyNotificationSetting (`tenancy_notification_setting`) — versioned, append-only

| Field | Type | Rules |
|---|---|---|
| id, tenancy_id | UUID | |
| schedule | jsonb | set by the person in charge: `{bill_issued: bool, due_soon_days: [int], overdue_days: [int], receipt: bool}` (FR-027) |
| include_amounts | bool | default false: minimal content (OQ-5) |
| set_by | UUID | audit |

### TenantChannelPreference (`tenant_channel_preference`) — versioned, append-only

| Field | Type | Rules |
|---|---|---|
| id, guest_principal_id | UUID | |
| channel | enum `in_app`, `email`, `whatsapp`, `sms` | `in_app` is always on; the others are off until enabled and verified (Principle X) |
| alert_type | enum `bill_issued`, `due_soon`, `overdue`, `receipt`, `proof_flagged` | enabled per alert type |
| enabled | bool | |
| verified_at | timestamptz null | email is verified at enrolment; others need their own verification |

### TenancyPaymentMethod (`tenancy_payment_method`) — versioned, append-only

| Field | Type | Rules |
|---|---|---|
| id, tenancy_id | UUID | |
| kind | enum `bank_account`, `upi_id`, `upi_qr`, `other` | |
| details_ciphertext | bytea | account number, IFSC, UPI ID or text; encrypted (R10, plan threat table) |
| display_label | text | non-secret label |
| qr_document_id | UUID null | F09 image for `upi_qr` |
| active | bool | |
| set_by | UUID | audit |

---

## Rent

### RentDue (`rent_due`)

| Field | Type | Rules |
|---|---|---|
| id, tenancy_id | UUID | |
| period | date | first day of the rent month; `UNIQUE (tenancy_id, period)` |
| due_date | date | |
| amount | numeric(19,4) | from the term in force and escalation (R3) |
| basis | enum `contract`, `escalated`, `adjusted` | |
| adjustment_reason | text null | |

### RentAdjustment (`rent_adjustment`) — append-only

| Field | Type | Rules |
|---|---|---|
| id, rent_due_id | UUID | |
| new_amount | numeric(19,4) | waiver sets 0 |
| reason | text | required |

### PaymentAllocation (`payment_allocation`) — append-only

| Field | Type | Rules |
|---|---|---|
| id, tenancy_id | UUID | |
| entry_id, line_id | UUID | the posted credit that was matched |
| item_type | enum `rent_due`, `bill_line`, `advance`, `deposit`, `late_fee` | |
| item_id | UUID null | |
| amount | numeric(19,4) | allocations of one credit sum to at most its amount |
| payer_name | text null | when someone other than the tenant paid |
| matched_by | enum `auto`, `owner`, `manager` | |
| status | enum `active`, `reversed` | reversal inserts a mirror row |
| proof_id | UUID null | |

Computed on read: rent status (`received` when Σ active allocations = amount, `partly_received`,
`overdue` after due date + grace, `paid_in_advance`), arrears and ageing buckets.

---

## Tenant bills and utilities

### Meter (`meter`)

| Field | Type | Rules |
|---|---|---|
| id, property_id | UUID | |
| unit_id | UUID null | null = main meter |
| kind | enum `main`, `sub` | |
| utility | text | from `meter_utilities_v1` |
| identifier_ciphertext, identifier_last4 | | consumer number |
| allocation | jsonb null | for shared meters: `{basis: units|area|occupants|fixed, parts: [{unit_id, weight}]}` |
| active | bool | |

### MeterReading (`meter_reading`) — append-only

| Field | Type | Rules |
|---|---|---|
| id, meter_id | UUID | |
| reading_date | date | |
| value | numeric(14,4) | refused if lower than the previous reading unless a `meter_change` exists |
| photo_document_id | UUID null | |
| recorded_by | UUID | principal (owner, manager) |
| supersedes_id | UUID null | a correction supersedes, never edits |

`meter_change` (append-only): `meter_id, changed_on, old_closing, new_opening, reason`.

### TenantBill (`tenant_bill`)

| Field | Type | Rules |
|---|---|---|
| id, tenancy_id | UUID | |
| number | text | gap-free per tenant and financial year; quoted as payment reference (FR-028) |
| period | date | |
| status | enum `draft`, `issued`, `void` | paid state is computed from allocations |
| total | numeric(19,4) | equals Σ lines, enforced by check at issue |
| due_date | date | |
| issued_at | timestamptz null | |
| receipt_document_id | UUID null | detailed receipt PDF when settled |

### TenantBillLine (`tenant_bill_line`) — immutable once the bill is issued

| Field | Type | Rules |
|---|---|---|
| id, bill_id | UUID | |
| kind | enum `rent`, `utility`, `reimbursement`, `late_fee`, `other`, `adjustment` | |
| description | text | |
| amount | numeric(19,4) | |
| source_type, source_id | text, UUID | rent_due, meter billing run, ticket, late_fee_rule version, … |
| computation | jsonb null | utility: `{opening, closing, units, rate, allocation, source_bill_id, estimated}`; late fee: the formula inputs |
| entry_id | UUID null | the receivable posting for recharges (R2) |

### UtilityBillingRun (`utility_billing_run`) — append-only

Links a main bill (F10 occurrence), rate used (`rate`, `rate_source`: `derived|flat`), period and the
per-tenancy lines created, so the derivation is reproducible (R9).

### PaymentProof (`payment_proof`)

| Field | Type | Rules |
|---|---|---|
| id, bill_id | UUID | |
| document_id | UUID | F09 image or PDF; `sha256` unique per bill to detect duplicates |
| claimed_amount, claimed_date | numeric(19,4), date | tenant entered |
| reference_blind | bytea null | UPI reference, for duplicate detection |
| status | enum `pending`, `matched`, `confirmed_inferred`, `flagged`, `duplicate` | `matched` only through a posted credit |
| uploaded_by | UUID | guest principal |
| flagged_at | timestamptz null | set 7 days after upload when unmatched |
| confirmed_by | UUID null | person in charge |

State transitions: `pending → matched | confirmed_inferred | flagged | duplicate`; `flagged →
matched | confirmed_inferred`. A proof never moves a bill to paid by itself.

---

## Obligations, tickets, staff, vendors

### PropertyObligationLink (`property_obligation_link`)

| Field | Type | Rules |
|---|---|---|
| id, property_id | UUID | |
| unit_id | UUID null | |
| obligation_id | UUID | the F10 obligation |
| kind | enum `property_tax`, `society`, `utility`, `insurance`, `other` | |
| payer | enum `owner`, `tenant`, `co_owner` | tenant-paid items are tracked only for dues (FR-011) |
| recharge_to_tenant | bool | owner-paid and recharged: posts recovery (R2) |

### Ticket (`ticket`)

| Field | Type | Rules |
|---|---|---|
| id, property_id, unit_id | UUID | |
| issue | text | |
| reporter_person_id | UUID null | |
| reported_on | date | |
| priority | enum `low`, `normal`, `high`, `urgent` | |
| status | enum `open`, `approved`, `in_progress`, `done`, `cancelled` | transitions below |
| vendor_id | UUID null | |
| cost_bearer | enum `owner`, `tenant` | |
| photo_document_ids | UUID[] | |

`ticket_quote` (`ticket_id`, `vendor_id`, `amount`, `document_id`, `approved` bool, `approved_by`) and
`ticket_invoice` (`ticket_id`, `amount`, `document_id`, `payment_entry_id`, `matched_difference`).

State transitions: `open → approved → in_progress → done`; `open|approved|in_progress → cancelled`.
Each transition is dated and audited. `done` requires an invoice or a note why none. A tenant-borne cost
the owner paid creates a billed reimbursement line (R2); an owner-borne cost is a repairs expense with
the property tag.

### Vendor (`vendor`)

`name`, `services text[]`, `contact_ciphertext`, `contact_last4`, `identity_document_ids`, `active`.
Payment history and tickets are queries, not stored.

### Staff (`staff_member`) and assignment

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| name, role | text | |
| contact_ciphertext, id_ciphertext, id_last4 | | masked |
| pay_amount | numeric(19,4) | |
| pay_frequency | enum `monthly`, `per_visit` | |
| pay_day | smallint null | |
| pay_method | text | |
| pay_obligation_id | UUID null | F10 recurring obligation |
| status | enum `active`, `ended` | |

`staff_assignment` (`staff_id`, `property_id`, `share_percent`, `effective_from`) versioned;
shares of one staff member sum to 100 at any date. `staff_advance` (`staff_id`, `amount`, `paid_on`,
`entry_id`, `recovery_plan` jsonb); recoveries reduce the receivable through allocations in
`staff_advance_recovery` (append-only).

---

## Access

### PropertyGrant (`property_grant`) — versioned, append-only

| Field | Type | Rules |
|---|---|---|
| id | UUID | |
| principal_type, principal_id | enum `guest`, `member`; UUID | |
| role | enum `co_owner`, `property_manager`, `tenant` | owner is the household owner, not a grant |
| property_id | UUID | |
| unit_id, tenancy_id | UUID null | tenants require `tenancy_id` |
| areas | jsonb | `[{area, level}]`, `level` in `read`, `write`; closed set of areas (R11) |
| expires_on | date null | |
| status | enum `invited`, `active`, `expired`, `revoked` | |
| granted_by | UUID | a manager's grants cannot exceed their own areas |
| version, supersedes_id | | |

### GuestPrincipal (`guest_principal`, in `identity`)

`person_id`, `email_ciphertext`, `email_blind`, `status` (`invited`, `active`, `disabled`),
`enrolled_at`, `last_seen_at`. Credentials (passkey, TOTP) are stored by allauth.

### PendingEntry (`pending_property_entry`)

Co-owner and manager writes: `area`, `payload jsonb`, `submitted_by`, `status` (`pending`, `confirmed`,
`rejected`), `status_fact` = `Inferred` until confirmed (FR-022). Posts nothing until confirmed.

---

## State transitions summary

- **Tenancy**: `upcoming → active → notice → closed`; `active|notice → closed` only by settled move-out.
- **MoveOut**: `draft → settled` (atomic).
- **TenantBill**: `draft → issued → void`; lines immutable after issue; paid state computed.
- **PaymentProof**: see above.
- **Ticket**: see above.
- **PropertyGrant**: `invited → active → expired|revoked`; `invited → revoked`.

## Posting templates (ledger, one per event)

`rent_receipt`, `advance_rent_received`, `advance_rent_release`, `deposit_received`,
`deposit_settlement`, `recharge_billed`, `recharge_received`, `late_fee_received`, `staff_advance`,
`staff_advance_recovery`. Each takes the property (and unit) tag and balances per currency. Debits and
credits are listed in research R2.

## Audit

Every tenancy create or change, term version, match and reversal, deposit event, move-out settlement,
late-fee rule change and waiver, bill issue and void, meter reading and change, payment proof status
change, ticket transition, staff payment and advance, share-set change, grant create, change, revoke and
expiry, payment-method change, guest login, and every portal view (each one, never sampled)
writes an audit record with the actor's identity. Notification-setting and channel-preference changes
are audited too.

## Relationships

```text
Tenant(household) 1─* ManagedProperty *─1 Asset (F15)
ManagedProperty 1─* Unit 1─* Tenancy *─1 TenantParty
Tenancy 1─* TenancyTerm, RentDue, TenantBill 1─* TenantBillLine, DepositEvent, LateFeeRule, PaymentMethod
RentDue/BillLine *─* LedgerEntry via PaymentAllocation
ManagedProperty 1─* Meter 1─* MeterReading; PropertyGrant *─1 (GuestPrincipal | Person)
ManagedProperty 1─* PropertyObligationLink *─1 Obligation (F10); Ticket *─1 Vendor; StaffMember *─* ManagedProperty
```
