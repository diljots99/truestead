# Feature Specification: Insurance Manager

**Feature Branch**: `018-insurance-manager` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F16", drawn from `docs/requirements/feature-catalogue.md` (F16),
`docs/requirements/requirements-register.md` and `.specify/memory/constitution.md`.

**Traces to**: R-019 (Insurance Manager: "Track policies, premiums, coverage and renewals"), R-015
(insurance reminders), R-036 (insurance coverage of registered assets). Constitution Principles I and VI
(primary: the coverage-gap view is facts only, not advice), II, X, XI.

**Depends on**: F01 Ledger, F02 Accounts, F09 Vault (policy documents, receipts), F10 Obligations
(premiums, renewals, reminders), F15 Assets (insured vehicles, property, gadgets). **Feeds**: F14 tax
(80C and 80D premiums), F07 (policy surrender or fund values as assets), F11 (premium outflows), F18.

## Overview

The insurance manager keeps every policy the household holds — term life, savings and unit-linked life
plans, health (including family floaters, top-ups and employer group cover), personal accident,
critical illness, motor, home and gadget insurance — with who is covered, who the nominees are, what is
covered and excluded, waiting periods, premiums and renewal dates. Each premium is an obligation matched
to the actual payment; if an expected premium does not appear, the owner is warned before the policy can
lapse. A coverage view shows, per person and per asset, what cover exists and where there is none,
stating facts against targets the owner chooses, never advice.

## Clarifications

### Session 2026-11-30

- Q: How should policy details be filled in from policy schedules, premium and renewal notices and yearly
  policy statements? → A: As in F03: built-in readers for common insurer formats (policy schedule,
  premium notice, renewal notice, ULIP or endowment yearly statement), assistant-built deterministic
  readers for other formats through the connector, and optional AI reading with the owner's own key; read
  details are suggestions the owner confirms before saving; the owner can always enter everything by hand.
- Q: Within the household, who should see each insurance policy and its claims? → A: The owner sees
  everything; each other member sees policies where they are proposer, payer or insured, and claims about
  themselves; nominee details only for the owner and proposer; the owner can share the coverage view; and
  anyone else the owner grants access to a policy sees what that grant allows.
- Q: Should the coverage view offer common rule-of-thumb targets or only owner-typed targets? → A: Offer
  optional starting targets labelled as common rules of thumb (life cover 10–15× annual income plus
  outstanding loans, health cover ₹10–25 lakh per family, critical illness 3× income), applied only when
  the owner adopts or edits them; never naming a product or insurer.

## Scope boundaries

- **In scope**: policy register for all listed types; insured persons, proposer, nominees; sums
  assured/insured, riders, deductibles, co-pay, sub-limits, no-claim bonus; waiting periods and
  exclusions; premiums, frequencies, grace periods and payment matching; lapse-risk alerts; renewals and
  premium changes; maturities, surrenders and survival benefits; surrender or fund values for savings and
  unit-linked plans; claims log with reimbursements; links to assets; coverage view per person and per
  asset; premium data for tax.
- **Out of scope**: buying, renewing or paying policies (never); recommending policies or insurers (not
  provided); employer benefits other than group insurance. (Reading policy documents is in scope, clarified
  2026-11-30; see FR-001a.)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Record every policy with what it covers (Priority: P1)

The owner adds policies: a ₹1 crore term plan, a ₹5 lakh family floater health policy covering the owner,
spouse and child, a ₹20 lakh super top-up with a ₹5 lakh deductible, the employer's ₹3 lakh group health
cover, and motor insurance on the car. Each records insurer, masked policy number, type, insured persons,
proposer, nominees with shares, sum assured or insured, riders, premium, frequency, dates, waiting
periods, key exclusions and documents.

**Why this priority**: The register is the core of R-019; everything else depends on it.

**Independent Test**: Add the five policies above; confirm each shows its cover, insured persons, nominees
and dates, documents are in the vault, and the policy list totals cover by type.

**Acceptance Scenarios**:

1. **Given** a term policy, **When** saved, **Then** it shows insurer, masked policy number, sum assured
   ₹1,00,00,000.00, life insured, nominees with shares summing to 100%, policy term, premium-paying term,
   premium and next due date.
2. **Given** a family floater, **When** saved, **Then** it lists each insured member, the shared sum
   insured, room-rent limit, co-pay, sub-limits and no-claim bonus.
3. **Given** a super top-up with a ₹5,00,000.00 deductible, **When** saved, **Then** its cover is shown as
   applying above the deductible.
