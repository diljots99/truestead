# Feature Specification: Loan Management

**Feature Branch**: `007-loan-management` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F05", drawn from `docs/requirements/feature-catalogue.md` (F05
and its third-batch amendment), `docs/requirements/requirements-register.md` and
`.specify/memory/constitution.md`.

**Traces to**: R-008 (Loan Management), R-034 (predict future loan outstanding), R-044 (floating
rates, EMI and foreclosure), R-002 (loans of all types), R-060 (holders and responsibility — for
example a gold loan in the owner's mother's name that the owner repays), B-002 (loan principal is
not expense; principal and interest kept separate). Constitution Principles I and II (primary), III,
VI, X, XI; Scope of Records "Loans of all types".

**Owner's sub-features (verbatim from the catalogue)**: home loans; personal loans; gold loans;
vehicle loans; EMI schedules; interest and principal breakdown; part-payment and foreclosure
calculator; outstanding principal tracking.

**Depends on**: F01 Ledger core (`specs/001-ledger-core`), F02 Accounts
(`specs/002-account-management`), F09 Document vault (`specs/003-document-vault`), F03 Ingestion
(`specs/004-statement-ingestion`, for the vault/gate/review pattern) and F19 Credit cards
(`specs/006-credit-cards`, which owns card EMI plans). **Feeds**: F10 reminders, F11 forecast, F13 EMI
optimizer, F14 tax planner (home-loan interest and principal).

## Overview

The owner carries several loans — home, personal, gold, vehicle, credit lines, card EMIs and private
loans to or from people — some in their own name and some in a family member's name but their
responsibility. This feature records every loan with its terms and full history (disbursals, EMIs,
rate changes, part-payments, charges, refinancing), splits every payment into principal and interest,
and proves the outstanding principal against the lender's statement of account. It shows the
schedule ahead and the outstanding on any future date as labelled projections, and offers
part-payment and foreclosure calculators that state their assumptions and never act on their own.

## Clarifications

### Session 2026-11-28

- Q: How should the platform learn to read each lender's loan statement? → A: The same way as F03:
  a built-in reader for InCred; for every other lender, the owner's own assistant builds a
  deterministic reader through the connector from a sample statement, saved only when its samples pass
  the loan-statement gate; optional AI reading with the owner's own key; manual summary entry remains.
- Q: Should gold loans be watched against the gold price? → A: Yes: record each loan's maximum
  loan-to-value, show the current ratio from the day's gold rate, and alert at the owner's warning level
  (default 70%) and at the lender's limit.
- Q: How much should be tracked for loans to or from friends and family? → A: Full loan terms, all
  optional: interest if agreed, and any commitment (fixed schedule, target date only, interest-only with
  no date, or best effort); reminders for the owner; and suggestions of what is needed to meet the
  commitment, with progress shown.

## Scope boundaries

- **In scope**: loan register (home, personal, gold, vehicle, education, loan against property,
  credit line / overdraft, private loans given and taken, and a read-only view of card EMIs from
  F19); terms and rate history; disbursals; EMI and other repayments split into principal and
  interest; charges; EMI payment status; lender statement-of-account (SOA) import and reconciliation;
  schedules and future outstanding (projections); part-payment and foreclosure calculators;
  refinancing links; gold pledged under gold loans; interest certificates.
- **Out of scope (other features)**: which loan to prepay first (F13); tax computation (F14, which
  reads interest and principal paid here); reminder delivery (F10); cash-flow forecast (F11); the
  pledged gold's valuation (F06); card EMI plan records (F19).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Record a loan with its terms and see what is outstanding (Priority: P1)

The owner adds their HDFC home loan: sanctioned amount, disbursed amount, start date, interest rate
(floating, linked to a benchmark), tenure, EMI, EMI date, repaying account, and the current
outstanding principal from the lender's latest statement. The loan appears with outstanding
principal, rate, EMI, remaining tenure and holders.

**Why this priority**: Every other loan capability needs the loan and its verified outstanding.
"What do I owe?" is one of the five constitution questions.

**Independent Test**: Add a home loan with an opening outstanding of ₹32,40,000.00 as of a date,
and confirm the loan shows that outstanding as a liability, the terms, and the next EMI date, and
that the ledger balances.

**Acceptance Scenarios**:

