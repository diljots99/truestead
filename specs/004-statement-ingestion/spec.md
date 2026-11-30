# Feature Specification: Statement & Email Ingestion

**Feature Branch**: `004-statement-ingestion` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F03 Ingestion", drawn from `docs/requirements/feature-catalogue.md`
(F03 and its third-batch amendment), `docs/requirements/requirements-register.md` and
`.specify/memory/constitution.md`.

**Traces to**: R-003 (ingest from email, PDF, statements, Excel), R-025 (detect duplicate
transactions), R-029 (CSV, Excel and PDF bank-statement import), R-037 (UPI narration parsing),
R-045 (bank statement imports: HDFC, SBI, ICICI, IDFC, etc.), R-064 (month closed in under 30
minutes), B-001, B-003. Decision Q-06 (mailboxes beyond Gmail), resolved 2026-11-28: any mailbox. Constitution Principles II and
III (primary), I, V, X, XI.

**Owner's sub-features (verbatim from the catalogue)**: email ingestion; PDF ingestion; statement
ingestion; Excel and spreadsheet ingestion.

**Depends on**: F01 Ledger core (`specs/001-ledger-core`) for posting, F02 Accounts
(`specs/002-account-management`) for accounts, statements, reconciliation and transfer matching,
and F09 Document vault (`specs/003-document-vault`) for storing every original.

## Overview

Ingestion turns the owner's real statements into verified ledger facts with as little typing as
possible. A statement arrives (uploaded, or collected from an authorised mailbox), its original is
kept in the vault, a parser for that bank or card reads its lines, and a verification gate proves
the extracted lines add up to the statement's own balances before anything is posted. Duplicates —
the same file, overlapping statement periods, or transactions already entered by hand — are caught
so nothing is counted twice. UPI narrations are broken into payee, UPI ID and reference so later
categorisation works. Statements that fail the gate post nothing and wait in a review queue.

## Clarifications

### Session 2026-11-28

- Q: Which mailboxes should the platform be able to collect statements from? → A: Any mailbox: Gmail,
  Outlook and any other provider offering secure read-only access, using the provider's authorisation
  flow where available and otherwise an opt-in, encrypted app-specific password; several mailboxes per
  household, including each member's own.
- Q: Should bank and card alert emails and SMS be read so transactions appear before the statement? →
  A: Alert emails yes, posted as Inferred (unconfirmed) transactions that the statement later confirms
  or flags; SMS alerts no.
- Q: May an AI service read statements in formats with no dedicated reader? → A: Keep AI use low.
  The owner's own AI assistant, through an authorised connector, studies a new format and creates a
  deterministic reader, saved only when its samples pass the balance check; the platform then uses
  that reader for every future statement in that format, and fixes are made the same way. Direct
  in-platform AI reading is optional, off by default, and needs the owner's own AI key.
- Q: Should a verified, duplicate-free statement post by itself or wait for one click? → A: Post
  automatically by default, listed in "posted today" for review and undo by reversal; anything needing
  a decision waits; any account can be switched to manual one-click posting.

## Scope boundaries

- **In scope**: manual upload and authorised email collection of statements; PDF (including
  password-protected), XLS, XLSX and CSV; institution-specific parsers for the eight starting
  formats; column mapping for other spreadsheet formats; the verification gate; review queue;
  duplicate detection at document, period and transaction level; matching imported lines to
  manually entered entries; UPI narration parsing; posting verified lines to the ledger and creating
  the F02 statement record; creating and fixing deterministic readers for new formats through an
  authorised assistant connector; optional AI reading with the owner's own AI key (clarified
  2026-11-28).
- **Out of scope (other features)**: automatic categorisation and recurring/unusual-spend detection
  (F04); card statement summary fields beyond what the gate needs, such as EMI conversion,
  reward points and minimum due (F19); loan statements of account (F05); investment statements
  such as CAS and broker statements (F06); bureau reports (F20); SMS alerts (see Assumptions).
  Transaction alert emails are in scope (clarified 2026-11-28).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Import a bank statement and post it after it is verified (Priority: P1)

The owner uploads last month's HDFC savings statement PDF. The system stores the original in the
vault, recognises the bank and format, reads every transaction line, the opening and closing
balances and the statement period, matches it to the owner's HDFC savings account, and checks that
the lines reconcile to the statement's own balances. The owner sees a summary ("142 lines, opening
₹18,240.00, closing ₹21,905.50, verified"); with nothing left to decide, it posts automatically and
appears in a "posted today" list the owner can review. The account's statement for that month is then
recorded and reconciled.

