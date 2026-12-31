# Feature preservation

All 140 `page.tsx` screens have a destination; the build fails if one is missing. The table of old address to new
place is in the prototype (Settings, Where everything is).

Depth differs. **Working** means the flow runs on sample data with its main rules. **Laid out** means the page,
its data and its main action are there, but the detailed rules are not simulated.

## Working
| Area | What works | Exists in the app today |
|---|---|---|
| Bills | list, filters, full detail, add, edit, waive, skip, restore, custom split, advance cover, link a bank line | bill page at `/occurrences/[id]`; custom split looks new |
| Payments | many bills in one payment, part payment, spread oldest first, leftover, reverse | matching in the backend; no payments screen |
| Property | list, add, units, value, running costs, shares, per-property tabs, profit and loss | API and part of the screens |
| Tenants and rent | tenancy, ledger, receipts, oldest-first allocation, advance, late fee rule, waive, ageing, match a credit | API; screens for ledger and receipts |
| Deposits | register, history, deductions, move-out settlement, refund as a bill | API; no screen found |
| Utilities | meters, readings (lower value refused), shared meter rate and split, draft and issue tenant bills, void | API; meters shown read-only; no screen found for billing |
| Appliances | per property: list with high-value, needs-attention and under-warranty filters; detail with services and repairs, warranty and AMC, cost of ownership; add, record service, AMC visit, renew AMC, update value, sold | assets with warranty and AMC covers, AMC visits, valuations (backend and Assets screens) |
| Vehicles | list; per vehicle fuel log with mileage and cost per km, regular service and repairs, value history, insurance and certificate, cost of ownership; add, fill-up (odometer cannot go down), service, valuation, renewals, sold | vehicle details, insurance and certificate expiry, valuations (backend and Assets screens); no fuel or service log found |
| Owner, holder, payer | roles on property, appliance, vehicle; payer on bills and entries; who owes whom with settle up; home filters by person and basis | ownership shares and expense shares on properties; one responsible person per obligation |
| Repairs, staff | record, progress, cost and who bears it; staff and vendor list | tickets and vendors screens |
| Full picture report | owned, owed, money in and out for a period, with checks (Home › Full picture) | reports are built one at a time; no single page |
| Totals, review, transactions, record, accounts, loans, budgets, goals | as in round 1 | yes |

## Laid out (keep the existing screens' rules when building)
Sign-in and sessions, mailboxes, readers, vault, AI reading, categorisation, assistant, notification, asset and
credit settings, credit, health score, insights, net worth history and liquidity, what you saved, forecast pages,
tax pages, prepayment optimiser, card pages, EMI plans, investment sub-pages, assets and warranties, insurance
sub-pages, documents bin and detail, report builder, general ledger, journal entry, imports, column mapping,
reconcile, linking transfers, payee merging, proposed rules.

## Not preserved in the prototype
Scope, basis and as-of filters on home totals; drafts and payment reference on the record form; payee linking while
categorising; month locking is not enforced on property and bill actions; the real app has owner, member and guest only; the finer roles, scopes and the preview are a proposal and are only simulated in the browser.
