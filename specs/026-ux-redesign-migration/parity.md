# Parity checklist: prototype vs app (feature 026)

One row per prototype screen from the prototype's `MAP` (156 routes) plus the prototype-only screens that have no route. Status: **built** (the page body was rebuilt from the prototype's markup with real data; **not yet compared side by side in a browser**, because the app cannot be run from this workspace, so nothing is marked "matches"), **partly** (new shell, place header and tabs; the page body is still the app's own layout), **deferred** (no backend; layout built with an honest "not stored yet" note).

The new look is behind the Settings > New design switch; with it off nothing changes.

**Counts:** recount after all place branches are merged.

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
| property/p/house | `/properties/[id]` | built | Rebuilt with the prototype's eleven sections (overview, units and tenants, rent, deposits, utilities with the shared-bill calculator, bill shares, bills, repairs with record and start/done, appliances, profit and loss, record and documents). Not stored: rent amount, bills and appliances linked to a property, owner split of each bill. Not compared side by side in a browser (the app cannot be run from this workspace). |
| property/tenants | `/properties/[id]/tenancies` | built | Shows the property's Units and tenants section (units with tenant and vacancy, tenants with owed now and status). Rent amount and due day are not stored. Not compared side by side in a browser (the app cannot be run from this workspace). |
| property/tenancy/t3 | `/properties/[id]/tenancies/[tenancyId]` | built | All five sections: summary; rent ledger with receipts, receipt maker and late fee rule; tenant bills (real, draft/issue/void); deposit and move-out settlement with the prototype's refund arithmetic; what the tenant sees (preview, tenant sign-in not stored). Not stored: waive a charge, deposit movement history, rent amount, increase, lock-in and notice. Not compared side by side in a browser (the app cannot be run from this workspace). |
| property/repairs | `/properties/[id]/tickets` | built | Shows the property's Repairs section with approve, start and mark done, and Record a repair. Raised date, vendor and cost are not stored. Not compared side by side in a browser (the app cannot be run from this workspace). |
| property/people | `/staff` | built | Staff and vendors table (name, role, serves, pay or charge, state) from the staff and vendors endpoints, with Add staff or a vendor. Which property a person serves is not stored. Not compared side by side in a browser (the app cannot be run from this workspace). |
| property/people | `/vendors` | built | Same Staff and vendors table as /staff. Not compared side by side in a browser (the app cannot be run from this workspace). |
| property/overview | `/property` | built | Built from real data: stat tiles, Needs you, Rent this month. |
| property/tenants | `/property/tenants` | built | Built from real data: tenants table. |
| property/rent | `/property/rent` | built | Built from real data: stats incl. advance held, rent-by-month grid, overdue ageing, receipts table, Match a bank credit to rent (real endpoint). Receipts list shows receipt number, period and amount (the payment records behind the prototype's applied-to column are not stored). Not compared side by side in a browser (the app cannot be run from this workspace). |
| property/deposits | `/property/deposits` | built | Built from real data: held figures and table. |
| property/utilities | `/property/utilities` | built | Meters table and the shared-bill calculator (prototype's maths, preview only, keeps nothing; saved charges are on each property's Utilities tab). Not stored: previous and latest readings in the list, provider bills linked to a property. Not compared side by side in a browser (the app cannot be run from this workspace). |
| property/tenantbills | `/property/tenant-bills` | built | Real tenant bills across tenancies with status and Open, and New tenant bill (draft for a month; lines are worked out by the backend). Bill page: see below. Not compared side by side in a browser (the app cannot be run from this workspace). |
| property/repairs | `/property/repairs` | built | Built from real data: repairs across properties. |
| property/appliances | `/property/appliances` | built | Figures, filter chips with counts, table (cost, value now, warranty, AMC), Needs you, from appliance assets and their covers. Not stored: which property, service log and next service date. Not compared side by side in a browser (the app cannot be run from this workspace). |
| property/appliance/a1 | `/property/appliances/[id]` | built | New route: summary, services and repairs, warranty and AMC (real covers), cost of ownership. Service and repair log not stored. Not compared side by side in a browser (the app cannot be run from this workspace). |
| property/tbill/tb1 | `/properties/[id]/tenancies/[tenancyId]/bills/[billId]` | built | New route: bill lines, total, Issue to tenant, Void or delete draft (real endpoints). Not compared side by side in a browser (the app cannot be run from this workspace). |

## plan

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| plan/budgets | `/budgets` | built | Month label, New budget, a card per budget (left or over, bar, spent of limit, Change limit, See transactions), unbudgeted spending, set-a-budget form. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/budgets | `/budgets/[id]` | built | Back link, the budget card, this-month figures, transactions table. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/forecast | `/forecast` | built | Chart card with Estimate chip, the same figures as a table, shortfalls, position, year end. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/accuracy | `/forecast/accuracy` | built | Three figures or the thin-history note, then Made on, For, Expected, Actual, Result. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/assumptions | `/forecast/assumptions` | built | Assumption and Basis table. Switching an assumption off is not stored (honest note). Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/disposable | `/forecast/disposable-income` | built | Show yearly payments choice, Month, In, Committed, Left table. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/flags | `/forecast/flags` | built | Date, Account, Expected balance, Why table; lowest balance to keep per account. The prototype's Noted action is not stored. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/items | `/forecast/items` | built | Date, What, Amount, Source table and the add-something form. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/scenarios | `/forecast/scenarios` | built | Scenario, Change, Compare table and start-a-scenario form. Balance in a year and Delete are not on the list endpoint, so they are not shown. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/scenarios | `/forecast/scenarios/[id]` | built | Back link, horizons table (current, with this change, difference), new shortfalls, change form. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/flags | `/forecast/settings` | built | Same as shortfalls plus planned items and noticed income. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/goals | `/goals` | built | New goal and Growth assumptions actions, all-goals estimate, a card per goal, order of goals. Add money opens the goal (money is linked there). Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/goals | `/goals/[id]` | built | Back link, saved, target and standing tiles above the app's goal tabs. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/goals | `/goals/new` | built | Back link and the form in a card; the app asks for more than the prototype (type, scope). Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/goalsettings | `/goals/settings` | built | Labels from the prototype; yearly price rise is set per goal, said in a note. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/optimizer | `/optimizer` | built | Safe to prepay tile, Loan, Rate, After tax, Order table, compare form, lender note; the detailed tables are under How this was worked out. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/analyses | `/optimizer/analyses` | built | Saved on, Comparison, How, Action table; Compare with today shows then and now. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/optimizer | `/optimizer/plans/[id]` | built | Back link above the plan. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/prepaysettings | `/optimizer/settings` | built | Cards for your usual order and tax details. Labels still the app's own. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/tax | `/tax` | built | Four figure tiles, regime comparison with Estimate chip, About this estimate, flags for the CA. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/advance | `/tax/advance` | built | Due, Cumulative share, Due by then, Paid, Shortfall, Interest if late table. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/ais | `/tax/ais` | built | Item, AIS says, Your records, Match table, lines to explain, Add the AIS file. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/deductions | `/tax/deductions` | built | Section, From, Amount, State table and room left per section. Confirm is not offered here (no endpoint). Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/pack | `/tax/pack` | built | Part, Contents, State table from the estimate and the Make the pack card. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/rules | `/tax/rules` | built | Rule set, Year, State table, then the approval review. Not compared side by side in a browser (the app cannot be run from this workspace). |
| plan/whatif | `/tax/what-if` | built | The what-if panel in a Work it out card. Not compared side by side in a browser (the app cannot be run from this workspace). |

## wealth

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| wealth/assets | `/assets` | partly | Place header and tabs match. Labels not found in the app: Value now; Cover until (often a wording or unit-suffix difference). |
| wealth/asset | `/assets/[id]` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (3 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/assets | `/assets/new` | partly | Place header and tabs match. Labels not found in the app: Value now; Cover until (often a wording or unit-suffix difference). |
| wealth/suggestions | `/assets/suggestions` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (3 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/credit | `/credit` | partly | Place header and tabs match. Labels not found in the app: Account on report (often a wording or unit-suffix difference). |
| wealth/disputes | `/credit/disputes` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/enquiries | `/credit/enquiries` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (3 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/credithistory | `/credit/history` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (3 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/creditreports | `/credit/reports` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/creditreports | `/credit/reports/[id]` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/creditsuggestions | `/credit/suggestions` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (3 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/insurance | `/insurance` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/policy | `/insurance/[id]` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (2 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/access | `/insurance/access` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (3 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/claims | `/insurance/claims` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (6 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/cover | `/insurance/coverage` | partly | Place header and tabs match. Labels not found in the app: Person or thing; Life cover target (₹); Health cover target (₹) (often a wording or unit-suffix difference). |
| wealth/newpolicy | `/insurance/new` | partly | Place header and tabs match. Labels not found in the app: Policy number (last 4); Sum insured (₹); Yearly premium (₹) (often a wording or unit-suffix difference). |
| wealth/renewals | `/insurance/renewals` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth | `/investments` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/allocation | `/investments/allocation` | partly | Place header and tabs match. Labels not found in the app: Equity (%); Debt (%); Gold (%) (often a wording or unit-suffix difference). |
| wealth/unmatched | `/investments/cash-legs` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/differences | `/investments/discrepancies` | partly | Place header and tabs match. Labels not found in the app: Your units; Statement units (often a wording or unit-suffix difference). |
| wealth/gold | `/investments/gold` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (5 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/gold | `/investments/gold/new` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (5 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/holding | `/investments/holdings/[id]` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth | `/investments/holdings/new` | partly | Place header and tabs match the prototype; page body still the old layout. |
| wealth/import | `/investments/import` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (2 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/retirement | `/investments/retirement` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/returns | `/investments/returns` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (3 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/sips | `/investments/sips` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (5 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/warranties | `/warranties` | partly | Place header and tabs from the prototype; the page body is the app's own layout. Labels present (4 checked), which is not a layout match. Not rebuilt to the prototype markup yet. |
| wealth/vehicles | `/assets/vehicles` | built | Figures, table (value now, insurance and pollution certificate from asset expiries), Needs you. Not stored: odometer, fuel, service and running costs. Not compared side by side in a browser (the app cannot be run from this workspace). |
| wealth/vehicle/v1 | `/assets/vehicles/[id]` | built | New route: summary, fuel, service and repairs (layout and empty states, not stored), value history (real), insurance and papers (real expiries), cost of ownership (lost value only). Not compared side by side in a browser (the app cannot be run from this workspace). |

## records

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| records | `/documents` | built | Rebuilt: upload, search, one table (Name, Kind, Added, Action Move to bin), links to Bin and Needs details. The type, tag and locked filters of the old page are not in the new layout. Not compared side by side in a browser (the app cannot be run from this workspace). |
| records/document | `/documents/[id]` | built | Rebuilt top: Type and Versions tiles, linked-records table; the app's own details, versions and unlock sections follow. Not compared side by side in a browser (the app cannot be run from this workspace). |
| records/bin | `/documents/bin` | built | Rebuilt as Name, Removed for good, Action (Restore, Delete for good). The API gives the purge date, not the date it was binned, so the 'Binned' column is 'Removed for good'. Not compared side by side in a browser (the app cannot be run from this workspace). |
| records/ledger | `/general-ledger` | built | New header; the body is the app's own ledger, whose filters (account, from, to, entry text or number) and columns (posting date, entry number, account, against account, debit, credit, balance) include the prototype's. Not compared side by side in a browser (the app cannot be run from this workspace). |
| records/journal | `/journal` | built | Rebuilt as the prototype's form: date, description, why, one debit and one credit that must be equal. Entries with more than two lines need the old design. Not compared side by side in a browser (the app cannot be run from this workspace). |
| records/builder | `/reports` | built | Report builder in a form card: report, from, to, show report, export. 'Whose share' is not offered (reports are household-wide). Not compared side by side in a browser (the app cannot be run from this workspace). |
| records/reports | `/reports/categories` | built | Rebuilt: month picker, category, amount and share bars, total. Spending only. Not compared side by side in a browser (the app cannot be run from this workspace). |
| records/saved | `/reports/saved` | built | Rebuilt as Name, Saved, Action (Run again). The API gives the save date, not the last run. Not compared side by side in a browser (the app cannot be run from this workspace). |
| records/shared | `/s/[token]` | built | Password then Open the report, with the prototype's wording; stands outside the shell. Not compared side by side in a browser (the app cannot be run from this workspace). |
| records/books | `/trial-balance` | built | Rebuilt as Account, Debit, Credit with a Total row per currency. Not compared side by side in a browser (the app cannot be run from this workspace). |
| record | `/record` | built | Header 'Record money' and the app's five-way form (money out, money in, between my accounts, card bill, loan payment), which already matches the prototype's fields. Not compared side by side in a browser (the app cannot be run from this workspace). |

## people

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| people | `/payees` | built | Rebuilt as Name, They are, UPI ids, Action (Add UPI id, opens the person's page). 'Add a payee' is 'Add people from my payments' because payees are created from payments. Not compared side by side in a browser (the app cannot be run from this workspace). |
| people/household | `/people` | built | Rebuilt: members card with Owner and Member badges, Add a member form. Not compared side by side in a browser (the app cannot be run from this workspace). |
| people/rules | `/rules` | built | Rebuilt as Contains, Category, Used, Action (apply to earlier lines, delete) with a New rule form. 'Waiting matches' is shown as how often the rule was used (no per-rule waiting count). Not compared side by side in a browser (the app cannot be run from this workspace). |
| people/merge | `/rules/payees` | built | Rebuilt as Name seen, Payee, Payments, Owed to you, Action (Merge into, with undo). Not compared side by side in a browser (the app cannot be run from this workspace). |
| people/proposals | `/rules/proposals` | built | Rebuilt as When text contains, Set category, Why, Action (Accept, Not now). 'Would match' is not available (no count on the proposal). Not compared side by side in a browser (the app cannot be run from this workspace). |

## settings

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| settings/signin | `/(auth)/sign-in` | partly | Stands outside the shell. The sign-in screen already has email, password and the second-step note; the prototype's sessions table is built at /settings/sign-in. |
| settings/designsystem | `/(dev)/design-system` | partly | Blocker: developer-only gallery (404 in production), outside the shell and not for household users; nothing to port. |
| settings/matching | `/settings/accounts` | built | Header and the matching form in a form card. Labels are the app's own. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/ai | `/settings/ai-reading` | built | Header and the AI reading form in a form card. The key is stored by the product, never shown. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/assets | `/settings/assets` | built | Rebuilt as an Asset reminders card with the stored values. Changing them is not available (shown with a note). Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/assistant | `/settings/assistant` | built | Rebuilt as Name, May, Access until, Action (Revoke); the connect form follows. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/categorisation | `/settings/categorisation` | partly | Header only; the body (confident-match switch, starter rules, AI provider) is the app's own and differs from the prototype's three fields (no 'payees to ask about each day'). |
| settings/credit | `/settings/credit` | built | Rebuilt as a card with the stored values. 'Remind me to add a report every (months)' is not stored; changing values is not available (shown with a note). Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/mailboxes | `/settings/mailboxes` | built | Rebuilt as Mailbox, Reads from, Since, Action (Disconnect); the connect form follows. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/notifications | `/settings/notifications` | built | Channels form in a form card, How early to remind you (stored lead times), Coming up note. 'Quiet hours' and the combined upcoming list are not stored. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/periods | `/settings/periods` | built | Rebuilt as Month, State, Action (Lock, Unlock with a reason). Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/readers | `/settings/readers` | built | New header; the table (Reader, Kind, Version, Status) already matches the prototype. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/sharing | `/settings/sharing` | built | Rebuilt as Person, Sees, Action (Stop sharing); the share form and 'shared with me' follow. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/vault | `/settings/vault` | partly | Header only; the body is the app's own vault health, saved passwords and export, not the prototype's State, Documents, Last checked tiles. |
| settings | `/settings` | built | New overview of cards linking to every settings page. Not compared in a browser. |
| settings/signin | `/settings/sign-in` | built | Where you are signed in: this browser only. Other sessions and signing them out are not stored (shown with a note). Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/access | `/settings/access` | built | New screen: people who have a sign-in today, with Owner or Member. Invitations, outside people, end dates, second step and last sign-in are not stored (note shown). Fine-grained roles are display only. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/roles | `/settings/roles` | built | New screen: the built-in roles and the who-can-do-what table, display only with a 'not stored yet' note. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/role | `/settings/role/[id]` | built | New screen: one built-in role's levels per part; display only. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/user | `/settings/user/[id]` | built | New screen: one person's access card; facts that are not stored say so. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/accesslog | `/settings/access-log` | built | New screen: the access log is not stored, so it says so and lists nothing. Not compared side by side in a browser (the app cannot be run from this workspace). |