**Why this priority**: This is the core loop that replaces typing, and the single biggest part of
the binding 30-minute monthly close (Principle V).

**Independent Test**: Import one anonymised HDFC savings statement, confirm the gate passes, post it,
and confirm the ledger has exactly one entry per statement line, the account balance on the
statement end date equals the statement closing balance, and the F02 statement is reconciled with
every line cleared.

**Acceptance Scenarios**:

1. **Given** an HDFC savings account and its October statement PDF, **When** the owner uploads it,
   **Then** the original is stored in the vault, the format is identified as "HDFC Bank savings
   statement (PDF)", and the statement is matched to the account by its masked account number.
2. **Given** the extracted lines, **When** the gate runs, **Then** it passes only if the running
   balance chain is continuous line to line, or opening balance plus credits minus debits equals the
   closing balance, to the paisa.
3. **Given** a verified statement with no duplicates to decide, **When** it is posted (automatically,
   or by the owner's one click on accounts set to manual), **Then** every line becomes one
   ledger entry against the account (category tag Uncategorised until F04 or the owner categorises
   it), each entry links to the document and its page and line, each is marked Verified, and an F02
   statement is created and reconciled.
4. **Given** a posted statement, **When** the owner opens any of its entries, **Then** they can jump
   to the exact place in the original document it came from.
5. **Given** a statement for an account the owner has not registered yet, **When** uploaded, **Then**
   the owner is offered to create the account (pre-filled with the institution and masked number) or
   to pick an existing one; nothing is posted until an account is chosen.
6. **Given** a statement whose balances are stated with account-holder name and number, **When**
   matched, **Then** the holder name is shown for the owner to check, but no full account number is
   displayed.

---

### User Story 2 - Statements that fail verification go to review and post nothing (Priority: P1)

A statement's lines do not add up — perhaps a page was missing from the PDF or a line was misread.
The system posts nothing, puts the statement in the review queue and shows exactly where the
running balance breaks. The owner can correct misread lines side by side with the original, or
supply the missing page, and re-run the gate.

**Why this priority**: The gate is a constitution rule (Principle III) and the main defence against
wrong facts entering the ledger.

**Independent Test**: Import a statement with one deliberately altered line amount; confirm nothing is
posted, the review queue shows the break at the right line, correcting the line lets the gate pass,
and the correction is audited.

**Acceptance Scenarios**:

1. **Given** extracted lines whose running balance breaks at line 57, **When** the gate runs,
   **Then** the statement fails, nothing is posted, and the review queue shows the break at line 57
   with the expected and found balances.
2. **Given** a failed statement, **When** the owner corrects a misread amount while viewing the
   original page beside it, **Then** the correction is recorded with who and why, and the gate re-runs.
3. **Given** a statement whose page 3 of 5 is missing, **When** the gate runs, **Then** it fails with
   the gap identified by date and balance, and the owner can attach the complete document to replace
   the extraction.
4. **Given** a failed statement the owner cannot fix, **When** they leave it, **Then** it stays in the
   queue, the account's coverage map shows that month as received-not-reconciled, and no partial
   entries exist.
5. **Given** a statement that passes the gate, **When** the owner nevertheless spots a wrong payee
   name, **Then** they can correct the description before posting without affecting the gate.

---

### User Story 3 - Never count anything twice (Priority: P1)

The owner uploads a statement already imported, uploads a statement whose period overlaps the last
one, or imports a month in which they had already recorded some transactions by hand. The system
recognises each case and never creates a second copy of a transaction.

**Why this priority**: Double counting corrupts every total (Principle II, R-025); it is the second
most damaging error after unbalanced entries.

**Independent Test**: Import the same statement twice; import an overlapping statement (01–31 Oct and
15 Oct–14 Nov); import a month containing three manually entered transactions; confirm the ledger
contains each real transaction exactly once.

**Acceptance Scenarios**:

1. **Given** an already-imported file, **When** uploaded again, **Then** the vault recognises the
   identical file and nothing is extracted or posted again.
2. **Given** the same statement downloaded again (a different file with the same contents), **When**
   imported, **Then** the system recognises the same account, period and lines and posts nothing new.
3. **Given** an imported statement for 01–31 Oct, **When** a statement for 15 Oct–14 Nov is imported,
   **Then** lines from 15–31 Oct are recognised as already imported and only 01–14 Nov lines are
   posted.
4. **Given** a manually entered ₹450.00 expense on 12-Oct from HDFC savings, **When** the October
   statement contains a ₹450.00 debit on 12-Oct or 13-Oct, **Then** the system proposes they are the
   same; on confirmation no second entry is posted and the manual entry is linked to the statement
   line and becomes Verified.
5. **Given** two genuine identical ₹20.00 payments to the same payee on the same day within one
   statement, **When** imported, **Then** both are posted, because lines within one statement are
   distinguished by their position and running balance, not merged.
6. **Given** a possible duplicate the system is not sure about, **When** shown, **Then** the owner
   decides; nothing is merged or dropped silently.

---

### User Story 4 - Import from the eight starting bank and card formats (Priority: P1)

The owner's statements come from HDFC Bank, SBI, ICICI Bank, IDFC FIRST Bank, Union Bank of India,
slice, OneCard and SBI Card. Each has a dedicated parser that knows its layout, date formats,
debit/credit conventions and balance fields, for both PDF and (where the bank provides it) Excel or
CSV downloads.

**Why this priority**: "Done means working on the owner's real data formats" (Principle V); these
eight are the formats found in Phase A.

**Independent Test**: For each of the eight formats, import its anonymised reference statement and
confirm every line, date, amount, direction and balance matches the reference output exactly.

**Acceptance Scenarios**:

1. **Given** an anonymised reference statement for each of the eight formats, **When** imported,
   **Then** the extracted lines equal the reference output exactly and the gate passes.
2. **Given** a credit-card statement (slice, OneCard or SBI Card), **When** imported, **Then** the
   gate checks previous balance plus purchases, fees and interest minus payments and credits equals
   the total amount due, and lines post against the card account (purchases increase what is owed;
   payments are proposed as transfers from the paying account via F02).
3. **Given** a bank changes its statement layout so the parser cannot read it, **When** imported,
   **Then** the statement fails clearly as "format not recognised or changed" and goes to review;
   it is never posted on a partial reading.
4. **Given** a parser is improved, **When** the owner re-runs a statement still in review, **Then**
   the new parser version is used and recorded; posted statements are not re-read automatically.

---

### User Story 5 - Collect statements from email automatically (Priority: P2)

The owner (or any household member, for their own mailbox) authorises read-only access to a mailbox —
Gmail, Outlook, Yahoo, Zoho, a work mailbox or any other provider that allows secure read-only access — and
chooses which senders, folders or labels to watch
(for example statements from HDFC, SBI Card and OneCard). New statement emails are collected on a
schedule, their attachments stored in the vault and imported, and the owner sees what arrived.

**Why this priority**: Removes the monthly chore of downloading statements, but manual upload already
delivers the core value.

**Independent Test**: Connect a test mailbox, set a sender filter, deliver a statement email with a
password-protected attachment, and confirm it is collected, stored once, unlocked with the saved
password, imported and shown in the import list; confirm emails outside the filter are never read.

**Acceptance Scenarios**:

1. **Given** the owner connects a mailbox (Gmail, Outlook or another provider), **When** authorising,
   **Then** only read-only access is requested, and the owner sets the senders, folders or labels and
   start date that may be read.
2. **Given** a new email from a watched sender with a statement attachment, **When** collection runs,
   **Then** the attachment is stored in the vault with the email recorded as its source and imported
   as in User Story 1.
3. **Given** emails outside the owner's chosen scope, **When** collection runs, **Then** they are
   never read or stored.
4. **Given** the mailbox authorisation expires or is revoked, **When** collection next runs, **Then**
   the owner is told collection has stopped and how to reconnect; nothing fails silently.
5. **Given** the owner disconnects the mailbox, **When** confirmed, **Then** access is revoked, no
   further mail is read, and already-collected documents remain in the vault.
6. **Given** an email whose statement is in the body rather than an attachment (for a supported
   format), **When** collected, **Then** the email itself is stored as the original and parsed.
7. **Given** a transaction alert email from a watched sender ("₹450.00 debited via UPI to SWIGGY"),
   **When** collected, **Then** the email is stored in the vault and a transaction is posted on the
   matching account as Inferred ("unconfirmed — from alert"), with UPI details parsed; it counts in
   balances and totals like any other entry.
8. **Given** an alert-based transaction, **When** the statement covering its date is imported, **Then**
   the matching statement line confirms it (linked, status Verified, no second entry); if the statement
   amount differs, the entry is corrected to the statement's figures by reversal and re-posting.
9. **Given** an alert-based transaction with no matching line in the statement that covers its date,
   **When** that statement is posted, **Then** the owner is asked whether it was reversed, failed or is
   on another account; nothing is removed silently.

---

### User Story 6 - Import a spreadsheet in an unfamiliar format (Priority: P2)

The owner has a CSV or Excel export from a bank or wallet with no dedicated parser. They map its
columns once (date, description, debit, credit or signed amount, balance, reference), the system
shows a preview and runs the gate, and the mapping is saved for the next file of the same layout.

**Why this priority**: Covers banks beyond the first eight without waiting for a new parser.

**Independent Test**: Import an unknown-layout CSV, map its columns, confirm the preview and gate,
post it, then import a second file of the same layout and confirm the saved mapping is applied
automatically.

**Acceptance Scenarios**:

1. **Given** an unrecognised CSV, **When** uploaded, **Then** the owner is shown its first rows and
   asked to map columns, date format and debit/credit convention.
2. **Given** a mapped file without opening and closing balances, **When** the gate runs, **Then** the
   owner must enter the statement's opening and closing balances (or the file must have a running
   balance column) before it can pass.
