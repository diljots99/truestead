# Worked households for the financial reports (F11)

Each household has a `seed/` (what gets posted) and an `expected/` (the figures a person can
compute by hand). The expected figures are written from the seed using only addition and
subtraction on paper, never by running the report code, so a mistake in the code cannot also be in
the expected file.

## Household A: simple salaried (included)

Two bank accounts opened on 1 Apr 2026, three months of salary, rent and groceries, one transfer to
savings. For 1 Apr to 30 Jun 2026:

- Income: 3 × 100,000.00 = 300,000.00
- Expenses: rent 3 × 25,000.00 = 75,000.00, groceries 6,000.00 + 7,500.00 + 5,000.00 = 18,500.00,
  so 93,500.00
- Net savings: 300,000.00 − 93,500.00 = 206,500.00
- Salary account at 30 Jun: 40,000.00 + 300,000.00 − 93,500.00 − 30,000.00 = 216,500.00
- Savings account at 30 Jun: 10,000.00 + 30,000.00 = 40,000.00
- Assets 256,500.00, no liabilities, net worth 256,500.00

The transfer moves money between the household's own accounts, so it is in neither income nor
expenses.

## Households B and C (not yet written)

B (multi-member with loans, an EMI card, investments, gold and company receivables) and C (edge
cases) need ports that are not in this tree yet (loans, cards) and a person to check the hand
calculations. They are listed in `docs/pending-work.md`.

Load a household into a development database with:

    uv run python manage.py load_worked_household A --owner-email owner@truestead.test