4. **Given** waiting periods (initial 30 days, pre-existing diseases 3 years, specific illnesses 2 years),
   **When** saved, **Then** each shows its end date computed from the policy start (and continuity date if
   ported), and active waiting periods are highlighted.
5. **Given** employer group cover, **When** saved, **Then** it is marked employer-provided with no premium
   paid by the owner, and notes that cover depends on employment.
6. **Given** nominees' details, **When** shown, **Then** identifiers are masked and the full details need
   re-authentication.

---

### User Story 2 - Premiums matched to payments, and lapse warnings (Priority: P1)

Each premium is an F10 obligation. When the premium payment appears (a card charge, auto-debit or bank
transfer to the insurer), it is matched and the premium is paid. If no matching payment appears by the due
date, the owner is warned, and again before the grace period ends that the policy may lapse.

**Why this priority**: Catalogue notes — premiums matched to transactions and a lapse alert when an
expected premium does not appear; a lapsed term or health policy is a serious, often irreversible loss.

**Independent Test**: Create an annual premium due 15-Dec with a 30-day grace period; post no payment and
confirm alerts on 15-Dec and 7 days before grace ends; post a matching payment and confirm the status
becomes paid and alerts stop.

**Acceptance Scenarios**:

1. **Given** a premium of ₹18,500.00 due 15-Dec, **When** a ₹18,500.00 payment to the insurer posts on
   12-Dec, **Then** it is matched and the premium shows paid.
2. **Given** no matching payment by 15-Dec, **When** the date passes, **Then** the policy shows "in grace
   period until 14-Jan" and a lapse-risk alert is sent through F10.
3. **Given** no payment 7 days before grace ends, **When** that date arrives, **Then** an urgent lapse-risk
   alert is sent.
4. **Given** grace ends with no payment, **When** viewed, **Then** the policy shows "may have lapsed —
   confirm with the insurer"; it becomes lapsed only when the owner confirms or attaches the insurer's
   notice.
5. **Given** a renewal premium different from last year's, **When** matched, **Then** the change is shown
   with old and new amounts and the reason if the owner records one (age band, claim, revision).
6. **Given** premiums paid by a family member's account, **When** recorded, **Then** the payer is
   recorded, and the obligation is still marked paid.

---

### User Story 3 - Renewals, maturities and other policy events (Priority: P1)

Yearly policies (health, motor, home) show renewal dates with reminders 30 and 7 days ahead; long-term
policies show maturity dates and survival benefits; when a policy matures, is surrendered or renewed, the
owner records it and the proceeds are matched to the receiving transaction.

**Why this priority**: R-019 names renewals; missed motor or health renewals leave the household
uninsured.

**Independent Test**: Record a motor policy expiring in 35 days and a savings plan maturing next year;
confirm the renewal reminders, the renewed policy linked to its predecessor, and maturity proceeds matched
as a transfer with any gain shown.

**Acceptance Scenarios**:

1. **Given** a motor policy ending 31-Dec, **When** 01-Dec and 24-Dec arrive, **Then** renewal reminders are
   sent through F10.
2. **Given** a renewed policy, **When** recorded, **Then** it is linked to the previous policy term,
   carrying insured persons, nominees, waiting-period continuity and no-claim bonus.
3. **Given** a savings plan maturing with ₹5,40,000.00 credited to savings, **When** matched, **Then** the
   policy closes as matured, and the proceeds are recorded against the policy's asset value (US5), with the
   difference from the last stated value shown.
4. **Given** a surrender, **When** recorded with the amount received, **Then** the policy closes as
   surrendered and any surrender charge (difference from stated value) is shown.

---

### User Story 4 - See my coverage, and the gaps, as facts (Priority: P2)

For each person, the owner sees life cover, health cover (base, top-ups after deductibles, employer cover),
personal accident and critical illness; for each registered asset, whether it is insured and until when.
The owner may set targets (for example life cover of 10 times annual income, health cover of ₹25 lakh per
family) and see the difference. The view states facts and differences only.

**Why this priority**: Catalogue note — a coverage-gap view, facts only, not advice.

**Independent Test**: With annual income ₹21,60,000, a ₹1 crore term plan and a target of 10× income,
confirm the life-cover difference of ₹1,16,00,000; confirm an asset with expired motor insurance is listed
as uninsured.

**Acceptance Scenarios**:

1. **Given** annual income ₹21,60,000.00, a life-cover target of 10× income and ₹1,00,00,000.00 of term
   cover, **When** shown, **Then** the view states life cover ₹1,00,00,000.00 against the owner's target of
   ₹2,16,00,000.00, a difference of ₹1,16,00,000.00, with the target labelled as the owner's choice.