3. **Given** a saved mapping, **When** another file with the same header layout is uploaded for the
   same account, **Then** the mapping is applied automatically and shown for confirmation.

---

### User Story 7 - Understand UPI payments (Priority: P2)

Most of the owner's spending is UPI. The system reads each UPI narration and records the payee name,
UPI ID (VPA), UPI reference number, direction and the payer/payee bank where present, so the owner
sees "Swiggy (swiggy@ybl)" instead of a cryptic string, and later features can categorise and total
UPI spend.

**Why this priority**: Makes imported lines understandable and is the base for F04 categorisation
and UPI views (R-037), but posting is correct without it.

**Independent Test**: Run the UPI narration samples from each of the eight formats and confirm payee,
VPA, reference and direction are extracted for each; confirm an unparseable narration keeps its
original text and is marked unparsed.

**Acceptance Scenarios**:

1. **Given** a narration such as "UPI/DR/412345678901/SWIGGY/YESB/swiggy@ybl/Payment", **When**
   imported, **Then** the line shows payee "SWIGGY", VPA "swiggy@ybl", reference "412345678901",
   direction debit, and bank "YESB".
2. **Given** a narration the system cannot parse, **When** imported, **Then** the original narration
   is kept unchanged and the line is marked "UPI details not recognised"; nothing is guessed.
