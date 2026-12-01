# Feature Specification: Accounts & Reconciliation (Account Management)

**Feature Branch**: `002-account-management` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F02 Accounts", drawn from `docs/requirements/feature-catalogue.md`
(F02 and its third-batch amendment), `docs/requirements/requirements-register.md` and
`.specify/memory/constitution.md`.

**Traces to**: R-006 (Account Management), R-028 (recognise own-account transfers), R-002, R-060
(holders and economic responsibility), B-002 (no double counting), B-003 (no credentials). Constitution
Principles I and II (primary), III, V, X, XI.

**Owner's sub-features (verbatim from the catalogue)**: multiple bank accounts; savings and current
accounts; credit cards; cash wallets; fixed deposits and recurring deposits; account reconciliation;
inter-account transfers.

**Depends on**: F01 Ledger core (`specs/001-ledger-core`). Every account here is backed by a ledger
account, and every balance is computed from posted ledger entries.

## Overview

Accounts are the real-world places money sits or is owed: bank accounts, cash wallets, credit
cards, fixed and recurring deposits. This feature lets the owner register every such account —
including ones held in a family member's name — record who legally holds it and who actually
bears it, prove each account's ledger balance against the bank's statement (reconciliation), see
which months still have no statement, and have transfers between their own accounts recognised and
linked on both sides so they are never counted as income or spending.

## Clarifications

### Session 2026-11-28

- Q: For an account in a family member's name that the owner funds or repays, whose figure should it
  count in by default? → A: Economic responsibility is the default for every "my" figure (confirmed;
  R-060), with the legal-ownership view one click away and items held in someone else's name marked
  in both.
- Q: Should matching own-account pairs ever be linked as transfers without asking? → A: Yes, only
  sure matches: a single candidate on both sides, equal amounts and the same transaction reference
  (such as a UPI reference). Auto-links are marked, reviewable and undoable; everything else is a
  proposal for one-click or bulk confirmation.
- Q: Should full bank account and card numbers be stored, or only the last 4 digits? → A: Full
  numbers, stored with field-level encryption, shown only as the last 4 digits, revealed after
  re-authentication with every reveal audited; never CVVs, PINs or passwords.
- Q: Should accounts in currencies other than rupees be tracked? → A: Yes. Each account keeps its
  balance, statements and reconciliation in its own currency; INR totals use a dated, sourced exchange
  rate (unknown if none); rate movements are currency revaluation, exchanges between currencies are
  matched as one currency exchange, and neither counts as income or spending.

## Scope boundaries

- **In scope**: savings, current and salary accounts, in INR or any other currency; cash wallets (including prepaid wallets such
  as a UPI wallet balance); credit cards as accounts (limit, holders, balance owed); fixed deposits;
  recurring deposits; reconciliation; statement coverage; own-account transfer matching; account
  lifecycle; holders and responsibility.
- **Out of scope (other features)**: card billing cycles, card statements, card EMI plans,
  utilisation and rewards (F19 Credit cards); loan accounts and schedules (F05); investment
  holdings (F06); automatic statement import and parsing (F03); dashboard totals (F07).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Register my accounts with holders and responsibility (Priority: P1)

The owner adds each account they track: an HDFC savings account, an SBI salary account, a cash
wallet, an ICICI credit card. For each they pick the institution and type, give it a nickname, enter
the last digits of the account number, an opening balance and date, and record who legally holds it
and who is economically responsible for it. For an account in their mother's name that the owner
actually funds, the legal holder is the mother and the economic responsibility is the owner.

**Why this priority**: Nothing can be recorded, reconciled or totalled until accounts exist. Holder
and responsibility capture is a constitution rule (Principle I, R-060) and is hard to add later.

**Independent Test**: Register a sole savings account, a joint savings account (50/50 with a
spouse) and a savings account in a parent's name for which the owner is 100% responsible; confirm
each shows the correct balance, the owner's share in the default (responsibility) view, the legal
view, and a "held in someone else's name" marker on the third.

**Acceptance Scenarios**:

1. **Given** no accounts, **When** the owner adds "HDFC Savings ••1234" with an opening balance of
   ₹25,000.00 on 01-Apr-2026, **Then** the account appears in the account list with ₹25,000.00 and
   an opening-balance entry exists in the ledger.
2. **Given** a joint account with ₹40,000.00 held 50/50 by the owner and their spouse, **When** the
   owner views their accounts in the default view, **Then** the account shows ₹40,000.00 in total and
   ₹20,000.00 as the owner's share.
3. **Given** a savings account legally in the owner's mother's name with the owner 100% responsible,
   **When** the owner views their accounts, **Then** the full balance counts as the owner's in the
   default (responsibility) view, counts as ₹0.00 for the owner in the legal-ownership view, and is
   marked as held in someone else's name in both.
4. **Given** the owner enters holder shares that do not add to 100%, **When** they save, **Then** the
   system refuses and shows the missing or excess share.
5. **Given** an account number is entered, **When** the account is shown anywhere, **Then** only the
   last 4 digits are visible; revealing the full number requires re-authentication and is audited.

---

### User Story 2 - Reconcile an account to its statement (Priority: P1)

At month-end the owner opens a bank statement, enters its period and closing balance (or attaches
the statement), and ticks off each ledger entry that appears on it. When the statement balance equals
the ledger balance as of the statement date, the statement is marked reconciled. If not, the system
shows the difference and helps find it.

**Why this priority**: Reconciliation is how the platform proves its balances are facts (Principle
II) and is a core part of the binding monthly-close target (Principle V).

**Independent Test**: For one account and one month, enter a statement closing balance, tick the
matching entries, add one missing bank fee, and confirm the statement becomes reconciled only when
the difference is ₹0.00.

**Acceptance Scenarios**:

1. **Given** an account whose ledger balance on 31-Oct-2026 is ₹18,240.00, **When** the owner enters
   an October statement with closing balance ₹18,240.00 and every ledger entry is ticked, **Then** the
   statement is marked reconciled and the ticked entries are marked cleared.
2. **Given** the statement closing balance is ₹18,000.00, **When** the owner reviews, **Then** the
   system shows a ₹240.00 difference and lists unticked ledger entries and entries dated near the
   statement boundary as likely causes.
3. **Given** a ₹240.00 bank charge appears on the statement but not in the ledger, **When** the owner
   adds it from the reconciliation screen, **Then** it is posted to the ledger (with the statement as
   its source), ticked, and the difference becomes ₹0.00.
4. **Given** a reconciled statement, **When** someone later posts, reverses or back-dates an entry
   that changes the ledger balance within that statement's period, **Then** the statement is flagged
   as "reconciliation broken", the owner is shown which entry caused it, and the account's coverage
   map reflects it.
5. **Given** the statement's opening balance does not equal the previous reconciled statement's
   closing balance, **When** the owner enters it, **Then** the system flags the gap between
   statements rather than accepting it silently.

---

### User Story 3 - Recognise transfers between my own accounts (Priority: P1)

The owner moves ₹10,000 from their HDFC savings to their SBI savings, and pays their ICICI card bill
from HDFC. Each side may have been recorded separately (for example, one entered manually and the
other later from a statement). The system recognises that the outflow and inflow are the same
movement, proposes linking them, and on confirmation records one transfer that counts as neither
income nor expense.

**Why this priority**: Unlinked transfers are the main cause of double-counted income and spending
(B-002, R-028), which would make every total wrong.

**Independent Test**: Record a ₹10,000 outflow from HDFC on 05-Nov and a ₹10,000 inflow into SBI on
06-Nov as separate entries; confirm the system proposes them as a pair, that confirming produces one
linked transfer, and that the month's income and expense totals drop by ₹10,000 each.

**Acceptance Scenarios**:

1. **Given** an outflow of ₹10,000.00 from HDFC on 05-Nov and an inflow of ₹10,000.00 into SBI on
   06-Nov, both between the owner's accounts, **When** the owner opens the transfer suggestions,
   **Then** the pair is proposed as a transfer, showing why (same amount, dates within the window,
   matching reference or narration if any).
