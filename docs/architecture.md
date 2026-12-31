# Architecture

This document describes how Truestead is put together and why. The binding rules live in the
[constitution](../.specify/memory/constitution.md); the detailed decisions for the first feature live
in [F01 research](../specs/001-ledger-core/research.md). Where this page and those differ, they win.

## Goals that shape the design

1. **The numbers must be right and provable.** A finance tool that is sometimes wrong is worse than
   none. Correctness is enforced as close to the data as possible, in the database itself.
2. **It must stay easy to change.** Twenty-one features will land over time; module boundaries keep
   each one from leaking into the others.
3. **It must be private.** The data is a household's whole financial life. Isolation, encryption and
   an audit trail are designed in from the first migration, not added later.

## System overview

```mermaid
flowchart TB
    user(["Owner / household member"])
    subgraph web["frontend/ (Next.js 16 PWA)"]
        ui["Pages and forms<br/>plain-language, mobile-friendly"]
        bff["Backend-for-frontend<br/>same-site session cookie, CSRF"]
    end
    subgraph api["backend/ (Django 6.1 modular monolith)"]
        rest["REST API /api/v1<br/>DRF + drf-spectacular"]
        mods["Modules<br/>common · identity · audit · documents · ledger · …"]
        worker["Celery worker<br/>recurring entries, imports, reminders"]
    end
    pg[("PostgreSQL 19")]
    obj[("S3-compatible storage")]
    redis[("Redis 7")]

    user --> ui --> bff --> rest --> mods
    mods --> pg
    mods --> obj
    worker --> mods
    worker <--> redis
```

- The **front end** renders and forwards. It holds no business rules and does no money arithmetic;
  it calls the API through a TypeScript client generated from the OpenAPI contract.
- The **API** owns every rule and every calculation.
- **PostgreSQL** is the final guard: the ledger's invariants are triggers and constraints, so even a
  bug in application code cannot post an unbalanced or edited entry.

## Modules and layers

Each module under `backend/pfm/` has four layers. Dependencies point inward only, and other modules
may import only a module's `application` layer. [import-linter](https://import-linter.readthedocs.io/)
enforces this in CI.

```text
pfm/<module>/
├── domain/          Pure Python: value objects, rules, posting templates. No Django.
├── application/     Use cases and services, DTOs, ports (interfaces) such as AccountVisibility.
├── infrastructure/  Django models, repositories, migrations (with triggers and RLS), Celery tasks.
└── api/             DRF views, serializers and routes.
```

| Module | Responsibility | Arrives with |
|---|---|---|
| `common` | `Money`, decimal context, clock, tenancy context, idempotency, problem details | F01 |
| `identity` | Households (tenants), members, people, sign-in with MFA | F01 |
| `audit` | Append-only, hash-chained audit records and chain verification | F01 |
| `documents` | The document vault: encrypted, de-duplicated, scanned file storage; links to records; multi-language search; viewing, bin, export and backup | F01, grown in F09 |
| `ingestion` | Statement and email ingestion: reads a statement with a declarative reader, proves it against its own balances (the gate), catches duplicates, posts all-or-nothing through the ledger port, collects mail, and serves the assistant connector. A leaf: nothing imports it except its `application` layer (statement kinds, line facts, document readings, mail routes) | F03 |
| `ledger` | Accounts, journal entries, templates, categories, recurring items, periods | F01 |
| `obligations` | Bills, EMIs, rent, insurance and subscriptions as schedules with occurrences, matching of posted payments, advance coverage, reminder rules, autopay low-balance warnings. Never initiates a payment | F08 |
| `notifications` | Alerts, channels (in-app, email, browser push, Telegram), verification, quiet hours, delivery retries and history. Allow-listed message templates carry no account numbers | F08 |
| `tax` | Tax estimate under both regimes from approved, sourced rule sets; snapshots that reproduce exactly; advance tax; AIS and 26AS reconciliation; a summary pack for a chartered accountant. It never files or pays | F14 |
| `credit` | Credit bureau reports you upload: reads each one, proves it against its own totals before recording anything, matches every account to your own records (matched, possible, unknown), flags differences, tracks enquiries and disputes, keeps a score history per bureau and gives rule-based suggestions with their facts. Visible only to the member and the household owner, no grants. It never connects to a bureau, never changes a record and never predicts a score | F20 |
| `forecast` | Cash-flow projections: a pure deterministic engine over a stored snapshot, runs that can be replayed, shortfall flags with guidance, disposable income, year-end savings, the six-month position, what-if scenarios and a record of how accurate past forecasts were. It never moves money | F11 |
| `accounts`, `budgets`, `cards`, `loans`, `investments`, … | One module per later feature | F02 onward |

