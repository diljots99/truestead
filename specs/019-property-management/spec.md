# Feature Specification: Property Management (Full)

**Feature Branch**: `019-property-management` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F22", drawn from `docs/requirements/feature-catalogue.md` (F22,
expanded 2026-11-28), `docs/requirements/requirements-register.md` and `.specify/memory/constitution.md`.

**Traces to**: R-030 (expected rental income), R-061 (full property management in the first version:
tenancies, rent, deposits, maintenance tickets, staff, vendors, utilities, property tax, and P&L and
yield per property), R-062 ("track property tax, bills (utilities, maintenance, society bills), and other
obligations everything"), R-060 (ownership and responsibility shares). Constitution Principles I and II
(primary), V, VI, X, XI; Scope of Records "Properties (full management)".

**Depends on**: F15 Asset register (the property record, cost and valuations), F01 Ledger, F02 Accounts
(collection accounts, holders and responsibility), F05 Loans (home loans), F09 Vault (agreements, photos,
invoices), F10 Obligations (property bills, rent due, reminders), F16 Insurance (property cover).
**Feeds**: F11 (expected rent), F14 (rental income per legal owner), F07/F17 (property income, expenses
and value).

## Overview

The owner manages properties — homes they live in, flats or rooms they rent out, shops, plots — end to
end. Each property (from the F15 register) can have units, tenancies with rent schedules, rent escalation
and security deposits, and rent collected by bank, UPI or cash. The system knows what rent is due, what
has been received, and what is in arrears. Property bills (property tax, society and maintenance charges,
utilities), maintenance tickets with photos and invoices, staff (maids, caretakers, guards) and vendors are
tracked per property. Each property shows its own profit and loss, net operating income and yield, split
by ownership and responsibility shares.

## Clarifications

### Session 2026-11-30

- Q: Should rent agreements, vendor invoices and staff pay records be read automatically or typed in? → A:
  As in F03: built-in readers for common formats (standard 11-month rent agreement, common vendor
  invoices), assistant-built deterministic readers for others through the connector, and optional AI
  reading with the owner's own key; read terms are suggestions the owner confirms before saving; manual
  entry always remains. Property tax and society bills stay with F10's readers.
- Q: Should co-owners outside the household get their own view of a shared property? → A: Yes, by owner
  invitation, limited to that property and to the areas the owner shares, each shared read-only or
  read-write as the owner chooses; write access lets them add entries directly (audited, Inferred until
  evidence confirms them, as in F01); access can expire and be revoked.
- Q: Should tenants be contacted or given access by the platform? → A: Yes. Tenants get their own page
  showing what they owe (rent, metered utilities, reimbursements and other charges) with detailed bills
  and receipts, and can upload payment screenshots used for reconciliation; they are notified by email,
  and by WhatsApp and SMS once those channels exist. Utilities are billed to each tenant from meter
  readings by units used. Access is role-based (owner, co-owner, property manager, tenant) and controlled
  by the person in charge of the property.
- Q: Should the tenant page show where to pay? → A: Yes, whatever payment methods the owner (or person in
  charge) sets up for the tenancy: bank details, UPI ID, UPI QR code image, and similar; if none is set
  up, the page asks the tenant to contact the owner or property manager.
- Q: Should a late fee be added when rent or a tenant bill is paid late? → A: Only if the owner or property
  manager sets it up for the tenancy, with the conditions they choose; otherwise no late fee.

## Scope boundaries

- **In scope**: properties and units; tenants and tenancies (terms, escalation, deposits, agreements,
  lock-in, notice, move-in and move-out); rent schedules, collection, matching and arrears; security
  deposit holding, deductions and refunds; rent receipts for tenants; property obligations (property tax,
  society and maintenance, utilities, insurance) via F10; maintenance tickets with photos, quotes, vendors,
  costs and who bears them; staff with pay, payments and advances; vendor directory; vacancy tracking; P&L,
  NOI and yield per property and per share; data for tax and forecasting; property roles (owner, co-owner,
  property manager, tenant) with access set by the person in charge; tenant page with dues, bills,
  receipts and payment-proof upload; tenant notifications; metered utility billing to tenants.
- **Out of scope**: contacting staff or vendors through the platform (tenants are in scope, clarified
  2026-11-30); tenant screening or background checks; online rent collection or any
  payment initiation (never); company-owned property (company books are not kept here); legal case
  management.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Set up properties, units and ownership (Priority: P1)

The owner opens the flat registered in F15 and turns on management for it, or adds a building with three
rentable units. Each property shows type, address, legal holders and responsibility shares, the home loan
(if any), current value with source and date, and its units with occupancy.

**Why this priority**: Every other capability attaches to a property and unit; ownership shares decide
whose figures are whose.

**Independent Test**: Enable management on an F15 property and add a building with three units; confirm
one property record each (no duplicates), shares as recorded, and occupancy shown as vacant.

**Acceptance Scenarios**:

1. **Given** a flat in the F15 register, **When** the owner enables property management, **Then** the same
   record is used (no second property is created), with its holders, responsibility, cost, loan and
   valuations.
2. **Given** a building with ground-floor shop and two flats, **When** units are added, **Then** each unit has
   a name, type, area and occupancy status.
3. **Given** a property co-owned 50/50 with a sibling, the owner bearing 100% of expenses but receiving 50%
   of rent, **When** recorded, **Then** income and expense responsibility shares are recorded separately and
   used in all per-share figures.
3a. **Given** that co-owning sibling outside the household, **When** the owner invites them to the
   property sharing P&L and rent read-only and costs read-write, **Then** the sibling sees only that
   property's P&L, rent and costs with their own share, can add a cost they paid with its invoice (marked
   Inferred until evidence confirms it, audited with their name), cannot see or change anything else, and
   loses access when the owner revokes it or the chosen expiry passes.