2. **Given** a proposed pair, **When** the owner confirms it, **Then** both sides are linked as one
   transfer, any income or expense categorisation on them is corrected by reclassification (never by
   edit), and the link is audited.
3. **Given** two equally likely candidates for one outflow (for example two ₹5,000.00 inflows on the
   same day), **When** suggestions are shown, **Then** both are offered and none is linked
   automatically.
4. **Given** a confirmed transfer, **When** the owner unlinks it, **Then** both sides return to
   unlinked one-sided transfers, the change is reversible and audited.
5. **Given** a card bill payment from savings, **When** linked to the card's payment receipt,
   **Then** the savings balance falls, the card's outstanding falls, and no expense is recorded.
6. **Given** a transfer from the owner's account to an account held only by a family member that
   the owner does not track, **When** recorded, **Then** it is not proposed as an own-account transfer
   and the owner chooses whether it is a gift, a loan or an expense.
7. **Given** a ₹10,000.00 outflow from HDFC and a ₹10,000.00 inflow into SBI carrying the same UPI
   reference number, with no other candidate on either side, **When** both are posted, **Then** they
   are linked automatically, marked "auto-linked", shown in the review list, and can be unlinked.

---

### User Story 4 - See which statement months are missing (Priority: P2)

For every account the owner sees a month-by-month coverage map: statement received and reconciled,
received but not reconciled, reconciliation broken, missing, or not applicable (before the account
opened or after it closed).

**Why this priority**: Unknowns must be visible, not hidden as zeros (Principle I). It drives what
the owner needs to fetch each month, but accounts can be used without it.

**Independent Test**: For an account opened in April 2026 with statements reconciled for April–June
and August, confirm the map shows July as missing, September onward as missing up to the last
completed month, and March as not applicable.

**Acceptance Scenarios**:

1. **Given** an account opened 01-Apr-2026 with reconciled statements for April, May, June and
   August, **When** the owner views the coverage map in November 2026, **Then** July, September and
   October show as missing, the four reconciled months show as reconciled, and November shows as not
   yet due.
2. **Given** a statement that covers 15-Oct to 14-Nov, **When** the coverage map is shown, **Then**
   each calendar day is accounted for and partial months are shown as partially covered.
3. **Given** all accounts, **When** the owner opens the overall coverage view, **Then** they see one
   list of every account-month that is missing or unreconciled, ordered oldest first.

---

### User Story 5 - Track fixed and recurring deposits (Priority: P2)

The owner records a fixed deposit (principal, rate, start date, tenure or maturity date, interest
payout or cumulative, linked savings account, auto-renewal, holders) and a recurring deposit
(monthly instalment, rate, tenure, linked savings account). Interest credited and maturity proceeds
are recorded as facts; the expected maturity value is shown as a labelled projection.

**Why this priority**: FDs and RDs are explicitly in scope (R-002, R-006) and commonly hold the
emergency reserve, but day-to-day tracking works without them.

**Independent Test**: Create an FD of ₹1,00,000.00 funded from savings, record a quarterly interest
credit, then record maturity into savings; confirm savings and FD balances at each step, that
interest is income, that the funding and maturity movements are transfers, and that the projected
maturity value is labelled as a projection.

**Acceptance Scenarios**:

1. **Given** a savings account, **When** the owner opens a ₹1,00,000.00 FD funded from it, **Then**
   the savings balance falls by ₹1,00,000.00, the FD shows ₹1,00,000.00, and the movement is a
   transfer, not an expense.
2. **Given** an FD, **When** it is shown, **Then** the expected maturity amount and date are shown as
   a projection with the rate and compounding basis used, clearly separate from the actual balance.
3. **Given** an interest credit of ₹1,750.00 with ₹175.00 tax deducted at source, **When** recorded,
   **Then** ₹1,750.00 is interest income, ₹175.00 is recorded as tax deducted (an amount recoverable
   against tax), and ₹1,575.00 reaches the receiving account.
4. **Given** an FD closed before maturity, **When** the owner records the closure with the actual
   amount paid out, **Then** any shortfall versus principal plus credited interest is recorded as a
   premature-closure penalty, and the FD becomes closed.
