# Research: Insurance Manager (F16)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each section gives the decision, the rationale and the alternatives considered. Questions that depend on
the owner or on another feature's plan are in plan.md under **Open questions** (Q1–Q14) and are only
referenced here.

## R1. Module placement and ports

- **Decision**: New module `pfm.insurance` with `domain`, `application`, `infrastructure`, `api`. It uses
  other modules only through ports defined in `insurance.application.ports` and implemented by adapters in
  `insurance.infrastructure`, each calling the other module's public application layer:
  - `LedgerPort` (ledger.application): create a policy asset account, reclassify an entry to the policy
    asset, post claim receivable, settlement and write-back, post maturity or surrender, read an entry.
  - `ObligationsPort` (F10): create or update the premium and renewal obligations, receive match
    candidates, raise alerts (Q1).
  - `DocumentsPort` (F09): link vault documents; `AssetsPort` (F15, Q10); `ReaderPort` (F03, Q11);
    `LoansPort` (F05) and `IncomePort` (F07) for rule-of-thumb inputs; `PeoplePort` (identity).
- **Rationale**: Principle VII. Ports let F16 be built and tested before F10, F15 and F03 exist (stubs),
  and keep module-boundary contracts simple. Feeds back out through application functions the others call:
  `insurance.application.cover_for_asset` (F15), `policy_values` (F07), `premiums_for_tax` (F14),
  `upcoming_premiums` (F11 and F10) and `coverage_summary` (F12 and F18); the full list is in
  [contracts/module-ports.md](contracts/module-ports.md).
- **Alternatives considered**: calling F10 or F15 models directly (breaks Principle VII); publishing only
  events and letting others pull (loses the synchronous checks the lapse alert needs).

## R2. Protected identifiers

- **Decision**: Policy numbers and nominee identifiers (for example an ID document number or phone) use
  `pfm.common.fieldcrypto`: AES-256-GCM, 96-bit nonce, associated data tenant id ‖ row id, `last4` in
  plain text, and a keyed blind index (HMAC-SHA256, per-tenant key) for matching premium notices and
  payments to a policy. Reveal is `POST …/reveal-number` or `…/nominees/{id}/reveal`, which requires recent
  re-authentication (F01 `RequiresRecentReauth`), is limited to the owner, the proposer and a grantee holding
  the right area, is rate-limited to 5 per hour per user, returns `Cache-Control: no-store`, and audits
  `policy_number.revealed` or `nominee_identifier.revealed`.
- **Rationale**: Principle X names policy numbers explicitly; F02 R4 already chose this design, and reuse
  satisfies DRY.
- **Alternatives considered**: storing only the last 4 digits (breaks matching of notices and statements);
  database `pgcrypto` (keys travel to the database); each module with its own copy of the helper (Q9).

## R3. Policy terms, renewals and status

- **Decision**: One `Policy` row per **term**. A renewal creates a new row with `predecessor_id`; the new
  row copies insured persons, nominees, continuity dates, waiting periods and no-claim bonus (editable)
  and gets its own policy number if the insurer changed it. A chain is found by following
  `predecessor_id`; no separate chain table.
  Status is **derived on read** from three inputs: the term dates, the premium state (R4, R5) and the
  append-only `PolicyEvent` log. Stored events: `lapse_confirmed`, `revived`, `matured`, `surrendered`,
  `cancelled`, `free_look_cancelled`, `survival_benefit`, `partial_withdrawal`, `renewed`.
  Derivation order: closed events (matured, surrendered, cancelled, free-look) win; then `lapse_confirmed`
  unless a later `revived`; then unpaid premium past grace → *may have lapsed*; unpaid premium past the due
  date and within grace → *in grace*; otherwise *active*. A term whose end date has passed with no renewal
  and no event shows *expired* (a display state, not a stored one) so a motor policy ending 31-Dec is
  never silently "active".
- **Rationale**: FR-006/007 require the platform to warn but never assume lapse; deriving the interim
  states means they cannot go stale or disagree with the premium data. Policy-per-term keeps renewals with
  new numbers (edge case) and per-year claims and sums insured simple.
- **Alternatives considered**: one policy with term children (extra joins for a rarely different number);
  a stored `status` column kept current by a job (can disagree with payments, breaks Principle I).

