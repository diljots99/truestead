# Feature Specification: Asset Register & Warranty Manager

**Feature Branch**: `017-asset-register-warranty` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F15", drawn from `docs/requirements/feature-catalogue.md` (F15
and its third-batch amendment), `docs/requirements/requirements-register.md` and
`.specify/memory/constitution.md`.

**Traces to**: R-017 (Asset Register: "Track appliances, electronics, vehicles and property"), R-018
(Warranty Manager: "Track purchase dates, warranty expiry and AMC coverage"), R-036 (register:
purchase date and value, current estimated market value, warranty and AMC expiry, insurance coverage,
invoice and supporting documents), R-060 (holders and responsibility). Constitution Principles I and II
(primary: asset purchases are not expenses; values carry source and status), III, VI, X, XI.

**Depends on**: F01 Ledger (reclassification), F02 Accounts, F04 Categorisation (purchase detection),
F05 Loans (vehicle and home loans, disbursals to sellers), F09 Vault (invoices, warranty cards), F10
Obligations (expiry and renewal reminders). **Later link**: F16 Insurance (coverage), F22 Property
management (full operations for properties registered here).

## Overview

The asset register records the household's physical possessions of value — appliances, electronics,
furniture, vehicles and property — with what was paid, when, and from which transaction, the invoice and
warranty documents, and a current estimated value whose source and date are always stated. Warranties,
extended warranties and AMCs are tracked with their expiry dates and reminders, so nothing lapses
unnoticed and claims are easy to make. Large purchases are suggested as assets automatically (Phase A
found purchases from Cellcronic, Acer, Samsung and others). Registering a purchase as an asset moves it
from spending to an asset, as the constitution requires.

## Clarifications

### Session 2026-11-29

- Q: Should asset and warranty details be read from invoices and warranty cards? → A: Yes, as in F03:
  built-in readers for common retailer invoices (starting with Phase A merchants), assistant-built
  deterministic readers for others through the connector, and optional AI reading with the owner's own
  key; extracted details are suggestions the owner confirms before they are saved.
- Q: Where should current values for vehicles and property come from? → A: Keep the defaults (yearly
  reduction for vehicles, owner valuation for property) and let the owner's assistant research a market
  estimate through the connector, with source and date, saved only when the owner accepts it.

## Scope boundaries

- **In scope**: asset records for appliances, electronics, furniture, vehicles, property and other
  durable items (gold jewellery is excluded; see Out of scope); purchase details and cost; linking
  to purchase transactions and documents; holders and responsibility; estimated current value with
  method, source and date; warranties, extended warranties and AMCs with claims logs; vehicle and
  property basics; disposal, write-off and gifting; reminders via F10; suggestions from large purchases;
  links to loans and (later) insurance policies.
- **Out of scope (other features)**: gold and silver, including jewellery, held as investments (F06); insurance policy
  management (F16, which links here); tenants, rent, maintenance tickets and property operations (F22);
  vehicle running costs beyond categorised spending (F04).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Register an asset from a purchase (Priority: P1)

The owner registers the Acer laptop bought for ₹60,000 on their SBI Card: they pick the purchase
transaction, enter or confirm the item details (category, brand, model, serial number), attach the
invoice, and save. The asset shows its cost and purchase date, and the purchase is moved from spending to
the asset.

**Why this priority**: Recording what the household owns is R-017/R-036's core, and the constitution
requires asset purchases not to count as spending.

**Independent Test**: Register an asset from a posted ₹60,000 purchase; confirm the asset's cost, date and
documents, that the month's spending falls by ₹60,000 through a reclassification entry (no edit), and that
net worth is unchanged at the moment of registration.

**Acceptance Scenarios**:

1. **Given** a posted ₹60,000.00 purchase categorised as Electronics, **When** the owner registers it as an
   asset, **Then** an asset "Acer laptop" is created with cost ₹60,000.00 and purchase date, linked to the
   transaction, and an F01 reclassification moves the amount from the expense account to the asset account.
2. **Given** the registration, **When** month totals are viewed, **Then** spending is ₹60,000.00 lower and
   net worth is unchanged (cash or card balance already reflected the payment; the asset now holds the
   value).
3. **Given** the invoice PDF, **When** attached, **Then** it is stored in the vault and linked to the asset
   and the transaction.