4. **Given** a property the household lives in, **When** marked self-occupied, **Then** it has obligations
   and maintenance but no tenancies, and its P&L shows costs only.

---

### User Story 2 - Record a tenancy and its rent schedule (Priority: P1)

The owner records a tenant moving into Flat 2: tenant details, start date, rent ₹25,000 due on the 5th,
5% escalation every 12 months, ₹75,000 security deposit, 11-month agreement (stored in the vault), lock-in,
notice period, the account rent is paid into, and whether utilities are included. The system creates the
rent schedule as expected receipts.

**Why this priority**: Tenancies and rent schedules are the core of rental management (R-061) and feed the
forecast (R-030).

**Independent Test**: Record the tenancy; confirm monthly expected rent from the start date, the escalated
rent of ₹26,250 from month 13, the deposit held as a liability, and the agreement end reminder.

**Acceptance Scenarios**:

1. **Given** a tenancy from 01-Dec-2026 at ₹25,000.00 due on the 5th, **When** saved, **Then** expected rent
   appears for each month as an expected receipt, labelled expected, and feeds F11.
2. **Given** 5% escalation every 12 months, **When** month 13 arrives, **Then** expected rent is ₹26,250.00,
   and the change is shown ahead of time.
3. **Given** a ₹75,000.00 security deposit received, **When** matched to the bank credit, **Then** it is
   recorded as money held for the tenant (a liability), not income.
4. **Given** an 11-month agreement, **When** 45 days before its end arrives, **Then** an F10 reminder is
   created for renewal or move-out.
5. **Given** tenant contact and identity details, **When** stored, **Then** identifiers (phone, PAN, ID
   numbers) are protected and shown masked; ID copies are sensitive documents in the vault.
6. **Given** a tenancy where the tenant pays rent to a co-owner's account, **When** recorded, **Then** the
   collecting account and person are recorded, and per-share figures still follow the recorded shares.

---

### User Story 3 - Collect rent and see arrears (Priority: P1)

When the tenant's rent arrives — a bank credit or UPI payment from the tenant's VPA — it is matched to the
rent due. Cash rent is recorded by the owner. The owner sees, for each tenancy, rent due, received, partial
payments and arrears by age, and is reminded of unpaid rent.

**Why this priority**: Knowing who has paid and who owes is the daily need of rental management.

**Independent Test**: For three months of rent, post one full payment, one partial payment and no payment;
confirm statuses, arrears of the right amounts and ages, and a reminder for the unpaid month.

**Acceptance Scenarios**:

1. **Given** rent of ₹25,000.00 due 05-Dec and a ₹25,000.00 UPI credit from the tenant's VPA on 04-Dec,
   **When** posted, **Then** it is matched and the month shows received; the credit is rental income.
2. **Given** ₹15,000.00 received for January, **When** matched, **Then** January shows partly received with
   ₹10,000.00 in arrears.
3. **Given** no payment for February by 10-Feb, **When** the date passes, **Then** February shows overdue and
   the owner is reminded through F10.
