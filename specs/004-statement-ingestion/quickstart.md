# Quickstart: validating Statement & Email Ingestion (F03)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md) | **Connector**: [contracts/assistant-connector.md](contracts/assistant-connector.md)

This guide proves F03 works end to end once it is implemented. It lists the prerequisites, the commands,
and the scenarios with their expected results. It contains no implementation code. All statements,
account numbers, names and mailboxes are anonymised test values from `tests/fixtures/anonymised/f03/`
(CLAUDE.md, "No real financial data").

## Prerequisites

- Everything in the F01, F02 and F09 quickstarts ([../001-ledger-core/quickstart.md](../001-ledger-core/quickstart.md),
  [../002-account-management/quickstart.md](../002-account-management/quickstart.md),
  [../003-document-vault/quickstart.md](../003-document-vault/quickstart.md)).
- F01 posting, corrections and periods, F02 accounts, statements and transfer matching, and the F09
  vault (upload, scanning, locked-file passwords, page rendering) are implemented.
- **The owner's anonymised reference statements** for the eight formats are in
  `tests/fixtures/anonymised/f03/reference/`, each with its golden JSON. Until they exist, the eight
  built-in readers cannot be accepted (SC-001); the synthetic fixtures cover everything else.
- `.env` has the F03 variable names (names only in `.env.example`): `GOOGLE_OAUTH_CLIENT_ID`,
  `GOOGLE_OAUTH_CLIENT_SECRET`, `MS_OAUTH_CLIENT_ID`, `MS_OAUTH_CLIENT_SECRET`, `MAIL_POLL_MINUTES`,
  `ASSISTANT_TOKEN_TTL_MINUTES`, `ASSISTANT_RATE_LIMIT_PER_MINUTE`.

## Setup

```powershell
docker compose up -d postgres redis minio clamav greenmail
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household
```

```powershell
cd backend; uv run python manage.py load_f03_fixtures --sample
```

```powershell
docker compose up -d worker assistant-mcp
```

```powershell
cd frontend; pnpm install; pnpm generate:api; pnpm dev
```

`load_f03_fixtures --sample` registers the eight fixture accounts and uploads nothing, so every scenario
starts by importing. `--month` generates the representative month of about 300 transactions across 8
accounts used by SC-002. GreenMail is a local IMAP and SMTP test server used for the mailbox scenarios.

## Automated gates (all must pass)

Each command is started with an explicit timeout set from an estimate (constitution, Development
Workflow). Measure the small size first, then scale. Report the estimate and the actual time.

```powershell
cd backend; uv run pytest --cov --cov-branch --cov-fail-under=100
```

```powershell
cd backend; uv run lint-imports ../.importlinter; uv run ruff check; uv run mypy .
```

```powershell
cd backend; uv run pytest -m property --hypothesis-profile=nightly tests/property/ingestion
```

```powershell
cd backend; uv run pytest tests/acceptance/ingestion tests/isolation tests/contract
```

```powershell
cd frontend; pnpm lint; pnpm test --coverage; pnpm playwright test imports
```

```powershell
python tests/fixtures/anonymised/check_no_real_data.py
```

## The two spikes (run first; they gate the design)

```powershell
cd backend; uv run python manage.py ingestion_reader_benchmark
```

**Expected**: for each of the eight reference statements, the layout model and the reader reproduce the
golden output (every line, date, amount, direction and balance) and the gate passes. Anything the
definition language cannot express is listed with the reviewed hook it needs (research R5, R18).

The second spike is manual: connect the owner's assistant to the MCP address shown on Settings →
Assistant and complete the consent flow, then confirm token refresh works; connect a Gmail mailbox through
the owner's Google Cloud project and note how long the refresh token lasts. Record both results in
research.md R9 and R10, with the chosen fallback if either fails.

## Scenario 1: import, verify, post (US1, SC-001, SC-008)

1. Upload an anonymised HDFC savings PDF.
2. **Expected**: the original appears in the vault; the format reads "HDFC Bank savings statement (PDF)";
   the account is matched by its number (only `••••1234` is shown, plus the holder name to check); a
   summary shows the line count, opening and closing balances and "verified"; with nothing to decide it
   posts and appears under "Posted today".
3. Open the F02 statement for the month. **Expected**: reconciled, every line cleared, the F02 closing
   balance equals the ledger balance on the end date.
4. Open any posted entry and choose "View in document". **Expected**: the original page opens with the
   line outlined (100% of entries, SC-008). The category is Uncategorised and the status Verified.
5. Upload a statement for an account that is not registered. **Expected**: the import waits with
   "account needed"; creating the account from the prefilled form (institution and masked number) resumes
   it. Nothing was posted before.
6. Switch the account to manual posting and import the next month. **Expected**: it stops at "ready", and
   one click posts it.

## Scenario 2: failed statements post nothing (US2, SC-003)

1. Import a statement with one altered amount. **Expected**: the gate fails and nothing is posted; the
   review shows the break at the right line with the expected and found balances, beside the original
   page.
2. Correct the line with a reason. **Expected**: the correction is recorded (who, before, after, why), the
   gate re-runs and passes, and the statement posts.
3. Import a statement with a page removed. **Expected**: the gate fails and names the gap by date and
   balance; attaching the complete document creates a replacement import that supersedes the first.
4. Kill the worker in the middle of posting (test hook), then restart it. **Expected**: the import is
   `ready` or `needs_review`, and the ledger has **no** entries from it (0 partially posted).
5. Import a statement dated in a locked month. **Expected**: review as "locked period"; nothing is posted.

## Scenario 3: no double counting (US3, SC-004, SC-005)

