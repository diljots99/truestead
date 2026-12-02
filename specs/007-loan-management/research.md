# Research: Loan Management (F05)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each decision follows the format Decision / Rationale / Alternatives considered. F01's decisions
(`specs/001-ledger-core/research.md`, R1–R17), F02's (`specs/002-account-management/research.md`,
R1–R18) and F09's (`specs/003-document-vault/research.md`, R1–R19) still apply. Versions, tooling,
tenancy, audit, idempotency, re-authentication, fact status, dates and the frontend stack are not
repeated here.

**Naming**: the spec directory is `007-loan-management`; the feature is F05 in the catalogue and the
code lives in a new `pfm.loans` module.

Items marked **OPEN** are not guessed. Each is recorded with the interim default the plan uses, and
is collected in plan.md under "Open questions".

## R1. Module placement: new `pfm.loans` module

- **Decision**: A new module `pfm.loans` (domain, application, infrastructure, api). It reaches the
  ledger only through `pfm.ledger.application`, accounts through `pfm.accounts.application`,
  documents through `pfm.documents.application`, and identity and audit through their application
  layers. It never imports another module's models. It publishes domain events (`LoanOverdue`,
  `LoanAlertRaised`, `LoanClosed`, `PledgeChanged`) that F10 and F06 consume; it imports neither.
- **Rationale**: Principle VII names `loans` as a bounded context. Amortisation, allocation and
  commitment rules are plain-Python domain code with no Django import.
- **Alternatives considered**: growing `pfm.accounts` (loans carry their own terms history,
  schedules, calculators and SOA reconciliation; that would turn accounts into a catch-all);
  keeping loans inside the ledger (the ledger must stay free of business products).

## R2. Loans are F02 financial accounts with a `loan` detail record

- **Decision**: Every loan is backed by exactly one F02 `FinancialAccount`, which is in turn backed
  by exactly one F01 ledger account: a liability for loans taken, an asset for loans given. F02's
  type enum gains two values, `loan` (liability) and `loan_receivable` (asset, loans given to a
  person). The loan's product type (home, personal, gold, vehicle, education, LAP, credit line,
  private taken, private given) lives in `loans.loan.kind`. F02 keeps holders, responsibility
  shares (effective-dated), lifecycle (closing rule: not closable while the balance is not zero),
  visibility and the "held in someone else's name" flag; `pfm.loans` owns everything specific to
  credit. This is a small, named extension of F02, listed in plan.md and flagged OPEN (Q1) for the
  F02 owner to accept.
