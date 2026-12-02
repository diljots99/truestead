# Feature Specification: Credit Score Tracking

**Feature Branch**: `020-credit-score-tracking` (spec directory; no git branch created)

**Created**: 2026-11-28

**Status**: Draft

**Input**: User description: "Specify F20", drawn from `docs/requirements/feature-catalogue.md` (F20,
third batch), `docs/requirements/requirements-register.md` and `.specify/memory/constitution.md`.

**Traces to**: R-039 ("CIBIL tracking: Credit score history and reports"), constitution Scope of Records
("Credit standing: credit-score history and bureau reports"), B-003 (never store credentials; no
scraping). Constitution Principles I, II and III (primary), VI, X, XI.

**Depends on**: F09 Vault (report storage, password-protected PDFs), F03 Ingestion (vault/gate/review
pattern), F02 Accounts, F05 Loans and F19 Credit cards (accounts to cross-check), F10 (reminders).

## Overview

The owner and each household member can upload their credit reports from the bureaus (CIBIL, Experian,
Equifax and CRIF High Mark). Each report is kept unaltered in the vault and read into its score, the
accounts the bureau holds (lender, type, ownership, limits, balances, overdue amounts, payment history),
and recent enquiries. The platform charts score history per bureau and, most importantly, cross-checks
every account on the report against the platform's own records: an account the bureau reports but the
platform does not know — such as the open question about a Union Bank account — is flagged immediately,
as are late payments, settled or written-off accounts, and enquiries the owner does not recognise. The
platform never logs in to a bureau and never scrapes; reports come only from the owner's upload or an
officially authorised integration.

## Clarifications

### Session 2026-11-30

- Q: How should credit reports be brought in and read? → A: As in F03: built-in readers for the four
  bureaus' consumer reports; reports arrive by owner upload or from watched emails (bureaus, bank or card
  apps); the owner's assistant builds or fixes readers through the connector when layouts change, checked
  against the report's own summary counts; optional AI reading with the owner's own key, owner-enabled,
  with personal identifiers masked; never logging in to a bureau or scraping.
- Q: Should the platform suggest actions to improve or protect the credit score? → A: Yes, rule-based
  suggestions, each showing the report or platform fact behind it (for example utilisation and the payment
  that brings it to 30%, disputing an unknown account); no score predictions, no products or lenders named,
  and the platform never acts.
- Q: Can anyone besides the member and the household owner be given access to a member's credit reports?
  → A: No. Only the member and the household owner; no grants to anyone else.

## Scope boundaries

- **In scope**: uploading bureau reports (PDF) and collecting them from watched emails (F03); reading score, personal details, accounts, payment history
  and enquiries; a reading check and review queue; score history per bureau and per person;
  cross-checking report accounts with platform accounts; flags for unknown accounts, late payments,
  adverse statuses, balance differences and unrecognised enquiries; differences between consecutive
  reports; dispute tracking; refresh reminders; an officially authorised integration if one becomes
  available, off by default.
- **Out of scope**: logging in to bureau websites, storing bureau credentials or scraping (never);
  filing disputes with bureaus (the owner does this; the platform tracks them); predicting or simulating
  scores (not provided); naming credit products or lenders (not provided). Rule-based suggestions are in
  scope (FR-017a).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Upload a bureau report and see my score (Priority: P1)

The owner downloads their CIBIL report and uploads it. The system stores it in the vault (unlocking it with
the saved or entered password), reads the score, report date, bureau and the sections, and shows the score
with its date. The report's personal details are stored protected.

**Why this priority**: The owner's requirement (R-039); everything else reads from the imported report.

**Independent Test**: Upload an anonymised CIBIL report; confirm the original is stored unaltered, the score
and date match, the accounts and enquiries counts equal the report's summary, and identifiers are masked.

**Acceptance Scenarios**:

1. **Given** a password-protected CIBIL report, **When** uploaded, **Then** it is stored unaltered in the
   vault as a bureau report for the chosen household member, unlocked with the saved or entered password.
2. **Given** the report is read, **When** shown, **Then** score, bureau, report date and member are displayed,
   and the report is linked as the source.
3. **Given** the report's summary states 9 accounts and 4 enquiries, **When** reading completes, **Then**
   exactly 9 accounts and 4 enquiries are read; any mismatch sends the report to the review queue and nothing
   is recorded from it.
4. **Given** personal details on the report (PAN, date of birth, addresses, phone numbers), **When** stored,
   **Then** they are protected and shown masked; full details need re-authentication.
5. **Given** a report already uploaded, **When** uploaded again, **Then** it is recognised as a duplicate.
6. **Given** reports from Experian, Equifax or CRIF High Mark, **When** uploaded, **Then** they are read the
   same way and kept under their bureau.

---