4. **Given** an asset bought before tracking began (no transaction), **When** registered, **Then** it is
   recorded with the owner-entered cost and date as an opening asset (F01 opening-balance entry) and
   labelled owner-entered.
5. **Given** a purchase in a locked period, **When** registered as an asset, **Then** the reclassification
   is posted in the earliest open period and linked (F01 rule).
6. **Given** a purchase split across items (a TV and a wall mount in one bill), **When** registered,
   **Then** the owner can capitalise part of the transaction and leave the rest as spending.
7. **Given** a purchase on an EMI or a loan, **When** registered, **Then** the asset links to the F19 card
   EMI plan or F05 loan, and is counted once.

---

### User Story 2 - Be told about likely assets (Priority: P1)

The system suggests registering purchases of ₹10,000 or more in durable-goods categories (electronics,
appliances, furniture, vehicles) or from known durable-goods merchants, such as Cellcronic, Acer and
Samsung in Phase A. The owner accepts (opening the registration pre-filled) or dismisses each suggestion.

**Why this priority**: The catalogue note; without suggestions, assets are forgotten and spending is
overstated.

**Independent Test**: With seeded purchases including three durable purchases above ₹10,000 and smaller or
non-durable ones, confirm exactly the three are suggested, and that dismissing one stops it being suggested
again.

**Acceptance Scenarios**:

1. **Given** a ₹45,999.00 purchase at Samsung categorised as Appliances, **When** it posts, **Then** it is
   suggested as an asset with merchant, amount and date pre-filled.
2. **Given** a ₹4,500.00 purchase, **When** it posts, **Then** it is not suggested (below threshold).
3. **Given** a dismissed suggestion, **When** reviewed later, **Then** it is not suggested again but can be
   registered manually from the transaction.
4. **Given** the threshold, **When** the owner changes it, **Then** suggestions follow the new value.

---

### User Story 3 - Track warranties and AMCs (Priority: P1)

For each asset the owner records warranties (manufacturer and extended), and AMCs (provider, period, cost,
visits included), each with start and end dates and documents. The register shows what is covered now,
what expires soon, and sends reminders before expiry.

**Why this priority**: R-018; lapsed warranties and AMCs cost money, and claims depend on knowing coverage
and having the papers.

**Independent Test**: Record a 1-year manufacturer warranty, a 2-year extended warranty starting after it,
and an AMC; confirm coverage status on chosen dates, the combined coverage end, and reminders 30 days before
each expiry through F10.

**Acceptance Scenarios**:

1. **Given** a 1-year manufacturer warranty from 10-Jan-2026 and a 2-year extended warranty following it,
   **When** shown on 28-Nov-2026, **Then** the asset is "covered by manufacturer warranty until
   09-Jan-2027, then extended warranty until 09-Jan-2029".
2. **Given** a warranty ending in 30 days, **When** the date arrives, **Then** a reminder is created through
   F10 per the owner's channel preferences.
3. **Given** an AMC with renewal date and cost, **When** 15 days before renewal arrives, **Then** an F10
   obligation for the renewal is created with reminders; it is paid only when matched to a payment.
4. **Given** an extended warranty or AMC bought separately, **When** recorded with its transaction, **Then**
   its cost is linked; extended warranties and AMCs count as spending (services), not as asset value.
5. **Given** the warranty view, **When** opened, **Then** the owner sees all assets with coverage status
   (covered, expiring within 60 days, expired, unknown) and can filter by status.

---

### User Story 4 - Log warranty and AMC claims (Priority: P2)

When the washing machine breaks, the owner opens the asset, sees its coverage and the documents needed,
and logs a claim (date, issue, reference number, outcome, cost borne). Service visits under an AMC are
logged too.

**Why this priority**: Makes coverage usable; builds on US3.

**Independent Test**: Log a claim and an AMC visit; confirm both appear in the asset's history with
outcomes and any costs linked to transactions.

**Acceptance Scenarios**:

1. **Given** an asset under warranty, **When** the owner logs a claim, **Then** the claim records date,
   issue, reference, status (open, resolved, rejected) and cost borne, and lists the warranty and invoice
   documents.
2. **Given** an AMC with 3 visits included, **When** visits are logged, **Then** visits used and remaining
   are shown.

---

