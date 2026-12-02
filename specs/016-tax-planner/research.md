# Research: Tax Planner (F14)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

No tax figure (slab, rate, limit, date) is stated or assumed in this document. Rule values are data in
a rule set that the owner approves (spec Assumptions).

---

## R1. Where the tax logic lives

- **Decision**: A new `tax` module with a pure-Python `domain` layer (engine, heads, gains, deductions,
  slabs, advance tax, reconciliation, what-if) and thin application, infrastructure and API layers.
- **Rationale**: Principle VII. A deterministic, I/O-free engine is the only way to make SC-001
  (match to the rupee) and SC-003 (reproduce identically) testable and property-testable.
- **Alternatives**: Putting computation in SQL views (rejected: rules and holding-period logic are
  too branchy, and rule sets change); computing in the frontend (rejected by Principle VIII).

## R2. Rule-set representation

- **Decision**: One JSON document per assessment-year version, validated by a JSON Schema
  (`domain/rules/schema.json`). It holds, as data: regimes (slab tables by age band, standard
  deduction, rebate with threshold, cap and marginal-relief rule, surcharge bands with caps,
  cess); deduction sections (limit, group limit, regimes in which allowed, qualifying item kinds,
  age-based variants); exemptions; capital-gains rules as an ordered list with `effective_from`
  / `effective_to`, asset type, holding-period months, rate, exemption amount and set-off
  order; house-property limits; advance-tax schedule (dates, cumulative percentages, threshold,
  interest rule); rounding steps; effective-date rules; and a `sources` array linking every rule
  id to an official URL and a reference note. The document also carries `worked_examples`.
- **Rationale**: FR-019/019a need rules drafted by an assistant, reviewed by a human, versioned and
  reproduced later. Data with a schema can be validated, diffed and hashed. Code cannot be approved
  by a non-engineer.
- **Alternatives**: Python modules per year (rejected, see Complexity Tracking); a general expression
  language in the JSON (rejected: more power than needed, a bigger attack surface; a fixed set of
  rule kinds covers the spec, and a missing kind needs a code change with tests, which is right for
  a new kind of tax rule); YAML (rejected: JSON Schema tooling is simpler and stricter).

## R3. Validation of a drafted rule set

- **Decision**: Three gates before it can be approved: (1) JSON Schema validation, including "every
  rule id has at least one source link"; (2) the platform runs the rule set's `worked_examples`
  (input profile → expected tax per regime) through the engine and requires equality to the rupee
  — the examples must include a case for each rebate boundary, each surcharge band edge, each
  deduction limit, and each capital-gains rule; (3) a rendered diff against the previous version of
  the same or the prior year for the owner to read. The CA is not required.
- **Rationale**: FR-019a: "check against worked examples ... before it can be approved". The engine
  and the examples are authored separately (the assistant drafts examples from the official
  sources, the engine is ours), so agreement is a real cross-check, though examples drawn from the
  same misreading as the rules would pass. That residual risk is why owner review of the diff and
  the optional CA verification exist.
- **Alternatives**: Auto-approval after tests (rejected: Principle VI, the owner approves);
  requiring a CA (rejected by clarification).
- **Residual**: The approval screen must say that passing examples shows internal consistency, not
  legal correctness.

## R4. Rule-set storage and approval

- **Decision**: Two tables. `tax_rule_set_version` is **shared, read-only reference data**: the
  JSON content, assessment year, version number, content hash, publisher, published_at, immutable.
  `tax_rule_set_approval` is **tenant-owned**: which version this household approved, who, when,
  and optional CA verifications (name, date, version, note). Drafts live in a tenant table
  `tax_rule_set_draft` until checked; publishing copies the content into the shared table (by hash,
  idempotent) through a narrow database function, since the application role has no insert on
  shared tables.
- **Rationale**: Constitution XI says tax rule tables are shared reference data versioned
  separately; approval is a household decision (clarification 2026-11-28).
