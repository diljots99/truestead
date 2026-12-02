# Research: Categorisation & Budgets (F05)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Each decision follows the format Decision / Rationale / Alternatives considered. F01's decisions
(`specs/001-ledger-core/research.md`, R1–R17) and F02's (R1–R18) still apply. Versions, tooling,
tenancy, audit, idempotency, re-authentication, fact status, dates and the frontend stack are not
repeated here. Items the spec leaves unclear were **not guessed**: each was recorded as a question
(Q1–Q14) in [plan.md](plan.md#open-questions). On 2 Dec 2026 the owner accepted the default for Q2–Q14,
so those defaults are decisions; only Q1 stays open.

The spec numbers its own feature "F04" in its text (catalogue numbering); the directory and this plan
use 005. They are the same feature.

## R1. Module placement

- **Decision**: Three new modules, each with `domain`, `application`, `infrastructure` and `api` layers.
  - `pfm.categorisation`: rules, starter rules, payees, line facts, suggestions, learning, the triage
    queue, the optional AI suggester and the connector proposals.
  - `pfm.budgets`: budgets, rollover, actuals, budget alerts, budget suggestions, period-end summary.
  - `pfm.insights`: recurring-payment detection, unusual-spending alerts, UPI views.
  Dependencies point one way: `insights` → `categorisation` → `ledger`/`accounts`/`identity`/`audit`;
  `budgets` → `ledger`/`accounts`/`identity`/`audit`. `ledger` and `accounts` never import them; they are
  told of changes through domain events (R2).
- **Rationale**: Principle VII names `categorisation` and `budgets` as bounded contexts. Insights read the
  same payee data but have a different change rate (nightly detectors, thresholds) and no write path into
  the ledger except through F01's recurring-item function. Keeping them apart keeps each module under a
  size where 100% coverage is practical.
- **Alternatives considered**: one `categorisation` module holding everything (rules, budgets and
  detectors would share a model layer; budgets would import payee code it does not need); putting budgets
  in `ledger` (the ledger must stay the book of record, with no plans in it, Principle IV); a fourth
  `alerts` module (premature: F10 owns channels and a notification centre, see R21 and Q7).

## R2. When and how a posted line gets categorised

- **Decision**: The ledger publishes `EntriesPosted` (F02) and, new in F05, `CategoryTagged` (R7). The
  categorisation composition root subscribes. The handler does no matching: inside the posting
  transaction it records the entry id in `categorisation_queue_item` (a tiny outbox row) and, with
  `transaction.on_commit`, enqueues the Celery task `categorise_entries(tenant_id)`. The task drains the
  outbox in batches of 200 entries, and each entry is handled in its own transaction (so one bad line
  cannot block the batch). A 5-minute beat task, `sweep_uncategorised`, re-enqueues any outbox row older
  than one minute, so a lost message cannot leave a line unconsidered (no silent failures). Handling an
  entry is idempotent: a `categorisation_attempt` row is keyed by (entry, line, rule-set version).
  A failure writes the attempt as `error` with a reason; the line stays Uncategorised and appears in the
  triage queue labelled "could not be categorised automatically", never hidden.
  What the engine reads about a line comes through one port, `LineFactsProvider` (payee name, VPA, UPI
  reference, narration, direction, account, amount, whether the entry is an own-account transfer). Its
  adapter calls the ledger (amount, account, kind, description) and, for lines that came from a
  statement, ingestion's public interface (parsed UPI fields) once F03 exposes it (**Q1**). Until then the
  adapter uses the entry description as the narration and extracts a VPA by pattern, so F05 works on
  manually entered entries.
- **Rationale**: Posting must stay fast and must never fail because categorisation failed (a posted fact
  is more important than its category). Doing the work after commit keeps F01's posting latency target.
  The outbox plus sweep gives at-least-once handling; the attempt key makes it effectively once.
  A port keeps `categorisation.domain` free of ledger and ingestion types.
- **Alternatives considered**: categorising synchronously in the posting transaction (couples posting
  latency and failures to rule evaluation; a rules bug could block imports); relying only on Celery
  messages with no outbox (messages can be lost; breaks "no silent failures"); a database trigger (rules
  are business logic, Principle VII).

## R3. Rule model and matching

- **Decision**: A rule has a list of **conditions** and one **result**. All conditions must hold (AND).
  Condition kinds and how each is matched, on text normalised by one pure function (upper-case, Unicode
  NFKC, punctuation and runs of spaces collapsed, common suffixes such as "LTD", "PVT" and trailing
  digits only removed for payee matching):
  - `payee_equals` and `payee_contains` against the normalised payee name or any of the payee's aliases;
  - `upi_id_equals` against the normalised VPA (the handle is kept, the case ignored);
  - `narration_contains` (whole-token match, so "ZEPTO" does not match "ZEPTOPAY" unless the owner writes
    the longer text) against the normalised narration;
  - `account_is` (a financial account id), `direction_is` (`debit` or `credit`) and `amount_between`
    (inclusive, exact decimals, either bound optional).
  The **result** is one `category_id` (an expense or income category matching the direction) or, for
  FR-002, a **split** by fixed amounts or percentages (see R9).
  **Specificity** is a pure integer score, so ties are decidable and testable:
  `upi_id_equals` 100, `payee_equals` 80, `payee_contains` 50, `narration_contains` 30 (plus 2 per extra
  token), `account_is` 15, `amount_between` 15 (25 if both bounds), `direction_is` 5. The rule's score is the
  sum of its conditions.
  **Resolution** for one line, in order: (1) discard disabled rules, rules whose category is inactive, and
  starter rules when starter rules are off for the household or for that rule; (2) split the candidates into
  tiers: owner-made and learned rules are tier 1, starter rules tier 2; the lowest tier with any match
  decides; (3) within a tier, a rule the owner has **pinned** (an explicit rank) beats an unpinned one, and
  a lower rank beats a higher rank (Q3); (4) otherwise the highest specificity wins; (5) if still tied and
  the tied rules give different categories, nothing is applied and every tied rule becomes a suggestion
  (spec scenario 3). Tied rules that give the *same* category are not a conflict.
  Matching is pure Python over an in-memory compiled rule set per household (cached per rule-set version,
  rebuilt when any rule changes); no query per line.
- **Rationale**: Explicit scores make "the more specific rule wins" reproducible (Principle VI applies to
  explanations as much as to scores) and the rule screen can show why a rule won. Whole-token narration
  matching avoids the classic substring mistake ("ZEPTO" inside another word). AND-only conditions are
  enough for the spec's FR-002 and keep the rule editor understandable.
- **Alternatives considered**: free-form regular expressions (powerful but opaque to a non-technical
  owner, and a ReDoS risk; the F03 parsers already do the hard text work); machine-learned scoring
  (Principle IV wants a recorded rule behind every decision; the Clarification chose rule-based); an OR of
  conditions per rule (two rules say the same thing and show up separately in the rule list and usage
  counts).

## R4. Confidence and what is applied automatically

- **Decision**: Confidence follows the spec's assumption exactly and is computed by one pure function:
  **high** = an enabled owner-made rule, a learned rule with no conflicting history, or a starter rule
  that matched on `payee_equals` or `upi_id_equals` with no conflicting candidate; **medium** = a starter
  rule on a partial match (`payee_contains` or `narration_contains` only) or a learned rule that carries a
  conflict flag (R7); **low** = anything else, including every AI suggestion. Only high is applied
  automatically (FR-005); medium and low become `suggestion` rows and the line stays Uncategorised.
  F01 stores `confidence NUMERIC(5,4)` on a tag, so the levels map to fixed values in one table:
  high 0.9500, medium 0.7000, low 0.4000. The level is recomputed from the stored number, never the other
  way round, and a test fails if the mapping changes.
- **Rationale**: F01's tag already carries a rule id and a number (Principle IV); the plan adds the label
  without changing F01's column. A medium owner rule does not exist by design: a rule the owner wrote is
  the owner's decision.
- **Alternatives considered**: a configurable numeric threshold (the spec fixes three levels and "only
  high is applied"; a threshold invites silent drift); storing the level label in F01's table (a change to
  an implemented table for no new information).

## R5. Starter rules (shared reference data)

- **Decision**: The starter rule set is a versioned JSON file in `pfm.categorisation.infrastructure.
  reference/starter_rules_v1.json`, loaded read-only like F01's category template. Each rule has a stable
  `key` (for example `swiggy`), conditions (payee or UPI handle patterns, narration tokens), and a
  `category_ref` that is a **`template_ref`** from F01's category template (for example
  `exp.food.delivery`). At run time the engine resolves `category_ref` to the household's own category
  through `Category.template_ref`; if the household has deactivated or removed that node, the starter rule
  does not apply and the line goes to triage (spec edge case). A starter rule has no row per tenant. Tenant
  state is two small tables: a household setting `starter_rules_enabled` and `starter_rule_override`
  (rule key, enabled false) for per-rule switching. The id recorded on a tag (`rule_id`) for a starter rule
  is a deterministic UUIDv5 of `starter_rules_v{n}:{key}`, so F01's `rule_id` column works for both kinds
  and the explanation view can tell them apart. The file is versioned separately from tenant data
  (Principle XI) and a new version never rewrites past tags.
  The first release ships about 150 rules covering the biller and merchant families named in the
  catalogue (food delivery, quick commerce, groceries, fuel, electricity boards, telecom, OTT and software
  subscriptions, ride-hailing, travel, insurers, mutual-fund and broker debits, e-commerce, pharmacies,
  UPI P2P is deliberately **not** covered). The list is test data of the plan's own making and is
  reviewed by the owner when the starter-rules task is done (Q12).