5. **Given** an FD that auto-renews, **When** the renewal is recorded, **Then** a new FD is created
   linked to the old one as its successor and the old one is closed, so history stays complete.
6. **Given** a recurring deposit with a ₹5,000.00 monthly instalment, **When** it is set up, **Then**
   an expected monthly instalment (a recurring item from F01) is created against the linked savings
   account, and each confirmed instalment is a transfer into the RD.

---

### User Story 6 - Keep cash wallets honest (Priority: P3)

The owner tracks cash in hand. Periodically they count the cash and enter the counted amount. If it
differs from the ledger balance, the system records the difference as an adjustment that the owner
labels (for example "unrecorded small spends").

**Why this priority**: Cash is a smaller share of money and has no statement, but it must still be
representable (Principle III: manual entry for facts with no document).

**Independent Test**: With a cash wallet balance of ₹3,000.00, enter a counted amount of ₹2,650.00
and confirm a ₹350.00 adjustment is posted with a category and the cash count is recorded as the
wallet's reconciliation for that date.

**Acceptance Scenarios**:

1. **Given** a cash wallet at ₹3,000.00, **When** the owner records a cash count of ₹2,650.00,
   **Then** a ₹350.00 adjustment is proposed, posted on confirmation with the chosen category, and
   the count is shown as the wallet's reconciliation for that date.
2. **Given** an ATM withdrawal from savings, **When** recorded, **Then** it is a transfer into the
   cash wallet, not an expense.

---

### User Story 7 - Manage the account lifecycle (Priority: P3)

The owner marks accounts as dormant, closes them, or records that one replaced another (for example
a savings account migrated after a bank merger, or a card upgraded to a new card number). Closed and
replaced accounts keep their full history and remain visible on request.

**Why this priority**: History must stay complete (Principle I), but lifecycle changes are
infrequent.

**Independent Test**: Close an account with a zero balance, try to close one with a non-zero balance,
and link an upgraded card to its predecessor; confirm history, refusal and the successor link.

**Acceptance Scenarios**:

1. **Given** an account with a ₹0.00 balance, **When** the owner closes it on a date, **Then** it
   becomes closed, disappears from the default account list, and still appears in history, reports
   and the coverage map up to its closing date.
2. **Given** an account with a non-zero balance, **When** the owner tries to close it, **Then** the
   system refuses and offers to record the final transfer or a write-off adjustment first.
3. **Given** a card replaced by a new card number on the same card account, **When** the owner
   records the replacement, **Then** the new account is linked as the successor and both remain
   traceable.
4. **Given** a closed account, **When** a late entry for it arrives (for example a final interest
   credit), **Then** the owner can reopen it with a reason, and the reopen is audited.

---

### Edge Cases

- **Statement period overlaps**: a new statement overlapping an existing statement's dates for the
  same account is flagged and not accepted until the owner resolves which one stands.
- **Statement date falls in a locked month**: reconciliation can still be performed and recorded;
  any missing entry it reveals is posted in the earliest open month and linked to the statement.
- **Ledger entries outside the statement period ticked by mistake**: the system refuses the tick
  with a plain explanation (the entry's date and the statement's period), so they never count toward
  that statement.
- **Unknown opening balance**: an account added without a known opening balance shows its balance
  as unknown (not ₹0.00) until an opening balance or a reconciled statement establishes it.
- **Transfer amounts that differ** (for example ₹10,000.00 out, ₹9,990.00 in because of a fee): the
  system may propose the pair, and on confirmation the ₹10.00 difference is recorded as a fee
  expense, never silently absorbed.
- **Transfer across more than the matching window** (for example a cheque clearing after 6 days):
  not proposed automatically; the owner can link manually.
- **Shares changing over time** (for example a joint holder added on 01-Jul): holder and
  responsibility shares are effective-dated, so past figures use the shares valid at that time.
- **Responsibility assigned to a person outside the household**: allowed; that person's share is
  excluded from the owner's figures.
- **Same institution and last 4 digits on two accounts**: allowed, but the owner is warned of a
  possible duplicate account.
