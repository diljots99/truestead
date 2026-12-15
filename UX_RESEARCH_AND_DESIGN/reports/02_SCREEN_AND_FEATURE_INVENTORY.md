# Screen inventory (primary screens)

| ID | Route | Purpose | Role | Primary action | Secondary |
|---|---|---|---|---|---|
| S01 | /sign-in | Sign in | all | Sign in | theme |
| S02 | / | Household totals | owner, member | See breakdown | scope, basis, as of |
| S03 | /accounts | Accounts list | owner, member | Add an account | sort |
| S04 | /accounts/[id] | One account | owner | record | holders, statements, reconcile |
| S05 | /transactions | All lines | owner, member | open entry | filters, views, load more |
| S06 | /triage | Categorise one at a time | owner | accept category | skip, split, transfer, undo |
| S07 | /review | Categorise in bulk | owner | categorise selected | select all |
| S08 | /record | Record money | owner | record | draft, split |
| S09 | /dues, /upcoming, /obligations, /subscriptions, /recurring | Bills | owner | add, mark paid | |
| S10 | /loans, /loans/[id] | Loans and schedules | owner | add | calculators |
| S11 | /net-worth, /reports, /general-ledger | Records and reports | owner | export | periods |
| S12 | /payees, /people, /rules | Who is who | owner | add | UPI ids |
| S13 | /documents, /imports | Files and statements | owner | upload | search, bin |

Components and states per screen are not tabulated separately. Per-route measures (links, buttons, fields,
height, overflow, axe) are in `../testing/before_measures.json`. Other routes: `20_FEATURE_PRESERVATION_MATRIX.md`.