## R4. Lapse and renewal evaluation

- **Decision**: A daily Celery task, `evaluate_insurance`, per tenant (idempotent) computes, for each
  premium due, whether it is unmatched on the due date, whether grace ends in 7 days (urgent), and whether
  grace has ended; and for each yearly policy whether renewal reminders at 30 and 7 days (settings, per
  policy overridable) are due. Alerts are raised through `ObligationsPort.raise_alert(type, dedupe_key,
  …)` with the dedupe key `policy_id:due_id:alert_type`, so a re-run or late run never double-sends and a
  matching payment before the run suppresses the alert (SC-001). When a payment is matched the pending
  alerts for that due are cancelled. The 7-days-before-grace-end date is `grace_end − 7 days`; if the grace
  period is shorter than 7 days the urgent alert replaces the grace-period alert for that due.
  Alert types registered with F10: `premium_unmatched`, `lapse_risk_urgent`, `may_have_lapsed`,
  `renewal_30`, `renewal_7`, `stated_value_stale`.
- **Rationale**: Alert timing is a pure function of dates and match state, so it is tested with a fake
  clock (Principle IX) and Hypothesis properties: no alert after match; every unpaid due alerts exactly
  once per type.
- **Alternatives considered**: per-alert Celery ETA tasks (lost on broker problems; hard to cancel);
  database triggers (business rules in the wrong layer).

## R5. Premium schedule and payment matching

- **Decision**: A policy term has a `PremiumSchedule` (amount, frequency, first due date, grace days,
  default payer) and generated `PremiumDue` rows for the term (one per instalment). Each due has an
  `ObligationsPort` obligation id. When F10 reports a candidate match (payee text or blind-indexed policy
  number matches, amount within tolerance, date within window), the owner confirms or the F10 auto-match
  rule applies; insurance then writes a `PremiumPayment` (due id, entry id, amount, payer person, matched by,
  matched at). A due is **paid** when the sum of its payments equals its amount (all instalments for a
  period). The database enforces `premium_payment.entry_id NOT NULL` (except the Declared exception, Q8,
  with its own `declared_outside_records` flag and receipt document), so a premium cannot be paid without a
  matched posting (SC-002). A payment by a family member's account is recorded with `payer_person_id`; if
  the payer is not the owner the premium is excluded from the owner's spending view by F01's
  party-visibility rules, not by a flag here.
  A different renewal premium creates a `PremiumChange` display (old amount, new amount, optional reason)
  computed from the predecessor term's schedule, with the reason stored on the new schedule.
- **Rationale**: Reuses F10's matching rather than inventing a second matcher (Principle VII, DRY). The
  constraint makes the invariant a database fact, not only a code rule.
- **Alternatives considered**: a boolean `is_paid` column set by the owner (violates SC-002); matching by
  amount only (too many false pairs).

## R6. Accounting treatment

- **Decision**: Protection policies (term, health, accident, critical illness, motor, home, gadget,
  travel, employer group — no owner premium) post premiums as spending in category **Insurance › {type}**,
  from the original entry (bank debit categorised by F04). Savings and unit-linked policies (endowment,
  money-back, ULIP) have a **per-policy ledger asset account** created on first save. When a premium is
  matched, insurance calls `LedgerPort.reclassify_to_policy_asset(entry_id, policy_account_id)` using F01's
  existing `reclassification` template (D policy asset / C the expense line), marked Derived and linkable
  by `EntryLink`. The ledger balance of that account is the **cost** (premiums in). Maturity, survival
  benefit and surrender post proceeds as D bank / C policy asset up to the cost, with any excess to income
  category "Insurance maturity gain" and any shortfall to expense category "Surrender charge" (Q3). The
  policy's ledger account is closed through the F01 account lifecycle after the event.
  Stated values never post (R10): the difference between stated value and cost is a computed read model.
- **Rationale**: Reuses F01's reclassification (the same approach as F02 transfer linking) so no new
  posting kinds are needed for premiums; keeps net worth right (assets include policy, spending excludes
  savings premiums) without income distortion from revaluation (FR-012).
- **Alternatives considered**: a dedicated `policy_premium` posting template that creates the entry (the
  premium entry already exists from the bank statement, so reclassification is correct); posting stated-value
  changes to a revaluation account (the platform would then store a balance that the insurer can contradict).

