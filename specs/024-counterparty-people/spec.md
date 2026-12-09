# 024: UPI ids and counterparty people

The owner has thousands of person-to-person UPI payments across more than a thousand people. This
feature lets the owner tell Truestead who is who: which UPI ids belong to which of their own
accounts (so a payment to one is an own-account transfer), which belong to which person, what each
person is to them, and what a payment was for (one payment can be several things).

## What already exists and is extended, not duplicated

| Existing | Where | Used here |
|---|---|---|
| UPI narration parsing (payee, VPA, RRN) | `ingestion/domain/upi.py`, `ingestion/application/facts.py` | Read as is. The narration is never changed. |
| **Payee** (a name, optional link to a household person), name and VPA aliases, merge and undo, per-entry current payee (versioned) | `categorisation` (`cat_payee`, `cat_payee_alias`, `cat_entry_payee`, `payees.py`, `/payees`) | This **is** the counterparty person. It gains notes, roles, UPI ids, paging and balance. No second "person" table. |
| Household members (`/people`, F02) | `accounts` | Untouched. A payee may still point at one (`person_id`) when the counterparty is a member. |
| Transfer matching (proposals, reasons, outside transfers) | `accounts/application/transfers.py`, `domain/matching.py` | Gains one reason, "UPI id of your own account". |
| `/rules/payees` (link payees), `/upi` (UPI insights) | `frontend` | Kept. The new page is the place to manage who is who. |

## Requirements

### UPI ids (first-class)
- R1. A UPI id is a record, stored trimmed and in lower case, unique within a household. It is
  attached to exactly one thing: one of the household's financial accounts, or one counterparty
  person. An account may have many UPI ids; a person may have many.
- R2. Adding a UPI id already attached elsewhere is refused with the name of where it is. It can be
  moved (R3).
- R3. The owner can move a UPI id from a person to an account or the other way, or to another
  person. Entries already read keep their narration; their person is re-read by R9.
- R4. Only the household owner adds, moves or removes UPI ids. Other members can read UPI ids of
  accounts they can see and of people. Every change is audited.

### Counterparty people
- R5. A person (payee) has a display name, free notes and any number of roles (tags such as family,
  friend, rent, household help, business, lender, borrower, or the owner's own words). Roles are
  stored lower case, trimmed, at most 40 characters, at most 12 per person.
- R6. Name variants are the person's name aliases already kept by categorisation. UPI ids group
  variants: every narration name seen with one UPI id belongs to the same person.
- R7. Two people can be merged. Their UPI ids, name variants, entries, associations and roles move
  to the one kept; the merge can be undone. Nothing is deleted.
- R8. The list is paged, searchable (name, variant, UPI id), filterable by role and sortable by
  name, number of entries and last seen, in a fixed number of queries however many people there are.

### Detection
- R9. When an entry is read (and on request for one UPI id, "Re-read entries"):
  - UPI id of an own account: the entry has no person; the entry is flagged "to your own account".
  - UPI id of a person: the entry is attached to that person.
  - otherwise as today (a new person is created from the narration).
- R10. Transfer matching adds the reason "UPI id of your own account" when one side's narration
  carries a UPI id attached to the other side's account. It only strengthens a proposal; it never
  links on its own (the existing rule for auto-linking is unchanged). An outside (one-sided)
  transfer whose UPI id belongs to an own account is shown with that account as a hint.
- R11. A bulk, idempotent "Seed people" step reads UPI entries that have no person yet and creates
  or finds people grouped by UPI id, as R9 does. It runs only when the owner asks.

### Many meanings per payment
- R12. An entry can have several **associations**. Each names a person, a kind, an optional amount
  (the part of the payment it covers; blank means all of it) and a note. The amounts of one
  entry's associations never add up to more than the entry. Associations never edit the entry or
  its narration.
- R13. Kinds: lent, repaid to me, borrowed, repaid by me (these four move a balance); shared cost,
  gift, rent, household help, business, other (these do not).

### Running balance
- R14. The balance with a person is "they owe you" (positive) or "you owe them" (negative):
  lent + repaid by me − repaid to me − borrowed. It is shown with the person's list row when they
  have a lender or borrower role or any balance association, and as a dated running total on the
  person's page. One currency (the entries' own) is assumed; mixed currencies show "Unknown".

### Screens
- R15. Account page: a section to add and remove UPI ids for that account.
- R16. A People table page (`/payees`): DataTable with search, sort, role filter, paging; inline
  edit of display name and roles; merge; open a person to see their entries, UPI ids, name
  variants, associations and running balance; "Seed people" for the owner.

## Clarifications (decided; the owner may overrule)

| # | Question | Decision |
|---|---|---|
| C1 | New table or extend Payee? | Extend Payee (no duplicate concept). |
| C2 | Fixed or custom roles? | Free tags, with suggestions. |
| C3 | Case of UPI ids | Lower case (new table); the old alias table keeps its upper-case rows, read as legacy. |
| C4 | Own-account UPI id that already created a person | Refused with a hint; the owner moves it (R3). |
| C5 | Page name | "Payees" in navigation, heading "People and businesses you pay". |
| C6 | Auto-link own-UPI transfers | No (constitution: unambiguous reference only). |

## Open questions for the owner (interim defaults in use)
- Q1. Is "Payees" the right name for the page, given `/people` already means household members?
- Q2. Should two people with the same name but different UPI ids stay separate? Today they are
  grouped by name when no UPI id matches (existing behaviour). Interim: unchanged.
- Q3. A lender or borrower in another currency: interim "Unknown" balance.
- Q4. Should associations also change the entry's category (for example "gift")? Interim: no.

## Not in the first slice
Splitting one entry into several ledger lines from associations (categorisation owns splits);
reminders for money owed; an import of contacts; payments (never: constitution VI).
