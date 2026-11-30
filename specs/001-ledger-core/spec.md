# Feature Specification: Ledger Core (Personal Accounting)

**Feature Branch**: `001-ledger-core` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Build feature specs from .specify/memory/constitution.md, docs/requirements/feature-catalogue.md and docs/requirements/requirements-register.md". This spec covers **F01 Ledger core**, the first feature in the catalogue's build order.

**Traces to**: R-007 (Personal Accounting), R-050, R-051, R-052, R-053, R-054, R-060, B-001, B-002, B-004. Constitution Principles I, II, IV (primary), V, IX, X, XI.

**Owner's sub-features (verbatim from the catalogue)**: double-entry bookkeeping; income and expense categorization; split transactions; recurring transactions; transfers and adjustments; journal entries; transaction attachments and notes.

## Overview

The ledger core is the single book of record that every other feature posts through (accounts,
ingestion, loans, cards, investments, bills, reports). It lets the owner record every money event
in plain language ("I paid ₹450 for groceries from my HDFC savings"), while the system keeps a
complete, balanced, double-entry record behind it. Posted facts are never edited; mistakes are
corrected by reversal. Every figure can be traced back to who entered it, from what evidence, and
when.

## Clarifications

### Session 2026-11-28

- Q: When a posted transaction gets a category for the first time, or its category changes, how
  should the ledger record that? → A: As an audited category tag: the category is a separate,
  versioned classification of the posted income or expense line; the posted entry (amounts, dates,
  ledger accounts, lines) never changes, and no reclassification entry is posted for a category change.
- Q: What status should an entry the owner types in with no receipt or statement behind it get?
  → A: Inferred until proven (by a statement line, attached receipt, reconciliation or cash count),
  then Verified. Inferred is informational only: such entries count in full in every balance, total
  and calculation, exactly like Verified ones, and are never discounted, excluded or treated as
  unknown.
- Q: When other household members sign in, what can they do in the ledger? → A: Per-member access:
  the owner sees and changes everything; each other member sees and changes only entries on accounts
  they hold or are responsible for, can add data and context (notes, attachments, categories, entries)
  within that, and every member action is recorded in a full audit log.
- Q: How should a month get locked so its figures become final? → A: Locking is an optional owner
  setting, off by default; late entries are allowed in any unlocked past month and reports update.
  Owners who prefer final records can turn locking on and lock months themselves (prompted when a
  month is fully reconciled).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Record an everyday income or expense (Priority: P1)

The owner records a single money event, such as a grocery purchase paid from a savings account or a
salary credit, by choosing the account the money moved through, the amount, the date, the payee and
a category. They do not need to know debits and credits. The system turns it into a balanced
double-entry record and updates the affected balances.

**Why this priority**: Without the ability to record a balanced fact, nothing else in the platform
can exist. This is the minimum viable ledger.

**Independent Test**: Set up a savings account with an opening balance, record one expense and one
income, and confirm the account balance, the category totals and the trial balance (which must net
to zero) are all correct.

**Acceptance Scenarios**:

1. **Given** a savings account with an opening balance of ₹10,000.00, **When** the owner records a
   ₹450.00 grocery expense from it, **Then** the account balance shows ₹9,550.00, the Groceries
   category shows ₹450.00 spent, and the trial balance nets to zero.
2. **Given** the owner is recording an entry, **When** the lines do not balance (for example a
   manually entered journal with ₹1,000 debited and ₹900 credited), **Then** the system refuses to
   post it, explains the ₹100.00 difference in plain language, and keeps it as an editable draft.
3. **Given** a recorded expense, **When** the owner opens it, **Then** they see the plain-language
   view by default and can reach the full debit/credit lines in one click.
4. **Given** an expense recorded without a category, **When** it is saved, **Then** it is posted with
   the category "Uncategorised", appears in the uncategorised review list, and is never hidden from
   totals.

---

### User Story 2 - Correct a mistake by reversal, never by editing (Priority: P1)

The owner discovers a posted entry is wrong (wrong amount, date or account). They choose "correct",
enter the right values, and the system posts a reversal of the original plus a new corrected entry,
linked together. The original remains visible in history. A wrong category is fixed by changing the
line's category tag, which needs no reversal (scenario 4).

