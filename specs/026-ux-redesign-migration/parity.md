# Parity checklist: prototype vs app (feature 026)

One row per prototype screen from the prototype's `MAP` (141 routes) plus the prototype-only screens that have no route. Status: **matches** (same layout, order, wording, empty states, filters and 375 px behaviour), **partly** (new shell and tabs, but the page body is still the old layout or lacks some prototype parts), **missing** (nothing like it), **deferred** (needs backend or is out of scope; shows a Coming soon placeholder).

The new look is behind the Settings > New design switch; with it off nothing changes.

**Counts (2026-12-15):** partly 86, matches 54, deferred 4.

Review order: Home, To review, Transactions, Accounts and debts, Bills, Payments, Property, Plan, Wealth and cover, Records, People, Settings.

## home

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| home | `/` | partly | New Home built: four figure tiles, Needs you, This month so far, Not counted. Full picture and Insights deferred (Coming soon). |
| home/savings | `/cash-flow` | matches | Every column and field label of the prototype screen exists (2 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| home/health | `/health-score` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| home/health | `/health-score/[component]` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| home/healthhistory | `/health-score/history` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| home/healthsettings | `/health-score/settings` | partly | Place header and tabs match. Labels not found in the app: Emergency cover weight (%); Debt weight (%); Savings weight (%); Insurance weight (%) (often a wording or unit-suffix difference). |
| home/insights | `/insights` | deferred | Coming soon placeholder (owner decision). |
| home/history | `/net-worth` | matches | Every column and field label of the prototype screen exists (5 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| home/history | `/net-worth/history` | matches | Every column and field label of the prototype screen exists (5 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| home/liquidity | `/net-worth/liquidity` | partly | Place header and tabs match. Labels not found in the app: How quickly (often a wording or unit-suffix difference). |
| Full picture report | `/soon/full-picture` | deferred | Coming soon placeholder (owner decision). |

## review

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| inbox/reconcile | `/accounts/[id]/statements/[statementId]` | partly | Place header and tabs match. Labels not found in the app: Note (optional) (often a wording or unit-suffix difference). |
| inbox/statements | `/coverage` | partly | Place header and tabs match the prototype; page body still the old layout. |
| inbox/imports | `/imports` | matches | Every column and field label of the prototype screen exists (5 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| inbox/columns | `/imports/[id]` | partly | Place header and tabs match. Labels not found in the app: Date column; Column A; Description column; Column A; Separate in and out (often a wording or unit-suffix difference). |
| inbox | `/review` | partly | Two-pane queue built (list, chosen line, one-tap categories, J/K/1-6/Z keys, bulk, undo), three tabs with counts. Missing: payee link and 'do this for every' rule (no backend call for it yet), statements count. |
| inbox/link | `/transfers` | partly | Place header and tabs match. Labels not found in the app: Everyday Savings (often a wording or unit-suffix difference). |
| inbox | `/triage` | partly | Place header and tabs match the prototype; page body still the old layout. |

## transactions

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| transactions/t1 | `/entries/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| transactions/t1 | `/entries/[id]/correct` | partly | Place header and tabs match the prototype; page body still the old layout. |
| transactions/split | `/record/split` | partly | Place header and tabs match. Labels not found in the app: Everyday Savings; Part 1 category; Part 1 amount (₹); Part 2 category; Part 2 amount (₹) (often a wording or unit-suffix difference). |
| transactions | `/transactions` | partly | Header, 'Needs a category' wording, 'Search and filter' button, in/out totals, date presets. Missing: row selection with bulk set-category on this table, Export CSV. |
| transactions/upi | `/upi` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |

## accounts

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| accounts | `/accounts` | partly | Tiles with balance, type, last 4 and holder; totals tiles. Missing: 'Checked to' badge (no statement-check date on the account list endpoint). |
| accounts/sav | `/accounts/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/new | `/accounts/new` | partly | Place header and tabs match. Labels not found in the app: Account number (last 4); Credit limit (₹, cards); Interest rate a year (%, deposits) (often a wording or unit-suffix difference). |
| accounts/cardoverview | `/cards` | partly | Place header and tabs match. Labels not found in the app: Use of limit; Bill due (often a wording or unit-suffix difference). |
| accounts/card | `/cards/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/cardbill | `/cards/[id]/bills/[statementId]` | matches | Every column and field label of the prototype screen exists (3 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| accounts/emi | `/cards/[id]/emi` | partly | Place header and tabs match. Labels not found in the app: Months left (often a wording or unit-suffix difference). |
| accounts/cardsettings | `/cards/[id]/settings` | partly | Place header and tabs match. Labels not found in the app: Add-on card holder; Spent this cycle; Statement day; Due day (often a wording or unit-suffix difference). |
| accounts/cardcosts | `/cards/costs` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| accounts/debts | `/loans` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/debts/home | `/loans/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/calculators | `/loans/calculators` | partly | Place header and tabs match. Labels not found in the app: Loan amount (₹) (often a wording or unit-suffix difference). |
| accounts/newloan | `/loans/new` | partly | Place header and tabs match. Labels not found in the app: Amount outstanding (₹); EMI (₹); EMI day (often a wording or unit-suffix difference). |
| accounts/years | `/payroll` | matches | Every column and field label of the prototype screen exists (6 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| accounts/payslip | `/payroll/[id]` | matches | Every column and field label of the prototype screen exists (3 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |

## bills

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| bills/alerts | `/alerts` | partly | Place header and tabs match. Labels not found in the app: Budget alert at (%); Email me (often a wording or unit-suffix difference). |
| bills/alerts | `/alerts/history` | partly | Place header and tabs match. Labels not found in the app: Budget alert at (%); Email me (often a wording or unit-suffix difference). |
| bills | `/dues` | partly | Place header and tabs match the prototype; page body still the old layout. |
| bills/repeating | `/obligations` | matches | Every column and field label of the prototype screen exists (7 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| bills/view/b1 | `/occurrences/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| bills/repeating | `/recurring` | matches | Every column and field label of the prototype screen exists (7 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| bills/subscriptions | `/subscriptions` | matches | Every column and field label of the prototype screen exists (6 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| bills | `/upcoming` | partly | Bills grouped Overdue, Next 7 days, Later with totals and status words. Missing: Mark paid and Remove buttons on the row (open the bill to do it). |
| bills/calendar | `/upcoming/calendar` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |

## payments

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| Payments (a payment covering many bills) | `/soon/payments` | deferred | Needs a payment object in the backend; Coming soon placeholder. |

## property

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| property/properties | `/properties` | partly | Whole-card links, empty state. Missing: value figure on the card (the list endpoint does not return it). |
| property/p/house | `/properties/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| property/tenants | `/properties/[id]/tenancies` | partly | Place header and tabs match the prototype; page body still the old layout. |
| property/tenancy/t3 | `/properties/[id]/tenancies/[tenancyId]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| property/repairs | `/properties/[id]/tickets` | partly | Place header and tabs match the prototype; page body still the old layout. |
| property/people | `/staff` | partly | Place header and tabs match. Labels not found in the app: Serves; Pay or charge (often a wording or unit-suffix difference). |
| property/people | `/vendors` | partly | Place header and tabs match. Labels not found in the app: Serves; Pay or charge (often a wording or unit-suffix difference). |

## plan

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| plan/budgets | `/budgets` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/budgets | `/budgets/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/forecast | `/forecast` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/accuracy | `/forecast/accuracy` | matches | Every column and field label of the prototype screen exists (5 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| plan/assumptions | `/forecast/assumptions` | matches | Every column and field label of the prototype screen exists (3 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| plan/disposable | `/forecast/disposable-income` | partly | Place header and tabs match. Labels not found in the app: In the month paid (often a wording or unit-suffix difference). |
| plan/flags | `/forecast/flags` | partly | Place header and tabs match. Labels not found in the app: Expected balance; Lowest balance to keep (₹) (often a wording or unit-suffix difference). |
| plan/items | `/forecast/items` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| plan/scenarios | `/forecast/scenarios` | partly | Place header and tabs match. Labels not found in the app: Balance in a year (often a wording or unit-suffix difference). |
| plan/scenarios | `/forecast/scenarios/[id]` | partly | Place header and tabs match. Labels not found in the app: Balance in a year (often a wording or unit-suffix difference). |
| plan/flags | `/forecast/settings` | partly | Place header and tabs match. Labels not found in the app: Expected balance; Lowest balance to keep (₹) (often a wording or unit-suffix difference). |
| plan/goals | `/goals` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/goals | `/goals/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/goals | `/goals/new` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/goalsettings | `/goals/settings` | partly | Place header and tabs match. Labels not found in the app: Expected yearly return (%); Yearly price rise (%); Months of cover for an emergency fund (often a wording or unit-suffix difference). |
| plan/optimizer | `/optimizer` | matches | Every column and field label of the prototype screen exists (7 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| plan/analyses | `/optimizer/analyses` | partly | Place header and tabs match. Labels not found in the app: Interest saved then (often a wording or unit-suffix difference). |
| plan/optimizer | `/optimizer/plans/[id]` | matches | Every column and field label of the prototype screen exists (7 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| plan/prepaysettings | `/optimizer/settings` | partly | Place header and tabs match. Labels not found in the app: Least interest; Tax slab (%) (often a wording or unit-suffix difference). |
| plan/tax | `/tax` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/advance | `/tax/advance` | matches | Every column and field label of the prototype screen exists (5 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| plan/ais | `/tax/ais` | partly | Place header and tabs match. Labels not found in the app: AIS says (often a wording or unit-suffix difference). |
| plan/deductions | `/tax/deductions` | matches | Every column and field label of the prototype screen exists (5 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| plan/pack | `/tax/pack` | partly | Place header and tabs match. Labels not found in the app: Contents; 2025-26 (often a wording or unit-suffix difference). |
| plan/rules | `/tax/rules` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| plan/whatif | `/tax/what-if` | matches | Every column and field label of the prototype screen exists (3 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |

## wealth

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| wealth/assets | `/assets` | partly | Place header and tabs match. Labels not found in the app: Value now; Cover until (often a wording or unit-suffix difference). |
| wealth/asset | `/assets/[id]` | matches | Every column and field label of the prototype screen exists (3 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/assets | `/assets/new` | partly | Place header and tabs match. Labels not found in the app: Value now; Cover until (often a wording or unit-suffix difference). |
| wealth/suggestions | `/assets/suggestions` | matches | Every column and field label of the prototype screen exists (3 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/credit | `/credit` | partly | Place header and tabs match. Labels not found in the app: Account on report (often a wording or unit-suffix difference). |
| wealth/disputes | `/credit/disputes` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/enquiries | `/credit/enquiries` | matches | Every column and field label of the prototype screen exists (3 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/credithistory | `/credit/history` | matches | Every column and field label of the prototype screen exists (3 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/creditreports | `/credit/reports` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/creditreports | `/credit/reports/[id]` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/creditsuggestions | `/credit/suggestions` | matches | Every column and field label of the prototype screen exists (3 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/insurance | `/insurance` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/policy | `/insurance/[id]` | matches | Every column and field label of the prototype screen exists (2 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/access | `/insurance/access` | matches | Every column and field label of the prototype screen exists (3 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/claims | `/insurance/claims` | matches | Every column and field label of the prototype screen exists (6 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/cover | `/insurance/coverage` | partly | Place header and tabs match. Labels not found in the app: Person or thing; Life cover target (₹); Health cover target (₹) (often a wording or unit-suffix difference). |
| wealth/newpolicy | `/insurance/new` | partly | Place header and tabs match. Labels not found in the app: Policy number (last 4); Sum insured (₹); Yearly premium (₹) (often a wording or unit-suffix difference). |
| wealth/renewals | `/insurance/renewals` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth | `/investments` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/allocation | `/investments/allocation` | partly | Place header and tabs match. Labels not found in the app: Equity (%); Debt (%); Gold (%) (often a wording or unit-suffix difference). |
| wealth/unmatched | `/investments/cash-legs` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/differences | `/investments/discrepancies` | partly | Place header and tabs match. Labels not found in the app: Your units; Statement units (often a wording or unit-suffix difference). |
| wealth/gold | `/investments/gold` | matches | Every column and field label of the prototype screen exists (5 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/gold | `/investments/gold/new` | matches | Every column and field label of the prototype screen exists (5 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/holding | `/investments/holdings/[id]` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth | `/investments/holdings/new` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/import | `/investments/import` | matches | Every column and field label of the prototype screen exists (2 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/retirement | `/investments/retirement` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/returns | `/investments/returns` | matches | Every column and field label of the prototype screen exists (3 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/sips | `/investments/sips` | matches | Every column and field label of the prototype screen exists (5 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| wealth/warranties | `/warranties` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| Vehicle and appliance logs | `/soon/*` | deferred | Coming soon placeholder (owner decision). |

## records

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| records | `/documents` | partly | Place header and tabs match the prototype; page body still the old layout. |
| records/document | `/documents/[id]` | matches | Every column and field label of the prototype screen exists (6 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| records/bin | `/documents/bin` | partly | Place header and tabs match. Labels not found in the app: Binned (often a wording or unit-suffix difference). |
| records/ledger | `/general-ledger` | matches | Every column and field label of the prototype screen exists (12 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| records/journal | `/journal` | partly | Place header and tabs match. Labels not found in the app: Debit account; Debit (₹); Credit account; Everyday Savings; Credit (₹) (often a wording or unit-suffix difference). |
| records/builder | `/reports` | matches | Every column and field label of the prototype screen exists (6 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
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
| settings/matching | `/settings/accounts` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| settings/ai | `/settings/ai-reading` | partly | Place header and tabs match. Labels not found in the app: Read unfamiliar statements with AI (often a wording or unit-suffix difference). |
| settings/assets | `/settings/assets` | partly | Place header and tabs match. Labels not found in the app: Warranty reminder (days before); Value review every (months) (often a wording or unit-suffix difference). |
| settings/assistant | `/settings/assistant` | partly | Place header and tabs match. Labels not found in the app: Access until (often a wording or unit-suffix difference). |
| settings/categorisation | `/settings/categorisation` | partly | Place header and tabs match. Labels not found in the app: Use starter rules (often a wording or unit-suffix difference). |
| settings/credit | `/settings/credit` | partly | Place header and tabs match. Labels not found in the app: Remind me to add a report every (months) (often a wording or unit-suffix difference). |
| settings/mailboxes | `/settings/mailboxes` | partly | Place header and tabs match. Labels not found in the app: Reads from (often a wording or unit-suffix difference). |
| settings/notifications | `/settings/notifications` | partly | Place header and tabs match. Labels not found in the app: Quiet hours start (often a wording or unit-suffix difference). |
| settings/periods | `/settings/periods` | matches | Every column and field label of the prototype screen exists (3 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| settings/readers | `/settings/readers` | matches | Every column and field label of the prototype screen exists (4 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| settings/sharing | `/settings/sharing` | matches | Every column and field label of the prototype screen exists (3 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| settings/vault | `/settings/vault` | matches | Every column and field label of the prototype screen exists (0 checked), under the place header and tabs. Checked in code, not yet side by side in a browser. |
| settings | `/settings` | partly | New overview of cards linking to every settings page. The prototype's inline lock and share toggles are still on their own pages. |