- **Rationale**: Reuses F01's reference-data pattern (shared, versioned, read-only). Referencing
  `template_ref` makes the starter set follow each household's own tree without per-tenant copies.
- **Alternatives considered**: copying starter rules into each tenant (the owner could then edit them,
  which blurs "owner rules take precedence"; updates would need merging); category names instead of
  `template_ref` (renames would silently break rules).

## R6. Payees and line facts

- **Decision**: `payee` is the tenant's normalised payee (display name, `is_person`, optional
  `person_id`). `payee_alias` holds each normalised name variant and each VPA, unique per tenant, pointing
  to one payee. `entry_payee` links a posted entry to a payee with the facts needed for views: payee id,
  VPA, UPI flag, the entry date, and whether the payee was resolved from parsed data, from the owner or by
  merge. It is **derived, immutable per entry** (posted entries never change; a correction changes the
  payee by adding a new row version) and is the single home of the entry-to-payee relationship; the
  ledger holds no payee column. Resolution on each new entry: look up an alias by VPA first, then by
  normalised name; if none exists, create a payee and aliases from the line facts. **Merging** two payees
  (FR-017) moves aliases and `entry_payee` rows to the surviving payee, records a `payee_merge` row
  (append-only, audited) and is undoable: unmerge restores the alias split recorded in that row. Rules that
  name a merged-away payee keep working because matching goes through aliases. A payee marked a person, or
  linked to an F01 `Person`, is shown under "people" in UPI views.
