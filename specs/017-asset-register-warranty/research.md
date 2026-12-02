# Research: Asset Register & Warranty Manager (F15)

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Numbering note: the spec uses catalogue numbers (F01 Ledger, F02 Accounts, F03 Ingestion, F04
Categorisation, F05 Loans, F09 Vault, F10 Obligations, F16 Insurance, F19 Cards, F22 Property). Folders
use spec numbers (this feature is `017`, loans `007`, obligations `008`, net worth `010`, property
`019`, insurance `018`, cards `006`, ingestion `004`, categorisation `005`). This plan keeps the
catalogue numbers in prose.

Decisions that depend on a feature that has only a spec were accepted as the plan default by the
owner on 2 Dec 2026 (OQ2–OQ13 in plan.md); only OQ1 stays open.

## R1. Module placement: a new `pfm.assets` module

- **Decision**: A new module `pfm.assets` with four layers. It uses only `ledger.application`,
  `documents.application`, `identity.application`, `audit.application` and `pfm.common`. The ledger,
  vault and later features never import it. Later consumers (F07, F10, F16, F19-property) call
  `assets.application` read functions or subscribe to its events.
- **Rationale**: Principle VII; assets have their own lifecycle and rules (valuation, coverage,
  disposal). F22 must reuse the property record, so it must live in a module F22 can call, not inside
  a feature-specific module.
- **Alternatives**: put it in `accounts` (rejected: physical assets are not financial accounts;
  `accounts` would grow a second, unrelated domain).

## R2. Ledger model: cost in the ledger, value as a read model

- **Decision**: Each capitalised asset has its own ledger account (type `asset`, child of a new
  system parent `SYS-ASSETS`, `external_ref` = asset id, parties set from holders). The ledger
  balance of that account is the **recorded cost** (a fact). **Estimated current value is never
  posted.** It is a read model computed from the valuation history and the depreciation rule.
  Net worth (F07) takes asset value from `assets.application.values(as_of)` and the gap between value
  and cost is reported as revaluation ("other movements", FR-014), so F07 must exclude `SYS-ASSETS`
  children from its ledger-balance sum and add the asset values instead.
- **Rationale**: Principle II forbids inventing values; a monthly depreciation posting would write
  estimates into immutable history. FR-013 needs "unknown" to stay unknown, which a posted cost
  cannot express. F02 R5 posted FX revaluation to equity, but those rates are published facts; an
  owner's resale guess is not.
- **Alternatives**: post each accepted valuation as an adjustment to a `SYS-ASSET-REVAL` equity
  account (ledger balance then equals value, no F07 special case). Rejected because depreciation
  estimates would still need either postings or a special case, and unknown values would sit in the
  ledger at cost. Open question OQ1 (which figure reports treat as the gain) is still unanswered.

## R3. Registering from a purchase

- **Decision**: Registration posts one F01 `reclassification` entry per capitalised expense line:
  debit the asset's ledger account, credit the expense account the line was posted to, linked with a
  `reclassifies` EntryLink. The original entry is untouched. Partial capitalisation: the amount must
  be `> 0` and at most the line's *remaining capitalisable amount* = line amount − Σ capitalised
  against it (net of reversed reclassifications). One asset may take several lines (property price,
  stamp duty, registration paid on different days); one line may be shared by several assets (TV and
  wall mount). A pure function `capitalisable_remaining(line)` lives in the domain. The postings use
  the F01 rule that a locked-period source posts the reclassification in the earliest open period.
  Spending falls by the amount through the existing category tag on the line; no tag is edited.
- **Rationale**: FR-002, SC-002, Principle II ("asset purchases are not expenses"). Reuses F01's
  posting template; no new posting kind.
- **Alternatives**: edit the original category (rejected by F01). A new "asset purchase" entry kind
  (rejected: F01 already has `reclassification`; one template per event).

## R4. Cost components

