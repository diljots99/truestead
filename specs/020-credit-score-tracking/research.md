# Research: Credit Score Tracking (F20)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each decision follows the format Decision / Rationale / Alternatives considered. The decisions of F01
(R1–R17), F02 (R1–R21) and F09 (R1–R21) still apply: versions, tooling, tenancy and RLS, audit,
idempotency, re-authentication, documents, fact status, dates and the frontend stack are not repeated
here.

**Feature numbering.** The spec uses catalogue numbers (F02, F03, F05, F09, F10, F19). The spec
directories use build-order numbers. This plan names both once: F09 Document vault = `specs/003`,
F03 Statement ingestion = `specs/004`, F19 Credit cards = `specs/006`, F05 Loan management =
`specs/007`, F10 Bills & reminders = `specs/008`. Elsewhere the plan uses the catalogue numbers, as
the spec does. Resolved (OQ-1): the catalogue numbering is the intended reference.

**Status of dependencies at planning time.** F01, F02 and F09 are planned. F03, F05, F10 and F19 have
specs only. Where this plan needs something from them, it states the **port** it needs (a small
interface in `credit.application`), so F20 can be built and tested against fakes and the other
features register adapters when they land. Each such assumption is listed in plan.md under
"Cross-feature assumptions".

---

## R1. Module placement

- **Decision**: A new `pfm.credit` module with domain, application, infrastructure and api layers owns
  bureau reports, report personal details, report accounts, enquiries, flags, disputes, suggestions,
  lender aliases and credit settings. It imports only `pfm.common`, `pfm.audit.application`,
  `pfm.identity.application` and `pfm.documents.application`; everything else (accounts, cards,
  loans, reminders, ingestion) is reached through ports that those modules fulfil.
- **Rationale**: Principle VII lists bounded contexts and the constitution's Scope of Records has
  "Credit standing" as its own record type. Credit data has a stricter access rule than any other
  module (R4), which is easiest to enforce when one module owns every table that holds it.
- **Alternatives considered**: putting it inside `loans` or `cards` (it spans both, plus deposit
  accounts, and would give those modules the credit-privacy rule); a generic `reporting` module
  (wrong boundary: credit reports are source records, not derived reports).

## R2. Report storage and import

- **Decision**: Reports are stored by `documents.application.store` as vault documents of the shared
  document type `credit_report` (sensitive by default, so the F09 re-authentication and audit rules
  apply to opening and downloading them). Upload and email collection go through F09's single-file
  path and F03's mailbox collection; F20 does not run its own upload endpoint for bytes. A thin
  `POST /credit/reports` accepts the already-stored document id, the member and (optionally) the
  bureau, and starts reading. Password-protected PDFs use F09's unlock grant and saved-password
  mechanism unchanged (scoped to issuer, so a saved bureau password is offered for the next report).
  The `documents` link target `credit_report` is registered by `credit` in its `apps.py`; its
  visibility function is the credit rule in R4.
- **Rationale**: F09 already owns hashing, malware scanning, encryption, duplicates and passwords
  (Principle III). Re-implementing any of it would duplicate a rule (DRY). Registering a link target is
  exactly the extension point F09's plan provides.
- **Alternatives considered**: a credit-specific upload endpoint (duplicates F09 and its scan and
  password rules); storing report bytes in the credit tables (breaks "one home" and the vault
  immutability trigger).

## R3. Reading: reuse F03's reader runtime

- **Decision**: Reports are read by **deterministic declarative readers**, selected by recognising the
  report's bureau and layout, using F03's reader runtime (F03 FR-009a–g): built-in readers for the four
  bureaus' current consumer layouts, household readers created or fixed through the assistant connector
  and saved only when all attached sample reports pass the reading check, and optional AI reading with
  the owner's own key whose output must pass the same check. F20 supplies what is specific to credit:
  the **report schema** a reader must produce (score block, personal-details block, account rows with
  payment-history strips, enquiry rows, summary counts), the **reading check** (R5), and the
  **masking function** (R12). F20 calls F03 through a port `ReportReading` with two operations:
  `read(document_id, member_id) -> ReadResult` and `reader_status(bureau)`; F03 adapts its runtime to
  the report schema as a second "document kind" beside statements.
