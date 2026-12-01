# Quickstart: Categorisation & Budgets (F05)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Contract**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md)

A validation guide, not an implementation guide. Each scenario proves one requirement end to end on the
anonymised synthetic month (about 300 lines over 8 accounts) from `tests/fixtures/anonymised/f05/`. No
real statement or name ever enters the repository.

## Prerequisites

- F01 and F02 are implemented (ledger, categories, `AccountVisibility`, accounts and shares).
- F03 supplies parsed UPI details; until it does, the fixture loader writes the same facts through the
  `LineFactsProvider` test adapter (plan, open question Q1).
- Docker Compose services: PostgreSQL 17, Redis, MinIO, API, worker, web.

## Setup

```powershell
docker compose up -d postgres redis minio
cd backend
uv sync
uv run python manage.py migrate
uv run python manage.py load_f05_fixtures --month 2026-10 --months 6 --seed 5
```

`load_f05_fixtures` creates a household with an owner and two members, 8 accounts, six months of posted
entries, an owner rule set, planted recurring payments, a duplicate charge, a new large payee, a doubled
category month and a fee spike. It prints the planted cases and the oracle totals the tests compare to.

Run the feature's test groups with an explicit timeout (constitution v1.7.0; measure a small run first):

```powershell
uv run pytest tests/unit/categorisation tests/unit/budgets tests/unit/insights --timeout=120
uv run pytest tests/property/categorisation tests/property/budgets tests/property/insights --timeout=300
uv run pytest tests/integration/categorisation tests/integration/budgets tests/integration/insights --timeout=600
uv run pytest tests/contract/test_f05_contract.py tests/isolation/test_f05_isolation.py --timeout=300
uv run pytest tests/acceptance/f05 --timeout=600
uv run pytest tests/performance/f05 --timeout=600
```

Frontend:

```powershell
cd frontend
pnpm vitest run --coverage
pnpm playwright test tests/e2e/f05
```

## Scenarios

Each lists the action, the expected outcome and the requirement it proves.

### 1. Automatic categorisation shows its rule (US1; FR-001 to FR-005, SC-001, SC-008)

1. Post the fixture month. Wait for the outbox to drain (`GET /triage/summary` returns `pending` of 0 or
   the `categorise_entries` task reports done).
2. `GET /entries/{id}/categorisation` for a SWIGGY UPI line: category Food delivery, `categorised_by` =
   rule, the owner rule, confidence `high`.
3. A ZEPTO line with no owner rule: the starter rule, confidence `high` (exact payee). Turn starter rules
   off (`PUT /categorisation/settings`): the next ZEPTO line stays uncategorised and is in the triage queue.
4. A line matched by two owner rules of equal specificity and different categories: not applied; both appear
   as suggestions. A line matched by an owner rule and a starter rule: the owner rule decides.
5. An own-account transfer: no income or expense category and no triage item.

Expected: at least 85% of the month's lines are categorised at high confidence once the owner rule set is
loaded (the acceptance report prints the share); every automatic tag carries a rule id and a confidence;
0 posted entries change.

### 2. Triage in under 3 seconds (US2; FR-008 to FR-012, SC-003, SC-004)

1. `GET /triage/summary?month=2026-10` shows the count and total still uncategorised.
2. Playwright drives the keyboard flow on 100 items: `Enter` to accept, type-ahead plus `Enter` to choose,
   `K` to skip, `Z` to undo. The harness records the time from an item appearing to the next item appearing.
3. Select "all from this payee" for 20 lines: `POST /triage/bulk-preview` returns 20 and a token;
   `POST /triage/bulk-apply` categorises them in one action and returns a rule offer.
4. Mark a payment to the owner's own account as a transfer: it leaves the queue and appears in F02 transfer
   matching.

Expected: median decision under 3 s; server decision p95 under 150 ms; the 300-line month finishes in
under 10 minutes of owner time (SC-004); the summary total is included, labelled, in the category totals.

### 3. Learning from a correction (US3; FR-013 to FR-017)

1. Correct APOLLO PHARMACY from Shopping to Medicines (`POST /category-tags`, then the UI calls
   `POST /categorisation/rule-proposals` with the correction). The response is a pending proposal; no rule
   exists yet.
2. Accept it: a rule with origin `learned` exists, linked to the correction. The next import of that payee is
   categorised by it.
3. `POST /categorisation/rules/{id}/apply-preview` lists the lines, the months and any locked-period lines;
   `POST .../apply` with the token adds new tag versions. Change one matching line before applying: the apply
   is refused with `409 impact_changed`.
4. Correct the same payee to two different categories on different days: no rule is created; the proposal
   offers an amount-conditioned rule or a medium-confidence majority rule.
5. Edit, reorder (`PUT /categorisation/rules/order`) and disable a rule: later lines follow, earlier tags are
   unchanged, each change is in the audit.

