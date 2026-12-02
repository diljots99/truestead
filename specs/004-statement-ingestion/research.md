# Research: Statement & Email Ingestion (F03)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each decision follows the format Decision / Rationale / Alternatives considered. The decisions of F01
(`specs/001-ledger-core/research.md`), F02 (`specs/002-account-management/research.md`) and F09
(`specs/003-document-vault/research.md`) still apply. Versions, tooling, tenancy, audit, idempotency,
re-authentication, document storage, text extraction, saved file passwords and the frontend stack are
not repeated here.

**Naming**: the spec directory is `004-statement-ingestion`; the feature is F03 in the catalogue and the
code lives in a new `pfm.ingestion` module.

**Two items are early spikes, not open questions** (like F09's OCR gate): the PDF reader against the
eight owner-supplied anonymised formats (R3, R18), and the MCP authorisation flow against the owner's
assistant (R9). Each has a measurable pass condition and a fallback decided here.

## R1. Module placement and dependency direction

- **Decision**: A new `pfm.ingestion` module with domain, application, infrastructure and api layers.
  It is a **leaf**: no other module imports it. It uses only the `application` layers of:
  - `pfm.documents` (store originals, links with locators, saved-password unlock, page layout, details);
  - `pfm.accounts` (account lookup and matching, statement creation, cleared marks);
  - `pfm.ledger` (posting, status, correction and reversal, locked-period check, candidate entries);
  - `pfm.audit`, `pfm.identity`.
  Ingestion owns its staging tables, readers, mailbox connections and review workflow. **It owns no
  financial fact**: facts live in the ledger the moment they are posted.
- **Rationale**: Principle VII names `ingestion` as a bounded context and `docs/architecture.md` assigns
  it to F03. Keeping it a leaf means F01, F02 and F09 never depend on the most volatile part of the
  system (bank layouts change).
- **Alternatives considered**: putting parsers in `accounts` (mixes institution formats with account
  rules and breaks `accounts` as a stable core); one module per source (email, statements, alerts) (they
  share the import state machine, review queue and readers; split only on a measured need).

## R2. Import pipeline and atomicity

- **Decision**: An import is a **staged, resumable pipeline**. Every stage reads and writes only
  ingestion tables; **nothing reaches the ledger until the last, single transaction**.

```text
received → reading → (needs_review ⇄ reading) → ready → posting → posted
                                  ↘ failed             ↘ duplicate (no new lines)
posted → undone (by reversal)
```

  1. **Intake**: the original goes to the vault (`documents.application.store`), which fingerprints,
     scans and de-duplicates it. The same document yields the same import (unique per document).
  2. **Read**: layout extraction (R3), format detection (R4), reader run (R5), UPI narration parsing
     (R7), account matching (R10).
  3. **Gate** (R6) and **duplicate analysis** (R11) on the staged lines.
  4. **Decision**: any open reason puts the import in `needs_review`; with none, it is `ready`, and posts
     automatically (R13) or waits for one click.
  5. **Post** (R13): one database transaction creates every entry, the F02 statement and the cleared
     marks. A crash or error rolls the whole thing back, so no partial posting can exist (SC-003).
  Each stage is an idempotent Celery task that locks the import row (`SELECT … FOR UPDATE`) and checks
  its state before acting, so a retry, a duplicate delivery or a worker crash resumes cleanly.
  Progress (stage and percentage) is stored on the import for the UI (R15).
- **Rationale**: Principle V (atomic multi-step operations, no partial data) and Principle III
  (the gate sits in front of posting). Staging in ingestion's own tables keeps the ledger's posted
  immutability intact.
- **Alternatives considered**: posting as lines are read, then reversing on failure (violates "post
  nothing" and floods the audit chain); one long synchronous request (cannot survive a restart and
  blocks a web worker for large statements).

## R3. Reading documents: a layout model, not text dumps

- **Decision**: Every input is first turned into a **layout model** in the domain:
  - **PDF with a text layer**: words with page and bounding box, from `pypdfium2` (already a
    dependency, F09 R8), grouped into lines by baseline clustering in `ingestion.domain.layout`.
  - **Image-only PDF**: the F09 `TextRecognizer` returns words with boxes and per-word confidence
    (F09 gains a `layout(document)` public function, see "Changes to other modules"). A scanned
    statement is **never auto-posted**: any numeric token below the confidence floor (95), or any
    statement read from OCR at all, goes to review even when the gate passes (spec edge case "scanned
    statement").
  - **XLSX, XLS, CSV**: sheets of cells via the F09 spreadsheet extractors (`openpyxl`, `xlrd`, stdlib
    `csv`), with row numbers.
  - **Email body**: the stored EML's HTML or plain text converted to lines (`beautifulsoup4` with the
    stdlib parser, scripts and styles dropped).
  Every extracted value carries its **location** (page and bounding box, or sheet and row) so a line can
  be shown on the original (FR-002, SC-008).
- **Spike**: obtain the eight anonymised reference statements from the owner and confirm the layout model
  reproduces every line of each (R18). Reading is built against these, not against guessed layouts.
- **Rationale**: One input model lets one reader engine serve PDFs, spreadsheets and emails. Coordinates
  are needed anyway for the side-by-side review (FR-013).
- **Alternatives considered**: `pdfplumber` (adds `pdfminer.six`, a second PDF engine with different bugs
  and slower, for features pdfium's boxes already give); `camelot` or `tabula` (Java or heavy, built for
  ruled tables, poor for text-aligned bank layouts); plain text extraction (loses columns and locations).

## R4. Format detection and reader selection (FR-003, FR-009b)

- **Decision**: Each reader has a `detect` block of weighted markers (patterns over the first pages or the
  header row of a sheet). Detection scores every available reader (built-in and the household's), picks
  the highest score at or above its threshold, and records reader key and version on the import.
  - **Two readers tie or none reach their threshold**: the import goes to review as `format_unrecognised`
    (US4 scenario 3) with the top candidates shown. Nothing is guessed.
  - **A saved household reader beats a built-in one** only for statements of its own household (it is
    scoped by tenant); built-ins are shared.
  - **Hints** (sender address, file name, owner choice) can restrict candidates; they never override a
    failed detection.
- **Rationale**: Format drift must fail loudly. A score with a threshold is explainable and testable.
- **Alternatives considered**: first-match-wins by institution (silently misreads a changed layout);
  asking the owner to pick the bank every time (defeats automation).

## R5. One declarative reader engine for built-in readers, household readers and mappings

- **Decision**:
  - A **reader is data**: a JSON definition validated by `contracts/reader-spec.schema.json` (schema
    version 1). It declares `detect` markers, header `fields` (period, balances, account number,
    holder), the transaction `table` (line pattern, or column positions, or sheet columns, with
    continuation-line rules and page-repeat headers), `conventions` (date formats, thousands and decimal
    separators, how debit and credit are shown), `gate` kind and `narration` patterns (R7).
  - **One engine** (`ingestion.domain.engine`) interprets any definition over a layout model and returns a
    `ReadResult` (statement fields, lines with locations, warnings). It is pure Python, deterministic and
    has no network, file or AI access. The same file and the same definition always give identical
    output (FR-009a, SC-001a), asserted by hashing the result in tests.
  - **Safety**: patterns run on **RE2** (`google-re2`, linear time, no backreferences or look-around), so
    an assistant-written pattern cannot cause catastrophic backtracking; limits apply to definition size
    (200 KB), pattern count (500) and run time (20 s per statement, enforced by the worker).
  - **Built-in readers** are the same definitions, shipped as shared, versioned reference data
    (`reference/readers/*.json`, `dataset_version`), never changed per household (FR-007). Where a layout
    quirk cannot be expressed declaratively, a built-in may name a small pure-Python **hook** from a
    reviewed registry (for example "join wrapped narration lines"). Hooks are unavailable to household
    readers (FR-009a: never executable code).
  - **Column mappings** (US6, FR-008) are household readers of `kind = mapping`, generated by the mapping
    screen from the owner's choices, tied to an account and a **layout signature** (hash of the
    normalised header row). They are saved, versioned and applied by the same engine. There is no
    separate mapping code path.
  - **Household readers** are created and fixed through the assistant connector (R9) or, for mappings,
    the mapping screen. They are saved only by the acceptance rule below.
- **Acceptance rule** (FR-009d, FR-009f): a candidate version is run against **every sample** attached to
  its reader plus the new sample. It is saved as version N+1 only if each sample reads **twice with
  identical output** and **passes the gate exactly**. Otherwise nothing is saved and the per-sample
  failures are returned. Earlier versions are kept; imports record the version used; a reader that fails
  a new statement is flagged `needs_fix` and that statement becomes a new sample (FR-009e).
- **Rationale**: One engine means one thing to test to 100% coverage, one place for determinism and
  safety, and a single mechanism for built-ins, assistant readers and mappings (DRY, Principle VII).
- **Alternatives considered**: a Python class per bank (flexible, but assistant-created readers would
  then be code, which FR-009a forbids, and two engines would diverge); embedding a general scripting
  language such as Lua or JavaScript (a sandbox to secure and audit, against the constitution's KISS);
  Python `re` (vulnerable to ReDoS from submitted patterns); `regex` with timeouts (works, but RE2's
  guarantee is stronger and simpler to reason about).
- **Known limit**: RE2 has no look-around. The definition language therefore expresses "followed by"
  and "not preceded by" as explicit `context` fields on markers and fields. If the eight reference
  formats need more, the answer is a reviewed hook for the built-in, not a weaker engine (R18 spike).

## R6. The verification gate (FR-010–FR-013)

- **Decision**: A pure domain function `gate(statement, lines) -> GateResult` using exact `Decimal` money.
  - **Chain** (when every line carries a running balance): `opening ± line₁ = balance₁`,
    `balanceₙ₋₁ ± lineₙ = balanceₙ`, and the last balance equals the closing balance. The first line
    that fails is reported with the **expected and found balances** and the date, which also identifies a
    missing page (spec US2 scenario 3).
  - **Totals** (no running balance): `opening + credits − debits = closing`. Where only some lines carry
    a balance, totals decide, and the partial chain is checked as an additional constraint.
  - **Cards**: `previous balance + purchases + fees + interest − payments − credits = total amount due`.
  - A statement with **no lines** passes only when opening equals closing (spec edge case).
  - The gate has **no override**: no flag, setting or API skips it (FR-013). Corrections change the
    staged values and re-run it.
  - Result: `pass` or `fail`, the check used, the break index, expected and found values.
  Direction semantics follow F02: bank accounts are asset accounts (credits increase the balance); card
  accounts are liabilities (purchases increase what is owed).
- **Rationale**: Principle III names this gate; exact decimals avoid false passes and false failures.
  Reporting the break point makes review quick.
- **Alternatives considered**: tolerating a small difference (rejected by the constitution: "to the
  paisa"); chain-only (cards and some spreadsheets have no running balance).

## R7. UPI narration parsing (FR-024–FR-026)

- **Decision**: Narration patterns are part of each reader definition (`narration` rules, ordered, with
  named groups for payee, VPA, UPI reference, direction and bank code) because every bank formats UPI
  narrations differently. The shared domain function applies the rules after the table is read.
  - A rule must **match the whole narration** to count; otherwise the line is `unparsed`. No field is
    guessed or inferred from partial matches (FR-025).
  - The **original narration is always stored unchanged**; parsed fields sit beside it.
  - The UPI reference (RRN) is written to the ledger as an `EntryReference` (F02 R2) when the line posts,
    so F02 transfer matching uses it as evidence (FR-026, US7 scenario 3).
  - **Payee display** is the payee exactly as the narration shows it, plus the VPA. Merchant
    normalisation and categories are F04.
- **Rationale**: Keeps parsing deterministic, testable per format and available to assistant-created
  readers with no extra mechanism. SC-006 (98% parsed, 0 wrong) is measured on the reference statements.
- **Alternatives considered**: one global UPI regex (formats differ and a loose pattern invents fields);
  machine-learning extraction (not reproducible, Principle VI).

## R8. Account matching (FR-003, FR-036)

- **Decision**: After the reader returns the statement's account identifiers, ingestion matches in this
  order and stops at the first unique answer:
  1. **Full number** (many statements print it): hashed in memory with the F02 blind-index function
     (`accounts.application.numbers.blind_index`) and looked up exactly. The full number is never
     written to any ingestion table or log; only `account_last4` and the keyed index are staged.
  2. **Institution plus last four digits**, then holder name as a tiebreaker (shown for the owner to
     check, never the number).
  3. An explicit owner choice or the account the owner picked at upload.
  None found: review reason `account_needed`, offering "create this account" (pre-filled institution and
  masked number, via the F02 registration application function) or "pick an existing one". Several:
  review reason `account_ambiguous`. Nothing posts until an account is chosen.
- **Rationale**: Principle X (identifiers protected, masked display) and the spec edge case of two
  accounts with the same last digits.
- **Alternatives considered**: storing the full number in staging for matching (a second copy of a secret
  to protect); matching on holder name alone (names repeat across a family).

## R9. The assistant connector: an MCP server over the public API

- **Decision**:
  - **Interface**: a **Model Context Protocol server** (the standard tool interface for assistants such as
    Claude) over Streamable HTTP, run as a thin adapter service (`assistant-mcp`, the official `mcp` Python
    SDK). The adapter has **no business logic**: every tool calls a REST endpoint under `/api/v1/assistant/*`
    (contract-first, Principle VIII), so authorisation, scope checks and audit have one implementation.
  - **Authorisation**: OAuth 2.1 authorization-code flow with PKCE, consented by the owner on a platform
    page that lists the scope in plain language, using `django-oauth-toolkit` plus a small dynamic client
    registration endpoint and discovery metadata, per the MCP authorisation specification. Tokens are
    short-lived with refresh, stored hashed, revocable at once from the platform.
    **Fallback** if an assistant does not support the flow: an owner-issued, revocable bearer token with
    the same scopes, shown once.
  - **Scopes** (least privilege, all read-only except submitting readers): `readers:read`,
    `statements:read_for_review`, `readers:validate`, `readers:submit`, `imports:rerun`. **There is no
    scope that reads the ledger, balances, accounts, other households' data or already-posted statements
    unless they are attached as samples, and none that posts, deletes or changes records.**
  - **What the assistant sees**: for a statement in review awaiting a reader, the layout text (words and
    lines with locations) with identifiers **redacted by default** (account and card numbers masked to the
    last four, PAN, Aadhaar, phone numbers and email addresses replaced), because the owner is sending
    statement content to an external assistant under their own authorisation (FR-035). Amounts, dates and
    narrations stay, since the reader needs them. The grant records the redaction level.
  - **Tools** are listed in `contracts/assistant-connector.md`. `validate_reader` is a dry run;
    `submit_reader` applies the acceptance rule of R5.
  - **Audit**: every call writes an audit record with channel `assistant`, the grant, the tool and the
    import id (FR-009c, FR-034).
  - **Prompt injection**: statement text is untrusted data delivered into an assistant's context. The
    mitigation is structural: the connector can do almost nothing (no ledger access, no posting, no
    deletion), every submitted reader must pass the exact gate on real samples, and the only effect of a
    malicious reader is a failed gate.
- **Spike (early task)**: verify the authorisation flow end to end against the owner's assistant (the
  discovery documents, dynamic registration and token refresh) before the connector is built out. The
  MCP authorisation specification is recent and still evolving, so this is checked against the live
  specification and a real client, not assumed. If it fails, the bearer-token fallback ships first and the
  OAuth flow follows.
- **Rationale**: FR-009c asks for "a standard tool interface that the owner's own AI assistant can use".
  MCP is that standard. Reusing the REST API keeps one contract and one set of tests.
- **Alternatives considered**: embedding the MCP server in Django (the SDK is ASGI while the API is
  WSGI, and it would put protocol concerns into the domain process); a bespoke webhook API (not usable
  by an off-the-shelf assistant); giving the assistant a database role (violates Principles VII–VIII and X).

## R10. Email collection: three adapters behind one port

- **Decision**: A `MailboxClient` port with three adapters, chosen by provider:

| Provider | Access | Credential |
|---|---|---|
| Gmail | Gmail REST API, scope `gmail.readonly` | OAuth refresh token |
| Outlook and Microsoft 365 | Microsoft Graph, scope `Mail.Read` | OAuth refresh token |
| Any other (Yahoo, Zoho, work mail, …) | IMAP over TLS | opt-in app-specific password |

  - OAuth uses `authlib`; HTTP uses `httpx`; IMAP uses the standard library. The platform needs its own
    OAuth client registration at each provider; in the first single-household deployment the owner
    supplies the client id and secret through the environment (names only in `.env.example`).
  - **Scope is enforced before any message is fetched**: the owner's sender list, folders or labels, and
    start date become a **server-side query** (Gmail `q`, Graph `$filter`, IMAP `SEARCH FROM … SINCE`), so
    out-of-scope mail is never listed or downloaded (SC-007: 0 read). A second client-side check rejects
    any fetched message whose sender is not in scope.
  - **Collection**: a Celery beat task every 15 minutes (the spec requires at least hourly, and alerts
    must become transactions within an hour, SC-007a), plus "collect now". A `mail_message` ledger
    (provider message id, sender, received time, decision) makes collection idempotent; no subject or body
    is kept outside the vault.
  - **Attachments**: only a recognised statement (type by content, and a reader or alert reader
    detects it) is imported; other attachments are stored only when the mailbox scope says so. An email
    whose statement is in the body is stored as an EML in the vault and read from it (US5 scenario 6).
  - **Secrets**: OAuth refresh tokens and app passwords are wrapped with
    `documents.application.keys.wrap(purpose="mailbox-credential")`, never displayed, and removed on
    disconnect, which also revokes at the provider where an API exists (FR-029, FR-030). A main account
    password is never accepted (the form has no such field).
  - **Failure is visible**: an expired or revoked grant, repeated errors or a changed IMAP certificate set
    the mailbox `needs_reconnect` and raise an alert in the import overview (US5 scenario 4).
- **Known risk (validated in the spike, R18)**: Google applies extra restrictions to the
  `gmail.readonly` scope and to OAuth apps that are not published and verified: apps left in "Testing"
  can have refresh tokens that expire after a few days. A self-hosted household app may therefore need the
  owner's own Google Cloud project published in production, or Gmail's IMAP with an app password instead.
  The design handles both because the failure mode (token revoked or expired) is already the
  `needs_reconnect` state, and because IMAP is a first-class adapter.
- **Rationale**: Principle X and FR-027, FR-030: read-only access, provider flow where one exists,
  least data fetched.
- **Alternatives considered**: forwarding rules to a platform mailbox (changes the owner's mail setup and
  concentrates every statement in one inbox); `google-api-python-client` and `msal` SDKs (larger
  dependencies for three REST calls each); reading everything and filtering locally (violates SC-007).

## R11. Duplicate detection at four levels (FR-014–FR-018)

- **Decision**:
  1. **Document**: the vault's fingerprint de-duplication (F09). The same file yields the same import;
     nothing is read or posted again (US3 scenario 1).
  2. **Statement**: each import stores a **content signature**, the SHA-256 of its canonical lines
     (date, amount, direction, normalised narration, running balance, in order). The same account plus
     the same signature, or every line already imported, means `duplicate` and nothing is posted
     (US3 scenario 2).
  3. **Overlap**: new lines are matched to lines already imported for the account, one to one. With a
     running balance, a line matches on date, amount, direction **and running balance**; without one, on
     date, amount, direction, normalised narration and **occurrence index** (the k-th identical line in
     the statement matches the k-th in the earlier one), so two genuine identical ₹20.00 payments on one
     day are never merged (FR-017, US3 scenario 5). Already-imported lines are excluded from posting.
     The F02 statement is created for the **trimmed period** only: the part not yet covered, with the
     opening balance equal to the earlier statement's closing balance (itself a consistency check, since
     the overlap lines must reproduce it). Overlap on either end is handled; a new statement that spans
     an existing one on both sides, or whose overlap lines do not reproduce the earlier balances, goes to
     review as `overlap_mismatch` (F02 refuses overlapping statement periods, F02 R6, so trimming is
     required, not optional).
  4. **Manual and alert entries**: lines left over are matched to existing entries on the same account
     that no statement line has yet claimed, same amount and direction, **date within 3 days**. A pure
     domain assignment solves it one to one: exact-date and equal-reference candidates score highest,
     and a line with several equal-scored candidates is `ambiguous`. A match to a **manual entry** is
     always a **proposal** the owner confirms (FR-016, FR-018, SC-005); a match to an **alert-based
     entry** is confirmed automatically only when it is the sole candidate, with equal amount, equal
     reference if both have one (FR-029b). On confirmation the existing entry is linked to the line,
     gains a `Verified` status, and **no second entry is posted**.
- **Rationale**: Principle II, "no double counting"; SC-004 (0 duplicate entries) is a property test over
  generated overlaps.
- **Alternatives considered**: matching only on date and amount (merges the two ₹20.00 payments);
  blocking overlaps (the owner does download overlapping statements); fuzzy narration matching to decide
  merges (unexplainable, and spec says nothing is merged silently).

## R12. Review queue, corrections and replacement documents (FR-011, FR-013, FR-031)

- **Decision**:
  - An import in `needs_review` has one or more **review reasons**, each with a detail and the action it
    needs: `password_needed`, `account_needed`, `account_ambiguous`, `format_unrecognised`,
    `reader_needs_fix`, `gate_failed`, `duplicates_to_decide`, `locked_period`, `scanned_uncertain`,
    `overlap_mismatch`, `opening_gap`, `opening_balance_needed`, `lines_outside_period`,
    `alert_account_unknown`. A reason resolves when its condition is cleared and the pipeline re-runs.
  - **Corrections** change staged values only (amount, date, narration, direction, balances), record who,
    what, before and after and why (`extraction_correction`, append-only), and re-run the gate. They never
    touch the original document, and the gate cannot be bypassed (FR-013). A correction to the description
    of a verified statement (US2 scenario 5) is allowed before posting and does not affect the gate.
  - **Missing page or wrong file**: the owner attaches the complete document; it becomes a new import that
    **supersedes** the failed one, keeping the audit trail.
  - **Opening gap** (FR-012): if the statement's opening balance differs from the account's previous
    statement closing balance, the import waits with `opening_gap`, showing the difference, until the
    owner accepts it (recorded) or fixes the cause. For an account with no earlier statement, the owner can
    **set the opening balance from this statement** (F02's existing application function).
  - **Side-by-side view**: the frontend shows the original page (F09's page images) with the selected
    line's stored bounding box outlined, next to the extracted lines.
- **Rationale**: US2 and Principle III; review must be quick to hit SC-002.

## R13. Posting, auto-post and undo (FR-019–FR-023)

- **Decision**:
  - **Posting** is one transaction (R2) that, through new ledger and accounts application functions:
    1. posts one entry per new line, against the matched account, with the counter-account the
       **Uncategorised** category (income for credits, expense for debits), `source_type = document`, a
       `source_ref` carrying document id, page and line (or row) and import id, and status `Verified`
       (reason "statement line"); a card purchase is posted once (Principle II);
    2. writes the UPI reference as an `EntryReference` where parsed;
    3. confirms matched manual and alert entries instead of posting (R11);
    4. creates the F02 statement (`source = import`, the trimmed period), attaches the document, and
       marks every line cleared; F02 marks it reconciled when its rule is met;
    5. links each entry to the document with a vault evidence link and locator (F09 R3), so "jump to the
       exact place in the original" works from any entry (US1 scenario 4, SC-008);
    6. publishes the ledger's `EntriesPosted` event as usual, which triggers F02 transfer matching for the
       new lines in the background (FR-021).
  - **Locked periods** (FR-022): lines dated in a locked F01 period are not posted. The import goes to
    review as `locked_period`, and the owner unlocks the period or posts the missing facts as corrections
    in the open period.
  - **Auto-post** (FR-023): a statement that is `ready` (gate passed, no review reason) posts on its own
    unless the account's `auto_post` setting is off, in which case it waits for one click. Auto-posting is
    **never** used for scanned statements, first statements needing an opening balance, or anything with a
    decision pending. A **"posted today"** list shows each import with its counts and an Undo.
  - **Undo**: reverses every entry of the import in one transaction through F01's reversal (never an edit
    or a delete), sets the import to `undone`, and lets F02's break detection flag the now-unreconciled
    statement; re-running the import after an undo creates a replacement F02 statement that supersedes it.
  - **Throughput** (SC-009, 500 lines in under 1 minute): F01's `transactions.record` is called per line
    inside the one transaction. Its per-entry cost is **measured in the first performance task**; if it is
    above about 80 ms, a batched `ledger.ingestion_port.post_lines` path (one validated bulk insert of
    entries, lines and statuses, with the same deferred balance trigger) replaces it. Either way the
    entries are indistinguishable from F01's.
- **Rationale**: Principles II and V; "posted today with undo" is the owner's choice (spec clarification).
- **Alternatives considered**: bulk SQL that bypasses the ledger application layer (would duplicate
  posting rules, against DRY); per-line transactions (a failure would leave a partial posting).

## R14. Transaction alert emails (FR-029a–c)

- **Decision**:
  - **Alert readers** are declarative definitions of `statement_type = alert` run by the same engine
    over the email text: sender and subject markers, then patterns for amount, direction, account last
    four, date and time, reference and merchant or UPI details. Built-in alert readers cover the eight
    institutions as their samples become available; more are added as reference-data versions or as
    household readers.
  - **Trust**: alerts are an easy thing to forge. An alert is read only if the provider reports the
    message passed sender authentication (Gmail and Graph expose the `Authentication-Results`
    verdict; for IMAP the header is read), and the exact sender address is in the owner's allowlist. The
    resulting entry is `Inferred` and labelled "unconfirmed, from alert", so a forged alert is a
    visible, correctable inference and the statement later flags it as unmatched.
  - **Posting**: the alert email is stored in the vault, a one-line import is created, and one entry is
    posted with source `document`, status `Inferred`, reason "alert", with the UPI fields parsed as for
    statements, linked to the email as evidence. It counts in balances like any other entry (spec US5
    scenario 7). Alerts for an unregistered account wait in review as `alert_account_unknown`.
  - **De-duplication** (FR-029c): an `alert_fingerprint` (account, amount, direction, reference or
    time bucket and merchant) makes repeats and reminders post once.
  - **Reconciliation with the statement** (FR-029b): at statement import, alert entries are matched as
    in R11 level 4. A match confirms the entry (`Verified`, no second entry). If a matched pair differs in
    amount (same reference), the alert entry is **corrected by reversal and re-posting** at the
    statement's figure through F01's correction. An alert entry dated inside a **posted** statement's
    period with no matching line becomes an `alert_discrepancy` for the owner: it was reversed or failed,
    it is on another account, or it is kept; nothing is removed silently (US5 scenario 9).
- **Rationale**: spec clarification (alert emails yes, SMS no) and Principle II (inferred facts are
  marked and later verified or flagged).
- **Alternatives considered**: posting alerts as `Verified` (they are not evidence of the bank's books);
  skipping authentication (a spoofed email could insert fake spending).

## R15. Progress, notification and the overview (FR-032, FR-033)

- **Decision**:
  - The overview (`GET /imports/overview?month=`) is **computed on read** from F02 accounts and coverage
    plus ingestion imports: per account for the month, one of `posted`, `verified`, `in_review` (with the
    reason), `processing`, `missing` (linked to the F02 coverage map). Nothing is stored for it.
  - Imports expose `stage` and `progress` fields; the frontend polls the import while it is processing
    (every 2 seconds) and stops on a terminal state.
  - **Notification**: F10 (reminders and notifications) is not built yet. This feature publishes
    `ImportPosted`, `ImportNeedsReview`, `ImportFailed`, `MailboxNeedsReconnect` and
    `AlertDiscrepancyRaised` domain events (the F02 dispatcher) for F10 to subscribe to, and shows an
    **in-app** badge and toast from the same state. External channels arrive with F10.
- **Rationale**: no second copy of status (Principle I); polling is the simplest thing that satisfies
  "shows progress".
- **Alternatives considered**: server-sent events or WebSockets (an extra moving part for a few seconds
  of waiting); a stored overview table (goes stale).

## R16. Optional AI reading (FR-009g)

- **Decision**: Off by default and per household. When the owner enables it they supply **their own
  provider key** (Anthropic, or any OpenAI-compatible endpoint); it is wrapped with the vault key service,
  never displayed, and revocable. Behind an `AiReader` port with two thin `httpx` adapters.
  - Used **only** for an unknown-format statement with no reader, and **never** instead of a saved reader.
  - The input is the redacted layout text (same redaction as R9). The output is a staged statement and
    lines in the same structure as a reader's result, marked `read_by = ai`.
  - **AI-read results always go to review**, even when the gate passes (they are never auto-posted), and
    must pass the same gate; the owner confirms before posting.
  - Each use is audited and logged (provider, model, token counts, redactions applied) in
    `ai_reading_usage` and shown in settings.
  - It is **a last item in the build order** (it is only a fallback beside the assistant connector).
- **Rationale**: spec clarification Q3: keep AI use low; direct in-platform AI is optional.
- **Alternatives considered**: AI reading as the default for unknown formats (non-deterministic,
  sends content out, against the clarification); shipping provider SDKs (large, and two endpoints do the
  job).

## R17. Security, privacy and tenancy

- **Decision**:
  - **Tenancy**: every table below carries `tenant_id NOT NULL` with RLS (Principle XI); built-in readers
    and narration rules are shared, versioned reference data.
  - **Logging**: no statement text, narration, holder name, account number or email address appears in
    logs; the logging allow-list is extended (FR-036).
  - **Parsing safety**: untrusted documents are read in the worker with the F09 limits (size, page count,
    time) and only through pdfium, `openpyxl`, `xlrd` and the standard library; no external service sees
    content (FR-035) except the owner-authorised assistant (R9) and optional AI reading (R16).
  - **Credentials**: mailbox credentials and the AI key use the vault key-wrapping service; none can be
    read back through any endpoint (contract test, as for F02 and F09). No field accepts a net-banking
    password (FR-030).
  - **Audit**: import, correction, duplicate decision, posting, undo, mapping save, reader save, mailbox
    connect and disconnect, assistant grant and revoke, and every connector tool call (FR-034).

## R18. Test strategy, fixtures and spikes

- **Decision**:
  - **Fixtures** (`tests/fixtures/anonymised/f03/`): for each of the eight formats, the owner supplies
    anonymised reference statements (PDF and spreadsheet where it exists), plus a **golden JSON** of the
    expected statement fields and every line. A checked-in script generates variants: an altered amount,
    a missing page, overlapping periods, a zero-transaction statement, identical same-day payments,
    reversed pairs, ambiguous dates, a scanned copy, a password-protected copy. **Anonymisation check**:
    a CI script (`tests/fixtures/anonymised/check_no_real_data.py`) fails the build on patterns that look
    like real data (long digit runs outside an allow-list, PAN, Aadhaar, real-looking email addresses).
    Real statements are never committed (CLAUDE.md).
  - **Spike 1: reference readers** (blocks the built-in readers). Build the layout model and the engine,
    then one built-in reader per format; the spike passes when all eight reproduce their golden outputs
    with the gate passing. Quirks that the definition language cannot express become reviewed hooks.
  - **Spike 2: connector and mailbox** (blocks the OAuth flow and Gmail). Check the MCP authorisation
    flow with the owner's assistant, and Gmail's refresh-token lifetime with the owner's Google Cloud
    project (R9, R10). Fallbacks are decided above.
  - **Unit** (domain): engine, layout grouping, gate, duplicate matching, overlap trimming, UPI rules,
    redaction, reader schema validation.
  - **Property** (Hypothesis): the gate rejects any single altered amount and accepts every consistent
    generated statement; a chain break is reported at the right line; the 1:1 matching never assigns one
    entry to two lines and never auto-confirms an ambiguous pair; overlap trimming posts the union of two
    overlapping statements exactly once (SC-004); occurrence-index matching never merges identical
    same-day lines; the engine is deterministic (hash of result stable); RE2 patterns never exceed the
    time limit on adversarial inputs; no UPI field is outside its narration text (SC-006).
  - **Integration** (real PostgreSQL, MinIO, the F09 stack, Redis): pipeline stage resumption after a
    killed worker; all-or-nothing posting under injected failure at every step (SC-003); locked periods;
    F02 statement creation and reconciliation; vault links and locators; auto-post and undo; mailbox
    collection against fake Gmail and Graph servers (recorded responses with `respx`) and a GreenMail IMAP
    server in CI, recording exactly which messages were fetched (SC-007).
  - **Contract**: schemathesis against `contracts/openapi.yaml`, plus a schema scan that no response
    carries a credential, token, API key or full account number, and a test that the MCP tool schemas match
    `contracts/assistant-connector.md`.
  - **Isolation**: every endpoint, every connector tool and the mailbox collector across households and
    members (SC-010).
  - **Acceptance**: SC-001 and SC-001a (goldens, determinism, 0 AI calls), SC-002 (a scripted month of
    about 300 transactions over 8 accounts), SC-003–SC-009 on generated and reference data.
  - **Coverage**: 100% line and branch (Principle IX), adapters included.

## R19. Front-end

- **Decision**: Routes: `/imports` (overview, review queue, posted today, upload), `/imports/[id]` (the
  review screen), `/settings/mailboxes`, `/settings/readers` (household readers, versions, samples,
  needs-fix), `/settings/assistant` (grants and activity) and `/settings/ai-reading`. Screens are
  composed from the design-system inventory (Table, Card, Badge, Dialog, Drawer, Combobox, Select, Tabs,
  Alert, Empty State, Skeleton, Toast, Switch, Input, FactStatusBadge, Money). **One new component**, with
  a written reason and every state in the plan (Principle XII): `ReviewSplitView`, the original page
  (F09's `DocumentViewer`, extended with an overlay prop) beside the extracted-lines table, with the
  selected line outlined on the page and selection kept in sync. No inventory component pairs a document
  view with a synchronised table. Everything else is composition: `ImportStatusBadge` (icon plus word),
  `ReviewReasonCard`, `ColumnMapper` (Table plus Selects), `GateResultPanel`, `ConnectorConsent` (the
  owner-facing grant page). All money uses `Money`; unknown amounts show "Unknown".
- **Rationale**: Principle XII and VIII: only the generated client; no parsing in the browser.

## R20. New dependencies, all justified

| Dependency | Why | Licence |
|---|---|---|
| `google-re2` | linear-time regular expressions for untrusted reader patterns (R5) | Apache-2.0 |
| `jsonschema` | validate reader definitions against the published schema (R5) | MIT |
| `httpx` | provider REST calls and AI adapters (R10, R16) | BSD-3 |
| `authlib` | OAuth client flows for Gmail and Microsoft (R10) | BSD-3 |
| `django-oauth-toolkit` | OAuth 2.1 authorisation server for the assistant connector (R9) | BSD-2 |
| `mcp` (official Python SDK) | the connector's MCP adapter service (R9) | MIT |
| `beautifulsoup4` | HTML email body to text (R3) | MIT |
| GreenMail (CI service only) | a real IMAP server for integration tests (R18) | Apache-2.0 |

Already present and reused: `pypdfium2`, `openpyxl`, `xlrd`, `Pillow`, `defusedxml`, `cryptography`,
Celery and Redis, the F09 stack. The frontend gets **no new dependency**.
