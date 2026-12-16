# Charts and reports: prototype vs app (feature 026)

Every chart, graphic and report in `UX_RESEARCH_AND_DESIGN/prototype/index.html`. All of the new
work shows only with Settings > New design on; with it off the old pages are unchanged. "Built" means
built from the prototype's markup with real data and unit-tested; **not compared side by side in a
browser**, so nothing is marked as matching.

The prototype has no donut, sparkline, gauge or property chart, so none were added. Its only
graphics are the line chart, the money bars, the horizontal and stacked bars on Insights, the fixed
or flexible split bar, the share bars in two reports, the budget and goal meters and the forecast
line.

| # | Prototype screen | Chart or report | What it shows | App route and data source | Status |
|---|---|---|---|---|---|
| 1 | Home > History | Net worth over time (line chart, key, table) | Assets, liabilities and net worth by date | `/net-worth/history`; `GET /dashboard/history` | built (monthly points; the endpoint has no weekly points) |
| 2 | Home > History | Money in and money out (bars, key, table) | Income and expenses per period | `/net-worth/history`; `GET /dashboard/cash-flow` | built (monthly only) |
| 3 | Home > History | Scope bar and From/To dates | Whose, counted by, date range | `/net-worth/history` controls | built |
| 4 | Full picture | Net worth over time and Money in and out | Same two charts for the report period | `/full-picture`; same endpoints | built |
| 5 | Full picture | Period tabs and custom dates | This month, last month, this financial year, everything, custom | `/full-picture?period=` | built |
| 6 | Full picture | Income and expense tables with share bars | By category, with previous period and change | `/full-picture`; `GET /reports/category-totals` | built (household-wide: the endpoint takes no person) |
| 7 | Full picture | Assets and liabilities tables | What is owned and owed | `GET /dashboard` balance sheet | built (by group, not per item: the sheet's lines are groups) |
| 8 | Full picture | By property table | Rent, costs and net per property in the period | `GET /properties`, `GET /properties/{id}/pnl` | built |
| 9 | Full picture | Checks and what is left out | Totals add up, unknowns, uncategorised | `GET /dashboard` | built |
| 10 | Full picture | Print or export layout | One page on paper or PDF | the browser's print | built as "Print or save as PDF"; app navigation is hidden on paper |
| 11 | Full picture | Save this report, Share by link | Keep or share the page | none | not stored yet (inline note) |
| 12 | Home > Insights | Stat tiles | Spent, came in, left over, average, cash cover | `/insights`; category totals, cash-flow, dashboard liquidity | built |
| 13 | Home > Insights | Things worth a look | Changes, large payments, uncategorised, cover | computed on screen from the same data | built |
| 14 | Home > Insights | Where the money goes (horizontal bars and table) | Spending by category | `GET /reports/category-totals` | built |
| 15 | Home > Insights | Month by month, by category (stacked bars) | Top categories over time | category totals, one call per month | built (top 4 plus "Everything else": DESIGN_RULES allows 5 series; prototype has 6) |
| 16 | Home > Insights | Fixed or flexible (split bar) | Share of bills you cannot choose | category names | built (same simple rule as the prototype) |
| 17 | Home > Insights | Where the money comes from (horizontal bars) | Income by category | category totals | built |
| 18 | Home > Insights | Who you paid most; biggest single payments | Payees and largest payments | `GET /entries?from&to` | built (first 2,000 entries of the period; says so if cut) |
| 19 | Home > Insights | Cash and what is already committed | Cash less dues | `GET /dashboard` liquidity | built (uses the dues window the dashboard uses, not 30 days plus EMIs plus card) |
| 20 | Home > Insights | What if I spend less? | Effect of cutting one category | computed on screen | built |
| 21 | Records > Reports | Spending by category (month picker, share bars, total) | A month's spending | `/reports/categories`; category totals | built earlier; category now opens its transactions |
| 22 | Records > Reports | Export report | Download | `/reports` report builder | already there (builder exports) |
| 23 | Records > Saved reports | Saved list | Saved reports | `/reports/saved` | built earlier |
| 24 | Records > Ledger | Trial balance | Debits and credits | `/trial-balance`; `GET /reports/trial-balance` | built earlier |
| 25 | Plan > Budgets | Budget meters | Spent of limit, over or left | `/budgets` | built earlier |
| 26 | Plan > Goals | Saved-so-far meters | Share of target | `/goals` | built earlier |
| 27 | Plan > Forecast | Cash line with Estimate chip and table | Projected cash | `/forecast`; `GET /forecast/balances` | built earlier (over a year, with a range band) |
| 28 | Wealth > Allocation | Share-of-class bars | Where investments are | `/investments/allocation` | restored in the new design (the old page had it; the prototype shows a table only) |
| 29 | Wealth > Credit history | Score line per bureau | Scores over time | `/credit/history` | restored in the new design (same as above) |