4. **Given** arrears, **When** the owner opens the arrears view, **Then** each tenancy's arrears are listed
   by age (0–30, 31–60, 61–90, over 90 days) with totals.
5. **Given** a cash rent payment, **When** the owner records it against a cash wallet (F02), **Then** it is
   matched and a rent receipt can be generated.
6. **Given** a payment covering two months, **When** matched, **Then** it is applied to the oldest unpaid
   month first.

---

### User Story 4 - Security deposits and move-out (Priority: P1)

At move-out the owner records the move-out date, inspection notes and photos, deductions (for example
₹8,000 for repainting, ₹3,500 for unpaid electricity), and the refund. Deductions are applied, the refund
is matched to the payment, and the deposit liability is cleared.

**Why this priority**: Deposits are the largest tenant liability; getting move-out right avoids disputes.

**Independent Test**: With a ₹75,000 deposit, record deductions of ₹11,500 and a refund of ₹63,500; confirm
the liability clears exactly, the deductions are recorded as recovery of the related costs, and the unit
becomes vacant.

**Acceptance Scenarios**:

1. **Given** a ₹75,000.00 deposit, deductions of ₹8,000.00 (repainting) and ₹3,500.00 (unpaid electricity),
   **When** the refund of ₹63,500.00 is matched, **Then** the deposit liability is ₹0.00, the deductions
   offset the corresponding expenses, and the tenancy closes.
2. **Given** arrears at move-out, **When** settled from the deposit, **Then** arrears are cleared against
   the deposit and shown in the settlement.
3. **Given** move-out, **When** completed, **Then** the unit becomes vacant from the move-out date.
4. **Given** a deposit refund not yet paid, **When** the move-out date has passed, **Then** the amount due to
   the tenant is shown as owed and an F10 obligation is created.

---

### User Story 5 - Property bills and obligations (Priority: P2)

Each property has its obligations: half-yearly property tax, monthly society maintenance, electricity, water
and gas, insurance (F16), and any other recurring or one-off charge. Each records who pays (owner, tenant,
co-owner) and is tracked through F10 with reminders and matching.

**Why this priority**: R-062 asks for every property obligation to be tracked; they drive the P&L.

**Independent Test**: Add property tax, society maintenance and electricity for a rented flat with
electricity paid by the tenant; confirm the owner's obligations appear in F10 and the P&L, and that the
tenant-paid utility is tracked only for its reading of dues (not as owner spending).

**Acceptance Scenarios**:

1. **Given** property tax of ₹12,000.00 a year due in two halves, **When** added, **Then** two F10 obligations
   a year are created, linked to the property.
2. **Given** society maintenance of ₹4,500.00 a month paid by the owner, **When** paid and matched, **Then**
   it is a property expense in the P&L.
3. **Given** electricity paid by the tenant, **When** recorded, **Then** the owner can track the meter's
   dues to check the tenant pays, but it is not the owner's spending; unpaid amounts at move-out can be
   deducted from the deposit.
4. **Given** all properties, **When** the owner opens property bills, **Then** obligations are listed per
   property with status.

---

### User Story 6 - Maintenance tickets (Priority: P2)

The tenant reports a leaking tap; the owner opens a ticket: property and unit, issue, reported by, date,
priority, photos. They assign a vendor, record a quote, approve it, and on completion attach the invoice
and match the payment. The ticket records who bears the cost (owner or tenant).

**Why this priority**: R-061 names maintenance tickets with photos and invoices; repairs are a large,
irregular cost.

**Independent Test**: Open a ticket with photos, assign a vendor, record a ₹2,400 quote and invoice, match
the payment; confirm the ticket lifecycle, documents in the vault, and the cost in the property's P&L.

**Acceptance Scenarios**:

1. **Given** a new ticket, **When** saved, **Then** it has status open, priority, photos stored in the vault,
   and the property and unit linked.
2. **Given** a vendor and a quote, **When** the owner approves, **Then** the ticket moves to approved, then
   in progress and done as updated, with dates.
3. **Given** completion with a ₹2,400.00 invoice paid by UPI, **When** matched, **Then** the cost is a
   repairs expense for that property and the ticket closes.
4. **Given** a cost borne by the tenant, **When** recorded, **Then** it is not the owner's expense; if the
   owner paid it, it becomes an amount owed by the tenant.