## The ledger

Everything financial is a **journal entry** made of two or more **lines**. Each line has a side (debit
or credit) and a positive amount.

```mermaid
stateDiagram-v2
    [*] --> draft: create
    draft --> draft: edit
    draft --> [*]: delete
    draft --> posted: post (must balance)
    posted --> posted: reversal + replacement<br/>(new linked entries)
    note right of posted: Immutable.<br/>Database trigger rejects<br/>UPDATE and DELETE.
```

### Invariants enforced by the database

| Invariant | Mechanism |
|---|---|
| Every posted entry balances, per currency | Deferred constraint trigger at commit |
| Posted entries and lines never change | Immutability trigger; the app role has no `UPDATE`/`DELETE` on them |
| An entry is reversed at most once | Unique partial index on `reverses_entry_id` |
| Nothing is posted into a locked month | Locked-period trigger |
| History tables only grow | Append-only triggers on status, notes, tags, links, period events, audit |
| Households never see each other's data | `tenant_id NOT NULL` + row-level security on every table |

### Plain language on top, double entry underneath

Owners never pick debits and credits. They fill in forms such as *expense*, *transfer*,
*card payment*, *loan payment* or *split*, and a **posting template** turns each form into balanced
lines. One template exists per event type, which is why a card payment can never be counted as an
expense or a transfer as income. The lines are always one click away for anyone who wants to see them.

### Facts, status and evidence

- Every entry records its **source**: the owner, a document (with page, row and reference) or another
  feature.
- Every entry has a **status history**: *Inferred* when entered, *Verified* once evidence such as a
  statement line or receipt confirms it, *Derived* when computed.
- Status never changes the numbers. Inferred entries count in full; status shows how much of a
  figure is proven.
- **Expected entries** from recurring items are kept outside the journal and never affect balances
  until they are confirmed against a real posted entry.

### Corrections

A mistake is fixed by posting a **reversal** of the original and, if needed, a **replacement**, all
three linked in one correction group with a required reason. Category changes are new versions of a
tag, not new entries. Nothing is ever lost.

## Money

- Stored as `NUMERIC(19,4)` with a currency code; INR values are held to 2 decimals.
- Python uses `Decimal` with a project-wide context; rounding is half-up and happens only at named
  points. Splits use a largest-remainder allocator, so ₹100.00 in three parts is 33.33 + 33.33 + 33.34
  and the part that carries the extra paisa is shown.
- The API sends money as decimal strings with a currency. The front end uses decimal.js and a lint
  rule forbids arithmetic on raw money values. A CI check fails on any float money field.

## API

- **Contract first.** The OpenAPI 3.1 file for each feature is written and reviewed before code; CI
  diffs the live schema against it.
- `/api/v1` versioning, cursor pagination, RFC 9457 problem details with stable error codes
  (`unbalanced_entry`, `period_locked`, `already_corrected`, …).
- Every POST that changes data takes an `Idempotency-Key`; a repeat returns the original response,
  so a double-tap or a retry never records something twice.

## Security and privacy

| Threat | Mitigation |
|---|---|
| One household reading another's data | Fail-closed tenant-scoped repositories, row-level security, isolation tests on every endpoint |
| A member seeing accounts they do not hold or pay for | `AccountVisibility` port; hidden lines are redacted server-side as "another household account" |
| Tampering with history | Immutable ledger rows, append-only tables, hash-chained audit log with a verification command |
| Replay or double submission | Idempotency keys with request fingerprints |
| Session theft, CSRF | Same-site BFF, HttpOnly Secure cookies, CSRF tokens, TOTP or passkeys, re-authentication for sensitive actions |
| Malicious uploads | Content sniffing, type allow-list, 25 MB limit, never executed or rendered server-side |
| Stolen storage | Per-document data keys wrapped by a per-household key held outside the database |
| Sensitive data in logs | Structured logging with an allow-list of fields; identifiers masked in audit records |

Truestead never initiates payments and never shares data with third parties without explicit consent.
Optional AI features use the owner's own API key, and identifiers are masked before anything leaves
the system.

## Testing strategy