### User Story 5 - Know what my assets are worth now (Priority: P2)

Each asset shows an estimated current value with its method, source and date: the owner's own valuation,
a quoted or market value the owner enters (for example a used-car price guide or a property valuation), or
a depreciation estimate by category. Values are labelled estimates; cost is always shown alongside. These
values feed net worth (F07).

**Why this priority**: R-036 "current estimated market value"; without it, net worth either ignores assets
or overstates them at cost.

**Independent Test**: For a laptop bought 2 years ago for ₹60,000 with the electronics default of 20% a
year on the reducing balance, confirm an estimate of ₹38,400 labelled as a depreciation estimate; override
with an owner valuation and confirm the label changes and history is kept.

**Acceptance Scenarios**:

1. **Given** a ₹60,000.00 laptop bought 2 years ago and the electronics default of 20% a year, **When**
   valued, **Then** the estimate is ₹38,400.00, labelled "depreciation estimate", with the method and rate.
2. **Given** the owner enters a valuation of ₹35,000.00 with source "resale listing, 28-Nov-2026", **When**
   saved, **Then** it replaces the estimate as the current value, labelled owner valuation with its source
   and date, and the previous value is kept in history.
3. **Given** a property, **When** valued, **Then** only owner-entered valuations (for example a registered
   valuer's report or a broker quote) or owner-accepted estimates researched by the assistant (for
   example the area's price per square foot or the circle rate), each with source and date, are used; no
   automatic depreciation is applied to land or buildings.
4. **Given** an asset with no valuation method available, **When** shown, **Then** its current value is
   unknown and it appears in F07's unknown list rather than being counted at zero or at cost.
5. **Given** value changes, **When** net worth is computed, **Then** they appear as revaluation ("other
   movements"), never as income or spending.

---

### User Story 6 - Vehicles and property basics (Priority: P2)

For vehicles, the owner records registration number, fuel type, purchase details, the loan (F05), the
insurance policy (F16, or an attached policy document until F16 exists), and key expiry dates (insurance,
pollution certificate, registration or fitness). For property, the owner records type, address, ownership
and responsibility shares, purchase cost including stamp duty and registration, the home loan, and
valuations. Expiry dates create F10 reminders.

**Why this priority**: Vehicles and property are the largest assets; full property operations come in F22,
but the asset record is needed now.

**Independent Test**: Record a car with a loan and a pollution certificate expiring in 20 days; confirm the
loan link, the reminder, and that the car appears in net worth at its estimated value; record a flat with
stamp duty in its cost and two co-owners.

**Acceptance Scenarios**:

1. **Given** a car bought with a vehicle loan disbursed to the dealer, **When** registered, **Then** the
   asset links to the F05 loan, and its cost is the full price (loan-funded part included).
2. **Given** a pollution-certificate expiry date, **When** 15 days before arrives, **Then** an F10 reminder
   is sent.
3. **Given** a flat bought for ₹75,00,000.00 with ₹5,25,000.00 stamp duty and ₹30,000.00 registration
   charges, **When** registered, **Then** cost is ₹80,55,000.00 with components shown.
4. **Given** co-owners with 50/50 legal shares, **When** shown, **Then** holders and responsibility follow
   F02 rules, and the default view counts the owner's share.
5. **Given** F22 is built later, **When** it starts, **Then** it uses this property record rather than
   creating a second one.

---

### User Story 7 - Sell, gift or write off an asset (Priority: P3)

The owner sells the old car for ₹3,20,000, gives a TV to a relative, or writes off a phone that was lost.
The asset is closed with its outcome, sale proceeds linked to the receiving transaction, and any gain or
loss on disposal recorded separately from everyday income and spending.

**Why this priority**: Keeps the register and net worth accurate over time; infrequent.

**Independent Test**: Sell an asset with book value ₹2,80,000 for ₹3,20,000 into savings; confirm the
asset closes, ₹40,000 gain on disposal is recorded separately, and the proceeds are not counted as income.

**Acceptance Scenarios**:

1. **Given** a car with recorded cost ₹8,00,000.00 and accumulated value reductions of ₹5,20,000.00 (book
   value ₹2,80,000.00), **When** sold for ₹3,20,000.00 received into savings, **Then** the asset closes, the
   proceeds are matched, and a ₹40,000.00 gain on disposal is recorded under "asset disposals", separate
   from income.
2. **Given** a lost phone, **When** written off, **Then** the asset closes with its remaining value recorded
   as a loss on disposal, and any insurance claim can be linked.
3. **Given** a gifted asset, **When** recorded, **Then** it closes with the recipient noted and its remaining
   value recorded as a gift given.
4. **Given** a closed asset, **When** viewed, **Then** its full history, documents and claims remain
   available.

---

### Edge Cases

- **Item below threshold the owner still wants to track** (a ₹6,000 headphone with warranty): allowed; the
  owner chooses whether to capitalise it or keep it as spending while tracking its warranty only.
- **Warranty-only tracking**: an item can be tracked for warranty without being capitalised; its purchase
  stays in spending and it is excluded from asset value.
- **Asset bought for someone else** (a phone for a parent paid by the owner): registered with the parent as
  holder; by default treated as a gift given (spending) unless the owner records responsibility.
- **Same invoice for several items**: one document linked to several assets.
- **Warranty dates unknown**: coverage unknown; the owner is asked for the warranty card.
- **Refund or return of a registered asset**: the asset is closed as returned, the refund matched, and the
  reclassification reversed through a linked entry.
- **Asset with a loan larger than its value**: shown plainly (asset value and loan outstanding separately).
- **Valuation older than 12 months**: flagged as stale.
- **Gold jewellery**: belongs in F06 (valued by weight and purity), not here; the owner is redirected.

## Requirements *(mandatory)*

### Functional Requirements

**Register**

- **FR-001**: System MUST let the owner register assets of categories appliances, electronics, furniture,
  vehicle, property and other durable items, with name, brand, model, serial or registration number,
  purchase date, cost (with components such as taxes, stamp duty, delivery), purchase transaction(s),
  seller, location note, holders and responsibility (F02 rules), lifecycle state and documents.
- **FR-001a**: Invoices and warranty cards in the vault MUST be read following F03's reader rules (F03
  FR-009a–g) to suggest asset details (brand, model, serial number, purchase date, price and taxes,
  seller) and warranty or AMC terms (provider, period, coverage): built-in readers for common retailer
  invoices, starting with Phase A merchants; assistant-built deterministic readers for other formats;
  optional AI reading with the owner's own key. Extracted details MUST be shown as suggestions and saved
  only when the owner confirms them; the invoice total MUST match the linked purchase transaction or the
  difference is shown.
- **FR-002**: Registering an asset from a posted purchase MUST record an F01 reclassification moving the
  capitalised amount from spending to the asset's ledger account, never editing the original entry;
  partial capitalisation of a transaction MUST be supported.
- **FR-003**: Assets bought before tracking MUST be recorded as opening assets with owner-entered cost and
  date, labelled owner-entered.
- **FR-004**: Assets bought with a card EMI (F19) or loan (F05) MUST link to it and be counted once.
- **FR-005**: The owner MUST be able to track an item for warranty only, without capitalising it.

**Suggestions**

- **FR-006**: System MUST suggest registering posted purchases at or above ₹10,000 (owner-adjustable) in
  durable-goods categories or from merchants in a shared durable-goods merchant list, pre-filling details,
  and MUST NOT re-suggest dismissed purchases.

**Warranties and AMCs**

- **FR-007**: System MUST record warranties (manufacturer or extended) and AMCs per asset: provider, start
  and end dates, coverage notes, cost and transaction (for extended warranties and AMCs, counted as
  spending), visits included (AMC), claim contact and documents.
- **FR-008**: System MUST show each asset's coverage status on any date (covered by which cover until when,
  expiring within 60 days, expired, unknown) and a register-wide coverage view with filters.
