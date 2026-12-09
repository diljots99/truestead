# 024 plan

## Constitution check
Principle VI (guidance never moves money): no payment endpoints; associations record meaning only.
Single-tenant RLS via `tenant_table_ops`. Constitution IX: 100% line and branch coverage on changed
code. Money as decimals. Owner-only writes via `require_owner`. Audit via `record_audit`.
Layers: api -> application -> infrastructure -> domain; domain stays pure.

## Backend (modules `categorisation` and `accounts`)
The UPI id registry is in `accounts` (the layer rules forbid accounts importing categorisation);
categorisation uses it through `accounts.application.upi_ids`.
- `domain/upi_ids.py` (pure): `normalise_upi_id`, `valid_upi_id`, `normalise_role(s)`, balance
  maths (`balance_delta`, `running_balance`), `fit_portions`.
- `accounts`: model `UpiId` (`account_upi_id`) + migration `0010_upi_ids`; `categorisation`: payee notes/roles, `EntryAssociation` and the alias backfill in `0003_counterparties`.
- `accounts/application/upi_ids.py`: add / list / move / remove, own-account lookup
  `own_account_map()`; audit each change.
- `application/payees.py`: `resolve` consults UPI ids first (own account -> flag, person ->
  attach); `list_page` (search, role, ordering, paging; annotated counts, constant queries);
  `payee_json` gains upi_ids, name_variants, notes, roles, balance; `update_payee` takes notes and
  roles; merge/unmerge move the new things; `seed_from_entries`; `rescan_upi_id`.
- `application/associations.py`: add, update, remove, list for an entry, per-person list with
  running balance; portion check against the entry amount (ledger application).
- `api`: `GET /payees` paged (legacy shape kept when no `page` is given), `PATCH /payees/{id}`
  (notes, roles), `GET /payees/{id}/entries`, `GET /payees/{id}/balance`, `POST /payees/seed`,
  `POST/DELETE /payees/{id}/upi-ids`, `PATCH /upi-ids/{id}` (move), `POST /upi-ids/{id}/rescan`,
  `GET/POST /entries/{id}/associations`, `DELETE /associations/{id}`.
- `accounts`: `GET/POST/DELETE /financial-accounts/{id}/upi-ids` (visibility as the account);
  matching `candidates.load` reads `own_account_map`; `domain/matching.py` adds reason `own_upi`
  (pure, the map is passed in as data); outside-transfer rows carry the own-account hint.

## Frontend
- `/payees` page + `components/payees/PayeesTable.tsx` (DataTable), `PayeeDetail`,
  `MergePayee`, `AssociationsEditor`; account page section `AccountUpiIds`; nav entry.
- `lib/payees.ts` (types, labels, balance wording). Typed client from the bundled contract.

## Performance
List: one query for the page (annotated entry count and last seen), one for aliases, one for UPI
ids, one for balances: four however many people. Own-UPI detection in matching: one extra query.

## Consistency analysis (speckit-analyze)
Every requirement R1 to R16 maps to a task in tasks.md; no task lacks a requirement; the contract
lists every new operation; no constitution conflict found. Risk: `cat_payee_alias` (upper case)
and `cat_upi_id` (lower case) hold the same VPAs; resolution reads only `cat_upi_id`, the alias
rows are legacy and only moved on merge.
