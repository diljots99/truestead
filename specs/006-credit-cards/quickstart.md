# Quickstart: Credit Card Management (F19)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Contract**: [contracts/openapi.yaml](contracts/openapi.yaml)

A validation guide, not implementation. Each scenario maps to spec stories and success criteria.
Test data is anonymised and lives in `tests/fixtures/anonymised/f19/`; no real statement, number or
name is ever committed.

## Prerequisites

- F01 and F02 implemented as in their plans (see [plan.md](plan.md) "Dependencies"); the F01 EMI
  templates and the F02 amendments in [contracts/module-ports.md](contracts/module-ports.md) merged.
- F03 parsers for slice, OneCard and SBI Card able to call the F19 ports, or the F19 acceptance
  harness that calls `check_summary` and `record_statement` directly with the golden summaries.
- Docker (PostgreSQL 17 via Testcontainers), Python 3.13, Node 22.

## Setup

```powershell
cd backend
uv sync
uv run python manage.py migrate
uv run python manage.py seed_f19_fixtures --tenant demo
cd ../frontend
npm ci
```

The seed command loads three anonymised cards (limits Rs 1,00,000 and Rs 2,00,000 and one unknown),
statements, payments, one EMI plan and a points chain. It is a test helper, not a feature.

## Run the checks

```powershell
cd backend
uv run pytest tests/unit/cards tests/property/cards tests/integration/cards tests/acceptance/cards --cov=pfm.cards --cov-branch --cov-fail-under=100
uv run pytest tests/contract tests/isolation -k cards
uv run lint-imports
cd ../frontend
npm run test -- cards
npx playwright test cards
```

## Validation scenarios

| # | Scenario | Steps | Expected outcome |
|---|---|---|---|
| 1 | Statement summary and identity (US1, SC-001) | Record the golden OneCard statement (18-Nov-2026, due 07-Dec, total Rs 23,460.00, minimum Rs 1,180.00) through `record_statement` | Card shows the bill with exactly those values, status `due`; it appears in `GET /card-dues` |
| 2 | Identity gate (FR-002) | Change one summary field by Rs 0.01 and call `check_summary` | `IdentityFailure` with the difference; nothing posted; statement in the F03 review queue |
| 3 | Lines versus summary (FR-003) | Post lines whose fees total differs from the summary | A `summary_mismatch` flag with both figures; lines stay posted |
| 4 | Manual bill (US1.4) | `POST /cards/{id}/statements` with dates and totals | Recorded as `source: owner`, status `derived`; tracked like any bill; audit record written |
| 5 | Paid in full on time (US2.1, SC-003) | Payments Rs 10,000.00 on 01-Dec and Rs 13,460.00 on 06-Dec, both matched transfers | Status moves `partly_paid` then `paid_in_full`, `on_time: true` |
| 6 | Minimum only and estimate (US2.2) | Only Rs 1,180.00 paid; card rate 3.75% | After the due date: `minimum_paid`, interest warning, estimate about Rs 835.50 plus GST, labelled estimate; next statement shows actual and difference |
| 7 | Overdue (US2.3) | Pay less than the minimum | `overdue` with the shortfall |
| 8 | Unconfirmed payment (US2.5) | One-sided transfer into Transfer in transit | `payment_not_confirmed`; amount not counted as applied until the pair is linked |
| 9 | Oldest bill first (US2.4) | Payment between two statements with two open bills | Applied to the older bill; property tests show applied never exceeds payment or due |
| 10 | EMI counted once (US3, SC-004, SC-005) | Convert a Rs 60,000.00 purchase to a 12-month EMI at 15%; import three statements with instalments | Spending total unchanged by conversion; interest and GST are card costs; remaining principal after each statement equals the issuer's or a `principal_mismatch` flag; 9 instalments remaining; trial balance stays balanced |
| 11 | Issuer figure wins (US3.5) | Statement prints a different remaining principal | Both figures shown, issuer's `verified`, plan not changed |
| 12 | Pre-closure (US3.6) | Statement bills remaining principal plus foreclosure fee | Plan `completed`, principal zero, fee in costs |
| 13 | Utilisation (US4, SC-007) | Card limit Rs 1,00,000; billed 12,000, unbilled 8,000, EMI 25,000; second card Rs 2,00,000 with 15,000 used | 45% highlighted; overall Rs 60,000 of Rs 3,00,000 = 20%; a card with unknown limit shows `unknown`, is excluded with a note, never 0% |
| 14 | Cost per card (US5, SC-006) | Open FY 2025-26 costs for the fixture | Per-type totals equal the sum of their lines to the paisa; total reproduces the Phase A figure within rounding; unclassified lines listed, not hidden; each figure drills to its lines |
| 15 | Rewards (US6) | Two consecutive statements with points | Chain balances and continues; a broken chain is flagged without blocking posting; points expiring within 60 days highlighted; points never counted as money |
| 16 | Cycle and add-on (US7) | Statement day 18, 20-day period; add-on in the spouse's name | Next dates shown as expected; with no cycle, a proposal needing confirmation; add-on spend tagged to the holder, owed on the primary card; the spouse sees the whole card and the per-holder split |
| 17 | Close refused (edge case) | Close a card with an active EMI plan through F02 | Refused with the plan listed |
| 18 | Security (SC-008, SC-009) | Scan every response, export and log fixture for card numbers, CVV, PIN fields; run isolation tests against every endpoint | None found; every cross-household access refused |

## Done when

- Every scenario above passes against real PostgreSQL.
- 100% line and branch coverage for `pfm.cards`, import-linter contracts pass, schemathesis passes
  against [contracts/openapi.yaml](contracts/openapi.yaml), and Playwright with axe passes in light
  and dark mode.
- The open questions in [plan.md](plan.md) that block tasks (OQ-1, OQ-2, OQ-3, OQ-4) are answered or
  their working assumptions confirmed by the owner.
