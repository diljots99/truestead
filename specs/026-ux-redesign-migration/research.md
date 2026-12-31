# Research: what the prototype has, what the app has, what is missing

Sources: `UX_RESEARCH_AND_DESIGN/reports` (00, 06, 09, 13, 17, 20, 21), the prototype page, and a check of
`frontend/src/app` and `backend/pfm` on `main` (15 Dec 2026). Nothing here is user-tested.

## 1. Screen coverage (checked by script)
The prototype's "Where everything is" table lists 140 old addresses. `frontend/src/app` has 140 `page.tsx` files. The two
lists are identical: no screen is missing from the map and no map entry points at a screen that is gone.

New places by number of screens: Wealth and cover 31, Plan 26, Accounts and debts 15, Settings 14, Home 10, Records 10,
Bills 9, Property 7, To review 7, Transactions 5, People 5, Record 1.

Depth in the prototype: **Working** (flow runs on sample data with its main rules): Bills, Payments, Property, Tenants
and rent, Deposits, Utilities, Appliances, Vehicles, Owner/holder/payer, Repairs and staff, Full picture report,
Totals, Review, Transactions, Record, Accounts, Loans, Budgets, Goals. **Laid out only** (data and main action, rules
not simulated): sign-in and sessions, mailboxes, readers, vault, AI reading, categorisation, assistant, notification,
asset and credit settings, credit, health score, insights, net worth history, forecast, tax, prepayment optimiser, card
pages, EMI plans, investment sub-pages, assets and warranties, insurance sub-pages, documents, report builder, ledger,
journal, imports, mapping, reconcile, transfer linking, payee merging, proposed rules.

## 2. Shell and navigation
| Item | Prototype | App today (checked) | Gap |
|---|---|---|---|
| Destinations | 12 | 8 groups, 54 links in one column | rebuild shell |
| Current-page marker | yes | none (`aria-current` not in `AppShell.tsx`) | add |
| Below 1024 px | bottom bar + More | sidebar hidden, nothing replaces it | add |
| Find anything (Ctrl+K) | yes | none | new component |
| Account page | transactions first, tabs | holder form first (the transactions table now has a balance column since PR 81) | restructure |
| To review | one queue | Categorise, Review, Rules, Transfers separate | merge, keep rules |
| Stacked rows on phones | yes | table scrolls sideways | change shared table |
| Undo instead of confirm | yes | confirm dialogs | per action, only where reversible |
| Filter bar and date presets on every list | yes | per page | one shared pattern |
| Density, theme | yes | both already exist | none |

## 3. Features in the prototype with no backend today
| Feature | Today in the backend | Work needed |
|---|---|---|
| Net worth including loans, cards, investments | only the accounts module reports into net worth (`accounts/infrastructure/apps.py`); loans, cards and investments do not (UX-001) | contributors for each, or an "Incomplete" flag |
| One payment covering many bills, in part | matching exists per bank line (`obligations/application/matching.py`) | a payment object, one call for many |
| Custom split of one bill | one responsible person per obligation | per-bill shares |
| Fuel log, service and repair log, cost of ownership | assets have covers, AMC visits, valuations, vehicle details, expiries; no fuel or service log | new models |
| Payer different from who bears the cost | one responsible person per obligation | payer and bearer, settle-up balances |
| Utility billing, meter readings, move-out settlement, rent matching screens | backend has them; no screen calls them | screens only |
| Fine roles and access (13 areas, four levels, scopes, outside people, access log) | owner, member, guest (with expiry); one owner | new models and server-side checks |
| One-page Full picture report | reports built one at a time | new report |
| Insights page with findings and what-if | insights module exists; not this page | new screens, maybe new rules |

## 4. Things the prototype only simulates
Finer roles, scopes and "preview as"; drafts (session only); reminders (shown, not sent); settle-up (no real transfer);
export, save and share (confirm, do nothing); month locking (not on every older action); search over transactions
(prototype filters sample data).

## 5. Findings from the audit that are code fixes, not design (reports 06)
UX-006 Record lists loans and funds as "Paid from"; UX-008 raw labels such as "epf employee"; UX-009 repeated amount in
Review; UX-010 a 403 on early sign-in reads as wrong password; UX-011 fonts redirect to sign-in; UX-014 one contrast
failure. UX-015 (prerender random) was fixed or not reproducible in production (PR 83).

## 6. Risks
- The prototype is 637 KB of hand-written script and invented data; none of it is reusable as code, only as a design.
- Its score (80 of 100) was set by its author; no user, screen-reader, phone, zoom or Firefox/Safari test was done.
- The earlier owner request for Payroll in the sidebar conflicts with the prototype's D9 (open question FR-016).
- Roles in the prototype exceed what the backend can enforce; showing them would imply protection that does not exist.

## 7. Decisions needed from the owner
FR-016 Payroll placement; FR-017 whether the new-feature pages belong to this migration; FR-018 whether fine access is in
scope now.
