# Quickstart: Tax Planner (F14)

Run and validation guide. It proves the feature end to end; it holds no implementation code. See
[data-model.md](data-model.md) for tables, [contracts/openapi.yaml](contracts/openapi.yaml) for
endpoints and [research.md](research.md) for decisions and open questions.

## Prerequisites

- The F01 stack from `specs/001-ledger-core/quickstart.md` is running (PostgreSQL 17, Redis, MinIO).
- F02 (accounts) and F03 (document vault) are installed. The loans, investments, obligations and
  forecast modules are **not** required: the integration tests use fakes for those ports (research
  R5, OQ-3). When they ship the interfaces agreed in the cross-feature amendment, re-run section 6 against
  the real adapters.
- Test data comes only from `tests/fixtures/anonymised/f14/`: a synthetic Form 16, AIS, 26AS and
  challans, and a **synthetic rule set whose numbers are invented**. Never load a real year's
  official figures into the repository as a fixture, and never use real financial documents.

## Setup

1. Apply migrations (they create the tax tables, row-level security, append-only triggers and the
   shared-table publish function).
2. Load the synthetic fixtures with the `tax_load_rule_set` management command, pointing it at the
   fixture file. This submits it as a draft, runs the checks and, in test mode only, records an owner
   approval.
3. Seed a household with two members (one salaried with a home loan, one with interest and
   dividends), using the fixture seed command.

Every run of tests, builds and long commands carries an explicit timeout set from an estimate
(constitution, Bounded run time). Suggested estimates: unit and property tests 5 minutes; integration
and isolation 10 minutes; acceptance 10 minutes. Report estimate and actual.

## Validation scenarios

Each scenario maps to a spec user story and success criterion.

### 1. No approved rule set means no estimate (US8, FR-020)

1. Open the year before any rule set is approved.
2. Expect: the estimate endpoint refuses with problem type `no-approved-rule-set`; the planner says
   why and offers to have the assistant draft one. No figures are shown.

### 2. Draft, check, approve (US8, FR-019a)

1. Submit the synthetic draft. Expect `checked_passed` with every worked example passing and every
   rule id having a source.
2. Submit a copy with one rule's source removed, and another with a deliberately wrong expected
   figure. Expect `checked_failed` for each, naming the rule or example, and approval refused (409).
3. Approve the good draft with re-authentication. Expect a published version, an approval record, an
   audit record, and estimates labelled "rules approved by owner, not CA-verified".
4. Record a CA verification. Expect the label to change to "also CA-verified".

### 3. Both regimes side by side (US1, SC-001, SC-002, SC-005)

1. Open the estimate for the salaried member.
2. Expect: old and new columns with heads, deductions by section, taxable income, tax before rebate,
   rebate, surcharge, cess and total; the lower regime marked with the rupee difference; a section and
   source count on every line; old-only deductions shown "not available" in the new column; the
   estimate label, assessment year and rule-set version visible.
3. Compare against the independent oracle (`tests/oracle/tax/`) for all seeded profiles. Expect
   equality to the rupee in 100% of cases.
4. Time from opening the page to the comparison being visible. Expect under 15 seconds.

### 4. Income gathered from facts, with sources (US2)

1. Seed salary credits, FD interest, dividends, a fund redemption with lots and SGB interest.
2. Expect each head's total to equal the recorded facts, capital gains classified by holding period
   and asset type with lots shown, and owner-entered figures labelled as such.
3. Remove the Form 16. Expect salary built from credits and the owner's gross, labelled provisional.
4. Add company reimbursements. Expect them to be excluded from income; director remuneration is
   counted as salary.

### 5. Deductions and room (US3)

1. Seed EPF, PPF, a life premium and home-loan principal. Expect the section total, the cap at the
   rule-set limit, the excess shown as not deductible, and the remaining room.
2. Add an unclassified premium. Expect it listed as "possibly eligible — confirm" and not counted;
   confirm it into a section and expect the total to change; reject another and expect it to stay
   out.

### 6. Tax paid and advance tax (US4, SC-006)

1. Seed TDS from Form 16, deposit interest and dividends, and one advance-tax payment matched to a
   ledger transaction with a challan in the vault.