**Why this priority**: Immutability with reversal is a non-negotiable constitution rule (Principle
II). Without it the ledger cannot be trusted or audited.

**Independent Test**: Post an entry, correct its amount, and confirm the original, the reversal and
the replacement all exist and are linked, balances reflect only the corrected amount, and the audit
history records who made the correction and why.

**Acceptance Scenarios**:

1. **Given** a posted ₹450.00 grocery expense, **When** the owner corrects the amount to ₹540.00,
   **Then** the ledger contains the original, a reversal of ₹450.00 and a new ₹540.00 entry, linked
   as one correction, and the account balance reflects only ₹540.00 spent.
2. **Given** a posted entry, **When** anyone attempts to change its amount, date, account or lines
   directly, **Then** the change is refused.
3. **Given** a posted entry is reversed, **When** the reversal posts, **Then** every affected
   balance returns exactly to its value before the original entry.
4. **Given** the owner recategorises a posted expense, **When** the change is saved, **Then** a new
   version of the line's category tag is recorded with an audit record (who, when, old and new
   category); the posted entry itself is unchanged, no new ledger entry is posted, and the previous
   category stays visible in the line's history.

---

### User Story 3 - Move money between own accounts (Priority: P1)

The owner records a transfer from their savings account to their credit card (a card bill payment)
or to another savings account. The system records it as a transfer, so it is never counted as
income or expense.

**Why this priority**: Double counting transfers and card payments is the most common error in
personal finance tracking and is explicitly forbidden (B-002, Principle II).

**Independent Test**: Record a savings-to-card payment and a savings-to-savings transfer, and
confirm total income and total expense for the period are unchanged while both account balances
move.

**Acceptance Scenarios**:

1. **Given** a savings account and a credit-card account, **When** the owner records a ₹12,000.00
   card bill payment, **Then** savings decreases by ₹12,000.00, the card's outstanding decreases by
   ₹12,000.00, and income and expense totals for the period do not change.
2. **Given** a transfer was recorded from the sending side only, **When** the owner views it,
   **Then** it is clearly shown as a transfer awaiting a matching receipt on the other side, so that
   other features (account matching in F02) can complete it.

---

### User Story 4 - Split one payment across several categories or people (Priority: P2)

The owner records one payment that covers several things, for example a ₹3,200 supermarket bill
that is ₹2,500 groceries, ₹500 household and ₹200 personal care, or a dinner bill where part is
owed back by a friend.

**Why this priority**: Split payments are common and, without them, category totals and budgets
become inaccurate. They are not needed for the very first balanced entry, so P2.

**Independent Test**: Record one ₹3,200 payment split into three categories and confirm each
category total, the single account movement of ₹3,200, and that the parts sum exactly to the
whole.

**Acceptance Scenarios**:

1. **Given** a ₹3,200.00 payment, **When** the owner splits it into ₹2,500.00, ₹500.00 and
   ₹200.00 across three categories, **Then** the account shows one ₹3,200.00 movement and each
   category shows its part.
2. **Given** a split whose parts do not add up to the total, **When** the owner tries to post it,
   **Then** posting is refused and the remaining unallocated amount is shown.
3. **Given** a dinner bill where ₹1,000.00 of a ₹2,000.00 payment is owed back by a friend, **When**
   the owner splits that part to "owed to me by <person>", **Then** only ₹1,000.00 counts as
   expense and ₹1,000.00 is recorded as a receivable from that person.

---

### User Story 5 - Set up opening balances (Priority: P2)

When the owner starts tracking an account, they enter its balance as of a start date. The system
records this as an opening-balance entry so that the ledger is complete from that date.

**Why this priority**: Required to start using the ledger with real accounts, but a single test
account can be exercised without it.

**Independent Test**: Enter opening balances for one asset account and one liability account, and
confirm the balances, the opening-balance equity amount and a zero trial balance.

**Acceptance Scenarios**:

1. **Given** a new savings account, **When** the owner sets an opening balance of ₹25,000.00 as of
   01-Apr-2026, **Then** the account shows ₹25,000.00 from that date and the balancing amount is
   held in an opening-balance equity account.
