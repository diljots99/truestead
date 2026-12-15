# Audit findings and backlog

"Observed" means seen in the run or read in code. Listed in priority order. Effort XS to XL.

| ID | Sev | Conf | Screen / source | Observed problem | User impact | Proposed | Effort | Acceptance |
|---|---|---|---|---|---|---|---|---|
| UX-001 | S4 | High | / and /net-worth; `accounts/application/networth_adapter.py` | owe is ₹0.00 and "Everything you have recorded is counted" while loans total ₹38,40,000.00; investments absent too | decisions on a wrong net worth | loans, cards, investments, property report into net worth; until then say "Incomplete" beside the figure | L | headline includes debts or says incomplete |
| UX-002 | S4 | High | below 1024 px; `AppShell.tsx` (`hidden lg:block`) | no navigation | phone and tablet users cannot move between sections | bottom bar and More | M | all sections reachable at 375 px |
| UX-003 | S3 | High | shell | 54 links, 2,260 px tall, no `aria-current`, overlapping names (What is due, Coming up, Bills and payments, Recurring, Subscriptions) | hunting, lost place | 10 destinations, tabs, marker | L | current page marked |
| UX-004 | S3 | High | /accounts/[id] | holder editor always open above the transactions | main job pushed down | tabs; editor in a dialog | M | table visible at 1280x800 |
| UX-005 | S3 | High | /triage, /review, /rules | two categorising screens with different models | unsure where to work | one queue with single and bulk | L | one entry point |
| UX-006 | S3 | High | /record; `RecordForm.tsx` | "Paid from" lists loans, a bond fund and an insurer plan beside bank accounts; first item preselected | wrong account recorded | money accounts only, remember last | S | only money accounts for money out |
| UX-007 | S2 | High | /transactions, /general-ledger at 375 px | page scrolls sideways (154 px, 380 px) | cut-off figures | stacked rows; contained scroll | M | no page overflow at 320 px |
| UX-008 | S2 | High | / | raw labels "epf employee", "nps employer", "eps employer" | reads as a fault | plain labels | XS | no raw keys |
| UX-009 | S2 | High | /review | "Paid ₹500.00 for Uncategorised from ..." repeats the amount and a placeholder | slow scanning | show description or payee | S | amount appears once |
| UX-010 | S2 | Medium | sign-in; `SignInForm.tsx` | submitting before the security cookie arrives gives 403 shown as "email and password don't match" (seen in automation) | a correct password looks wrong | wait for the token; own message for 403 | S | early submit works |
| UX-011 | S2 | High | sign-in; `lib/auth.ts` | font files redirect to sign-in when signed out | fallback fonts on first screen | allow `/fonts/` | XS | fonts return 200 |
| UX-012 | S2 | Medium | /transactions | Direction column repeats the sign; no totals for a filtered set | width, extra work | drop column, add totals | S | totals follow filters |
| UX-013 | S2 | Medium | /payees | 82 buttons on one long page | dense | search first, detail on demand | M | |
| UX-014 | S1 | High | /review | one colour-contrast failure (axe) | low vision | token pair | XS | axe clean |
| UX-015 | S1 | Medium | many routes, dev server | "Math.random() while prerendering" console errors | developer noise; production effect unverified | investigate | S | clean console |

Validation for each: its acceptance check and the tasks in `15`. UX-001 to 004 and 008 affect every visit to
that screen. Screenshots: `../screenshots/before`. UX-010, 011 and 015 are code fixes with no prototype screen.

## Heuristics
1 status: no current-page marker. 2 real world: good plain words except UX-008. 3 control: triage undo is good.
4 consistency: UX-005. 5 prevention: UX-006. 6 recognition: keys and rules are shown. 7 efficiency: good triage
keys, no global search. 8 minimalism: UX-004. 9 recovery: record errors are clear; UX-010 is not. 10 help: inline.

## Other dimensions
Tokens and type are strong and preserved. Charts barely audited (little seeded data). Exports re-authenticate and
sealed values are audited: keep. Indian grouping is right; Indic fonts not tested. AI UX not applicable (F18 not
built). Performance not measured (development server).