| Layer | Tooling | Purpose |
|---|---|---|
| Unit | pytest | Domain rules, money, allocator, schedules |
| Property | Hypothesis state machines (10,000+ runs nightly) | Ledger always balances; reversals restore balances |
| Integration | pytest + Testcontainers PostgreSQL | Triggers, RLS, audit chain, storage, real SQL |
| Contract | schemathesis | The running API matches the OpenAPI contract |
| Isolation | pytest | Cross-household and cross-member access refused |
| Mutation | mutmut (nightly) | Tests actually catch bugs in ledger and money code |
| Front end | Vitest, Playwright | Components and end-to-end flows |
| Performance | pytest marker | Balance with supporting entries under 2 s on a 50,000-entry ledger |

The CI gate is **100% line and branch coverage** on both back end and front end, with every exception
justified in writing.

## Deployment

Docker Compose runs PostgreSQL, Redis, SeaweedFS, the API, the worker and the web app. Truestead is designed
for self-hosting by a single household first and is multi-tenant ready, but sign-up and billing are
out of scope.

## Document vault (F09)

- **Boundary:** `pfm.documents` imports only `pfm.common`, `pfm.audit.application` and
  `pfm.identity.application` (import-linter enforces it). Other modules call
  `pfm.documents.application` only.
- **Link-target registry:** the vault never knows other modules' tables. A module that owns
  records a document can prove registers a `LinkTarget` (`exists`, `labels`, `visible_to`) in its
  `apps.py`: the ledger registers `journal_entry`, `ledger_account` and `person`; accounts
  registers `financial_account` and `statement`. Every document-to-record relationship lives in
  the one `document_link` table, with an optional page or row.
- **Storing a file:** size limit, type by content, SHA-256 first, duplicate check, ClamAV scan
  (fail closed), envelope encryption, then one transaction for the row and its audit record.
  A database trigger makes stored content immutable.
- **Search:** text comes from the PDF text layer or local Tesseract OCR; a pure-Python tokeniser
  folds five scripts; each word becomes a keyed hash before it reaches PostgreSQL, and the text
  itself is stored sealed. Matching is whole-word.
- **Backup design:** a daily `age`-encrypted `pg_dump` plus a copy of new (already encrypted)
  objects to a second location, 90-day retention driven by purge tombstones, and a quarterly
  restore test. The server holds only the `age` public key. See
  [operations/document-vault-backup.md](operations/document-vault-backup.md).

## Categorisation, budgets and insights (F05)

Three modules, each with `domain`, `application`, `infrastructure` and `api` layers.

- **`pfm.categorisation`**: rules (owner, learned, assistant) plus a shipped starter set, payees and
  aliases, the engine, triage, learning from corrections. A posted entry reaches it through the
  ledger's `EntriesPosted` event, which only writes an outbox row (`CategorisationQueueItem`) inside the
  posting transaction; a Celery task categorises it after commit and a five-minute sweep recovers lost
  messages, so posting never fails because of categorisation. Only high-confidence results are applied,
  through the F01 tag write path (`ledger.application.categories.tag_line`, source `rule` with rule id and
  numeric confidence); everything else is a `Suggestion` and the line stays visible as uncategorised.
- **`pfm.budgets`**: budgets (household and personal; month, financial year, calendar year), roll-up over
  the category tree, rollover chains, the period-end summary and the alert state machine. Actuals always
  come from one ledger query, `ledger.application.queries.category_actuals`; budgets never store an
  actual.
- **`pfm.insights`**: recurring-payment detection, four unusual-spending detectors and UPI views. It reads
  payees only through `pfm.categorisation.application.public`.
- **Events:** the ledger publishes `CategoryTagged` (new in F05) beside `EntriesPosted`. F05 publishes
  `BudgetThresholdCrossed` and `UnusualSpendingRaised` for F10 (reminders), and offers
  `GET /budgets/period-summary` to F08. None of the three modules is imported by the ledger, accounts,
  identity, audit, documents or ingestion (import-linter enforces it).
- **Facts for matching:** the engine asks a `LineFactsProvider` port; its adapter uses
  `pfm.ingestion.application.facts.line_facts` (parsed UPI payee and UPI ID) and falls back to the entry
  description and a VPA pattern for hand-typed entries.

## Cash flow forecast (F11)

- **Engine.** `pfm.forecast.domain.engine.build_forecast(snapshot, parameters)` is pure and deterministic:
  `Decimal` money only, one rounding boundary (`q2`), largest-remainder splitting. A snapshot serialises to
  canonical JSON with a SHA-256 hash, so any stored run can be replayed to the same result.