5. **Given** open tickets, **When** the owner opens the tickets view, **Then** they are listed by property,
   status, priority and age.

---

### User Story 7 - Staff and vendors (Priority: P2)

The owner records staff — a maid, a caretaker for the building, a security guard — with role, property,
pay (monthly or per visit), pay day and payment method, and records payments and advances. Vendors
(plumber, electrician, painter, society) are kept in a directory with services, contact and payment
history.

**Why this priority**: R-061 names staff and vendors; staff pay is a regular property cost.

**Independent Test**: Add a caretaker on ₹12,000 a month paid on the 1st, record an advance of ₹5,000
recovered over two months; confirm F10 obligations, the advance as an amount owed to the owner, and the
cost in the building's P&L.

**Acceptance Scenarios**:

1. **Given** a caretaker on ₹12,000.00 a month paid on the 1st, **When** saved, **Then** an F10 obligation
   is created monthly and matched to payments.
2. **Given** a ₹5,000.00 advance, **When** paid, **Then** it is recorded as an amount owed by the staff
   member, reduced as it is recovered from later pay.
3. **Given** staff serving several properties, **When** recorded, **Then** their cost is split across
   properties by owner-set shares.
4. **Given** a vendor, **When** opened, **Then** the owner sees their services, tickets and all payments.
5. **Given** staff or vendor identity documents, **When** stored, **Then** they are sensitive vault documents
   with masked identifiers.

---

### User Story 8 - P&L, NOI and yield per property (Priority: P2)

For each property and financial year, the owner sees rental income, operating expenses (property tax,
society and maintenance, repairs, staff, insurance, owner-paid utilities), net operating income (NOI), gross
and net yield on current value and on cost, loan interest below NOI, and vacancy loss — in total and by the
owner's share.

**Why this priority**: R-061 requires P&L and yield per property; it tells the owner whether each property
earns its keep.

**Independent Test**: For a flat with ₹3,00,000 rent, ₹88,000 operating expenses, a value of ₹80,00,000 and
₹1,80,000 loan interest, confirm NOI ₹2,12,000, gross yield 3.75%, net yield 2.65%, and ₹32,000 after loan
interest.

**Acceptance Scenarios**:

1. **Given** FY rent received of ₹3,00,000.00 and operating expenses of ₹88,000.00 (property tax ₹12,000.00,
   society ₹54,000.00, repairs ₹18,000.00, insurance ₹4,000.00), **When** shown, **Then** NOI is
   ₹2,12,000.00.
2. **Given** a current value of ₹80,00,000.00 (F15 valuation with source and date), **When** yields are
   shown, **Then** gross yield is 3.75% and net yield 2.65%, with the valuation's source and date; yields on
   cost are shown alongside.
3. **Given** home-loan interest of ₹1,80,000.00 for the property, **When** shown, **Then** it appears below
   NOI, leaving ₹32,000.00, and loan principal is excluded.
4. **Given** a unit vacant for 2 months at ₹25,000.00 rent, **When** shown, **Then** vacancy loss of
   ₹50,000.00 is reported as information (not an expense).
5. **Given** a 50% income share, **When** the owner's view is chosen, **Then** income and expenses are split
   by their respective responsibility shares.
6. **Given** any figure, **When** drilled into, **Then** it opens the underlying transactions.
7. **Given** an unknown property value, **When** yields are shown, **Then** value-based yields are unknown and
   cost-based yields are still shown.

---

### User Story 9 - Rent receipts and data for tax and forecast (Priority: P3)

