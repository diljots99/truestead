# Executive summary

Truestead's visual language is sound: tokens, type, plain words, honest "Unknown" values. Its main problems are
structural. The findings below come from a local run with invented data (36 routes at 1280 and 375 px).

## Fix first
1. **UX-001 (S4)** Home says "What you owe ₹0.00" while the Loans page shows ₹38,40,000.00 in the same household.
   Only the accounts module reports into net worth (`backend/pfm/accounts/infrastructure/apps.py`), so loans and
   cards are left out. A footnote says "Not yet tracked", but the headline and "Everything you have recorded is
   counted" say the opposite.
2. **UX-002 (S4)** Below 1024 px there is no navigation: the sidebar is hidden and nothing replaces it.
3. **UX-003 (S3)** 54 sidebar links in one 2,260 px column, and none marks the current page.
4. **UX-004 (S3)** An account page opens on the "Change who holds it" form; transactions sit below it.
5. **UX-005 (S3)** Categorising is spread over Categorise, Review and Rules.

## Direction
Workflow-optimised (Direction B): 10 destinations, one "To review" queue, account pages that open on
transactions, a bottom bar on phones, Ctrl+K search. Same colours, fonts and wording.

## Expert score (self-assessed, not user-tested)
Existing 48/100. Prototype 80/100. Performance is unscored for both (95% of the weighting covered).

## Limits
No real users, analytics or competitor accounts were used. The prototype covers the primary workflows, not all
routes (see `20_FEATURE_PRESERVATION_MATRIX.md`). Its score is judged by its own author.

<!-- round 2 -->
## Round 2 (owner feedback: property, bills and payments, nothing removed)
- **Property** is its own destination: overview, properties, tenants, rent collection, security deposits, utilities
  and meters, tenant bills, repairs, staff and vendors, plus a page per property and per tenancy.
- **Bills and Payments are separate.** Every bill opens to its details. One payment can cover many bills, fully or
  partly.
- **Nothing is left without a home:** all 140 screens of today's app are listed with their new place (in the
  prototype under Settings, Where everything is). This replaces the coverage limit and the "10 destinations"
  statement above: there are now 12.
- **UX-016 (S3)** The backend has utility billing, meter readings, tenant bills, move-out settlement and rent
  matching, but I found no screen in `frontend/src` that calls them. See `20`.
- The 48/80 scores are from round 1 and were not re-scored.
