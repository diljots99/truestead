# Ports and events F05 needs from other features

**Feature**: [../spec.md](../spec.md) | **Plan**: [../plan.md](../plan.md)

Owner decision 2 Dec 2026: these interfaces are accepted as the plan defaults (plan Q5, Q6, Q8). F05 defines
and uses them with null adapters, so it works before the other features exist. The other features'
plans implement them as written, or propose a change that keeps F05's behaviour.

All money is a decimal string plus ISO 4217 currency; dates are ISO 8601. No port carries a loan number.

## F03 ingestion: reader registry (research R10)

`pfm.ingestion.application.kinds.register(kind)`; F05 registers `loan_soa` (and `repayment_schedule`,
used only when F03 supports PDF schedules).

| Member | Contract |
|---|---|
| `gate(extracted) -> GateResult` | passed/failed with a plain-words reason; F05's gate is opening + disbursals − principal ± capitalised interest ± adjustments = closing |
| `apply(extracted, import_id)` | called only after the gate passes; creates the `LoanSoa` and rows; posts nothing |
| reader-definition schema | the declarative reader format of F03 FR-009a, with this kind's extracted-record shape (period, opening and closing principal, rows of kind `emi`, `disbursal`, `charge`, `rate_change`, `capitalisation`, `adjustment`) |

## F06 investments: gold valuation and rate event (research R17)

- `GoldValuation.value(weight_grams, purity, as_of) -> (value, rate_per_gram, rate_date) | Unknown`
- Event `GoldRatePublished(rate_date, purity_rates)` consumed by F05's alert evaluation.
- F05 publishes the read DTO `pledges.list_active() -> [(loan_id, weight_grams, purity, state)]`, which F06 treats as pledged gold.

## F19 credit cards: card EMI plans (research R23)

`CardEmiSource.list(as_of) -> [CardEmiPlan]` with `plan_id`, `card_name`, `lender`, `remaining_principal`,
`emi`, `remaining_instalments`, `next_due_date`, `status`. Read-only; F05 never writes card EMIs.

## F10 bills and reminders: events F05 publishes

| Event | Payload (no loan number, no amount unless the household opted in) |
|---|---|
| `LoanOverdue` | loan_id, kind, occurrence_date |
| `LoanAlertRaised` | loan_id, alert kind (`ltv_warning`, `ltv_limit`, `target_date`, `commitment_behind`), date |
| interest-due and commitment reminders | loan_id, due_date, lead_days |

## F15 asset register: pending purchases

F05 posts a direct-to-seller disbursal to `SYS-LOAN-PURCHASE-PENDING`. F15 moves the pending amount to the
asset it records (plan Q4).

## F14 tax planner

Reads `pfm.loans.application.tax` (`GET /loans/{id}/tax-summary`); purpose list as in data-model.md `Loan.purpose`.
