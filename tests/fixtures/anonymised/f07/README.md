# F07 fixtures: households with hand-computed totals

Synthetic data only. No real names, numbers or statements. The tests build these households in code
(`backend/tests/fakes/networth.py`, `backend/tests/integration/networth/`); this file records the
expected answers so a reviewer can check them by hand.

## Household A: the spec's worked example (acceptance scenario 1)

| Item | Side | Amount |
|---|---|---|
| Savings account | asset | ₹2,50,000.00 |
| Fixed deposit | asset | ₹3,00,000.00 |
| Mutual funds (cost ₹3,50,000.00) | asset | ₹4,00,000.00 |
| EPF | asset | ₹5,40,000.00 |
| Home loan | liability | ₹30,00,000.00 |
| Card (billed) | liability | ₹2,50,000.00 |
| Borrowed from a friend | liability | ₹1,53,000.00 |

Assets ₹14,90,000.00; liabilities ₹34,03,000.00; net worth −₹19,13,000.00 (negative, shown as such).

## Household B: shares

One joint account holding ₹1,000.00: legal 70/30, responsibility 20/80. Owner's figure is ₹700.00 on
the legal basis and ₹200.00 on the responsibility basis; both people's figures add to ₹1,000.00.

## Household C: unknowns (scenario 2)

Three items with no value (no published price, no opening balance, no exchange rate). Totals exclude
them and say "excludes 3 items"; resolving one moves it into the totals.

## Payroll months (scenario 6)

| Month | EPF employee | EPF employer | NPS | EPS employer | Result |
|---|---|---|---|---|---|
| 2026-11 | ₹6,000.00 | ₹6,000.00 | ₹0.00 | ₹1,250.00 | counted ₹12,000.00; EPS shown apart |
| 2026-10 | missing | missing | missing | missing | Unknown and named; take-home-only rate shown |

Take-home ₹1,00,000.00, expenses ₹70,000.00: take-home-only rate 30.00%; with counted contributions
income ₹1,12,000.00, savings ₹42,000.00, rate 37.50%.

## Back-dated correction (scenario 8)

A ₹5.00 expense dated 15 Oct, posted on 2 Nov after the 31 Oct view was marked. The 31 Oct view
shows "changed since you last looked" and lists the entry; every month-end from October on is
flagged in the history view.
