# Quickstart: validating Bills, Obligations, Reminders & Subscriptions (F08)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **API**: [contracts/openapi.yaml](contracts/openapi.yaml)
| **Data model**: [data-model.md](data-model.md)

This guide proves F08 works end to end once it is implemented. It lists setup, commands and scenarios
with expected results. It contains no implementation code. Every long command gets an explicit timeout
(constitution: bounded run time); measure a small run first and report estimate against actual.

## Prerequisites

- F01, F02 and the vault are running (see their quickstarts); Docker with Compose v2
- Python 3.13 with `uv`; Node 22 LTS with `pnpm`
- `.env` from `.env.example` with the new variable names only: `TELEGRAM_BOT_TOKEN`, `VAPID_PRIVATE_KEY`,
  `VAPID_PUBLIC_KEY`, `EMAIL_*` (never committed)

## Setup

```powershell
docker compose up -d postgres redis minio mailhog
```

```powershell
cd backend; uv sync; uv run python manage.py migrate; uv run python manage.py seed_dev_household --with-obligations
```

```powershell
cd frontend; pnpm install; pnpm generate:api; pnpm dev
```

`seed_dev_household --with-obligations` adds, with test data only: an HDFC savings account, society
maintenance (₹4,500.00 monthly, 10th), broadband (₹999.00, 12th), a variable electricity bill, half-yearly
property tax, a one-off advance-tax instalment, a ₹32,500.00 autopay EMI, and three subscriptions. Dev
channels use MailHog for email and a fake Telegram and push provider.

## Automated gates (all must pass)

```powershell
cd backend; uv run pytest --cov --cov-branch --cov-fail-under=100
```

```powershell
cd backend; uv run lint-imports; uv run ruff check; uv run mypy .
```

```powershell
cd backend; uv run pytest -m property --hypothesis-profile=nightly
```

```powershell
cd frontend; pnpm test --coverage; pnpm exec playwright test
```

## Scenarios

Run each in the app or via the API. "Clock" means the test clock port, which moves time without waiting.

| # | Scenario | Expected result | Spec |
|---|---|---|---|
| 1 | Open Upcoming with an EMI, two card bills, a recurring electricity bill and two manual bills | All appear with source, amount or "Amount not yet known", due date, status; 30-day total states it excludes unknown amounts; overdue first with days overdue | US1, SC-001 |
| 2 | Filter by property, account, category, responsible member; open Calendar | Only matching items; each calendar day opens its occurrences | US1 AS4–5 |
| 3 | Add monthly maintenance, record one received bill amount, change future amount, skip one, end the series | Only the affected occurrences change; earlier history unchanged; terms history shows versions | US2, FR-004 |
| 4 | Post a ₹999.00 debit to the broadband payee on 11-Nov | Proposal or automatic match (per household setting); status paid; transaction linked. Never paid without it | US3 AS1, SC-002 |
| 5 | Post ₹2,000.00 against ₹4,500.00 | Partly paid with ₹2,500.00 remaining | US3 AS2 |
| 6 | Post one payment that fits two ₹999.00 bills | Nothing matched automatically; owner chooses | US3 AS3 |
| 7 | Reverse a matched payment in F01 | Match voided; status returns to its earlier value | US3 AS6, FR-008 |
| 8 | Try to match an EMI or card-bill occurrence from this feature | Refused with `owned_by_other_feature`; status follows the owning feature | FR-007 |
| 9 | Process the anonymised electricity bill email fixture | Bill stored in the vault, all bill fields captured, occurrence received with exact amount and due date, no typing; an unreadable fixture waits in review | US2 AS6, SC-008a |
| 10 | Record ₹27,000.00 against six months of maintenance; then ₹10,989.00 with a "pay 11, get 1 free" offer on ₹999.00 broadband | Next six occurrences show paid in advance, no reminders, next reminder for the seventh; broadband twelve covered, free month ₹0.00, effective ₹915.75 | US2 AS7–8 |
| 11 | With in-app and email enabled, create an obligation due in 8 days; move Clock to T-7, T-2, T-0, T+1 | Reminders at each point on both channels; none after a payment matched on T-1; one combined message when several are due together | US4, SC-003, SC-004 |
| 12 | Put a reminder inside 22:00–08:00 | Non-in-app delivery waits until 08:00; in-app is immediate | US4 AS6 |
| 13 | New member opens notification settings | In-app on and locked; others off; WhatsApp and SMS show "coming soon" | US5 AS1–2 |
| 14 | Enable Telegram, do not verify, trigger a reminder | Nothing sent. After verification, only the chosen alert types arrive | US5 AS2–3 |
| 15 | Inspect every message template and sampled sent previews | No full account or card number, no PAN, no amount unless opted in, always a link into the app | US5 AS4, SC-006 |
| 16 | Disable a channel with queued deliveries | Queued items cancelled; nothing further sent | US5 AS5, FR-020 |
| 17 | Fake a Telegram outage for three reminders | Email and in-app deliver at once; Telegram retried for up to 6 hours and logged; owner sees "Telegram reminders failing"; paid obligation's retry is cancelled | US6, SC-005 |
| 18 | Autopay EMI of ₹32,500.00 with ₹28,000.00 in the account two days before due | Warning states balance with as-of date, amount due and ₹4,500.00 shortfall; two autopays summed; stale balance noted; sufficient balance sends nothing | US7, SC-007 |
| 19 | Accept detected subscription proposals; post a ₹179.00 renewal against a ₹129.00 price; post a charge after cancellation; omit an expected renewal for 7 days | Yearly total shown; price-change alert; charged-after-cancellation alert; missing-renewal question | US8, SC-008 |
| 20 | Make a member responsible for a bill and let it go overdue | Member gets reminders, owner gets the overdue alert once unless turned off | FR-013a |
| 21 | Assistant proposes an obligation through the connector | Nothing changes until the owner confirms; confirmation is audited | FR-004d |
| 22 | Cross-household and cross-member attempts on every endpoint | All refused or hidden | SC-009, FR-031 |

## Expected outcomes

- 0 obligations shown as paid without an active match; 0 reminders for already-paid items.
- 100% of messages pass the content inspection; a one-channel outage delays no other channel.
- All gates above green, including 100% line and branch coverage and the OpenAPI contract diff.