- **FR-009**: System MUST create F10 reminders 30 days before warranty expiry and F10 obligations 15 days
  before AMC renewal (both adjustable).
- **FR-010**: System MUST let the owner log claims (date, issue, reference, status, cost borne, linked
  documents and transactions) and AMC service visits (used and remaining).

**Valuation**

- **FR-011**: Each asset MUST show cost and an estimated current value with method (owner valuation,
  owner-entered market quote, assistant-researched market estimate confirmed by the owner, or category
  depreciation estimate), source and date, labelled as an estimate; valuation history MUST be kept.
- **FR-012**: Depreciation estimates MUST use per-category default rates on the reducing balance (owner
  adjustable) and MUST NOT apply to property; property MUST be valued by owner-entered valuations or
  owner-confirmed researched estimates, each with source and date.
- **FR-012a**: Through the assistant connector, the owner's assistant MAY research a market estimate for a
  vehicle or property (for example a used-vehicle price guide, the area's price per square foot, or the
  government circle rate), and submit it with its source, date and method; it MUST be saved as a valuation
  only after the owner accepts it, and every submission MUST be audited. The asset's own details sent to
  the assistant MUST be limited to what the estimate needs (no account numbers or identity data).
- **FR-013**: Assets without a valuation method MUST show value unknown and appear in F07's unknown list.
- **FR-014**: Valuation changes MUST be reported in net worth as revaluation, never as income or spending.
- **FR-015**: Valuations older than 12 months MUST be flagged stale.

