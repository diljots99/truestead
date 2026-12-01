# Quickstart validation (F01 Ledger Core, T105)

Run on 2026-12-01 against PostgreSQL 16.2 (embedded `pgserver`, no Docker available) with
in-memory object storage. **The full stack (Next.js + Django + browser) was not started**, so the
web-app steps were not driven by hand. Each scenario is covered by an automated API-level test.

| # | Scenario | Result | Evidence |
|---|---|---|---|
| 1 | Everyday expense | Pass | `tests/integration/ledger/test_us1_record.py` |
| 2 | Unbalanced journal refused | Pass | `test_us1_record.py`, `test_us7_journal.py` |
| 3 | Uncategorised | Pass | `test_us1_record.py` |
| 4 | Correct by reversal | Pass | `test_us2_corrections.py` |
| 5 | Edits refused (API 409 and database trigger) | Pass | `test_db_invariants.py`, `test_us2_corrections.py` |
| 6 | Recategorise | Pass | `test_us2_corrections.py`, `test_bulk_tags.py` |
| 7 | Card payment is a transfer | Pass | `test_us3_transfers.py` |
| 8 | Split with receivable | Pass | `test_us4_splits.py` |
| 9 | Opening balances | Pass | `test_us5_opening.py` |
| 10 | Recurring rent | Pass | `test_us6_recurring.py` |
| 11 | Attachments | Pass | `test_us8_attachments.py`, `tests/integration/documents/test_documents.py` |
| 12 | Optional locking | Pass | `test_us9_periods.py` |
| 13 | Member access | Pass | `tests/isolation/test_member_access.py` |
| 14 | Tenant isolation | Pass | `tests/isolation/test_cross_tenant.py` (RLS forced, every tenant table) |
| 15 | Idempotency | Pass | `tests/integration/common/test_idempotency.py` |

## Performance check (SC-001, SC-006)

`pytest -m performance` with 50,000 synthetic entries over two years: passed in 23 s. The trial
balance nets to zero at all 25 month-ends, assets + expenses equal liabilities + equity + income on
three dates, and an account's balance with entries returns in under 2 s on three dates.

A first attempt did not finish in 25 minutes. The cause was found and fixed: the database's balance
trigger looked up an entry's lines through two indexes (entry and tenant), and the tenant index
returned every row, so each check scanned the whole ledger. A composite `(tenant_id, entry)` index
on `journal_line` (migration `0009_line_entry_index`) made the check linear.

## Not run

- The Playwright flow `frontend/tests/e2e/ledger.spec.ts` is written but was not run (needs the full
  stack and a seeded development household).
- Object storage against real MinIO (`S3ObjectStore`) was not run.
- Migration reversibility, dependency scanning and the nightly mutation job are CI-only and were not run.