3. **Given** the same UPI reference appearing on both the sender's and receiver's statements of two
   of the owner's accounts, **When** both are imported, **Then** the reference is used as strong
   evidence in the F02 transfer proposal.
4. **Given** any parsed line, **When** shown, **Then** the original narration is always available
   alongside the parsed fields.

---

### User Story 8 - Add a reader for a new statement format through my assistant (Priority: P2)

A statement arrives from a bank with no reader. The owner opens their own AI assistant (for example
Claude), which is connected to the platform through an authorised connector, and asks it to look at
the statement in the review queue and build a reader for that format. The assistant studies the
sample, writes a reader definition, and tests it against the sample; the platform saves it only if
the sample passes the balance check exactly. From then on, statements in that format are recognised
and read by the saved reader with no AI involved. If a later month in the same format fails, the
owner asks the assistant to fix the reader the same way, creating a new version.

**Why this priority**: Covers banks beyond the first eight quickly while keeping every routine import
deterministic and AI-free; the assistant is used only to create or fix a reader.

**Independent Test**: Connect a test assistant, give it an unknown-format sample, have it create a
reader, confirm the reader is saved only after the sample passes the gate, re-import the same sample
twice with identical results and no AI calls, then break the reader with a changed-layout month and
confirm the statement goes to review, the reader is flagged, and a fixed version passes both months.

**Acceptance Scenarios**:

1. **Given** the owner has authorised the assistant connector, **When** their assistant requests the
   unknown-format statement in review, **Then** it receives only that statement and its extracted
   text, within the scope the owner granted, and the access is audited.
