# Decision log (status of all: prototype only)

| ID | Finding | Was, now | Alternative | Evidence | Trade-off | Users, screens | Validate |
|---|---|---|---|---|---|---|---|
| D1 | UX-001 | owe ₹0; totals include debts and name unknowns | warning banner only | constitution I | needs backend work | all; Home | totals reconcile |
| D2 | UX-002 | nothing; bottom bar | drawer only | patterns.md, R1 | Plan and Accounts sit under More | phones | first click |
| D3 | UX-003 | 54 links; 10 and tabs | collapsible groups | R1, R3 | one more step to some pages | all | tree test |
| D4 | UX-004 | inline editor; Details tab and dialog | accordion | R3 | holders one step away | owner; account | task time |
| D5 | UX-005 | two screens; one queue | keep both, rename | R8, R9, R10 | larger component | owner; To review | completion, errors |
| D6 | UX-006 | all accounts; money accounts | grouped list | heuristic 5 | unusual sources need another kind | Record | error rate |
| D7 | UX-007 | wide table; stacked rows under 768 px | sideways scroll | R4, R5 | weaker comparison on phones | tables | phone test |
| D8 | none | no search; Ctrl+K with a button | header search box | heuristic 7 | hidden shortcut | all | use of search |
| D9 | none | Payroll in sidebar; Accounts, Payslips | keep top level | hypothesis only | the owner asked for it in the sidebar before | owner | ask the owner |
| D10 | none | confirm dialogs; act, then Undo | always confirm | heuristic 3 | product must keep reversals | lists | recovery rate |

<!-- round 2 -->
## Round 2
| ID | Source | Decision | Alternative | Trade-off | Needs backend work? | Validate by |
|---|---|---|---|---|---|---|
| D11 | owner request | Property is a top-level destination | stays under Wealth | one more sidebar item | no | owner review |
| D12 | owner request | Bills (what is owed) and Payments (money that left) are separate lists | one list | two places to learn; each links to the other | a payment object that groups matches | pay-three-bills task |
| D13 | owner request; `obligations/application/matching.py` | One payment, many bills, part payment, leftover kept | one match per action | longer form | the model already allows it per bank line; needs a screen and one call for many | totals reconcile |
| D14 | owner request | A bill page with breakdown, payments, shares, history, document | side panel | one more click from the list | breakdown and payments exist; per-bill shares look new | find-a-detail task |
| D15 | owner request: "bill shares" | Read as: who bears each bill (owners by share, tenants by meter, or a custom split) | ownership shares only | **assumption, please confirm** | custom per-bill split looks new (an obligation has one responsible person) | owner |
| D16 | `properties/domain` | Screens follow the app's own rules: oldest month first, deductions plus refund equal the deposit, rate = (bill less owner charges) / units | new rules | none | mostly screens only | unit tests exist in the backend |
| D17 | owner request: keep every feature | Every current screen mapped; less used pages as chips under a tab | cut or hide them | two levels of tabs | no | tree test |
| D18 | owner request: appliances and vehicles | Appliances live under the property they are in (warranty, AMC, services, cost of ownership); vehicles under Wealth and cover (fuel, service, value, papers, cost of ownership). Both count in net worth at current value | one generic asset list | two more places to look | the current Assets screens (value, warranty, service visits) are kept and link to both | find-an-appliance and log-a-fill-up tasks |
| D19 | owner request: owner, possessor and payer differ | Every thing has legal owner, holder, payer and a rule for who bears cost; the difference becomes a balance between people with settle up | one owner field | one more concept to learn, explained on the card | the backend allows one responsible person per obligation | owner |
| D20 | owner request: filters and date ranges everywhere, real charts | One shared filter bar injected on every table page; charts are plain SVG with a numbers table behind each | per-page filters | filters do not recalculate cards | many pages, one pattern is cheaper to learn | owner |
| D21 | owner request: help decisions, investigation and planning from the data | One Insights page that goes from finding to evidence to what-if, every finding links to the records behind it | many separate reports | rules are simple and not advice | people act on what they can check | owner |
| D22 | owner request: detailed user access and RBAC; people inside and outside the household | Role-based access: 13 parts, four levels, scope by property or tenancy, outside people always time-limited, one owner, a "preview as this person" view, an access log | per-user switches; one flat role list | many parts to learn; mitigated by 10 ready-made roles | **new backend models and server-side checks** (today: owner, member, guest; one owner) | owner |