2. **Given** a credit card with ₹8,000.00 outstanding as of the start date, **When** the opening
   balance is entered, **Then** it is shown as an amount owed, not an amount owned.

---

### User Story 6 - Recurring transactions as expectations, confirmed against actuals (Priority: P2)

The owner sets up a recurring item, such as a monthly ₹15,000 rent, a salary or a SIP. The system
creates expected entries on schedule. Each expected entry is confirmed only when the owner (or a
later matching feature) links it to the actual transaction. Expected entries never count as facts.

**Why this priority**: Recurring items drive reminders, forecasts and budgets later, but the ledger
remains correct without them.

**Independent Test**: Create a monthly recurring rent of ₹15,000, advance to its due date, confirm
the expected entry appears as expected (not in balances), then confirm it against an actual payment
of ₹15,000 and see it become a posted fact.

**Acceptance Scenarios**:

1. **Given** a monthly recurring rent of ₹15,000.00 due on the 5th, **When** the 5th arrives,
   **Then** an expected entry appears in the upcoming/expected list and does not change any balance
   or total.
2. **Given** an expected entry and an actual posted payment of ₹15,000.00 on the 6th, **When** the
   owner confirms the match, **Then** the expected entry is marked fulfilled and linked to the
   actual entry; no second entry is posted.
3. **Given** an expected entry whose actual amount differs (₹15,500.00 paid), **When** the owner
   confirms, **Then** the actual amount is what is recorded and the difference is shown against the
   expectation.
4. **Given** an expected entry that passes its due date with no match, **When** the owner views
   expected items, **Then** it is shown as overdue/unmatched, not as paid.
5. **Given** a recurring item, **When** the owner skips one occurrence or ends the series, **Then**
   future expected entries change accordingly and past posted facts are untouched.

---

### User Story 7 - Record a manual journal entry (Priority: P3)

An owner with accounting knowledge records an entry directly as debit and credit lines, for
example accruing interest, writing off a small balance or recording a non-cash adjustment.

**Why this priority**: Needed for unusual events that no plain-language form covers; most users
rarely need it.

**Independent Test**: Post a three-line journal entry that balances and confirm it posts; attempt
one that does not balance and confirm it is refused.

**Acceptance Scenarios**:

1. **Given** the journal-entry screen, **When** the owner enters lines that balance and a
   description, **Then** the entry posts and appears in every affected account.
2. **Given** a single line with both a debit and a credit amount, **When** the owner tries to post,
   **Then** the system refuses it.

---

### User Story 8 - Attach evidence and notes to a transaction (Priority: P3)

