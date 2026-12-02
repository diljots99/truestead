# Module Ports: Credit Cards (F19)

In-process interfaces between `pfm.cards` and other modules (Principle VII). Each is a function in
`pfm.cards.application` taking and returning frozen DTOs (plain dataclasses with `Decimal` money).
Other modules import only `pfm.cards.application`. The HTTP contract is
[openapi.yaml](openapi.yaml).

## Provided by cards

### To F03 statement ingestion (decision OQ-3: F03 has no plan yet; its plan adopts this interface, task T115)

| Function | Purpose | Rules |
|---|---|---|
| `check_summary(account_id, summary: CardSummary) -> SummaryCheck` | Verification gate for a card statement | Pure, no writes. Returns `balanced` or `IdentityFailure(computed_total, difference)`. F03 sends a failing statement to its review queue and posts nothing (FR-002) |
| `record_statement(account_id, summary: CardSummary, document_ref: DocumentRef, posted_entry_ids: list[UUID], holders: list[LineHolder]) -> RecordedStatement` | Store the summary, compare with posted lines, create instalments, classify charge lines, attribute add-on spends, store points | Called by F03 in the same transaction as its posting. Idempotent on the document hash. Returns the mismatch and points flags. Never raises for points or line mismatches; raises only for a failed identity |
| `classify_lines(account_id, lines: list[LineRef]) -> list[ChargeTypeSuggestion]` | Charge type per posted line using `charge_rules_v1` | Pure; unmatched lines return `unclassified` |

`CardSummary` carries the fields of data-model `CardStatement` plus `points` and a list of
`EmiInstalmentLine` (sequence, principal, interest, tax, issuer remaining principal, plan reference
when printed) and `new_conversions`.

### To F05 loan management (read-only)

| Function | Purpose |
|---|---|
| `list_emi_plans(state: EmiState \| None) -> list[EmiPlanDTO]` | Card EMI plans for the loan lists and projections. DTO carries `source = "card"`, remaining principal with its fact status, instalment, rate, tenure and the next expected instalments. F05 never writes them |

### To F10 reminders and F11 forecast

| Function | Purpose |
|---|---|
| `upcoming_dues(as_of: date, horizon_days: int) -> list[BillDueDTO]` | Open bills: card name and last 4, due date, total due, minimum due, applied, remaining, status. Contains no card number beyond last 4 and no merchant data (Principle X) |
| `expected_dues(as_of: date, horizon_days: int) -> list[ExpectedDueDTO]` | Dues expected from the cycle before the statement arrives, always marked `fact_status = inferred` |

Event published (synchronous, `pfm.common.events`): `CardBillRecorded(account_id, statement_id,
due_date, total_due, minimum_due)` and `CardBillStatusChanged(account_id, statement_id, old, new)`
(computed when a payment is linked or unlinked). F10 subscribes.

### To F02 account lifecycle

`CloseBlocker` implementation registered with `pfm.common.close_blockers`:
`blocking_reasons(account_id) -> list[Reason]` returns active EMI plans and EMI principal not yet
billed. F02 refuses to close the card while any reason is returned and shows them.

## Required from other modules (changes the plan asks for)

| From | Need | Reason |
|---|---|---|
| F02 | Publish `AccountRegistered(account_id, type, limit, ...)` synchronous event | Create `CardProfile` and the first limit version (OQ-1) |
| F02 | `set_additional_viewers(account_id, person_ids, reason)` on `accounts.application`, stored as party source `add_on_viewer` | Whole-card visibility for add-on holders (OQ-5) |
| F02 | Publish `TransferLinked` and `TransferUnlinked` synchronous events (account ids, entry ids) | Re-evaluate bill status and publish `CardBillStatusChanged` |
| F02 | Call every registered `CloseBlocker` before closing | EMI closing rule |
| F02 | Read functions: holders and responsibility for a card, matched-transfer status of a payment line | Bill status uses matched payments only |
| F01 | New templates `emi_conversion` and `emi_instalment`; public function to create a child liability account | EMI accounting (R4) |
| F01 | `lines_for_account(account_id, from, to)` and `balance_as_of(account_id, date)` on `ledger.application` (F02 adds the same) | Utilisation, costs |
| F03 | Call `check_summary` and `record_statement` as above | Gate and summary storage |
| F04 | Charge lines carry a category; no F19 dependency on category ids | Charge type is separate |
