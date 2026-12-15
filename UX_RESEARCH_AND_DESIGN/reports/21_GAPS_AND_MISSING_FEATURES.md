# Gaps in the prototype and features missing from the current app

Checked against `agents/UIUX RESEARCHER/UI_UX_RESEARCHER.md` and the 140 screens of the current app.
Sample data is invented. Nothing here is user-validated.

## 1. Features of the current app that the prototype did not carry over
All five are now in the prototype, with these limits.
| Feature | In the prototype now | Limit |
|---|---|---|
| Scope, basis and as-of filters on home totals | Home and Full picture: whose (household or a person), counted by (legal ownership, possession, who pays), as-of date | Cash, vehicles and appliances follow the date; property, investments and loans use latest values |
| Drafts and payment reference on the record form | Reference field; Save as draft, Continue and Delete; a draft is not counted | Drafts live in the session only |
| Linking a payee while categorising | Payee list on the categorise card, or add a new one | Not yet used to teach rules or UPI ids |
| Month locking | Enforced on appliance, vehicle, settlement, bill, rent and edit or delete actions | Not on every older action |
| Member permissions | Buttons follow the role picker | Only a demo; real enforcement is in the backend |

## 2. Screens that are laid out but whose rules are not simulated
Credit, health score, insights, net worth history and liquidity, forecast and tax pages, card pages and EMI plans,
investment sub-pages, insurance sub-pages, documents detail and bin, report builder, general ledger, journal,
imports, column mapping, reconcile, payee merging, proposed rules, and the settings pages. Each has its data and main
action. The detailed rules of the current screens must be kept when these are built.

## 3. Gaps against the researcher brief
- **No real user testing.** The brief says never to call a design user-validated without it (rule 13). The testing
  plan exists; it has not been run.
- **Not tested:** screen readers, real phones and touch, zoom and text spacing, Firefox and Safari, forced colours.
  Automated checks pass (55 of 55, axe 0 violations); that is not the same as accessible.
- **Scorecard is stale.** 48 of 80 was scored in round 1 and not re-scored after the property, bills and payments work.
- **Single-key shortcuts** cannot be turned off or remapped (WCAG 2.1.4 to check).
- **Nothing measured in use.** The analytics plan is a plan.

## 3b. Gaps the backend would need to close
The payments screen, a custom split of one bill between people, and screens for utility billing, meter readings,
move-out settlement and rent matching (the backend has them; no screen was found).

## 4. The one-page report (added in this round)
Home › Full picture shows what you own, what you owe, money in and money out for one period, with checks that the
totals add up and a list of what is left out. It matches the Home totals. Not yet in it:
- a per-person view (household only);
- a comparison with the previous period;
- a chart;
- a breakdown by property;
- change in net worth over the period.
It uses the existing Save, Export and Share patterns; those confirm first and do nothing real here.

## 5. Appliances and vehicles
Built in the last round (see the feature list). Gaps closed in this round: reminders with lead days and a coming-up
list (Settings › Reminders), repairs billed to a tenant become a line on their draft bill, edit and delete of entries,
linking an entry to a bank payment, and a payer on every cost. Still open:
- reminders are shown, not sent;
- electricity used by an appliance is not in its cost of ownership;
- appliance value is an estimate unless you enter one;
- a recorded entry is linked to a bank payment by you, not matched automatically.
Backend: the assets module has covers, AMC visits, valuations, vehicle details and expiries. I found no model for a
fuel log, a service and repair log, or cost of ownership.

## 6. Owner, holder and payer (added in this round)
Every property, appliance and vehicle now has a legal owner (with shares), who has it in possession, who pays its
bills, and who bears the cost. People › Who owes whom shows what each person owes another where the payer and the
bearer differ, with settle up. Bills show who pays and what that means. Open:
- investments, loans and accounts get owners from a simple rule (account holder, or a list in the sample data);
- settling up records that money changed hands; it does not create the bank transfer;
- tenant, vendor and lender balances stay in their own screens;
- the backend has one responsible person per obligation, so a separate payer and bearer needs backend work.

## 7. One-page report, latest
Now has a person view, previous-period comparison, a by-property table, net worth change, and two real charts (net
worth, assets and liabilities over time; money in and out by month or week). Property and investment values come from
dated valuations, loan balances are worked back from the repayment, and every chart has a "Show the numbers" table.
Periods: this month, last month, this quarter, this financial year, last financial year, everything, and your own
dates (compared with the equal-length period before). Net worth history has its own date range.

