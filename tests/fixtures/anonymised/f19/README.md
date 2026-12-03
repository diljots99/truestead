# F19 anonymised fixtures

Synthetic data for the credit-card tests. **No real statement, card number, name, merchant or
amount from a real account may ever be added here.** Descriptions are generic and amounts are
invented. Real issuer statements (slice, OneCard, SBI Card) are anonymised by the owner before
they are added; until then the acceptance harness uses the synthetic summaries below.

| File | Use |
|---|---|
| `onecard_summary.json`, `slice_summary.json`, `sbicard_summary.json` | Golden summaries for the three issuers (SC-001) |
| `fy2025_26_charges.json` | Charge lines for one financial year and the expected totals (SC-006) |
