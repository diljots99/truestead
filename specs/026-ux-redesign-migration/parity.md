# Parity checklist: prototype vs app (feature 026)

One row per prototype screen from the prototype's `MAP` (156 routes) plus the prototype-only screens that have no route. Status: **built** (the page body was rebuilt from the prototype's markup with real data; **not yet compared side by side in a browser**, because the app cannot be run from this workspace, so nothing is marked "matches"), **partly** (new shell, place header and tabs; the page body is still the app's own layout), **deferred** (no backend; layout built with an honest "not stored yet" note).

The new look is behind the Settings > New design switch; with it off nothing changes.

**Counts (2026-12-16, all place branches merged):** built 121, partly 44, of 165 rows. None has been compared in a browser.

Charts and reports are listed one by one in [`charts-and-reports.md`](charts-and-reports.md).

Review order: Home, To review, Transactions, Accounts and debts, Bills, Payments, Property, Plan, Wealth and cover, Records, People, Settings.

## home

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| home | `/` | built | Rebuilt from the prototype's home summary: scope bar and what the totals cover, four figure tiles, Needs you (including overdue rent, appliances and vehicles), This month so far, Full picture link, Not counted. 'Who has it in possession' is not a basis the backend offers. Not compared side by side in a browser (the app cannot be run from this workspace). |
| home/savings | `/cash-flow` | built | Rebuilt: Saved and savings rate tiles, Where it went by category, then what happened to the money and month by month. Not compared side by side in a browser (the app cannot be run from this workspace). |
| home/health | `/health-score` | built | Rebuilt: score tile and the Part, Score, Figure, As of table, with what would move it. Not compared side by side in a browser (the app cannot be run from this workspace). |
| home/health | `/health-score/[component]` | built | Rebuilt in the score page's layout: figure tiles, band curve and the inputs table (the prototype has no screen of its own for one part). Not compared side by side in a browser (the app cannot be run from this workspace). |
| home/healthhistory | `/health-score/history` | built | Rebuilt: Month end, Score, Band, Note table, score line and why it changed. The note says only partial data or changed facts; a per-month reason is not stored. Not compared side by side in a browser (the app cannot be run from this workspace). |
| home/healthsettings | `/health-score/settings` | built | Rebuilt: the weights form with the prototype's labels and total-100 check, score bands folded away, earlier versions. Not compared side by side in a browser (the app cannot be run from this workspace). |
| home/insights | `/insights` | built | Rebuilt as the prototype's report: figures, findings, category and income bars, month-by-month stack, fixed or flexible, payees, biggest payments, committed cash, what-if; recurring and unusual lists under it. Not compared side by side in a browser (the app cannot be run from this workspace). |
| home/history | `/net-worth` | built | Rebuilt as the prototype's Over time page (scope bar, From and To, both charts) with the owned and owed breakdown under it. Monthly points only. Not compared side by side in a browser (the app cannot be run from this workspace). |
| home/history | `/net-worth/history` | built | Rebuilt: scope bar, From and To, net worth line chart and money in and out bars, each with its table. Monthly points only. Not compared side by side in a browser (the app cannot be run from this workspace). |
| home/liquidity | `/net-worth/liquidity` | built | Rebuilt: cash, due, deposits owed back and available after dues tiles, Source, Amount, How quickly table, then what is due. Sources are the three availability levels, not one row per kind of holding. Not compared side by side in a browser (the app cannot be run from this workspace). |
| home/fullpicture | `/full-picture` | built | Rebuilt: period tabs and custom dates, figures, both charts, category tables with share bars and previous period, by property, checks, print layout. Save and share by link are not stored. Not compared side by side in a browser (the app cannot be run from this workspace). |

## review

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| inbox/reconcile | `/accounts/[id]/statements/[statementId]` | built | Rebuilt: balances, tick and explain, missing entry, reconcile and reopen. The reconcile note is shown disabled (not stored yet). Not compared side by side in a browser (the app cannot be run from this workspace). |
| inbox/statements | `/coverage` | built | Rebuilt: one card per missing or unfinished statement, with upload or reconcile. Not compared side by side in a browser (the app cannot be run from this workspace). |
| inbox/imports | `/imports` | built | Rebuilt: files table with what each needs, undo, and upload. Not compared side by side in a browser (the app cannot be run from this workspace). |
| inbox/columns | `/imports/[id]` | built | Rebuilt: file preview and column, date and amount choices. Not compared side by side in a browser (the app cannot be run from this workspace). |
| inbox | `/review` | built | Rebuilt: two-pane queue, keys, bulk, undo, counts, payee link and 'do this for every' (saves a rule). Not compared side by side in a browser (the app cannot be run from this workspace). |
| inbox/link | `/transfers` | built | Rebuilt: all pairs with their state, confirm, unlink, outside transfers and link two entries. Not compared side by side in a browser (the app cannot be run from this workspace). |
| inbox | `/triage` | built | Rebuilt as To review; 'one at a time' with suggestions stays at /triage?view=one. Not compared side by side in a browser (the app cannot be run from this workspace). |

## transactions

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| transactions/t1 | `/entries/[id]` | built | Rebuilt: facts beside 'Correct this entry', with links, notes, journal lines and history. Not compared side by side in a browser (the app cannot be run from this workspace). |
| transactions/t1 | `/entries/[id]/correct` | built | Rebuilt: the same screen as the entry, with the correction form. Not compared side by side in a browser (the app cannot be run from this workspace). |
| transactions/split | `/record/split` | built | Rebuilt: the prototype's wording and field order. Not compared side by side in a browser (the app cannot be run from this workspace). |
| transactions | `/transactions` | built | Rebuilt wording, filters, in/out totals, bulk set-category, Export CSV (browser-made). Not compared side by side in a browser (the app cannot be run from this workspace). |
| transactions/upi | `/upi` | built | Rebuilt: totals, grouping tabs and table. Not compared side by side in a browser (the app cannot be run from this workspace). |

## accounts

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| accounts | `/accounts` | built | Tiles with balance, type, last 4, holder and the Checked to badge (new `checked_to` field: last day of the latest reconciled statement; amber when older than last month). Totals tiles and the who-pays / by-name switch kept from the app. Not compared side by side in a browser (the app cannot be run from this workspace). |
| accounts/sav | `/accounts/[id]` | built | Rebuilt: back link, type and balance, Record, then Transactions (newest 25 with balance after, link to all), Statements (month, status, action) and Details (type, number, holder, change who holds it); UPI ids kept as a fourth tab. Card columns read Owed after. Not compared side by side in a browser (the app cannot be run from this workspace). |
| accounts/new | `/accounts/new` | built | One form as in the prototype; a deposit swaps in its own terms form. Extra: opening balance (blank is Unknown). Who holds it offers each person or an equal pair; other shares are set under Details. Not compared side by side in a browser (the app cannot be run from this workspace). |
| accounts/cardoverview | `/cards` | built | Table of Card, Owed, Limit, Use of limit, Bill due, Action, under the Cards and loans pages. Not compared side by side in a browser (the app cannot be run from this workspace). |
| accounts/card | `/cards/[id]` | built | The account layout (Transactions, Statements with bills and coverage, Details with what is owed, limit use, reward points and links to EMIs and settings). Not compared side by side in a browser (the app cannot be run from this workspace). |
| accounts/cardbill | `/cards/[id]/bills/[statementId]` | built | Statement total, Minimum due, Paid, Reward points, purchases in the statement's period and payments counted. A bill with no period lists no purchases. Not compared side by side in a browser (the app cannot be run from this workspace). |
| accounts/emi | `/cards/[id]/emi` | built | What, Months left, Monthly, Still to pay, and Add an EMI plan. Not stored: the name of the purchase (plans are named by amount), so the form asks amount and start date. Not compared side by side in a browser (the app cannot be run from this workspace). |
| accounts/cardsettings | `/cards/[id]/settings` | built | Spending by holder, then Statement day, Due day and interest. Due day is entered as days after the statement, as the backend stores it. Not compared side by side in a browser (the app cannot be run from this workspace). |
| accounts/cardcosts | `/cards/costs` | built | Kind, Cost or benefit, Amount, Lines per card with the net cost. Not compared side by side in a browser (the app cannot be run from this workspace). |
| accounts/debts | `/loans` | built | A tile per loan and card, the prepayment sum for the chosen loan and its next six payments. Not compared side by side in a browser (the app cannot be run from this workspace). |
| accounts/debts/home | `/loans/[id]` | built | The same screen with this loan chosen, then the app's transactions, schedule, payments, rates and documents tabs. Not compared side by side in a browser (the app cannot be run from this workspace). |
| accounts/calculators | `/loans/calculators` | built | Work out EMI (in the browser, saves nothing), then part-payment and closing for the first loan. Not compared side by side in a browser (the app cannot be run from this workspace). |
| accounts/newloan | `/loans/new` | built | One form: Name, Lender, Amount outstanding, Rate, EMI, EMI day. Extra, needed by the backend: kind of loan and the date the figures are from. Not compared side by side in a browser (the app cannot be run from this workspace). |
| accounts/years | `/payroll` | built | Latest payslips table, Upload a payslip (sends the file to the payslip reader; a slip that does not add up links to its import), then Year by year. Not compared side by side in a browser (the app cannot be run from this workspace). |
| accounts/payslip | `/payroll/[id]` | built | Gross, deductions and net pay, then one Item, Kind, Amount table. Not compared side by side in a browser (the app cannot be run from this workspace). |

## bills

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| bills/alerts | `/alerts` | built | What was sent as When, What, Where, Result; one form with days before, days after, budget alert at (%) (saved on each current budget) and Email me; reminders and budget alerts kept under Waiting for you. Not compared side by side in a browser (the app cannot be run from this workspace). |
| bills/alerts | `/alerts/history` | built | Same screen as `/alerts`, without the waiting list. Not compared side by side in a browser (the app cannot be run from this workspace). |
| bills | `/dues` | built | Card bills in the bill-list table (Bill, Due, Amount, Left to pay, Status, Action) with search and dates. Not compared side by side in a browser (the app cannot be run from this workspace). |
| bills/repeating | `/obligations` | built | Who is it paid to, What kind, Amount, How often, Next due, Who pays it, End; Add a repeating bill form; duplicates and autopay warnings. Not compared side by side in a browser (the app cannot be run from this workspace). |
| bills/view/b1 | `/occurrences/[id]` | built | Bill page: stats, details, payments for this bill (linked to the payment), reminders, Record a payment and Remove bill (kept as cancelled); breakdown and split shown as not stored yet. Not compared side by side in a browser (the app cannot be run from this workspace). |
| bills/repeating | `/recurring` | built | The Repeating tab: same screen as `/obligations`, plus the expected items from your records. Not compared side by side in a browser (the app cannot be run from this workspace). |
| bills/subscriptions | `/subscriptions` | built | Per year figure; Service, Status, Price, Per year, Next renewal, Cancelled it; Add a subscription (also asks How often and Who pays it, which the backend needs). Not compared side by side in a browser (the app cannot be run from this workspace). |
| bills | `/upcoming` | built | Bill list: search, dates and property filter, Overdue / Due in 7 days / Later figures, tick several and pay them in one payment, table with Period (Not known until a bill states it). Not compared side by side in a browser (the app cannot be run from this workspace). |
| bills/calendar | `/upcoming/calendar` | built | Everything coming up as Due, Bill, Amount, Status, with how far ahead (7, 30, 90 or 365 days). Not compared side by side in a browser (the app cannot be run from this workspace). |
| bills/paid | `/upcoming/paid` | built | Paid bills in the same table. Not compared side by side in a browser (the app cannot be run from this workspace). |
| bills/all | `/upcoming/all` | built | All bills, settled ones included, in the same table. Not compared side by side in a browser (the app cannot be run from this workspace). |

## payments

| Prototype screen | App route | Status | Notes |
|---|---|---|---|
| payments | `/payments` | built | Date, How, From, Paid, Bills covered, Not applied, State, with All payments / With money left over. A payment is a bank line with the bills matched to it. Not compared side by side in a browser (the app cannot be run from this workspace). |
| payments/new | `/payments/new` | built | Recording posts the money out and marks each bill; one payment can cover many bills, fully or in part, with money left over. Not compared side by side in a browser (the app cannot be run from this workspace). |
| payments/view/pm1 | `/payments/[id]` | built | Figures, bills covered, See the bank line, Apply the rest to a bill, Reverse this payment (a recorded payment is reversed in the ledger; a statement line is only unlinked). Not compared side by side in a browser (the app cannot be run from this workspace). |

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
| wealth/assets | `/assets` | built | Rebuilt: Cost and Value now tiles, table with Kind, Cost, Value now, Cover until, Dispose link. Not compared side by side in a browser. |
| wealth/asset | `/assets/[id]` | built | Rebuilt: value, cost and cover tiles, history table (purchase and valuation only), valuation form, disposal. Service visits, who funded it and claims are not stored on an asset (inline note). |
| wealth/assets | `/assets/new` | built | Real register form under the Assets sub-navigation. |
| wealth/suggestions | `/assets/suggestions` | built | Rebuilt as the prototype table with Add as asset and Dismiss. |
| wealth/credit | `/credit` | built | Rebuilt: latest score tiles, accounts to check with match state, open flags. |
| wealth/disputes | `/credit/disputes` | built | Rebuilt as table. Raising a dispute and marking one resolved are not available (inline note). |
| wealth/enquiries | `/credit/enquiries` | built | Rebuilt as table. |
| wealth/credithistory | `/credit/history` | built | Rebuilt as a score line per bureau and a dated table of scores. Not compared side by side in a browser (the app cannot be run from this workspace). |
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
| wealth/allocation | `/investments/allocation` | built | Rebuilt as the Now, Value, Target, Difference table with the target editor, with the share-of-class bars above it. Not compared side by side in a browser (the app cannot be run from this workspace). |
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
| records/reports | `/reports/categories` | built | Rebuilt: month picker, category (opens its transactions), amount and share bars, total. Spending only. Not compared side by side in a browser (the app cannot be run from this workspace). |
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
| settings/signin | `/(auth)/sign-in` | built | Nothing to port: the prototype's screen for this route is the sessions table, built at /settings/sign-in. The sign-in screen (email, password, second step) already matches its description, stands outside the shell before a person is known, and is not changed. |
| settings/designsystem | `/(dev)/design-system` | built | Nothing to port: a developer-only component gallery (404 in production), outside the shell and not for household users. |
| settings/matching | `/settings/accounts` | built | Header and the matching form in a form card. Labels are the app's own. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/ai | `/settings/ai-reading` | built | Header and the AI reading form in a form card. The key is stored by the product, never shown. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/assets | `/settings/assets` | built | Rebuilt as an Asset reminders card with the stored values. Changing them is not available (shown with a note). Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/assistant | `/settings/assistant` | built | Rebuilt as Name, May, Access until, Action (Revoke); the connect form follows. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/categorisation | `/settings/categorisation` | built | The prototype's form (AI category suggestions, Payees to ask about each day, Use starter rules, Save) on stored values, then the app's own confident-match and per-rule switches. The key and daily number are stored together, so changing either asks for the key; turning suggestions off deletes it. |
| settings/credit | `/settings/credit` | built | Rebuilt as a card with the stored values. 'Remind me to add a report every (months)' is not stored; changing values is not available (shown with a note). Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/mailboxes | `/settings/mailboxes` | built | Rebuilt as Mailbox, Reads from, Since, Action (Disconnect); the connect form follows. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/notifications | `/settings/notifications` | built | Channels form in a form card, How early to remind you (stored lead times), Coming up note. 'Quiet hours' and the combined upcoming list are not stored. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/periods | `/settings/periods` | built | Rebuilt as Month, State, Action (Lock, Unlock with a reason). Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/readers | `/settings/readers` | built | New header; the table (Reader, Kind, Version, Status) already matches the prototype. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/sharing | `/settings/sharing` | built | Rebuilt as Person, Sees, Action (Stop sharing); the share form and 'shared with me' follow. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/vault | `/settings/vault` | built | State, Documents and Last checked tiles with Refresh, then details, saved file passwords and export. Health is worked out when the page loads, so Last checked says so. |
| settings | `/settings` | built | New overview of cards linking to every settings page. Not compared in a browser. |
| settings/signin | `/settings/sign-in` | built | Where you are signed in: this browser only. Other sessions and signing them out are not stored (shown with a note). Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/access | `/settings/access` | built | New screen: people who have a sign-in today, with Owner or Member. Invitations, outside people, end dates, second step and last sign-in are not stored (note shown). Fine-grained roles are display only. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/roles | `/settings/roles` | built | New screen: the built-in roles and the who-can-do-what table, display only with a 'not stored yet' note. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/role | `/settings/role/[id]` | built | New screen: one built-in role's levels per part; display only. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/user | `/settings/user/[id]` | built | New screen: one person's access card; facts that are not stored say so. Not compared side by side in a browser (the app cannot be run from this workspace). |
| settings/accesslog | `/settings/access-log` | built | New screen: the access log is not stored, so it says so and lists nothing. Not compared side by side in a browser (the app cannot be run from this workspace). |