The owner attaches a receipt, invoice or screenshot to a transaction and adds a note ("paid for
mum's medicines"). The attachment is kept exactly as uploaded and becomes the entry's source
evidence.

**Why this priority**: Supports provenance and memory, but the ledger is usable without it.

**Independent Test**: Attach a PDF receipt and a note to an entry, then reopen it and confirm the
attachment is byte-for-byte identical and the note is shown.

**Acceptance Scenarios**:

1. **Given** a posted entry, **When** the owner attaches a receipt, **Then** the receipt is stored
   unaltered, identified by its content fingerprint, and linked to the entry as evidence.
2. **Given** the same file is attached twice, **When** it is uploaded the second time, **Then** the
   system recognises it as the same document and links the existing copy instead of storing a
   duplicate.
3. **Given** a posted entry, **When** the owner edits its note, **Then** the note changes, the
   financial content does not, and the change is recorded in the audit history.

---

### User Story 9 - Optionally lock a period (Priority: P3)

Locking is an optional owner setting, off by default: personal records often arrive late, so by
default late entries can be added to any past month and reports update. An owner who prefers final
records turns locking on; they can then lock a month (and are prompted when a month is fully
reconciled). No new postings may be dated in a locked period; corrections found later are posted in
the current open period with a reference to the original.

**Why this priority**: Gives owners who want them final, reproducible reports (F17) without forcing
locking on owners who still add late data; not required for day-to-day recording.

**Independent Test**: With locking off, post a late entry dated 15-Oct-2026 and confirm October's
figures update. Turn locking on, lock October 2026, try to post an entry dated 15-Oct-2026 and confirm
it is refused; correct an October entry and confirm the correction is dated in the open period and
linked to the original.

**Acceptance Scenarios**:

1. **Given** locking is off (the default), **When** a late entry dated 15-Oct-2026 is posted in
   December, **Then** it is accepted and October's balances and reports update.
2. **Given** locking is on and October 2026 is locked, **When** anyone posts an entry dated in October, **Then** the
   posting is refused with an explanation.
3. **Given** October 2026 is locked, **When** the owner corrects an October entry, **Then** the
   reversal and replacement are dated in the earliest open period and link back to the original.
4. **Given** a locked period, **When** the owner unlocks it, **Then** re-authentication is required
   and the unlock is recorded in the audit history with a reason.

---

### Edge Cases

- **Unbalanced or zero-value entries**: an entry whose debits and credits differ, or whose total is
  zero, cannot be posted.
- **Rounding**: a split of ₹100.00 into three equal parts must produce parts that add up exactly to
  ₹100.00 (for example ₹33.33, ₹33.33, ₹33.34); the owner sees which part carries the extra paisa.
- **Amounts with more than 2 decimal places** in INR are rejected for posting rather than silently
  rounded.
- **Unknown amount**: a fact whose amount is not known (for example an expected bill not yet
  issued) can exist only as an expectation; it can never be posted, and it is shown as unknown,
  never as zero.
- **Double submission**: the same entry submitted twice (for example after a network retry) is
  recorded once.
- **Concurrent correction**: two corrections of the same entry at the same time result in exactly
  one correction; the second is refused with a clear message.
- **Reversing a reversal**: allowed, and it restores the original effect; the chain of links is
  preserved and visible.
- **Foreign-currency spend**: a card spend in USD is recorded at the INR amount actually charged,
  with the original currency amount kept on the entry for reference.
- **Back-dated entries**: allowed into open periods; balances for all later dates update.
- **Future-dated entries**: posting a fact dated in the future is refused; it should be an expected
  entry instead.
- **Deleting an account or category that has postings**: refused; it can only be closed or
  deactivated, so history stays complete.
- **Failure mid-way**: if anything fails while posting a multi-line entry, split or correction,
  nothing is posted and the owner sees what failed.
- **Items held in someone else's name**: entries on an account legally held by a family member are
  recorded the same way; whose figure they count toward is decided by the account's
  responsibility shares (defined in F02).

## Requirements *(mandatory)*

### Functional Requirements

**Double-entry and balance**

- **FR-001**: System MUST record every financial event as a journal entry made of two or more lines,
  each line either a debit or a credit (never both) against one ledger account.
- **FR-002**: System MUST refuse to post any entry whose total debits do not equal its total credits
  in the entry's currency, or whose total is zero.
- **FR-003**: System MUST maintain a ledger-account structure of five types (assets, liabilities,
  equity, income, expenses) such that, for every posted state, assets equal liabilities plus equity
  (with current-period income less expenses included in equity).
- **FR-004**: System MUST perform all money arithmetic exactly, with no approximation; INR amounts
  are held to 2 decimal places and rounded only at defined points, half-up.
- **FR-005**: System MUST let the owner record common events (income, expense, transfer, card
  payment, split) through plain-language forms, without choosing debits and credits, and MUST show
  the underlying journal lines one click away.

**Immutability, corrections and audit**

- **FR-006**: System MUST treat posted entries as immutable: their amounts, dates, accounts and
  lines cannot be edited or deleted by any user or process.
- **FR-007**: System MUST support correcting a posted entry by posting a linked reversal and, where
  needed, a replacement entry; the original, reversal and replacement MUST remain visible and
  linked.
- **FR-008**: System MUST record the category of each income and expense line as a separate,
  versioned category tag: assigning or changing a category adds a new tag version with an audit
  record and MUST NOT change the posted entry or post a new ledger entry. Category changes on lines
  dated in a locked period MUST be refused until the period is unlocked. Moving an amount between
  ledger account types (for example from expense to transfer or to an asset) is not a category
  change and still uses a linked reclassification entry.
- **FR-009**: System MUST allow drafts (unposted entries) to be edited and discarded freely; drafts
  MUST NOT affect any balance or total.
- **FR-010**: System MUST write an audit record for every financial change (create, post, reverse,
  reclassify, category change, match, attach, note change, period lock/unlock), capturing who, what, when, the
  before and after state, and the channel used.
- **FR-011**: System MUST make the audit history of any entry viewable from that entry.

**Provenance and status**

- **FR-012**: Every posted entry MUST record its source: an owner entry (with the user and time), an
  attached document (with page, row or reference where known), or another feature that created it.
- **FR-013**: Every posted entry MUST carry one status: Verified, Derived, Inferred or Unknown,
  and the status MUST be visible wherever the entry is shown. An entry the owner types in without
  supporting evidence MUST start as Inferred and MUST become Verified when a statement line, attached
  receipt, reconciliation or cash count confirms it.
- **FR-013a**: Status MUST be informational only: Inferred and Derived entries MUST count in full in
  every balance, total and calculation, exactly like Verified entries, and MUST NOT be discounted,
  excluded or treated as unknown.
- **FR-014**: System MUST NOT create posted entries, balances or amounts that do not come from a
  source fact or an explicit owner action.

**Categories**

- **FR-015**: System MUST provide a hierarchical, India-appropriate starter tree of income and
  expense categories (for example Salary, Rent received, Interest; Groceries, Utilities, Fuel,
  EMIs-interest, Insurance premiums, Fees and charges) that the owner can extend, rename and
  deactivate.
- **FR-016**: Every income and expense amount MUST end up in a category; amounts saved without one
  MUST go to an "Uncategorised" category that is listed in a review list and included in totals.
- **FR-017**: System MUST let the owner assign or change categories on many entries at once (bulk
  action).

**Transfers and adjustments**

- **FR-018**: System MUST record movements between the owner's own accounts (including credit-card
  bill payments and loan principal repayments) as transfers that never count as income or expense.
