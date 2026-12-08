# Slow APIs: what was measured, why, and what was done

Measured with the request profiler (`backend/pfm/common/profiling.py`, `PROFILE_REQUESTS=1`, see
[local-development.md](../local-development.md#profiling-slow-requests)) on a throwaway dev server
(port 8010, database `truestead`, the **sample** database only). The data was generated:
the sample household from `seed_dev_household`, 30,000 synthetic posted entries (`seed_volume`), and
the investment, loan and insurance sample seeds. A request is one call by the signed-in owner; "warm"
is the second call. Times are wall time on a Windows laptop with other work running, so read them as
orders of magnitude, not benchmarks. About 190 GET endpoints (every list and detail route that needs
no path parameter, plus the ones that need a month, year or date) were called.

## Headline

On a sample database almost every endpoint answers in 30 to 150 ms warm. Each request costs a floor
of about 6 to 7 SQL statements (session, user, membership and household lookups), which is fine.
The slow ones fall into four groups:

1. **Reading a year of ledger lines into Python objects** (cash flow, history explanation, goals,
   optimizer, health score): fixed, about 2x faster.
2. **Per-row detail work in a list** (`/entries`): about 10 queries per entry. Not fixed (see below).
3. **First-call costs** that disappear once warm: the OpenAPI schema (0.5 to 2.2 s cold, now cached),
   the first call into a module that imports a lot (about 2 s on first use after a restart), and
   the health history back-fill (13 s once, see below).
4. **Anything that scans the whole ledger in Python** grows with the ledger. 30,000 entries is
   about two years of a busy household; the owner's real database is larger, which is the most likely
   reason for the 11 to 16 s seen on the real data: the same code on more rows.

The 1 GB Python process seen on the owner's machine is **not** the framework: the throwaway server
here sits at about 180 MB after the whole crawl. It is the data (an import or a report holding rows
in memory), which is the same "reads too many rows into Python" cause as group 4.

## Findings

| # | Endpoint | Measured (warm) | Queries | Cause | Status |
|---|----------|-----------------|---------|-------|--------|
| 1 | `GET /api/v1/dashboard/cash-flow` | 866 ms | 13 | `reporting_port.period_totals` built a `JournalLine` + entry + account model per income/expense line (about 23,000 for two years) | **Fixed**: now about 330 ms |
| 2 | `GET /api/v1/dashboard/history/explanation` | 940 ms | 18 | same `period_totals` | **Fixed**: about 400 ms |
| 3 | `GET /api/v1/goals/overview` | 715 ms | 35 | same `period_totals`, called per goal source | **Fixed**: about 310 ms |
| 4 | `GET /api/v1/optimizer/capacity` | 1,117 ms | 95 | same `period_totals`, plus about 90 small queries from the health-score inputs | **Partly fixed**: about 580 ms; the 95 queries remain |
| 5 | `GET /api/v1/optimizer/loan-costs` | 1,078 ms | 96 | as 4 | **Partly fixed**: about 630 ms |
| 6 | `GET /api/v1/health-score` | 600 ms after fix | 80 | many separate per-component queries | Follow-up |
| 7 | `GET /api/v1/entries` | 487 to 561 ms for 50 entries | 507 | N+1: `entry_view` per entry runs about 10 queries (lines, tags, links in both directions, status, status history, note, attachments through the vault, awaiting-counterpart). `page_size=100` takes about 1 s and 1,019 queries | Follow-up (below) |
| 8 | `GET /api/v1/health-score/history` | **13.1 s first call**, 143 ms after | 1,191 first, 105 after | The first request for a household computes and stores a score snapshot for each of the last 12 month-ends (about 100 queries each, 5.9 s of SQL). Later calls only read | Follow-up: compute in the background |
| 9 | `GET /api/v1/schema?format=json` | 0.5 to 2.2 s cold, 180 ms warm | 5 | drf-spectacular walks 631 routes per request | **Fixed**: generated once per process, then served from memory |
| 10 | first call after a restart to some modules (for example `document-vault/expiries`) | about 2 s once | 7 | lazy imports | Not a defect; `runserver` restarts on every save, so each restart shows it once |
| 11 | `GET /api/v1/purchase-candidates` | 150 ms | 110 | N+1 (about 1 query per candidate) | Follow-up, low priority |
| 12 | `GET /api/v1/triage/items` | 270 ms | 18 | 240 ms of SQL on a 30,000-entry ledger: the uncategorised-lines query has no supporting index for the `NOT EXISTS` on tags and reversals | Follow-up: check with `EXPLAIN` on the real size |
| 13 | `GET /api/v1/dashboard` | 130 ms | 24 | small repeated lookups | Fine |

Statuses other than 200 seen during the crawl were all missing-parameter responses (a month, year,
date or `q` is required) or token-only routes (`/assistant/*`, `/reader-schema`), not faults. The
first `GET /api/v1/health-score` after the migrations answered 500 once and 200 on every call after;
that was a cold-database ordering effect on a freshly migrated sample database and did not repeat.
Worth a look if it appears again.

Not measured: statement upload and import processing (they need real files and run through Celery
tasks inline here); the row-level-security cost (the dev server connects as the database owner, which
is exempt from RLS, so these timings exclude the policy check, which adds a cheap equality test per
row on tenant-owned tables); and anything on the real database, which was deliberately not touched.

## Import routes

Measured by the owner on their own database with the request profiler (route-level figures only;
the dev server was under load). Query counts after the fix are from the regression tests on
invented data (`tests/integration/ingestion/test_import_route_queries.py`,
`test_bulk_posting.py`).

| Route | Before | After (query count) | Cause and fix |
|-------|--------|---------------------|---------------|
| `POST /api/v1/imports/<id>/post` | 167 s, 14,761 queries (SQL 9 s) | about 19 per line (was about 80 on a 24-line synthetic statement; about 5x less time); the remaining per-line cost is the ledger entry itself | Every line ran the whole single-entry pipeline: tenant and account lookups, a reference check, a document link with existence checks, three audit records (each a lock, a read of the chain tip and an insert), clearing, and eight subscribers (statement break detection, transfer references, loans, goals, budgets, categorisation, obligations, assets) that each ran queries per entry. Now: lookups are remembered for the post (`pfm/common/memo.py`, `read_scope`), audit records are chained in memory and inserted once (`audit.batch`), the ledger's `EntriesPosted` events are collected and delivered once to subscribers that registered a batch handler, references and document links are bulk-inserted, and clearing reads the existing marks once. |
| `GET /api/v1/imports/posted-today` | 15.7 s, 280 queries | 7 | It loaded every posted import and filtered by date in Python, then ran three queries per import for the summary. Now a date range in SQL, one batched summary, and an index on `(tenant_id, state, posted_at)`. |
| `GET /api/v1/imports` | 15.4 s, 157 queries | 5 | Three queries per import in the page (statement, open review reasons, line count). Now `queries.summaries` reads them for the whole page in three queries. The month filter is a date range on `period_end` (indexable) instead of `EXTRACT(year)`/`EXTRACT(month)`, with an index on `ExtractedStatement(tenant_id, period_end)`. |
| `GET /api/v1/imports/overview` | 20 queries, 2.7 s | 4 regardless of the number of accounts | One imports query per account. Now one query for all accounts and one for the open reasons. |

Not done: `GET /api/v1/documents` (62 queries). Posting still inserts the journal entry, its lines
and its status per line; a single bulk ledger insert would take the query count to a constant, at
the price of a second implementation of `transactions.record` and `posting.post`.

## What was fixed

- **`period_totals` (findings 1 to 5).** `pfm/ledger/application/reporting_port.py` now reads plain
  column tuples (`values_list`) for the income/expense lines and the counter legs instead of model
  instances, so the same result needs no model construction or per-line joins in Python. Behaviour is
  unchanged (the networth, health, reporting and property tests that go through it pass). Measured
  gain on 30,000 entries: cash flow 866 to about 330 ms, explanation 940 to about 400 ms, goals
  715 to about 310 ms, optimizer capacity 1,117 to about 580 ms.
- **OpenAPI schema (finding 9).** `pfm/common/api/schema.py` generates the document once per process,
  per version and language. The schema changes only with the code, and a code change restarts the
  process.

## Follow-ups, in order of value

1. **`/entries` N+1 (finding 7).** Give the list its own batched view: fetch lines, tags, statuses,
   notes and links for the whole page in one query each (`prefetch_related` or `IN` lookups), and
   leave the heavy fields (status history, attachments) to the detail route. Needs a contract
   decision because the list currently returns the same shape as the detail.
2. **Aggregate in SQL, not Python.** `period_totals` still loads every line of the period. The
   pro-rata attribution over counter legs can be done with a grouped query per entry kind, or the
   monthly totals can be kept in a summary table updated when an entry posts. This is what will
   matter most as the real ledger grows.
3. **Health score (findings 4, 5, 6, 8).** Compute month-end snapshots in a Celery task when the month
   closes (and on the first request, in the background) instead of in the request; cut the 80 to 95
   per-component queries by sharing one balance-sheet read between components.
4. **Triage and uncategorised lines (finding 12).** Check the `NOT EXISTS` plan on the real
   database size and add a partial index on `category_tag(line_id)` if it scans.
5. **A shared per-request floor of 6 to 7 queries.** Session, user, membership and household are four
   to five round trips on every call; one joined query would save a few ms per request everywhere.
6. **Import processing.** Profile a real statement import with `PROFILE_CPROFILE=1` on the owner's
   machine; the reader and the extraction run in the request when `CELERY_TASK_ALWAYS_EAGER=1`, which
   can make an upload feel as slow as the whole pipeline.

## Ledger routes

Measured on the owner's real database with the request profiler, then reproduced on invented data
(a throwaway test database, tens of thousands of generated ledger lines: 200 linked pairs, 200
proposals, 200 one-sided transfers, 8,000 spending entries, 2,000 payees, 3 to 4 cards with 12
statements each, 4 loans). The real-data figures are per request; the invented-data figures are the
same route before and after the fix. Times on a laptop with other work running: orders of
magnitude, not benchmarks. Import routes are covered separately.

| Route | Real data, before | Invented data, before | Invented data, after | Cause and fix |
|-------|-------------------|-----------------------|----------------------|---------------|
| `GET /payees` | 343 s, 11,081 queries | 3.1 s, 2,002 queries (2,000 payees) | 3 queries | one alias query per payee; now one `prefetch_related`. The detail route also built the whole list to pick one payee; it now reads that payee |
| `GET /transfer-matches` | 75 s, 151 queries | 79 s, 1,202 queries (200 matches) | 0.07 s, 6 queries | each match loaded every tracked account and read the **whole ledger of both accounts** in Python to find its own entry's line. Now one read per page (accounts, owners, lines, references) |
| `GET /outside-transfers` | 39 s, 21 queries | 3.5 s, 217 queries | 0.09 s, 11 queries | the one-sided search ran twice and read every expense on the accounts; references were read per row. It reads only transfer entries, once, with references in one query |
| `GET /transfer-proposals` | 34 s, 16 queries | 2.5 s, 11 queries | 0.1 s, 11 queries | read every unlinked line on every account to enrich a few proposals, and scanned the list per proposal for competitors. It reads only the proposals' own lines and groups competitors by line |
| `GET /entries` | 23 s, 511 queries | 2.5 s, 2,032 queries (200 entries) | 0.06 s, 14 queries | about 10 queries per entry (lines, tags, links in both directions, status, history, note, vault attachments, awaiting-counterpart). The page is now read at once, and the owner/member filters use `EXISTS` instead of a join plus `DISTINCT` (which sorted the whole table). Output is identical to the detail view (tested) |
| `GET /cards/<id>/utilisation-trend` | 17 to 26 s, 400 queries | about 10 queries per statement | at most 35 queries for 12 statements (asserted) | each statement re-read the card's whole payment history, EMI plans and balance. Those are now read once per card and evaluated per date in memory |
| `GET /card-dues` | slow | 91 queries (3 cards) | 25 queries | one mismatch and one cycle-version query per bill |
| `GET /cards`, `GET /cards/<id>` | slow | 237 and 80 queries | 75 and 26 queries | the owed figure was read twice per card and every bill was rebuilt in full |
| `GET /card-utilisation` | 101 queries | 105 queries (3 cards) | 33 queries | as above |
| `GET /optimizer/capacity`, `/optimizer/loan-costs` | about 30 s, about 277 queries | 254 and 212 queries; 1.65 s and 1.45 s with 120,000 ledger lines | 202 and 160 queries | repeated identical reads (a balance asked for five times, each loan's terms eight times). Inside the request they are read once. **Not finished**, see below |

The "after" numbers for the card list routes still grow with the number of cards (about 8 to 25
queries per card), not with statements or bills.

### What is still open

- **Optimizer.** About 25 queries per loan remain (figures, simulator state, share, reconciliation)
  plus one count of untagged income and expense lines (about 0.45 s at 100,000 lines, a plain scan
  with an anti-join) and about ten grouped balance sums at about 0.1 s each at that size. Next step:
  give the loans module a batched read of "state for these loans" and keep monthly balance
  totals instead of summing the ledger per request.
- **The first optimizer request writes** (the health band table is seeded on first use); harmless,
  but a `GET` should not.
- **Real-data timings are higher than the invented-data timings** for the same query counts: the
  real database is larger, and the profile log shows time in SQL, not in Python, so rerun the
  profiler on the real data after this change to see what is left.
- No index was added: `EXPLAIN` on the invented data showed index scans on every table the fixes
  read (`journal_line_account`, `journal_line_entry`, `category_tag(line_id)`); the cost was the
  number and size of reads, not a missing index.

## How to reproduce

1. Start a database and migrate (`dev.cmd truestead`, or see `docs/local-development.md`).
2. `uv run python manage.py seed_dev_household`, then `seed_volume --tenant <id> --entries 30000`.
3. `PROFILE_REQUESTS=1 PROFILE_SLOW_MS=0 PROFILE_CPROFILE=1 uv run python manage.py runserver 8010`.
4. Call the endpoints; read `truestead-profile.log` in your temp folder.