### 4. Budgets and budget versus actual (US4; FR-018 to FR-025, SC-005)

1. Create monthly budgets (Groceries 12,000.00; Food delivery 4,000.00; Fuel 5,000.00) and an annual
   Insurance premiums budget for FY 2026-27.
2. `GET /budgets/overview` for the month: Groceries shows the oracle's actual, remaining and percent used;
   a parent with child budgets shows the sum; a parent with its own budget shows the unallocated amount;
   unbudgeted and uncategorised spending are separate labelled rows.
3. The annual budget shows year-to-date from 1 April. A refund reduces its category's actual; a card bill
   payment, loan principal and an own-account transfer change nothing.
4. `GET /budgets/{id}/transactions` lists exactly the lines that sum to the actual.
5. `POST /budgets/proposals` with `average_3` returns drafts labelled "Suggestion" and saves nothing;
   `POST /budgets/bulk` saves reviewed drafts.
6. A member creates a personal budget: the actual counts only that member's accounts at their
   responsibility share. A household budget stays hidden from the member until the owner shares it.

Expected: every figure equals the hand-computed oracle to the paisa (100% of cases). Changing a budget
changes no actual.

### 5. Rollover and period-end summary (FR-025a, FR-025b)

1. With the default `never`, `GET /budgets/period-summary` after the month shows the unspent total and the
   two suggestions (goal, invest reminder); neither names a product or moves money.
2. `PUT /budgets/rollover` to `roll_over` for Groceries: the change applies from the next period; the closed
   period keeps `never`. The next month's Groceries `carry_in` equals the previous remaining (negative when
   overspent).

### 6. Budget alerts (US5; FR-026, FR-027)

With a 4,000.00 Food delivery budget, post spending to 3,250.00: one `warn` alert with the figures and days
left. Post to 4,100.00: one `over` alert. Reverse the last payment: the state re-arms; crossing again
alerts again. Turn alerts off for the category: no alert. A back-dated posting into a past month raises
none.

### 7. Recurring payments (US6; FR-028, FR-029, SC-006)

`GET /recurring-proposals` lists the four planted series (Netflix monthly stable, a SIP monthly, rent to a
UPI ID, an electricity bill that varies) with evidence and a next date, and none of the one-off payments to
the same payees. A payee with two occurrences is not proposed. Accept one: an F01 recurring item exists and
the past payments are fulfilled occurrences. Dismiss one: it is not proposed again.

### 8. Unusual spending (US7; FR-030 to FR-032, SC-007)

The planted cases each raise exactly one explained alert: a 15,000.00 payment to a new payee, a duplicate
2,999.00 charge within 24 hours, the doubled Food delivery month, and a new late-payment fee. Normal history
raises fewer than 3 alerts a month. Mark one "expected": the same pattern does not raise it again. A
category with under three months of history raises no "Higher than usual" alert.

### 9. UPI views (US8; FR-033, FR-034)

`GET /upi/summary` for the month: the total equals the sum of all UPI-marked lines; the top 10 payees are
correct; payments to people are totalled apart from merchants; own-account UPI transfers are excluded and
listed under `transfers_excluded`.

### 10. Optional AI and the connector (FR-007, FR-007a, FR-007b)

1. With no key, run the worker with network access blocked: categorisation completes and no outbound call is
   attempted (a test asserts it).
2. Save a test key (`PUT /categorisation/ai-provider`, after re-authentication) against the fake provider
   used in tests: unmatched lines get a `low` suggestion and are never applied; the audit shows counts, not
   text; `GET /categorisation/ai-provider` never returns the key; deleting it stops further calls.
3. With a connector token holding `categorisation.propose`, create a rule proposal: it stays `pending` until
   the owner accepts it, and every connector call appears in the audit with channel `assistant`.

### 11. Isolation and permissions (FR-035, SC-010)

For every endpoint: a user from another household gets 404; a member cannot read or change another member's
personal budget, cannot change household rules, and sees triage, budget actuals, alerts and UPI views only
for accounts they hold or bear.

### 12. Immutability and audit (SC-008)

After a full run, assert: `journal_entry` and `journal_line` rows are unchanged since posting; every category
change on a posted line is a new `category_tag` version with an `audit_record`; no category change posted a
ledger entry.

## Performance and coverage gates

- Rule evaluation under 1 ms per line with 500 rules; 300 lines categorised in under 5 s; budgets overview
  (12 months, 50,000 entries) under 1 s; UPI month view under 500 ms; nightly detectors under 30 s.
  Report the estimate and the actual time of each run.
- 100% line and branch coverage on backend and frontend, adapters included. Merges are blocked below that,
  on a failing test or on any module-boundary violation.

## Done when

All twelve scenarios pass in CI, the OpenAPI diff is clean, the import-linter contracts hold, and the
acceptance report prints SC-001 to SC-010 with their measured values.