The owner generates monthly or annual rent receipts for a tenant (for the tenant's HRA claim) as PDFs; the
system provides rental income per legal owner to F14 and expected rent to F11.

**Why this priority**: Saves routine work; builds on collection data.

**Independent Test**: Generate an annual rent receipt for FY 2026-27 and confirm amounts equal matched
receipts; confirm F14 receives rent per legal owner share and F11 receives the rent schedule.

**Acceptance Scenarios**:

1. **Given** matched rent for a FY, **When** the owner generates a receipt, **Then** a PDF with landlord
   name(s), tenant name, property address, period and amount received is produced and stored in the vault;
   landlord PAN is included only if the owner chooses.
2. **Given** a co-owned property, **When** F14 requests rental income, **Then** it is split by legal shares,
   with property tax paid in the year provided per owner.
3. **Given** active tenancies, **When** F11 builds its forecast, **Then** expected rent (with escalations and
   end dates) is provided, replacing owner-entered rent.

---

### User Story 10 - Tenant page, utility bills and payment proofs (Priority: P2)

The person in charge gives the Flat 2 tenant access to their own page. Each month the tenant sees one
bill: rent ₹25,000, electricity from their sub-meter (opening 4,210, closing 4,390, 180 units at the main
bill's ₹8.00 per unit = ₹1,440), and a ₹600 reimbursement for a tap the owner replaced on their behalf.
The tenant is notified, pays by UPI to the owner's account and uploads a screenshot of the payment; the
proof is matched to the bank credit, the bill is marked paid and a receipt is issued.

**Why this priority**: Owner's clarification (2026-11-30): tenants see what they owe, receive detailed
bills and receipts, and send payment proof, which removes manual chasing and speeds reconciliation.

**Independent Test**: Record meter readings, generate a tenant bill, upload a tenant screenshot and post
the matching bank credit; confirm the bill lines, the computed utility amount, the match, the receipt and
that the tenant sees nothing outside their own tenancy.

**Acceptance Scenarios**:

1. **Given** a tenant invited by the person in charge, **When** they sign in, **Then** they see only their
   own tenancy: dues, bills, receipts, payments, deposit held and agreement, and nothing about other units,
   the owner's accounts or the property's P&L.
2. **Given** sub-meter readings of 4,210 and 4,390 and a main bill rate of ₹8.00 per unit, **When** the
   tenant bill is generated, **Then** the electricity line shows both readings, 180 units, the rate,
   ₹1,440.00, and the source main bill.
3. **Given** a shared meter for two units with no sub-meters, **When** the bill is generated, **Then** the
   amount is split by the allocation the person in charge set (for example by area or occupants), and the
   split is shown on each bill.
4. **Given** rent ₹25,000.00, electricity ₹1,440.00 and a reimbursement of ₹600.00, **When** the monthly bill
   is issued, **Then** it totals ₹27,040.00, each line linked to its source, and the tenant is notified.
5. **Given** a tenant uploads a payment screenshot for ₹27,040.00, **When** a matching bank credit posts,
   **Then** the proof is attached to the match and the bill is paid; the screenshot alone does not mark it
   paid.
6. **Given** a screenshot for a payment to an account the platform cannot see (for example a co-owner's),
   **When** the person in charge confirms it, **Then** the payment is recorded as Inferred with the proof
   attached, until evidence confirms it.
7. **Given** a paid bill, **When** settled, **Then** a detailed receipt (each line, amount, date, method) is
   generated, stored in the vault and shared on the tenant page and by notification.
7a. **Given** the owner has set up a UPI ID, a UPI QR code image and bank details for the tenancy,
   **When** the tenant opens a bill, **Then** those payment methods are shown with the bill amount and bill
   number to quote; **Given** none is set up, **Then** the page shows no payment details and asks the
   tenant to contact the owner or property manager (with the contact the person in charge chooses to show).
8. **Given** a property manager granted manage access to a building, **When** they act, **Then** they can
   do only what the grant allows (for example issue bills and record readings, not see the owner's other
   properties), and every action is audited with their identity.

### Edge Cases

- **Rent paid in advance** (several months at once): applied to months in order; future months show as paid
  in advance (a liability until the month arrives).
- **Rent received from someone other than the tenant** (an employer or relative): matched with the payer
  recorded.
- **Tenant leaves early within lock-in**: the owner records any agreed penalty; nothing is assumed.
- **Rent reduction or waiver** (agreed discount): recorded as a change to that month's rent with a reason.
- **Overlapping tenancies on one unit**: refused unless the owner records a shared tenancy.
- **Deposit received in cash**: recorded to a cash wallet; the liability is the same.
- **Deductions exceeding the deposit**: the remainder is an amount owed by the tenant.
- **Late payment with no late-fee rule**: shown as overdue in arrears; no fee is added.
- **Escalation on a date different from the anniversary**: the escalation date is recorded explicitly.
- **Property sold** (F15 disposal): tenancies must be closed or transferred first; history kept.
- **Commercial property with GST on rent**: GST is out of scope (F21 deferred); the owner records rent
  received; the spec notes GST as not handled.
- **Staff paid in cash**: recorded against the cash wallet.
- **Meter reading lower than the last one** (meter replaced or misread): refused unless the person in
  charge records a meter change with the new meter's opening reading.
- **Main bill not yet received** when the tenant bill is due: the utility line waits, or the person in
  charge bills an estimate labelled estimated, corrected on the next bill.
- **Payment screenshot that matches no credit** after 7 days: flagged for the person in charge; the bill
  stays unpaid.
- **Tenant uploads the same screenshot twice**: detected as a duplicate and not counted again.
- **Payment method changed mid-month**: open bills show the current methods; a payment to the old
  method is still matched.
- **Tenant moves out**: their page becomes read-only for past bills and receipts, then closes after the
  deposit is settled, unless the person in charge keeps it open longer.

## Requirements *(mandatory)*

### Functional Requirements

**Properties and units**

- **FR-001**: Property management MUST use F15 property records (no duplicates) and let the owner add units
  (name, type, area, occupancy) and mark a property self-occupied, let out, partly let out or vacant.
- **FR-002**: Each property MUST record legal holders and separate income and expense responsibility shares
  (defaulting to legal shares), used in all per-share figures.

**Tenancies**

- **FR-003**: System MUST record tenancies with tenant (Person), unit, start and end dates, rent amount, due
  day, escalation rule (percentage or amount, interval, date), security deposit, agreement documents,
  lock-in, notice period, collection account and collecting person, and inclusions (utilities, maintenance).
- **FR-003a**: Rent agreements, vendor invoices and quotes, and staff pay records in the vault MUST be read
  following F03's reader rules (F03 FR-009a–g): built-in readers for common formats (starting with the
  standard 11-month rent agreement and common vendor invoices); assistant-built deterministic readers for
  other formats through the connector; optional AI reading with the owner's own key. Extracted tenancy
  terms (parties, unit, dates, rent, due day, escalation, deposit, lock-in, notice, inclusions) and invoice
  details MUST be shown as suggestions and saved only when the owner confirms them; an invoice total MUST
  match its linked payment or the difference is shown. Manual entry MUST always remain available. Property
  tax, society and utility bills are read by F10 (F10 FR-004a–d).
- **FR-004**: Each tenancy MUST generate a rent schedule of expected receipts, applying escalations,
  labelled expected, available to F10 and F11, and an agreement-end reminder 45 days before the end
  (adjustable).
- **FR-005**: Tenant, staff and vendor identifiers MUST be stored protected and shown masked; their identity
  documents MUST be sensitive vault documents.

**Rent collection**

- **FR-006**: Rent receipts MUST be matched to rent due (by tenant VPA, payer, amount and date, or manually),
  applied oldest-first, recorded as rental income, and marked received, partly received or overdue; rent is
  received only when matched.
- **FR-007**: System MUST show arrears per tenancy and in total, aged 0–30, 31–60, 61–90 and over 90 days,
  and remind the owner of overdue rent through F10.
- **FR-008**: Advance rent MUST be held as a liability until its month; waivers and reductions MUST be
  recorded with reasons.
- **FR-008a**: Late fees MUST apply only when the owner or a property manager with that access sets a
  late-fee rule on the tenancy; with no rule, no late fee is ever added. A rule MUST define which charges it
  applies to (rent, utilities, other), the grace days after the due date, the basis (fixed amount, amount
  per day, or percentage of the overdue amount), any cap, and from when it applies. When its conditions
  are met, the fee MUST be added to the tenant's next bill as a separate line showing the computation, as
  income owed by the tenant; the person in charge MAY waive it with a reason. Rule changes and waivers
  MUST be audited and apply only from their effective date.

**Deposits and move-out**

- **FR-009**: Security deposits MUST be recorded as liabilities to the tenant, never as income.
- **FR-010**: Move-out MUST record date, inspection notes and photos, deductions (each linked to a cost or
  arrears), the refund (matched to its payment or created as an F10 obligation), and close the tenancy with
  the deposit liability exactly cleared; deductions exceeding the deposit MUST become an amount owed by the
  tenant.

**Property obligations**

- **FR-011**: Property tax, society and maintenance charges, utilities, insurance (F16) and other charges
  MUST be F10 obligations linked to the property, each recording who pays (owner, tenant, co-owner);
  tenant-paid items MUST NOT be owner spending but MAY be tracked for dues. Owner-paid charges recharged
  to tenants (FR-024) MUST be owner expenses offset by the amounts recovered, so only the unrecovered part
  is the owner's cost.

**Maintenance tickets**

- **FR-012**: System MUST record tickets with property, unit, issue, reporter, date, priority, photos,
  vendor, quotes, approval, status (open, approved, in progress, done, cancelled), invoices, matched
  payments, and cost bearer (owner or tenant); owner-paid tenant-borne costs MUST become amounts owed by the
  tenant.

**Staff and vendors**

- **FR-013**: System MUST record staff with role, properties served (with cost shares), pay amount and
  frequency, pay day and method, create F10 pay obligations, match payments, and track advances as amounts
  owed by the staff member.
- **FR-014**: System MUST keep a vendor directory with services, contact (protected), linked tickets and
  payment history.

**P&L and yield**

- **FR-015**: For each property and any period (Indian financial year by default), System MUST show rental
  income, operating expenses by type, NOI, loan interest below NOI (principal excluded), vacancy loss as
  information, gross and net yield on current value (with valuation source and date) and on cost, overall
  and by responsibility shares, with drill-down to transactions.
- **FR-016**: Value-based yields MUST be unknown when the property value is unknown.

**Outputs to other features**

- **FR-017**: System MUST generate rent receipts (PDF) for a tenant and period from matched rent, stored in
  the vault, with landlord PAN included only on owner choice.
- **FR-018**: System MUST provide F14 with rental income and property tax paid per legal owner, and F11 with
  rent schedules.

**General**

- **FR-019**: System MUST NOT send messages to staff or vendors, and MUST NOT initiate or collect any
  payment; tenant notifications (FR-027) only inform.
- **FR-020**: Every tenancy, collection match, deposit action, ticket, staff payment and share change MUST
  write an audit record.
- **FR-021**: Property data MUST be isolated from every other household. Within the household it MUST
  follow F01's per-member access (FR-040a–c): the owner sees all properties; other members see only
  properties they hold or are responsible for.
- **FR-022**: Each property MUST have a person in charge (the owner by default, or a property manager the
  owner appoints) who controls access. Access MUST be role-based: owner, co-owner, property manager and
  tenant, each granted per property (and per unit or tenancy for tenants), per area, as read-only or
  read-write, with an optional expiry, revocable at any time, and every grant, view and change audited
  with the person's identity. A property manager MAY act and grant tenant access only within their own
  grant. The owner MAY invite a co-owner from outside the household (a Person recorded as a legal
  holder) to one property. The invitation MUST name the shared areas (for example P&L, rent and arrears,
  property costs, tickets, documents) and, for each, read-only or read-write access; an optional expiry;
  and MUST be revocable at any time. The co-owner MUST see only the shared areas of that property, with
  per-share figures for their own share, and MUST NOT see other properties, accounts or household data.
  With write access, the co-owner MAY add or change entries in that area directly (for example a cost
  they paid with its invoice); their entries MUST be marked Inferred until evidence confirms them (F01)
  and MUST NOT post to or change the household's accounts other than the property's own records. Every
  view and change by a co-owner MUST be audited with their identity.

**Tenant page, utility billing and payment proofs**

- **FR-023**: A tenant granted access MUST see only their own tenancy: dues, bills, receipts, payments,
  payment proofs, deposit held and the agreement; never other units, tenants, the owner's accounts or
  property P&L.
- **FR-024**: System MUST record meters per property and unit (main and sub-meters) and readings with date
  and photo, and compute each tenant's utility charge from units used × the rate derived from the main
  bill (or a rate set by the person in charge); shared meters without sub-meters MUST be split by an
  allocation the person in charge sets (units used, area, occupants or fixed shares). Each computed line
  MUST show readings, units, rate, allocation and the source bill.
- **FR-025**: System MUST issue tenant bills per period combining rent, metered utilities,
  reimbursements (tenant-borne costs the owner paid, FR-012), and other agreed charges, each line linked to
  its source, as amounts owed by the tenant; and MUST generate a detailed receipt when a bill is paid,
  stored in the vault and shared on the tenant page.
- **FR-026**: Tenants MAY upload payment proofs (screenshots or receipts) against a bill; proofs MUST be
  stored in the vault, used as hints for matching to the actual credit, and MUST NOT by themselves mark a
  bill paid. A payment to an account the platform cannot see MAY be confirmed by the person in charge and
  is then recorded as Inferred with the proof attached. Duplicate proofs MUST be detected; proofs unmatched
  after 7 days MUST be flagged to the person in charge.
- **FR-027**: Tenants MUST be notified of new bills, due dates, overdue amounts and receipts through the
  channels F10 supports (email in the first version; WhatsApp and SMS once available, F10 FR-016),
  automatically on the schedule the person in charge sets; notifications MUST contain no data beyond the
  tenant's own tenancy and MUST be logged.
- **FR-028**: The owner or person in charge MAY set up payment methods per tenancy (bank account details,
  UPI ID, UPI QR code image, or other instructions), each shown on the tenant page and bills with the
  amount due and the bill number to quote as the payment reference. Only the methods set up MUST be shown;
  if none is set up, the page MUST ask the tenant to contact the owner or property manager, showing only
  the contact the person in charge chooses. Showing payment methods MUST NOT initiate or collect any
  payment, and changes to them MUST be audited.

### Key Entities *(include if feature involves data)*

- **Managed property**: the F15 property record with management settings, use (self-occupied, let out),
  income and expense responsibility shares.
- **Unit**: a rentable part of a property with occupancy history.
- **Tenant**: a Person with protected identifiers and documents.
- **Tenancy**: terms, rent schedule, escalation, deposit, agreement, collection details, optional
  late-fee rule (charges covered, grace days, basis, cap, effective date), status.
- **Rent due / receipt**: expected monthly rent, matched receipts, status, arrears ageing.
- **Security deposit**: amount held, deductions, refund, settlement.
- **Property obligation**: an F10 obligation linked to a property with payer.
- **Maintenance ticket**: issue, photos, vendor, quotes, status, invoices, payments, cost bearer.
- **Staff member**: role, properties and shares, pay terms, payments, advances.
- **Vendor**: services, contact, tickets, payments.
- **Property P&L**: period figures, NOI, yields, vacancy loss, per-share views.
- **Property role grant**: person, role (owner, co-owner, property manager, tenant), property (and unit or
  tenancy), areas each read-only or read-write, granted by, expiry, status (invited, active, expired,
  revoked), audit trail; the property's person in charge.
- **Meter and reading**: meter (main or sub, property, unit, utility type, allocation for shared meters),
  dated readings with photos, meter changes.
- **Tenant bill**: tenancy, period, lines (rent, utility with computation, reimbursement, other), total,
  status, notifications sent, receipt.
- **Tenancy payment method**: type (bank account, UPI ID, UPI QR code image, other), details, shown-to
  tenancies, set by, audit trail.
- **Payment proof**: tenant upload, bill, amount, date, match status (pending, matched, confirmed Inferred,
  flagged, duplicate).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Rent status (received, partial, overdue) and arrears ageing match hand assessment in 100% of
  seeded cases; 0 rent is shown received without a matched receipt.
- **SC-002**: Security deposits never appear as income, and every completed move-out clears the deposit
  liability exactly, in 100% of test cases.
- **SC-003**: Property P&L, NOI and yields match hand computation in 100% of test cases.
- **SC-004**: The owner can see which tenants owe rent, and how much, within 10 seconds of opening property
  management.
- **SC-005**: 100% of property obligations, agreement ends and staff pay dates generate F10 reminders at the
  configured lead times.
- **SC-006**: 0 duplicate property records exist between F15 and F22.
- **SC-007**: Cross-household access attempts to property, tenant and staff data are refused in 100% of
  automated isolation tests.
- **SC-008**: An invited co-owner can read or change only the areas shared with them, at the access level
  shared, in 100% of automated access tests; every attempt outside them is refused, and access ends at
  revocation or expiry.
- **SC-009**: Tenant utility charges equal hand computation from readings, rate and allocation in 100% of
  test cases, and tenant bills total their lines exactly.
- **SC-010**: In automated access tests, a tenant can reach only their own tenancy in 100% of attempts, and
  0 bills are marked paid on a payment proof alone.

## Assumptions

- **Rent due grace**: rent is overdue 5 days after its due day by default (adjustable per tenancy).
- **Agreement-end reminder** 45 days ahead, adjustable.
- **Messaging**: tenants are notified (email first; WhatsApp and SMS once F10 adds them); staff and
  vendors are not contacted by the platform.
- **Vacancy loss** is informational and never posted to the ledger.
- **Rental income for tax** follows legal ownership; F14 applies the rules for the house-property head.
- **GST on commercial rent** is not handled while F21 is deferred.
- **Staff payroll obligations** (statutory contributions for domestic staff, if any) are not computed; the
  owner records what is paid.