- **Alternatives**: Fully tenant-owned rule sets (simpler, but violates XI's shared reference rule
  and duplicates content per household); fully shared with global approval (rejected: approval is
  per household, and the owner is the approver).
- **Resolved**: OQ-10, owner decision 2 Dec 2026: accept plan default (see Open questions).

## R5. Facts through ports, not copies

- **Decision**: `tax.application.ports` defines read-only ports returning DTOs with source
  references and status: `LedgerFacts` (salary credits, categorised payments, refunds),
  `DepositFacts` (interest credited and accrued, TDS), `LoanFacts` (interest and principal paid in the
  FY, lender certificate figures), `InvestmentFacts` (realised gains with lots and holding periods,
  dividends, EPF/PPF/NPS contributions, SGB interest), `TaxDocuments` (parsed Form 16, AIS, 26AS,
  challans from the vault), `Obligations`, `Forecast`, `PersonDirectory`. Adapters implement them
  against other modules' public interfaces. Tests use fakes.
- **Rationale**: Principle I (one home per fact) and VII (public interfaces only). It also lets the
  engine and the facts assembler be built and tested before modules 007, 009, 008 and 012 are
  planned.
- **Alternatives**: Importing other modules' models (forbidden by VII); replicating facts into tax
  tables (violates I).
- **Resolved**: OQ-3, owner decision 2 Dec 2026: accept plan default (see Open questions).

## R6. Income heads: assembly rules

- **Decision**:
  - *Salary*: from parsed Form 16 (gross, exempt allowances, standard deduction, professional tax,
    TDS), one or several per member (job change: standard deduction once, applied by the rule
    set). Without a Form 16: salary credits plus owner-entered gross, status Inferred and label
    "provisional". Company salary and director remuneration are salary; company reimbursements are
    excluded because the ledger records them as receivables (F01/F02 rule).
  - *House property*: self-occupied interest from the loan facts, capped by the rule set for the old
    regime; let-out rent received from the ledger/property facts; difference with the lender's
    interest certificate is flagged.
  - *Capital gains*: from realised gains with lots; the engine classifies by asset type and holding
    period using the rule set, applies the rule in force on each sale date, sets off losses in the
    order the rule set states and carries forward from the owner-entered prior losses.
  - *Foreign income and assets*: foreign holdings (investments) and foreign-currency accounts (deposits) are listed with the values and dates the rule set's `foreign_reporting` block requires; no tax on foreign income and no foreign tax credit is computed, and the CA flag is raised.
  - *Other sources*: interest on a receipt basis by default or accrual basis if chosen per profile;
    dividends; SGB interest; owner-entered other income. Business income is an owner-entered figure.
  - Every line has a `status` (Verified / Derived / Inferred / Owner-entered) and `source_refs`.
- **Rationale**: Spec FR-005–009 and Principle II.
- **Alternatives**: Taking the Form 16 figures only (rejected: no mid-year view); computing tax
  from ledger categories alone (rejected: loses exemptions and certificate cross-checks).

## R7. Deductions and "possibly eligible"

- **Decision**: Qualifying kinds are defined in the rule set (`qualifying_kinds` per section, e.g.
  provident-fund contribution, insurance premium of kind health, home-loan principal). Ports mark
  items with a kind when the source module knows it (EPF/PPF/ELSS from investments, loan principal
  from loans). Items the system cannot classify (a premium payment without a policy type) are listed
  as `possibly_eligible`; the owner's decision (confirm into a section, or reject) is stored in
  `DeductionClassification`, keyed by the source reference, append-only, and applies only to the
  year. The engine caps each section, applies group limits and regime availability from the rule
  set, and returns allowed, excess and room.
- **Rationale**: FR-010, FR-011; Principle IV (visible review queue, not hidden totals).
- **Alternatives**: Auto-confirm on a category match (rejected: wrong deductions lower tax silently);
  tax-owned copies of payments (rejected: Principle I).