- **Rationale**: UPI views and "all lines from this payee" need a payee per entry without querying
  ledger tables. Storing the entry date and flags in `entry_payee` (immutable facts of a posted entry) lets
  views filter by period before asking the ledger for amounts (R20), without copying any amount.
- **Alternatives considered**: a `payee_id` column on `journal_entry` (changes the book of record for a
  categorisation concern); computing payees on every read from narration (slow, and the owner's merges
  would have nowhere to live); fuzzy auto-merging of similar names (rejected: wrong merges are worse than
  extra aliases; the owner links variants, FR-017, and the UI proposes candidates only).

## R7. Learning from corrections

- **Decision**: F01 publishes `CategoryTagged` (tenant, entry, line, old and new category, source,
  recorded by) inside the transaction of every tag insert. Categorisation records an owner or member
  correction as a `correction` row (payee, direction, amount, from and to category, the tag's version
  reference) only when a tag with source `owner` or `member` replaces an earlier tag or the Uncategorised
  category. It then computes a **rule proposal** from the payee's correction history:
  - if all owner decisions for the payee (last 12 months, at least the current one) agree, propose
    `payee_equals → category` as a **learned** rule, origin "learned from this correction";
  - if decisions disagree, propose **no** automatic rule. The owner may be offered, in this order, an
    amount-conditioned rule (when the disagreement separates cleanly by an amount band: the two categories'
    amounts do not overlap) or the majority category as a learned rule carrying the **conflict flag** so
    it is medium confidence (FR-015, spec scenario 3);
  - a proposal is stored as a `rule_proposal` (state `pending`, `accepted`, `dismissed`) and **nothing
    takes effect until the owner accepts it** (the learning prompt "always for this payee"). Accepting
    creates a `categorisation_rule` with `origin = learned` and a link back to the correction.
  Applying a new or edited rule to **past lines** (FR-014) is two steps: `preview` returns the count,
  the months affected, the lines in locked periods (listed, not changed) and a short-lived **impact
  token** (the hash of the matching line set); `apply` must echo the token and is refused if the matching
  set changed. Apply runs in one transaction through `ledger.application.categorisation.assign` as new tag
  versions (source `rule`, rule id, confidence), so each line gets an F01 audit record and no entry is
  touched. The cap is 2,000 lines per application (the owner narrows by period for more); F01's assign
  limit of 500 is handled by chunking inside the same transaction.
  Learned rules are owner-tier rules for precedence (R3).
- **Rationale**: Matches Principle IV, the spec's "never silently" wording and F01's audit model. The
  impact token stops a stale preview from changing lines the owner never saw.
- **Alternatives considered**: creating rules silently after N identical corrections (explicitly against
  FR-013 and FR-015); applying in a Celery job with progress (simpler to reason about as one transaction;
  2,000 lines is about 40 months of one payee at 300 lines a month for a very frequent payee, well within
  one request); statistical models of corrections (rule first; the spec chose it).

## R8. The triage queue and the 3-second target

