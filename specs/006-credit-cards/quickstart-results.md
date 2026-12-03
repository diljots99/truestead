# Quickstart results: Credit Card Management (F19)

**Run on**: 3 Dec 2026, against a real PostgreSQL (embedded server) with the synthetic fixtures in
`tests/fixtures/anonymised/f19/`. Each scenario of [quickstart.md](quickstart.md) is an automated
test; the table says which. No real statement, number or name was used.

| # | Scenario | Result | Test |
|---|---|---|---|
| 1 | Statement summary and identity (US1, SC-001) | Passed | `backend/tests/integration/cards/test_record_statement.py::test_a_clean_statement_is_recorded_and_listed_in_dues` |
| 2 | Identity gate (FR-002) | Passed | `test_record_statement.py::test_identity_failure_stores_nothing`, `backend/tests/property/cards/test_identity.py` |
| 3 | Lines versus summary (FR-003) | Passed | `test_record_statement.py::test_lines_that_disagree_with_the_summary_are_flagged_not_unposted` |
| 4 | Manual bill (US1.4) | Passed | `test_record_statement.py::test_manual_bill_is_derived_audited_and_supersedes` |
| 5 | Paid in full on time (US2.1, SC-003) | Passed | `backend/tests/integration/cards/test_bill_payments.py::test_paid_in_full_on_time_in_two_payments` |
| 6 | Minimum only and estimate (US2.2) | Passed (835.50 interest plus 150.39 GST) | `test_bill_payments.py::test_minimum_only_warns_and_estimates_then_compares_with_the_next_statement` |
| 7 | Overdue (US2.3) | Passed | `test_bill_payments.py::test_below_minimum_is_overdue_and_without_a_rate_there_is_no_estimate` |
| 8 | Unconfirmed payment (US2.5) | Passed | `test_bill_payments.py::test_a_one_sided_payment_is_unconfirmed_until_linked_and_the_change_is_published` |
| 9 | Oldest bill first (US2.4) | Passed | `backend/tests/unit/cards/test_bill_status.py`, `backend/tests/property/cards/test_payment_application.py` |
| 10 | EMI counted once (US3, SC-004, SC-005) | Passed | `backend/tests/integration/cards/test_emi.py::test_instalments_move_principal_back_and_interest_is_a_cost` |
| 11 | Issuer figure wins (US3.5) | Passed | `test_emi.py::test_issuer_remaining_principal_wins_and_the_difference_is_flagged` |
| 12 | Pre-closure (US3.6) | Passed | `test_emi.py::test_pre_closure_completes_the_plan_and_unblocks_closing` |
| 13 | Utilisation (US4, SC-007) | Passed (45%, overall 20%, unknown limit left out) | `backend/tests/integration/cards/test_utilisation.py::test_scenario_13` |
| 14 | Cost per card (US5, SC-006) | Passed against the synthetic FY2025-26 fixture. The Phase A total itself needs the owner's anonymised list (pending work) | `backend/tests/integration/cards/test_costs.py::test_fy_totals_equal_the_independent_fixture_totals` |
| 15 | Rewards (US6) | Passed | `backend/tests/integration/cards/test_rewards_cycle_addons.py` (rewards tests) |
| 16 | Cycle and add-on (US7) | Passed | `test_rewards_cycle_addons.py::test_cycle_proposal_is_not_applied_until_confirmed`, `::test_add_on_holder_sees_the_whole_card_and_edits_only_their_lines` |
| 17 | Close refused (edge case) | Passed | `test_emi.py::test_pre_closure_completes_the_plan_and_unblocks_closing`, `backend/tests/integration/accounts/test_f02_card_ports.py` |
| 18 | Security (SC-008, SC-009) | Passed | `backend/tests/integration/cards/test_security_and_audit.py` |

## Gates

| Gate | Command | Result |
|---|---|---|
| Backend tests for cards | `uv run pytest tests/unit/cards tests/property/cards tests/integration/cards tests/integration/accounts/test_f02_card_ports.py` | Passed |
| Coverage of `pfm.cards` | `... --cov=pfm.cards --cov-branch` | 100% line and branch |
| Module boundaries | `uv run lint-imports ../.importlinter` | 11 contracts kept |
| Types and lint | `uv run mypy pfm config`, `uv run ruff check`, `uv run ruff format --check` | Clean |
| Contract drift | `uv run pytest tests/contract` | Paths and methods match `contracts/openapi.yaml` |
| Frontend | `pnpm test`, `pnpm typecheck`, `pnpm lint` | Cards code 100% covered; typecheck and lint clean |
| Playwright with axe, performance targets, schemathesis response checks | not run | See `docs/pending-work.md` |