2. **Given** a reader definition submitted through the connector, **When** the platform tests it,
   **Then** it is saved (version 1, household reader, with the sample attached) only if the sample's
   extracted lines pass the verification gate exactly; otherwise the failures are returned and nothing
   is saved.
3. **Given** a saved reader, **When** a new statement in that format is uploaded or collected, **Then**
   the platform recognises the format and reads it with the reader deterministically: the same file
   always produces identical lines, and no AI service is called.
4. **Given** a later statement in that format that fails the gate with the saved reader, **When** it
   happens, **Then** the statement goes to review, the reader is flagged "needs fix" with the failing
   statement attached, and nothing is posted.
5. **Given** a fix submitted through the connector, **When** tested, **Then** the new version is saved
   only if it passes the gate on every sample attached to the reader (old and new months); earlier
   versions are kept, and the statement in review can be re-run.
6. **Given** the owner revokes the connector, **When** revoked, **Then** no further access is possible and
   saved readers keep working.

---

### User Story 9 - See the month's import status at a glance (Priority: P3)

The owner opens the import overview and sees, for the month, which statements have arrived, which
are verified and posted, which are in review and why, and which accounts are still missing a
statement.

**Why this priority**: Makes the monthly close quick to drive, building on the stories above.

**Independent Test**: With statements in each state for a month, confirm the overview counts and
lists match, and each item opens the right statement or review.

**Acceptance Scenarios**:

1. **Given** eight accounts for October with five posted, one in review and two missing, **When** the
   owner opens the overview, **Then** it shows exactly that, with the review reason and links to the
   F02 coverage map for the missing ones.
2. **Given** an import that is still processing, **When** shown, **Then** its progress is visible and
   the owner is notified when it finishes or fails.

---

### Edge Cases

- **Password-protected PDF without a saved password**: stored locked in the vault; the import waits
  in review as "password needed" until the owner enters it.
- **Scanned (image-only) statement**: text is recognised, but a statement read from images must
  still pass the gate; if any value is uncertain it goes to review rather than posting.
- **Statement in a locked period** (F01): lines dated in a locked month cannot post; the statement
  goes to review explaining the lock, and the owner unlocks the period or posts the missing facts as
  corrections in the open period.
- **Lines dated outside the stated statement period**: flagged in review, not silently posted.
- **Zero-transaction statement**: accepted when opening equals closing balance; it still counts as
  received and reconciled for coverage.
- **Reversed or failed transactions** shown on a statement (a debit and its reversal): both lines
  are posted as they appear, so the balance chain holds; neither is dropped.
- **Amounts with commas, "Cr/Dr" suffixes, brackets or minus signs**: interpreted per the format's
  convention; any amount that cannot be read unambiguously sends the statement to review.
- **Dates in different formats** (DD/MM/YY, DD-Mon-YYYY): interpreted per format; an ambiguous date
  sends the statement to review.
- **Foreign-currency card spends**: posted at the INR amount charged, with any original currency
  amount shown on the statement kept as reference (F01 rule).
- **Statement matches two registered accounts** (same bank, same last digits): the owner chooses.
- **Email with several attachments** (statement plus terms and conditions): only recognised
  statements are imported; other attachments are stored only if the owner's scope says so.
- **The same statement arriving by email and by manual upload**: recognised as a duplicate.
- **Processing interrupted mid-import**: nothing is posted; the import resumes or restarts cleanly.

## Requirements *(mandatory)*

### Functional Requirements

**Intake**

- **FR-001**: System MUST accept statements by manual upload (single or batch) and by authorised
  email collection, in PDF (including password-protected and image-only PDFs), XLS, XLSX, CSV and
  email-body form.
- **FR-002**: Every original MUST be stored in the document vault (F09), unaltered and fingerprinted,
  before any extraction; every extracted line MUST link to its document and location (page and line,
  or row).
- **FR-003**: System MUST identify the institution, statement type (bank account or credit card) and
  format of each statement, and match it to a registered account by masked account number,
  institution and holder name, asking the owner when the match is missing or ambiguous.
- **FR-004**: System MUST use the vault's saved password (when the owner opted in) to open protected
  files, and otherwise ask the owner for the password.

**Parsing**

- **FR-005**: System MUST provide dedicated parsers for HDFC Bank, State Bank of India, ICICI Bank,
  IDFC FIRST Bank and Union Bank of India account statements, and for slice, OneCard and SBI Card
  credit-card statements, covering PDF and each bank's spreadsheet download where one exists.