2. Expect TDS listed by source and totalled, deduplicated between Form 16 and AIS; paid total, the
   remaining liability (or an expected refund when TDS exceeds the liability); and, when the threshold
   is exceeded, a schedule with due dates, cumulative amounts, paid and shortfall.
3. Create the instalment obligations. Expect 100% of due instalments to appear as obligations with
   reminders (against the fake obligations port in this quickstart) and expect re-running to create
   no duplicates.
4. Skip a past instalment. Expect a shortfall flag and, if the rule set defines one, an interest
   estimate labelled as such.

### 7. AIS reconciliation (US5, SC-004)

1. Import the fixture AIS that has one interest item the platform lacks and one TDS amount that
   differs.
2. Expect both listed (`missing_in_platform` and `differs`, with both amounts and a suggestion), all
   other items `matched`, and any platform items absent from the AIS listed separately.
3. Mark one explained with a note. Expect the match status unchanged, the item explained, and the
   remaining unexplained items included in the pack.
4. Import a password-protected AIS through the vault. Expect the vault's unlock flow, and a file whose
   totals do not tie out (including a household-reader output) to land in `needs_review` with nothing
   used; manual entry of its figures is offered, labelled owner-entered and validated by the same rule.

### 8. What-if (US6)

Recomputation must finish in under 1 s (asserted in a timing test).

1. Add ₹50,000.00 to an 80C-type section with room. Expect the old-regime tax to fall by the amount
   the oracle gives, the new-regime tax unchanged, and a statement of whether the lower regime
   changed.
2. Add an amount beyond the limit. Expect only the part within the limit to have effect and the rest
   listed under "no benefit".
3. Confirm that the base estimate and every table are unchanged afterwards (a contract test snapshots
   row counts and hashes before and after).

### 9. Summary pack (US7, SC-007)

1. Request a pack for the previous year without re-authenticating. Expect 401 `reauthentication_required` (as in F01 and F03).
2. Request with re-authentication. Expect the Excel and PDF in the vault, an audit record, PAN masked
   unless the full-PAN opt-in is set, and every section present (both computations, income by head
   with sources, deductions with documents, capital-gains schedule, taxes paid, AIS reconciliation,
   open questions).
3. Compare the pack's figures with the on-screen estimate. Expect equality in 100% of checks, and
   expect the build to finish in under 1 minute (asserted in the test).

### 10. Reproducibility (US8, SC-003)

1. Save a snapshot. Publish a corrected rule-set version for the same year and approve it.
2. Expect the old snapshot to keep its version and to reproduce identically on re-run; expect a
   "refresh available — what changed" notice; refreshing creates a new snapshot and keeps the old.
3. Run the nightly reproduction check. Expect 100% of stored snapshots to match their
   `result_hash`.

### 11. Isolation and privacy (SC-008, FR-022, FR-023)

1. Run the isolation suites. Expect every tax endpoint to refuse cross-household access, a member to
   be refused another member's estimate, owner entries, AIS items and packs, and the owner to see all.
2. Read PAN and landlord PAN through every response and log. Expect masked values only; the database
   columns are ciphertext.
3. Run the import-linter contracts. Expect `tax` to have no import of network clients, other modules'
   models, or an AI provider.

## Test commands

Names only; the exact invocations live in the repository's tooling once implemented.

| Purpose | Suite |
|---|---|
| Domain and engine | `backend/tests/unit/tax/` |
| Invariants | `backend/tests/property/tax/` |
| Independent oracle | `backend/tests/oracle/tax/` |
| Database, RLS, packs | `backend/tests/integration/tax/` |
| Contract | `backend/tests/contract/` (schemathesis on `contracts/openapi.yaml`) |
| Isolation | `backend/tests/isolation/` |
| Acceptance SC-001–SC-008 | `backend/tests/acceptance/tax/` |
| Frontend | `frontend/tests/unit/`, `frontend/tests/e2e/` (with axe) |

Coverage gate: 100% line and branch on the backend and frontend thresholds at 100.

## Manual acceptance (not automatable)

- **SC-001 CA verification** (recommended, not a release gate, OQ-14): a chartered accountant checks at least one year's worked examples and
  one real-shaped profile against the platform. Record who, when and the version in the hand-over
  notes and as a CA verification on the rule set.
- **Official-source check**: the owner opens the source link beside a few drafted rules before
  approving.