## R8. Estimate: live view versus saved snapshot

- **Decision**: The default estimate is computed on read from current facts (cheap, always
  fresh). The owner can save a snapshot, which stores a frozen `inputs` JSON, the rule-set version
  id and content hash, the engine version and the `result` JSON. Re-running the engine on `inputs`
  with that rule-set version must reproduce `result` exactly; a nightly check does this for every
  snapshot. A newer rule-set version shows a "refresh available — what changed" notice and a
  refresh creates a **new** snapshot; the old one stays.
- **Rationale**: SC-003, FR-019, FR-020. The engine version is stored because a bug fix in the engine
  would otherwise silently change old results; the reproduction check uses the stored engine
  version's behaviour via regression fixtures (an engine change that alters any stored snapshot
  fails CI until a deliberate migration note is added).
- **Alternatives**: Storing every live computation (rejected: noise and cost); only live with no
  snapshots (rejected: cannot prove past estimates).
- **Resolved**: OQ-7, owner decision 2 Dec 2026: accept plan default (see Open questions).

## R9. Per-person assessment and clubbing

- **Decision**: One `TaxProfile` per Person; computations are per person on the legal-share view
  that the other modules expose (`legal_share`, never `economic_share`). Joint items with unknown
  shares are listed as "needs confirmation" and excluded until shares are known. Clubbing is only
  flagged: a rule `clubbing.py` looks for assets whose legal holder is a spouse or minor member and
  whose funder (economic-responsibility share) is another member, then adds a "for your CA" item.
- **Rationale**: FR-004, edge cases; Principle I (tracking independent of ownership, with separate
  views).
- **Alternatives**: Computing clubbing (out of scope).
- **Resolved**: OQ-5, owner decision 2 Dec 2026: accept plan default (see Open questions).

## R10. TDS and tax payments

- **Decision**: TDS comes from parsed Form 16 / AIS / 26AS and from deposit and investment facts,
  listed by source and deduplicated by (deductor, section, date, amount) so Form 16 and AIS do not
  double count. Advance-tax and self-assessment payments are ledger transactions classified as tax
  payments by the owner (or by a rule) and optionally linked to a challan document; they count as
  paid only when a ledger transaction exists. `TaxPayment` stores only the classification and the
  challan link, not the amount (the amount is the ledger line).
- **Rationale**: FR-013; Principle II; SC-006 (paid only by matching).
- **Alternatives**: Storing payment amounts in tax (rejected: duplicate fact).

## R11. Advance-tax schedule and obligations

- **Decision**: The schedule is derived from the rule set (dates, cumulative percentages,
  threshold) and the estimate's liability net of TDS, and shown when the threshold is exceeded.
  Each instalment is registered with the obligations module as an expected obligation (type
  `tax_advance`, due date, expected amount, source reference to the tax schedule), idempotently by
  (person, year, instalment). Amounts are updated when the estimate changes; the obligation is
  marked paid only by that module's matching. An interest estimate is shown only if the rule set
  defines an interest rule, labelled estimate.
- **Rationale**: FR-014, SC-006; Principle VI.
- **Alternatives**: Creating reminders inside tax (rejected: Principle I, one obligation home).
- **Resolved**: OQ-6, owner decision 2 Dec 2026: accept plan default (see Open questions).

## R12. Test strategy for numeric correctness

- **Decision**: Build an independent oracle: a test-only module written from the worked examples
  in plain, slow arithmetic, with no code shared with `domain/`. Hypothesis checks: tax is
  non-decreasing in taxable income within a regime (excluding documented rebate cliffs handled by
  marginal relief), adding a deduction never raises old-regime tax, new-regime tax is unaffected by
  old-only items, what-if changes nothing persisted, determinism (same input → same output,
  including key order), and idempotence of snapshot reproduction. Verification by a chartered
  accountant for at least one year (SC-001) is a manual acceptance step recorded in the feature's
  hand-over notes, not an automated test.
