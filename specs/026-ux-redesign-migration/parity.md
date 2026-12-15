# Parity checklist: prototype vs app (feature 026)

One row per prototype screen from the prototype's `MAP` (156 routes) plus the prototype-only screens that have no route. Status: **built** (the page body was rebuilt from the prototype's markup with real data; **not yet compared side by side in a browser**, because the app cannot be run from this workspace, so nothing is marked "matches"), **partly** (new shell, place header and tabs; the page body is still the app's own layout), **deferred** (no backend; layout built with an honest "not stored yet" note).

The new look is behind the Settings > New design switch; with it off nothing changes.

**Counts (2026-12-15):** partly 136, built 20.

Review order: Home, To review, Transactions, Accounts and debts, Bills, Payments, Property, Plan, Wealth and cover, Records, People, Settings.

## home

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| home | `/` | built | Rebuilt from the prototype's home summary: four figure tiles, Needs you, This month so far, Full picture link, Not counted. Not compared side by side in a browser (the app cannot be run from this workspace). |
| home/savings | `/cash-flow` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (2 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| home/health | `/health-score` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| home/health | `/health-score/[component]` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| home/healthhistory | `/health-score/history` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| home/healthsettings | `/health-score/settings` | partly | Place header and tabs match. Labels not found in the app: Emergency cover weight (%); Debt weight (%); Savings weight (%); Insurance weight (%) (often a wording or unit-suffix difference). |
| home/insights | `/insights` | partly | Real page (recurring and unusual spending) under the Insights tab; body is the app's own layout. |
| home/history | `/net-worth` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (5 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| home/history | `/net-worth/history` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (5 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| home/liquidity | `/net-worth/liquidity` | partly | Place header and tabs match. Labels not found in the app: How quickly (often a wording or unit-suffix difference). |
| home/fullpicture | `/full-picture` | built | Built from real data: stat tiles, assets, liabilities, income, expenses, checks. Save/export/share not available. |

## review

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| inbox/reconcile | `/accounts/[id]/statements/[statementId]` | partly | Place header and tabs match. Labels not found in the app: Note (optional) (often a wording or unit-suffix difference). |
| inbox/statements | `/coverage` | partly | Place header and tabs match the prototype; page body still the old layout. |
| inbox/imports | `/imports` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (5 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| inbox/columns | `/imports/[id]` | partly | Place header and tabs match. Labels not found in the app: Date column; Column A; Description column; Column A; Separate in and out (often a wording or unit-suffix difference). |
| inbox | `/review` | built | Rebuilt: two-pane queue, keys, bulk, undo, counts. Not built: payee link and 'do this for every' (no endpoint). Not compared side by side in a browser (the app cannot be run from this workspace). |
| inbox/link | `/transfers` | partly | Place header and tabs match. Labels not found in the app: Everyday Savings (often a wording or unit-suffix difference). |
| inbox | `/triage` | partly | Place header and tabs match the prototype; page body still the old layout. |

## transactions

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| transactions/t1 | `/entries/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| transactions/t1 | `/entries/[id]/correct` | partly | Place header and tabs match the prototype; page body still the old layout. |
| transactions/split | `/record/split` | partly | Place header and tabs match. Labels not found in the app: Everyday Savings; Part 1 category; Part 1 amount (₹); Part 2 category; Part 2 amount (₹) (often a wording or unit-suffix difference). |
| transactions | `/transactions` | built | Rebuilt wording, filters, in/out totals, bulk set-category, Export CSV (browser-made). Not compared side by side in a browser (the app cannot be run from this workspace). |
| transactions/upi | `/upi` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |

## accounts

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| accounts | `/accounts` | partly | Tiles with balance, type, last 4 and holder; totals tiles. Missing: 'Checked to' badge (no statement-check date on the account list endpoint). |
| accounts/sav | `/accounts/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/new | `/accounts/new` | partly | Place header and tabs match. Labels not found in the app: Account number (last 4); Credit limit (₹, cards); Interest rate a year (%, deposits) (often a wording or unit-suffix difference). |
| accounts/cardoverview | `/cards` | partly | Place header and tabs match. Labels not found in the app: Use of limit; Bill due (often a wording or unit-suffix difference). |
| accounts/card | `/cards/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/cardbill | `/cards/[id]/bills/[statementId]` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (3 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| accounts/emi | `/cards/[id]/emi` | partly | Place header and tabs match. Labels not found in the app: Months left (often a wording or unit-suffix difference). |
| accounts/cardsettings | `/cards/[id]/settings` | partly | Place header and tabs match. Labels not found in the app: Add-on card holder; Spent this cycle; Statement day; Due day (often a wording or unit-suffix difference). |
| accounts/cardcosts | `/cards/costs` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| accounts/debts | `/loans` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/debts/home | `/loans/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/calculators | `/loans/calculators` | partly | Place header and tabs match. Labels not found in the app: Loan amount (₹) (often a wording or unit-suffix difference). |
| accounts/newloan | `/loans/new` | partly | Place header and tabs match. Labels not found in the app: Amount outstanding (₹); EMI (₹); EMI day (often a wording or unit-suffix difference). |
| accounts/years | `/payroll` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (6 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| accounts/payslip | `/payroll/[id]` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (3 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |

## bills

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| bills/alerts | `/alerts` | partly | Place header and tabs match. Labels not found in the app: Budget alert at (%); Email me (often a wording or unit-suffix difference). |
| bills/alerts | `/alerts/history` | partly | Place header and tabs match. Labels not found in the app: Budget alert at (%); Email me (often a wording or unit-suffix difference). |
| bills | `/dues` | partly | Place header and tabs match the prototype; page body still the old layout. |
| bills/repeating | `/obligations` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (7 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| bills/view/b1 | `/occurrences/[id]` | built | Rebuilt bill page: stats, details, payments for this bill, reminders; breakdown and split shown as not stored yet. Not compared side by side in a browser (the app cannot be run from this workspace). |
| bills/repeating | `/recurring` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (7 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| bills/subscriptions | `/subscriptions` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (6 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| bills | `/upcoming` | built | Rebuilt as the prototype's grouped bill list (Overdue, Next 7 days, Later) under 'To pay'. Not compared side by side in a browser (the app cannot be run from this workspace). |
| bills/calendar | `/upcoming/calendar` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| bills/paid | `/upcoming/paid` | built | New: Paid bills list in the same layout. |
| bills/all | `/upcoming/all` | built | New: All bills list in the same layout. |

## payments

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| payments | `/payments` | built | Built: list with header, New payment button and empty state. Payments are not stored by the backend, so the list is empty with an honest note. |
| payments/new | `/payments/new` | built | Built: paid-from, how, date, reference, bill table with tick and amount, spread total, running sum. Record is refused with a note (no backend). |
| payments/view/pm1 | `/payments/[id]` | partly | Built: not-found layout only (no stored payments). |

## property

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| property/properties | `/properties` | built | Rebuilt as whole-card links with value. Not compared side by side in a browser (the app cannot be run from this workspace). |
| property/p/house | `/properties/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| property/tenants | `/properties/[id]/tenancies` | partly | Place header and tabs match the prototype; page body still the old layout. |
| property/tenancy/t3 | `/properties/[id]/tenancies/[tenancyId]` | built | Summary rebuilt: back link, stats, tenant and agreement cards; rent-ledger, bills, deposit tabs still the app layout; lock-in and tenant view not stored. Not compared side by side in a browser (the app cannot be run from this workspace). |
| property/repairs | `/properties/[id]/tickets` | partly | Place header and tabs match the prototype; page body still the old layout. |
| property/people | `/staff` | partly | Place header and tabs match. Labels not found in the app: Serves; Pay or charge (often a wording or unit-suffix difference). |
| property/people | `/vendors` | partly | Place header and tabs match. Labels not found in the app: Serves; Pay or charge (often a wording or unit-suffix difference). |
| property/overview | `/property` | built | Built from real data: stat tiles, Needs you, Rent this month. |
| property/tenants | `/property/tenants` | built | Built from real data: tenants table. |
| property/rent | `/property/rent` | built | Built from real data: stats, rent-by-month grid, overdue ageing. Missing: receipts table, advance held, match-a-credit. |
| property/deposits | `/property/deposits` | built | Built from real data: held figures and table. |
| property/utilities | `/property/utilities` | built | Built: meters table from real data. Shared-bill calculator not built (no backend). |
| property/tenantbills | `/property/tenant-bills` | partly | Built layout; combined tenant bills are not stored (no backend). |
| property/repairs | `/property/repairs` | built | Built from real data: repairs across properties. |
| property/appliances | `/property/appliances` | partly | Layout and honest note; appliance logs are not stored (no backend). |

## plan

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| plan/budgets | `/budgets` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/budgets | `/budgets/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/forecast | `/forecast` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/accuracy | `/forecast/accuracy` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (5 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| plan/assumptions | `/forecast/assumptions` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (3 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| plan/disposable | `/forecast/disposable-income` | partly | Place header and tabs match. Labels not found in the app: In the month paid (often a wording or unit-suffix difference). |
| plan/flags | `/forecast/flags` | partly | Place header and tabs match. Labels not found in the app: Expected balance; Lowest balance to keep (₹) (often a wording or unit-suffix difference). |
| plan/items | `/forecast/items` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| plan/scenarios | `/forecast/scenarios` | partly | Place header and tabs match. Labels not found in the app: Balance in a year (often a wording or unit-suffix difference). |
| plan/scenarios | `/forecast/scenarios/[id]` | partly | Place header and tabs match. Labels not found in the app: Balance in a year (often a wording or unit-suffix difference). |
| plan/flags | `/forecast/settings` | partly | Place header and tabs match. Labels not found in the app: Expected balance; Lowest balance to keep (₹) (often a wording or unit-suffix difference). |
| plan/goals | `/goals` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/goals | `/goals/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/goals | `/goals/new` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/goalsettings | `/goals/settings` | partly | Place header and tabs match. Labels not found in the app: Expected yearly return (%); Yearly price rise (%); Months of cover for an emergency fund (often a wording or unit-suffix difference). |
| plan/optimizer | `/optimizer` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (7 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| plan/analyses | `/optimizer/analyses` | partly | Place header and tabs match. Labels not found in the app: Interest saved then (often a wording or unit-suffix difference). |
| plan/optimizer | `/optimizer/plans/[id]` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (7 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| plan/prepaysettings | `/optimizer/settings` | partly | Place header and tabs match. Labels not found in the app: Least interest; Tax slab (%) (often a wording or unit-suffix difference). |
| plan/tax | `/tax` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/advance | `/tax/advance` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (5 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| plan/ais | `/tax/ais` | partly | Place header and tabs match. Labels not found in the app: AIS says (often a wording or unit-suffix difference). |
| plan/deductions | `/tax/deductions` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (5 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| plan/pack | `/tax/pack` | partly | Place header and tabs match. Labels not found in the app: Contents; 2025-26 (often a wording or unit-suffix difference). |
| plan/rules | `/tax/rules` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| plan/whatif | `/tax/what-if` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (3 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |

## wealth

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| wealth/assets | `/assets` | built | Rebuilt: Cost and Value now tiles, table with Kind, Cost, Value now, Cover until, Dispose link. Not compared side by side in a browser. |
| wealth/asset | `/assets/[id]` | built | Rebuilt: value, cost and cover tiles, history table (purchase and valuation only), valuation form, disposal. Service visits, who funded it and claims are not stored on an asset (inline note). |
| wealth/assets | `/assets/new` | built | Real register form under the Assets sub-navigation. |
| wealth/suggestions | `/assets/suggestions` | built | Rebuilt as the prototype table with Add as asset and Dismiss. |
| wealth/credit | `/credit` | built | Rebuilt: latest score tiles, accounts to check with match state, open flags. |
| wealth/disputes | `/credit/disputes` | built | Rebuilt as table. Raising a dispute and marking one resolved are not available (inline note). |
| wealth/enquiries | `/credit/enquiries` | built | Rebuilt as table. |
| wealth/credithistory | `/credit/history` | built | Rebuilt as a dated table of scores per bureau. |
| wealth/creditreports | `/credit/reports` | built | Rebuilt as table with Open link. Adding a report is done from Documents (link given). |
| wealth/creditreports | `/credit/reports/[id]` | built | Rebuilt: score tile, what to look at, accounts on the report. |
| wealth/creditsuggestions | `/credit/suggestions` | built | Rebuilt as table with the reason behind each and Done and Dismiss. |
| wealth/insurance | `/insurance` | built | Rebuilt as the policies table. Premium a year is not on the list; each row links to the policy page for premiums. |
| wealth/policy | `/insurance/[id]` | built | Rebuilt: cover and term tiles, waiting periods table, premiums. Adding a policy year is not stored (not shown). |
| wealth/access | `/insurance/access` | built | Rebuilt as table with Remove. Sharing with a new person is not available (inline note). |
| wealth/claims | `/insurance/claims` | built | Rebuilt as table. Starting a claim and marking one settled are not available (inline note). |
| wealth/cover | `/insurance/coverage` | built | Rebuilt: people against Life, Health, Personal accident, Critical illness, assets, targets. Saving targets is not available (inline note). |
| wealth/newpolicy | `/insurance/new` | built | Real policy form under the Insurance sub-navigation. |
| wealth/renewals | `/insurance/renewals` | built | Rebuilt as table. Premium and a Renewed action are not available. |
| wealth | `/investments` | built | Rebuilt: Put in, Worth, Gain tiles and holdings table with Add value link. |
| wealth/allocation | `/investments/allocation` | built | Rebuilt as the Now, Value, Target, Difference table with the target editor. |
| wealth/unmatched | `/investments/cash-legs` | built | Rebuilt as table with Link buttons. Amount column not available from the API. |
| wealth/differences | `/investments/discrepancies` | built | Rebuilt as table with Accept and keep buttons. |
| wealth/gold | `/investments/gold` | built | Rebuilt as table with loan actions. Who holds it is not on the holding (shows a note). |
| wealth/gold | `/investments/gold/new` | built | Real gold form under the Investments sub-navigation. |
| wealth/holding | `/investments/holdings/[id]` | built | Rebuilt: value and cost tiles, lots table, transactions, purchase and corporate action forms, value form. |
| wealth | `/investments/holdings/new` | built | Real holding form under the Investments sub-navigation. |
| wealth/import | `/investments/import` | built | Real uploader under the Investments sub-navigation. A list of past imports is not available (inline note). |
| wealth/retirement | `/investments/retirement` | built | Rebuilt as table. |
| wealth/returns | `/investments/returns` | built | Rebuilt as the two-column table for the whole portfolio. A return per holding is not stored (inline note). |
| wealth/sips | `/investments/sips` | built | Rebuilt as table with This month state. Adding and stopping a SIP is not stored (inline note). |
| wealth/warranties | `/warranties` | built | Rebuilt as table with Ends and Renew link. |
| wealth/vehicles | `/assets/vehicles` | built | Built list from vehicle assets; fuel, service, value and cost logs not stored (no backend). |

## records

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| records | `/documents` | partly | Place header and tabs match the prototype; page body still the old layout. |
| records/document | `/documents/[id]` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (6 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| records/bin | `/documents/bin` | partly | Place header and tabs match. Labels not found in the app: Binned (often a wording or unit-suffix difference). |
| records/ledger | `/general-ledger` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (12 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| records/journal | `/journal` | partly | Place header and tabs match. Labels not found in the app: Debit account; Debit (₹); Credit account; Everyday Savings; Credit (₹) (often a wording or unit-suffix difference). |
| records/builder | `/reports` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (6 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| records/reports | `/reports/categories` | partly | Place header and tabs match the prototype; page body still the old layout. |
| records/saved | `/reports/saved` | partly | Place header and tabs match. Labels not found in the app: Last run (often a wording or unit-suffix difference). |
| records/shared | `/s/[token]` | partly | Stands outside the shell; check against prototype later. |
| records/books | `/trial-balance` | partly | Place header and tabs match the prototype; page body still the old layout. |

## people

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| people | `/payees` | partly | Place header and tabs match the prototype; page body still the old layout. |
| people/household | `/people` | partly | Place header and tabs match the prototype; page body still the old layout. |
| people/rules | `/rules` | partly | Place header and tabs match the prototype; page body still the old layout. |
| people/merge | `/rules/payees` | partly | Place header and tabs match. Labels not found in the app: Name seen; Owed to you (often a wording or unit-suffix difference). |
| people/proposals | `/rules/proposals` | partly | Place header and tabs match. Labels not found in the app: When text contains; Set category; Would match (often a wording or unit-suffix difference). |

## settings

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| settings/signin | `/(auth)/sign-in` | partly | Stands outside the shell; check against prototype later. |
| settings/designsystem | `/(dev)/design-system` | partly | Stands outside the shell; check against prototype later. |
| settings/matching | `/settings/accounts` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| settings/ai | `/settings/ai-reading` | partly | Place header and tabs match. Labels not found in the app: Read unfamiliar statements with AI (often a wording or unit-suffix difference). |
| settings/assets | `/settings/assets` | partly | Place header and tabs match. Labels not found in the app: Warranty reminder (days before); Value review every (months) (often a wording or unit-suffix difference). |
| settings/assistant | `/settings/assistant` | partly | Place header and tabs match. Labels not found in the app: Access until (often a wording or unit-suffix difference). |
| settings/categorisation | `/settings/categorisation` | partly | Place header and tabs match. Labels not found in the app: Use starter rules (often a wording or unit-suffix difference). |
| settings/credit | `/settings/credit` | partly | Place header and tabs match. Labels not found in the app: Remind me to add a report every (months) (often a wording or unit-suffix difference). |
| settings/mailboxes | `/settings/mailboxes` | partly | Place header and tabs match. Labels not found in the app: Reads from (often a wording or unit-suffix difference). |
| settings/notifications | `/settings/notifications` | partly | Place header and tabs match. Labels not found in the app: Quiet hours start (often a wording or unit-suffix difference). |
| settings/periods | `/settings/periods` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (3 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| settings/readers | `/settings/readers` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| settings/sharing | `/settings/sharing` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (3 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| settings/vault | `/settings/vault` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (0 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| settings | `/settings` | built | New overview of cards linking to every settings page. Not compared in a browser. |