- **Decision**: `AssetCostComponent` rows (kind: item_price, tax, delivery, installation, stamp_duty,
  registration, other; amount) decompose the cost. Invariant, enforced in the domain and by a deferred
  constraint trigger: Σ components = Σ posting links (reclassifications + opening posting + loan
  clearing reclassification) for the asset. Cost is never stored as a separate column; it is derived
  as that sum.
- **Rationale**: Principle I (one home); the flat example (₹75,00,000 + ₹5,25,000 + ₹30,000 =
  ₹80,55,000) needs the parts visible.
- **Alternatives**: free-form `cost` column plus components (two homes, can disagree).

## R5. Assets with no transaction (opening assets)

- **Decision**: Post the F01 opening-balance entry (Dr asset account, Cr Opening balance equity)
  dated at the household's tracking start date, not the purchase date. The asset keeps its own
  `purchase_date` and a `cost_source = owner_entered` label; status `Inferred`.
- **Rationale**: F01 opening balances are "as of a start date"; posting earlier would fall in
  periods without data. The purchase date is a property of the asset, not of the posting.
- **Alternatives**: post on the purchase date (rejected: before the books began; could hit locked
  periods).

## R6. Loan- or card-EMI-funded purchases

- **Decision**: Card purchase on EMI (F19): the purchase is already an expense on the card account, so
  the asset links to the EMI plan by id (`AssetFunding`, kind `card_emi`) and is capitalised exactly
  like any card purchase; the EMI conversion changes only the liability. Loan disbursed to a seller
  (F05): Owner-accepted (OQ2): F05 posts the disbursal as Dr `SYS-ASSETS-PENDING` ("Assets awaiting
  registration", a new system asset account) / Cr the loan; registration reclassifies from that
  account to the asset account. Both are assets, and F02's rule allows a same-type reclassification
  when one side is a system account. Funding link `loan` stores the F05 loan id. Cost is the full
  price (FR-004, US6 scenario 1).
- **Rationale**: Counted once, no income, no spending. F05's spec only says "recorded as the purchase
  of the asset (for F15)"; this account is the smallest thing that satisfies it.
- **Alternatives**: F05 debits the asset account directly (needs the asset to exist first; breaks
  "register after the fact"); F05 creates the asset (couples F05 to asset rules).
- Resolved: OQ2, owner decision 2 Dec 2026: accept plan default.

## R7. Holders and responsibility

- **Decision**: Same rule set as F02: `AssetHoldingVersion` and `AssetHoldingShare` (append-only,
  legal % and responsibility %, each summing to 100 per version, deferred constraint trigger). The
  share arithmetic uses `pfm.common.allocation` (already moved there by F02), so no import of
  `accounts`. The default view counts the viewer's responsibility share; a legal view exists.
  Visibility reuses F01 `LedgerAccountParty` for capitalised assets; warranty-only assets use
  holders directly through a visibility check in `assets.application`.
- **Rule for assets bought for someone else**: if the owner's responsibility share is 0%, registration
  defaults to *warranty-only* (the purchase stays spending, "gift given"); the owner can override by
  recording a non-zero responsibility share.
- **Rationale**: Principle I; spec edge case.
- **Alternatives**: reuse `accounts` tables (couples two modules; assets are not accounts).

## R8. Suggestions from large purchases

- **Decision**: A domain rule `should_suggest(line, settings, durable_categories, durable_merchants)`:
  expense line, not already capitalised or suggested, amount ≥ threshold (default ₹10,000.00,
  household setting), and either the line's current category is in the household's durable category
  set (default: the starter-tree nodes Electronics, Appliances, Furniture, Vehicles by
  `template_ref`) or the counterparty text matches the shared durable-merchant list. A handler on
  `EntriesPosted` evaluates new lines; a nightly sweep re-evaluates lines posted or re-categorised
  since the last cursor (categorisation may happen after posting). `AssetSuggestion` is unique on
  `line_id`; dismissal is permanent for that line, but registering by hand stays possible.
  Changing the threshold re-sweeps open candidates; dismissed ones stay dismissed.
- **Merchant list**: shared reference data `durable_merchants_v1.json` (seeded with Cellcronic, Acer,
  Samsung and common Indian retailers), matched on a normalised merchant string. Owner-accepted (OQ4): F04
  (categorisation) owns merchant identity; until it exists the rule matches normalised description
  text.
- **Rationale**: FR-006, SC-001. Suggestions never post anything (Principle VI).

## R9. Warranties, AMCs and the coverage rule

- **Decision**: One `AssetCover` table with `kind` in `manufacturer_warranty`, `extended_warranty`,
  `amc`. A pure function `coverage(covers, on_date)` returns the status and the chain:
  - `covered` when any cover has `start ≤ date ≤ end`; the chain lists covers in time order, merging
    overlaps, producing "covered by X until D1, then Y until D2";
  - `expiring` when covered and the last continuous cover ends within 60 days (adjustable);
  - `expired` when covers exist and none is current or future;
  - `unknown` when the asset has no cover recorded or a cover has no end date.
  Extended warranty "starts after" the manufacturer warranty by default (start = previous end + 1
  day), editable. Cost of an extended warranty or AMC is **spending**: only a link to the purchase
  transaction is stored (`AssetCoverPayment`), never a reclassification.
- **Rationale**: FR-007, FR-008, US3 scenario 1, spec assumption on services.
- **Alternatives**: separate tables for warranty and AMC (duplicates dates and documents; AMC-only
  fields are few: visits included, renewal cost).

## R10. Reminders through F10

- **Decision**: Assets does not send notifications. It publishes a pull interface
  `assets.application.reminders.upcoming(from, to)` returning dated items (kind, asset, due date,
  lead days, amount if known, renewable flag) for warranty ends, AMC renewals and vehicle expiries,
  (items shaped as `ReminderItem` in the contract). F10 creates its reminders and AMC-renewal obligations
  from this feed (dependency points F10 → assets, like the vault's `expiry.upcoming`). Lead times:
  warranty 30 days, AMC renewal 15, vehicle expiries 15, household-adjustable, with a per-item
  override. Until F10 exists the register shows a "Due soon" list in-app (always available, Principle
  X); the lead-time arithmetic is tested in `assets` itself.
- **Rationale**: FR-009, SC-003; keeps channel preference logic in F10 only (DRY). A renewal
  obligation is paid only when matched to a payment, which F10 owns.
- Resolved: F10 pulls this feed (OQ5, owner decision 2 Dec 2026: accept plan default).

## R11. Valuation

- **Decision**: `AssetValuation` is append-only: `value`, `method` in `owner_valuation`,
  `owner_market_quote`, `assistant_estimate` (accepted by the owner), `value_date`, `source` text
  (required), `status` `Inferred` (owner/assistant estimates) and `reason`. The *depreciation
  estimate* is **computed, never stored**: `value = round(cost × (1 − rate)^whole_years, 2)`, rate
  from the household override else the shared default, `whole_years` = completed years since the
  purchase date as of the date asked (so ₹60,000, 20%, 2 years = ₹38,400.00). Current value on date D:
  the latest stored valuation with `value_date ≤ D` if any, else the depreciation estimate if the
  category has a rate, else **unknown**. Property never depreciates. A stored valuation stays current
  until replaced (no automatic depreciation after it) and is flagged stale after 12 months
  (FR-015). Money uses `Decimal` and `ROUND_HALF_UP` to 2 places; the exponent is an integer, so no
  float and no fractional power are needed.
- **Rationale**: FR-011–FR-015, SC-005, SC-006. Whole years are hand-computable (SC-005) and match
  the spec example.
- **Alternatives**: fractional years or monthly steps (smoother, but needs a non-integer power and is
  harder to verify by hand). Resolved (owner decision 2 Dec 2026: accept plan default): OQ3 (whole years), OQ6 (category "other" has no default rate,
  so it is unknown until the owner enters a value or a rate).

## R12. Assistant-researched estimates (FR-012a)

- **Decision**: Two connector-facing endpoints, both authenticated as the assistant principal of F18:
  `GET /assets/{id}/research-brief` returns only what an estimate needs (category, make, model,
  variant, year, fuel type, odometer if recorded, state code from the registration, city and locality,
  property type and area, cost and date): no registration number, serial number, owner or holder
  names, account numbers or documents. `POST /assets/{id}/valuation-proposals` takes value, method
  note, source URL or name and date and stores an `AssetValuationProposal` in state `pending`. Only
  the owner's accept action (`POST /valuation-proposals/{id}/accept`, a human session) turns it into
  an `AssetValuation` with method `assistant_estimate`. Every brief, proposal, acceptance and
  rejection is audited. The assistant has no endpoint that writes a valuation directly.
- **Rationale**: Principle VI (guidance never changes records), X (no external sharing beyond the
  per-integration authorisation), FR-012a.
- Resolved: the assistant principal and sharing of the state code are accepted (OQ7); the transport is defined in F18's plan.

## R13. Reading invoices and warranty cards (FR-001a)

- **Decision**: Assets defines a port `AssetDocumentReader` returning field suggestions with
  confidence and page reference; the implementation lives in F03's module (built-in retailer readers,
  assistant-built deterministic readers, optional AI with the owner's key, per F03 FR-009a–g). The
  `POST /asset-document-readings` endpoint returns suggestions and stores nothing; the registration
  form shows them as editable suggestions, and the owner's confirmed values are what is saved. The
  invoice total is compared with the linked transaction amount; a difference is shown, never hidden.
  If no reader exists the endpoint returns a "no reader" problem and the form works by hand.
- **Rationale**: F03 owns extraction; assets must not grow a second extraction pipeline. Nothing is
  saved without confirmation (spec clarification).
- Resolved: the port signature is accepted as defined here (OQ8); F03's plan adopts it.

## R14. Documents

- **Decision**: Assets registers vault link targets `asset`, `asset_cover` and `asset_claim` in its
  `apps.py` (F09 R3). One invoice may link to several assets; links carry a role (`invoice`,
  `warranty_card`, `policy`, `certificate`, `other`) in the link's locator. Deleting a heavy-linked
  document is governed by the vault's impact preview. Closed assets keep every link (FR-019).
- **Rationale**: Principle II provenance; no document table in assets.

## R15. Vehicles and property

- **Decision**: Detail tables `VehicleDetails` and `PropertyDetails`, one row per asset of that
  category (check constraint on category). `AssetExpiry` rows (kind: insurance, pollution,
  registration, fitness, other) are append-only history; "renew" adds a row and supersedes the
  previous one. Registration number, chassis and serial numbers are field-level encrypted with a
  blind index and masked (last 4), using the F02 R4 helper; property address is a sealed text field.
  Insurance link: nullable `insurance_policy_id` (F16, UUID with no foreign key until F16 exists) and
  a policy document through the vault link with role `policy`. The property record carries what F22
  needs (type, address, area, units count nullable); F22 adds its own tables keyed by `asset_id` and
  never a second property record (FR-017).
- **Alternatives**: single wide asset table with nullable vehicle and property columns (rejected: poor
  integrity; check constraints become unreadable).

## R16. Disposal

- **Decision**: `AssetDisposal` (one per asset): type `sold`, `gifted`, `written_off`, `returned`,
  `replaced`; date; proceeds (for sold) or refund (for returned); recipient person/text (gifted);
  replacement asset id (replaced); `carried_value`, `carried_value_method`, `carried_value_date`
  snapshots; `gain_loss = proceeds − carried_value` (point-in-time evidence, like F02's cash-count
  figures; no report reads it as a balance). Posting, in one transaction with one idempotency key:
  1. *Sold*: reclassify the proceeds receipt line from its income account to the asset account
     (F01 reclassification, linked), so proceeds are not income;
  2. close the remaining ledger cost to system equity account `SYS-ASSET-DISPOSAL` ("Asset
     disposals"): Dr/Cr = cost − proceeds (zero the asset account). Gifted, written-off and replaced
     post the whole cost; the disposal `type` tells reports apart (gift given, loss on disposal).
  3. *Returned*: reverse the registration reclassification(s) through F01 reversal (earliest open
     period if locked) and match the refund receipt; no disposal account involved.
  The asset account is closed (F01 account state `closed`). Valuations, claims, covers and documents
  remain (FR-019).
  Two figures are always shown for a sale: the **recorded result against cost** (the ledger fact) and
  the **gain or loss against carried value** (the figure in US7, labelled as based on an estimate).
  A sale whose receipt has not been imported can be saved as `pending_proceeds`; the asset stays open
  and is closed when the receipt is matched.
- **Rationale**: US7 requires ₹40,000 against book value ₹2,80,000 while the ledger carries cost; both
  are true, so both are shown, labelled.
- **Open**: OQ1 (which figure is "the" gain). Resolved: OQ9 (tax treatment out of scope; F14 may need holding
  period, so purchase date and disposal date are kept).

## R17. Idempotency, concurrency and atomicity

- **Decision**: Every creating POST takes an Idempotency-Key. Registration, capitalisation, disposal
  and returns run in one database transaction that includes ledger postings and audit records, or
  none. Capitalising the same line twice concurrently is prevented by locking the source line's
  capitalisation row (`SELECT … FOR UPDATE` on the `AssetPurchaseLink` aggregate key by `line_id`).
- **Rationale**: Principle V "no partially posted data".

## R18. API shape and frontend

- **Decision**: `/api/v1` resources listed in [contracts/openapi.yaml](contracts/openapi.yaml).
  Routes: `/assets` (register with search and filters), `/assets/new`, `/assets/[id]` (tabs: Overview,
  Cover, Value, Documents, History, plus Vehicle or Property), `/assets/suggestions`, `/warranties`
  (coverage view), `/settings/assets`. Only existing inventory components are used (Table, Tabs, Card,
  Badge, FactStatusBadge, Freshness line, Money, Dialog, Combobox, Form layout, Empty State, Alert,
  Drawer). **No new component**: coverage text and valuation labels are compositions. Status is
  icon + word; stale valuations use the Freshness line; unknown value reads "Unknown — no valuation
  method" (never ₹0.00).
- **Rationale**: Principle XII, DESIGN_RULES §2 order of preference.

## R19. Test strategy (additions to F01 R17)

- **Unit** (plain Python, no ORM): `capitalisable_remaining`, cost-component sum, coverage rule,
  depreciation, current-value selection, suggestion rule, disposal arithmetic, lead-time dates.
- **Property (Hypothesis)**: Σ components = ledger cost for any sequence of registrations; capitalised
  never exceeds a line; registration leaves net worth unchanged and spending lower by exactly the
  capitalised amount; coverage status is monotone in the date; depreciation is non-increasing in
  years; a full dispose closes the asset account to zero; unknown is never converted to zero or cost.
- **Integration (real PostgreSQL)**: reclassification postings, locked-period fallback, share-sum
  trigger, component-sum trigger, RLS, closed asset account.
- **Contract** (schemathesis) against the OpenAPI file; **isolation** across households and members
  for every endpoint; **acceptance** tests for SC-001–SC-007 on a seeded household; Vitest and
  Playwright with axe for the screens; import-linter for the module contract.
- 100% line and branch coverage (Principle IX).

## R20. Reference data

- **Decision**: `depreciation_defaults_v1.json` (electronics 20, appliances 15, furniture 10,
  vehicle 15, property none) and `durable_merchants_v1.json`, both shared, read-only and versioned
  apart from tenant data (Principle XI). Household overrides are tenant rows.