### User Story 2 - Find accounts I did not know about (Priority: P1)

The system cross-checks every account on the report with the platform's accounts, loans and cards. Each is
shown as matched, on the report but not in the platform (unknown), or in the platform but not on the
report. Unknown accounts are flagged prominently — for example an open Union Bank loan the owner has no
record of.

**Why this priority**: The catalogue's key reason for this feature: it catches unknown loans, such as the
open Union Bank question from Phase A. Unknown liabilities break "What do I owe?".

**Independent Test**: With a report listing 9 accounts, 7 of which exist in the platform, confirm 7 matched,
2 flagged unknown with details, and any platform loans or cards absent from the report listed separately.

**Acceptance Scenarios**:

1. **Given** report accounts and platform records, **When** cross-checked, **Then** each report account is
   matched by lender, account type, last digits, open date and sanctioned amount or limit, and shown as
   matched, possible match (needs confirmation) or unknown.
2. **Given** an open Union Bank account on the report with no platform record, **When** cross-checked,
   **Then** it is flagged "on your credit report but not in the platform" with lender, type, open date,
   ownership type, sanctioned amount, current balance and status.
3. **Given** an unknown account, **When** the owner acts, **Then** they can add it (pre-filled as an F02/F05/
   F19 record with outstanding marked from the report, status Derived), link it to an existing record, or
   mark it "not mine — dispute".
4. **Given** platform loans or cards not on the report, **When** shown, **Then** they are listed; private
   loans and other non-reporting items are marked as expected to be absent.
5. **Given** an account where the member is a guarantor or joint holder, **When** shown, **Then** the
   ownership type is displayed, and guarantee obligations are listed (a guarantee is not the member's debt
   unless called).

---

### User Story 3 - Spot problems on the report (Priority: P1)

The owner sees flags for: any late payment in an account's payment history (with month and days past due),
accounts reported as settled, written off, suit filed or wilful default, overdue amounts, and balances that
differ from the platform's figures as of the report date.

**Why this priority**: These are the items that harm credit standing and may indicate bureau errors the
owner must dispute.

**Independent Test**: Use a report with one 30-days-late month, one settled account and one balance
differing from the platform by ₹12,000; confirm three flags with details and links to the platform records.

**Acceptance Scenarios**:

1. **Given** payment history showing 30 days past due in Aug-2026 on a card, **When** shown, **Then** it is
   flagged with the month, days past due and the card, and compared with the platform's record of that
   month's bill status (F19) to show whether the platform agrees.
2. **Given** an account reported as settled or written off, **When** shown, **Then** it is flagged as an
   adverse status.
3. **Given** a report balance of ₹1,32,000.00 and a platform outstanding of ₹1,20,000.00 for that loan on the
   report date, **When** compared, **Then** a ₹12,000.00 difference is flagged, noting that bureaus often
   report with a delay of a month or more.
4. **Given** an overdue amount on the report, **When** shown, **Then** it is flagged with the platform's
   status for that account.
5. **Given** a closed loan still reported as open, **When** cross-checked, **Then** it is flagged as a
   possible reporting error.
6. **Given** a card with a ₹2,00,000.00 limit and ₹1,24,000.00 balance (62% utilisation), **When**
   suggestions are shown, **Then** one reads "Card utilisation is 62% (₹1,24,000 of ₹2,00,000); paying
   ₹64,000 before the statement date (from F19) brings it to 30%", with the facts and the rule shown, no
   predicted score change, and no payment made by the platform.

---

### User Story 4 - Review enquiries (Priority: P2)

The owner sees each enquiry (date, lender, purpose, amount if shown) and marks it recognised or not. An
unrecognised enquiry is flagged as possible misuse of identity.

**Why this priority**: Unknown enquiries can signal fraud; useful but less frequent than account checks.

**Independent Test**: With 4 enquiries, mark 3 recognised and 1 not; confirm the unrecognised one stays
flagged and appears in the dispute list.

**Acceptance Scenarios**:

1. **Given** report enquiries, **When** shown, **Then** each lists date, lender, purpose and amount where
   present.
2. **Given** an enquiry the owner marks not recognised, **When** saved, **Then** it is flagged and offered for
   dispute tracking.
3. **Given** an enquiry that appeared on an earlier report and was marked, **When** a new report repeats it,
   **Then** the earlier marking is kept.

---

### User Story 5 - Score history per bureau and what changed (Priority: P2)

The owner sees a chart of scores over time for each member, a separate line per bureau (scores from
different bureaus are not compared), and for any two consecutive reports from the same bureau, a list of
differences: accounts opened or closed, balances and limits changed, utilisation, new late payments, new
enquiries.

**Why this priority**: R-039 asks for score history; differences between reports explain movements using
facts.

