# Research: Property Management (F22)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each decision follows the format Decision / Rationale / Alternatives considered. F01's decisions
(`specs/001-ledger-core/research.md`, R1–R17), F02's (R1–R18) and F09's (R1–…) still apply. Versions,
tooling, tenancy, audit, idempotency, re-authentication, fact status, dates and the frontend stack are
not repeated here.

**Naming**: the spec directory is `019-property-management`; the feature is F22 in the catalogue and the
code lives in a new `pfm.properties` module. Open questions OQ-1 to OQ-15 are in the plan; the owner accepted every default on 2 Dec 2026 (OQ-14 as an interim rule).

## R1. Module placement and the F15 property record

- **Decision**: A new module `pfm.properties`. A `managed_property` row holds `asset_id` (the F15 record)
  with management settings only: use (self-occupied, let out, partly let out, vacant), person in
  charge, per-tenant settings. Cost, holders, legal shares, valuations and disposal stay in F15 and are
  read through the `assets.application` port (`get_property`, `list_valuations`, holders and shares at a
  date, and a `PropertyDisposalRequested` event). Enabling management on an asset creates one
  `managed_property` (unique on `asset_id`); the UI offers "add property" by creating the F15 asset first
  through the asset port, so no second property record exists (SC-006). Units and everything below
  attach to `managed_property`.
- **Rationale**: Principle I (one home per fact) and the F15 spec's own boundary ("tenants, rent … are
  F22"). A thin management row is the smallest design.
- **Alternatives considered**: extending F15's table with management columns (couples two bounded
  contexts and bloats the asset module); a separate property table with a copy of the F15 fields
  (duplicates facts, breaks SC-006).

## R2. Posting templates and the cash basis

- **Decision**: One named template per accounting event, in `ledger.domain.templates`, each taking
  the property tag and a person where relevant (R5):

  Each row is one posting template. "Account" means the F02 account that received or paid the money.
  Every income or expense line carries the property tag.

  | Template | Debit | Credit |
  |---|---|---|
  | `rent_receipt` (matched credit, reclassified) | Account | `Rental income` |
  | `advance_rent_received` (amount beyond the current dues) | Account | `Rent received in advance` (liability, per tenancy) |
  | `advance_rent_release` (nightly, when the month arrives) | `Rent received in advance` | `Rental income` |
  | `deposit_received` | Account | `Security deposits held` (per-tenancy sub-account) |
  | `recharge_billed` (utility, reimbursement; at bill issue) | `Receivable from persons` (tenant) | the owner's expense category, as a recovery line |
  | `recharge_received` | Account | `Receivable from persons` (tenant) |
  | `late_fee_received` | Account | `Late fee income` |
  | `deposit_settlement`, one entry with these lines: | | |
  | – deposit released | `Security deposits held` (full held amount) | |
  | – deduction recovering a cost | | the matching expense recovery line |
  | – deduction for unpaid rent (arrears applied) | | `Rental income` (rent is income when received, and applying the deposit is the receipt) |
  | – deduction for an unpaid recharge | | `Receivable from persons` (tenant), clearing it |
  | – refund paid | | Account (refund account) |
  | – deductions exceeding the deposit (shortfall) | `Receivable from persons` (tenant) | the credit line of the deduction it covers |
  | `staff_advance` | `Receivable from persons` (staff) | Account |
  | `staff_advance_recovery` (part of pay withheld) | the pay expense (gross) is debited by the pay entry; this template debits nothing new: | `Receivable from persons` (staff) is credited and the paid-out amount is reduced by the same sum, so debits equal credits |

  An unpaid refund creates an F10 obligation and posts only when paid. An agreed lock-in penalty (spec
  edge case) is a tenant bill line of kind `other` (source `lock_in_penalty`) or a move-out deduction
  line, recognised as income when received through `rent_receipt`'s counterpart `late_fee_received`
  (category "Other property income").

  **Expected rent and tenant bills are not ledger entries.** They are plan and record tables
  (`rent_due`, `tenant_bill`). The ledger sees rent only when a posted credit is matched to it, so
  "rent is received only when matched" (FR-006) is true by construction. Billed recharges **are**
  posted at issue (a receivable offsetting an expense already booked) because they are facts about
  money the tenant owes against a cost the owner has borne.
