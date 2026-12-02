# Research: Credit Card Management (F19)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each decision: what was chosen, why, what else was considered. Decisions OQ-n (accepted by the owner 2 Dec 2026) are in
[plan.md](plan.md).

## R1. Module placement and scope

- **Decision**: New module `pfm.cards` with `domain`, `application`, `infrastructure` and `api`
  layers. It owns card profile facts, cycle, limit history, statement summaries, bills (derived),
  EMI plans, charge classification, reward points, add-ons and disputes. The card's money lines stay
  in the ledger. INR cards only (OQ-10).
- **Why**: The constitution lists `cards` as a module. F02 already owns the account and its holders;
  F19 must not edit F02 tables, so it keeps its own.
- **Alternatives**: Putting card terms in `accounts` (F02 plan said "added by F19"; rejected, it would
  make accounts a god module and F19 could not be built or tested apart). Storing bills as ledger
  entries (rejected: a bill is a payable derived from a statement, not a posting).

## R2. Integration with F01 and F02

- **Decision**:
  - Card account and its backing liability ledger account come from F02. F19 never creates a card
    account.
  - F02 publishes an `AccountRegistered` event (synchronous, in-transaction, via `pfm.common.events`).
    F19 creates the `CardProfile` and the first `CardLimitVersion` from it (OQ-1).
  - F19 reads the card's ledger balance and lines only through `ledger.application` (balances,
    lines in range, entry kinds, links) and creates its per-card EMI account through the same layer.
  - F19 reads holders through `accounts.application` (who holds, who bears the card) and uses a new
    accounts port `set_additional_viewers(account_id, person_ids)` for add-on holders (OQ-5).
  - F02 closing a card calls the `CloseBlocker` port (R13).
  - Statement reconciliation (F02 `Statement`/`ClearedMark`) stays F02's. A `CardStatement` carries
    the F02 statement id when one exists; the two checks are separate: F02 proves the ledger
    balance equals the statement closing balance, F19 proves the summary identity.
- **Why**: One-way dependencies (Principle VII) and one home for each fact.
- **Alternatives**: F19 writing straight into F02 `CreditCardDetails` (module-boundary breach).
  F02 owning limit history (more F02 change for a card-only concern).

## R3. Statement summary, identity and line comparison

- **Decision**: `CardStatement` stores the issuer's printed figures: statement date, period start and
  end, due date, opening balance, purchases and debits, `emis_billed`, `interest`, `fees`,
  `taxes`, `payments_credits`, `new_emi_conversions` (memo), total due, minimum due, and optional
  points fields. Domain function `check_identity` computes
  `opening + purchases + emis_billed + interest + fees + taxes - payments_credits` with `Decimal`
  and requires exact equality with `total_due`. Failure returns `IdentityFailure` with the
  computed total and the difference; F03 sends the statement to its review queue and posts nothing.
  After posting, `compare_lines` sums the posted lines by type (purchases, fees, taxes, interest,
  payments) against the summary and records one `SummaryMismatch` flag per type that differs; a
  mismatch flags but does not unpost (FR-003).
  - Negative total due (card in credit) is allowed; a bill with `total_due <= 0` is "nothing due".
  - Owner-entered bills (FR-004) require only statement date, due date, total due and minimum due.
    Other fields are Unknown (null), the identity check is skipped and the bill is marked
    `source = owner`, `Derived`. No lines are posted for it.
  - Re-import of the same document is idempotent by document hash. A corrected statement for the
    same card and statement date supersedes the old row (`superseded_by_id`); old rows are never
    edited.
  - Status: `Verified` when from a document and the identity holds; `Derived` when owner-entered.
- **Why**: Constitution III gate and FR-002; supersede keeps history (Principle II immutability).
- **Decided (OQ-4, accepted 2 Dec 2026)**: (what "EMIs billed" contains per issuer; fixed per parser against its golden file).
- **Alternatives**: Computing the summary from posted lines only (rejected: the gate needs the
  issuer's printed figures to prove the lines). Rejecting any mismatch by blocking posting (rejected:
  FR-003 says flag; only the identity blocks).

## R4. EMI in the ledger: count a purchase once

