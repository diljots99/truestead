# Functional results (round 2)

Opened from file:// in headless Microsoft Edge. 55/55 passed. Page errors: 0. Network requests outside file and data: 0. A separate pass rendered 206 pages at 1280 and 375 px: no errors, no broken text, no page overflow.

| Scenario | Result |
|---|---|
| Opens from disk with home totals | pass |
| Owed total includes loans and card | pass |
| Every section renders with current-page marker | pass |
| Categorise by keyboard and undo | pass |
| Apply a category to all matching and save a rule | pass |
| Bulk categorise selected rows | pass |
| Confirm a transfer pair | pass |
| Search keeps focus and filters | pass |
| Filter, sort, paginate, clear | pass |
| Export preview shows CSV | pass |
| Correct an entry and keep history | pass |
| Record form reports errors and focuses summary | pass |
| Record expense updates balance, undo restores | pass |
| Loan payment reduces loan | pass |
| Transfer to same account is refused | pass |
| Account page opens on transactions with balance | pass |
| Add account validates then adds | pass |
| Loan prepayment projection | pass |
| A bill opens to its full details | pass |
| Three bills paid with one payment | pass |
| Part payment and unapplied money | pass |
| Payment refuses more than is left and less than total | pass |
| Spread a total over bills oldest first | pass |
| Reverse a payment reopens its bills | pass |
| Link one bank line to a bill | pass |
| Advance payment covers several periods | pass |
| Bill split by percentage must total 100 | pass |
| Waive and restore a bill | pass |
| Rent is applied to the oldest month first | pass |
| Extra rent is held as advance | pass |
| Deposit settlement: deductions and refund add up | pass |
| Deposit received is owed back, not income | pass |
| Lower meter reading is refused | pass |
| Shared meter bill: rate, split and draft tenant bills | pass |
| Issue a tenant bill adds the charge to the ledger | pass |
| New tenancy on a vacant unit records its deposit | pass |
| Repair goes open, in progress, done | pass |
| Every screen of today's app has a destination | pass |
| Calculators, split checks and journal balance | pass |
| Organised pages: add a row and undo | pass |
| Add goal and money | pass |
| Change a budget limit | pass |
| Forecast what-if and tax compare | pass |
| Reveal sealed number (owner) | pass |
| Report export needs confirmation | pass |
| Upload a document | pass |
| UPI id validation | pass |
| Rule preview then apply | pass |
| Locked month blocks correction | pass |
| Command palette by keyboard | pass |
| Trial balance balances | pass |
| Viewer cannot write | pass |
| Loading, empty, error states and retry | pass |
| Reset restores sample data | pass |
| Skip link and dialog focus return | pass |

Fixed during round 2: the tenant page overflowed at 768 and 1024 px.