**Independent Test**: With three CIBIL reports and one Experian report, confirm two lines, and that the
differences between the second and third CIBIL reports list the planted changes.

**Acceptance Scenarios**:

1. **Given** several reports, **When** history is shown, **Then** each bureau has its own line with points
   at report dates.
2. **Given** two consecutive reports from one bureau, **When** compared, **Then** the differences are listed
   factually, without claiming which difference caused the score change.
3. **Given** the latest report is older than the owner's refresh interval, **When** shown, **Then** the
   history notes how old it is.

---

### User Story 6 - Track disputes and refresh reminders (Priority: P3)

When the owner raises a dispute with a bureau, they record it (item, bureau, date, reference, status) and
attach correspondence. The platform reminds them to fetch a fresh report at the interval they choose
(default every 3 months) and to check open disputes.

**Why this priority**: Supports follow-through; the owner does the filing.

**Independent Test**: Record a dispute and confirm it is linked to the flagged item, appears in open
disputes, and that a refresh reminder is created 3 months after the last report.

**Acceptance Scenarios**:

1. **Given** a flagged item, **When** the owner records a dispute, **Then** it is linked, with status open,
   resolved or rejected, and documents in the vault.
2. **Given** a later report where the disputed item is corrected, **When** cross-checked, **Then** the dispute
   is suggested as resolved for the owner to confirm.
3. **Given** the refresh interval, **When** it elapses since the last report, **Then** an F10 reminder is sent.

---

### Edge Cases

- **Report for a household member**: each report belongs to one member; members' reports and flags are kept
  apart.
- **Same account reported by two bureaus**: matched to the same platform record; differences between bureaus
  are shown.
- **Account numbers fully masked by the bureau**: matching uses lender, type, open date and amounts, and may
  result in "possible match" for the owner to confirm.
- **Lender names differ** from platform institution names (mergers, brand names): a shared alias list is
  used; unresolved names go to "possible match".
- **Report with no score** (insufficient history): stored and read; score shown as "no score — insufficient
  history", not zero.
- **Score scales differ by bureau**: each line uses its bureau's scale.
- **Report layout changes**: reading fails clearly into review; nothing partial is recorded; the owner's
  assistant can fix or add a reader through the connector, after which the report is read again.
- **Account in the owner's name that the owner tracks under a family member's responsibility (R-060)**: matched
  by legal holder; responsibility does not change the match.

## Requirements *(mandatory)*

### Functional Requirements

**Import**