2. **Given** health policies, **When** shown per person, **Then** base cover, top-up cover above its
   deductible and employer cover are listed separately with their conditions, and employer cover is marked
   as dependent on employment.
3. **Given** a registered vehicle whose motor policy has expired, **When** shown, **Then** it is listed as
   uninsured since the expiry date (motor insurance is legally required, which the view states as a fact).
4. **Given** a household member with no health cover, **When** shown, **Then** they are listed as having no
   recorded health cover.
5. **Given** no targets set, **When** shown, **Then** only the cover facts are shown, without any
   comparison, and the optional rule-of-thumb starting targets are offered for the owner to adopt or edit.
5a. **Given** the owner adopts the rule of thumb "life cover 10× annual income plus outstanding loans"
   with income ₹21,60,000.00 and loans of ₹40,00,000.00, **When** shown, **Then** the target is
   ₹2,56,00,000.00, labelled "common rule of thumb, adopted by the owner", and the difference from
   ₹1,00,00,000.00 of cover is ₹1,56,00,000.00.
6. **Given** any view, **When** shown, **Then** it suggests no product, insurer or amount to buy.

---

### User Story 5 - Savings and unit-linked policies as assets (Priority: P2)

For endowment, money-back and unit-linked plans, the owner records the insurer-stated surrender value or
fund value with its date (from the annual statement). Premiums are treated as money put into the policy
(not spending), and the policy appears in assets at its latest stated value.

**Why this priority**: These policies hold real savings; leaving them out understates net worth, and
counting premiums as spending understates savings.

**Independent Test**: For a ULIP with ₹1,00,000 of premiums paid and a fund value of ₹1,12,400 on its
statement date, confirm the asset value, cost and difference, and that premiums do not count as spending.

**Acceptance Scenarios**:

1. **Given** a ULIP with premiums totalling ₹1,00,000.00 and a statement fund value of ₹1,12,400.00 as of
   31-Mar-2026, **When** shown, **Then** the policy is an asset at ₹1,12,400.00 (source: annual statement,
   date), cost ₹1,00,000.00, difference ₹12,400.00.
2. **Given** a premium payment for a savings or unit-linked plan, **When** matched, **Then** it is recorded
   as a transfer into the policy asset, not as spending.
3. **Given** a term, health or motor premium, **When** matched, **Then** it is recorded as spending
   (insurance category).
4. **Given** no stated value recorded, **When** net worth is computed, **Then** the policy's value is unknown
   and listed in F07's unknowns.
5. **Given** a stated value older than 15 months, **When** shown, **Then** it is flagged stale.

---

### User Story 6 - Log claims and reimbursements (Priority: P2)

When the child is hospitalised, the owner logs a health claim (date, hospital, amount claimed, cashless or
reimbursement, documents), then records the settled amount, any deductions, and the reimbursement payment,
matched to the bank credit. Motor and gadget claims are logged similarly.

**Why this priority**: Claims are when insurance pays off; tracking settlement and deductions shows true
cover and protects no-claim bonus records.

**Independent Test**: Log a reimbursement claim of ₹62,000 with hospital expenses posted; record settlement
of ₹55,500 and the credit; confirm the receivable, the ₹6,500 deduction shown as out-of-pocket, and the
remaining sum insured for the year.

**Acceptance Scenarios**:

1. **Given** hospital expenses of ₹62,000.00 posted, **When** a reimbursement claim is logged and linked,
   **Then** ₹62,000.00 is shown as claimed and recorded as a receivable from the insurer.
2. **Given** settlement of ₹55,500.00 credited, **When** matched, **Then** the receivable clears,
   ₹6,500.00 is shown as disallowed (out-of-pocket medical spending), and remaining sum insured for the
   policy year falls by ₹55,500.00.
3. **Given** a cashless claim, **When** recorded, **Then** only the amount the owner paid is spending, and
   the insurer-paid amount reduces remaining cover without entering the ledger.
4. **Given** a claim on the policy, **When** the next renewal is recorded, **Then** the no-claim bonus change
   is shown.

---

### User Story 7 - Premiums for tax (Priority: P3)

The planner (F14) receives, per financial year and person, life premiums eligible under 80C and health
premiums under 80D, split by whom they cover (self and family, parents, senior citizens), with preventive
health check-ups if recorded.

**Why this priority**: Saves effort at tax time; F14 owns the computation.

**Independent Test**: With term and health premiums paid for self, spouse and parents, confirm the per-person
split passed to F14 equals the matched premium payments for the FY.

**Acceptance Scenarios**:

1. **Given** premiums matched in FY 2026-27, **When** F14 requests them, **Then** each premium is provided with
   policy type, insured persons, payer and amount, classified for 80C or 80D by the rule set.

---

### Edge Cases

- **Premium paid annually but recorded monthly** (EMI-style premium via card): each instalment matched; the
  policy is paid for the period when all instalments for it are matched.
- **Premium paid through a card EMI** (F19): matched to the card purchase; the EMI is handled by F19.
- **Policies on family members paid by them**: tracked for coverage; premiums recorded with the payer; not
  in the owner's spending.
- **Policy number changes at renewal**: the new term is linked to the old.
- **Ported health policy**: waiting-period continuity uses the original start date the owner records.
- **Free-look cancellation**: the policy closes as cancelled; the refund is matched.
- **Group cover through a bank account or card** (complimentary insurance): recorded with the condition
  (for example "valid while card active"), no premium.
- **Unknown sum insured or dates**: shown as unknown; the policy is excluded from coverage totals with a note.
- **Lapsed policy revived**: recorded as revived with the revival payment and date.

## Requirements *(mandatory)*

### Functional Requirements

**Policy register**

- **FR-001**: System MUST record policies of types term life, endowment/money-back, unit-linked, health
  (individual, family floater, top-up, super top-up), employer group health and life, personal accident,
  critical illness, motor, home/property, gadget and travel, with insurer, masked policy number, proposer,
  insured persons, nominees with shares (summing to 100%), sum assured or insured, riders, deductibles,
  co-pay, sub-limits, no-claim bonus, policy and premium-paying terms, start, end and renewal dates, grace
  period, waiting periods, exclusions (text), linked assets (F15) and documents (F09).
- **FR-001a**: Policy schedules, premium notices, renewal notices and yearly statements of savings and
  unit-linked plans (from the vault or watched insurer emails, F03) MUST be read following F03's reader
  rules (F03 FR-009a–g): built-in readers for common insurer formats; assistant-built deterministic readers
  for other formats through the connector; optional AI reading with the owner's own key. Extracted
  details (policy terms, insured persons, nominees, sums, waiting periods, premiums and due dates, renewal
  premiums, surrender or fund values with statement date) MUST be shown as suggestions and saved only when
  the owner confirms them; a premium notice's amount and due date MAY update the premium schedule only on
  confirmation. Manual entry of every field MUST always remain available.
- **FR-002**: Waiting periods MUST show computed end dates (from start or continuity date) and highlight those
  still running.
- **FR-003**: Employer and complimentary covers MUST be marked with their condition (employment, card) and no
  owner premium.
- **FR-004**: Policy numbers and nominee identifiers MUST be stored protected, shown masked, and revealed only
  after re-authentication.

**Premiums and lapse**

- **FR-005**: Each premium MUST be an F10 obligation and marked paid only when matched to a transaction (or
  all its instalments are matched), recording the payer.
- **FR-006**: When a premium is unmatched at its due date, System MUST show the policy as in grace (until the
  grace end) and send a lapse-risk alert, and send an urgent alert 7 days before grace ends.
- **FR-007**: After grace ends unpaid, the policy MUST show "may have lapsed — confirm with the insurer" and
  become lapsed only on owner confirmation or an attached insurer notice; revivals MUST be recordable.
- **FR-008**: Renewal premium changes MUST be shown with old and new amounts.

**Renewals and events**

- **FR-009**: Yearly policies MUST have renewal reminders 30 and 7 days before expiry (adjustable), and
  renewals MUST link to the previous term, carrying insured persons, nominees, continuity and no-claim bonus.
- **FR-010**: Maturity, survival benefit, surrender, cancellation and free-look events MUST be recordable,
  with proceeds matched to transactions and the difference from the last stated value shown.

**Accounting treatment**

- **FR-011**: Premiums for protection policies (term, health, accident, critical illness, motor, home,
  gadget, travel) MUST be spending; premiums for savings and unit-linked policies MUST be transfers into a
  policy asset.
- **FR-012**: Savings and unit-linked policies MUST be valued at the latest insurer-stated surrender or fund
  value with source and date, unknown if none, and flagged stale after 15 months; value changes are
  revaluation, not income.

**Claims**

- **FR-013**: System MUST log claims (policy, person or asset, date, type cashless or reimbursement, amount
  claimed, documents, status, amount settled, deductions) and link related expenses.
- **FR-014**: Reimbursement claims MUST create a receivable from the insurer, cleared when the settlement is
  matched; disallowed amounts remain spending; cashless amounts paid by the insurer MUST NOT enter the ledger
  but MUST reduce remaining cover for the policy year.