- **FR-006**: Each parser MUST extract statement period, opening balance, closing balance (or for
  cards, previous balance and total amount due), and for each line: date, description/narration,
  amount, direction, running balance where shown, and reference number where shown.
- **FR-007**: System MUST record which parser and parser version read each statement; parsers are
  shared across households, versioned, and never changed per household.
- **FR-008**: For spreadsheets with no dedicated parser, System MUST let the owner map columns, date
  format and debit/credit convention, preview the result, and save the mapping for files of the same
  layout and account.
- **FR-009**: A statement whose format is unrecognised, whose layout has changed, or any of whose
  amounts or dates cannot be read unambiguously MUST go to review and MUST NOT post anything.

**Readers for new formats**

- **FR-009a**: Readers MUST be deterministic: a reader is a declarative definition (layout markers,
  field locations, patterns, column rules, date and amount conventions) run by the platform's own
  reading engine, never executable code; the same file with the same reader version MUST always give
  identical results, and no AI service is called during routine reading.
- **FR-009b**: System MUST recognise each statement's format and select the matching reader (built-in or
  household reader), recording reader and version on the import.
- **FR-009c**: System MUST provide an assistant connector (a standard tool interface that the owner's
  own AI assistant can use) that, only after the owner's explicit authorisation and within the scope
  granted, lets the assistant read statements waiting in review and their extracted text, list
  readers and their samples, submit new readers or reader fixes, and re-run a statement in review.
  Every connector action MUST be audited, and the owner MUST be able to revoke access at any time.
- **FR-009d**: A submitted reader or fix MUST be saved as a new version only if every sample attached to
  it passes the verification gate exactly; failures MUST be returned to the submitter and nothing saved.
  Statements used as samples MUST remain in the vault and be linked to the reader.
- **FR-009e**: When a saved reader fails the gate on a new statement, the statement MUST go to review,
  the reader MUST be flagged "needs fix" with the statement attached as a new sample, and nothing posted.
- **FR-009f**: Household readers MUST be stored per household and versioned; earlier versions MUST be
  kept, and imports MUST record the version used.
- **FR-009g**: Optionally, the owner MAY enable AI reading of unknown formats by supplying their own AI
  provider key: off by default; the key stored encrypted, never displayed and revocable; identifiers
  redacted where possible; each use audited; and AI-read results MUST still pass the verification gate
  and be reviewed by the owner before posting. AI reading MUST NOT replace a saved reader for a format
  that has one.

**Verification gate**

- **FR-010**: Before posting, every statement MUST pass a verification gate: either the running
  balance chain is continuous for every line, or opening balance plus credits minus debits equals
  the closing balance (for cards: previous balance plus charges minus payments and credits equals
  the total amount due), exactly to the paisa.
- **FR-011**: A statement that fails the gate MUST post nothing and MUST enter the review queue with
  the reason and, where possible, the first line at which the balance breaks.
- **FR-012**: System MUST check each new statement's opening balance against the account's previous
  statement closing balance and flag any gap.
- **FR-013**: System MUST let the owner correct extracted values of a statement in review while
  viewing the original, record each correction (who, what, why), and re-run the gate; the gate
  itself MUST NOT be bypassable.

**Duplicates**

- **FR-014**: System MUST NOT import the same original twice (F09 fingerprint), and MUST recognise a
  re-downloaded copy of the same statement by its account, period and lines.
- **FR-015**: For overlapping statement periods on the same account, System MUST recognise lines
  already imported and post only lines not yet in the ledger.
- **FR-016**: System MUST propose matches between imported lines and existing unimported (for example
  manually entered) entries on the same account with the same amount within 3 days; on owner
  confirmation, the existing entry is linked to the statement line, becomes Verified, and no second
  entry is posted.
- **FR-017**: System MUST NOT merge distinct lines within a single statement, even if identical in
  date, amount and description.
- **FR-018**: Uncertain duplicates MUST be left for the owner to decide; nothing is dropped or merged
  silently.

**Posting**

- **FR-019**: A verified statement MUST post all-or-nothing (automatically per FR-023, or with one owner
  action): one F01 entry per new line, against the matched account, with category tag Uncategorised
  (or as set by F04),
  status Verified, and provenance to document and location.
- **FR-020**: Posting a verified statement MUST create the F02 statement record for the account and
  period, mark its lines cleared, and mark it reconciled when the F02 rule is met.