- **Rationale**: The spec's clarification asks for "as in F03". One reader engine, one connector and one
  AI-reading consent flow keep the rules in one place (DRY) and keep the owner's mental model simple.
- **Alternatives considered**: a separate reader engine in `credit` (a second declarative language,
  second connector and second review queue to maintain); readers as Python code (reader definitions
  must be data, never executable code, per F03 FR-009a).
- **Resolved (OQ-2, Owner decision 2 Dec 2026: accept plan default)**: F03's runtime is assumed able to host a second document kind with non-tabular structure (a score
  block plus accounts with a per-month strip). If
  it cannot, the fallback is a small `credit.domain.layouts` engine that reuses F03's connector and
  versioning. This does not change F20's public behaviour or data model.

## R4. Visibility: member and household owner only

- **Decision**: One function, `credit.application.access.can_view_member(actor, member_person_id)`,
  allows exactly two actors: the **household owner** and the **member whose reports they are**
  (the user linked to that `Person`). It is used by every endpoint, by the vault link-target
  visibility function for `credit_report`, and by every public function F20 exposes to other modules.
  There are **no grants**: no table, endpoint or setting can extend it, and the F16/F22 access-grant
  mechanism does not apply (a contract test asserts no grant endpoint exists for credit data). A
  `Person` without a platform login (for example a child or a parent) has their reports visible to the
  owner only. Other modules receive credit data only through `credit.application.summaries`, whose
  functions return an empty result unless the actor is the owner (FR-016). Notification and reminder
  content never carries credit data (R11).
- **Rationale**: Clarification 2026-11-30 and FR-016. A single function, tested exhaustively and used
  everywhere, is the only reliable way to keep this rule in a modular monolith. It is deliberately
  separate from F01's per-account visibility (which grants by holder), because holding an account does
  not entitle someone to see a person's credit report.
- **Alternatives considered**: reusing F01 `AccountVisibility` (wrong semantics: shared accounts would
  leak a member's report); database-level policies per member (RLS stays tenant-level, as in F01 R7;
  member-level rules live in the application, tested per endpoint).

## R5. Reading check

- **Decision**: A pure domain function `reading_check(read_result) -> CheckResult` that compares, before
  anything is recorded:
  1. the account count read (and, where the report states them, active, closed, overdue and written-off
     counts) with the report's own summary block;
  2. the enquiry count read (and the 30/90/365-day counts where stated) with the summary;
  3. summary totals where stated: total sanctioned amount, total current balance, total overdue,
     compared as exact decimals;
  4. structural checks: each account has a lender and type; every payment-history strip has the number
     of months the account's dates imply or the report states; score is within the report's own scale
     or explicitly "no score".
  Any failure puts the report into the review queue with each failed comparison (expected, found,
  where) and **records nothing**: the report row exists with state `needs_review`, but no accounts,
  enquiries, details or flags are written (the all-or-nothing rule is one database transaction, as in
  F09 R5).
- **Rationale**: FR-003 and Principle III's verification gate, applied to a credit report. Counts and
  totals from the report's own summary are the only independent figures a report offers.
- **Alternatives considered**: warn but record anyway (violates "record nothing"); check the score
  only (misses dropped accounts, which is the failure the owner cares about most).

## R6. Cross-check matching

