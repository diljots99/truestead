# F02 fixtures (anonymised)

Synthetic test data only. Nothing here is real: no real statements, account numbers, names or
amounts (CLAUDE.md, "No real financial data, ever").

| File | What it is |
|---|---|
| `representative_month.json` | One month for a sample household: 8 accounts, about 300 entries, their statements and payment references, with some statements deliberately removed (so coverage finds the gaps) and some transfers deliberately ambiguous (so matching must not auto-link them), plus a USD account. Added with the acceptance tests (T125, T126). |
| `ecb-sample.xml` | A small sample of the European Central Bank's daily reference-rate file, in its published shape, with invented rates. Used by the rate-loading tests (T109); the tests never call the network. |

The accounts and numbers in these files are made up and follow no real institution's formats.