- **Rationale**: FR-001 and Edge Case "Joint home loan" require F02 holder rules. Reusing them
  keeps one home for holdings (Principle I) and one closing rule (spec edge case "cannot close until
  outstanding is zero"). F02's transfer proposals, coverage and statements are not used for loans:
  loan statements are SOAs (R10), not bank statements, so the F02 `Statement` table is not reused.
- **Alternatives considered**: loans as plain ledger accounts with their own holder tables (would
  duplicate F02 share versions and the visibility port); a generic "account kind" plug-in registry
  in F02 (more machinery than two enum values; rejected as YAGNI).

## R3. Outstanding is never stored: computed from the ledger, with a status

- **Decision**:
  - **Outstanding principal** on any date = the balance of the loan's ledger account on that date
    (liability: credits − debits). `pfm.loans` stores no balance (Principle I).
  - **Status**: `Verified` when the latest SOA reconciliation for the loan (R11) covers a date ≥ the
    as-of date or the balance has not moved since it; otherwise `Derived` when the loan has a
    posted opening balance; `Unknown` when the loan has no opening balance and no disbursal posted
    ("Add a loan whose outstanding is not known", US1 scenario 3). Unknown never renders as ₹0.00
    (FR-004). Shown with its as-of date.
  - **Sanctioned but undisbursed** is `loan.sanctioned_amount − sum(disbursals)`, shown separately and
    never in the debt total.
  - **Accrued interest** (interest since the last payment) is computed on read, labelled `Derived`,
    and not posted (R6). It is part of the loan-to-value numerator (R17) and the foreclosure
    estimate (R14).
- **Rationale**: One home per fact (Principle I) and proof from the ledger (Principle II).
- **Alternatives considered**: a stored `outstanding` column refreshed on each EMI (a second copy that
  can drift); posting month-end interest accrual entries (see R6).

## R4. Repayment model: a bank debit is reclassified into principal, interest and charges

- **Decision**:
  - The EMI debit arrives in the bank account the usual way (manual entry now, F03 import later) as
    a normal entry. `pfm.loans` **matches** it to an expected EMI and then **allocates** it:
    `ledger.application.reclassify_split(entry_line, targets=[principal → loan account, interest →
    interest-expense account + category tag, charge parts → fee expense accounts + tags, GST on
    charges → tax-on-fees expense])`. This is one atomic ledger operation that reverses nothing: it
    moves the single debit line into several target lines, linked to the original entry, status
    `Derived` (F01 Reclassification template, extended to many target lines; the "Loan payment"
    template (D loan liability principal + D interest expense / C savings) is what the result looks
    like). When the bank debit is first entered through the loans screen, the "Loan payment"
    template is posted directly with the split.
  - **Split source, in order**: lender figure (an SOA row or the owner typing the lender's split) →
    `Verified` once an SOA confirms it; otherwise the platform's schedule → `Derived` (FR-007).
  - **Correction** (SOA differs): `ledger.application.reclassify_split` again between principal,
    interest and charges, linked to the SOA. No edit. A locked period posts in the earliest open
    month (F01 rule) linked to the SOA (spec edge case).
  - **Payer** (FR-009): `repayment.payer_person_id` and, when the payer's account is untracked, the
    payment is posted as an own-account-free contribution: D loan liability / C `Payables to persons`
    for the payer, so the loan falls but no owned bank account moves. The owner's responsibility shares
    then apply on top (F02 R3).
  - **Principal is never an expense**: the only expense lines are interest and charges (SC-002).
    A property test asserts no loan posting ever debits an expense account by the principal part.
  - **Status of an EMI** (derived, not stored): `paid` = matched entry exists; `bounced` = a matched
    bounce charge and no payment for the occurrence, then `paid` on the later represent date (the
    expected entry keeps the original due date and gains `paid_on`); `overdue` = due date passed,
    nothing matched; `upcoming` otherwise (FR-008, SC-006).
- **Rationale**: Reuses F01's reclassification (immutability, Principle II) and its loan-payment
  template, so principal and interest stay separate (B-002).
- **Alternatives considered**: reversing and reposting the whole bank entry (touches the bank's
  statement-proved line); a separate `loan_payment` posting only (does not cover F03-imported debits).
- **Ledger extension needed**: `reclassify_split` with N target lines and a "payer is not an owned
  account" variant. Listed in plan.md.

## R5. EMIs as F01 recurring items

- **Decision**: Each EMI-pattern loan owns one F01 `RecurringItem` (kind `transfer`, from the repaying
  account to the loan account, monthly, `anchor_day` = EMI day, amount = current EMI). `pfm.loans`
  keeps the item in step with the loan's term history (R7) by calling the F01 recurring application
  service; it rewrites only `upcoming` rows (F01 R11). Interest-only and credit-line loans use an
  amount-varies item (amount null). Private loans with interest due periodically get an amount-varies
  item for the interest due (FR-024c).
- **Rationale**: FR-010 and F01 R11 (expected entries are never facts).
- **Alternatives considered**: a loan-specific schedule table that feeds F10 (duplicates F01).

## R6. Interest: cash basis in the ledger, accrual shown but not posted

- **Decision**: Interest becomes an expense (or income, for private loans given) when paid or
  capitalised, exactly as the lender charges it (the SOA governs). Accrued-but-unpaid interest is
  computed on read (R3) and shown as a labelled `Derived` figure on the loan and inside "what do I
  owe" as a separate line, but is not posted as a liability. **OPEN Q3**: whether the owner wants
  month-end accrual postings so net worth includes accrued interest; the interim answer is no.
- **Rationale**: Posting accruals creates entries the lender never confirms, which Principle II
  forbids as facts, and the lender's statement is the authority. Cash basis matches how F01 treats
  every other expense.
- **Alternatives considered**: monthly accrual journal entries with reversal (more entries to
  reconcile and to correct when the SOA differs).

## R7. Terms and rate history: append-only, effective-dated versions

- **Decision**: `loan_term_version(loan, effective_from, rate_kind, fixed_rate | benchmark + spread,
  effective_rate, emi_amount, tenure_months_remaining, kind_of_change, reason)`. The version valid on
  date D is the latest with `effective_from ≤ D`. A rate change records `kind_of_change`:
  `emi_kept_tenure_changed`, `emi_changed_tenure_kept`, `moratorium`, `other`. History is never edited;
  a correction is a new version with the same date flagged `supersedes`. Past EMIs are unaffected
  because their splits are facts. Moratorium or EMI holiday is a term version with
  `kind_of_change = moratorium` and an optional `capitalised_interest` that posts as D interest expense
  / C loan liability only when the SOA shows it (spec edge case). Benchmarks (repo and similar) are
  stored as a name plus the owner-entered current value; no rate feed (YAGNI, no external data).
  **Possible unrecorded rate change** (FR-014): when reconciling, the implied rate from an SOA
  period's interest is compared with the recorded rate; a difference above a tolerance
  (per-household setting, default 0.05 percentage points) raises a flag (US4 scenario 4).
- **Rationale**: Same append-only pattern as F02 holdings. FR-015.
- **Alternatives considered**: mutable current-terms columns with a changes log (past dates lose
  their terms); fetching benchmark rates from the RBI (outside scope; sends no data but adds a
  dependency for a number the lender already tells the owner).

## R8. Amortisation engine: one pure-Python domain module

- **Decision**: `pfm.loans.domain.amortisation` is the only place schedules are computed. Inputs:
  starting outstanding and date, a list of term versions from that date, an interest method, and
  optional events (part-payments). Outputs: rows `(due_date, opening, interest, principal,
  closing, emi)`, end date, and total interest.
  - **Methods**: `monthly_reducing` (default, spec Assumption: interest = outstanding × annual rate /
    12), `daily_actual_365` (interest = outstanding × rate × days / 365, for gold, credit lines,
    private loans and lenders who use daily balance), selected per loan (Q2).
  - **Rounding**: full precision internally; each row's interest rounded to the paisa
    `ROUND_HALF_UP` at the row boundary and principal = EMI − interest; the final row clears the
    residual. `emi_rounding` per loan (`nearest`, `up`) covers lenders that round the EMI up.
  - **Closed-form EMI** `P·r·(1+r)^n / ((1+r)^n − 1)` uses `Decimal` with a context of 28 digits and
    integer exponentiation (no float, no `**` with a non-integer).
  - A **second, independent implementation** lives in tests only (a naive loop with `Fraction`) as the
    SC-003 oracle, so the engine is never checked against itself.
  - Projections are not stored: they are computed on read from the latest verified outstanding, the
    term version in force and the household's loan settings.
  - If rate, tenure/EMI or starting outstanding is Unknown, the engine is not called and the API
    returns `projection: null, reason` (FR-004).
- **Rationale**: SC-003 needs a deterministic, testable single engine. KISS: no schedule table to keep
  in sync.
- **Alternatives considered**: persisting a schedule (stale after every rate change or part-payment);
  a third-party finance library (float-based).

## R9. Schedule view and lender-provided schedule

- **Decision**: The schedule endpoint returns past rows from facts (the loan's repayments, grouped by
  occurrence) and future rows from the engine, each row flagged `fact` or `projection`. A
  lender-provided schedule is a vault document linked to the loan; its rows can be entered through a
  spreadsheet mapping or the same SOA-reader path (kind `repayment_schedule`, R10) into
  `lender_schedule_row`; the schedule view shows both columns and highlights differences over a
  tolerance. **OPEN Q9**: only spreadsheet and manual entry are planned for lender schedules in v1;
  PDF schedules go through the reader path only if F03's reader interface supports the kind (Q5).
- **Rationale**: FR-016 and FR-018. Keeps facts and projections visibly distinct.
- **Alternatives considered**: treating the lender schedule as the projection (it is a lender
  document, not the platform's computation, and goes stale).

## R10. SOA import: the F03 reader pattern with a new document kind

- **Decision**:
  - SOA files go to the F09 vault first (original unaltered, fingerprinted). Parsing then uses the
    **F03 reading engine** (declarative, deterministic, versioned readers; built-in InCred reader;
    household readers built by the owner's assistant through the F03 connector; optional AI reading
    with the owner's key; manual summary entry). F05 adds one **document kind**, `loan_soa`
    (and `repayment_schedule`), to the F03 registry with its own extracted-record shape
    (period, opening principal, closing principal, rows of kind `emi`, `disbursal`, `charge`,
    `rate_change`, `capitalisation`, `adjustment`, each with date, amount parts and reference) and
    its own **gate**: `opening + disbursals − principal repaid ± capitalised interest ± adjustments =
    closing` to the paisa (FR-011). A failure goes to the F03 review queue and posts nothing.
  - `pfm.loans` implements a `LoanSoaKind` adapter in the F03 registry (registered in `apps.py`, as
    F09's link-target registry does) so F03 never imports loans and loans never imports F03 internals.
  - **Readers saved only when every sample passes the loan gate** (FR-011a) is F03's rule applied with
    this kind's gate.
  - Manual entry: the owner types the period summary (opening, closing, totals) and optionally rows;
    the same gate runs on the typed rows; if only a summary is entered the gate is the summary
    identity itself.
  - **OPEN Q5**: F03 has a spec but no plan. This plan assumes the registry port
    `pfm.ingestion.application.kinds.register(kind)` with `gate(extracted) → GateResult`,
    `apply(extracted, import_id)` and a reader-definition schema; the F03 plan must confirm or amend
    it. Until F03 is built, SOAs enter by manual summary entry or spreadsheet mapping, and all F05
    reconciliation works.
  - The built-in **InCred** reader is delivered with F05 using anonymised InCred SOAs from Phase A
    (golden-file tests, Principle IX). No real statement enters the repo; fixtures go under
    `tests/fixtures/anonymised/f05/`.
- **Rationale**: Spec clarification of 2026-11-28 and FR-011a. One reading engine, one review queue,
  one set of reader rules (DRY).
- **Alternatives considered**: a separate SOA parser in `pfm.loans` (duplicates the engine and the
  connector); AI-only reading (non-deterministic, forbidden as default by F03).

## R11. SOA reconciliation

- **Decision**:
  - **Tables**: `loan_soa` (one per period, linked to the vault document, gate result, state
    `imported` / `reconciling` / `reconciled` / `broken`), `loan_soa_row`, and `soa_match`
    (append-only: row ↔ ledger entry, state proposed/confirmed/rejected).
  - **Matching**: each SOA row is matched to a recorded repayment, charge or disbursal by date within
    a window (setting, default 3 days), amount (total and parts) and reference. Candidate order and
    reasons are shown. Unmatched rows are listed with the question "How was this paid?" with choices
    (paid from account X: create entry; paid by another person: record payer; ignore with reason); nothing
    is assumed (FR-013, US3 scenario 5).
  - **Differences**: for each matched row whose principal or interest differs from the platform split,
    a proposed correction is shown; on owner confirmation the platform applies `reclassify_split`
    (R4) and the split's status becomes `Verified`. Bulk confirm is available.
  - **Reconciled** = after confirmations, the ledger balance of the loan account at the SOA's closing
    date equals the SOA's closing principal exactly. Otherwise the loan stays `reconciling` and the
    remaining difference with likely causes (missing disbursal, unrecorded charge, unmatched rows)
    is shown, as F02's reconcile screen does.
  - **Break detection**: F02's synchronous `EntriesPosted` event also notifies `pfm.loans`: a posting
    dated at or before a reconciled SOA's closing date on the loan account marks that SOA `broken`
    in the same transaction (reuse of F02 R6).
  - **Several loans in one statement**: one `loan_soa` per loan, created by the import split on the
    loan number (masked match through the blind index, R12).
- **Rationale**: FR-012, FR-013, SC-001, SC-007.
- **Alternatives considered**: auto-correcting on import (Principle II and VI: corrections need the
  owner); fuzzy amount matching without references (more false matches; proposals show reasons
  instead).

## R12. Loan numbers and tax-relevant identifiers

- **Decision**: The full loan number is encrypted with the same per-tenant AES-256-GCM key service
  F02 uses for account numbers (`pfm.common.crypto`, moved by F02 if not already there), stored with
  `last4` and a keyed blind index used to route SOA rows to the right loan. Only `last4` is ever
  serialised; reveal uses the F02 re-auth, audited, rate-limited path (FR-030). PAN is not stored in
  this feature.
- **Rationale**: Principle X, FR-030. Reuse, not reinvention.
- **Alternatives considered**: storing the number in plain text and masking in the UI (a dump would
  expose it).

## R13. Part-payment calculator

- **Decision**: A stateless application service `calculators.part_payment(loan_id, amount, date,
  options)` reads the loan's verified outstanding, term version, charge rules and method; it calls the
  amortisation engine twice (R8): **reduce tenure** (EMI kept, new end date) and **reduce EMI** (end
  date kept, new EMI by the closed form). Output per option: new EMI, new end date, total interest
  remaining before and after, interest saved, prepayment charge and tax, net saving = saving − charge
  − tax. Charge rule per loan (recorded by the owner from the agreement, no assumed regulation):
  `{percent_of_amount, tax_percent_on_charge, free_amount_per_year, applies_when: always | only_part |
  only_foreclosure | fixed_rate_only, minimum_charge}`. The response carries `assumptions[]` (rate
  stays constant, payment date, charge rule used, no other part-payments, method) and echoes inputs so
  the result is reproducible (FR-021). The endpoint is a `POST` that creates nothing: no idempotency
  key, no ledger entry, no audit write of a change (an audit read-event is not written; calculators are
  not financial changes). A test asserts the ledger row counts are unchanged. Results are never
  saved as facts; the UI may keep the last inputs in browser state only.
- **Rationale**: FR-019, FR-021, SC-004, Principle VI.
- **Alternatives considered**: saving scenarios for later comparison (spec says not saved as a fact;
  a saved-scenarios feature can come later); GET with query params (long, awkward for options).

## R14. Foreclosure calculator

- **Decision**: `calculators.foreclosure(loan_id, date)` = outstanding principal projected to the
  date (from the last verified outstanding along the schedule, assuming EMIs up to the date are paid on
  time) + interest accrued from the last paid instalment to the date (method per loan, R8) +
  foreclosure charge and tax from the charge rule. The result is labelled "estimate, confirm with the
  lender", shows each part and its assumptions, and flags when the date is before the next EMI date.
- **Rationale**: FR-020.
- **Alternatives considered**: using the last SOA's "foreclosure amount" line only (not available for
  every lender, and stale).

## R15. Recording an actual part-payment or foreclosure

- **Decision**: An actual prepayment is an ordinary repayment (R4) flagged `kind = part_payment`
  or `foreclosure`. After recording, the owner records `effect` (`emi_reduced` / `tenure_reduced` /
  `closed`) as a term version (R7) from the effective date; the SOA later confirms it (US6 scenario 5).
  Closure: the loan can enter `closed` only when its ledger balance is exactly zero (F02 closing rule,
  FR-026); a residual few days' interest is posted as the final interest and then the balance is
  zero.
- **Rationale**: FR-026; keeps one code path for repayments.
- **Alternatives considered**: a dedicated prepayment posting (duplicates R4).

## R16. Disbursals

- **Decision**: `disbursal(loan, date, amount, recipient_kind)` with posting templates, each one named in
  `ledger.domain.templates`:
  - `loan_disbursal_to_account`: D owner's bank account / C loan liability (money received).
  - `loan_disbursal_to_party`: D `Loan-funded purchases pending asset` (system asset account, R16a) / C loan
    liability: builder, dealer or seller paid directly (FR-005, US8 scenario 3). F15 (asset register)
    later moves the pending amount to the asset it records.
  - `loan_disbursal_refinance`: D old loan liability (balance cleared) + D bank account (top-up) + D
    fees expense / C new loan liability (gross) (US8 scenario 1).
  - Private loan **given** is the mirror: D `loan_receivable` asset / C bank. Private loan **taken**
    is a disbursal into the owner's account (D bank / C liability).
  - Partly disbursed loans carry several disbursals (edge case); outstanding counts disbursed only.
  - Credit-line drawdowns are disbursals with `recipient_kind = own_account` repeated; repayments are
    ordinary repayments (US7 scenario 4).
  - **R16a OPEN Q4**: the system account for purchases funded directly by a lender is an interim
    design; F15 (specs/017-asset-register-warranty) has no plan yet and may prefer to post the asset
    itself.
- **Rationale**: FR-005, SC-008; nothing becomes income or spending.
- **Alternatives considered**: posting the asset directly (F15 does not exist yet).

## R17. Gold loans, pledges and loan-to-value

- **Decision**:
  - `pledge(loan, description, weight_grams NUMERIC(12,3), purity (karat or fineness), receipt_document_id,
    pledge_ref, state active|released, released_on)`. The pledge is the loan module's record; F06 reads
    it through `pfm.loans.application.pledges.list_active()` (a public read DTO) and treats the gold as
    pledged, not freely available. F06 owns the value of gold (rates, holdings); F05 never computes a
    gold price (spec, Assumptions).
  - **Port**: `GoldValuation.value(weight_grams, purity, as_of)` returns `(value, rate_per_gram, rate_date)`
    or Unknown. F06's adapter implements it; until F06 exists a null adapter returns Unknown and the
    LTV shows "unknown", never 0 (FR-022a).
  - **LTV** = (outstanding principal + accrued interest) / pledged value, shown with the rate date.
    **Trigger rates** = the per-gram rate at which LTV reaches the warning level and the lender's
    maximum: `(outstanding + accrued) / (maxLTV × weight_pure_factor)` solved per purity, computed
    with `Decimal`; example in the spec (₹1,50,000 vs 40 g 22 ct at ₹7,150: 52.4%; warning at about
    ₹5,357/g) is a test vector.
  - **Alerts**: evaluated on `GoldRatePublished` (event from F06; port until F06 exists) and by a daily
    Celery beat fallback. A crossing raises `LoanAlertRaised(kind=ltv_warning|ltv_limit)` once per
    crossing (state kept in `loan_alert_state` to avoid repeats; re-arms when the ratio falls back
    below the level by a hysteresis of 1 percentage point). F10 delivers it.
  - **Renewal** (US7 scenario 3): a new loan with `predecessor_loan_id`, the pledge moved by
    `pledge.loan_id` change recorded as a pledge history row, never edited in place.
  - Interest-only / bullet repayment pattern: repayments with `principal = 0` leave outstanding
    unchanged; maturity date and bullet amount are loan fields.
- **Rationale**: FR-022, FR-022a, SC-008a.
- **Alternatives considered**: F05 owning gold prices (duplicates F06); computing LTV on principal
  only (understates the risk the lender watches).

## R18. Credit lines

- **Decision**: `credit_line` fields on the loan: `limit_amount`, `limit_valid_to`, `interest_method`
  (daily balance), `billing_day`. Available limit = limit − outstanding principal (computed). Interest
  is posted when charged (R6). A drawdown over the limit is refused as a warning the owner can
  override ("the lender may refuse"); the limit is a fact copied from the sanction letter, not
  enforced by the platform. **OPEN Q10**: whether interest is billed monthly on a fixed day or
  at each drawdown differs by lender; v1 records interest as the lender charges it.
- **Rationale**: FR-023.
- **Alternatives considered**: enforcing the limit (the lender, not the platform, decides).

## R19. Private loans: terms, commitments, suggestions and interest

- **Decision**:
  - A private loan has optional terms: `interest_rate`, `interest_kind` (`simple`, `compound`),
    `interest_due` (`monthly`, `quarterly`, `yearly`, `at_end`, `none`), and a **commitment** of kind
    `fixed_schedule`, `target_date`, `interest_only`, `best_effort`, plus the owner's own `commitment_text`
    (FR-024a). Every field is nullable; null means unknown/not agreed, never zero.
  - **Interest accrual**: computed on read with the daily method on the outstanding principal for the
    days held (compound adds periodic capitalisation at `interest_due` boundaries). Interest due is
    exposed as an F01 amount-varies recurring item when payable periodically (FR-024c). Interest paid or
    received posts per R6; for a loan given it is income, for a loan taken an expense.
  - **Allocation of an ad hoc repayment** (US7 scenario 8): interest due first, then principal
    (domain function `allocate_private_payment`), unless the owner overrides at entry time.
  - **Suggestion** (FR-024b): pure function `suggest_commitment_payment(outstanding, target_date,
    today, rate?, method)` returns the monthly amount to reach zero by the target date (with interest
    when agreed), the progress state (`ahead`, `on_track`, `behind`) by comparing the recorded
    repayments with a straight-line plan, and next reminder dates. Labelled "guidance". It creates no
    payment and contacts nobody. Reminders go out as F10 obligations/events at a lead time setting
    (default 7 days before each due date and 30 days before the target date).
  - Loans given show on the "what do I own" side (receivable asset); loans taken on "what do I owe".
    Repayments reduce them; a write-off is an expense reclassification by the owner (not automatic).
- **Rationale**: FR-024, FR-024a–c; B-002.
- **Alternatives considered**: a separate module for informal loans (same ledger events; one module
  keeps the loan list unified).

## R20. Refinancing, balance transfer, renewal

- **Decision**: `loan_link(old_loan, new_loan, kind refinance|balance_transfer|renewal|top_up, date)`
  is append-only. The atomic operation `record_refinance` posts the `loan_disbursal_refinance`
  template (R16) so the old loan reaches zero from the new loan's disbursal and any cash difference
  goes to the owner's account; processing and foreclosure fees post as fee expenses. After it, the
  old loan can be closed (F02). History of both loans remains readable. A balance transfer to another
  lender uses the same operation with `kind = balance_transfer`.
- **Rationale**: FR-025, SC-008.
- **Alternatives considered**: matching two separate transfers after the fact (the owner would see
  intermediate income/spending until matched; the atomic template avoids it, and a manual
  "link existing entries" fallback is offered for history already recorded).

## R21. Charges

- **Decision**: `loan_charge(loan, kind, date, amount, tax_amount, entry_id)` where kind is
  `processing_fee`, `bounce`, `penal_interest`, `prepayment`, `foreclosure`, `late_fee`, `other`.
  Charges post as fee expenses with a category from the F01 starter tree (a "Loan charges" subtree
  added in the category template, like F02 R9) and tax as a separate line (`tax_on_fees`). Bounce and
  penal charges are "loan costs" in the loan's cost summary (US2 scenario 3). Not part of principal.
- **Rationale**: FR-006.
- **Alternatives considered**: a single "fees" tag (loses the kind and the SOA match).

## R22. Tax-relevant records

- **Decision**: `GET /loans/{id}/tax-summary?fy=2026-27` returns, from facts only (Verified, Derived
  separately flagged), interest paid and principal repaid in the financial year, the loan's `purpose`
  (`self_occupied`, `let_out`, `education`, `business_personal`... a small enum; **OPEN Q7**: the exact
  purpose list belongs to F14), and holders and responsibility shares in force during the year.
  `interest_certificate(loan, fy, interest, principal, document_id)` stores the lender's certificate
  figures (entered by the owner or read through the same reader path) and the summary shows the
  difference and a flag. F14 reads the summary through `pfm.loans.application.tax`.
- **Rationale**: FR-027; F14 decides deductibility (spec).
- **Alternatives considered**: computing deductions here (out of scope).

## R23. Card EMIs (read-only)

- **Decision**: `pfm.loans.application.loan_list` merges the loans with F19's EMI plans via a
  read port `CardEmiSource.list(as_of)` returning DTOs (plan id, card, lender, remaining principal,
  EMI, remaining instalments, next due, status, source `card_emi`). The rows are marked "Card EMI"
  with a link into F19 and are counted in totals and projections using F19's own plan data (US5
  scenario 4). F05 never writes card EMIs. **OPEN Q6**: F19's plan has not been written; the DTO is the
  assumed interface. Until F19 exists the source returns an empty list.
- **Rationale**: Spec Assumption "Card EMIs: owned by F19".
- **Alternatives considered**: duplicating card EMIs as loans (double counting, Principle II).

## R24. Totals and "owe today and on 31 March"

- **Decision**: `GET /loans/totals?as_of=` returns total outstanding principal per status bucket
  (Verified, Derived, Unknown count) in INR plus a per-loan list; for future dates it sums per-loan
  projections (R8) plus card EMI projections, labelled projection. Unknown loans are listed and
  excluded from the sum with a visible "excludes N loans with unknown outstanding" line, never added as
  zero. "Mine" figures follow F02 basis (`responsibility` default or `legal`) using F02 share allocation.
  Foreign-currency loans (rare) show their own currency and an INR value with the F02 rate freshness
  line; none are expected in v1. SC-005 (under 15 seconds) is a UI test: totals page loads the headline
  with both dates.
- **Rationale**: FR-003, FR-017, Principle I.
- **Alternatives considered**: a stored totals table (second copy).

## R25. API shape and contract

- **Decision**: Contract first in [contracts/openapi.yaml](contracts/openapi.yaml). Resources: `loans`,
  nested `terms`, `disbursals`, `repayments`, `charges`, `expected-emis`, `soas`, `pledges`,
  `commitment`, `links`, `interest-certificates`, `schedule`, `projection`; top-level `loans/totals`,
  `calculators/part-payment`, `calculators/foreclosure`, the SOA match endpoints under `soas/{id}/matches/*`, `pledges/{id}/release` and `reopen`. Creating POSTs take
  `Idempotency-Key`; the two calculator POSTs do not (they create nothing). No delete endpoints for
  loans, repayments, charges, terms or SOAs (close, correct by reclassification, supersede). No field
  accepts or returns a password, PIN, CVV or OTP. Money is `{amount, currency}`; rates and
  percentages are decimal strings.
- **Rationale**: Principle VIII.
- **Alternatives considered**: GraphQL (not in the stack).

## R26. Frontend

- **Decision**: Routes: `/loans` (list grouped by kind, totals bar with "today" and "on a chosen date",
  card EMIs labelled), `/loans/new` (three steps: what and who, terms, opening outstanding), `/loans/[id]`
  with Tabs: Overview, Schedule, Payments, Rates, Statements, Charges, Documents; for gold loans an LTV
  panel; for private loans a Commitment panel; `/loans/[id]/soa/[soaId]` (reconcile screen),
  `/loans/calculators` (part-payment and foreclosure), `/loans/[id]/history` for closed and refinanced
  loans.
  - **No new design-system component** is proposed. Needed visuals are compositions of the inventory
    (Table, Card, Badge, Tabs, Dialog, Drawer, Alert, Empty State, Money, FactStatusBadge, Freshness
    line, Form layout): `LoanCard`, `ScheduleTable` (Table with a "Fact" or "Projection" Badge in each
    row, text label and icon, never colour alone), `ProjectionBanner` (Alert stating assumptions),
    `SoaReconcilePanel` (as F02's ReconcilePanel), `CalculatorForm`, `LtvPanel` (Card, Money, Badge,
    trigger rates as text). If any of them needs a pattern the inventory lacks, it must be justified here
    first (Principle XII). A UI tokens/axe check runs in light and dark mode.
  - Copy follows the voice rules: "Unknown" never "₹0.00"; "Projection", "Estimate, confirm with the lender"
    and "Guidance" labels; plain words for principal ("the part that reduces what you owe") and
    interest.
- **Rationale**: Principles V and XII.
- **Alternatives considered**: a dedicated chart component for amortisation (a chart is not in the
  inventory; the schedule table plus totals meets the spec; a chart can be added in F10/F13 if wanted).

## R27. Test strategy (additions to F01 R17, F02 R17)

- **Decision**:
  - **Unit** (domain, fakes): amortisation (both methods, rounding, rate-change, moratorium, part-payment),
    allocation, commitment suggestions, LTV and trigger rates, charge rules, status derivation.
  - **Property-based (Hypothesis)**: (1) schedule closes to exactly zero with the final-row residual and
    sum(principal) = starting outstanding; (2) every repayment split has principal + interest +
    charges = payment to the paisa and loan principal never touches an expense account (SC-002);
    (3) the engine equals the independent `Fraction` oracle within one paisa per row before rounding
    and exactly after the documented rounding (SC-003); (4) part-payment "reduce tenure" never ends
    later than the original, "reduce EMI" never exceeds the original EMI; (5) refinancing posts net
    income and spending of zero other than fees (SC-008); (6) an unknown input never yields a
    projection (FR-004); (7) a reconciled SOA's balance equals the closing principal (SC-001).
  - **Integration (real PostgreSQL)**: RLS, append-only triggers, the break-detection event, split
    reclassification atomicity, recurring-item sync, no ledger rows created by a calculator call.
  - **Golden-file**: InCred SOA reader (anonymised), spreadsheet mapping.
  - **Contract** (schemathesis), **isolation** (cross-tenant and cross-member on every endpoint,
    SC-009), **boundary** (import-linter).
  - **Acceptance**: the spec's numeric examples as vectors (₹32,40,000 at 8.50% EMI ₹32,500: interest
    ₹22,950.00, principal ₹9,550.00; ₹4,80,000 at 13.5% with ₹2,00,000 part-payment; the gold LTV
    52.4% case; the ₹1,20,000 friend loan "within 2 years" about ₹5,000 a month).
  - **Frontend**: Vitest and Testing Library for components; Playwright with axe for add loan → record
    EMI → import SOA → reconcile → project → calculator; SC-005 timing test.
  - **Performance**: totals for 10 loans with projections to a date under 1 s; one loan's 360-row
    schedule under 300 ms; a 12-month SOA reconciliation proposal under 2 s.
  - 100% line and branch coverage (Principle IX).
- **Rationale**: Principle IX and the success criteria.

## R28. Settings

- **Decision**: Per-household `loan_settings`: SOA match window (days, default 3), rate-change tolerance
  (percentage points, default 0.05), LTV warning level (default 70%, overridable per loan), reminder
  lead times, default interest method, EMI rounding. Stored per tenant, never in code (Principle XI).
- **Rationale**: Principle XI; spec "owner's warning level (default 70%)".
- **Alternatives considered**: constants in code (breaks Principle XI).