- **Runs.** A run stores its snapshot and result hash. Only one run per household is `current`; a failed run
  is stored as `failed` and never replaces it, and the API then says the figures are stale and why. One run
  per household at a time (a Postgres advisory lock). Refreshes are debounced (15 s) from `EntriesPosted`.
- **Reading other modules.** Only through ports in `pfm.forecast.application.ports`. The real adapters read
  accounts, F01 recurring income, F10 obligations (which already include loan EMIs and card bills), F07 net
  worth and savings, and actual balances. Sources that do not exist yet are null adapters: the forecast says
  "not yet tracked" rather than counting them as zero. `.importlinter` enforces the application-layer-only rule.
- **Public interface.** `pfm.forecast.application.public` (`balance_projection`, `flags`, `six_month_position`,
  `year_end_savings`) for F07, F12, F13 and the assistant. F07's six-month tile reads it through the registry
  source `forecast`. Every DTO carries the label "projection" and its assumptions.
- **Visibility.** Items, flags and series are reduced to the accounts the caller can see; a household total is
  shown only to someone who can see every account in it.
- **Accuracy.** A weekly checkpoint stores the 30-day projection; a daily job measures those that are due
  against the real balance. The two accuracy tables are append-only.
- **No money movement.** A suggestion is guidance text. The only writes are plans and settings, plus
  creating an F01 recurring income item when the owner confirms a proposed salary.

## Tax planner (F14)

- **Engine.** `pfm.tax.domain.engine.compute(facts, rules, regime)` is pure: `Decimal` only, rounding where the
  rule set names it, both regimes computed from the same facts. Rates, slabs, limits and exemptions live in a
  declarative JSON rule set, validated by a JSON Schema and tied to its sources. The only rule set in the repository
  is a synthetic one with invented numbers.
- **Rule sets are shared, read-only reference data** (`tax_rule_set_version`), published only through the database
  function `tax_publish_rule_set`. A household approves a version by hash (an append-only approval row); a
  chartered accountant's verification is a separate row. Without an approved version no figures are produced
  (problem `no-approved-rule-set`).
- **Snapshots** freeze the inputs and the rule-set version; reproduction recomputes from them and compares, so a
  new rule set never changes an old estimate. A nightly task counts any that stop reproducing.
- **Reading other modules.** Only through ports in `pfm.tax.application.ports`; adapters in
  `infrastructure/ports_impl` read loans, investments and obligations, and a fake per port is used in tests.
  Sources that do not exist yet return nothing, and the estimate says it is provisional.
- **Privacy.** PAN and landlord PAN are field-encrypted and shown masked; audit records hold identifiers only. A
  member sees only their own tax details, the owner sees everyone's. The module files nothing and calls no network.

## EMI optimizer (F13)

- **Engine.** `pfm.optimizer.domain` is pure (it imports only `pfm.common`): capacity, tax effect per
  financial year, cost profiles, strategies, scoring and the month-by-month mode. Money is `Decimal`; a
  result serialises to canonical JSON with a SHA-256 `inputs_hash`, so a saved analysis can be reproduced
  from its stored snapshot and request (`engine_version` is stored and a change is labelled on reopen).
- **One simulator.** The optimizer has no amortisation code. It calls F05's pure, month-resolved
  `pfm.loans.application.simulator.simulate_state` (several dated prepayments on one loan) through the
  `Simulator` port; with one prepayment it gives exactly `calculators.part_payment`'s figures (a parity test).
- **Ports.** `pfm.optimizer.application.ports` names every input: loan book (F05), card EMI plans (F19),
  liquidity tiers and dues (F07), forecast low path and 12-month surplus (F11), debt health (F12), reminders
  (F10), emergency target, growth rates and tax context. `snapshot.build()` is the only code that calls them;
  a failing port becomes a note and an "Unknown" figure, never a zero. Where the owning feature does not exist
  yet (F08 goals, F14 tax planner, growth rates) a fallback reads the owner's own inputs and says so.
- **Stored data.** Saved analyses are append-only (a database trigger); removal is a separate state row, and
  restore works for 30 days. Plans keep only the owner's choices: progress is derived on read from the
  prepayments recorded in F05. A member sees only what they saved themselves, because a saved result names
  loans their own view might not show; the owner sees all.
- **No money movement.** Nothing here pays anything. Every result carries a disclaimer and its assumptions;
  the contract test fails if any schema property looks like a payment.
- **AI-assistant context (cross-plan ask for F21).** Optimizer tables are excluded from any assistant context
  unless the owner opts in: `pfm.optimizer.ai_context.EXCLUDED_TABLES` lists them and a boundary test pins
  the list. F21 must read that list rather than keep its own.