- **Rationale**: Principle II (every event has one template; no invented transactions) and the spec
  rule that rent is received only when matched. Cash-basis rent keeps arrears out of income, matching
  how Indian individuals report house-property income.
- **Alternatives considered**: accrual accounting with a rent receivable (counts income that may never
  arrive and conflicts with FR-006); posting every bill line on issue (would double count rent when the
  credit arrives).

## R3. Rent schedule, escalation and advance rent

- **Decision**: `rent_due` rows (one per tenancy and period, unique) are generated by a pure domain
  function `build_schedule(tenancy, escalation, through_date)` and extended by a nightly task to 12
  months ahead (the forecast reads them through the port, so extension needs no owner action). Each row
  stores amount, due date, `basis` (`contract`, `escalated`, `adjusted`), `adjustment_reason`, and
  status is **computed** from matched receipts and today (`expected`, `received`, `partly_received`,
  `overdue`, `waived`, `paid_in_advance`). Escalation: percentage or fixed amount, interval in months,
  and an explicit anchor date (edge case: escalation on a date other than the anniversary). Escalation
  rounds to whole paise `ROUND_HALF_UP` at the rent figure (25,000 × 1.05 = 26,250.00). A waiver or
  reduction is a new append-only `rent_adjustment` with a reason; it changes the due amount from its
  effective period only. Changing terms mid-tenancy creates a new `tenancy_term` version (effective-
  dated, append-only); past rows are not rewritten.
- **Rationale**: Deterministic, testable from the spec's 25,000 → 26,250 example. Computing status on
  read avoids stored values that can drift (Principle I).
- **Alternatives considered**: stored status columns updated by jobs (drift risk); generating the whole
  tenancy at once (hundreds of rows to rewrite when terms change).

## R4. Matching, allocation and atomic settlement

- **Decision**: A pure `allocate_payment(payment, open_items)` applies a received amount oldest
  first across a tenancy's open items in this order: arrears (oldest due date first), then the current
  period; within one period the order is recharges, late fees, then rent (configurable per tenancy, default
  as stated) — the only ordering the spec fixes is "oldest unpaid month first". Surplus becomes advance
  rent. Candidate detection: a `EntriesPosted` subscriber looks at new credit lines to accounts that are
  collection accounts of an active tenancy and proposes matches using the tenant's VPA blind index
  (when the narration contains the VPA), payer name, amount and date proximity. **Auto-match only
  when exactly one tenancy is a candidate and the amount equals a due amount or a bill total**; all
  else is a proposal for the owner (as F02 transfer matching). Matching a credit calls F01
  reclassification with the templates in R2 inside one transaction that also writes `rent_receipt`
  allocation rows and the audit record; if any step fails nothing is left behind. Reversing a match
  reverses the allocation rows and the reclassification. Move-out settlement (R2) is one transaction
  that posts the settlement entries, closes the deposit and the tenancy, vacates the unit and creates
  the F10 obligation for an unpaid refund.
- **Rationale**: Principle II (atomic, provable), Principle VI (proposals wait for the owner except the
  narrow, reviewable auto-rule), consistency with F02's matching conventions.
- **Alternatives considered**: auto-match on narration text alone (VPAs can be shared); manual matching
  only (violates the ease-of-use targets).

## R5. Property as a tag, responsibility shares and categories

- **Decision**: Every ledger line that belongs to a property carries a **property tag** through F01's
  entry-tag mechanism (`target_type = property`, with an optional `unit_id` tag), set when a match,
  obligation payment, ticket payment or staff payment posts. Categories (new nodes in
  `category_template_v3.json`): income — Rental income, Late fee income, Other property income;
  expenses — Property tax, Society and maintenance, Property utilities, Repairs and maintenance, Property
  staff, Property insurance, Property management fees, Recoveries (contra, per expense node). The
  starter tree is shared reference data, versioned separately. Income and expense responsibility shares
  are two effective-dated, append-only share sets per property (`property_share_set`, kind `income` or
  `expense`), defaulting to F15's legal holder shares. Per-share views allocate each line with the F02
  largest-remainder allocator (`pfm.common.allocation`), so per-person figures sum to the whole to the
  paisa. Staff costs spanning several properties split by the owner-set shares at the time of payment.
