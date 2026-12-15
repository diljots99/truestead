# Parity checklist: prototype vs app (feature 026)

One row per prototype screen from the prototype's `MAP` (140 routes) plus the prototype-only screens that have no route. Status: **matches** (same layout, order, wording, empty states, filters and 375 px behaviour), **partly** (new shell and tabs, but the page body is still the old layout or lacks some prototype parts), **missing** (nothing like it), **deferred** (needs backend or is out of scope; shows a Coming soon placeholder).

The new look is behind the Settings > New design switch; with it off nothing changes.

**Counts (2026-12-15):** partly 139, deferred 4.

Review order: Home, To review, Transactions, Accounts and debts, Bills, Payments, Property, Plan, Wealth and cover, Records, People, Settings.

## home

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| home | `/` | partly | New Home built: four figure tiles, Needs you, This month so far, Not counted. Full picture and Insights deferred (Coming soon). |
| home/savings | `/cash-flow` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| home/health | `/health-score` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| home/health | `/health-score/[component]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| home/healthhistory | `/health-score/history` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| home/healthsettings | `/health-score/settings` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| home/insights | `/insights` | deferred | Coming soon placeholder (owner decision). |
| home/history | `/net-worth` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| home/history | `/net-worth/history` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| home/liquidity | `/net-worth/liquidity` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| Full picture report | `/soon/full-picture` | deferred | Coming soon placeholder (owner decision). |

## review

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| inbox/reconcile | `/accounts/[id]/statements/[statementId]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| inbox/statements | `/coverage` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| inbox/imports | `/imports` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| inbox/columns | `/imports/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| inbox | `/review` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| inbox/link | `/transfers` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| inbox | `/triage` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |

## transactions

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| transactions/t1 | `/entries/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| transactions/t1 | `/entries/[id]/correct` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| transactions/split | `/record/split` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| transactions | `/transactions` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| transactions/upi | `/upi` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |

## accounts

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| accounts | `/accounts` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| accounts/sav | `/accounts/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| accounts/new | `/accounts/new` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| accounts/cardoverview | `/cards` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| accounts/card | `/cards/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| accounts/cardbill | `/cards/[id]/bills/[statementId]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| accounts/emi | `/cards/[id]/emi` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| accounts/cardsettings | `/cards/[id]/settings` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| accounts/cardcosts | `/cards/costs` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| accounts/debts | `/loans` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| accounts/debts/home | `/loans/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| accounts/calculators | `/loans/calculators` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| accounts/newloan | `/loans/new` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| accounts/years | `/payroll` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| accounts/payslip | `/payroll/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |

## bills

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| bills/alerts | `/alerts` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| bills/alerts | `/alerts/history` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| bills | `/dues` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| bills/repeating | `/obligations` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| bills/view/b1 | `/occurrences/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| bills/repeating | `/recurring` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| bills/subscriptions | `/subscriptions` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| bills | `/upcoming` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| bills/calendar | `/upcoming/calendar` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |

## payments

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| Payments (a payment covering many bills) | `/soon/payments` | deferred | Needs a payment object in the backend; Coming soon placeholder. |

## property

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| property/properties | `/properties` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| property/p/house | `/properties/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| property/tenants | `/properties/[id]/tenancies` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| property/tenancy/t3 | `/properties/[id]/tenancies/[tenancyId]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| property/repairs | `/properties/[id]/tickets` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| property/people | `/staff` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| property/people | `/vendors` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |

## plan

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| plan/budgets | `/budgets` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/budgets | `/budgets/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/forecast | `/forecast` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/accuracy | `/forecast/accuracy` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/assumptions | `/forecast/assumptions` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/disposable | `/forecast/disposable-income` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/flags | `/forecast/flags` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/items | `/forecast/items` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/scenarios | `/forecast/scenarios` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/scenarios | `/forecast/scenarios/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/flags | `/forecast/settings` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/goals | `/goals` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/goals | `/goals/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/goals | `/goals/new` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/goalsettings | `/goals/settings` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/optimizer | `/optimizer` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/analyses | `/optimizer/analyses` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/optimizer | `/optimizer/plans/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/prepaysettings | `/optimizer/settings` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/tax | `/tax` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/advance | `/tax/advance` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/ais | `/tax/ais` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/deductions | `/tax/deductions` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/pack | `/tax/pack` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/rules | `/tax/rules` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| plan/whatif | `/tax/what-if` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |

## wealth

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| wealth/assets | `/assets` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/asset | `/assets/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/assets | `/assets/new` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/suggestions | `/assets/suggestions` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/credit | `/credit` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/disputes | `/credit/disputes` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/enquiries | `/credit/enquiries` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/credithistory | `/credit/history` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/creditreports | `/credit/reports` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/creditreports | `/credit/reports/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/creditsuggestions | `/credit/suggestions` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/insurance | `/insurance` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/policy | `/insurance/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/access | `/insurance/access` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/claims | `/insurance/claims` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/cover | `/insurance/coverage` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/newpolicy | `/insurance/new` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/renewals | `/insurance/renewals` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth | `/investments` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/allocation | `/investments/allocation` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/unmatched | `/investments/cash-legs` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/differences | `/investments/discrepancies` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/gold | `/investments/gold` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/gold | `/investments/gold/new` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/holding | `/investments/holdings/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth | `/investments/holdings/new` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/import | `/investments/import` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/retirement | `/investments/retirement` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/returns | `/investments/returns` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/sips | `/investments/sips` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| wealth/warranties | `/warranties` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| Vehicle and appliance logs | `/soon/*` | deferred | Coming soon placeholder (owner decision). |

## records

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| records | `/documents` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| records/document | `/documents/[id]` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| records/bin | `/documents/bin` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| records/ledger | `/general-ledger` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| records/journal | `/journal` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| records/builder | `/reports` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| records/reports | `/reports/categories` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| records/saved | `/reports/saved` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| records/shared | `/s/[token]` | partly | Stands outside the shell; check against prototype later. |
| records/books | `/trial-balance` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |

## people

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| people | `/payees` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| people/household | `/people` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| people/rules | `/rules` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| people/merge | `/rules/payees` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| people/proposals | `/rules/proposals` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |

## settings

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| settings/signin | `/(auth)/sign-in` | partly | Stands outside the shell; check against prototype later. |
| settings/designsystem | `/(dev)/design-system` | partly | Stands outside the shell; check against prototype later. |
| settings/matching | `/settings/accounts` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| settings/ai | `/settings/ai-reading` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| settings/assets | `/settings/assets` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| settings/assistant | `/settings/assistant` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| settings/categorisation | `/settings/categorisation` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| settings/credit | `/settings/credit` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| settings/mailboxes | `/settings/mailboxes` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| settings/notifications | `/settings/notifications` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| settings/periods | `/settings/periods` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| settings/readers | `/settings/readers` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| settings/sharing | `/settings/sharing` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
| settings/vault | `/settings/vault` | partly | Old layout inside the new shell and tabs; page body not yet rebuilt to the prototype. |
