# Parity checklist: prototype vs app (feature 026)

One row per prototype screen from the prototype's `MAP` (140 routes) plus the prototype-only screens that have no route. Status: **matches** (same layout, order, wording, empty states, filters and 375 px behaviour), **partly** (new shell and tabs, but the page body is still the old layout or lacks some prototype parts), **missing** (nothing like it), **deferred** (needs backend or is out of scope; shows a Coming soon placeholder).

The new look is behind the Settings > New design switch; with it off nothing changes.

**Counts (2026-12-15):** partly 139, deferred 4.

Review order: Home, To review, Transactions, Accounts and debts, Bills, Payments, Property, Plan, Wealth and cover, Records, People, Settings.

## home

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| home | `/` | partly | New Home built: four figure tiles, Needs you, This month so far, Not counted. Full picture and Insights deferred (Coming soon). |
| home/savings | `/cash-flow` | partly | Place header and tabs match the prototype; page body still the old layout. |
| home/health | `/health-score` | partly | Place header and tabs match the prototype; page body still the old layout. |
| home/health | `/health-score/[component]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| home/healthhistory | `/health-score/history` | partly | Place header and tabs match the prototype; page body still the old layout. |
| home/healthsettings | `/health-score/settings` | partly | Place header and tabs match the prototype; page body still the old layout. |
| home/insights | `/insights` | deferred | Coming soon placeholder (owner decision). |
| home/history | `/net-worth` | partly | Place header and tabs match the prototype; page body still the old layout. |
| home/history | `/net-worth/history` | partly | Place header and tabs match the prototype; page body still the old layout. |
| home/liquidity | `/net-worth/liquidity` | partly | Place header and tabs match the prototype; page body still the old layout. |
| Full picture report | `/soon/full-picture` | deferred | Coming soon placeholder (owner decision). |

## review

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| inbox/reconcile | `/accounts/[id]/statements/[statementId]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| inbox/statements | `/coverage` | partly | Place header and tabs match the prototype; page body still the old layout. |
| inbox/imports | `/imports` | partly | Place header and tabs match the prototype; page body still the old layout. |
| inbox/columns | `/imports/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| inbox | `/review` | partly | Two-pane queue built (list, chosen line, one-tap categories, J/K/1-6/Z keys, bulk, undo), three tabs with counts. Missing: payee link and 'do this for every' rule (no backend call for it yet), statements count. |
| inbox/link | `/transfers` | partly | Place header and tabs match the prototype; page body still the old layout. |
| inbox | `/triage` | partly | Place header and tabs match the prototype; page body still the old layout. |

## transactions

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| transactions/t1 | `/entries/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| transactions/t1 | `/entries/[id]/correct` | partly | Place header and tabs match the prototype; page body still the old layout. |
| transactions/split | `/record/split` | partly | Place header and tabs match the prototype; page body still the old layout. |
| transactions | `/transactions` | partly | Header, 'Needs a category' wording, 'Search and filter' button, in/out totals, date presets. Missing: row selection with bulk set-category on this table, Export CSV. |
| transactions/upi | `/upi` | partly | Place header and tabs match the prototype; page body still the old layout. |

## accounts

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| accounts | `/accounts` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/sav | `/accounts/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/new | `/accounts/new` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/cardoverview | `/cards` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/card | `/cards/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/cardbill | `/cards/[id]/bills/[statementId]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/emi | `/cards/[id]/emi` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/cardsettings | `/cards/[id]/settings` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/cardcosts | `/cards/costs` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/debts | `/loans` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/debts/home | `/loans/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/calculators | `/loans/calculators` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/newloan | `/loans/new` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/years | `/payroll` | partly | Place header and tabs match the prototype; page body still the old layout. |
| accounts/payslip | `/payroll/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |

## bills

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| bills/alerts | `/alerts` | partly | Place header and tabs match the prototype; page body still the old layout. |
| bills/alerts | `/alerts/history` | partly | Place header and tabs match the prototype; page body still the old layout. |
| bills | `/dues` | partly | Place header and tabs match the prototype; page body still the old layout. |
| bills/repeating | `/obligations` | partly | Place header and tabs match the prototype; page body still the old layout. |
| bills/view/b1 | `/occurrences/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| bills/repeating | `/recurring` | partly | Place header and tabs match the prototype; page body still the old layout. |
| bills/subscriptions | `/subscriptions` | partly | Place header and tabs match the prototype; page body still the old layout. |
| bills | `/upcoming` | partly | Bills grouped Overdue, Next 7 days, Later with totals and status words. Missing: Mark paid and Remove buttons on the row (open the bill to do it). |
| bills/calendar | `/upcoming/calendar` | partly | Place header and tabs match the prototype; page body still the old layout. |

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
| property/people | `/staff` | partly | Place header and tabs match the prototype; page body still the old layout. |
| property/people | `/vendors` | partly | Place header and tabs match the prototype; page body still the old layout. |