- **Decision**: Each card with an EMI plan gets a second liability ledger account "<card>: EMI
  principal not yet billed" (created on the first plan, child of the card account in the ledger tree).
  Two new F01 posting templates:
  - `emi_conversion` (when the issuer shows the converted purchase credited): D card liability / C
    EMI principal account, for the converted principal. Not income, not expense.
  - `emi_instalment`: for each billed instalment, D EMI principal account / C card liability for the
    **principal part only**. The interest part, processing fee, foreclosure fee and GST on them are
    posted by F03 as ordinary expense lines (with F04 categories).
  The purchase itself was posted once as an expense (or an asset purchase via F15). Total owed to the
  issuer = card account balance + EMI account balance. When the issuer does not print a conversion
  credit, the plan is memo-only (no ledger move) and utilisation counts its remaining principal
  from the plan (Derived) until instalments post (OQ-2).
  - Pre-closure: the statement bills the remaining principal and foreclosure fee. The principal
    uses the `emi_instalment` template for the remaining amount; the plan state becomes
    `pre_closed` then `completed` when principal reaches zero.
  - No-cost EMI: the interest line and the equal discount credit are posted as printed; the net
    cost figure is their sum.
- **Why**: Satisfies B-002 and FR-012: spending counted once at purchase, interest and fees are
  card costs, principal is never an expense twice, and the card total still ties to the issuer.
- **Alternatives**: One liability account with a memo-only EMI table (rejected: the statement chain
  and F02 reconciliation would then differ from the ledger whenever the issuer credits the
  conversion). Posting conversion as a new expense (rejected: double counting).

## R5. Bill status and payment application

- **Decision**: `CardBill` is not a table; it is a derived read model from `CardStatement`
  (`due_date`, `total_due`, `minimum_due`) and the card account's posted payment lines.
  - Payments are credits on the card liability account from F01 `transfer` entries (kind `transfer`,
    from a tracked account), or recorded credits from an outside payer (R6). A transfer is
    **matched** when F02 has linked both sides (an `EntryLink`); one-sided transfers sitting in
    Transfer in transit are "unconfirmed".
  - Application order: payments are applied to the oldest unpaid bill first, by payment date, in
    pure domain code (`apply_payments`). Payments dated on or before a bill's statement date are
    already inside that statement's `payments_credits` and are not applied again. Each payment
    amount splits across bills; the sum of applications never exceeds the payment or the bill's
    remaining due.
  - Status per bill, evaluated at a given date (default today), in this precedence:
    `nothing_due` (total due <= 0) > `paid_in_full` (applied >= total due) > `overdue` (past due
    date and applied < minimum due) > `minimum_paid` (past due date and minimum <= applied <
    total) > `partly_paid` (applied > 0, not past due) > `due`. Each carries `on_time` (the last
    payment completing it is on or before the due date). An unconfirmed payment on the bill adds
    the flag `payment_not_confirmed`, and the amount is shown separately, never counted as applied.
  - Refunds and reversals credited before the due date are shown as "credits received", not applied
    as payments; the screen states that the issuer shows their effect on the next statement
    (Scenario 6).
  - Interest warning: when `applied < total_due` and the due date has passed (or on the due date),
    show the warning; with a recorded rate also the estimate (R7).
- **Why**: Principle I (status computed, never stored), FR-005/006 and the spec's matched-only rule.
  Determinism makes the property tests simple.
- **Alternatives**: Stored `PaymentApplication` rows (rejected: they go stale when a transfer is
  linked or unlinked and would be a second home for the same fact; Spec's "Payment application"
  entity is therefore a read model, shown on the bill with each payment). An owner override of
  which bill a payment pays (not in scope; revisit if real data needs it).

## R6. Payments from untracked accounts

- **Decision**: A credit on the card from an outside payer is recorded with the payer (a `Person`
  or free-text name) as a `CardOutsidePayment` row linked to the ledger entry and flagged
  `not_own_transfer`. It counts for bill status like a matched payment once the owner confirms
  the entry. The owner picks gift, loan or other: gift and other follow OQ-6 (assumed ledger
  treatments); loan waits on F05.
- **Why**: FR-027 and the F02 rule that only own-account pairs are transfers.
- **Alternatives**: Treating all credits as payments (rejected: wrong for refunds and for the
  no-double-counting rules).

## R7. Interest estimate

- **Decision**: Pure function `estimate_interest(unpaid, monthly_rate, gst_rate)` =
  `unpaid x monthly_rate` rounded half-up to the paisa, plus GST on it rounded the same way;
  unpaid = total due - applied. Example: 22,280.00 x 3.75% = 835.50; with 18% GST 150.39 more
  (the spec example quotes the 835.50 and "plus GST"). Result is `Derived`, labelled "estimate",
  with the rate, method and the caveat that issuers may charge from the transaction date. When the
  next statement is recorded, `actual_vs_estimate` returns actual interest, estimate and difference.
  No rate recorded: warning only.
