# 023: Salary slips (payroll)

Read salary slip PDFs and keep, per month, gross earnings, each deduction (tax deducted, PF, ESI and
the rest) and net pay. Point each net pay at the salary credit already in the ledger from the bank
statement; never create a second income entry.

## Requirements
- R1. A slip is read by a built-in reader on statement ingestion (kind `payslip`); identity details on
  the slip (PAN, UAN, bank account, name) are not read or stored.
- R2. A slip is recorded only when its own figures tie out: earnings add up to gross earnings,
  deductions add up to gross deductions, and gross less deductions equals net pay. Otherwise it waits
  in the review queue and nothing is recorded.
- R3. The same slip read twice is one payslip (content key).
- R4. The net pay is matched to a posted credit of exactly that amount in an asset account, from the
  1st of the slip's month to the 15th of the next. One credit: matched. None: unmatched. Several
  equally near month end: ambiguous. A credit is never used for two slips. Rematching can be run
  again after more bank statements are loaded.
- R5. Only the household owner adds slips or rematches.

## Not in this feature yet
- Feeding EPF and NPS contributions to the net worth dashboard (`PayrollContributionSource`), and
  feeding salary and tax deducted to the tax planner (`DocumentsAdapter`). The records here are what
  both need.
- A screen: slips are loaded and listed through the API.