## R7. Waiting periods and continuity

- **Decision**: `PolicyWaitingPeriod` stores `kind` (initial, pre_existing, specific_illness, maternity,
  other), `duration_value`, `duration_unit` (days, months, years), and a `basis` of `policy_start` or
  `continuity_date`. The end date is **computed** in the domain as `start + duration` using calendar
  arithmetic (months and years clamp to the last day of the month), where `start` is the person's
  `continuity_date` (porting) if set, otherwise the policy's original start date. A waiting period is
  *running* when today is before its end. Continuity date is per insured person on `PolicyInsured`.
  On renewal the continuity date is carried unchanged.
- **Rationale**: Dates are facts that must be reproducible (Principle I) and a stored end date could go
  stale if the owner corrects a start date.
- **Alternatives considered**: storing the end date (stale after edits); a single continuity date per
  policy (wrong when only one member was ported).

## R8. Claims and receivables

- **Decision**: `Claim` (policy, person or asset, date of event, kind cashless or reimbursement, claimed
  amount) with append-only `ClaimEvent` rows (`filed`, `queried`, `approved`, `settled`, `rejected`,
  `closed`) carrying amounts and documents. Linked expenses are `ClaimExpenseLink(claim_id, entry_id)`.
  Reimbursement accounting through new ledger templates in `ledger.domain`:
  1. *File*: `claim_receivable` — D `SYS-INSURER-RECEIVABLE` / C the linked expense lines' category, for the
     claimed amount (Derived). Net spending falls by the claimed amount while the claim is outstanding.
  2. *Settle*: the bank credit is classified by F04 as uncategorised income; `claim_settlement`
     reclassifies it — D uncategorised income / C `SYS-INSURER-RECEIVABLE`.
  3. *Disallowed*: `claim_writeback` — D the original expense category / C `SYS-INSURER-RECEIVABLE` for
     claimed − settled, so the shortfall is out-of-pocket spending and the receivable is zero.
  Settlement sums are checked: settled ≤ claimed unless the owner records a reason. A rejected claim writes
  back the whole receivable. **Cashless** claims create no postings; the insurer-paid amount is stored on
  the claim and reduces remaining cover (R9); the owner's own payment is an ordinary entry linked as an
  expense.
- **Rationale**: SC-006 (receivable clears exactly on settlement) and FR-014. Receivables from insurers
  need their own system account because F01's existing receivable account is "from persons".
- **Alternatives considered**: reusing the person receivable with a pseudo-person for the insurer (muddles
  person balances); recording only the net settlement (hides the claimed amount and the deduction).

## R9. Remaining cover in a policy year

- **Decision**: Remaining sum insured for a term = sum insured (plus recorded no-claim bonus, Q6) minus
  the sum of settled and approved-pending amounts of claims in that term, computed on read, never below
  zero, with cashless insurer-paid amounts included. For a floater it is shown at policy level and the
  claimed person is shown on each claim. Sub-limits are shown beside the policy but not enforced.
- **Rationale**: FR-014 asks only that cashless amounts reduce remaining cover. Enforcing insurer rules is
  not knowable from the platform.
- **Alternatives considered**: per-person remaining cover (insurers differ); restoration benefits (not
  modelled, Q6).

## R10. Stated values for savings and unit-linked policies

- **Decision**: `PolicyValue` is append-only: kind (surrender, fund), amount, as-of date, source (annual
  statement, notice, owner entry), document id. The asset value shown anywhere is the value with the latest
  as-of date; none → Unknown, listed for F07; older than 15 months (setting) → Stale flag and a
  `stated_value_stale` alert. The insurer's illustrated maturity benefit is stored on the policy as
  `illustrated_maturity_amount` with `illustrated_maturity_date`, always labelled "insurer's illustration".
  Cost is the ledger balance of the policy account; `difference = stated value − cost` is computed.
  `insurance.application.policy_values(as_of)` gives F07 the latest value on or before a date for net-worth
  history.
- **Rationale**: Principle I (insurer statement is evidence), FR-012 (revaluation is not income), edge case
  of unknown value.
- **Alternatives considered**: projecting fund growth (forbidden by the assumptions); storing a current
  value on the policy (overwrites history).