**Vehicles and property**

- **FR-016**: Vehicle assets MUST record registration number, fuel type, loan link, insurance link (F16, or
  an attached policy document and expiry until F16 exists) and expiry dates for insurance, pollution
  certificate and registration or fitness, each creating F10 reminders 15 days ahead (adjustable).
- **FR-017**: Property assets MUST record type, address, holders and responsibility, cost components
  (price, stamp duty, registration, other), loan link and valuations, and MUST be the single property record
  used later by F22.

**Disposal**

- **FR-018**: System MUST let the owner close an asset as sold, gifted, written off, returned or replaced,
  linking proceeds or refunds to transactions and recording any gain or loss on disposal, or gift given,
  separately from everyday income and spending.
- **FR-019**: Closed assets MUST keep full history, documents and claims.

**General**

- **FR-020**: Every registration, reclassification, valuation, warranty change, claim and disposal MUST
  write an audit record.
- **FR-021**: Asset data MUST be visible only to the owning household and isolated from every other
  household.

### Key Entities *(include if feature involves data)*

- **Asset**: category, descriptive details, identifiers, purchase details and cost components, holders and
  responsibility, state, location, linked transactions, loans and documents; backed by a ledger account.
- **Valuation**: value, method, source, date and status for an asset, with history.
- **Depreciation default**: per-category rate (shared defaults, household overrides).
- **Warranty**: provider, type (manufacturer, extended), dates, coverage notes, cost, documents.
- **AMC**: provider, period, cost, visits included and used, renewal obligation.
- **Claim / service visit**: date, issue, reference, status, cost borne, documents.
- **Vehicle details**: registration, fuel type, expiry dates.
- **Property details**: type, address, cost components.
- **Disposal**: type, date, proceeds or recipient, gain or loss.
- **Asset suggestion**: candidate purchase, state (open, accepted, dismissed).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In seeded purchase history, 100% of durable purchases at or above the threshold are suggested
  and fewer than 1 in 10 suggestions is dismissed as not an asset.
- **SC-002**: Registering an asset from a purchase changes spending by exactly the capitalised amount and
  net worth by ₹0.00 at registration, in 100% of test cases, with no posted entry edited.
- **SC-003**: 100% of warranty, AMC and vehicle expiry dates generate reminders at the configured lead
  times.
- **SC-004**: The owner can find an asset's warranty status and invoice within 15 seconds.
- **SC-005**: Depreciation estimates and disposal gains or losses match hand computation in 100% of test
  cases.
- **SC-006**: 100% of asset values shown carry a method, source and date; 0 unknown values are counted as
  zero or at cost.
- **SC-007**: Cross-household access attempts to asset data are refused in 100% of automated isolation
  tests.

## Assumptions

- **Capitalisation threshold**: ₹10,000 by default, adjustable; the owner always decides what is
  capitalised.
- **Default depreciation rates** (reducing balance, per year): electronics 20%, appliances 15%, furniture
  10%, vehicles 15%; property not depreciated. These are estimates for net worth only, not tax or
  accounting depreciation.
- **Extended warranties and AMCs** are services and count as spending.
- **Insurance** links move to F16 policy records when F16 is built; until then a policy document and expiry
  date can be attached here.
- **Merchant list** for suggestions is shared reference data, seeded from Phase A merchants and common
  Indian durable-goods retailers.
- **Gold jewellery** is an investment asset in F06, not part of this register.
