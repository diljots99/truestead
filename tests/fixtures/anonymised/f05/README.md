# F05 loan fixtures (anonymised)

Only anonymised or synthetic data lives here (CLAUDE.md: no real financial data).

Planned, not yet present (need real statements made anonymous by the owner):

- an InCred statement of account (SOA) with 12 EMIs and one rate change
- a second-lender SOA
- a lender schedule spreadsheet
- a gold-rate series
- an interest certificate

Numeric vectors the tests use (from `specs/007-loan-management/quickstart.md`):

| Vector | Figures |
|---|---|
| First EMI split | outstanding 22,95,000.00 at 12%, EMI 32,500.00: interest 22,950.00, principal 9,550.00 |
| Gold loan LTV | 1,50,000.00 against 40 g of 22 carat: LTV 52.4%, warning trigger about 5,357 a gram at 70% |
| Part-payment | 2,00,000.00 on 4,80,000.00 at 13.5%, both options, no ledger rows created |
| Refinance | old loan 1,20,000.00 cleared, new loan 2,00,000.00, 80,000.00 to savings; only fees are an expense |
