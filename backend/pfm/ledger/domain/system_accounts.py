"""System ledger accounts every household gets (data-model.md LedgerAccount.is_system)."""

SYSTEM_ACCOUNTS: tuple[tuple[str, str, str], ...] = (
    ("SYS-OPENING-EQUITY", "Opening balance equity", "equity"),
    ("SYS-FX", "Currency exchange", "equity"),
    ("SYS-TRANSFER-IN-TRANSIT", "Transfer in transit", "liability"),
    ("SYS-UNCAT-INCOME", "Uncategorised income", "income"),
    ("SYS-UNCAT-EXPENSE", "Uncategorised expense", "expense"),
    ("SYS-RECEIVABLES", "Receivables from persons", "asset"),
    ("SYS-PAYABLES", "Payables to persons", "liability"),
    ("SYS-HOUSEHOLD-INCOME", "Household income", "income"),
    ("SYS-HOUSEHOLD-EXPENSES", "Household expenses", "expense"),
    ("SYS-TDS", "Tax deducted at source", "asset"),
    ("SYS-FX-RESULT", "Exchange gains and revaluation", "equity"),
    ("SYS-REALISED-GAIN", "Realised investment gains", "income"),
    ("SYS-INVEST-TRANSIT", "Investment cash in transit", "asset"),
    ("SYS-UNTRACKED-FUNDING", "Funded from untracked source", "equity"),
    ("SYS-LOAN-PURCHASE-PENDING", "Loan-funded purchases pending asset", "asset"),
    ("SYS-INSURER-RECEIVABLE", "Receivables from insurers", "asset"),
    ("SYS-ASSET-DISPOSAL", "Asset disposals (not income or spending)", "equity"),
    ("SYS-RENT-ADVANCE", "Rent received in advance", "liability"),
    ("SYS-DEPOSITS-HELD", "Security deposits held", "liability"),
)