## 8. Filters and date ranges on every list page
Every list page (bills, payments, rent, property, wealth, records, plan, people and so on) now has a filter bar:
search, a date range with presets (this month, last month, this quarter, this financial year, last 12 months, custom),
and up to two value filters picked from the columns (for example Status or Kind). Transactions, To review, Record and
Home keep their own filters. Limits: the bar narrows the rows in the tables; cards at the top and total rows are not
recalculated (total rows are hidden while filtering, and the bar says so); the date column is detected from the
table; the sample data has history only from 1 Apr 2025; tenant deposits use the latest figure in the charts.

## 9. Insights for decisions, investigation and planning (Home › Insights)
One page, with person, basis and period (including your own dates) choices:
- **Things worth a look:** plain-language findings with a button to the evidence (category up or down against the
  previous period, one category taking 30% or more, savings rate, periods where spending beat income, unusually large
  payments, uncategorised payments, months of cash, overdue bills).
- **Where the money goes:** bar chart and table by category, with share, previous period, change and a button that opens
  the matching transactions; income by source.
- **Month by month:** stacked chart of the top five categories; fixed or flexible split.
- **Investigate:** biggest payees and the eight largest single payments, each opening the transaction.
- **Decide:** cash against bills, EMIs and the card bill due, and months of cover against a 6 month target.
- **Plan:** "what if I spend X% less on this category" shows the saving a month and a year, the new savings rate and
  months of cash cover.
Limits: findings are simple rules, not advice; fixed or flexible uses a fixed category list; the previous period is
only shown when it has records; month averages count from the first record in the period.


## 10. Users, roles and access (Settings › Users and access)
Who can open the household's records, and what each person may see and change.
- **Two kinds of person.** A *household member* (Asha, Ravi, Meena) or someone *outside the household* (an accountant, a
  property manager, a tenant, a financial adviser). Outside people always have an end date, at most 12 months away.
- **People with access:** both groups in one place with role, what they can see, end date, second sign-in step, last
  sign-in and status (active, invited, paused, ended). A "Needs a look" list flags: no co-owner to step in, ended
  access not removed, access ending within 60 days, no second sign-in step, invitations about to run out, outside people
  who have not signed in for 30 days.
- **Roles:** Owner, Co-owner, Adult member, Dependant, Family viewer (household); Accountant, Bookkeeper, Property
  manager, Financial adviser, Tenant (outside); plus your own roles, such as the sample "Rent collector". Built-in roles
  are fixed; copy one to make your own. A comparison grid shows every role against every part of Truestead.
- **Permissions:** 13 parts (Home, To review, Transactions, Accounts, Bills, Payments, Properties, Plan and tax,
  Wealth, Records, People, Settings, Users and access), each None, View, Change (add and edit) or Full (also delete,
  lock months, change settings). Two extra switches per role: export and share reports; see full account numbers.
  A person can have these two overridden.
- **What a person can see (scope):** all records, only their own, or chosen properties and tenancies. A tenant sees only
  their own tenancy; a property manager only the properties chosen for them.
- **Rules the screens enforce:** exactly one Owner (ownership is handed over, not duplicated); the owner cannot be
  removed; outside roles cannot be given Settings or Users and access; outside people need an end date within 12
  months; duplicate emails are refused; a role in use cannot be deleted; every change is written to the access log.
- **Preview as:** pick any active person (Demo controls, or "Preview the app as this person") to see the app as they
  would: menu items they cannot open are hidden, pages they cannot open say why, and buttons they cannot use are dimmed
  with the reason. The tenant lands on their own tenancy.
- **Access log:** invitations, role and scope changes, pauses, removals, hand-overs and outside people's sign-ins and
  exports.

Limits and what the backend would need: the backend today has three membership roles (owner, member, guest with an
expiry) and exactly one owner per household. Everything finer here (13 areas, levels, custom roles, scope by property or
tenancy, per-person overrides, invitations, access log) is a design proposal and needs new backend models and
server-side checks; the prototype only hides and dims in the browser, which is never real protection. Preview enforces
areas, buttons and property or tenancy scope; it does not filter individual accounts or transactions, and "only their
own records" is described, not simulated. No real invitation, password or second-step sign-in is sent or asked for.
