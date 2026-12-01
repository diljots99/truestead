# Research: Accounts & Reconciliation (F02)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each decision follows the format Decision / Rationale / Alternatives considered. F01's decisions
(`specs/001-ledger-core/research.md`, R1–R17) still apply. Versions, tooling, tenancy, audit,
idempotency, re-authentication, documents, fact status, balances, dates and the frontend stack are
not repeated here.

## R1. Module placement

- **Decision**: A new `pfm.accounts` module, with domain, application, infrastructure and api
  layers, owns financial accounts, institutions, holding shares, deposit and card terms, statements,
  cleared marks, cash counts, transfer proposals and matches, exchange rates and account settings.
  People stay in `pfm.identity`, where F01 put `Person`; F02 adds the `/people` endpoints there.
- **Rationale**: Principle VII names `accounts` as a bounded context, and `docs/architecture.md`
  assigns it to F02. The ledger stays the only home of financial facts. Accounts holds the
  real-world metadata and the reconciliation workflow around them.
- **Alternatives considered**: extending `pfm.ledger` (it would mix accounting rules with
  bank-account workflow and grow without bound); a separate `reconciliation` module (statements,
  coverage and accounts are tightly coupled and change together; KISS).

## R2. Integration with the F01 ledger

- **Decision**: Accounts calls only `pfm.ledger.application`. F02 adds these public functions and
  events to the ledger (no accounts code inside the ledger):
  - `accounts_port.create_backing_account(name, type, currency, external_ref)`: creates the ledger
    account (asset for bank accounts, wallets and deposits; liability for cards).
  - `accounts_port.set_parties(ledger_account_id, holders, responsible)`: replaces the
    `LedgerAccountParty` rows that drive F01 visibility.
  - `accounts_port.balances(ledger_account_ids, as_of)`: one grouped aggregate instead of N calls.
  - `accounts_port.lines_in_range(ledger_account_id, start, end)` and
    `accounts_port.unlinked_transfer_candidates(...)`: read models for reconciliation and matching.
  - `EntryReference` (append-only, in the ledger): normalised references (UPI RRN, UTR, IMPS, NEFT,
    cheque number) per entry, written by the owner when recording, by F02 extraction from
    narration, and by F03 from statement lines.
  - `EntryLink` gains an `unlinks_link_id` column, so an unlink is a new append-only row rather than
    a delete.
  - Templates: `interest_credit` (with TDS), `fee`, `cash_adjustment` (alias of adjustment with a
    required category) and `realised_fx`. Transfer, opening balance, reclassification, reversal and
    exchange are reused from F01.
  - System accounts: `SYS-TDS` ("Tax deducted at source", asset) and `SYS-FX-RESULT` ("Exchange
    gains and revaluation", equity).
  - Event `EntriesPosted(tenant_id, entry_id, kind, lines: [(ledger_account_id, entry_date)])`,
    published by the posting service on every post and reversal, inside the transaction.
- **Rationale**: Keeps the dependency one-way (accounts → ledger) and every accounting event behind
  one named template (Principle VII). A synchronous, in-transaction event makes break detection
  part of the posting's atomic unit (Principle V, "no silent failures").
- **Alternatives considered**: Django signals on the JournalEntry model (signals are infrastructure
  adapters, fire on ORM saves rather than domain events, and are easy to bypass); a Celery task for
  break detection (a crash between posting and flagging would leave a broken reconciliation
  unflagged, contrary to SC-005); a database trigger writing to accounts tables (puts business
  rules in SQL and couples schemas across modules).

## R3. Holders, responsibility and "my" figures

- **Decision**:
  - Shares are recorded as append-only versions: `holding_version(account, effective_from)` with
    child rows `holding_share(person, legal_pct, responsibility_pct)`. A new version replaces the
    whole share set from its date. The version valid on date D is the latest one with
    `effective_from ≤ D`. The first version starts on the account's open date.
  - Percentages are `NUMERIC(9,6)` and each set must sum to exactly 100 (domain check plus a
    deferred constraint trigger). Responsibility defaults to the legal shares when the request
    omits it.
  - A person's amount = balance × pct / 100, allocated across all persons with the
    largest-remainder allocator at currency scale, so shares always add up to the balance to the
    paisa (SC-006). The allocator moves from `pfm.ledger.domain` to `pfm.common.allocation` (the
    shared kernel), and the ledger re-exports it. The accounts domain then uses it without
    importing another module's domain layer (Principle VII).
  - "My" means the Person linked to the viewer's membership. The view parameter is
    `basis=responsibility` (default) or `basis=legal`. `held_by_others` is true when the viewer has
    no legal share on the date; it is shown in both views.
  - Visibility: on every share change, `set_parties` is called with the current version's legal
    holders (holder) and responsible persons (responsible).
- **Rationale**: FR-007 to FR-010, R-060 and Principle I. Versions give past dates their shares
  (FR-008) without editing history. Exact-sum percentages with allocation avoid one-paisa drift on
  splits such as one third.
- **Alternatives considered**: fractions stored as numerator and denominator (exact, but awkward to
  enter and validate); basis points as integers (cannot express one third); per-person rows with
  their own date ranges (overlaps and gaps are possible; harder to validate as a set).

## R4. Account numbers: field-level encryption, masking and reveal

- **Decision**:
  - Stored as `number_ciphertext` (AES-256-GCM, 96-bit random nonce, associated data =
    tenant id ‖ account id), `last4` in plain text, and `number_index` = HMAC-SHA256(per-tenant index
    key, normalised number).
  - The per-tenant data key and index key are wrapped by the per-tenant key-encryption key that F01
    uses for documents (R12), held outside the database. Key rotation re-encrypts in a management
    command.
  - Only `last4` is serialised. `POST /financial-accounts/{id}/reveal-number` requires a recent
    re-authentication (F01 `RequiresRecentReauth`), allows the owner or a legal holder of that
    account, is rate-limited (5 per hour per user), returns `Cache-Control: no-store`, and writes an
    `account_number.revealed` audit record.
  - Duplicate warning (FR-006) and later statement and bureau matching (F03, F13) use
    `number_index`, or institution + type + `last4` when no full number was entered.
  - There are no fields for passwords, PINs, CVVs or OTPs, and serializers reject unknown fields
    (FR-036).
- **Rationale**: The clarification (full numbers, encrypted, masked, re-auth reveal, audited),
  FR-035 and Principle X.
- **Alternatives considered**: PostgreSQL `pgcrypto` (keys would travel to the database in queries
  and could be logged); storing only `last4` (rejected by the clarification); a plain SHA-256 hash
  for matching (account numbers have little entropy and can be brute-forced offline).

## R5. Foreign currency: exchange-rate source, INR values and revaluation

- **Decision**:
  - **Source**: European Central Bank euro foreign exchange reference rates. Each business day,
    about 16:00 CET, the ECB publishes about 30 currencies, INR among them. A daily Celery beat task
    downloads the complete daily file. A management command loads the complete history file once.
    INR rates for other currencies are cross rates: INR per X = (INR per EUR) / (X per EUR),
    computed in `Decimal` at full precision and stored as `NUMERIC(20,10)`.
  - **Privacy**: the request is the same for every household and carries no holdings or currencies
    (the spec's assumption: "fetched without revealing household holdings").
  - **Storage**: shared reference table `exchange_rate(currency, base INR, rate_date, rate, source,
    source_rate_date, fetched_at, dataset)`, read-only to the application role. Rates are never
    edited. A correction is a new row that supersedes the old one.
  - **Rate for a date D**: the latest published rate dated on or before D and no more than 4
    calendar days earlier (this covers weekends and ECB holidays). The response shows the rate's own
    date and source. With no such rate, the INR value is **Unknown**, never zero (FR-005a).
  - **Currencies the ECB does not publish** (for example AED): the owner may enter a household rate
    (tenant-scoped, `source = owner`, dated). It is used only for that household and labelled as
    owner-entered.
  - **Revaluation (FR-005b)**: it is computed, not posted. For a period, revaluation = closing INR
    value − opening INR value − Σ(each movement × the rate on its date). Reports show it on its own
    line, outside income and spending.
  - **Realised gain or loss**: when foreign currency is exchanged back, F02 computes the INR cost of
    the amount sold at the account's weighted-average INR cost. It then posts a `realised_fx` entry
    (`Derived`) between `SYS-FX` (INR) and `SYS-FX-RESULT`, so the gain or loss is recorded and
    stays out of income and expense.
  - **Exchanges between currencies (FR-005c)**: an INR outflow and a foreign-currency inflow (or the
    reverse) dated within the window are proposed as one currency exchange when the implied rate is
    within ±3% of the reference rate. On confirmation they are linked as an F01 `exchange` entry
    pair. Any amount the owner identifies as charges is posted with the `fee` template.
- **Rationale**: The ECB is free, needs no key, has a long stable history, includes INR and covers
  the currencies an Indian household most often holds (USD, EUR, GBP, SGD, AUD, CAD, JPY, CHF and
  others), and a whole-file fetch reveals nothing. Computed revaluation keeps one home per fact.
- **Alternatives considered**: FBIL reference rates (official Indian benchmark, but only USD, EUR,
  GBP and JPY, with no stable machine-readable feed); the RBI reference rate (replaced by FBIL in
  2018); commercial APIs such as Open Exchange Rates (API keys, terms that limit storage, and
  per-request calls that could reveal which currencies a household holds); the SBI TT buying rate
  (needed for Indian tax rules on foreign income, but no feed; F16 may add it as a second source
  for tax only); posting unrealised revaluation entries monthly (adds entries that are not facts
  and a second home for the INR value).

## R6. Statements and reconciliation

- **Decision**:
  - `statement(account, period_start, period_end, opening_balance, closing_balance, currency,
    document_id?, state, supersedes_id?)`. States: `received`, `reconciled`, `broken`,
    `superseded`. Every state change is an append-only `statement_event` with actor, reason and the
    causing entry.
  - Balances use the account's natural sign: positive means money held for asset accounts and money
    owed for cards. Overdrawn or overpaid balances are negative.
  - **Overlap** (edge case): a `BEFORE INSERT OR UPDATE` trigger on `statement` takes a
    per-account advisory lock (`pg_advisory_xact_lock`) and refuses a period that overlaps another
    non-superseded statement of the same account, so concurrent inserts serialise and exactly one
    succeeds. (The first plan used an exclusion constraint with `btree_gist`; the local no-Docker
    PostgreSQL does not ship that extension, and the trigger gives the same guarantee everywhere.)
    The API returns `409 statement_overlap` with the
    conflicting statement. The owner resolves it by creating the new statement with
    `supersedes_id`, which supersedes the old one in the same transaction.
  - **Chain check (FR-014)**: if a previous statement exists, opening ≠ its closing produces a
    `chain_gap` flag (amount and the previous statement), and a day gap between them produces a
    `date_gap` flag. The statement is still accepted, and the flags show on the statement and in
    coverage.
  - **Cleared marks**: `cleared_mark(statement, journal_line_id, kind)` where `kind` is `cleared`
    or `explained` (reason required). The line must belong to the account's ledger account and be
    dated inside the period. A line outside the period is refused with a warning (edge case). A line
    can be cleared on at most one non-superseded statement (unique partial index). Bulk clear takes
    up to 500 lines in one transaction. A reversal and the entry it reverses, both inside the
    period, are offered for "explain as reversed pair".
  - **Reconcile (FR-013)**: allowed only when closing balance = ledger balance on `period_end`
    (F01 query) **and** every posted line in the period has a mark. Otherwise the response gives
    the difference, the unmarked lines, and lines dated within 3 days of either boundary (the likely
    causes). On success, each cleared line's entry gains a `Verified` status ("statement line"), and
    an audit record is written.
  - **Post a missing entry (FR-015)**: the reconciliation view calls the F01 transaction service
    with `source_type = document` (the statement's document, or the statement id when there is no
    file), then clears the new line. If the date is in a locked month, F01's PeriodService dates it
    in the earliest open month and keeps the reference note (edge case).
  - **Break detection (FR-016)**: the `EntriesPosted` handler finds every reconciled statement on
    an affected account with `period_end ≥ entry_date`, because a back-dated posting changes the
    closing balance of every later statement. It flags each one `broken`, records the causing entry,
    and does this in the posting's transaction. A nightly task recomputes every reconciled
    statement's balance and flags any drift as a second line of defence.
  - **Unknown opening balance**: reconciling the account's first statement offers to post the
    opening balance from the statement's opening balance, dated `period_start` (`Verified`, source =
    statement). This establishes the balance (edge case).
- **Rationale**: FR-011 to FR-018, SC-005, Principles II and III. Line-level marks are exact for
  entries that touch two tracked accounts (a transfer appears on two statements). The database
  constraint is the only guarantee against concurrent overlapping inserts.
- **Alternatives considered**: entry-level cleared flags (ambiguous for transfers between two
  reconciled accounts); a mutable `cleared` column on journal lines (posted lines are immutable,
  F01 R4); recomputing every statement on read instead of flagging (cannot name the causing entry,
  and gets slower with history); refusing statements with a chain gap (real banks occasionally
  restate; the spec asks to flag, not refuse).

## R7. Statement coverage

- **Decision**: Computed on read; nothing is stored. For each account with `statements_expected`
  set, the expected range is `[open_date, min(close_date, end of last completed month)]`. Day
  ranges from non-superseded statements are merged by state. For each calendar month, the days in
  the expected range are classified:
  - `not_applicable`: no days fall in the expected range (before opening or after closing).
  - `not_yet_due`: the month is the current month or later.
  - `broken`: any covered day belongs to a broken statement.
  - `reconciled`: all days are covered by reconciled statements.
  - `received_not_reconciled`: all days are covered and at least one statement is only received.
  - `partial`: some days are covered (the response includes the uncovered day ranges).
  - `missing`: no days are covered.

  `statements_expected` defaults to true for savings, current, salary, credit-card and prepaid
  wallet accounts, and false for cash wallets, fixed deposits and recurring deposits. The owner can
  change it per account. A cash wallet's months show its cash counts instead. The overall list
  (FR-020) is every `missing`, `partial`, `received_not_reconciled` and `broken` account-month,
  oldest first.
- **Rationale**: FR-019 and FR-020, Principle I (gaps visible; one home for facts). Day-level
  classification handles statement cycles that do not follow calendar months (15-Oct to 14-Nov).
  `statements_expected` avoids false gaps for deposits and cash (SC-004: 0 false gaps).
- **Alternatives considered**: a stored month-state table updated by events (a second copy that
  can drift); month-level matching only (cannot show partial coverage).

## R8. Own-account transfer matching

- **Decision**:
  - **Candidates**: posted lines on tracked financial accounts that are not linked as transfers,
    whose entry is either a one-sided transfer (against Transfer in transit) or an income or expense
    entry whose other side is income, expense or uncategorised. An **outflow** reduces an asset or
    increases a liability; an **inflow** does the opposite. Accounts that are not tracked never
    appear (FR-026).
  - **Pairing rule (pure domain function)**: outflow O on account A, inflow I on account B, A ≠ B,
    |date(O) − date(I)| ≤ the window (household setting, default 3 days, FR-021). Same currency:
    amount(I) = amount(O), or amount(O) − amount(I) is within the fee tolerance (household setting,
    default the lower of ₹500 and 1%). Different currencies: the implied rate is within ±3% of the
    reference rate (a currency-exchange proposal, R5).
  - **Reasons** recorded on each proposal: `same_amount`, `fee_difference(amount)`,
    `days_apart(n)`, `same_reference(value)`, `narration_match` (token overlap of account nickname,
    institution or last 4 digits), `sole_candidate`.
  - **Auto-link (FR-022)**: only when O's candidate set is {I}, I's candidate set is {O}, the
    amounts and currencies are equal, and both carry the same normalised reference. Anything else
    becomes an `open` proposal. When one side has several equal candidates, all are offered and none
    is linked (US3 scenario 3).
  - **Linking (FR-024)**: in one transaction: reclassify any side posted to income or expense
    across to Transfer in transit (F01 reclassification, `Derived`); post the fee difference with
    the `fee` template (category "Bank charges"); add the `transfer_counterpart` EntryLink; record a
    `transfer_match` row (method `auto`, `proposal` or `manual`) and audit it. Card bill payments,
    ATM withdrawals, deposit funding and maturity follow the same path (FR-025).
  - **Unlink (FR-023)**: append an unlink EntryLink row, reverse the fee entry if one exists, and
    record a match event. Both sides go back to unlinked one-sided transfers; the reclassifications
    stay, as the spec requires. A later re-link works the same way.
  - **When matching runs**: a Celery task triggered on commit for each `EntriesPosted` event that
    touches a tracked account; a nightly sweep; and `POST /transfer-proposals/refresh` on demand.
    Proposals are unique per (outflow line, inflow line), so runs are idempotent. Dismissed pairs
    are not proposed again.
  - **Money to or from untracked accounts (FR-026, US3 scenario 6)**: these are never proposed.
    One-sided transfers with no open proposal appear in an "Outside transfers" list. The owner says
    what each one was, and F02 posts an F01 reclassification moving the Transfer-in-transit side:
    - gift given or expense → an expense category;
    - gift received or income → an income category;
    - loan given → Receivables from persons, with the counterparty person;
    - loan received → Payables to persons, with the counterparty person.

    Posted entries are never edited, and the classification is audited. A later loan repayment is
    an ordinary F01 entry against the same receivable or payable.

    F01 reclassification refuses moves between two accounts of the same type, so that a category
    change is made by re-tagging, not by an entry. "Loan received" moves Transfer in transit to
    Payables to persons, which are both liabilities. F02 therefore narrows that rule: a same-type
    move is allowed only when both accounts are system accounts (`is_system`). Category changes
    still never use a reclassification, because they only touch income and expense accounts, which
    are re-tagged. There is still one template per event.
  - **References**: extracted from descriptions with anchored patterns (12-digit UPI RRN; 16–22
    character NEFT/RTGS UTR; 12-digit IMPS reference; 6-digit cheque number only with the word
    "chq" or "cheque"), normalised to upper case without separators, and stored as `EntryReference`.
- **Rationale**: FR-021 to FR-026, SC-002 (≥ 95% found, 0 wrong auto-links) and the clarification.
  The auto-link rule is deliberately narrow; recall comes from proposals, which cost the owner one
  click or a bulk confirm.
- **Alternatives considered**: a scored global assignment (Hungarian algorithm) with automatic
  linking above a threshold (could auto-link a wrong pair, contrary to the clarification); matching
  only on amount and date (too many ambiguous pairs, such as several ₹5,000 transfers); synchronous
  matching inside the posting transaction (slows every posting; matching is advisory, so running it
  after commit is safe).

## R9. Fixed and recurring deposits

- **Decision**:
  - Each deposit is a financial account (asset) with a `deposit_terms` row: principal or instalment,
    rate (`NUMERIC(7,4)` percent a year), compounding (`quarterly` by default, `monthly`,
    `half_yearly`, `yearly`, `simple`), payout (`cumulative`, `monthly`, `quarterly`,
    `half_yearly`, `yearly`, `on_maturity`), start date, tenure (months and days) or maturity date,
    linked account, auto-renewal choice, and `predecessor_id`.
  - **Opening an FD** posts a transfer from the linked account into the FD (FR-025). **Opening an
    RD** creates an F01 RecurringItem (kind `transfer`, monthly, the instalment amount) from the
    linked account to the RD. Confirming each expected instalment posts the transfer (FR-028).
  - **Interest credit (FR-030)**: the `interest_credit` template posts D receiving account (net),
    D `SYS-TDS` (TDS amount) and C interest income (category "Interest > Deposit interest"). The
    receiving account is the linked account for payout deposits and the FD itself for cumulative
    ones.
  - **Projection (FR-029)**: a pure domain function. FD: compound interest for whole compounding
    periods, then simple interest on the remaining days at actual/365. This is the usual Indian
    bank method. RD: each instalment is compounded quarterly for its months to maturity. The
    calculation uses full precision and is rounded to paisa for display. It is labelled
    "Projection", stating the rate, compounding and method, and it is never part of a balance.
  - **Maturity, premature closure and renewal (FR-031)**: the owner enters the actual payout. Any
    excess over the FD's ledger balance is posted as final interest. Any shortfall is posted as
    "Premature closure penalty" (expense) with the `fee` template. The balance then moves to the
    payout account as a transfer, and the FD is closed. Renewal creates a successor deposit (with
    `predecessor_id`) funded by a transfer from the old one, then closes the old one, in one
    transaction.
  - F02 never accrues interest that has not been paid (spec assumption).
- **Rationale**: FR-027 to FR-031, Principle VI (projections labelled with assumptions), and
  Principle II (only credited interest is a fact).
- **Alternatives considered**: storing a projected-value column (a projection stored next to facts
  invites misuse); posting accrued interest monthly (not a fact under the spec's assumption).

## R10. Cash wallets and cash counts

- **Decision**: `cash_count(account, counted_on, counted_amount, ledger_balance, difference,
  adjustment_entry_id?)`. Recording a count computes the ledger balance on that date and proposes
  the adjustment. On confirmation it posts `cash_adjustment` with the chosen category: a shortfall is
  an expense (default "Unrecorded spending"), a surplus is income (default "Unrecorded income"). The
  count is shown as the wallet's reconciliation for that date. Settling a count adds a `Verified`
  EntryStatus row (reason "cash count") to the adjustment entry and to every cash-wallet entry dated
  since the previous settled count, as F01 R13 provides. Later postings dated on or before a
  count flag it `outdated`, using the same `EntriesPosted` handler as statements. ATM withdrawals
  are transfers into the wallet (R8).
- **Rationale**: FR-017, US6, Principle III (manual facts for cash).
- **Alternatives considered**: modelling a count as a statement with equal opening and closing
  balances (a count has no period and no lines to clear).

## R11. Lifecycle

- **Decision**: `financial_account.state` (`open`, `active`, `dormant`, `closed`, `replaced`) is the
  current state. `account_lifecycle_event` (append-only) records every transition with its reason.
  Transitions:
  - `open → active` automatically on the first posted movement other than the opening balance.
  - `active ↔ dormant` by the owner.
  - `open|active|dormant → closed` only when the ledger balance is 0 on the close date and no entry
    is dated after it (FR-033). Otherwise the response is `409 balance_not_zero`, with offers to
    record the final transfer or a write-off adjustment.
  - `→ replaced` sets `successor_id`. A non-zero balance must first be moved to the successor; the
    replace call can do this in the same transaction.
  - `closed → active` (reopen) needs a reason, is audited (FR-034), and reopens the ledger account.

  Closing also closes the backing ledger account, so F01 refuses later postings until a reopen
  (US7 scenario 4).
- **Rationale**: FR-032 to FR-034, Principle I (history complete in every state).
- **Alternatives considered**: deleting closed accounts (forbidden); allowing postings to closed
  accounts (breaks the closing-balance guarantee).

## R12. Balances, unknowns and status

- **Decision**: Balances always come from `accounts_port.balances`. An account whose opening balance
  is marked unknown, and which has no reconciled statement or opening entry, returns
  `balance: null` with `balance_status: Unknown`, and is excluded from totals. Totals carry an
  `incomplete: true` flag and the list of accounts that were left out. INR totals do the same for
  foreign accounts with no rate. Credit cards return `nature: owed` (amount owed) or `owed_to_me`
  (overpaid), using F01's `nature` helper (FR-005).
- **Rationale**: Principle I ("unknown, not zero") and the unknown-opening-balance edge case.
- **Alternatives considered**: treating an unknown opening balance as zero (hides a gap).

## R13. Duplicate-account warning

- **Decision**: On create, if another non-closed account has the same institution, type and either
  the same `number_index` or the same `last4`, the API returns `201` with a `warnings` entry
  (`possible_duplicate`, with the other account's id). The frontend asks for confirmation before
  submitting, by calling `GET /financial-accounts/duplicate-check` first.
- **Rationale**: FR-006 says warn, not refuse.

## R14. Institutions (shared reference data)

- **Decision**: A shared table `institution(code, name, short_name, kind, ifsc_prefix, active,
  dataset_version)`, seeded by a data migration from `institutions_v1.json`. The file lists RBI
  scheduled commercial banks, small-finance and payments banks, major card issuers, India Post and
  the main prepaid wallet providers. The table is not tenant-owned and is read-only to the
  application role. "Other" institutions are tenant-owned `custom_institution(name)` rows.
  A financial account references either an institution or a custom institution, never both (check
  constraint).
- **Rationale**: Principle XI (shared, versioned, read-only reference data) and the spec assumption.
- **Alternatives considered**: a free-text institution name (breaks duplicate detection and F03
  parser selection).

## R15. API shape

- **Decision**: Resource endpoints under `/api/v1` (see [contracts/openapi.yaml](contracts/openapi.yaml)):
  `/institutions`, `/people`, `/financial-accounts` (with `/balance`, `/holdings`, `/reveal-number`,
  `/lifecycle`, `/coverage`, `/opening-balance`), `/financial-accounts/duplicate-check`,
  `/statements` (with `/document`, `/cleared-marks`, `/reconcile`, `/unreconcile`,
  `/missing-entry`), `/cash-counts`, `/coverage`, `/transfer-proposals` (with `/confirm`,
  `/dismiss`, `/refresh`, `/bulk-confirm`), `/transfer-matches` (with `/unlink`),
  `/outside-transfers` (with `/classify`), `/deposits` (with `/interest-credits`,
  `/maturity`, `/renewal`, `/projection`), `/exchange-rates`, `/household-rates` and
  `/settings/accounts`. F01's `Money`, `Problem`, `Cursor`, `IdempotencyKey` and `FactStatus`
  components are reused by reference.
- **Rationale**: Principle VIII; the resources follow the spec's entities.

## R16. Frontend

- **Decision**: Routes: `/accounts` (grouped by type; "my share" and total; responsibility/legal
  toggle; "Held in someone else's name" badge with icon and text), `/accounts/new` (a three-step
  form: what and where, holders, opening balance), `/accounts/[id]` (balance with entries,
  holders over time, statements, coverage strip, lifecycle actions, masked number with reveal),
  `/accounts/[id]/reconcile/[statementId]` (two columns: statement summary and difference on one
  side, the period's lines with bulk tick on the other; "Add missing entry"; likely causes),
  `/accounts/[id]/cash-count`, `/coverage`, `/transfers` (Proposals, Auto-linked for review, Linked)
  and `/people`.
  New components (Principle XII, with every state specified in `design-system/components.md` when
  built):
  - `CoverageMap`: a month grid with icon plus label per state. No existing component shows a
    calendar-shaped status grid, and colour alone is not allowed.
  - `ShareEditor`: rows of person, legal % and responsibility %, with a live "adds up to 100%"
    check and an effective date. Table rows cannot show a running sum constraint with an inline
    error.
  - `MaskedNumber`: shows `••1234` and offers "Show full number". Pressing it starts the re-auth
    flow, shows the full number for 30 seconds with a copy action, then masks it again. No inventory
    component holds a secret value or ties an action to re-authentication, and FR-035 and SC-007
    need one consistent, testable way to do both. States: masked (default), hover, focus-visible,
    active, disabled (the viewer may not reveal; the action is hidden and the reason given in a
    tooltip), loading (waiting for re-auth or the API), revealed (with a countdown and copy), error
    (re-auth failed or rate limit reached, with the message as text), and empty (no number
    recorded: "No number recorded", never a placeholder number).

  These three are new design-system components. Each gets its entry, with every state, in
  `design-system/components.md` before it is built (Principle XII).

  The following are **feature compositions, not new components**. They live in
  `frontend/src/components/accounts/`, use only inventory components and tokens, add no new
  visual pattern, and get no `components.md` entry:
  - `ReconcilePanel`: Card, Table with Checkbox, Money, Alert and Button.
  - `DepositTerms`: Form layout, Input, Select, Card, Money, and Badge for "Projection".
  - `InrValue`: Money, Tooltip, FactStatusBadge and the Freshness line (rate date and source).
  - `AccountCard`: Card, Money, Badge and MaskedNumber.

  If any of them needs a visual pattern the inventory lacks, it must first be justified here as a
  new component. Everything else is composed from Table, Card, Badge, Tabs, Dialog, Drawer,
  Combobox, Alert, Empty State, Money and FactStatusBadge. Copy follows the voice rules, for example "Unknown" and never
  "₹0.00" for an unknown balance.
- **Rationale**: Principles V, VIII and XII; the design-system plan's coverage-map rule.

## R17. Test strategy (additions to F01 R17)

- **Decision**:
  - **Unit (test-first)**: share allocation, the pairing rule and auto-link conditions, coverage
    classification, reconcile preconditions, FD and RD projections (checked against published bank
    calculator examples), reference extraction, cross rates, weighted-average FX cost.
  - **Property (Hypothesis)**:
    - for random share sets and balances, the allocated amounts sum to the balance and each is
      within one paisa of the exact share;
    - for random candidate sets, nothing is auto-linked unless the sole-candidate, equal-amount and
      same-reference conditions all hold;
    - for random statement sets and postings, every reconciled statement whose closing balance
      changes is flagged, and no unaffected statement is;
    - for random statement layouts, coverage reports no false gaps and misses no missing month.
  - **Integration (PostgreSQL)**: the overlap exclusion constraint under concurrent inserts; RLS on
    every new table; append-only triggers; break detection in the posting transaction; encryption
    round trip and no plaintext in the database; ECB file parsing from a stored sample.
  - **Acceptance**: an anonymised representative month in `tests/fixtures/anonymised/f02/` (8
    accounts, about 300 entries, statements, references, deliberately removed statements and
    deliberately ambiguous transfers) asserting SC-002, SC-003, SC-004, SC-005 and SC-008a.
  - **Contract and isolation**: schemathesis; cross-tenant (SC-009) and cross-member tests for
    every endpoint; a schema scan asserting no full-number, password, PIN, CVV or OTP field
    (SC-007, FR-036).
  - **Frontend**: Vitest for CoverageMap, ShareEditor, MaskedNumber and the reconcile panel.
    Playwright for register → reconcile → link transfer → coverage, with axe in both themes.
  - **Usability (SC-001, SC-008)**: timed sessions with 5 participants following the scripts in
    quickstart.md, with results recorded in `specs/002-account-management/checklists/usability.md`.
- **Rationale**: Principle IX, mapped to the success criteria.

## R18. Household settings

- **Decision**: A tenant-owned `account_settings` row: `transfer_window_days` (default 3, range
  0–10), `fee_tolerance_amount` (default ₹500.00), `fee_tolerance_pct` (default 1.0),
  `fx_tolerance_pct` (default 3.0). Changes are audited.
- **Rationale**: The spec's assumption ("the owner can change it per household") and Principle XI
  (per-tenant settings, not code).