- **Decision**: A pure domain function `match_account(report_account, candidates, aliases) ->
  MatchResult` run once per report account against the **candidate pool** that the accounts, cards and
  loans modules expose through the port `PlatformCreditAccounts.list_candidates(member_id)` (loans,
  cards, credit lines and other credit accounts the member is a legal holder or guarantor of, including
  closed ones, with lender institution, type, last digits, open date, sanctioned amount or limit, and
  status). The result is one of `matched`, `possible_match` or `unknown`, plus the evidence that
  produced it:
  - **Lender**: the report lender name is normalised (case, punctuation, "Ltd", "Bank", "Finance"
    stripped to a canonical token set) and resolved to an institution code through the **alias list**
    (R7); a candidate whose institution differs is excluded.
  - **Type**: bureau account types map to platform kinds through a versioned table
    (`credit_type_map_v1.json`: for example "Housing Loan" → home loan, "Credit Card" → credit card);
    an unmapped type can only produce `possible_match`.
  - **Evidence points**: last digits equal (strong), open date equal (strong) or within 31 days (weak),
    sanctioned amount or limit equal (strong) or within 1% (weak), status class compatible (open vs
    closed).
  - **Rule**: `matched` needs lender and type to agree, **exactly one** candidate to pass, and at least
    two strong points (or last digits plus one weak point). `possible_match` is lender and type
    agreeing with at least one evidence point, or any case with two or more passing candidates (the
    candidates are listed, never one picked). Everything else is `unknown`. When the bureau masks
    the number completely, the last-digits point is unavailable and `matched` then needs open date and
    amount both strong.
  - **Never silent**: SC-002 forbids a wrong silent match, so ties and weak-only evidence always
    become `possible_match`. A `matched` result is auditable: the evidence is stored with it.
  - **Owner decisions persist** (R8).
  Platform accounts not on the report are listed per member as `not_on_report`, split into
  `expected_absent` (kinds that never report: private loans, loans from or to individuals, deposit
  accounts, anything the household marks non-reporting) and `missing_from_report` (reporting kinds
  absent, for example a bank loan or card).
- **Rationale**: FR-005 to FR-006, SC-002. A deterministic scored rule with the evidence kept is
  explainable (Principle VI) and testable with Hypothesis (a report account built from a candidate
  always matches it; an account with no candidate is never matched).
- **Alternatives considered**: fuzzy string similarity on lender names (unexplainable, tunable only by
  guesswork); one-pass matching on last digits only (bureaus often mask numbers fully, per the spec's
  edge case).

## R7. Lender aliases

- **Decision**: Two layers resolve a bureau lender name to an institution code. **Shared reference
  data** `lender_aliases_v1.json` (versioned separately, read-only to the application role, as F02 R14
  does for institutions) holds known mappings, including mergers and brand names (for example former
  and current names of merged banks). **Household aliases** (`LenderAlias`, tenant-owned) hold mappings
  the owner confirmed from a `possible_match`; they take precedence over the shared list and never
  change the shared list. Unresolved names are shown as the bureau wrote them and can only lead to
  `possible_match`. A confirmation writes an audit record.
- **Rationale**: The spec's entity "Lender alias: shared mapping" and edge case "Lender names differ".
  Keeping household learning separate from shared data respects Principle XI (shared reference data is
  read-only, tenant data is per tenant).
- **Alternatives considered**: letting household edits update the shared list (cross-tenant effect);
  alias learning inferred silently from a match (the owner must confirm).
- **Resolved (OQ-5, Owner decision 2 Dec 2026: accept plan default)**: the alias list is shared reference data plus
  per-household additions; the spec wording was aligned.

## R8. Persistent identity of a report account, and owner decisions

- **Decision**: Each report account gets a **tradeline key**: a keyed hash (HMAC with the per-tenant
  blind-index key, as F02 R6) over bureau, normalised lender, account type, open date and the masked
  number as printed. A later report of the same bureau gives the same key for the same account while
  the printed fields are stable. The owner's decisions are stored against `(member, tradeline_key)` in
  `AccountLink`: `linked` to a platform record, `confirmed_not_mine` (dispute), or
  `expected_absent`. A new report applies existing decisions automatically and records that it did
  (`decision_source = carried`). If the tradeline key changes because the bureau changed a printed
  field, the account arrives as `possible_match` with the previous link offered as a candidate, never
  carried silently.
- **Rationale**: Without a stable key the owner would re-confirm every account on every report.
  A keyed hash keeps masked numbers out of an index (Principle X).
- **Alternatives considered**: matching on the platform record id only (gives no memory for `not mine`
  or `expected absent`); storing the full number to compare (never available: bureaus mask it).