- **FR-019**: System MUST keep loan principal and loan interest on separate lines when both are part
  of one payment.
- **FR-020**: System MUST show a one-sided transfer (only the sending or receiving side known) as
  awaiting its counterpart until it is linked.
- **FR-021**: System MUST support adjustment entries (for example a bank fee discovered later or a
  balance write-off) as new posted entries with a reason, never as edits.

**Splits**

- **FR-022**: System MUST allow one payment or receipt to be split into any number of parts, each
  with its own category or counter-account (including "owed to me by <person>"), and MUST refuse
  posting until the parts sum exactly to the total.

**Opening balances**

- **FR-023**: System MUST let the owner set an account's opening balance as of a start date,
  balanced against an opening-balance equity account.

**Recurring transactions**

- **FR-024**: System MUST let the owner define a recurring item with amount (or "amount varies"),
  counter-account or category, frequency (weekly, monthly, quarterly, yearly, or every N
  days/months), start date and optional end date or number of occurrences.
- **FR-025**: System MUST generate expected entries from each recurring item; expected entries MUST
  NOT affect any balance, total or report of facts, and MUST be visibly labelled as expected.
- **FR-026**: System MUST let the owner confirm an expected entry against an actual posted entry,
  recording the actual amount and showing any difference; confirming MUST NOT post a second entry.
- **FR-027**: System MUST show expected entries that pass their due date unmatched as overdue, and
  let the owner skip an occurrence, change future occurrences or end the series without altering
  past posted entries.

**Manual journal entries**

- **FR-028**: System MUST let the owner post a multi-line journal entry directly, subject to the same
  balance and immutability rules.

**Attachments and notes**

- **FR-029**: System MUST let the owner attach one or more files (at minimum PDF, JPEG, PNG and
  HEIC images) to any entry; each file MUST be stored unaltered, identified by a content
  fingerprint, and de-duplicated by that fingerprint.
- **FR-030**: System MUST let the owner add and edit free-text notes on any entry without changing
  its financial content; note changes are audited.

**Periods**