**Coverage view**

- **FR-015**: System MUST show, per person, life, health (base, top-up above deductible, employer), personal
  accident and critical-illness cover with conditions, and per registered asset, whether it is insured and
  until when.
- **FR-016**: The owner MAY set coverage targets (for example life cover as a multiple of annual income,
  health cover per person or family); System MUST show the difference between cover and target, labelled
  as the owner's target, and MUST NOT suggest products or insurers.
- **FR-016a**: System MUST offer optional starting targets labelled as common rules of thumb (life cover
  10–15× annual income plus outstanding loans from F05; health cover ₹10–25 lakh per family; critical
  illness cover 3× annual income); a starting target MUST apply only after the owner adopts it (and MAY be
  edited), MUST keep its label and basis, and the rule-of-thumb values MUST be editable settings, not
  fixed in code.
- **FR-017**: People with no recorded health cover and assets with lapsed or no insurance MUST be listed.

**Tax**

- **FR-018**: System MUST provide F14 with matched premiums per FY and person, with policy type, insured
  persons and payer.

**General**

- **FR-019**: System MUST NOT buy, renew or pay any policy.
- **FR-020**: Policy changes, premium matches, lapse confirmations, claims and reveals MUST write audit
  records.
- **FR-021**: Insurance data MUST be isolated from every other household. Within the household
  (following F01 FR-040a–c): the owner MUST see everything; each other member MUST see only policies where
  they are proposer, payer or an insured person, and only claims about themselves or assets they hold;
  nominee details MUST be visible only to the owner and the policy's proposer; the owner MAY share the
  household coverage view (US4) with members.
- **FR-022**: The owner MAY grant any other person (a household member or someone outside it, for example
  a family member who should know the policies exist) access to specific policies, with the areas shared
  (policy details, premiums, claims, documents, nominees), read-only or read-write for each, an optional
  expiry, and revocation at any time. Grantees MUST see and change only what the grant allows; entries
  they add MUST be marked Inferred until evidence confirms them (F01); every grant, view and change MUST
  be audited with the person's identity.

### Key Entities *(include if feature involves data)*

- **Policy**: insurer, type, number (protected), proposer, terms, dates, sums, conditions, status (active, in
  grace, may have lapsed, lapsed, revived, matured, surrendered, cancelled), predecessor link.
- **Insured person**: a Person covered by a policy, with continuity date and waiting periods.
- **Nominee**: a person with share and protected identifiers.
- **Premium schedule**: amounts, frequency, due dates, grace, linked F10 obligations and matched payments.
- **Waiting period**: type, duration, start, end.
- **Policy value**: stated surrender or fund value with source and date (savings and unit-linked plans).
- **Claim**: details, status, amounts, receivable, documents.
- **Coverage target**: owner-set target per cover type.
- **Policy access grant**: person, policies, areas each read-only or read-write, granted by, expiry,
  status (active, expired, revoked), audit trail.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In seeded tests, 100% of unpaid premiums trigger a lapse-risk alert on the due date and 7 days
  before grace ends; 0 alerts are sent after a matching payment.
- **SC-002**: 0 premiums are shown as paid without a matched transaction.
- **SC-003**: The owner can answer "who is covered for health, by which policy, for how much?" within 15
  seconds.
- **SC-004**: Coverage-view differences equal hand computation from cover and owner targets in 100% of cases,
  and 0 product or insurer suggestions appear.
- **SC-005**: Protection premiums appear as spending and savings-plan premiums as transfers in 100% of test
  cases.
- **SC-006**: Claim receivables clear exactly on settlement matching in 100% of test cases.
- **SC-007**: Cross-household access attempts to insurance data are refused in 100% of automated isolation
  tests.
- **SC-008**: In automated access tests, members and grantees reach only the policies, claims and nominee
  details their role or grant allows in 100% of attempts, and access ends at revocation or expiry.

## Assumptions

- **Policy details**: read from documents by readers (FR-001a) and confirmed by the owner, or entered by
  hand; the document is stored in the vault either way.
- **Grace periods**: entered per policy from its terms (commonly 15 or 30 days); no regulatory default is
  assumed.
- **Lapse is confirmed, not assumed**: the platform cannot see the insurer's records, so it warns and asks.
- **Coverage targets** are the owner's own figures or adopted rules of thumb (FR-016a); none apply until
  the owner adopts or sets them. Annual income follows F07's definition.
- **Savings plans**: values come from the insurer's statements; no projection of maturity value is shown
  beyond the policy's own illustrated benefit, if the owner enters it (labelled as the insurer's
  illustration).