## R11. Coverage targets and rules of thumb

- **Decision**: `CoverageRule` rows hold the offered rules (cover type, label, basis, min and max multiple
  or amount), seeded per tenant from `rules_of_thumb_v1.json` and editable in settings (FR-016a):
  life 10–15× annual income + outstanding loans; health ₹10–25 lakh per family; critical illness 3× annual
  income. `CoverageTarget` is the owner's chosen target: cover type, scope (person or family), basis
  (`fixed_amount`, `income_multiple`, `income_multiple_plus_loans`), the chosen parameter, a `source`
  (`owner` or `rule_of_thumb`), the rule id and its label, and the `adopted_at`. No target exists until the
  owner adopts or creates it; Q4 records that no multiple is preselected. The computation is a pure domain
  function: target amount from owner inputs (income from `IncomePort`, loans from `LoansPort`), difference
  = target − cover, shown with labels "your target" or "common rule of thumb, adopted by you". Where income
  or loans are Unknown, the target shows Unknown with the missing input named. Coverage text is built from
  fixed templates that contain no product or insurer names; a test scans all strings (SC-004).
- **Rationale**: Principle VI; clarification 2026-11-30.
- **Alternatives considered**: hard-coded rules (violates FR-016a); suggesting an amount to buy (forbidden).

## R12. Coverage view