1. Upload the same file twice. **Expected**: the vault recognises it; nothing is read or posted again.
2. Upload a re-download of the same statement (different file, same contents). **Expected**: marked
   `duplicate`, nothing posted.
3. Import 01–31 Oct, then 15 Oct–14 Nov. **Expected**: lines from 15–31 Oct are recognised as already
   imported; only 01–14 Nov post; the F02 statement covers 1–14 Nov with the earlier statement's closing
   balance as its opening.
4. Enter a ₹450.00 expense by hand on 12 Oct, then import the October statement. **Expected**: the line
   is proposed as the same transaction; confirming links it, marks the entry Verified and posts no second
   entry. Until confirmed, the statement waits.
5. Import a statement with two identical ₹20.00 payments to one payee on one day. **Expected**: both
   post.
6. Create an ambiguous case (two equal candidates). **Expected**: shown as ambiguous; the owner decides;
   nothing is merged silently.

## Scenario 4: the eight formats (US4, SC-001)

For each of HDFC, SBI, ICICI, IDFC FIRST, Union Bank, slice, OneCard and SBI Card, import the reference
statement (PDF and, where it exists, the spreadsheet download). **Expected**: every line, date, amount,
direction and balance equals the golden output; the gate passes. A card statement checks previous balance
plus purchases, fees and interest minus payments equals the total amount due, and a card payment is
proposed as a transfer through F02. Alter a layout marker in a copy of a statement. **Expected**: "format
not recognised or changed", sent to review, nothing posted. Improve the reader and re-run: the new version
is used and recorded; posted statements are not re-read.

## Scenario 5: email collection (US5, SC-007, SC-007a)

1. In Settings → Mailboxes, connect the GreenMail test mailbox over IMAP with an app password. Choose the
   sender `statements@bank.example`, the INBOX folder and a start date.
2. Deliver (a) a statement with a password-protected attachment, (b) an unrelated email, (c) a statement
   in the body only, (d) a transaction alert.
3. Run "collect now". **Expected**: (a) is stored once in the vault, unlocked with the saved password,
   imported and listed; (b) is **never fetched** (the server log of fetched messages does not include it);
   (c) the email itself is stored and read; (d) the alert is stored and posted on the matching account as
   Inferred, "unconfirmed, from alert", UPI details parsed.
4. Import the statement that covers the alert. **Expected**: the alert entry is confirmed (Verified, no
   second entry). Change the statement amount in a copy: the entry is corrected by reversal and re-posting.
   Remove the line: a discrepancy asks the owner what happened; nothing is removed silently.
5. Deliver the same alert twice. **Expected**: one transaction.
6. Revoke the mailbox's credential on the server side and collect. **Expected**: status "needs
   reconnect" and an alert in the overview. Disconnect it: access is revoked and the collected documents
   remain.
7. Deliver an alert from a spoofed sender (failing authentication). **Expected**: not posted, recorded as
   rejected.

## Scenario 6: an unfamiliar spreadsheet (US6)

Upload a CSV from a bank with no reader. **Expected**: the first rows are shown; map date, description,
debit and credit (or a signed amount), balance and reference; choose the date format. With no balances in
the file, enter the opening and closing balances. The preview and gate pass and it posts. Upload a second
file of the same layout for the same account: the saved mapping is applied automatically and shown for
confirmation.

## Scenario 7: UPI narrations (US7, SC-006)

Run the UPI narration samples of the eight formats. **Expected**: payee, VPA, reference, direction and bank
are extracted for at least 98%, with none differing from the narration text; an unparseable narration
keeps its original text and shows "UPI details not recognised". With the same reference on two of the
owner's accounts, F02 proposes the transfer using the reference as strong evidence.

## Scenario 8: a reader from my assistant (US8, SC-001a)

1. Import a statement in an unknown format. **Expected**: in review as "format not recognised".
2. In the owner's assistant (connected through the MCP address), ask it to build a reader for that
   statement. **Expected**: it lists the statement, receives the redacted layout, validates a definition
   (nothing saved), and submits it. The platform saves it as version 1 only if the sample passes the gate
   and reads identically twice; a failing submission returns the failures and saves nothing.
3. Import the same sample twice more. **Expected**: identical results, and the audit shows zero
   assistant or AI calls during the imports.
4. Import a later month that breaks the layout. **Expected**: review, the reader is "needs fix" with that
   statement attached; a fix passes both months and is saved as version 2; version 1 is kept; re-run the
   statement in review.
5. Revoke the grant. **Expected**: the assistant's next call is refused at once; saved readers keep
   working; every tool call appears in the grant's activity.

## Scenario 9: the month at a glance (US9, SC-002)

Import the representative month (about 300 transactions, 8 accounts: five clean, one with a failed gate,
two not yet received). **Expected**: the overview shows exactly five posted, one in review with its
reason, two missing with links to the F02 coverage map; a processing import shows progress and notifies
when it finishes. The scripted run records the owner's steps and time to import, verify and post all the
clean statements (target: under 5 minutes of owner time, SC-002).

## Scenario 10: performance, isolation and privacy (SC-009, SC-010)

- Import a 500-line statement. **Expected**: stored, read, verified and (if clean) posted in under 1
  minute from upload.
- The isolation suite asserts that no endpoint, collector, review item or connector tool returns another
  household's or another member's import, mailbox or reader.
- Search the logs and every API response schema for account numbers, holder names, statement text,
  credentials, tokens and API keys. **Expected**: none (only `last4`).

## Definition of done for this feature

All gates above pass, both spikes are recorded with their fallbacks decided, the eight formats reproduce
their golden outputs, Scenarios 1–10 pass on the fixtures, the F01, F02 and F09 changes listed in plan.md
are in, and the SC-002 scripted month is under 5 minutes.