- **Rationale**: SC-001 and SC-003; Principle IX.
- **Alternatives**: Using only golden files (rejected: they encode the engine's own output).
- **Note**: Test fixtures use an **invented** rule set with made-up numbers so no real year's rates are
  copied into the repository as authoritative.

## R13. Frontend

- **Decision**: App Router pages under `/tax` with year and person switchers; the comparison is the
  landing view (SC-005). Every figure is a `LineWithSection` that shows the section name and opens a
  drill-down. All money arrives as decimal strings from the API. The what-if panel posts hypothetical
  items and shows the deltas the API returns; no arithmetic in the browser. The estimate label is a
  component that cannot be omitted from any view that shows tax. New components are only those that
  have no equivalent in the inventory.
- **Component check** (against `design-system/components.md`): Table, Card, Badge, Alert, Dialog, Money,
  FactStatusBadge and MaskedNumber exist; no progress or meter exists. New: `RegimeComparison` (row
  alignment across two regimes with "not available" cells and one difference banner) and
  `DeductionRoomBar` (limit, used, room with a text equivalent). Everything else is a composition.
- **Rationale**: Principles VIII, XII, V.
- **Alternatives**: A spreadsheet-style editor for what-if (rejected: arithmetic in the client).

## R14. Pack generation

- **Decision**: A Celery task builds the Excel (`openpyxl`) and PDF (`reportlab`) from the
  saved or live estimate through one `PackModel` DTO, so both files hold the same figures. PAN is
  masked unless the owner opts in at request time (re-auth required for the request). The files are
  stored in the vault as a new document linked to the person and year; an audit record is
  written; download uses the vault's short-lived tokens.
- **Rationale**: FR-018, SC-007; Principle X.
- **Alternatives**: Generating on the fly per download (rejected: audit needs a stored artifact);
  HTML-to-PDF (rejected: heavier dependency than needed).

## R16. Document readers and the tie-out rule (FR-015a)

- **Decision**: Tax does not own the reader framework. It owns the *output contract*: parsed-document
  DTOs in `tax.domain.documents` for Form 16 (Part A and B), salary slip, tax challan, AIS and 26AS,
  and one tie-out validator (the document's own totals must tie out before anything is used; otherwise
  the import is `needs_review` and nothing is counted). Built-in readers (standard Form 16, AIS, 26AS,
  challan), household readers (employer-specific Form 16, salary slips, challans: created and fixed by
  the owner's assistant through the connector, deterministic, versioned, saved only when totals tie
  out) and the optional AI reader (the owner's own key, results must tie out and be reviewed) all emit
  those DTOs through F03's framework in statement ingestion (004). Manual entry of the same figures is
  always available in tax and goes through the same validator, labelled owner-entered. The tax module
  never holds the AI key and makes no AI call (plan threat table).
- **Rationale**: F03 FR-009a–g already defines the reader rules; duplicating them would break Principle
  VII (one home per rule). A single DTO and tie-out rule keeps tax testable with fakes.
- **Alternatives**: Readers inside tax (duplicates F03); trusting readers without tie-out (violates
  Principle III).
- **Resolved**: OQ-1, owner decision 2 Dec 2026: accept plan default (see Open questions).

## R15. AIS / 26AS reconciliation

- **Decision**: The reader (built-in per F03 rules) produces `AisItem` DTOs (information category,
  source/deductor, period, amount reported, TDS if any). The reconciler matches each item to
  platform facts by category, counterparty, period and amount with the rule that sole
  equal-amount matches link automatically and everything else is "differs" or "missing" with
  suggestions of where to look. Platform items absent from AIS are listed separately. Owner can
  mark a mismatch explained with a note (append-only). Unexplained mismatches go in the pack.
- **Rationale**: FR-015, FR-016, SC-004.
- **Alternatives**: Auto-correcting platform facts from AIS (rejected: Principle II; corrections go
  through normal flows).

---

## Open questions

All fourteen were resolved by the owner on 2 Dec 2026 by accepting the plan default shown in each row. None is open.

| # | Question | Resolution |
|---|---|---|
| OQ-1 | Do the Form 16, AIS and 26AS built-in readers belong to statement ingestion (004, which owns the F03 reader framework) or to tax? | Resolved. Owner decision 2 Dec 2026: accept plan default. Ingestion owns the framework and the readers; tax defines the DTOs they must emit and ships golden-file tests for them |
| OQ-2 | What exactly is "the connector" through which the assistant drafts a rule set? | Resolved. Owner decision 2 Dec 2026: accept plan default. An authenticated owner-scope API endpoint (`POST /tax/rule-set-drafts`) that accepts a rule-set JSON; the connector is just a client of it |
| OQ-3 | Interfaces of loans (007), investments (009), obligations (008) and forecast (012) are not planned yet | Resolved. Owner decision 2 Dec 2026: accept plan default. Ports in `tax.application.ports` define what tax needs; those plans must provide them or the adapters change |
| OQ-4 | HRA, 80GG, perquisites, leave travel and other salary exemptions: in v1 or flagged for the CA? Spec lists "rent paid without HRA" only as an edge case | Resolved. Owner decision 2 Dec 2026: accept plan default. The rule set can express them as exemption rules with owner-entered inputs; v1 engine supports only exemptions that take a Form 16 figure or an owner-entered figure, no formula-driven HRA |
| OQ-5 | Default for unknown shares on joint items | Resolved. Owner decision 2 Dec 2026: accept plan default. Excluded and shown as "needs confirmation" until the owner confirms shares |
| OQ-6 | Interest estimate on late advance tax: v1 or later? | Resolved. Owner decision 2 Dec 2026: accept plan default. Implemented as a rule kind; shown only when the rule set defines it |
| OQ-7 | Snapshot policy: manual only, or also automatic at 31 March and on filing deadlines? | Resolved. Owner decision 2 Dec 2026: accept plan default. Manual save plus a prompt at year end; no silent snapshots |
| OQ-8 | Can non-owner members export their own pack or see others' estimates? | Resolved. Owner decision 2 Dec 2026: accept plan default. A member sees and exports only their own estimate; the owner sees all |
| OQ-9 | Which years can be estimated? Spec says "current and previous" | Resolved. Owner decision 2 Dec 2026: accept plan default. Any year with an owner-approved rule set; the UI offers the current and previous year first |
| OQ-10 | Who publishes rule-set content into the shared table in single-tenant mode? | Resolved. Owner decision 2 Dec 2026: accept plan default. The same service the owner approves through, running under a dedicated database role; revisited for SaaS |
| OQ-11 | Loss carry-forward across years: owner-entered only (spec), but may the platform carry forward from its own saved prior-year snapshot? | Resolved. Owner decision 2 Dec 2026: accept plan default. Owner-entered only; offer "use last year's computed carry-forward" as a suggestion the owner confirms |
| OQ-12 | Residency status other than resident individual and HUF/AOP: flagged only | Resolved. Owner decision 2 Dec 2026: accept plan default. Non-resident or other status → no estimate, shows "flagged for your CA" |
| OQ-13 | Does the new-regime default / opt-out choice need to be stored per person (as a filing election)? | Resolved. Owner decision 2 Dec 2026: accept plan default. Not stored; both regimes are always shown; the choice itself is not an action the platform takes |
| OQ-14 | Spec SC-001 requires verification of at least one year by a chartered accountant, while the 2026-11-28 clarification says CA verification is optional because the CA may never use the software. Is the CA check a release gate for SC-001 or a recommendation? | Resolved. Owner decision 2 Dec 2026: accept plan default. Treated as a manual acceptance step recorded in the hand-over notes; SC-001's automated part (oracle equality) is built regardless; no release gate is assumed |