- **Credit-card balance in credit** (overpaid): shown as an amount owed to the owner, not as a
  negative debt.
- **Account in a foreign currency** (for example a USD bank account or a forex card): its balance,
  statements and reconciliation stay in that currency; INR figures use the exchange rate for the date
  with its source shown; if no rate is available for a date, the INR value is unknown, not zero.
- **Money moved between an INR account and a foreign-currency account**: recorded as one currency
  exchange linking both sides (amount and currency on each side, effective rate shown), never as income
  or spending; any exchange charges are a fee expense.

## Requirements *(mandatory)*

### Functional Requirements

**Account register**

- **FR-001**: System MUST let the owner register accounts of these types: savings, current, salary,
  cash wallet, prepaid wallet, credit card, fixed deposit and recurring deposit.
- **FR-002**: Each account MUST record: institution (from a shared institution list, or "other" with
  a name), type, nickname, masked account identifier (last 4 digits shown), open date, currency,
  lifecycle state, and the ledger account it is backed by (created automatically).
- **FR-003**: System MUST let the owner set an account's opening balance and date, posted as an
  F01 opening-balance entry, or mark it as unknown; an unknown opening balance MUST make the account
  balance show as unknown until it is established.
- **FR-004**: System MUST show every account's balance as of any chosen date, computed from posted
  ledger entries only, with the entries behind it one click away.
- **FR-005**: Credit-card accounts MUST record the credit limit and show the amount owed as a
  liability; an overpaid card MUST show as an amount owed to the owner.
- **FR-005a**: Accounts MAY be held in any currency (for example a USD savings account, or a forex
  card registered as a prepaid wallet). Cash held at a foreign broker belongs with investment
  holdings (F06), not here. Each account's balance, statements and reconciliation MUST be kept in its
  own currency; INR values for totals MUST use a dated exchange rate with its source, and MUST be
  unknown when no rate exists for that date.
- **FR-005b**: Changes in an account's INR value caused only by exchange-rate movement MUST be shown
  as currency revaluation, never as income or spending; a gain or loss when foreign currency is
  exchanged back MUST be recorded as an exchange gain or loss, separately from income and spending.
- **FR-005c**: Transfers between accounts in different currencies MUST be matched as one currency
  exchange (both amounts and currencies, effective rate), and exchange charges MUST be recorded as fees.
- **FR-006**: System MUST warn when a new account appears to duplicate an existing one (same
  institution, type and last 4 digits).

**Holders and economic responsibility**

- **FR-007**: Every account MUST record one or more legal holders (people) with legal shares summing
  to 100%, and economic-responsibility shares summing to 100%; responsibility defaults to the legal
  shares and can be overridden.
- **FR-008**: Holder and responsibility shares MUST be effective-dated; figures for a past date
  MUST use the shares valid on that date.
- **FR-009**: System MUST compute every "my" figure (my balance, my total) on economic
  responsibility by default, MUST offer a legal-ownership view, and MUST mark accounts held in
  someone else's name in both views.
- **FR-010**: People MUST be records within the household that can be holders or responsible
  parties without being users of the platform.

**Reconciliation**

- **FR-011**: System MUST let the owner record a statement for an account with period start and
  end, opening balance and closing balance, optionally attaching the statement document as its
  source.
- **FR-012**: System MUST let the owner mark ledger entries as appearing on a statement (cleared),
  individually and in bulk.
- **FR-013**: A statement MUST be marked reconciled only when its closing balance equals the
  account's ledger balance as of the statement end date and every entry in the period is cleared or
  explicitly explained; otherwise the system MUST show the difference.
- **FR-014**: System MUST check that a statement's opening balance equals the previous statement's
  closing balance and flag any gap or overlap between consecutive statements.
- **FR-015**: System MUST let the owner post a missing entry directly from the reconciliation view,
  with the statement recorded as its source.
- **FR-016**: When any later posting or reversal changes the ledger balance inside a reconciled
  statement's period, System MUST flag that statement as "reconciliation broken" and identify the
  causing entry.