- **Why**: FR-007a. Simple, explainable, reproducible (Principle VI).
- **Decided (OQ-7, accepted 2 Dec 2026)**: (GST default and per-issuer methods).
- **Alternatives**: Daily-balance simulation (rejected: needs transaction-level rules the issuers do
  not publish consistently; would look more exact than it is).

## R8. Charge classification and cost per card

- **Decision**: `CardLineClassification` (append-only, one current per ledger entry or line) assigns a
  `charge_type` from the FR-020 list plus benefit types `cashback` and `reward_redemption`. Assignment
  uses `charge_rules_v1.json` (issuer-specific description patterns, learned from owner corrections
  like F04) and records `rule_id` and `confidence`; the owner can override. Charge lines with no
  match appear in a "needs a type" list and are counted in an `unclassified` bucket in the cost
  report, never hidden. Cost per card and financial year (April-March, any period allowed) is a
  query over classified lines joined to ledger lines, grouped by type; benefits likewise; net =
  costs - money benefits. Estimated point value (FR-023a) is shown beside, labelled estimate. Each
  figure returns the entry ids it was built from (drill-down).
- **Why**: FR-020/021, SC-006. Classification is separate from F04's category, which answers a
  different question (budgeting vs card cost).
- **Decided (OQ-8, accepted 2 Dec 2026)**: (rule seed from Phase A data).
- **Alternatives**: Reusing F04 categories alone (rejected: forex markup or late fee vs interest
  need exact types that categories do not guarantee). A stored cost total (rejected: Principle I).

## R9. Add-on cards, holders and visibility

- **Decision**: `AddOnCard` (primary card profile, holder person, last 4). A spend on an add-on posts
  to the primary card's liability (F03 posts it; F19 attaches `CardLineHolder` rows from the add-on's
  last 4 shown on the statement line, or by owner assignment). Visibility: add-on holders who are
  household members get the whole card through the F02 `add_on_viewer` party source (OQ-5).
  Write rights: an add-on holder may add notes, mark disputes and set classifications only on lines
  attributed to them; the service checks `CardLineHolder` and audits it. Spends by holder and
  payments by payer per statement are computed from `CardLineHolder` and the payment's source
  account owner.
- **Why**: FR-024/024a/024b, R-060 and the clarification (whole card visible).
- **Alternatives**: Giving add-on holders a share of the card account (rejected: shares express
  legal and economic holding; an add-on is neither).

## R10. Utilisation

- **Decision**: `used = card ledger balance owed + EMI principal account balance (or memo plan
  principal, R4)`; `percent = used / limit` computed in `Decimal`, rounded half-up to 2 places for
  display only; the limit is the `CardLimitVersion` effective on the date computed (history keeps
  the old). Owed split: `billed = sum of remaining due on open bills (R5)`,
  `unbilled = card owed - billed` (shown as credit when negative), `emi_unbilled = EMI principal`.
  Overall = sum used / sum limits across cards with known limits; cards with unknown limit show
  `unknown` and are listed in `excluded` with a note. Trend uses the same functions at each
  statement date (computed from lines up to that date; no snapshots stored). Highlight when
  percent > household threshold (default 30, OQ-9).
- **Why**: FR-016..019, SC-007; computing on read follows Principle I.
- **Alternatives**: Storing a utilisation snapshot per statement (rejected: could drift from the
  ledger after a back-dated posting).

## R11. Billing cycle

- **Decision**: `CardCycleVersion` (effective-dated, append-only): statement day (1-31, clamped to
  month end), due period in days, optional monthly interest rate, GST rate. Next expected statement
  and due dates come from the latest version and are labelled "expected" (`Inferred` if proposed
  and unconfirmed, `Derived` if owner confirmed). A proposal is made from the last two or more
  statements: statement day = the common day-of-month (or the clamped one), due period = median of
  (due date - statement date); proposed only when consistent, never applied without confirmation.
  A statement's own printed due date always wins over the cycle.
- **Why**: FR-009, Scenario 7.1-7.2, and unknowns stay visible.
- **Alternatives**: Auto-applying inferred cycles (rejected: Principle I - never invent values).

## R12. EMI plans and the loan view