1. **Given** no loans, **When** the owner adds a home loan with outstanding principal ₹32,40,000.00
   as of 01-Apr-2026 from the lender's statement, **Then** the loan shows that outstanding as
   Verified, linked to the statement in the vault, and an opening-balance entry exists in the ledger.
2. **Given** a gold loan in the owner's mother's name that the owner repays, **When** recorded with
   the mother as legal holder and the owner 100% responsible, **Then** it counts as the owner's debt
   in the default view and is marked as held in someone else's name (F02 rules).
3. **Given** a loan whose current outstanding is not known, **When** recorded, **Then** its
   outstanding shows as unknown, not zero, until a statement or the owner establishes it.
4. **Given** all loans, **When** the owner opens the loans list, **Then** each shows type, lender,
   outstanding principal (with its as-of date and status), rate, EMI, next due date and remaining
   tenure, with total outstanding at the top, including card EMIs from F19 marked as such.

---

### User Story 2 - Split every EMI into principal and interest (Priority: P1)

Each month the EMI leaves the owner's savings. The system matches it to the loan, splits it into
principal and interest according to the lender's figures (or the schedule until the lender's
statement confirms), reduces the outstanding by the principal, and records the interest as an
expense. The EMI is never counted as spending in full.

**Why this priority**: The single most important rule for loans (B-002): principal is not expense.
Without it, spending and net worth are both wrong.

**Independent Test**: Record three EMIs of ₹32,500.00 on the home loan; confirm each is split into
principal and interest, outstanding falls by the principal parts, only interest appears as expense,
and the payment from savings is a transfer for the principal part.

**Acceptance Scenarios**:

1. **Given** an EMI of ₹32,500.00 debited from savings on 05-Nov, **When** matched to the home loan,
   **Then** it is split (for example, on ₹32,40,000.00 outstanding at 8.50%: ₹22,950.00 interest,
   ₹9,550.00 principal), outstanding falls by ₹9,550.00, and only ₹22,950.00 counts as expense.
2. **Given** a split computed from the schedule, **When** shown before the lender's statement
   confirms it, **Then** it is marked Derived; once the SOA confirms it, it becomes Verified, and any
   difference is corrected by reclassification (never by editing).
3. **Given** an EMI that bounced (as on 03-Oct-2026 in Phase A), **When** the bank debits a bounce
   charge and the EMI is re-presented, **Then** the EMI shows as bounced then paid on the later date,
   and the bounce and penal charges are recorded as loan costs.
4. **Given** an EMI due date passes with no matched payment, **When** viewed, **Then** the EMI shows
   overdue; it counts as paid only when matched to a transaction.
5. **Given** a loan in another person's name repaid partly by the owner and partly by that person,
   **When** EMIs are recorded, **Then** each payment is recorded with its payer, and the owner's
   figures follow the responsibility shares.

---

### User Story 3 - Prove the outstanding against the lender's statement (Priority: P1)

The owner imports the lender's statement of account (SOA) for the year. The system checks it adds up
(opening principal + disbursals − principal repaid ± adjustments = closing principal), compares each
EMI's principal and interest with what the platform recorded, and reconciles the outstanding to the
lender's closing figure.

**Why this priority**: "Outstanding must reconcile to the lender's statement of account" is in the
catalogue notes and is how loan figures become facts (Principle II).

**Independent Test**: Import an SOA with 12 EMIs and one rate change; confirm the SOA gate passes,
each EMI's split is matched, the loan's outstanding equals the SOA closing principal, and a planted
difference in one month is flagged.

**Acceptance Scenarios**:

1. **Given** an SOA whose figures add up, **When** imported, **Then** the original is stored in the
   vault, the SOA passes the gate, and each SOA row is matched to the recorded EMI or charge.
2. **Given** an SOA that does not add up or cannot be read, **When** imported, **Then** it goes to the
   review queue and nothing is changed.
3. **Given** the platform's recorded principal for an EMI differs from the SOA's, **When**
   reconciled, **Then** the difference is shown, and on confirmation the platform's split is corrected
   to the lender's figures by reclassification.
4. **Given** the reconciled SOA, **When** complete, **Then** the loan's outstanding equals the SOA's
   closing principal as of its date and is marked reconciled for that period.
5. **Given** an SOA row with no matching platform transaction (for example a charge debited from an
   untracked account), **When** reconciled, **Then** the owner is asked how it was paid and nothing is
   assumed.