- **FR-017**: For cash wallets, System MUST treat a recorded cash count as the wallet's
  reconciliation for that date and propose an adjustment entry for any difference.
- **FR-018**: Reconciling, un-reconciling, clearing and adjustment MUST each write an audit record.

**Statement coverage**

- **FR-019**: System MUST show, for each account, a month-by-month coverage map with states:
  reconciled, received-not-reconciled, reconciliation broken, missing, partially covered, not yet
  due, and not applicable (before opening or after closing).
- **FR-020**: System MUST provide a single list of all missing or unreconciled account-months across
  all accounts, oldest first.

**Own-account transfers**

- **FR-021**: System MUST propose links between an outflow from one tracked account and an inflow
  into another tracked account when the amounts are equal (or differ by an amount the owner can
  record as a fee) and the dates are within 3 days of each other, showing the reasons for each
  proposal.
- **FR-022**: System MUST link a pair automatically only when it is the sole candidate on both sides,
  the amounts are equal, and both sides carry the same transaction reference (for example the same
  UPI reference number); auto-links MUST be marked as automatic, listed for review, audited, and
  undoable. Every other pair, including any case with more than one equally likely candidate or a
  fee difference, MUST be left as a proposal for the owner.
- **FR-023**: System MUST let the owner confirm proposals individually or in bulk, link any two
  entries manually, and unlink a confirmed transfer; each action MUST be audited.
- **FR-024**: Confirming a transfer MUST ensure neither side counts as income or expense, correcting
  any prior categorisation by reclassification under F01 rules, never by editing posted entries.
- **FR-025**: Credit-card bill payments, ATM withdrawals into a cash wallet, deposit funding and
  deposit maturity proceeds MUST be treated as transfers between the owner's accounts.
- **FR-026**: Transfers to or from accounts that are not tracked MUST NOT be proposed as own-account
  transfers.

**Fixed and recurring deposits**

- **FR-027**: Fixed deposits MUST record principal, interest rate, compounding and payout basis
  (periodic payout or cumulative), start date, maturity date, linked funding/payout account,
  auto-renewal choice and holders.
- **FR-028**: Recurring deposits MUST record instalment amount, frequency, rate, start date, tenure
  and linked funding account, and MUST create an F01 recurring item for the instalments.
- **FR-029**: System MUST show each deposit's expected maturity date and amount as a labelled
  projection, stating the rate and compounding basis used, separate from its actual balance.
- **FR-030**: System MUST record interest credits as interest income, with tax deducted at source
  recorded separately as tax paid in advance.
- **FR-031**: System MUST support premature closure, recording any penalty or reduced interest as
  shown by the actual payout, and auto-renewal as a new deposit linked to its predecessor.

**Lifecycle**

- **FR-032**: Accounts MUST support the states open, active, dormant, closed and replaced (with a
  link to the successor), and MUST keep full history in every state.
- **FR-033**: System MUST refuse to close an account with a non-zero balance and offer to record the
  final transfer or a write-off adjustment first.
- **FR-034**: Reopening a closed account MUST require a reason and be audited.

**Security and privacy**

- **FR-035**: Full bank account and card numbers MUST be stored with field-level encryption,
  displayed only as the last 4 digits, and revealed in full only after re-authentication, with each
  reveal audited; the full numbers MAY be used inside the platform for statement and bureau matching.
- **FR-036**: System MUST NOT accept or store net-banking passwords, card PINs, CVVs or OTPs for any
  account.
- **FR-037**: Account data MUST be visible only to authenticated members of the owning household and
  isolated from every other household.

### Key Entities *(include if feature involves data)*

- **Institution**: a bank, card issuer or other provider, from a shared reference list (name, short
  code); "other" allowed with a free name.
- **Financial account**: a real-world account (type, institution, nickname, masked identifier,
  currency, open/close dates, lifecycle state, predecessor/successor link), backed by exactly one
  F01 ledger account.
- **Person**: an individual in the household's records (owner, family member, friend) who can be a
  holder or responsible party; not necessarily a platform user.
- **Holding share**: an effective-dated record of a person's legal share and economic-responsibility
  share in an account.
