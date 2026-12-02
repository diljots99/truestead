# Research: Financial Reports (F11 / catalogue F17)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Format: Decision / Rationale / Alternatives considered. F01's decisions (`specs/001-ledger-core/research.md`
R1–R17) and F02's (`specs/002-account-management/research.md`) still apply: versions, tenancy and RLS,
audit, idempotency, re-authentication, documents, fact status, money, dates and the frontend stack are
not repeated. The owner's decisions on Q1–Q10 (2 Dec 2026: accept plan defaults) are in plan.md,
"Decisions on the former open questions"; each decision below names the question it implements.

## R1. Module placement and what the module may read

- **Decision**: A new `pfm.reporting` module (domain, application, infrastructure, api). It owns report
  definitions, generated reports, exports, guest grants and share links. It reads facts only through
  other modules' public application interfaces: `ledger.application` (balances, lines in range,
  category totals as of a date, periods), `accounts.application` (account type, holders, shares),
  and, as they are built, `loans`, `cards` and `investments` (schedules, valuations). Reporting never
  stores a financial fact of its own; a saved report is a frozen copy of a computed view (R7), not a
  second home for the figures.
- **Rationale**: Principle VII names `reporting` as a bounded context; Principle I says every report is
  a view, never a maintained copy.
- **Alternatives considered**: putting statements inside `ledger` (F01 already has two thin
  `/reports/...` endpoints; they stay as low-level reads and the new module builds on them); one module
  per statement (the four statements share periods, stamping, export and drill-down; KISS).

## R2. Classifying accounts into statement sections

- **Decision**: `reporting.domain` defines `ReportClass` (`cash`, `deposit`, `investment`, `gold`,
  `receivable`, `other_asset`, `loan`, `card`, `payable`, `other_liability`, `equity`, `income`,
  `expense`). Each owning module publishes a small `classify(ledger_account_ids) -> ReportClass`
  function through its application layer (F02 for bank, wallet, deposit and card accounts; later F05,
  F06 for loans and investments; F01 for system accounts such as Receivables from persons). Reporting
  keeps no mapping table. An account with no classification lands in "Other assets" or "Other
  liabilities" with a warning on the report, never silently dropped.
- **Rationale**: One home per fact (Principle I): the account's nature is owned by the module that
  knows it. Builders stay pure and testable with a fake classifier.
- **Alternatives considered**: a reporting-owned mapping table (a second place to maintain the same
  fact, drifts when F02 changes an account's type); inferring from ledger account type alone (cannot
  tell cash from deposits or investments, which the statements must separate).

## R3. Income and expense statement

- **Decision**: A pure builder takes, for the period, the income and expense lines grouped by ledger
  account and category tag **as of a stated cut-off** (F01 R6: current tag for unlocked periods, latest
  version recorded before the lock time for locked ones). Output is a tree following the F01 category
  hierarchy with parent subtotals; "Uncategorised" is its own line; interest and fees are separate
  lines identified by category flags on the F01 category tree (no new data). Realised investment gains
  are a distinct income line, supplied by the investments port (until F06 exists, that line is
  empty and a note says so). Transfers, card bill payments, loan principal and asset purchases never
  appear because they post to balance-sheet accounts (F01 posting templates), so the builder needs no
  exclusion list; a property test proves no balance-sheet account ever reaches the statement.
- **Rationale**: Exclusion by construction is stronger than exclusion by filter (Principle II, no
  double counting), and it keeps one rule in one place.
- **Alternatives considered**: filtering by transaction type (fragile; a new template would leak in).

## R4. Balance sheet and the net-worth movement

- **Decision**: Assets and liabilities at date D are ledger balances (entries dated ≤ D) at INR value,
  grouped by `ReportClass`, filtered by the chosen view (responsibility default, legal on request) and
  scope using F02's effective-dated share versions *as of D*. Investments and gold are shown at market
  value (valuation port) with cost alongside; the owner may choose cost basis. Unknown values are
  listed in a note and mark the report incomplete (never zero).
  The movement section is computed, not plugged:
  - opening net worth (balance sheet at the previous date);
  - **net savings** = the income and expense statement total for the interval;
  - **change in market value of investments** = Δ(market − book) from the valuation port;
  - **other movements** = Σ postings in the interval to equity accounts that are not income or expense
    (opening-balance entries, exchange revaluation, adjustments) and share-change effects, each listed;
  - closing net worth (balance sheet at D).
  The equation is then a **check** (`opening + parts = closing`); a non-zero residual is a visible
  failure on the report (FR-002, SC-001), exactly as the cash flow check is.
- **Rationale**: A residual line that absorbs differences would make the check meaningless. Each part
  has an independent derivation, so agreement proves the books are sound.
