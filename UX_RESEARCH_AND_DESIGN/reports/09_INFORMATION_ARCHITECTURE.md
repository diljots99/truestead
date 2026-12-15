# Information architecture

**Current:** Overview 5, Money 7, Bills and dues 6, Plan ahead 5, Own and protect 6, Day to day 8, Records and
reports 6, Settings 9 (plus the development admin link).

**Proposed**
```mermaid
flowchart LR
  H[Home] --- H1[Net worth history, liquidity, health score, insights, what you saved]
  V[To review] --- V1[Categorise, Transfers, Statements]
  T[Transactions] --- T1[Entry, correct, split, journal]
  A[Accounts and debts] --- A1[Bank and cash, Cards and loans, Payslips]
  B[Bills] --- B1[Due, calendar, paid, repeating, alerts]
  P[Plan] --- P1[Budgets, goals, forecast, tax, prepay]
  W[Wealth and cover] --- W1[Investments, property, assets, warranties, insurance, credit]
  R[Records] --- R1[Documents, reports, ledger, trial balance]
  PE[People] --- PE1[Payees and UPI, household, rules]
  S[Settings]
```
Record stays a global action (top bar; bottom bar on phones).

**Preserved:** routes and business rules. **Consolidated:** triage, review, transfer proposals and missing
statements into To review; five bill pages into Bills. **Reorganised:** Payroll becomes Accounts > Payslips
(Ctrl+K "payroll" finds it). **Added:** global search, phone navigation. **Removed:** only the Direction column.
**Deferred:** tenant page, assistant, share page. Second-level items the prototype does not draw keep their screens.

<!-- round 2 -->
## Round 2 structure (replaces the diagram above where they differ)
12 destinations, then tabs, then page chips.
```mermaid
flowchart LR
  B[Bills] --- B1[To pay, Paid, All, Repeating, Subscriptions, Calendar, Alerts] --- B2[One bill]
  PY[Payments] --- PY1[All, Money left over, New payment] --- PY2[One payment]
  PR[Property] --- PR1[Overview, Properties, Tenants, Rent, Deposits, Utilities, Tenant bills, Repairs, Staff]
  PR1 --- PR2[One property: units, rent, deposits, utilities, bill shares, bills, repairs, P and L, record]
  PR1 --- PR3[One tenancy: summary, rent ledger, bills, deposit and move-out, tenant view]
```
Property moved out of "Wealth and cover", which keeps Investments, Assets, Insurance and Credit.
The full old-to-new table is inside the prototype (Settings, Where everything is).