- **FR-021**: After posting, System MUST hand the new lines to F02 transfer matching so own-account
  movements (including card payments) are proposed as transfers.
- **FR-022**: Lines dated in a locked period (F01) MUST NOT post; the statement MUST go to review
  explaining the lock.
- **FR-023**: By default, a statement that passes the gate with no duplicates or account matches to
  decide MUST post automatically and appear in a "posted today" list with an undo (by F01 reversal);
  anything needing a decision MUST wait. The owner MUST be able to switch any account to manual
  one-click posting.

**UPI**

- **FR-024**: System MUST parse UPI narrations from all eight starting formats into payee name, VPA,
  UPI reference number, direction and bank code where present, keeping the original narration
  unchanged alongside.
- **FR-025**: Narrations that cannot be parsed MUST be marked unparsed with their original text; no
  field may be guessed.
- **FR-026**: UPI reference numbers MUST be available to F02 transfer matching as evidence.

**Email**

- **FR-027**: System MUST connect to any mailbox provider that offers secure read-only access
  (including Gmail and Outlook), only after the mailbox owner's explicit authorisation, using the
  provider's own authorisation flow where one exists; it MUST read only emails within the owner-defined
  scope (senders, folders or labels, start date). Several mailboxes per household, including each
  member's own, MUST be supported.
- **FR-028**: System MUST collect new in-scope emails at least every hour and on demand, store recognised
  statement attachments (or statement email bodies) in the vault with the email as source, and
  import them.
- **FR-029**: System MUST tell the owner when email collection stops working (expired or revoked
  access, errors), and MUST let the owner disconnect at any time, revoking access without removing
  already-collected documents.
- **FR-029a**: System MUST read transaction alert emails from watched senders for the eight starting
  institutions (and others as alert readers are added), store each alert email in the vault, and post
  each alert as a transaction on the matching account with status Inferred and source "alert"; alerts
  for accounts the owner has not registered MUST wait in review.
- **FR-029b**: When a statement is imported, System MUST match its lines to alert-based transactions
  (same account, amount, date within 3 days, reference where present), confirm them as Verified without
  posting a second entry, correct differing amounts by reversal and re-posting, and raise alert-based
  transactions left unmatched by a statement covering their date for the owner to resolve.
- **FR-029c**: Duplicate alerts (the same alert received twice, or an alert and a reminder for the same
  transaction) MUST be recognised and posted once.
- **FR-030**: System MUST NOT store a mailbox's main account password. Where a provider offers only an
  app-specific password, it MAY be stored only on opt-in, encrypted, never displayed and revocable at
  any time. Email content outside the scope MUST never be read or stored, and connections MUST be
  encrypted.

**Review and status**

- **FR-031**: System MUST provide a review queue listing every statement that needs the owner
  (password needed, account match needed, format not recognised, gate failed, duplicates to decide,
  locked period), with the reason and the action needed.
- **FR-032**: System MUST provide a monthly import overview per account: received, verified, posted,
  in review (with reason), or missing (linked to the F02 coverage map).
- **FR-033**: Imports MUST show progress while processing and notify the owner on completion or
  failure; an interrupted import MUST leave nothing posted.
- **FR-034**: Every import, extraction correction, duplicate decision, posting, mapping save and
  mailbox connect/disconnect MUST write an audit record.

**Privacy and tenancy**

- **FR-035**: Statement content MUST NOT be sent to external services (including external text
  recognition or AI) without the owner's explicit, per-integration authorisation.
- **FR-036**: Full account numbers read from statements MUST be stored protected and displayed only
  masked; holder data MUST NOT appear in logs.
- **FR-037**: Imports, review items, mappings and mailbox connections MUST be visible only to the
  owning household and isolated from every other household.

### Key Entities *(include if feature involves data)*

- **Import**: one attempt to ingest one original document (source: upload or email; document;
  matched account; parser and version; state: processing, needs review, verified, posted, failed;
  reason).
- **Extracted statement**: the statement-level values read from a document (institution, type,
  account match, period, opening and closing balances or card totals) and the gate result.
- **Extracted line**: one statement line (date, narration, amount, direction, running balance,
  reference, location in document, parsed UPI fields, duplicate status, link to posted entry).
- **Gate result**: pass or fail, the check used (balance chain or totals), and the break point if
  failed.
- **Extraction correction**: an owner change to an extracted value with who, when, before/after and
  reason.