- **Alternatives considered**: "other movements = closing − opening − the rest" (a plug, rejected);
  showing only market value (the spec requires a cost basis option).

## R5. Cash flow statement

- **Decision**: Direct-by-leg classification. For every posted entry in the period that has at least
  one cash leg (`cash` class: bank, cash, wallet), each **non-cash** leg contributes `−(debit −
  credit)` to a section chosen by that leg's class: income/expense → *day-to-day*; investment, gold,
  other asset, receivable → *investing*; loan, card, payable → *borrowing*; equity (opening balances,
  adjustments) → a fourth line "Opening balances and adjustments", shown, never hidden. Legs between two
  cash accounts cancel (own transfers). Multi-leg entries (splits) need no allocation, because each leg
  carries its own amount. Because each entry balances, the per-entry sum of section contributions
  equals the entry's change in cash exactly. A card purchase has no cash leg, so it is not a cash
  entry; to meet the spec (purchase in day-to-day, bill payment as borrowing) entries on a card account
  are included in the statement: expense legs go to day-to-day and the card leg to borrowing ("financed
  by cards"), netting to zero cash; the later bill payment shows as borrowing outflow. The statement
  total is then compared with the independently computed change in cash-class balances; a difference is
  a visible failure.
- **Rationale**: One rule, no allocation heuristics, exact by construction of double entry. The
  independent balance comparison still catches missing entries or classification errors.
- **Alternatives considered**: the indirect method (starts from net savings and adjusts; needs working
  capital reasoning that personal users do not need, and hides the day-to-day numbers they want); showing
  only cash-leg entries (would double count nothing but would contradict the spec's card example).

## R6. Trial balance, schedules, comparisons

- **Decision**: Trial balance reuses F01's `/reports/trial-balance` query through the public ledger
  function and adds the stamp, optional zero rows and export. Schedules are builders over ports (accounts,
  loans, cards, investments, receivables/payables from F01 system accounts, category detail from the
  income statement tree); each declares the statement lines it must total to and the pack runs those
  cross-checks as part of generation. Comparison columns and the month-by-month layout come from one
  grouped query per statement (period × category), not one query per column; the total column is the
  sum of the monthly columns, computed from the same rows, so it cannot disagree with the period
  report (US5).
- **Rationale**: Performance (SC-005: pack under 30 s over 5 years) and consistency in one move.
- **Alternatives considered**: generating each column by calling the single-period builder (N queries,
  and totals could drift if data changed between calls).

## R7. Reproducibility, data state and saved reports

- **Decision**:
  1. Statements are pure functions of `(ReportParams, FactsSnapshot)`. The snapshot fixes the
     as-of rules: entry dates within the period, category tags as of the cut-off, share versions as of
     each date, prices published on or before each valuation date (F06 must record `published_at`
     separately from the price date; see Q6).
  2. **Data state** is `final` only if the household has period locking on and every month touched by
     the report is locked; otherwise `provisional`. A stamp carries `generated_at`, `data_state`, the
     valuation dates used and a `content_hash` (SHA-256 of the canonical JSON of the result).
  3. **Saving** stores the result JSON and hash. **Regenerating** recomputes and compares: for a
     locked period the hashes must match (a mismatch is an integrity alert, audited, because locked
     data should not move); for a provisional one, a `ReportDifference` lists changed lines and the
     entry ids behind them, found by diffing line-level drill descriptors against the earlier entry-id
     set recorded in the saved report.
  4. Saved results keep, per line, the entry ids (compressed) so the cause of a change can be named
     without keeping a copy of the ledger.
- **Rationale**: Ledger immutability plus period lock plus as-of tag/price rules give identical
  figures by construction; the hash makes that testable and tamper-evident. Storing entry ids, not
  amounts, keeps reporting from becoming a second copy of the facts beyond the frozen output.
- **Alternatives considered**: event-sourced time travel on the ledger (large new machinery); always
  persisting every generated report (clutter; the owner chooses what to save, as the spec says).
- **Depends on**: Q1 (locking is optional and off by default in F01, so "final" is only available when
  the owner turns it on).

## R8. Export: Excel and PDF

- **Decision**: Excel via `openpyxl`, passing `Decimal` values with a two-decimal number format (no
  float arithmetic in our code; the file format stores IEEE doubles, which hold INR amounts of up to
  ~10^13 at two decimals exactly enough for display, and the test compares re-read cells with the
  report). One sheet per statement and schedule; subtotals are written as values (exact), with a
  `Check` sheet listing each reconciliation result. PDF via WeasyPrint rendering server-side HTML with
  an embedded OFL font (Noto Sans) so ₹ and Devanagari render; repeated table headers and a per-page
  header and footer carry the stamp (report name, period, basis, view, scope, generated time, data
  state, page n of N). Indian digit grouping comes from one shared formatter used by screen, PDF and
  Excel text cells. Account numbers use F02's `last4` masking only; the export code has no access to
  full numbers.
  The pipeline: build all sheets and pages in memory → write one temp object → store in the vault via
  `documents.application` as a generated document → audit record → return. Any failure before the
  vault store deletes the temp object, so no partial file exists (FR-017). Large packs run as a Celery
  task with a progress/status endpoint; single statements are synchronous.
- **Rationale**: openpyxl and WeasyPrint are mature and need no external service (Principle X, no
  sending data out). WeasyPrint's CSS paged media does repeated headers and footers natively.
- **Alternatives considered**: ReportLab (more code for table pagination and headers); headless
  Chromium (heavy, a second runtime); XlsxWriter (write-only, also fine; openpyxl chosen so the test
  suite can read the file back with the same library); LibreOffice conversion (large dependency).
- **New dependencies**: `openpyxl`, `weasyprint` (needs Pango in the image), bundled Noto Sans font.

## R9. Re-authentication, audit and the vault

- **Decision**: `POST /report-exports` requires a recent re-authentication (F01 R10 mechanism) and an
  Idempotency-Key; the re-authentication window is 5 minutes (`REPORTS_REAUTH_WINDOW_SECONDS`, default 300, checked in the service and stored in `ReportExport.reauthenticated_at`); it writes an `export` audit record (who, report, params, hash, format) and stores the
  file as a vault document with kind `generated_report`. The vault copy is the artefact later shared
  (R10, R11): a share link and a guest download both serve the stored bytes, never a regeneration.
- **Rationale**: Reuses F01's documents and audit; "fixed copy as generated" (FR-016b) falls out for
  free.

## R10. Chartered-accountant guest access

- **Decision**: A guest is a user with role `guest` in the household (identity module, small extension:
  role, expiry, status), created by invitation to an email address, signing in with passkey or TOTP
  (same strong authentication as members; no password-only guests). A `GuestGrant` lists the packs
  and periods allowed. Authorisation is checked at object level on every request: a guest can call only
  the `/guest/...` endpoints, which return grant-listed stored packs (vault copies) and nothing
  else; all other routes reject the `guest` role in one permission class, with an isolation test
  matrix over every route. Expiry is checked on each request, not only at sign-in, and revocation
  ends live sessions. Every sign-in, view and download writes an access event visible to the owner. Grants carry `periods` and `pack_kinds` as well as the chosen exports; the grant service rejects an export outside them. `expired` is derived on read; there is no expiry job. Invitation emails carry no financial content (Principle X); acceptance uses the public invitation endpoints, and sign-in uses the F01 authentication endpoints.
- **Rationale**: Least privilege by serving only frozen exports avoids exposing ledger APIs to a
  semi-trusted person and keeps the grant's meaning exact.
- **Alternatives considered**: guest sees live reports (needs row-level scoping of every ledger query
  to periods; large attack surface); a shared member login (breaks auditing and least privilege).
- **Depends on**: Q3 (who may grant, whether F14's tax summary pack exists to be listed, invitation
  mechanics).

## R11. Share links

- **Decision**: A link is `/s/{token}` where the token is 256 random bits (URL-safe), stored only as a
  SHA-256 hash. It contains no personal data. The owner sets a password (≥ 12 chars, checked
  with Django validators), stored as an Argon2 hash. Access flow: `POST /public/share-links/{token}/unlock`
  with the password → a short-lived (5 min) single-use download ticket → `GET` serves the stored vault
  bytes. Limits: expiry (default 7 days, max 30, enforced on create and on each request), optional max
  downloads (atomic counter update `WHERE downloads < max`), revocation. Unlock attempts are rate limited
  per token and per IP, with exponential back-off and a lock after 10 failures; every attempt (success,
  failure, expired, revoked) is audited with a hashed IP, user agent and outcome. Responses for unknown,
  expired and revoked tokens are identical (404-style) to avoid probing. `Cache-Control: no-store`,
  `Content-Disposition: attachment`, `X-Robots-Tag: noindex`, no third-party scripts on the page.
- **Rationale**: Meets FR-016b; the hashed token and uniform errors mean a database leak or probing does
  not yield access.
- **Alternatives considered**: signed (stateless) links (cannot revoke or count downloads); sending
  the password by the platform (must stay with the owner: no money or secrets leave via third parties).

## R12. Consistency with the dashboard (F07)

- **Decision**: The figures F07 shows (net worth, assets, liabilities, income, expenses, savings) are
  produced by the same functions as the statements: `reporting.application.positions` exposes
  `net_worth(as_of, view, scope, basis)` and `net_savings(period, view, scope)` as the public interface,
  and F07 calls them. A contract test compares both for a battery of dates, views and scopes (SC-006).
- **Rationale**: DRY and FR-019: two implementations would eventually disagree.
- **Alternatives considered**: F07 owning the calculation and reporting calling it (F07 depends on more
  inputs than reports and is later in the build order, F17 depends on its "same computed figures"); the
  owner decides placement (Q2, decided).

## R13. Performance

- **Decision**: One grouped SQL read per statement over `(account, category, month)`; balances as of a
  date via F02's `balances(ledger_account_ids, as_of)` aggregate; a covering index
  `(tenant_id, account_id, entry_date)` already exists from F01 for balances; reporting adds none. A 5-year
  annual pack (~18,000 entries/year) is dominated by reads of ~90k lines; targets: income statement for a
  year < 1 s, balance sheet < 1 s, full pack generation < 10 s, export rendering < 20 s (SC-005's 30 s
  total). Excel/PDF rendering runs in a Celery worker. No materialised summary tables in v1 (they
  would be copies); revisit only on a measured miss.
- **Alternatives considered**: nightly pre-aggregation (a second source of truth; stale after back-dated
  entries).

## R14. Worked test households

- **Decision**: `tests/fixtures/anonymised/f11/<household>/` holds, per household, a seed (YAML/CSV of
  accounts, people, categories, entries, valuations), and `expected/` hand-computed statements as CSV
  with every figure written down independently of the code (spreadsheet formulas kept in a `HOWTO.md`).
  Three households: A simple salaried (one bank, one card); B multi-member with loans, EMI card plan,
  investments, gold, receivables from the company; C edge cases (refund exceeding spending, back-dated
  correction, opening balances mid-year, foreign-currency account, member with no activity, stale
  price). The acceptance test loads each, generates the annual pack and compares every line.
- **Rationale**: FR-018 and SC-004 replace the dropped workbook comparison; independent expected values
  catch errors the internal checks cannot (for example a consistently wrong classification).
- **Alternatives considered**: golden files generated by the code (circular); the Phase A workbook
  (dropped by clarification).

## R15. Frontend

- **Decision**: Screens under `frontend/src/app/reports/`: a report builder (type, period picker,
  comparison, basis, view, scope), the statement view with sticky stamp bar and drill-down drawer, saved
  reports and difference view, the export and share panel, and an owner screen for guests and links.
  New components, each with a written reason and every state (Principle XII): `StatementTable`
  (indented category tree, comparison and monthly columns, Indian grouping through the shared `Money`
  component, negative and subtotal styles, keyboard navigable, icon plus label for check status),
  `CheckBadge` (reconciliation pass/fail with the amounts), `ReportStamp` (the stamp, reused on screen
  and in PDF templates), `PeriodPicker`. Everything else uses the inventory. Print stylesheet matches the
  PDF. Detailed copy follows the brand voice (unknown shown as unknown; "Provisional" not "Draft").
- **Alternatives considered**: client-side rendering of PDFs (money arithmetic must stay on the server,
  Money & Ledger Rules).

## R16. Test strategy

- **Decision**: Test-first for the builders. Unit tests with a fake classifier and fake facts; Hypothesis
  properties: (a) assets − liabilities = net worth, (b) movement reconciles for any set of postings,
  (c) cash flow total = Δcash for any balanced entry set, (d) trial balance nets to zero, (e) monthly
  columns sum to the period, (f) regeneration after unrelated later postings is hash-identical for a
  locked period, (g) no balance-sheet account appears on the income statement, (h) allocation never loses
  a paisa. Integration on PostgreSQL: RLS on each new table, atomic download counters, export atomicity
  (kill mid-export, expect no document). Contract tests (schemathesis) on the OpenAPI. Isolation matrix
  for members, guests, expired/revoked grants and links. Acceptance: worked households (R14), SC-005
  timing on a 5-year fixture, XLSX read-back equals the report, PDF text extraction finds the stamp
  on every page. Frontend: Vitest component tests and a Playwright flow (generate → drill down →
  export with re-auth → share link). 100% line and branch coverage.

## R17. Questions resolved by the owner (2 Dec 2026: accept plan defaults)

All of Q1–Q10 in plan.md are resolved with the plan default. Foreign-currency presentation (Q5), market
value for assets without a price feed (Q6), "final" only for locked months (Q1), tax summary packs for
guests added when F14 exists (Q3), EPF/NPS/EPS treatment as in F07 (Q7), category tree as of the cut-off
(Q8), file-removed handling and no automatic export expiry (Q9) and the cash flow layout (Q4, Q10) are
implemented as described in R3 to R11. Scheduled reports remain out of scope per the spec.