- **FR-031**: Period locking MUST be an optional household setting, off by default. While it is off,
  entries MAY be posted into any past month and every report and balance reflects them. When it is
  on, the owner MAY lock a calendar month (once reconciliation exists, in F02/F03, System MUST prompt
  when every account is reconciled for it; F01 provides only the hook and never prompts on its own); no entry can then be posted with a date inside a locked month, and corrections to it are posted
  in the earliest open month and link to the original. Turning the setting off MUST NOT unlock months
  already locked.
- **FR-032**: Only the owner MAY lock or unlock a period; unlocking MUST require re-authentication
  and a recorded reason.

**Querying and integrity**

- **FR-033**: System MUST show, for any ledger account and any date, the balance as of that date and
  the list of entries that make it up.
- **FR-034**: System MUST provide a trial balance as of any date, which MUST always net to zero.
- **FR-035**: System MUST post multi-line operations (entry, split, correction, confirmation)
  all-or-nothing; a failure MUST leave no partial posting and MUST show the owner what failed.
- **FR-036**: System MUST record an entry only once when the same submission is received more than
  once.
- **FR-037**: System MUST refuse posting entries dated in the future; future events are expected
  entries.
- **FR-038**: System MUST NOT allow deleting a ledger account or category that has entries; it may
  be closed or deactivated instead.

**Currency**

- **FR-039**: System MUST record every amount with its currency, balance every entry per currency,
  and use INR as the reporting currency. A transaction charged in INR for a foreign-currency purchase
  MUST keep the original currency and amount as reference information on the entry. Exchanges between
  currencies MUST be recorded as one entry with a leg in each currency and the effective rate.

**Access, privacy and tenancy**

- **FR-040**: System MUST show ledger data only to authenticated members of the household that owns
  it, and MUST keep each household's data isolated from every other household's.
- **FR-040a**: Within a household, the owner MUST be able to see and change everything; every other
  member MUST be able to see and change only entries on accounts they legally hold or are
  economically responsible for, and nothing else.