- **FR-001**: System MUST accept bureau reports (PDF, including password-protected) for CIBIL, Experian,
  Equifax and CRIF High Mark by owner upload or from watched sender emails (bureaus, bank or card apps,
  through F03's mailbox collection), storing the original unaltered in the vault, assigned to a
  household member, and detecting duplicates.
- **FR-002**: System MUST read score (or "no score"), score scale, bureau, report date, personal details,
  accounts (lender, type, ownership type, masked number, open and close dates, sanctioned amount or limit,
  current balance, overdue, status, payment history by month) and enquiries (date, lender, purpose, amount).
- **FR-002a**: Reports MUST be read following F03's reader rules (F03 FR-009a–g): built-in readers for the
  four bureaus' current consumer report layouts; household readers built or fixed by the owner's assistant
  through the connector when a layout changes or a new format appears (deterministic, versioned, and saved
  only when sample reports pass the reading check in FR-003); optional AI reading with the owner's own key,
  enabled by the owner, whose results must pass the same check. Personal identifiers (PAN, date of birth,
  addresses, phone numbers, full account numbers) MUST be masked in anything sent to the assistant or an AI
  service, and every such submission MUST be audited.
- **FR-003**: A report MUST pass a reading check (account and enquiry counts, and summary totals where
  stated, equal what was read) before anything is recorded; failures MUST go to the review queue and record
  nothing.
- **FR-004**: System MUST NOT log in to bureau websites, store bureau credentials or scrape; an officially
  authorised integration MAY be added later, off by default and enabled only by explicit owner
  authorisation.

**Cross-check**

- **FR-005**: System MUST cross-check every report account with F02, F05 and F19 records using lender
  (with a shared alias list), type, last digits, open date and amounts, classifying each as matched,
  possible match or unknown, and listing platform credit accounts absent from the report (marking
  non-reporting kinds such as private loans as expected).
- **FR-006**: Unknown report accounts MUST be flagged prominently, with options to add as a new record
  (pre-filled, outstanding marked Derived from the report), link to an existing record, or mark "not mine —
  dispute".
- **FR-007**: For matched accounts, System MUST compare the report balance with the platform outstanding as
  of the report date and flag differences, noting possible reporting delay.
- **FR-008**: System MUST flag late payments (month and days past due, compared with the platform's bill or
  EMI status for that month), adverse statuses (settled, written off, suit filed, wilful default), overdue
  amounts, closed accounts reported open, and guarantor or joint-holder accounts.

**Enquiries**

- **FR-009**: System MUST list enquiries, let the owner mark each recognised or not, keep markings across
  reports, and flag unrecognised enquiries.

**History**

- **FR-010**: System MUST show score history per member and per bureau as separate series, never combining
  bureaus, and list factual differences between consecutive reports from the same bureau without
  attributing score changes to causes.
- **FR-011**: A report without a score MUST show "no score" rather than zero.

**Disputes and reminders**

- **FR-012**: System MUST let the owner record disputes (item, bureau, date, reference, status, documents),
  suggest resolution when a later report shows the item corrected, and require the owner to confirm.
- **FR-013**: System MUST create F10 reminders to fetch a new report at an owner-set interval (default 3
  months) and to review open disputes (default every 30 days, editable).

**General**

- **FR-014**: Personal details from reports MUST be stored protected and shown masked; full details require
  re-authentication; bureau reports MUST be sensitive vault documents.
- **FR-015**: Report imports, cross-check decisions, enquiry markings and disputes MUST write audit records.
- **FR-016**: Credit data MUST be visible only to the owning household (and each member's report to that
  member and the household owner) and isolated from every other household; it MUST NOT be sent to external
  services, except masked content the owner enables for reader building or AI reading (FR-002a). Access to
  a member's credit data MUST NOT be granted to anyone else (unlike F16 and F22 access grants); the
  household coverage or summary views of other features MUST NOT include it except to the owner.
- **FR-017**: The feature MUST NOT predict or simulate scores, name credit products or lenders to use, or
  take any action.
- **FR-017a**: System MUST offer rule-based suggestions derived only from report and platform facts, each
  showing the facts and the rule that produced it, for at least: high card or overall utilisation (with the
  payment amount before the statement date that brings it to an owner-set threshold, default 30%); unknown
  accounts and unrecognised enquiries to dispute; adverse statuses and late payments to review with the
  lender; balance differences to check; open disputes to follow up; and an overdue report refresh. Rules
  and thresholds MUST be editable settings; suggestions MUST be dismissable, with dismissals audited.
- **FR-018**: System MUST compare the PAN on a report with the PAN stored for the chosen member where both
  exist, flag a mismatch for the owner and let the owner reassign the report; a mismatch MUST NOT block
  recording, and a missing PAN on either side MUST show "could not verify", never a match.

### Key Entities *(include if feature involves data)*

- **Bureau report**: member, bureau, report date, score and scale (or no score), source document, reading
  check result.
- **Report personal details**: protected identity data from the report.
- **Report account**: lender, type, ownership, dates, amounts, status, payment history, match result and
  linked platform record.
- **Enquiry**: date, lender, purpose, amount, recognised flag.
- **Cross-check flag**: type (unknown account, late payment, adverse status, balance difference, reporting
  error, unrecognised enquiry), details, state.
- **Dispute**: linked item, bureau, reference, status, documents.
- **Lender alias**: mapping between bureau lender names and platform institutions: a shared reference list plus aliases the household confirms, which never change the shared list.
- **Suggestion**: rule, facts used, text, state (shown, dismissed, done), linked flag or account.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For anonymised reference reports from each of the four bureaus, 100% of scores, accounts and
  enquiries are read exactly.
- **SC-002**: In seeded tests, 100% of report accounts absent from the platform are flagged as unknown, and
  0 are silently matched to the wrong record.
- **SC-003**: 100% of planted late payments, adverse statuses and unrecognised enquiries are flagged.
- **SC-004**: The owner can see, within 15 seconds of opening a report, whether it lists any account they do
  not know about.
- **SC-005**: 0 bureau credentials are stored and 0 automated requests are made to bureau websites (verified
  by inspection of outbound traffic in testing).
- **SC-006**: Personal details from reports never appear unmasked without re-authentication (verified across
  all views, exports and logs).
- **SC-007**: Cross-household access attempts to credit data are refused in 100% of automated isolation
  tests.
- **SC-008**: Every suggestion's amounts equal hand computation from its stated facts in 100% of test
  cases, and 0 suggestions contain a score prediction or a named product or lender.

## Assumptions

- **Report sources**: the owner downloads reports from each bureau's official channel (including free
  annual reports) and uploads them, or they arrive by email from watched senders.
- **Formats**: report readers start with the current consumer report layouts of the four bureaus, accepted
  against anonymised reference reports; layout changes go to review and are fixed through assistant-built
  readers (FR-002a).
- **Refresh interval**: every 3 months by default.
- **Union Bank question**: resolved through the cross-check once a report is uploaded; the spec does not
  assume its answer.
- **Members**: a member's report is visible only to that member and the household owner (clarified
  2026-11-30); no access grants exist for credit data.