- **Cross-plan asks (T091 to T093).** F05 now ships the multi-prepayment simulator above (and should add
  lock-in, minimum prepayment, per-year maximum and permitted-option fields to the loan so the optimizer can
  use them); F14 takes over `domain/reference/tax_limits_v1.json` and the regime, marginal rate and 80C room
  (the `TaxContext` port flips `owns_inputs` and the owner-entered rows are then ignored); F11 supplies the
  low path and surplus (already read through `ForecastLowPath`); F10 supplies the monthly reminder (already
  an obligation of kind "other" owned by the optimizer).

## Asset register and warranty manager (F15)

`pfm.assets` is a leaf module: nothing imports it. It reaches the ledger only through
`pfm.ledger.application.assets_port`.

- **Cost** is computed from purchase links. Registering an asset posts a Derived reclassification
  from the spending line into the asset's account, so spending falls and net worth is unchanged. The
  original entry is never edited. An opening cost uses the opening-balance template. A loan that pays
  the seller lands in `SYS-LOAN-PURCHASE-PENDING` until the asset is registered.
- **Value** is a read model: your valuation, else a depreciation estimate, else Unknown. Unknown is
  never shown as zero or as cost. The assistant can only propose a valuation; a person accepts it.
- **Disposal** closes the asset's account into `SYS-ASSET-DISPOSAL` and keeps two figures apart: the
  result against cost, and the gain or loss against carried value (OQ1 is open). A return reverses
  the registration and puts the spending back; undoing a return capitalises it again.
- **Hand-overs:** F05 (loan disbursal account), F10 (pulls `/asset-reminders`), F07 (reads
  `/asset-values`), F18 (a read-mostly assistant principal; proposals only). Insurance (018) is a
  plain id on a cover until that feature lands. The coverage view is `/warranty-coverage` because
  `/coverage` belongs to accounts.
- **Reference data** (depreciation defaults, durable merchants) is JSON under
  `pfm/assets/domain/reference/`.

### F15 hand-overs to other features

- **F01 ledger:** three system accounts, `SYS-ASSETS`, `SYS-ASSETS-PENDING` and `SYS-ASSET-DISPOSAL` (the last added by migration 0017, which also bootstraps existing households). A reclassification between same-type system accounts is allowed for asset registration. All of it goes through `pfm.ledger.application.assets_port`.
- **F05 loans:** a loan disbursed to a seller posts to `SYS-LOAN-PURCHASE-PENDING`; registering the asset with `loan_disbursal` moves it into the asset's account.
- **F04 categorisation:** the asset suggestion rule reads the durable categories (Electronics, Appliances, Furniture, Vehicles) and the durable-merchant list; it listens to `EntriesPosted` and `CategoryTagged`.
- **F10 reminders:** pulls `/asset-reminders` (warranty, AMC and expiry items with their lead days). **F07 net worth:** reads `/asset-values`; unknown values are counted, never zero.
- **F18 assistant:** a distinct read-mostly principal (`X-Principal-Type: assistant`) that can only propose valuations; a person accepts. The research brief carries a closed field set.
- **F19 (EMI) and F22 (property):** a funding link stores the loan or card EMI id; property details carry co-owners and a sealed address.

## Property management (F22)

`pfm.properties` follows the usual layers (`api -> application -> infrastructure -> domain`); the
domain is pure Python and no other module imports it. It reaches other modules only through ports in
`application/ports.py`, bound at start-up in `infrastructure/wiring.py`: the asset register (names
and legal holders), the ledger (`pfm.ledger.application.property_port`), F10 obligations (the deposit
refund reminder) and reporting. An unbound port refuses with HTTP 503 rather than recording something
that never reached the ledger.

- **Cash basis.** Expected rent is a plan (`rent_due`). Rent is income only when a posted credit is
  matched to it, by reclassifying the credit to rental income. A surplus is a liability (rent
  received in advance) released as its month arrives. Deposits are liabilities, never income.
- **Property tag.** `line_property_tag` ties ledger lines to a property, unit and tenancy; the P&L
  reads those lines. Loan interest sits below net operating income and comes from tagged
  loan-interest entries.
- **Identifiers.** Tenant phone, PAN and ID numbers are AES-256-GCM encrypted with a per-household
  key, shown masked, and found through an HMAC blind index.
- **Guest portal.** Not built yet; see `docs/pending-work.md` under "## 019 Property".