6. **Given** a lender with no reader yet, **When** the owner's assistant builds one through the connector
   from a sample SOA (or the owner imports a spreadsheet SOA or enters the year's summary manually),
   **Then** the same gate and reconciliation apply, and later SOAs from that lender are read by the
   saved reader with no AI involved.

---

### User Story 4 - Track floating-rate changes (Priority: P2)

The lender changes the home loan rate from 8.50% to 8.75% from 01-Jun and either keeps the EMI and
extends the tenure, or raises the EMI. The owner records the change (or the SOA reveals it); the
rate history, EMI history and remaining tenure update, and the schedule ahead is recomputed.

**Why this priority**: Floating rates are explicit in R-044; they change schedules and outstanding
projections, but past facts are recorded correctly without them.

**Independent Test**: Record a rate change with "tenure extended"; confirm the rate history, the
unchanged EMI, the new projected end date and the recomputed schedule, and that past EMIs are not
altered.

**Acceptance Scenarios**:

1. **Given** a rate change from 8.50% to 8.75% effective 01-Jun with EMI unchanged, **When**
   recorded, **Then** the rate history shows both rates with dates, and the projected end date moves
   later.
2. **Given** a rate change with EMI increased, **When** recorded, **Then** the EMI history shows the
   new EMI from its effective date and expected EMIs (F01 recurring item) update from that date.
3. **Given** a loan linked to a benchmark (for example a repo-linked rate), **When** shown, **Then**
   the benchmark and spread are shown with the effective rate.
4. **Given** an SOA whose interest implies a rate the owner has not recorded, **When** reconciled,
   **Then** a possible unrecorded rate change is flagged.

---

### User Story 5 - See the schedule ahead and the outstanding on a future date (Priority: P2)

The owner sees each loan's remaining schedule — every future EMI with its expected principal,
interest and outstanding after it — and asks "what will I owe on this loan on 31-Mar-2027?" Both are
labelled projections based on the current verified outstanding and the current rate.

**Why this priority**: R-034 (predict future loan outstanding) and the input to F11 and F13.

**Independent Test**: For a loan with a verified outstanding, view the projected schedule and ask for
outstanding at a date 6 months ahead; confirm the figure matches an independent amortisation
computation, and that it is labelled a projection with its assumptions.

**Acceptance Scenarios**:

1. **Given** a verified outstanding of ₹31,85,000.00 at 8.75% with EMI ₹32,500.00, **When** the owner
   asks for outstanding on 31-Mar-2027, **Then** the projected figure is shown labelled "projection",
   stating the starting outstanding and date, rate, EMI and that no part-payments are assumed.
2. **Given** the remaining schedule, **When** shown, **Then** past rows are facts (from EMIs paid)
   and future rows are projections, visually distinct.
3. **Given** a lender-provided repayment schedule document, **When** attached, **Then** it is shown
   alongside the platform's projection and differences are highlighted.
4. **Given** total outstanding across all loans, **When** projected to a future date, **Then** the
   total is the sum of each loan's projection, labelled, with card EMIs projected from their plans.

---

### User Story 6 - Calculate a part-payment or foreclosure (Priority: P2)

The owner considers paying ₹2,00,000 extra on the personal loan. The calculator shows, for "reduce
EMI" and "reduce tenure", the new EMI or end date, the interest saved and any prepayment charge.
For foreclosure, it shows the amount needed to close on a chosen date including charges. Results are
labelled as projections and nothing is paid or recorded until the owner actually pays.

**Why this priority**: Explicit owner sub-feature and R-044; it informs decisions but changes no
facts.

**Independent Test**: Run a ₹2,00,000 part-payment on a known loan for both options and a foreclosure
quote for a date; confirm the figures match an independent computation and are labelled projections,
and that no ledger entry is created.

**Acceptance Scenarios**:

1. **Given** a personal loan with outstanding ₹4,80,000.00 at 13.5%, **When** the owner enters a
   ₹2,00,000.00 part-payment, **Then** the calculator shows both options: new EMI with same end date,
   and same EMI with new end date, each with total interest saved and any prepayment charge.
2. **Given** a loan with a recorded prepayment charge of 2% plus tax, **When** a part-payment is
   calculated, **Then** the charge and tax are shown and subtracted from the saving.
3. **Given** a foreclosure date, **When** calculated, **Then** the amount shown is outstanding
   principal plus interest accrued to that date plus foreclosure charges, labelled as an estimate
   to be confirmed with the lender.
4. **Given** any calculator result, **When** shown, **Then** it states its assumptions (rate stays
   constant, date of payment, charge rule) and creates no ledger entry or payment.
5. **Given** the owner actually makes the part-payment, **When** the payment is recorded and matched,
   **Then** outstanding falls by the principal applied, and the owner records whether the lender
   reduced EMI or tenure (confirmed later by the SOA).

---

### User Story 7 - Gold loans, credit lines and private loans (Priority: P2)

The owner records a gold loan (pledged gold weight and purity, loan-to-value, interest payable monthly
or at maturity, bullet repayment, renewal), a credit line used in drawdowns, and private loans —
money lent to a friend, or borrowed from a relative — with or without interest and with ad hoc
repayments.

**Why this priority**: These are common in the owner's records (Scope of Records) and behave
differently from EMI loans, but EMI loans come first.

**Independent Test**: Record a gold loan with 40 g of 22-carat gold pledged and bullet repayment,
renew it once; record a ₹50,000 loan to a friend with two repayments; confirm outstanding, interest,
the pledge link, and that the renewal links old and new loans.

**Acceptance Scenarios**:

1. **Given** a gold loan of ₹1,50,000.00 against 40 g of 22-carat gold, **When** recorded, **Then** the
   pledged gold is recorded (weight, purity, pledge receipt in the vault) and made available to F06 as
   pledged, so it is not shown as freely available.
2. **Given** a gold loan with interest paid monthly and principal due at maturity, **When** interest is
   paid, **Then** it is an expense and outstanding principal is unchanged.
3. **Given** a gold loan renewed at maturity (interest paid and loan rebooked), **When** recorded,
   **Then** the old loan is closed and the new one is linked as its successor, keeping the pledge.
3a. **Given** a gold loan with ₹1,50,000.00 outstanding against 40 g of 22-carat gold, a lender maximum
   loan-to-value of 75% and a warning level of 70%, **When** the 22-carat rate is ₹7,150.00/g, **Then**
   the loan shows loan-to-value 52.4% (gold value ₹2,86,000.00) and the rate at which the warning
   would trigger (about ₹5,357/g); **When** the rate falls below that, **Then** an alert is sent through
   F10, and another when the lender's 75% limit is reached.
4. **Given** a credit line with a limit of ₹2,00,000.00, **When** the owner draws ₹50,000.00 and
   repays ₹20,000.00, **Then** outstanding is ₹30,000.00, interest charged is an expense, and
   available limit is ₹1,70,000.00.
5. **Given** ₹50,000.00 lent to a friend, **When** recorded, **Then** it is a receivable (asset) from
   that person, not an expense; repayments reduce it; any agreed interest received is income.
6. **Given** ₹1,00,000.00 borrowed from a relative with no interest and no schedule, **When**
   recorded, **Then** it is a liability to that person with repayments reducing it, and its schedule
   shows as "no fixed schedule".
7. **Given** ₹1,20,000.00 lent to a friend with the commitment "will repay within 2 years", **When**
   recorded, **Then** the target date is stored, the platform suggests about ₹5,000.00 a month would meet
   it, shows progress against that each month (on track or behind), and reminds the owner ahead of the
   target date; the suggestion is labelled guidance and changes nothing.
8. **Given** ₹2,00,000.00 borrowed from a relative at 9% a year with no repayment date ("interest for
   the time I hold it"), **When** recorded, **Then** interest accrues on the outstanding amount for the
   time it is held, interest due is shown monthly as an obligation (F10), and repayments reduce
   principal only after interest due.

---

### User Story 8 - Refinancing and loan history (Priority: P3)

The owner refinanced an InCred personal loan into a new InCred loan (top-up), and earlier moved a home
loan between banks by balance transfer. Each new loan is linked to the one it replaced, the old loan's
closure is matched to the new loan's disbursal, and the full history remains visible.

**Why this priority**: Required for complete history (Principle I and catalogue notes), but rare.

**Independent Test**: Record an InCred loan closed by a new InCred loan's disbursal; confirm the old
loan closes at zero, the new loan's opening outstanding includes the old balance plus any top-up, the
two are linked, and nothing counts as income or spending.

**Acceptance Scenarios**:

1. **Given** an InCred loan with ₹1,20,000.00 outstanding, **When** a new InCred loan of ₹2,00,000.00
   is disbursed, ₹1,20,000.00 used to close the old loan and ₹80,000.00 paid to savings, **Then** the
   old loan closes at ₹0.00, the new loan starts at ₹2,00,000.00, they are linked as refinanced,
   savings rises by ₹80,000.00, and no income or spending is recorded (processing fees excepted).
2. **Given** a closed or refinanced loan, **When** the owner opens loan history, **Then** all its EMIs,
   rate changes, charges and documents remain available.
3. **Given** a loan disbursed directly to a seller (a home loan to a builder, a vehicle loan to a
   dealer), **When** recorded, **Then** the disbursal is recorded as the purchase of the asset (for F15)
   or a payment to that party, not as money received by the owner.

---

### Edge Cases

- **Pre-EMI interest** on an under-construction home loan (interest only on the disbursed amount):
  recorded as interest expense with no principal reduction until full EMIs start.
- **Partly disbursed loans**: outstanding is based on disbursed amount; sanctioned-but-undisbursed is
  shown separately and not counted as debt.
- **EMI split with no lender figures yet**: shown as Derived from the schedule; never Verified until
  the lender confirms.
- **Rounding differences** between the platform's schedule and the lender's: the lender's figures
  govern once confirmed; small differences are corrected by reclassification and shown.
- **EMI paid from an untracked account** (a family member pays): recorded with payer; not an
  own-account transfer.
- **Moratorium or EMI holiday**: recorded as a term change; interest capitalised to principal if the
  SOA shows it.
- **Loan in a locked period**: corrections from an SOA for a locked month post in the earliest open
  month (F01 rule), linked to the SOA.
- **Lender statement covering several loans**: each loan's rows are reconciled separately.
- **Loan closed with a small residual** (interest for a few days): recorded as the final interest; the
  loan cannot close until outstanding is zero (F02 closing rule).
- **Unknown rate or tenure**: recorded as unknown; schedule and projections are not shown for that
  loan, with an explanation, rather than invented.
- **Joint home loan** (co-borrowers): legal shares and responsibility shares per F02; EMIs may be paid
  from either borrower's account.
- **Tax certificate disagrees with recorded interest paid**: flagged for F14; the certificate is
  stored and linked.

## Requirements *(mandatory)*

### Functional Requirements

**Loan register**

- **FR-001**: System MUST let the owner record loans of type home, personal, gold, vehicle, education,
  loan against property, credit line/overdraft, private loan taken and private loan given, each backed
  by an F01 ledger account (liability for loans taken, asset for loans given).
- **FR-002**: Each loan MUST record lender (institution or person), masked loan number, sanctioned
  amount, disbursed amount(s) and dates, start date, rate type (fixed or floating with benchmark and
  spread), current rate, tenure, EMI and EMI day (or repayment pattern: EMI, interest-only with bullet
  principal, drawdown, no fixed schedule), repaying account, prepayment and foreclosure charge rules,
  holders and responsibility (F02 rules), lifecycle state, and linked documents (sanction letter,
  agreement, schedules, SOAs, interest certificates).
- **FR-003**: The loans list MUST show, per loan and in total, outstanding principal with as-of date
  and status (Verified, Derived, Unknown), rate, EMI, next due date and remaining tenure, and MUST
  include card EMI plans from F19 read-only.
- **FR-004**: Unknown outstanding, rate or tenure MUST be shown as unknown, never as zero, and
  projections MUST NOT be shown for a loan missing the inputs they need.

**Disbursals and repayments**

- **FR-005**: Disbursals MUST be recorded to the account or party that received them: into the owner's
  account (money received), to a seller (an asset purchase or payment), or to close another loan
  (refinancing).
- **FR-006**: Every repayment MUST be split into principal, interest and charges; principal MUST reduce
  outstanding and MUST NOT be counted as expense; interest and charges MUST be expenses.
- **FR-007**: Splits computed from the schedule MUST be marked Derived until confirmed by the lender's
  figures, then Verified; corrections MUST be made by reclassification.
- **FR-008**: The EMI payment from the owner's account MUST be matched to the loan (F02 matching) and
  the EMI marked paid only when matched; unmatched EMIs past their due date MUST show as overdue; bounced
  EMIs MUST show as bounced with their charges.
- **FR-009**: Payments by people other than the owner MUST be recorded with the payer.
- **FR-010**: Each loan's EMIs MUST exist as an F01 recurring item so expected EMIs appear and feed F10
  and F11.

**Statement of account and reconciliation**

- **FR-011**: System MUST import lender SOAs (PDF or spreadsheet) through the F03 pattern: original in
  the vault, a gate (opening principal + disbursals − principal repaid ± capitalised interest and
  adjustments = closing principal), and the review queue for failures; manual entry of an SOA summary
  MUST also be possible.
- **FR-011a**: SOA readers MUST follow F03's reader rules (F03 FR-009a–g): a built-in reader for
  InCred; household readers for other lenders created and fixed by the owner's assistant through the
  connector, deterministic, versioned and saved only when every attached sample passes this gate; and
  optional AI reading with the owner's own key, whose results must pass the gate and owner review.
- **FR-012**: System MUST match each SOA row to recorded EMIs, charges and disbursals, show
  differences, and on owner confirmation correct the platform's records to the lender's figures by
  reclassification.
- **FR-013**: A loan MUST be marked reconciled for a period when its outstanding equals the SOA's
  closing principal at the SOA date; SOA rows with no matching transaction MUST be raised to the owner,
  never assumed.
- **FR-014**: System MUST flag a possible unrecorded rate change when SOA interest is inconsistent
  with the recorded rate.

**Rates and terms**

- **FR-015**: System MUST keep effective-dated history of rate, EMI, tenure and term changes (including
  moratoriums), recording whether a rate change altered EMI or tenure, and MUST NOT alter past facts
  when terms change.

**Schedules and future outstanding**

- **FR-016**: System MUST show each loan's schedule with past rows from facts and future rows as
  labelled projections computed from the latest verified outstanding, current rate and EMI.
- **FR-017**: System MUST project outstanding principal for any future date, per loan and in total,
  labelled as a projection with its assumptions (starting outstanding and date, rate, EMI, no
  part-payments).
- **FR-018**: A lender-provided schedule MUST be shown alongside the platform's projection with
  differences highlighted.

**Calculators**

- **FR-019**: System MUST provide a part-payment calculator showing, for a chosen amount and date,
  both "reduce EMI" and "reduce tenure" outcomes with new EMI or end date, interest saved, and
  prepayment charges and tax.
- **FR-020**: System MUST provide a foreclosure calculator showing the amount to close on a chosen date
  (principal, interest accrued to that date, charges and tax), labelled as an estimate to confirm with
  the lender.
- **FR-021**: Calculator results MUST state their assumptions, MUST be reproducible from those
  inputs, and MUST NOT create ledger entries, payments or changes to records.

**Gold loans, credit lines, private loans**

- **FR-022**: Gold loans MUST record pledged gold (weight, purity, pledge reference and receipt) and
  expose it to F06 as pledged; interest-only and bullet repayment patterns and renewals MUST be
  supported.
- **FR-022a**: Each gold loan MUST record the lender's maximum loan-to-value; System MUST show the
  current loan-to-value (outstanding principal plus accrued interest, divided by the pledged gold's value
  from F06 at the day's published rate, with its date) and the gold rate at which the warning and the
  lender's limit would be reached; it MUST alert through F10 when the ratio passes the owner's warning
  level (default 70%) and again at the lender's limit. A missing gold rate makes the ratio unknown,
  never zero.
- **FR-023**: Credit lines MUST record limit, drawdowns, repayments and interest, and show available
  limit.
- **FR-024**: Private loans given MUST be receivables (assets) and private loans taken liabilities, to a
  Person; repayments and interest MUST be recorded as for other loans.
- **FR-024a**: Private loans MUST support full loan terms with every term optional: interest (rate,
  simple or compound, how often due), and a commitment of one of these kinds: fixed schedule (EMIs or
  dated instalments), target date only ("within 2 years"), interest-only with no repayment date, or
  best effort with no commitment; the commitment and its wording MUST be stored.
- **FR-024b**: For private loans with a target date or schedule, System MUST suggest what is needed to
  meet the commitment (for example the monthly amount to repay by the target date), show progress
  against it (on track, ahead, behind) and remind the owner through F10 before due dates and the target
  date; suggestions MUST be labelled guidance and MUST NOT create payments or contact the other person.
- **FR-024c**: Agreed interest on private loans MUST accrue on the outstanding amount for the time held,
  be shown as interest due (an F10 obligation when payable periodically), and be income or expense as
  for other loans.

**Refinancing and history**

- **FR-025**: System MUST link a loan to the loan(s) it refinanced or replaced (including balance
  transfers and renewals), matching the old loan's closure to the new loan's disbursal so that nothing
  counts as income or spending other than fees and interest.
- **FR-026**: Closed and refinanced loans MUST keep full history; a loan MUST NOT close until its
  outstanding is zero.

**Tax-relevant records**

- **FR-027**: System MUST provide, per loan and financial year, interest paid and principal repaid from
  recorded facts, with the loan's purpose (for example self-occupied home) and holders, for F14; and
  MUST flag differences against a linked interest certificate.

**General**

- **FR-028**: System MUST NOT initiate any payment, prepayment or foreclosure.
- **FR-029**: Every loan change (terms, rate, split correction, reconciliation, refinancing link,
  closure) MUST write an audit record.
- **FR-030**: Full loan account numbers MUST be stored protected and shown masked.
- **FR-031**: Loan data MUST be visible only to the owning household and isolated from every other
  household.

### Key Entities *(include if feature involves data)*

- **Loan**: type, lender, masked number, sanctioned and disbursed amounts, purpose, repayment pattern,
  repaying account, charge rules, holders and responsibility, lifecycle state, predecessor/successor
  links; backed by a ledger account.
- **Term history**: effective-dated rate (fixed, or benchmark plus spread), EMI, tenure and term
  changes, with whether EMI or tenure changed.
- **Disbursal**: date, amount, recipient (own account, seller, closing another loan).
- **Repayment**: a matched payment split into principal, interest and charges, with status (Derived or
  Verified), payer and EMI status (paid, bounced, overdue).
- **Loan charge**: processing fee, bounce charge, penal interest, prepayment or foreclosure charge,
  with taxes.
- **Statement of account (SOA)**: lender statement for a period with opening and closing principal,
  rows, gate result and reconciliation state.
- **Projection**: computed schedule rows and future outstanding with stated assumptions (never a
  fact).
- **Calculator scenario**: inputs and outputs of a part-payment or foreclosure calculation, with
  assumptions; not saved as a fact.
- **Pledge**: gold pledged against a gold loan (weight, purity, receipt), shared with F06.
- **Interest certificate**: lender's certificate for a financial year, stored in the vault and linked.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After SOA reconciliation, every loan's outstanding principal equals the lender's stated
  closing principal to the paisa in 100% of test cases.
- **SC-002**: Loan principal contributes ₹0.00 to spending in 100% of test cases; interest and charges
  appear as expense exactly.
- **SC-003**: Projected schedules and future outstanding match an independent amortisation
  computation to the paisa (before lender rounding differences) in 100% of test cases.
- **SC-004**: Part-payment and foreclosure calculator results match an independent computation in
  100% of test cases and create 0 ledger entries.
- **SC-005**: The owner can answer "how much do I owe on all loans today, and on 31 March?" in under
  15 seconds from opening the app.
- **SC-006**: 100% of EMIs past their due date without a matched payment are shown as overdue; 0 are
  shown as paid without a match.
- **SC-007**: Importing and reconciling one lender's annual SOA takes the owner under 5 minutes when the
  SOA passes the gate.
- **SC-008**: Refinancing and renewals produce ₹0.00 income and ₹0.00 spending other than fees and
  interest in 100% of test cases.
- **SC-008a**: In seeded gold-price scenarios, 100% of gold loans crossing the warning level or the
  lender's limit raise an alert on the day the published rate crosses it, and loan-to-value figures
  match hand computation in 100% of cases.
- **SC-009**: Cross-household access attempts to loan data are refused in 100% of automated isolation
  tests.

## Assumptions

- **Lender is the authority**: the lender's SOA figures govern principal and interest splits; the
  platform's schedule is a projection until confirmed.
- **SOA readers (clarified 2026-11-28)**: a built-in reader for InCred (from Phase A); other lenders'
  readers are built through the assistant connector as in F03; spreadsheet mapping and manual summary
  entry remain available.
- **Card EMIs**: owned by F19 and shown here read-only (see F19 assumptions).
- **Charges**: prepayment and foreclosure charge rules are recorded per loan by the owner from the loan
  agreement; the system does not assume regulatory rules.
- **Interest computation for projections**: standard reducing-balance monthly amortisation; lenders
  using daily-balance methods may differ slightly, which reconciliation shows.
- **Gold valuation**: the value of pledged gold comes from F06; this feature records only the pledge.
- **Tax**: this feature provides interest and principal figures; F14 decides deductibility.
