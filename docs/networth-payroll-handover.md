# Hand-over: payroll and EPF/NPS contributions for the net worth dashboard

The net worth dashboard (F07, `specs/010-net-worth-dashboard`) counts employer and employee EPF and
NPS contributions as part of what a household saved in a month. It cannot read them from the
ledger, because they never touch a bank account (they go from the payslip straight to the fund).

## What the dashboard expects

A module registers one object that satisfies `PayrollContributionSource`
(`backend/pfm/common/networth_contract.py`) from its `AppConfig.ready()`:

```python
from pfm.common import registry
registry.register_source("payroll", MyPayrollSource())
```

`contributions(months, scope)` returns one `PayrollMonth` per month it knows about, with
`epf_employee`, `epf_employer`, `nps_employee`, `nps_employer` and `eps_employer` as `Decimal` or
`None`. `None` means the slip or statement is missing, never zero.

## Until it exists

No module registers the source, so every month's contributions are Unknown. The dashboard says so
("no salary slip or EPF/NPS statement yet, so contributions aren't counted") and shows the savings
rate both with and without them. Nothing is guessed.

## Who should build it

Whichever module first parses salary slips or EPF and NPS statements: statement ingestion
(`specs/004-statement-ingestion`) for slips, or investments (`specs/009-investment-portfolio`) for
EPF and NPS statements. A matching task line is added to the 004 task list.
