"""What an AI assistant may read from the optimizer: nothing, unless the owner opts in (FR-018).

Saved analyses and plans describe the household's debts and liquidity. The assistant feature
(F21) must treat these tables as excluded by default and include them only for an owner who has
opted in; the boundary test pins the list so a new optimizer table cannot be forgotten.
"""

from __future__ import annotations

DEFAULT = "excluded"
EXCLUDED_TABLES = (
    "optimizer_tax_input",
    "optimizer_settings",
    "optimizer_analysis",
    "optimizer_analysis_state",
    "prepayment_plan",
    "prepayment_plan_item",
)