- **Decision**: `EmiPlan` records source entry id (if known), principal, annual rate, tenure months,
  instalment, processing fee, start date, `terms_known` flags per field, and state (`active`,
  `pre_closed`, `completed`). The schedule is computed (`Decimal`, reducing balance, instalment =
  P*r/(1-(1+r)^-n) with r = rate/12, rounded half-up to the paisa, last instalment absorbs the
  residue) only when rate and tenure are known; otherwise remaining principal comes from statements
  only (spec edge case). `EmiInstalment` rows (one per billed instalment, append-only) hold the
  statement id, principal, interest and tax parts, ledger line links and `issuer_remaining_principal`
  when printed. Remaining principal shown = issuer figure (`Verified`) if the latest instalment has
  one, else computed (`Derived`). When both exist and differ, an `EmiPrincipalMismatch` flag is
  recorded and the screen shows both; the plan is not adjusted. Pre-closure, completion and
  creation from a statement without a prior record (Verified from the statement) follow the spec.
  F05 reads plans through `cards.application.list_emi_plans()` as read-only DTOs marked
  `source = card`.
- **Why**: FR-011..016 and Assumption "Card EMIs live here".
- **Alternatives**: A shared loan table in F05 (rejected by spec). Using a day-count schedule
  (rejected: issuers publish monthly instalments; the issuer's figure wins anyway).

## R13. Closing a card

- **Decision**: `pfm.common.close_blockers` defines `CloseBlocker` with `blocking_reasons(account_id)`.
  F02's close operation asks every registered blocker; cards registers one that returns the active
  EMI plans (and outstanding unbilled EMI principal). F02 shows the reasons and refuses.
- **Why**: Keeps accounts independent of cards (Principle VII) while meeting the F02 closing rule.
- **Alternatives**: F02 importing cards (cycle). A database trigger (hides a business rule).

## R14. Lifecycle, replaced cards and continuity

- **Decision**: When F02 marks a card `replaced` with a successor, F19 links the successor profile
  (`predecessor_profile_id`), copies the cycle as a new version dated the replacement and carries
  over active EMI plans and the points balance only when the owner confirms the issuer carried them
  (an explicit `carry_over` action; nothing assumed). History queries follow the chain.
- **Why**: Scenario 7.4 says "where the issuer carries them".
- **Alternatives**: Auto-carry (rejected: assumption).

## R15. Frontend

- **Decision**: Screens use inventory components only except one new truestead component:
  `UtilisationBar` (value, limit, threshold marker; states: normal, over threshold with icon and
  "Above 30%" label, unknown with "Limit not recorded", loading, empty). Compositions: `BillStatusBadge`
  (Badge + icon + label for each status; never colour alone), `EmiPlanCard`, `CardCostTable`,
  `PointsChain`. Estimates carry a Badge "Estimate" and the method on open. Mismatch flags use
  Alert with the two figures. Pages: `/cards` (cards, dues, utilisation), `/cards/[id]`
  (latest bill, owed split, EMI, points, add-ons), `/cards/[id]/statements/[statementId]`, `/dues`.
  Empty and error states per DESIGN_RULES.md. No card secrets in any view.
- **Why**: Principle XII and the design system plan's three-new-component budget.
- **Alternatives**: Custom chart for the trend (rejected: use the design-system chart pattern).

## R16. API shape

- **Decision**: Resource-oriented under `/api/v1`: `/cards`, `/cards/{accountId}/cycle`, `/limits`,
  `/statements`, `/bills`, `/emi-plans`, `/utilisation`, `/costs`, `/rewards`, `/add-ons`,
  `/disputes`, `/line-types`, plus household `/card-dues` and `/card-settings`. Statement
  recording by F03 is not an HTTP endpoint (module call, R2); the HTTP surface offers manual bill
  entry only. Creating POSTs take an Idempotency-Key. No delete: supersede, close or resolve.
- **Why**: Principle VIII; F03 posts in-process.
- **Alternatives**: HTTP endpoint for F03 (rejected: needs the same transaction as posting).

## R17. Test strategy (additions to F01 R17 and F02 R17)

- **Decision**:
  - Unit: identity, line comparison, FIFO application, status precedence, interest estimate,
    schedule, utilisation, points chain, cycle inference, charge rules.
  - Property (Hypothesis): any single-field change breaks the identity; applied amounts <= payment
    and <= due; sum applied + unapplied = sum payments; remaining principal never negative and
    non-increasing; utilisation unknown iff limit unknown; points chain detection.
  - Integration (real PostgreSQL): RLS, append-only triggers, EMI templates keep trial balance
    balanced, `CloseBlocker` refusal, `AccountRegistered` handling.
  - Golden files: slice, OneCard, SBI Card summaries (including an EMI statement, OQ-2).
  - Contract, isolation (cross-tenant and add-on), module boundary.
  - Acceptance: the FY2025-26 charge fixture reproduces the Phase A total within rounding (SC-006).
  - Frontend: component tests (UtilisationBar, BillStatusBadge), Playwright with axe for the card
    page and dues list, light and dark.
- **Why**: Principle IX.