- **Credit card details**: credit limit and card-specific attributes on a card account (billing
  cycle and statement detail are added by F19).
- **Deposit terms**: FD or RD terms (principal or instalment, rate, compounding, payout basis,
  tenure, maturity date, auto-renewal, linked account).
- **Statement**: an account's statement for a period (start, end, opening and closing balances,
  optional source document, state: received, reconciled, broken, or superseded when the owner
  replaces it with an overlapping statement).
- **Cleared mark**: the link between a ledger entry and the statement on which it appears.
- **Cash count**: a dated counted amount for a cash wallet, acting as its reconciliation.
- **Transfer link**: the confirmed pairing of an outflow and an inflow between two tracked accounts,
  with any fee difference, and how it was made (proposed and confirmed, or manual).
- **Transfer proposal**: a suggested pairing with its reasons and state (open, confirmed,
  dismissed, or stale when either side has been linked through another pairing).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For a representative month (about 300 transactions across 8 accounts), the owner can
  reconcile all 8 account statements in under 15 minutes in total, leaving at least half of the
  binding 30-minute monthly-close budget for import and categorisation.
- **SC-002**: On the same representative month, at least 95% of true own-account transfers are
  auto-linked or proposed, and 0 incorrect pairs are auto-linked.
- **SC-003**: After transfer confirmation, own-account transfers, card bill payments, ATM
  withdrawals and deposit funding contribute ₹0.00 to income and expense totals.
- **SC-004**: In test data with deliberately removed statements, the coverage map identifies 100% of
  missing account-months and reports 0 false gaps.
- **SC-005**: 100% of reconciled statements have closing balance equal to the ledger balance on the
  statement date; 100% of later changes that break a reconciliation are flagged.
- **SC-006**: For accounts with mixed holders and responsibility, the owner's figures in both views
  match hand-computed expected values to the paisa in 100% of test cases.
- **SC-007**: Full account numbers never appear on any screen, export or notification without
  re-authentication (verified across every view), and every reveal has an audit record.
- **SC-008**: An owner with no accounting knowledge can register a new account with holders in
  under 2 minutes, measured with at least 5 participants, 90% completing on first attempt.
- **SC-008a**: For foreign-currency test accounts, balances and reconciliation match their statements
  in the account's currency to the smallest unit, INR values match the stated rate for the date in 100%
  of cases, and exchange-rate movements contribute ₹0.00 to income and spending.
- **SC-009**: Cross-household access attempts to account data are refused in 100% of automated
  isolation tests.

## Assumptions

- **F01 first**: accounts are built on the F01 ledger; balances, opening balances, reclassification,
  recurring items and adjustments use F01 behaviour.
- **Manual statements until F03**: in this feature the owner enters statement periods and balances
  (optionally attaching the file); F03 will create statements and their lines automatically and
  feed the same reconciliation.
- **Transfer window**: 3 days is the default matching window; the owner can change it per household.
  Pairs with a shared reference and a single candidate are auto-linked (clarified 2026-11-28); all
  others wait for the owner.
- **Net-worth default (confirmed 2026-11-28)**: "my" figures use economic responsibility by default
  and a legal view is available (R-060).
- **Foreign-currency accounts (clarified 2026-11-28)**: supported. INR remains the reporting
  currency; exchange rates come from a published reference rate per currency and date (the specific
  source is chosen in the plan), shared as reference data, and fetched without revealing household
  holdings. Reference rates are not published on weekends and holidays, so "the rate for a date"
  means the latest published rate dated on or before it and no more than 4 calendar days earlier.
  The rate's own date is always shown. If no such rate exists, the INR value is unknown.
- **Deposit interest**: the platform records interest as credited by the bank (facts) and projects
  maturity from the stated terms; it does not accrue unpaid interest into balances.
- **Cards**: F02 holds the card as an account with its limit and balance; everything about billing
  cycles, statements, EMIs, utilisation and rewards is F19.
- **Shared reference data**: the institution list is shared across households and maintained
  centrally; households cannot change it but can add "other" institutions for their own use.