## plan

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| plan/budgets | `/budgets` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/budgets | `/budgets/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/forecast | `/forecast` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/accuracy | `/forecast/accuracy` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/assumptions | `/forecast/assumptions` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/disposable | `/forecast/disposable-income` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/flags | `/forecast/flags` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/items | `/forecast/items` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/scenarios | `/forecast/scenarios` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/scenarios | `/forecast/scenarios/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/flags | `/forecast/settings` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/goals | `/goals` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/goals | `/goals/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/goals | `/goals/new` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/goalsettings | `/goals/settings` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/optimizer | `/optimizer` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/analyses | `/optimizer/analyses` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/optimizer | `/optimizer/plans/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/prepaysettings | `/optimizer/settings` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/tax | `/tax` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/advance | `/tax/advance` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/ais | `/tax/ais` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/deductions | `/tax/deductions` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/pack | `/tax/pack` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/rules | `/tax/rules` | partly | Place header and tabs match the prototype; page body still the old layout. |
| plan/whatif | `/tax/what-if` | partly | Place header and tabs match the prototype; page body still the old layout. |

## wealth

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| wealth/assets | `/assets` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/asset | `/assets/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/assets | `/assets/new` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/suggestions | `/assets/suggestions` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/credit | `/credit` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/disputes | `/credit/disputes` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/enquiries | `/credit/enquiries` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/credithistory | `/credit/history` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/creditreports | `/credit/reports` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/creditreports | `/credit/reports/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/creditsuggestions | `/credit/suggestions` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/insurance | `/insurance` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/policy | `/insurance/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/access | `/insurance/access` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/claims | `/insurance/claims` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/cover | `/insurance/coverage` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/newpolicy | `/insurance/new` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/renewals | `/insurance/renewals` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth | `/investments` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/allocation | `/investments/allocation` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/unmatched | `/investments/cash-legs` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/differences | `/investments/discrepancies` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/gold | `/investments/gold` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/gold | `/investments/gold/new` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/holding | `/investments/holdings/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth | `/investments/holdings/new` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/import | `/investments/import` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/retirement | `/investments/retirement` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/returns | `/investments/returns` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/sips | `/investments/sips` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/warranties | `/warranties` | partly | Place header and tabs match the prototype; page body still the old layout. |
| Vehicle and appliance logs | `/soon/*` | deferred | Coming soon placeholder (owner decision). |

## records

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| records | `/documents` | partly | Place header and tabs match the prototype; page body still the old layout. |
| records/document | `/documents/[id]` | partly | Place header and tabs match the prototype; page body still the old layout. |
| records/bin | `/documents/bin` | partly | Place header and tabs match the prototype; page body still the old layout. |
| records/ledger | `/general-ledger` | partly | Place header and tabs match the prototype; page body still the old layout. |
| records/journal | `/journal` | partly | Place header and tabs match the prototype; page body still the old layout. |
| records/builder | `/reports` | partly | Place header and tabs match the prototype; page body still the old layout. |
| records/reports | `/reports/categories` | partly | Place header and tabs match the prototype; page body still the old layout. |
| records/saved | `/reports/saved` | partly | Place header and tabs match the prototype; page body still the old layout. |
| records/shared | `/s/[token]` | partly | Stands outside the shell; check against prototype later. |
| records/books | `/trial-balance` | partly | Place header and tabs match the prototype; page body still the old layout. |

## people

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| people | `/payees` | partly | Place header and tabs match the prototype; page body still the old layout. |
| people/household | `/people` | partly | Place header and tabs match the prototype; page body still the old layout. |
| people/rules | `/rules` | partly | Place header and tabs match the prototype; page body still the old layout. |
| people/merge | `/rules/payees` | partly | Place header and tabs match the prototype; page body still the old layout. |
| people/proposals | `/rules/proposals` | partly | Place header and tabs match the prototype; page body still the old layout. |

## settings

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| settings/signin | `/(auth)/sign-in` | partly | Stands outside the shell; check against prototype later. |
| settings/designsystem | `/(dev)/design-system` | partly | Stands outside the shell; check against prototype later. |
| settings/matching | `/settings/accounts` | partly | Place header and tabs match the prototype; page body still the old layout. |
| settings/ai | `/settings/ai-reading` | partly | Place header and tabs match the prototype; page body still the old layout. |
| settings/assets | `/settings/assets` | partly | Place header and tabs match the prototype; page body still the old layout. |
| settings/assistant | `/settings/assistant` | partly | Place header and tabs match the prototype; page body still the old layout. |
| settings/categorisation | `/settings/categorisation` | partly | Place header and tabs match the prototype; page body still the old layout. |
| settings/credit | `/settings/credit` | partly | Place header and tabs match the prototype; page body still the old layout. |
| settings/mailboxes | `/settings/mailboxes` | partly | Place header and tabs match the prototype; page body still the old layout. |
| settings/notifications | `/settings/notifications` | partly | Place header and tabs match the prototype; page body still the old layout. |
| settings/periods | `/settings/periods` | partly | Place header and tabs match the prototype; page body still the old layout. |
| settings/readers | `/settings/readers` | partly | Place header and tabs match the prototype; page body still the old layout. |
| settings/sharing | `/settings/sharing` | partly | Place header and tabs match the prototype; page body still the old layout. |
| settings/vault | `/settings/vault` | partly | Place header and tabs match the prototype; page body still the old layout. |