- **FR-040b**: A member MAY add data and context (notes, attachments, categories, new entries) only
  within what they can see; where an entry also touches an account they cannot see (for example a
  transfer to the owner's account), they see only their side, with the other side shown as "another
  household account". A member records a transfer to an account they cannot see as a transfer to
  "another household account": it posts against the Transfer in transit account and awaits a
  counterpart, which the owner links.
- **FR-040c**: Every action by every member (view of sensitive data, create, post, correct, category
  change, note, attachment) MUST be recorded in the audit log with the member's identity.
- **FR-041**: System MUST NOT initiate any payment or money movement; it only records.

### Key Entities *(include if feature involves data)*

- **Ledger account**: a named bucket in the book of record; has a type (asset, liability, equity,
  income, expense), a parent (for the hierarchy), a currency, an active/closed state, and optionally
  a link to a real-world financial account (defined in F02).
- **Category**: a node in the hierarchical income and expense category tree, including the special
  "Uncategorised" category; categories classify lines and are not ledger accounts.
- **Category tag**: the versioned category assigned to one income or expense journal line (category,
  who or what assigned it, when), with full history; the current version is used in totals.
- **Journal entry**: one financial event; has a date, description, status (draft, posted),
  fact status (Verified, Derived, Inferred, Unknown), source/provenance, links to related entries
  (reverses, replaces, reclassifies, fulfils an expected entry, transfer counterpart), and notes.
- **Journal line**: one debit or credit of an exact amount, in a currency, against one ledger
  account; optionally carries the original foreign-currency amount and a counterparty person.
- **Recurring item**: a schedule that generates expected entries; has amount or "varies",
  counter-account or category, frequency, start and end.
- **Expected entry**: a projected occurrence of a recurring item; has a due date, expected amount
  (or unknown), state (upcoming, overdue, fulfilled, skipped) and, when fulfilled, a link to the
  actual posted entry. Never a fact.
- **Attachment**: an unaltered file linked to one or more entries, identified by its content
  fingerprint.
- **Period**: a calendar month with a state (open, locked) and its lock/unlock history.
- **Person**: a household member or other individual (for example a friend who owes money), used
  as a counterparty on receivables/payables.
- **Audit record**: an append-only, tamper-evident record of a financial change (who, what, when,
  before/after, channel).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In a test ledger of at least 50,000 posted entries covering two financial years, the
  trial balance nets to exactly zero as of every month-end, and assets equal liabilities plus equity
  on every date checked.
- **SC-002**: Across automated randomised testing of at least 10,000 generated sequences of
  postings, corrections and reversals, 100% of posted states balance and every reversal restores
  prior balances exactly to the paisa.
- **SC-003**: 0 posted entries are ever modified or deleted; every correction appears as a linked
  reversal in the audit history (verified by attempting edits through every available path).
- **SC-004**: An owner with no accounting knowledge can record a simple expense in under 30 seconds
  and a three-way split in under 60 seconds, measured in usability testing with at least 5
  participants, with at least 90% completing on first attempt.
- **SC-005**: Assigning or changing a category takes under 3 seconds per item, with bulk changes of
  100 items completing in a single action.
- **SC-006**: Viewing any account's balance and its supporting entries for any date returns in under
  2 seconds on the 50,000-entry test ledger.
- **SC-007**: For a representative month (about 300 transactions across 8 accounts), transfers and
  card payments contribute ₹0.00 to income and expense totals (no double counting).
- **SC-008**: 100% of posted entries show a source and a fact status; 100% of financial changes have
  an audit record.
- **SC-009**: Expected entries from recurring items contribute ₹0.00 to fact balances and totals in
  100% of checks until confirmed.
- **SC-010**: Cross-household access attempts to ledger data are refused in 100% of automated
  isolation tests.
- **SC-011**: In automated permission tests, a member's attempts to see or change entries on accounts
  they neither hold nor are responsible for are refused in 100% of cases, and 100% of member actions
  appear in the audit log with the member's identity.

## Assumptions

- **First feature**: F01 is built first. Real-world account types (savings, cards, loans, FDs) and
  their holders and responsibility shares (R-060) are defined in F02; F01 provides the ledger
  accounts they link to and a minimal way to create ledger accounts directly so F01 can be tested
  on its own.
- **Fact status (clarified 2026-11-28)**: an entry the owner records directly is posted with
  provenance "owner entry" (user and time) and status Inferred until evidence confirms it, then
  Verified; Derived is used for system-computed entries (for example reclassifications); Inferred also
  covers entries proposed by other features and accepted without a document; Unknown applies only to
  expectations whose amount is not known. Status never reduces or removes an amount from any figure.
- **Categories as tags (clarified 2026-11-28)**: income and expense lines post to income and expense
  ledger accounts; the category is a separate, versioned tag on each line, so categorising and
  recategorising never alters posted entries. Totals by category come from the current tags, and
  past tag versions are kept so reports for locked periods reproduce exactly.
- **Currencies (updated 2026-11-28, F02 clarification)**: entries balance per currency. Ledger
  accounts may be in any currency (F02 foreign-currency accounts); a currency exchange is one entry with
  a leg in each currency, balanced per currency through a currency-exchange account, with the INR value
  and effective rate recorded. Foreign-currency purchases on INR cards are still recorded at the INR
  amount charged, with the original amount kept for reference.
- **Matching is mostly later**: F01 supports manual confirmation of expected entries and manual
  linking of transfer counterparts. Automatic matching (transfers in F02, statement lines in F03,
  bills in F10) and automatic categorisation (F04) build on these links.
- **Attachments and the vault**: F01 stores attachments unaltered and fingerprinted; when F09
  Document vault is built, attachments are managed there without changing their links.
- **Period granularity**: periods are calendar months; Indian financial-year (April–March)
  reporting is assembled from months (F17).
- **Locking is optional (clarified 2026-11-28)**: with locking off (the default), reports for past
  months are provisional and update when late entries arrive; only locked months give final reports.
- **Users (clarified 2026-11-28)**: one household (tenant) with one owner, who sees and changes
  everything, and other members limited to accounts they hold or are responsible for (FR-040a–c).
  Account holders and responsibility are defined in F02; until an account has them, only the owner
  can see it.
- **Out of scope**: bank reconciliation and statement import (F02, F03), budgets and
  auto-categorisation (F04), loan schedules (F05), reports beyond trial balance and account
  balances (F17), and any payment initiation (never).