- **Rationale**: the property P&L is a view over the categorised ledger (Principles I, IV). The tag
  dimension avoids category explosion per property.
- **Alternatives considered**: one ledger account per property and per category (account explosion,
  hard to re-share); storing P&L rows (copies of facts).

## R6. P&L, NOI, yield, arrears and vacancy on read

- **Decision**: A pure domain `compute_pnl(lines, period, shares, value, cost, loan_interest, vacancy)`
  returns rental income, expenses by type (net of recoveries), NOI, loan interest below NOI (principal
  excluded, from the F05 port filtered to the property's loan), gross yield (rent ÷ value), net yield
  (NOI ÷ value) and the same on cost. Yield is `Unknown` when the value is unknown (FR-016); cost-based
  yields still show. The valuation's source and date are returned with the result. Rounding:
  percentages to 2 decimals `ROUND_HALF_UP` at display only. Spec check: rent 3,00,000; expenses 88,000;
  NOI 2,12,000; value 80,00,000 → gross 3.75%, net 2.65%; after interest 32,000. Periods default to the
  Indian financial year (F01 R15). Arrears ageing buckets 0–30, 31–60, 61–90, over 90 days from due date;
  all computed from `rent_due` and allocations. **Vacancy loss** = vacant days of each unit × daily
  asking rent (OQ-2) and is informational only: never posted, shown as Unknown without a rent basis.
  Drill-down returns the underlying line ids and ledger entry links.
- **Rationale**: SC-003 hand-computation match, Principle I (nothing stored twice).
- **Alternatives considered**: materialised monthly P&L tables (stale after back-dated postings; needs
  invalidation logic); including principal in NOI (violates the spec).

## R7. Deposits, advance rent and tenant liabilities

- **Decision**: Each tenancy has a `deposit_account` (a sub-account of `Security deposits held`) created
  with the tenancy, so the liability per tenant is a ledger balance, never a stored field. Deposit
  events (`received`, `deduction`, `refund`, `applied_to_arrears`, `forfeit`) are an append-only
  `deposit_event` table linked to ledger entries. Settlement is validated in the domain: deductions plus
  refund must equal the held amount exactly; if deductions exceed the deposit, the remainder posts to a
  receivable from the tenant (spec edge case). A refund not yet paid creates an F10 obligation payable
  to the tenant and the amount is shown as owed. Deposit received in cash goes to an F02 cash wallet.
  Advance rent uses `Rent received in advance` per tenancy and is released month by month by the
  nightly job.
- **Rationale**: SC-002 (never income; clears exactly), Principle II.
- **Alternatives considered**: a single household-wide deposits account (cannot show per-tenant
  balances in the ledger); storing a deposit balance column (drift).

## R8. Late fees

- **Decision**: A `late_fee_rule` belongs to a tenancy (versioned, effective-dated, append-only). It
  defines the charges covered (rent, utilities, other), grace days, basis (`fixed`, `per_day`,
  `percent_of_overdue`), an optional cap and an `applies_from` date. A pure function
  `compute_late_fee(rule, overdue_items, as_of)` returns the fee and a human-readable computation. The
  nightly job adds an unposted fee line to the tenancy's **next bill** (never an immediate bill), once
  per overdue item per rule version (idempotent by key `(item, rule_version, period)`). The person in
  charge can waive a line with a reason (audited). No rule means the function is never called (edge
  case "no late-fee rule"). The fee is income when received (OQ-3); it is owed by the tenant until then
  but not posted.
- **Rationale**: FR-008a conditions and "separate line showing the computation".
- **Alternatives considered**: default late fee for everyone (contradicts the clarification); posting
  the fee as receivable on charge (accrual; see R2).

## R9. Meters, readings and utility billing

- **Decision**: `meter` (main or sub, property or unit, utility type, `allocation` for shared meters),
  `meter_reading` (append-only: value, date, photo document, recorded by) and `meter_change` (new
  meter with an opening reading, closing reading of the old one). A reading lower than the last is
  refused unless a meter change is recorded (spec edge case). Billing is a pure function
  `bill_utility(readings, rate_source, allocation)`:
  - units used = closing − opening (exact `NUMERIC(14,4)`);
  - rate = flat rate set by the person in charge, or derived from the linked main bill (an F10
    obligation occurrence with its read total): (bill total − owner-borne fixed charges) ÷ main-meter
    units, 4 decimals `ROUND_HALF_UP` (OQ-1);
  - amount = units × rate rounded to paise `ROUND_HALF_UP`: 180 × 8.0000 = 1,440.00;
  - shared meter without sub-meters: allocation by units, area, occupants or fixed percentages using
    the largest-remainder allocator, so the parts equal the total exactly.
  Each bill line stores readings, units, rate, allocation and the source bill id. If the main bill is
  missing, the line can be issued **estimated** (flagged) and the next bill corrects the difference as a
  separate adjustment line. Tenant-paid utilities (spec US5.3) are tracked as dues to check, not as owner
  spending.
- **Rationale**: SC-009; auditability of every utility number.
- **Alternatives considered**: free-text utility amounts (no provenance); storing the rate only (loses
  the derivation).

## R10. Guest principals (co-owners, property managers, tenants)

- **Decision**: `pfm.identity` gains `GuestPrincipal` (tenant_id, person_id, email, status) with
  authentication by an emailed one-time enrolment link, then passkey or TOTP (OQ-4), with sessions
  separate from member sessions and a distinct session cookie and CSRF scope. A guest has no
  `Membership`, so every F01/F02 endpoint rejects them by default. They can call only
  `/api/v1/portal/*`, whose views use a `GuestAuthentication` class and a `PortalPermission` that
  requires an active, unexpired `property_grant`. A household member appointed property manager keeps
  their member login (OQ-6). Revocation and expiry invalidate sessions on the next request.
  **Co-owner pending entries (OQ-14, interim default accepted 2 Dec 2026):** they are labelled Inferred, shown on the Access tab and in the co-owner's own view, and are not in the P&L; one function decides this so the final rule can change without a migration.
- **Rationale**: FR-021–FR-023 require outsiders to be confined to their grant. Keeping them out of
  `Membership` means no existing endpoint can leak data to them.
- **Alternatives considered**: giving tenants a restricted `Membership` role (every existing query
  would need role checks; one miss leaks household data); separate deployment for the portal (a service
  split with no measured need, Principle VII).

## R11. Access policy and grants

- **Decision**: `property_grant` rows: principal (guest or member person), role (`co_owner`,
  `property_manager`, `tenant`), property, optional unit or tenancy, `areas` (a JSON list of
  `{area, level}` where area is from a closed enum: `pnl`, `rent`, `costs`, `tickets`, `documents`,
  `tenancy`, `bills`, `meters`, `staff`, `vendors`, `grants`), expiry, status (`invited`, `active`,
  `expired`, `revoked`), granted_by. A pure `AccessPolicy.decide(principal, action, resource)` returns
  allow or deny; the default is deny; a manager may grant tenant access only within their own grant;
  tenant grants are scoped to one tenancy; co-owner writes are marked Inferred and kept as
  `pending_confirmation` property records until the owner confirms (they post nothing to household
  accounts). **Every view and every change** writes an audit record with the principal's identity
  (FR-020, FR-022). View records are compact (principal, grant, area, resource id, time) and are kept in
  the same append-only audit stream; they are never sampled or dropped. Volume is bounded by the small
  number of guests and by paging, not by omission. Grants are append-only
  versions; revocation writes a new version.
- **Rationale**: FR-022 and SC-008 need a single, testable decision point; default deny.
- **Alternatives considered**: Django permission groups (cannot express per-area, per-property and expiry
  without custom code anyway); row filters in each view (duplicated, easy to miss).

## R12. Reading agreements, invoices and proofs

- **Decision**: Reuse F09/F03 reader rules (F03 FR-009a–g): a built-in reader for the standard
  11-month rent agreement and common vendor invoices, deterministic assistant-built readers via the
  connector, and optional AI reading with the owner's own key. Results are suggestions: the tenancy
  form pre-fills and the owner confirms before saving. An invoice's total must equal its linked payment
  or the difference is shown. Payment proofs: the tenant enters amount, date and UPI reference on upload;
  an F03-style reader may suggest the same values (OQ-12). Duplicate detection by content hash and
  reference. A proof is a hint for matching, never proof of payment.
- **Rationale**: FR-003a, FR-026, Principle III.
- **Alternatives considered**: mandatory OCR (fragile on screenshots); trusting the proof (violates
  FR-026).

## R13. Tenant notifications

- **Decision**: F10 owns delivery, retries and logging. F22 asks it, through a new port
  `obligations.application.notify_external(recipient, template, params)`, to send to an **external
  recipient** (a guest principal's verified email, later WhatsApp and SMS). Triggers: bill issued, due
  soon, overdue, receipt, proof flagged. The schedule is a per-tenancy setting set by the person in
  charge (`tenancy_notification_setting`). Channels follow Principle X: in-app is always on; email is
  verified at enrolment; WhatsApp and SMS are off until the tenant enables and verifies them, each per
  alert type (`tenant_channel_preference`); a failure on one channel never blocks the others. Content is minimal and links back to the portal (OQ-5). Notifications contain only the
  tenant's own data and are logged in F10's delivery log. Staff and vendors are never recipients. F10
  currently notifies household members only, so this port is a dependency to add to the F10 plan.
- **Rationale**: Principle X channel rules; one delivery pipeline.
- **Alternatives considered**: F22 sending email itself (duplicates delivery, retry and logging logic).

## R14. Documents and PDFs

- **Decision**: Agreements, ID copies, photos, quotes, invoices, proofs, receipts and tenant bills are
  F09 documents linked through the link-target registry (`tenancy`, `ticket`, `bill`, `proof`, `staff`,
  `vendor`, `property`). ID copies are created sensitive. Rent receipts and detailed bill receipts are
  generated as PDFs from stored data by a domain-free renderer and stored in the vault with the
  `receipt` type; landlord PAN appears only if the owner chooses it for that receipt (FR-017).
  Receipt numbering is a gap-free per-tenant, per-financial-year sequence.
- **Rationale**: Principle III; F09 owns storage and sensitivity.
- **Alternatives considered**: ad hoc file storage in F22 (duplicates vault security).

## R15. Test strategy

- **Decision**: Test-first for the domain services with the spec's examples as seed cases (25,000 →
  26,250; deposit 75,000 − 11,500 = 63,500; 180 × 8.00 = 1,440; NOI 2,12,000 and the yields; tenant
  bill 27,040). Hypothesis properties: allocation never exceeds the payment and is oldest first; bill
  totals equal the sum of lines; per-share figures sum to the whole; escalation is monotone; deposit
  ledger balance is zero after any valid settlement; ageing buckets partition the overdue amount; a
  grant never widens access; no portal request reaches another tenancy. Integration tests on real
  PostgreSQL for the overlap exclusion constraint, RLS, append-only triggers, encryption and postings
  balance. Contract tests with schemathesis on both contracts. 100% line and branch coverage. All
  runs have explicit timeouts (constitution). Fixtures are synthetic under
  `tests/fixtures/anonymised/f22/`.
- **Rationale**: Principle IX.
- **Alternatives considered**: example tests only (miss allocation and ageing edge cases).

## R16. Frontend

- **Decision**: Owner screens under `/properties` (property list with occupancy and arrears; property
  page with tabs Units, Tenancies, Rent, Bills, Tickets, Staff, P&L, Access; arrears view; move-out
  wizard; meter readings and bill issue; vendor and staff directories) and the tenant and co-owner
  portal under `/portal`. All use the generated clients (one per contract). Money is displayed through
  the `Money` component; no arithmetic on `number`. The tenant page shows only the payment methods the
  tenancy has, with the bill number to quote; with none, it shows "Please contact your owner or property
  manager" and the chosen contact. Four new components (plan, Constitution Check XII), each with all
  states: default, loading, empty, error, disabled, focus.
- **Rationale**: Principles V, VIII, XII.
- **Alternatives considered**: a separate frontend app for tenants (second build and design drift).