- **Decision**: The queue is a **view**, not a table: lines with no current tag, lines whose current tag is
  the Uncategorised category, and lines with at least one pending suggestion. Lines in locked periods
  appear with a "locked" state and cannot be decided. The list comes from
  `ledger.application.uncategorised_lines` (F01's review list) joined, in application code, with
  `suggestion` rows by (entry, line). Items are ordered newest first, with suggestion-bearing items first
  within a month by default; the owner can sort by amount. Members see only lines they may see (F01 FR-040a
  through the `AccountVisibility` port). The month header returns the count and total still uncategorised
  (US2 scenario 6) and is also used by every total (FR-009).
  To meet "under 3 seconds per decision" (R-064), the **work per decision is client-side first**:
  - the client fetches pages of 30 items, each with its top suggestion and up to 5 **ranked choices**
    (the payee's historical categories, then the most used categories overall), and prefetches the next page
    when 10 remain, so the next item is on screen with no request;
  - a decision is sent as `POST /triage/decisions` without blocking the next item; the UI shows the
    decision as saved and offers a 5-second undo (undo adds a new tag version restoring the previous
    category; the version history shows both);
  - keyboard: `Enter` accepts the suggestion, a printable key starts a category type-ahead (Combobox,
    includes parent paths "Home › Electricity"), `Enter` applies the highlighted match, `S` split, `T`
    transfer, `K` skip, `Z` undo; touch: large Accept and "Other…" buttons. Shortcuts are listed in a help
    popover and never the only way to act (accessibility).
  - server target: a single decision returns in under 150 ms p95 on a ledger of 50,000 entries.
  **Bulk** (FR-011): `bulk-preview` takes a *selector* (`payee_id`, or a search string, and a period) or
  explicit line ids and returns the count and total; `bulk-apply` echoes the preview token, applies one
  category to all of them in one transaction (cap 2,000), and returns a rule offer (R7). Owner only for
  more than one line, as F01 already requires; members decide one line at a time (**Q5**).
  **Transfer** (US2 scenario 5): calls `accounts.application` to hand the line to transfer matching
  (the F02 public function that marks a one-sided entry as a transfer awaiting its counterpart). **Split**
  opens the F01 split form with the line's amount in the UI; no server call until the owner saves
  (an F01 correction).
- **Rationale**: Makes the 3-second target a UI and latency budget that acceptance tests can measure
  (Principle V): decisions are keystrokes, not page loads. A view avoids a second copy of "who is
  uncategorised" (Principle I).
- **Alternatives considered**: a stored queue table (a second truth that can drift from tags); server
  round trips between items (would put 150 ms plus render into every decision); a "decide all by AI" mode
  (not permitted: AI never applies automatically).

## R9. Rules that split a line

- **Decision**: FR-002 lets a rule assign a "split by fixed amounts or percentages". A tag is one category
  per line, and a posted entry cannot change, so a split cannot be a tag. By owner decision (Q2, 2 Dec 2026),
  a split rule is a **suggestion only**: a line matching a split rule shows "Suggested split"
  with the parts; accepting opens the F01 split form pre-filled with the parts, and saving posts the F01
  correction (reversal and replacement). It is never applied automatically and never counts as
  categorised until saved. The rule editor accepts a split result (parts as amounts or percentages that sum
  to the line) and validates the sum with F01's largest-remainder allocator.
- **Rationale**: Consistent with F01's immutability and with "nothing changes a posted entry without the
  owner"; the spec never says automatic splitting is allowed.
- **Alternatives considered**: automatic reversal and re-posting on a match (changes the ledger without the
  owner, against Principle II and VI); not supporting split rules (contradicts FR-002).

## R9a. Refund suggestions

- **Decision**: A credit from a payee with an earlier posted debit of at least the credit's amount within 90 days gets the debit's category as a **medium-confidence suggestion**; it is never applied automatically (Q14). The spec says refunds take the purchase's category but not how a credit is recognised as a refund, so the plan suggests and does not decide.
- **Rationale**: Principles IV and VI: a wrong automatic refund category would distort budgets.
- **Alternatives considered**: automatic application on a payee and amount match (rejected: a salary-like credit could be mislabelled); no support (leaves the spec edge case unmet).

## R10. Optional AI suggestions with the owner's own key (FR-007a)

- **Decision**: Off by default. The owner stores one provider key in settings; the key is encrypted with the
  per-tenant key (F01/F03 envelope scheme), never returned by any endpoint, revocable (revoke deletes the
  ciphertext). With a key present, a Celery task `suggest_with_ai` takes lines that **no rule matched**
  (attempt outcome `none`), groups them by normalised payee/narration, and sends **one request per distinct
  group**: the redacted description and the household's list of category names (not ids), nothing else (no
  amounts, dates, account names or the owner's name). Redaction: digit runs of 5 or more become `#`, e-mail
  addresses and phone numbers are removed, a VPA's local part is replaced by its first two characters and
  `…`, and long numeric references are dropped. The reply must be one category from the list; anything else
  is discarded. The result is a `suggestion` of confidence **low** and `source = ai`, never auto-applied
  (it needs the owner to accept). Each call writes an audit record (group count, provider, a hash of the
  redacted text, outcome); the redacted text itself is not logged. The provider sits behind a
  `CategorySuggester` port; the first adapter is the Anthropic Messages API (model set by configuration,
  default a small, low-cost model). A per-day cap (default 200 groups) stops runaway use, and a failure
  leaves the line in triage with no suggestion. When no key is set, the code path does not exist at run
  time (the task exits early), and a test proves no network call is made.
- **Rationale**: Satisfies the Clarification and Principle VI ("external AI provider requires explicit
  opt-in, with redaction") and X ("no external sharing without per-integration authorisation").
  Grouping reduces calls and cost and limits what leaves the platform.
- **Alternatives considered**: sending amounts for better accuracy (leaks balances; rejected); a local
  model (heavy for a single-household deployment, and not what the owner chose; the port allows it later);
  supporting several providers now (**Q8**).

## R11. The owner's assistant through the connector (FR-007b)

- **Decision**: The connector (the owner-authorised, scoped, audited connector F03 FR-009c introduces)
  gets two scopes for F05: `categorisation.queue.read` (read the triage queue within what the owner may
  see; payee and narration text, amounts and dates, no account numbers) and `categorisation.propose`
  (create `rule_proposal` and `category_proposal` rows with `source = assistant`). Nothing an assistant
  creates takes effect until the owner accepts it on the proposals screen; accepting uses the same code as
  accepting a learned rule. Every connector call is audited with channel `assistant`. F05 adds no
  connector transport; it defines the scopes and the endpoints (the ordinary public API, called with a
  connector token) and waits on F03 for the transport (**Q9**).
- **Rationale**: One path to accept, one audit shape. No new write path with extra privileges.
- **Alternatives considered**: a dedicated assistant API (a second surface to secure and keep in sync with
  the contract); letting the assistant apply rules directly (forbidden by the clarification).

## R12. Budgets: periods, scopes and storage

- **Decision**: A `budget` is one planned amount for one category, one period and one scope.
  - **Period**: `period_kind` ∈ `month`, `financial_year`, `calendar_year`; `period_start` is the first day
    of the month, 1 April, or 1 January. Unique on (tenant, scope, owner person, category, period kind,
    period start). Mid-period creation counts the whole period's actuals (spec edge case).
  - **Scope**: `household` (owner-set; actuals from all household spending) or `personal` (one member's
    budget over the accounts they hold or are responsible for). Members see a household budget's totals only
    when `shared_with_members` is true; sharing is per household budget and audited.
  - **Kind**: `expense` budgets (default) and optional `income` targets (FR-018). Plans are stored in their
    own table and never as ledger accounts or lines (Principle IV, constitution "Plans: never counted as
    balances").
  - **Amounts**: `NUMERIC(19,4)`, INR (the reporting currency); a budget in another currency is out of
    scope (Q-none; F02 converts foreign spend to INR in the ledger).
  - **Editing**: allowed for any period including the past, audited with before and after (FR-025); actuals
    are never touched by a budget change.
  - **Deactivating a category** that has a budget or a rule is refused by F01's deactivate path calling a
    `categorisation`/`budgets` "in use" check through a port both modules implement (spec edge case), and
    the response lists what must be moved first.
- **Rationale**: One row per category and period makes uniqueness, roll-up and audit simple; the scope
  model implements the clarification directly.
- **Alternatives considered**: one budget row per category with period amounts in JSON (hard to audit and
  query); amounts in a "plan" ledger (mixes plans with facts).

## R13. Actuals, roll-ups and member shares

- **Decision**: Actuals are **computed, never stored** (Principle I: one home). `budgets.application` asks
  `ledger.application.category_actuals(period_from, period_to, category_ids, funding_accounts)` and gets,
  per (category, funding account), a signed sum of **posted** income or expense lines using each line's
  **current** tag, with these rules enforced in the ledger query: refunds (credits to an expense category)
  reduce the actual; transfers, card bill payments, loan principal and asset purchases are not income or
  expense lines and so cannot appear (F01 posting templates); reversal pairs net to zero; lines with no tag
  or the Uncategorised category are returned under that category so they can be shown as "uncategorised"
  (FR-009). The **funding account** of a line is the account on the other side of its entry (for multi-line
  entries, the ledger allocates each expense line over the counter lines pro rata) (**Q4**).
  - **Household budget actual** = the sum over all funding accounts.
  - **Personal budget actual** for a member = the sum over funding accounts that member holds or bears, each
    multiplied by that member's economic-responsibility share on the entry date, which comes from
    `accounts.application.responsibility_share(account, person, on_date)` (effective-dated, F02). Shares
    are applied with the F01 largest-remainder allocator so a month of shares sums to the paisa (SC-005).
  - **Roll-up** (FR-021): a parent's *own budget* governs its total; its **allocated** amount is the sum of
    its children's budgets and `unallocated = parent − allocated` is shown (scenario 3). A parent with no
    budget shows `allocated` as its planned total and the sum of its children's actuals (scenario 2). A
    category's actual always includes its descendants' actuals.
  - **Unbudgeted spending** (FR-022): the expense actuals of categories whose own and ancestor budgets are
    all absent, shown with a total, plus the uncategorised total as a separate labelled row.
  - **Income targets** (FR-018): a budget of kind `income_target` uses the same query over income categories.
  - **Annual budgets** (FR-020): the actual is year-to-date from the period start to today (or period end
    when past); the monthly pattern is shown as a mini series.
  - The member view of a household budget is limited to the totals the owner shared; drill-down opens only
    the lines the member may see (F01 FR-040a), so the sum of what is listed may be less than the total.
  Performance: one aggregate query per request (index on tag, line date and account), grouped in the
  database; a budgets overview for 12 months of 50,000 entries targets under 1 s. If a measured run misses
  that target, the remedy is a *read-through* monthly cache table keyed by (tag version high-water mark),
  not a second source of truth; this is a documented fallback, not built now.
- **Rationale**: Directly computed figures are provable (Principle II) and make "actuals never change
  because a budget changed" true by construction.
- **Alternatives considered**: materialised monthly actuals updated by events (fast but a second copy that
  must be kept right across reversals, retags and locked periods); computing in Python from lists of lines
  (slow, and boundary rounding spreads across the code).

## R14. Rollover

- **Decision**: `rollover_rule` rows (append-only) hold the owner's setting: scope and owner person, an
  optional category (null = the default for all that owner's budgets), the mode (`roll_over` or
  `never`) and `effective_from_period`. The initial setting is `never`. The mode in force for a period is
  the latest rule with `effective_from_period` ≤ that period, preferring the category-specific rule over the
  default. A change takes effect from the **next** period, and past periods keep the mode in force when
  they ended (FR-025a). When a budget's period `p` has mode `roll_over`, its **carry-in** to period
  `p + 1` is `budget(p) + carry_in(p) − actual(p)` (negative when overspent), and the next period's
  remaining includes it. The chain is computed on read over consecutive periods of the same kind and
  category; a gap (a period with no budget) resets the carry to 0. Each displayed budget returns its
  `carry_in` and which rule set the mode.
- **Rationale**: Append-only history satisfies "past periods keep the setting in force" and is audited by
  construction.
- **Alternatives considered**: storing the mode on each budget row (loses the owner's default and makes
  "change the default" touch many rows); storing carry amounts (a second source of truth that goes stale on
  a retag).

## R15. Period-end summary and suggestions for unspent money (FR-025b)

- **Decision**: Computed on demand for the last closed period of each scope: for every budget with mode
  `never` and a positive remainder, the unspent total, plus up to two suggestions as plain deep links:
  "Put it towards a goal" (opens the F08 earmark screen when F08 exists; hidden when it does not) and
  "Remind me to invest it" (creates an F10 reminder when F10 exists; otherwise a plain note). Suggestions
  name no product and move no money. A small `period_summary_ack` row records that the owner closed the
  summary so it is not shown again (Q10 covers the F08 interface).
- **Rationale**: Guidance only (Principle VI); no new facts are stored.

## R16. Budget alerts (FR-026, FR-027)

- **Decision**: After each `EntriesPosted` and `CategoryTagged`, a per-tenant debounced Celery task
  re-evaluates the budgets of the categories and periods the change touched, **only for the current
  period** (back-dated postings into past periods raise no alert). State machine per (budget, threshold
  `warn`, `over`): `armed` → `fired` when the actual reaches the threshold; `fired` → `armed` when it falls
  below the threshold (a reversal, a retag). Entering `fired` creates one `budget_alert` row with the
  figures and days left; the same threshold does not alert again until re-armed. Defaults 80% and 100%,
  adjustable per budget with alerts switchable off per category (FR-027); a budget with no actual change
  never re-alerts. The alert's days-left is computed in the household time zone. Alerts are in-app only
  (R21).
- **Rationale**: A two-state machine makes "once each, and again after re-arming" a testable property.
  Evaluating only touched budgets keeps cost proportional to the change.

## R17. Budget suggestions

- **Decision**: `POST /budgets/proposals` computes draft rows without saving: `copy` (from a named period),
  `average_3` and `average_6` (mean of the actuals of the previous 3 or 6 *complete* months per category,
  rounded half-up to whole rupees, never below the category's smallest nonzero month if the history has gaps).
  Drafts are labelled "suggestion"; the owner edits and saves them through `POST /budgets/bulk`, which
  creates budgets in one transaction. Nothing is saved by the proposal call.
- **Rationale**: FR-024 and Principle IV (plans are never presented as facts). Rounding is a named boundary
  (the Money rules).

## R18. Recurring-payment detection

- **Decision**: A pure domain function takes, per (payee, direction, funding account), the dated amounts
  of posted lines (reversed pairs removed) and returns a candidate or nothing.
  - **Occurrences**: at least 3 (FR-028), over at most 24 months.
  - **Frequency**: the median gap in days is matched to weekly (7 ± 1), monthly (28–31, allowing ± 3 days
    of drift around the dominant day of month), quarterly (91 ± 7) or yearly (365 ± 10); at least 80% of
    gaps must fall in the band, so a missed month does not hide a series but chaos does.
  - **Amount**: *stable* if every amount is within ±2% of the median; otherwise *bounded* if the range is
    within ±50% of the median (an electricity bill), reported as "amount varies" with the observed range;
    otherwise no candidate. Payments to people are handled as any other payee unless the payee is marked a
    person with irregular amounts, which fail the band.
  - **Next expected date**: the last date plus the median gap, aligned to the dominant day of month for
    monthly and longer frequencies.
  - **Evidence**: the entry ids.
  A nightly task and an after-import task run detection per payee whose lines changed. Results are stored
  as `recurring_proposal` rows (`proposed`, `accepted`, `dismissed`) with a **signature** (frequency, amount
  class and rounded typical amount). Accepting calls the F01 recurring-item function and links the past
  entries as fulfilled expected entries (an F01 addition, see plan "Changes to other modules"). A
  dismissed proposal is not raised again unless a later detection has a different frequency, or a typical
  amount outside ±25% of the dismissed one (Q11).
- **Rationale**: Median-based bands are robust to one skipped or late payment and are simple to explain to
  the owner; the evidence list makes each proposal checkable (Principle VI).
- **Alternatives considered**: FFT or clustering (opaque, no better on monthly bills); requiring exact
  amounts (misses electricity and credit-card bills).

## R19. Unusual-spending alerts

- **Decision**: Four pure detectors in `insights.domain`, run by a Celery task after posting (for the
  entries just posted) and by a nightly task (for month-to-date checks):
  - **(a) New payee, large amount**: the payee has no earlier posted debit and the amount exceeds the
    threshold (default ₹5,000.00). Guard: the household must have at least 90 days of posted history on
    that funding account, and the entry date must be within 35 days of today, so importing history raises
    nothing.
  - **(b) Possible duplicate charge**: two or more debits with the same payee, same amount and same
    funding account within a rolling 24 hours (configurable). Entries linked as the two sides of a transfer
    are excluded; lines F03 has already flagged and the owner confirmed as genuine duplicates of each other
    are not raised again.
  - **(c) Higher than usual**: month-to-date spend in a category (descendants included) exceeds the mean of
    the previous six *complete* months by more than 50% **and** at least ₹1,000.00, and there are at least
    three months of history for the category (FR-031). Evaluated nightly and after postings for the touched
    categories, raised once per category per month.
  - **(d) Fee spike**: a fee, interest or penalty line in a category of a kind (the `exp.fees`, `exp.interest`
    and `exp.fees.*` template refs and any child the owner adds) never seen in the previous 12 months, or the
    month's fees more than 50% above their 12-month monthly average (needs at least 3 months of history).
  Every alert row stores its `type`, the rule text, the figures compared and the threshold used, the related
  entries and a state (`open`, `dismissed`, `expected`). **Expected** writes an `alert_suppression` keyed
  by type: payee for (a); payee and amount within ±5% for (b); category and month for (c); fee kind for (d)
  (Q6). Thresholds live in per-household `insight_settings`. The count of alerts on normal history is
  measured against SC-007's "fewer than 3 a month" by the acceptance dataset (R25).
- **Rationale**: Deterministic detectors with stored figures meet "explained alert" and are testable with
  planted cases. The history guards implement FR-031 and stop a new install from flooding the owner.

## R20. UPI views

- **Decision**: `insights.application.upi` takes a period and a scope and: reads the period's `entry_payee`
  rows with `is_upi` (a filter on indexed immutable columns), asks `ledger.application.entry_cash_flow`
  for each entry's amount, direction, kind and funding accounts in chunks of 1,000, and aggregates in
  Python with `Decimal` by payee, VPA, category (current tag), and account. Own-account transfers
  (`kind = transfer`) are separated into a "transfers" block and excluded from UPI spending (FR-034);
  payees that are people (marked or linked) are totalled apart from merchants. Totals equal the sum of all
  UPI-marked lines by construction because the same entry set feeds every breakdown; the test asserts it.
  Members see only entries on their visible accounts.
- **Rationale**: No SQL join across module tables (Principle VII) and no copied amounts; the cost is
  bounded by UPI entries in the period (about 200 a month).
- **Alternatives considered**: storing UPI aggregates (a second truth); a ledger endpoint that knows about
  payees (puts F05 concepts into F01).

## R21. In-app alerts and the notification centre

- **Decision**: F05 stores its own alerts (`budget_alert`, `spending_alert`) and publishes
  `BudgetThresholdCrossed` and `UnusualSpendingRaised` domain events for F10 to deliver on other channels
  later. The API lists each kind and lets the owner mark one seen or dismissed. The web app shows an
  alerts badge in the topbar that merges both lists client-side from the generated client. Until F10
  provides a common centre, no cross-feature inbox exists (Q7).
- **Rationale**: In-app always works (Principle X); F10 can consume events without F05 changing. Duplicating
  a notification table now would conflict with F10.

## R22. Access control

- **Decision**: Every endpoint is tenant-scoped; the owner may do everything; a member may create and change
  only their own personal budgets and see rules' *results* on lines they can see (the rule list itself is the
  owner's). Concretely:
  - rules, payees, starter settings, proposals, AI key, insight settings, household budgets: owner only
    to change; members get read access only where noted in the contract (for example the explanation of why
    a line they can see was categorised);
  - triage, budgets-versus-actual, alerts, UPI views, recurring proposals: visible to a member only for
    entries on accounts they hold or bear (F01 `AccountVisibility`); alerts and proposals derived from
    hidden lines are not shown;
  - household budgets are visible to members only when shared (R12).
  Object-level checks run in `application`, not in views.
- **Rationale**: FR-035 and F01 R7.

## R23. API shape

- **Decision**: Resource-oriented under `/api/v1`, defined first in [contracts/openapi.yaml](contracts/openapi.yaml):
  `/categorisation/…` (rules, starter-rules, proposals, settings, ai-provider, explain), `/payees`,
  `/triage/…`, `/budgets/…`, `/budget-alerts`, `/recurring-proposals`, `/spending-alerts`, `/upi/…`.
  Money is `{amount, currency}` decimal strings; dates ISO 8601; cursor pagination; every creating POST
  needs an `Idempotency-Key`; errors are problem-details. Computation endpoints that are really queries
  (`/budgets/overview`, `/upi/summary`) are GETs with query parameters. The F01 `/category-tags` endpoint
  remains the only way to write a tag; F05 endpoints that apply categories call the same F01 application
  function, so there is exactly one write path to tags.
- **Rationale**: One write path to category tags keeps F01's audit and locked-period rules in one place.

## R24. Frontend

- **Decision**: New routes `/triage`, `/rules`, `/rules/proposals`, `/budgets`, `/budgets/[id]`, `/alerts`, `/insights`
  (recurring and unusual-spending tabs), `/upi`, and `/settings/categorisation`. UI is composed from the
  design-system inventory (Table, Card, Badge, Combobox, Dialog, Drawer, Tabs, Alert, Toast, Switch,
  Empty State, Money, FactStatusBadge). Two **new components**, each with a written reason and every state
  in the plan's UI section:
  - `BudgetMeter`: no inventory component draws plan versus actual with a remaining amount, a 100% mark and
    an over-budget state; it must show plan and actual as visually distinct (FR-023) and never rely on colour.
  - `TriageCard`: the one-item-at-a-time decision surface with a suggestion, ranked choices, type-ahead and
    shortcuts. It composes Card, Combobox, Badge and Button, but the keyboard model and focus handling are
    specific enough to specify as one component.
  Automatic categories show a "rule" icon and the text "Automatic" with the rule name and confidence
  (never colour alone); owner-chosen categories show "You chose". Budget figures use the Money component;
  budgets are labelled "Plan" and actuals "Actual". Uncategorised amounts always render as their own labelled
  row. All copy follows `docs/brand/brand-guidelines.md` (plain words: "rule", "suggestion", "plan"). Mobile:
  triage is full-screen with large targets; the budget overview becomes a stacked list.
- **Rationale**: Principle XII and `DESIGN_RULES.md`: reuse first; new components only with a reason.

## R25. Test strategy (additions to F01 R17)

- **Decision**:
  - **Unit** (fakes, no database): the matching engine, specificity, confidence, normalisation, redaction,
    recurring detection, the four detectors, rollover chain, alert state machine.
  - **Property** (Hypothesis): the engine is deterministic and order-independent for unpinned rules; no
    ambiguous tie is ever auto-applied; owner tier always beats starter tier; the budget roll-up equals the
    sum of leaf actuals and `unallocated + allocated = parent`; personal-share actuals across all members
    of an account sum to the household actual to the paisa; the alert state machine fires once per
    crossing; the redactor never leaves 5 or more consecutive digits.
  - **Integration** (real PostgreSQL): outbox and sweep, attempt idempotency, tag writes through F01 with
    audit, impact-token refusal on a changed set, locked-period skipping, RLS on every table, F01
    `CategoryTagged` event, merge and unmerge.
  - **Contract**: schemathesis against `contracts/openapi.yaml`; a test asserts no schema field can carry
    the AI key.
  - **Isolation**: cross-household and cross-member on every endpoint.
  - **Acceptance** (SC-001 to SC-010): an anonymised synthetic month generator in
    `tests/fixtures/anonymised/f05/` (about 300 lines over 8 accounts, UPI-heavy, with planted recurring
    payments, a duplicate charge, a new large payee, a doubled category month and a fee spike), an
    accuracy report for SC-001/002 against the starter rules plus a seeded owner rule set, a timing harness
    for the triage keystroke flow (SC-003/004), and a budget-versus-actual oracle that recomputes by hand
    in the test (SC-005).
  - **Frontend**: Vitest and Testing Library for TriageCard and BudgetMeter (all states); Playwright for
    import → triage → learn a rule → set budget → see alert, with axe in light and dark mode.
  - 100% line and branch coverage, adapters included. Long runs use explicit timeouts (constitution v1.7.0).
- **Rationale**: Principle IX, plus measurable proof for each success criterion.

## R26. Performance budget

- **Decision**: Targets the plan commits to measure: rule evaluation under 1 ms per line with 500 rules
  (compiled, in memory); 300 lines categorised in under 5 s end to end; triage decision under 150 ms p95;
  `GET /triage/items` under 300 ms p95; bulk apply of 2,000 lines under 5 s; budgets overview (12 months,
  all categories) under 1 s on 50,000 entries; UPI month view under 500 ms; nightly detectors for a
  household under 30 s. A `performance/` test with a generated 50,000-entry ledger measures them, and an
  explain-plan test guards the key indexes.
- **Rationale**: Turns Principle V and the spec's SC-003/004 into numbers the CI can fail.
