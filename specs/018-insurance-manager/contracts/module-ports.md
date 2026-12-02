# Module Ports: Insurance Manager (F16)

Contracts between `pfm.insurance` and other modules (Principle VII). Ports in the first table are defined
in `insurance.application.ports` and implemented by adapters in `insurance.infrastructure`; the other
module owns the real function. The second table is what F16 offers. Types are DTOs (frozen dataclasses);
no model or ORM object crosses a port. Ports marked **proposed** depend on a feature that has no plan yet
(plan.md Q1, Q10, Q11, resolved by owner decision 2 Dec 2026: accept plan default). The proposed shape is
binding for F16; those features' plans must provide it, and only the adapter changes if their interface
differs in detail.

## Ports F16 uses

| Port | Owner | Function | Notes |
|---|---|---|---|
| `LedgerPort` | ledger (F01) | `create_policy_asset_account(tenant, name, parties) → account_id` | created on first save of a savings policy; parties follow proposer and payer |
| | | `reclassify_to_policy_asset(entry_id, account_id) → entry_id` | F01 `reclassification`, Derived |
| | | `post_claim_receivable(claim_id, expense_entry_ids, amount) → entry_id` | new `claim_receivable` template |
| | | `post_claim_settlement(claim_id, credit_entry_id, amount) → entry_id` | new `claim_settlement` |
| | | `post_claim_writeback(claim_id, amount, category) → entry_id` | new `claim_writeback` |
| | | `post_policy_proceeds(policy_account_id, receiving_entry_id, cost, proceeds) → list[entry_id]` | transfer plus gain or charge (Q3) |
| | | `get_entry(entry_id) → EntryView` | amount, date, payee text, posted flag, parties |
| | | `account_balance(account_id, as_of) → Money` | policy cost |
| | | `candidate_entries(account_filter, window, text, amount) → list[EntryView]` | premium match candidates (until F10 supplies them) |
| `ObligationsPort` **proposed** | F10 (008) | `upsert_obligation(spec) → obligation_id` | spec: title, kind `insurance_premium` or `insurance_renewal`, due date, amount, payer, reminder offsets, link back-reference |
| | | `on_match(callback)` | F10 reports a candidate or confirmed match (obligation id, entry id, amount); F16 writes the `PremiumPayment` |
| | | `raise_alert(type, dedupe_key, policy_ref, due_date)` | types: `premium_unmatched`, `lapse_risk_urgent`, `may_have_lapsed`, `renewal_30`, `renewal_7`, `stated_value_stale`; content minimised, no number (R14) |
| | | `cancel_alerts(dedupe_prefix)` | on matching payment, void, renewal or closing event |
| `DocumentsPort` | documents (F09) | `link(document_id, owner_ref)`, `get_metadata(document_id)` | vault documents on policies, claims, events |
| `AssetsPort` **proposed** | F15 (017) | `list_assets(viewer) → list[AssetRef]`, `get_asset(id) → AssetRef` | id, label, type (motor, home, gadget), holder person |
| `ReaderPort` **proposed** | F03 (004) | `read(document_id, kind) → ReaderResult(fields, reader, confidence)` | follows F03 FR-009a–g; returns suggestions only |
| `LoansPort` | F05 (007) | `outstanding_for_owner(as_of) → Money or Unknown` | rule-of-thumb loans input; sum of loans the owner is responsible for per F05's responsibility shares (Q4) |
| `IncomePort` | F07 (010) | `annual_income(person_or_household, as_of) → Money or Unknown` | F07's definition of annual income |
| `PeoplePort` | identity | `get_person`, `list_people`, `is_owner(user)`, `relationship(person_a, person_b)`, `age_on(person, date)` | |
| `Audit` | audit | `record(action, subject, before, after)` | same transaction |
| `Clock` | common | `today()` | household time zone (F01 R15) |

## Functions F16 offers

| Function | Consumer | Returns |
|---|---|---|
| `insurance.application.cover_for_asset(asset_id, as_of)` | F15 (017) | linked active policies, insurer name, end date, or uninsured since |
| `insurance.application.policy_values(as_of)` | F07 (010) | per savings policy: latest stated value, as-of date, source, stale flag; Unknown entries listed |
| `insurance.application.premiums_for_tax(financial_year, person_id)` | F14 (016) | see openapi `TaxPremium` (R18) |
| `insurance.application.upcoming_premiums(window)` | F11 (012) and F10 | due date, amount, policy label, payer |
| `insurance.application.coverage_summary()` | F12 (013), F18 (021) | read-only facts (cover per person, uninsured assets); never advice |
| Domain events | any | `PolicyStatusChanged`, `PremiumMatched`, `PolicyClosed`, `ClaimSettled` (published after commit) |

## Boundary rules

- import-linter contract `insurance-isolation`: `pfm.insurance.domain` imports nothing from Django or
  another module; `pfm.insurance.application` imports other modules only under `ports`; adapters in
  `insurance.infrastructure` may import another module's `application` package and nothing deeper.
- No other module imports `pfm.insurance` except its `application` package.
- The access resolver is the single place that decides visibility. Consumers calling the functions above
  receive data already restricted to the calling user's role.