- **Duplicate decision**: a proposed or confirmed relationship between an extracted line and an
  existing entry or earlier line (same, not same), with who decided.
- **Parser**: shared, versioned built-in reader for one institution's statement format.
- **Household reader**: a deterministic, declarative reader definition created or fixed through the
  assistant connector for one format; versions, attached sample statements, status (active, needs fix).
- **Assistant connector authorisation**: the owner's grant for their AI assistant (scope, granted date,
  revoked date) and its audited actions.
- **AI reading setting**: off by default; when on, the owner's encrypted AI provider key and usage log.
- **Column mapping**: a household-saved mapping for a spreadsheet layout, tied to an account.
- **Mailbox connection**: an authorised read-only mailbox with its scope (senders, labels, start
  date), status and last collection time.
- **UPI details**: payee name, VPA, reference, direction and bank code parsed from a narration.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001a**: Household readers produce identical results on repeated reads of the same file in 100%
  of checks, make 0 AI calls during routine imports, and are saved only when all their samples pass the
  gate (verified in 100% of submissions).
- **SC-001**: For each of the eight starting formats, the anonymised reference statements are
  extracted with 100% of lines, dates, amounts, directions and balances exactly equal to the
  reference output.
- **SC-002**: For a representative month (about 300 transactions across 8 accounts), the owner
  spends under 5 minutes importing, verifying and posting all statements when none fail the gate,
  leaving the remainder of the binding 30-minute monthly-close budget for categorisation and
  reconciliation.
- **SC-003**: 100% of statements that fail the gate post nothing; 0 partially posted statements
  exist after any failure or interruption.
- **SC-004**: Re-importing the same or overlapping statements creates 0 duplicate ledger entries
  across a test set covering identical files, re-downloads and overlapping periods.
- **SC-005**: At least 95% of manually entered transactions present on an imported statement are
  proposed as matches, and 0 are merged without owner confirmation.
- **SC-006**: At least 98% of UPI narrations in the reference statements are parsed into payee, VPA
  and reference; 0 parsed fields differ from the narration's content.
- **SC-007a**: In a test month, 100% of alert-based transactions are either confirmed by the matching
  statement line or raised to the owner, and 0 are counted twice; alert emails become transactions
  within 1 hour of arrival during scheduled collection.
- **SC-007**: In-scope statement emails are collected and imported within 24 hours of arrival in 99%
  of cases; 0 out-of-scope emails are read.
- **SC-008**: Every posted ledger entry from an import opens to its exact place in the original
  document in 100% of checks.
- **SC-009**: A single statement of up to 500 lines is imported and verified in under 1 minute from
  upload.
- **SC-010**: Cross-household access attempts to imports and mailbox data are refused in 100% of
  automated isolation tests.

## Assumptions

- **Any mailbox (clarified 2026-11-28, Q-06)**: email collection supports any provider with secure
  read-only access; providers with their own authorisation flow (such as Gmail and Outlook) use it,
  others use an opt-in app-specific password.
- **Alerts (clarified 2026-11-28)**: transaction alert emails are ingested as Inferred transactions and
  confirmed by statements; SMS alerts are not read in this version, because reading phone messages
  needs a phone app or SMS forwarding.
- **Eight starting formats** are those found in Phase A and listed in R-045; "and more" in R-045 is
  covered by column mapping and by new parsers added as later reference-data versions.
- **Reference statements**: each parser is accepted against anonymised real statements kept as
  reference fixtures (never real data in the repository).
- **Readers from the assistant (clarified 2026-11-28)**: new formats are handled by deterministic
  readers that the owner's own assistant creates and fixes through the connector; AI is used only to
  create or fix a reader, and optional direct AI reading needs the owner's own key. Household readers
  that prove reliable may later be promoted to shared built-in readers through review.
- **Auto-posting by default (clarified 2026-11-28)**: verified, decision-free statements post
  automatically, reviewable and undoable; accounts can be switched to manual one-click posting.
- **Duplicate window**: 3 days for matching imported lines to manual entries, the same default as
  F02 transfer matching.
- **Card statement scope**: F03 reads card statements far enough to verify and post their lines; the
  full card statement model (EMIs, minimum due, reward points, billing cycle) is F19.
- **Other statement kinds** (loan statements of account, CAS, broker and EPF statements, bureau
  reports) are ingested by F05, F06 and F20 using the same vault, gate and review pattern.