- **Decision**: A pure domain read model over visible policies. Per person: life cover (term, endowment sum
  assured, group life; savings plans listed separately because their sum assured is not pure protection),
  health base (individual and floater, with the floater's shared sum shown against each insured member),
  top-up and super top-up (with deductible, "applies above ₹X"), employer cover (marked
  employment-dependent), personal accident, critical illness. Not summed across kinds (Q5). Per asset:
  linked active policies, the end date, or "uninsured since {date}" when the latest term has ended without a
  renewal; motor states the legal-requirement fact. People without active health cover are listed
  (FR-017). Policies with unknown sum insured or dates are excluded from totals with a note naming them.
  The household view can be shared with members by owner setting (FR-021).
- **Rationale**: US4; facts only.
- **Alternatives considered**: a single "adequacy score" (that is F12's territory and would imply advice).

## R13. Reading policy documents

- **Decision**: Four document kinds are registered with F03's reader framework: policy schedule, premium
  notice, renewal notice, yearly statement (ULIP or endowment). Built-in deterministic readers cover common
  insurer layouts; assistant-built readers and optional AI reading follow F03 FR-009a–g. `ReaderPort.read`
  returns a typed `PolicySuggestion` payload. Suggestions are stored encrypted in `PolicySuggestion`
  (status pending, confirmed, dismissed) and shown beside the manual form. Confirming creates or updates the
  policy through the same application service as manual entry, so there is one validation path; a premium
  notice only changes the schedule on confirmation (FR-001a). Documents are always stored in the vault. No
  fields are saved from a reader without the owner's confirm action; the audit record notes the document
  and reader. A policy number found in a notice that blind-index-matches an existing policy links the
  suggestion to it (renewal or update).
- **Rationale**: Clarification 2026-11-30; reuse F03's rules rather than duplicate reader policy.
- **Alternatives considered**: auto-saving high-confidence reads (violates the clarification).

## R14. Notifications content

- **Decision**: Alerts go through F10 and its channel rules. The alert text names the insurer and policy
  type and the date; it carries no policy number. Amounts appear only where the user has opted in for the
  channel (Principle X). Each alert links to the policy screen. Insurance does not store delivery state.
- **Rationale**: Principle X notification minimisation.
- **Alternatives considered**: own notification sender (duplicates F10).

## R15. Access control and grants

- **Decision**: One `PolicyAccessResolver` in `insurance.application` computes, for the caller, the set of
  visible policies and, per policy, the visible areas (details, premiums, claims, documents, nominees) and
  write rights. Rules, in order: owner → everything; a member → policies where they are proposer, payer or
  insured, with areas details, premiums, claims-about-themselves, documents, and **never** nominees unless
  they are the proposer; claims about assets they hold; the owner-shared household coverage view; a
  `PolicyAccessGrant` adds exactly the areas it lists, each read or read-write, until expiry or
  revocation. Every query, serializer and export uses the resolver; no endpoint implements its own filter.
  Grants live in `PolicyAccessGrant` plus `PolicyAccessGrantArea`; revocation and expiry are immediate
  because the resolver checks them per request. Entries written through a read-write grant are marked
  `Inferred` (F01 fact status) with the grantee identity; the owner confirms them later. Every grant, view
  of a grant-limited area and change is audited with the person's identity.
  Outside grantees (Q2) are limited **guest members** of the household with a guest role in `identity`: they
  see only granted policies, never the ledger. The nominee area is separate from the details area so a
  grant for "policy details" never reveals nominees.
- **Rationale**: FR-021, FR-022, SC-008; a single resolver stops access rules scattering.
- **Alternatives considered**: row-level security per user (RLS stays at tenant level, as in F01 R7);
  filtering in serializers (easily missed).

## R16. Frontend

- **Decision**: Routes under `/insurance`: list (cover totals by type, who is covered), new, `[id]`
  (details, premiums, waiting periods, claims, documents, history), `renewals`, `coverage`, `claims`,
  `access`, and settings. Components come from the design-system inventory (Table, Card, Badge, Dialog,
  Drawer, Combobox, Tabs, Alert, Empty State, Money, FactStatusBadge, MaskedNumber, ShareEditor). Two new
  components, each with a reason and every state:
  - `CoverageBar`: cover against the owner's target. Text and icon states (no target, below target, at or
    above target, unknown input), never colour alone; the target label always printed.
  - `WaitingPeriodTimeline`: running and ended periods on a date axis with text labels, because a list of
    dates cannot show "ends in 11 months" at a glance. Reuses design tokens only.
  Voice follows DESIGN_RULES.md: "may have lapsed — confirm with the insurer", no urgency theatre.
  Playwright runs axe in light and dark.
- **Rationale**: Principle XII.
- **Alternatives considered**: a bespoke dashboard (adds components with no need).

## R17. Test strategy (additions to F01 R17)

- Test-first for: waiting-period arithmetic (month-end clamp, leap day, ported continuity); status
  derivation; alert scheduling with a fake clock; premium matching and instalments; accounting postings for
  each policy type; claim receivable lifecycle; coverage and target arithmetic against hand-computed
  fixtures from the spec; access resolver per role and grant.
- Hypothesis properties: nominee shares always sum to 100% or the save fails; `PremiumPayment` implies a
  posted entry; no alert fires after a matching payment; remaining cover never negative; a grant never
  reveals an area not listed; revoked or expired grants reveal nothing; reclassification never changes the
  ledger total.
- Integration tests on PostgreSQL: append-only triggers, the `premium_payment` constraint, RLS, encrypted
  columns, the claim postings balance.
- Contract: schemathesis against openapi.yaml, plus a scan that no schema field is a full policy number
  outside the reveal responses and no response string contains product or insurer-suggestion text.
- Acceptance fixture (`tests/fixtures/anonymised/f16/`): the five policies of US1, a lapse scenario, a
  maturity, a reimbursement claim.

## R18. Tax feed

- **Decision**: `insurance.application.premiums_for_tax(fy, person_id=None)` returns each matched
  premium: policy type, insured persons with relationship and age on the first day of the FY, payer, amount,
  date and `section_hint` (`80C`, `80D_self_family`, `80D_parents`, `80D_senior`, or none) from the
  versioned `premium_tax_classes_v1.json`. Preventive check-ups recorded as `PreventiveCheckup(person,
  date, amount, payer, entry_id)` are included as `80D_preventive`. Savings-plan premiums are provided with
  the policy's premium-to-sum-assured ratio so F14 can apply its limits. F14 owns the rules (Q7).
- **Rationale**: FR-018, US7; separate fact supply from computation.
- **Alternatives considered**: computing deductions here (duplicates F14's rule set).

## R19. Settings

- **Decision**: `InsuranceSettings` (per tenant): renewal reminder offsets (default 30 and 7 days), urgent
  alert days before grace end (7), stale-value months (15), premium matching tolerance and window, whether
  the household coverage view is shared with members, and default grace days per policy type (empty until
  the owner sets them; no regulatory default is assumed per the spec).
- **Rationale**: Principle XI; spec assumption about grace periods.
- **Alternatives considered**: constants in code (not editable).