## R9. Flags: stored, idempotent, owner state preserved

- **Decision**: Flags are rows in `CrossCheckFlag`, one per `(report_id, kind, subject_key)`, created
  by a deterministic pure function `derive_flags(report, accounts, platform_facts, settings)`. The
  function is **re-run** after reading, after the owner links or adds an account, when a platform record
  the report touches changes (through events published by the owning modules, handled in a Celery task),
  and on demand through `POST /credit/reports/{id}/recheck`. Re-running upserts: a flag keeps the
  owner's state (`open`, `acknowledged`, `disputed`, `resolved`, `dismissed`) when its condition still
  holds, and becomes `cleared` (not deleted) when the condition no longer holds, with the reason.
  Flag kinds: `unknown_account`, `possible_match_unconfirmed`, `late_payment`, `adverse_status`,
  `overdue_amount`, `balance_difference`, `closed_reported_open`, `guarantor_or_joint`,
  `unrecognised_enquiry`, `missing_from_report`, `identity_mismatch` (R15).
  Rules, each a small function so each can be tested alone:
  - **Late payment**: a payment-history month with days past due greater than zero. Compared with the
    platform's status for that month through port `PlatformCreditAccounts.payment_status(record_id,
    month)` (F19 bill status, F05 EMI status): `platform_agrees`, `platform_disagrees` or
    `platform_unknown`.
  - **Adverse status**: report status in the set {settled, written off, suit filed, wilful default,
    restructured, doubtful, loss} read from the report's own status field through a versioned map
    (`adverse_status_map_v1.json`) so a new bureau wording is a data change.
  - **Balance difference**: for `matched` accounts, report balance minus the platform outstanding **as
    of the report date**, using `outstanding_as_of(record_id, date)`. Difference shown with the
    sign and the note about delay; threshold is a setting (default ₹1, so any difference flags, per the
    spec's ₹12,000 example) with an owner-adjustable tolerance. If the platform's outstanding on that
    date is unknown, the flag is not raised and the comparison shows "platform balance unknown"
    (Principle I: unknown is not zero).
  - **Closed reported open**: platform record is closed (with close date earlier than the report date
    by more than a delay setting, default 45 days) and the report lists it open.
  - **Guarantor or joint**: ownership type other than individual; carries the obligation as "guarantee,
    not the member's debt unless called" and is never summed into a member's debt.
- **Rationale**: FR-005 to FR-009; flags need a stable identity so the dispute link and the owner's
  acknowledgement survive a recheck. Cleared-not-deleted keeps the history (Principle I).
- **Alternatives considered**: computing flags only on read (owner state and dispute links would need a
  separate keyed table anyway; and "show me what changed since last time" is impossible); regenerating
  flags by delete-and-insert (loses owner state).

## R10. Report differences and score history

- **Decision**: **Score history** is read from `BureauReport` (state `recorded`) and returned per member
  per bureau as separate series; the API never returns a combined series or a cross-bureau average, and
  the score scale (min, max) is part of each series. A report with no score is a point with
  `score = null` and the reason shown, never zero. **Differences** between two reports are computed on
  read by a pure function `diff_reports(older, newer)` over their accounts (matched by tradeline key):
  accounts opened, closed, balance changed, limit changed, utilisation changed, new late months, new
  adverse statuses, new enquiries, enquiries dropped. It is deterministic, stores nothing, and its
  output has no field that attributes a score movement to a cause (a schema-level test asserts none).
  "Consecutive" means the previous recorded report of the same bureau and member by report date; a
  report uploaded out of order slots into its date position.
- **Rationale**: FR-010, FR-011. Compute-on-read follows Principle I (no second copy of facts).
- **Alternatives considered**: storing diff snapshots (a second copy that goes stale when a report is
  corrected); combining bureaus on one scale (the spec forbids it).

## R11. Reminders through F10

- **Decision**: F20 asks the reminder service through port `Reminders.schedule(kind, member_id,
  due_date, link, text_key)` and `Reminders.cancel(...)`. Two kinds: `credit_report_refresh`
  (due = last recorded report date + interval, default 3 months, per member, setting editable) and
  `credit_dispute_review` (due = last review date or dispute date + review interval; default 30 days,
  OQ-7 resolved). The reminder body contains **no** score, account, lender or amount: only "A new credit
  report is due for {member display name}" and a link to the app, in line with Principle X's minimal
  third-party-channel content. Reminders are visible only to the member and the owner (R4), so a
  member's reminder is addressed to the member and the owner only. When a report is recorded, the
  refresh reminder is rescheduled from that date. Until F10 exists, a null adapter makes the due dates
  visible on the credit overview ("next report due 12 Mar 2027") so nothing is silently missing.
- **Rationale**: FR-013 and the F10 dependency; F10 owns channels, quiet hours and retries.
- **Alternatives considered**: F20 sending notifications itself (duplicates F10's channel rules).

## R12. Masking for the assistant and AI reading

- **Decision**: A pure function `mask_for_external(text, layout_hints)` returns the text with personal
  identifiers replaced by consistent placeholders (`‹PAN-1›`, `‹PHONE-1›`, `‹ACCT-3›`):
  - the report's **personal-details section** (located by the reader's own layout markers) is removed
    wholesale;
  - elsewhere: PAN pattern, 10-digit mobile numbers, email addresses, dates adjacent to "date of birth",
    Aadhaar-like 12-digit groups, and account numbers (any digit run of 8 or more, keeping the last
    four digits in the placeholder's label so lender evidence survives);
  - everything that is not masked (lender names, amounts, dates, statuses) is **not** an identifier
    under the spec and is sent as-is, because a reader or AI result is useless without it.
  The owner sees a **preview of exactly what will be sent** and confirms; every submission (assistant
  connector sample, AI reading call) writes an audit record with the sample's hash, the destination and
  the masking function version. Masking runs server-side only. A property test asserts that no string
  matching an identifier pattern from the report's stored personal details survives in the output, for
  generated reports.
- **Rationale**: FR-002a and FR-016. Regex masking alone cannot guarantee free-text address removal,
  which is why the personal section is dropped wholesale and the owner previews the rest.
- **Alternatives considered**: sending unmasked text under the owner's consent (the spec requires
  masking); masking by AI (sends the data it is meant to protect).
- **Resolved (OQ-6, Owner decision 2 Dec 2026: accept plan default)**: addresses that appear **inside** account rows (some layouts show a lender branch
  address) are masked when the row text contains an address-like pattern.

## R13. Personal details

- **Decision**: A `ReportPersonalDetail` row per detail (kind: `name`, `pan`, `dob`, `address`, `phone`,
  `email`, `other_id`) holds the value as **field-level ciphertext** (the F02 per-tenant key scheme,
  with a key per kind), plus a `masked` text computed at write time (for example `ABCDE****F`,
  `XXXXXX1234`, `12 Mar 19**`, first and last words of an address). Lists and API responses return only
  `masked`. `POST /credit/reports/{id}/personal-details/reveal` needs recent re-authentication, returns
  the plaintext once, sets `Cache-Control: no-store` and writes an audit record (without values). No
  full value is ever written to logs, audit records, exports or notifications (SC-006). A data export
  includes personal details **only after** the same re-authentication. Name is stored encrypted as well,
  because the spec lists identifiers and a name next to a PAN is an identifier in practice.
- **Rationale**: FR-014, SC-006, Principle X (field-level encryption for identifiers, PAN and phone
  numbers named).
- **Alternatives considered**: storing only masked values (the owner could never confirm what the report
  holds against their own record); one encrypted JSON blob per report (cannot reveal one field at a
  time, and lists would decrypt everything).

## R14. Duplicates

- **Decision**: Two levels. **Byte duplicates** are F09's: the same fingerprint is the same document.
  **Semantic duplicates** are F20's: a different file (re-downloaded, re-saved) that is the same report.
  A report's `report_ref_hash` is a keyed hash of (bureau, the bureau's report or control number,
  report date); a partial unique index on `(tenant_id, member_id, bureau, report_ref_hash)` among
  non-superseded reports makes the second one a `duplicate` that points to the first and is not
  recorded again. When a report has no control number, the key falls back to (bureau, report date,
  score, account count, enquiry count). Duplicates are shown, never silently dropped.
- **Rationale**: FR-001 ("detecting duplicates"), US1 scenario 5. Bureau PDFs re-downloaded the same
  day differ in bytes (timestamps) but not in report number.
- **Alternatives considered**: byte fingerprint only (misses re-downloads, which are the common case).

## R15. Report-to-member identity check

- **Decision**: After reading, the PAN on the report (if present) is compared to the PAN of the chosen
  member's `Person` record (identity module, when one is stored). A mismatch raises an
  `identity_mismatch` flag at the **report** level ("this report's PAN does not match {member}") and
  the report is still recorded, flagged, so the owner can reassign it to the right member
  (`POST /credit/reports/{id}/reassign`, audited, which re-runs cross-check). A report with no PAN, or a
  member with no stored PAN, shows "could not verify the report is for this person" and nothing is
  assumed. This is not in the spec; it is proposed as a protection against attaching a report to the
  wrong member, which would break R4. Resolved (OQ-8, Owner decision 2 Dec 2026: accept plan default).
- **Rationale**: Edge case "Report for a household member: members' reports kept apart". Misfiled
  reports would expose one person's data to another.
- **Alternatives considered**: blocking on mismatch (the owner may legitimately upload a parent's report
  under the owner's own login to help them, so a warning that can be resolved is safer).

## R16. Suggestions (rule-based)

- **Decision**: A rule engine in `credit.domain.suggestions`: each rule is a pure function
  `rule(facts, settings) -> Suggestion | None` that returns the suggestion's **facts** (name, value,
  source: report id and row or platform record), the **rule id and version**, fixed template text with
  placeholders, and linked flag or account. Rules shipped (FR-017a):
  1. `high_utilisation`: per card and overall, revolving utilisation = balance / limit from the report
     (report figures as of the report date), compared with the owner's threshold (default 30%).
     **Payment to reach threshold** = `max(0, balance − limit × threshold)` rounded **up** to the paisa
     (so the threshold is actually met). "Before the statement date" uses the card's statement date from
     the card module through `PlatformCreditAccounts.next_statement_date(record_id, on)`; if unknown the
     text says "statement date not known" (never guessed).
  2. `dispute_unknown_account`, 3. `dispute_unrecognised_enquiry`, 4. `review_adverse_or_late` (review
     with the lender), 5. `check_balance_difference`, 6. `follow_up_open_dispute` (open longer than the
     review interval), 7. `report_refresh_overdue`.
  - Every rule has its **threshold or switch as a tenant setting** (`CreditRuleSetting`); disabled rules
    produce nothing.
  - **Text is fixed templates**, rendered by one function; amounts come from the same domain functions as
    the facts, so hand computation from the shown facts reproduces them (SC-008).
  - **Banned content** is enforced by test, not by hope: a test renders every template with extreme
    values and asserts none contains a score prediction pattern (words such as "will rise", "boost",
    "improve your score by", or any numeric score delta), and none contains a lender or credit-product
    name that is not copied from the report row (named lenders in a suggestion come only from the
    owner's own report and platform facts, never from a list of recommended products). A schema test
    asserts the suggestion has no field for a predicted score or product.
  - **State**: `shown`, `dismissed`, `done`; dismissal writes an audit record, and a dismissed
    suggestion stays dismissed while its facts are unchanged (facts hash); changed facts re-open it.
  - The platform **never acts**: there is no endpoint that pays, disputes with a bureau or changes a
    platform record because of a suggestion (Principle VI; the "add as record" and "mark not mine"
    actions are owner actions on flags, not suggestion side effects).
- **Rationale**: Clarification 2026-11-30, FR-017, FR-017a, SC-008.
- **Alternatives considered**: free-text AI suggestions (cannot be reproduced from facts, could predict
  or name products); a "score simulator" (explicitly out of scope).

## R17. Disputes

- **Decision**: `Dispute` is tenant-owned, linked to exactly one **subject**: a flag, an enquiry, or a
  report account (a check constraint allows exactly one), with bureau, raised date, reference (optional
  text; free text, so treated as not sensitive but masked in audit), status `open | resolved | rejected`,
  `resolved_on`, notes. Documents (correspondence) are F09 documents linked to the dispute through the
  link-target registry (`credit_dispute`), with the same credit visibility rule. Marking a flag
  "not mine — dispute" creates the dispute in the same transaction. **Resolution suggestion**: when a
  newer report from the same bureau no longer shows the subject (per kind: account absent or now
  matched; late month now clear; adverse status changed; balance within tolerance; enquiry absent), the
  dispute gets `resolution_suggested_by_report_id`; the owner confirms or ignores, and a confirmation
  sets `resolved` (FR-012). The platform never files anything (out of scope).
- **Rationale**: FR-012, US6.
- **Alternatives considered**: auto-resolving (the spec requires owner confirmation); a free-form
  dispute not tied to an item (cannot be suggested for resolution).

## R18. Adding an unknown account as a platform record

- **Decision**: "Add as record" does **not** let `credit` write into the accounts, loans or cards tables
  (Principle VII). It returns an **`AccountPrefill`** DTO (kind, lender institution code if resolved,
  last digits, open date, sanctioned amount or limit, outstanding with `status = Derived` and the
  provenance reference to the report document and row) through
  `GET /credit/report-accounts/{id}/prefill`. The frontend opens the owning feature's create form (F02
  deposit/other, F05 loan, F19 card) with that prefill; the owning feature records the opening state
  with the status and provenance given, and on success calls `credit.application.accounts.link(
  report_account_id, record_ref)`, which creates the `AccountLink` and recomputes flags. Choosing "link
  to existing" and "not mine — dispute" are direct `credit` operations on `AccountLink`.
  The module chosen for the form follows a fixed map from bureau account type to owning feature.
- **Rationale**: FR-006. Keeps one home for each record (Principle I) and the dependency pointing one
  way (credit → ports), at the cost that F02, F05 and F19 must accept a prefill (cross-feature
  assumption A4).
- **Alternatives considered**: credit creating the record through each module's application service
  directly (couples credit to every owning module's create rules); copying report accounts into the
  platform tables automatically (violates "owner decides").

## R19. Bureau access is never automated

- **Decision**: No code path in `credit` makes an outbound request to a bureau, and no table or field
  holds a bureau credential. The "officially authorised integration" in FR-004 is a **port** (`Bureau
  Feed`) with **no adapter shipped** and a setting `integration_enabled` that is `false` and cannot be
  set to `true` while no adapter is registered. SC-005 is verified by an automated check: tests run the
  whole acceptance flow with network egress blocked except the test storage, and a static check
  rejects any import of an HTTP client in `pfm.credit` outside the AI-reading adapter (R3) and the
  assistant connector, which are owner-enabled and audited. A schema test asserts no request or
  response model has a field named like a password, PIN, OTP, login or username.
- **Rationale**: FR-004, B-003, SC-005, YAGNI.
- **Alternatives considered**: building the integration now (no authorised API exists to design
  against).

## R20. Member scope and time

- **Decision**: Report dates are calendar dates in IST (F01 R15). "Refresh older than interval" is
  computed against today's IST date. Score history is per `(member, bureau)`. A household can have any
  number of members with reports; the overview lists only the members the actor may see (R4). An
  inactive `Person` keeps their reports (owner only).
- **Rationale**: Consistency with F01; spec edge cases.

## R21. Frontend

- **Decision**: Routes `/credit` (overview: for each visible member, latest score per bureau with its
  date and age, open flags by kind, next refresh due), `/credit/reports` (list, upload entry through the
  vault dropzone and the review queue), `/credit/reports/[id]` (score, accounts with match state,
  enquiries, flags, personal details masked), `/credit/history` (series per bureau, differences),
  `/credit/enquiries`, `/credit/disputes`, `/credit/suggestions`, `/settings/credit` (interval,
  thresholds, rules, tolerances, alias list). Built from the design-system inventory (Table, Card,
  Badge, FactStatusBadge, MaskedNumber, Money, Freshness line, Alert, Empty State, Dialog, Tabs,
  Combobox, Stepper form). **One new component**: `ScoreHistoryChart` (reason in plan.md): a line
  chart with one series per bureau, each on its own scale. Status is conveyed by icon and word, never by
  colour alone; the **score is never coloured good or bad by a hard-coded band** (bands differ by
  bureau and the spec forbids predictions; the chart shows the bureau's own scale only).
- **Rationale**: Principle XII; DESIGN_RULES.md.
- **Alternatives considered**: a combined "credit score" tile averaging bureaus (forbidden by FR-010).

## R22. Performance and scale

- **Decision**: Reading a report is a Celery task (typically under 10 s for a 20-page report); the
  cross-check is a pure function over at most a few hundred accounts and candidates and runs in
  milliseconds, with one candidate-pool fetch per report. The overview query is one grouped query per
  member. Target for SC-004: opening a report shows the unknown-account count at the top, computed from
  stored flags (one indexed query), well under 15 seconds even on first open after reading.
- **Rationale**: SC-004; flags are stored, so opening needs no recomputation.
- **Alternatives considered**: recomputing on open (slower and cannot keep owner state).

## R23. Test strategy

- **Decision**: As F01 R17, plus:
  - **Golden-file** tests of the four bureaus' built-in readers on **synthetic** anonymised reports
    (`tests/fixtures/anonymised/f20/`), generated from a template so no real report exists in the
    repository; each has a known score, accounts and enquiries (SC-001).
  - **Hypothesis**: matching (round trip; no wrong silent match; permutation-invariance of candidates),
    reading check (a dropped account is always caught), tradeline key stability, flag idempotency
    (derive twice = same flags), diff (diff(a, a) is empty; diff is antisymmetric in opened/closed),
    suggestion arithmetic (payment brings utilisation to or below the threshold and one paisa less
    does not), masking (no identifier survives).
  - **Seeded scenarios** for SC-002/SC-003: a generated report with planted unknown accounts, late
    months, adverse statuses and unrecognised enquiries, asserted to be flagged 100%.
  - **Isolation**: cross-household and cross-member (non-owner member sees only their own) for every
    endpoint, vault link target, reminder and summary function (SC-007).
  - **Privacy inspection** (SC-006): the same test that scans API responses, exports, logs and audit
    records for unmasked identifiers, run over the whole acceptance flow.
  - **Egress** (SC-005): R19.
  - Contract tests against `contracts/openapi.yaml`; 100% line and branch coverage.
- **Rationale**: Principle IX.

## R24. Same account across bureaus

- **Decision**: When two bureaus' reports (latest per bureau) have accounts linked to the **same platform
  record** through `AccountLink`, `GET /credit/report-accounts/{id}/bureau-comparison` returns the entries
  side by side and the names of fields that differ (balance, limit, status class, latest payment class).
  It is computed on read from stored report rows; nothing is stored. Bureau scores are still never compared
  (R10). Accounts not yet linked have no comparison.
- **Rationale**: Spec edge case "differences between bureaus are shown"; compute-on-read keeps one home for
  each fact (Principle I).
- **Alternatives considered**: matching report accounts across bureaus by lender and dates directly (a
  second matching rule to maintain; the platform record is the reliable join).

## R25. Real-layout fixtures

- **Decision**: Built-in readers are authored against the owner's anonymised real-layout reports (one per
  bureau, redacted by the owner, task T110) as well as the synthetic generator. A bureau without a real
  sample ships its reader marked "synthetic only" and the report screen says so. The generator alone never
  proves SC-001.
- **Rationale**: Principle V ("done means working on the owner's real, anonymised data formats").
- **Alternatives considered**: synthetic fixtures only (the layout may differ from real reports).
