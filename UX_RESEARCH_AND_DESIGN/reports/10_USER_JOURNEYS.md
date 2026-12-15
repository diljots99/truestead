# Journeys

```mermaid
flowchart LR
 U[Upload statement] --> C{Checks pass?}
 C -- no --> F[Review lines, nothing posted] --> U
 C -- yes --> V[To review] --> K[Categorise or bulk] --> X[Confirm transfers] --> Hm[Home totals current]
```

| Journey | Start | Steps in the prototype | Recovery | Role differences |
|---|---|---|---|---|
| Clear the queue | Home, Review | keys 1 to 6, or select all and set | Z or Undo | viewer: disabled with a reason |
| Record cash spend | Record | amount, Record money out | error summary, Undo | viewer: blocked with explanation |
| Pay a bill | Bills | Mark paid | Undo | no money moves |
| Check an account | Accounts | read Balance after | correct the entry | change holder: owner only |
| Fix a mistake | a transaction | correct, save | history kept; locked month explained | |
| Export | Records, Reports | Export, confirm | cancel | |

Alternative flows: apply one category to all matches and save a rule; split from the entry page.
