# Research: Financial Health Score (F013)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each decision follows the format Decision / Rationale / Alternatives considered. F01's decisions
(`specs/001-ledger-core/research.md`) and F02's still apply: versions, tooling, tenancy, audit,
idempotency, fact status, dates and the frontend stack are not repeated here. Open owner questions
(Q1–Q15) are in [plan.md](plan.md).

## R1. Module placement and feature numbering

- **Decision**: A new `pfm.health` module owns score settings, snapshots and the scoring domain. The
  spec's feature codes (F05, F06, F07, F08, F16, F19, F20) are catalogue numbers; the repository's
  directories number differently. The plan maps them in its dependency table and uses directory
  numbers (Q1).
- **Rationale**: Principle VII wants one bounded context per capability. Scoring has its own
  settings, history and rules and reads other modules' facts; it does not belong in the dashboard
  module, which would then own another feature's settings.
- **Alternatives considered**: putting the score inside the net worth dashboard module (couples two
  features' lifecycles; the dashboard would import loans, cards and insurance for a tile); a
  generic `reporting` module (too vague, and `011` reports must be able to read the score).

## R2. Reading inputs: ports, not queries

- **Decision**: `pfm.health.application.ports` declares one narrow interface per input group, each
  returning plain DTOs for `(scope, basis, as_of)`:
  - `CashFlowPort.monthly(scope, basis, months)`: income and expenses per completed month, with
    categorised-share and uncategorised amount (dashboard, `010`, rule FR-014a for income);
  - `LiquidityPort.tiers(scope, basis, as_of)`: immediately available and accessible-with-notice
    totals, with pledged gold excluded from available money (`010`);
  - `AssetPort.totals(scope, basis, as_of)`: total assets, investments at market value (retirement
    schemes and gold included), and asset types not yet covered (`010` and `009`);
  - `DebtPort.emis(scope, basis, months, as_of)`: monthly EMIs from loans (`007`) and card EMIs
    (`006`), each with a known/unknown flag and excluding card revolving balances;
  - `EssentialSpendPort.average(scope, basis, as_of, months=6)` (`005`);
  - `FreshnessPort.stale_accounts(scope, as_of, days=35)` (`002`, reconciliation freshness);
  - optional: `CardUtilisationPort` (`006`), `InsurancePort` (`018`), `CreditScorePort` (`020`),
    `GoalsPort` (`014`).
  Each adapter lives in `health.infrastructure.adapters`, calls only the provider's `application`
  layer, and is the only code that knows the provider exists. A provider that is not built yet is
  bound to a stub returning `Unknown(reason="not available yet")`.
- **Rationale**: Keeps the dependency one-way (health → providers), satisfies import-linter, allows
  complete testing with fakes now, and keeps "one home per fact" (Principle I). Returning aggregates
  keeps the current-score path under 1 s.
- **Alternatives considered**: querying other modules' tables (forbidden); recomputing income and
  tiers inside health (duplicates the dashboard's rules and risks drift); events pushing values into
  health (stored copies of facts, contrary to Principle I).

## R3. Band mapping

- **Decision**: A band set is an ordered list of points `(threshold, score)` with strictly increasing
  thresholds. The score for metric `m` is clamped to the first or last point's score outside the
  range and linearly interpolated between neighbouring points, in `Decimal`, with no rounding until
  display. At a threshold exactly, the point's own score applies (so "the higher band applies" on a
  boundary, as the spec asks). Direction (higher-is-better or lower-is-better) follows from the
  point scores: validation requires scores to be monotonic non-decreasing for higher-is-better
  components and non-increasing in the metric for debt and utilisation (Q12). Default bands are the
  FR-004 table, held as versioned domain constants.
- **Rationale**: One generic function covers all eight components (DRY), proves the spec's worked
  numbers (savings 25% → 87.5; debt 27.3% → 81.8; liquidity 3.2445 months → 63.3), and is easy to
  property-test.
- **Alternatives considered**: step functions per band (loses the spec's interpolation); per-component
  custom formulas (duplicated logic, harder to edit bands).

## R4. Metrics and windows

- **Decision**:
  - **Savings rate** = Σ(income − expenses) ÷ Σ(income) over the last 3 completed months (sum over
    sum, not mean of monthly rates, so a bonus month does not distort). Negative values stay negative
    in the metric and score 0 (the first point's score clamps).
  - **Debt-service ratio** = Σ(EMIs due) ÷ Σ(income) over the same 3 months (Q4). No EMIs: 0%.
  - **Liquidity months** = (available now + accessible with notice) ÷ (essential spending 6-month
    average + current monthly EMIs). If no categories are marked essential, all expense categories are
    used and the component says so.
  - **Investment share** = investments at market value ÷ total assets (both at the as-of date).
  - **Credit utilisation** = overall card utilisation (`006`); **Insurance cover** = average of life
    share and per-person health shares, each capped for scoring by the band, unknown without targets
    (Q6); **Credit score** = latest bureau score with report date, flagged when older than 12 months
    (Q10); **Goal progress** = goals on track or ahead ÷ active goals (Q11).
  - Windows end at the last completed month before the as-of date; the current month is labelled
    month-to-date and shows its window (Q3). All amounts INR.
- **Rationale**: Matches FR-001–FR-003 and the edge cases; the sum-over-sum average is stable and
  reproducible; showing the window honours Principle VI.
- **Alternatives considered**: mean of monthly ratios (a zero-income month makes it undefined); using
  the partial current month (misleading early in the month).

## R5. Unknown, not applicable, partial and absent

- **Decision**: A component result is one of `known`, `unknown` (with a reason code and plain
  sentence), or `known` plus a `stale` flag naming accounts. The domain type for a component score
  is `Decimal | None`; there is no code path that substitutes zero. Reason codes include:
  `no_income`, `no_investment_valuations`, `loan_emi_unknown`, `no_targets_set`, `no_credit_report`,
  `no_active_goals`, `provider_not_available`, `no_assets`. Zero income makes savings and debt
  unknown (not applicable), as the spec requires. Overall: known weight = Σ weights of known
  components; if < 50% no score; otherwise score = Σ(score × weight) ÷ known weight, labelled partial
  when known weight < 100% with the percentage. A component with a zero weight is neither counted as
  known nor unknown. Stale components are scored but labelled.
- **Rationale**: FR-007, FR-008 and SC-002. Checked against the spec: scores 87.5, 81.8 and 63.3 at
  25% each with investments unknown give 77.5, displayed 78, "partial, 75% of weight known".
- **Alternatives considered**: carrying forward the last known value (hides the gap, breaks
  Principle I); scoring unknown as the band minimum (explicitly forbidden).

## R6. Change explanation that sums exactly

- **Decision**: For months `a` and `b`, each component's contribution is `score × effective weight`
  (effective weight = weight ÷ known weight). The delta per component is `contribution_b −
  contribution_a` (an unknown or newly known component contributes 0 on its unknown side and the
  explanation says so). The displayed score change is `round(score_b) − round(score_a)` (an integer).
  The unrounded component deltas are allocated to that integer using the F01 largest-remainder
  allocator (`pfm.common.allocation`), so the parts sum exactly to the displayed change (SC-004).
  Each part carries its main input changes: the two or three inputs with the largest absolute
  change, as `(label, before, after, unit)`, taken from the two snapshots' input rows. A weights or
  bands change between months is shown as its own line ("settings changed") when the owner views
  history with settings in force at the time, because it alters contributions without any input
  change.
- **Rationale**: Meets FR-013 with no unexplained remainder. Reusing the allocator avoids a second
  rounding rule (Principle VII, DRY).
- **Alternatives considered**: showing unrounded fractional parts (fail "sums exactly" on screen);
  absorbing the remainder in a "other" line (hides the rule).

## R7. Settings: append-only versions

- **Decision**: Weights and band points are stored as a **settings version** (a header row plus one
  row per component and one row per band point), never updated. Saving creates version n+1 with
  `effective_from` = now, after validating weights sum to exactly 100.00 and band validity. "Reset to
  defaults" creates a new version that copies the code defaults. The first version is created lazily
  from defaults, so no seed migration is tenant-specific. Each save writes an audit record with the
  before and after. The API takes `If-Match` with the current version number to avoid lost updates.
- **Rationale**: FR-010, FR-011 and FR-014 need "the settings in force at the time" and "current
  settings" to be answerable and reproducible; immutable versions make both trivial and auditable.
- **Alternatives considered**: a mutable settings row plus a change log (reconstructing past settings
  is error-prone); storing settings as a JSON blob on every snapshot only (cannot list or compare
  versions).

## R8. Snapshots, reproducibility and changed facts

- **Decision**: A snapshot persists, for `(tenant, scope, basis, as_of, settings_version)`: the score,
  completeness, and one row per component with its inputs. Inputs are stored in a child table with
  `NUMERIC` values, source and as-of date (point-in-time evidence, not live balances). A **facts
  hash** (SHA-256 over the ordered normalised input rows and the two windows' month list) is stored.
  Recomputing a past date with the same version re-reads the ports and compares hashes: equal means
  identical results (SC-003); different means the result is returned fresh with `facts_changed =
  true` and the list of inputs that differ, never silently overwriting the stored snapshot (FR-014).
  Month-to-date scores are computed on read and never persisted; a changed past month is flagged and
  returned fresh, never stored over or beside the original (plan Q14).
  The month-end job persists snapshots for household and each member on the responsibility basis
  (Q8) the first night after month-end; other combinations persist on first view. A "current
  settings" history view recomputes from the stored input rows under the new version without
  re-reading the ports, so it is fast and deterministic.
- **Rationale**: The ledger is append-only but back-dated postings and corrections change past
  months legitimately; the hash separates "same facts, same answer" from "facts changed". Storing
  inputs makes history and explanations cheap and independent of provider uptime.
- **Alternatives considered**: always recomputing from live ports (slow, and cannot tell a changed
  fact from a bug); storing only the final score (no explanation, no reweighting).

## R9. Gap to the next band: facts only

- **Decision**: For a known component with metric `m` below the top score, the next band point is the
  nearest point whose score is higher than the current score in the improving direction. The gap is
  the arithmetic change in the input that reaches the threshold, holding the other inputs fixed:
  - Savings: `(t − m) × income` more net savings a month, over the window average;
  - Debt: `(m − t) × income` lower monthly EMIs;
  - Liquidity: `t × monthly essential costs − available money` more available money;
  - Investments: `t × total assets − investments` more in investments with total assets unchanged
    (Q13: the statement says "with total assets unchanged");
  - Utilisation: balance lower by `(m − t) × total limit`; Insurance: cover higher by
    `(t − m) × target`; Credit score: `t − m` points; Goals: number of additional goals on track.
  Text comes from fixed templates ("Liquidity reaches 6 months with ₹3,00,690.00 more in available
  money"). Templates contain no imperative or product words, and a test scans every template and
  every generated string against a deny-list (SC-006, Principle VI). Bands are inclusive at their
  threshold, so at exactly a threshold the next point above is used.
- **Rationale**: Worked check: 6 × 1,09,115 − 3,54,000 = ₹3,00,690; debt to the 20% band at ₹1,80,000
  income is EMIs of ₹36,000, a fall of ₹13,115, both as in the spec.
- **Alternatives considered**: suggesting which loan to prepay (advice; out of scope and covered by
  the EMI optimiser); free-form generated text (cannot prove "no suggestion").

## R10. Stale inputs

- **Decision**: `FreshnessPort.stale_accounts` returns accounts in scope that have gone more than 35
  days without reconciliation (from `002`'s statement events), with the last reconciled date. A
  component is stale if any account contributing to its inputs is stale; the result names the
  accounts. Staleness never changes the score; it labels it (FR-009).
- **Rationale**: Principle II: show how current a figure is rather than hide or adjust it.
- **Alternatives considered**: penalising stale components (invents a rule not in the spec).

## R11. Scope and ownership basis

- **Decision**: The API takes `scope` (`household` or a member id) and `basis` (`responsibility`,
  default, or `legal`), exactly as the dashboard does, and resolves visibility through the
  dashboard's rules (members see only their own scope, `010` FR-011a). Health does not implement its
  own sharing logic; it calls the ports with the resolved scope and refuses (403) what the caller may
  not see. Items held in someone else's name appear in input rows with a `held_by_other` marker taken
  from the port.
- **Rationale**: One definition of "mine" (Principle I) and no divergence between dashboard and score.
- **Alternatives considered**: a separate score permission model (duplicates and drifts).

## R12. Frontend

- **Decision**: Screens: overview (gauge, weakest component first, completeness, component cards,
  guidance label), component detail (inputs, band curve with current point, gap statement, drill-down
  links to dashboard and ledger), history (line chart of score and components, list, view toggle
  "weights at the time / current weights", change explanation drawer), settings (weights with running
  100% total, band editor, reset). One new component, `ScoreGauge`: a score dial needed because no
  inventory component shows a bounded 0–100 value with partial and no-score states; states per the
  design system (default, hover and focus-visible on its detail link, active, disabled n/a, loading
  skeleton, error, empty "no score yet", partial and none variants), with the number and band label
  in text so colour is never the only signal. `BandEditor`, `ComponentCard`, `ChangeExplanation` and
  `GapLine` are compositions of inventory components. Money through the Money component; no
  authoritative arithmetic in TypeScript (the server returns metrics, scores and contributions).
- **Rationale**: Principle XII and `DESIGN_RULES.md`: tokens only, components first, plain words
  ("Money you can reach quickly", not "liquidity tier").
- **Alternatives considered**: building a custom chart library (use the design-system chart pattern);
  a gauge built from colour alone (fails accessibility).

## R13. API shape

- **Decision**: Read endpoints under `/api/v1/health-score` for the score, a component, history,
  a month's explanation and a compact summary for the dashboard tile; settings endpoints for the
  current version, history of versions, save and reset. Settings saves take an `Idempotency-Key` and
  `If-Match`. Responses carry `settings_version`, the weights and bands used (FR-011), and the
  guidance label (FR-017). History uses cursor pagination. No endpoint writes a financial record.
- **Rationale**: Principle VIII; the dashboard tile and the assistant (`021`) consume the same API.
- **Alternatives considered**: separate endpoints per scope (parameters are simpler); a UI-only
  settings endpoint (forbidden backdoor).

## R14. Testing strategy

- **Decision**: Test-first for the domain. Unit tests reproduce every worked example in the spec
  (83, 78 partial at 75%, no score below 50%, 27.3%, 3.24 months, 72.9%, gap ₹3,00,690 and ₹13,115).
  Hypothesis properties: band mapping within 0–100 and monotonic in the metric; clamping at the ends;
  weights always total 100 after validation; partial scaling preserves relative weights;
  attribution parts sum to the rounded change; recomputation with equal inputs is identical;
  unknown never yields zero. Integration tests on PostgreSQL for RLS, append-only triggers, snapshot
  uniqueness and hash comparison. Contract, isolation (cross-tenant and cross-member) and
  module-boundary tests; Playwright with axe in light and dark; 100% line and branch.
- **Rationale**: Principle IX.
- **Alternatives considered**: golden screenshots only (would not prove the arithmetic).
