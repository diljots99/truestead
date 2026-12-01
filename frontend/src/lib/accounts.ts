/** Plain-language wording for accounts (DESIGN_RULES.md "Voice": "Money you owe", not "Liabilities"). */

export const TYPE_LABEL: Record<string, string> = {
  savings: "Savings account",
  current: "Current account",
  salary: "Salary account",
  cash_wallet: "Cash wallet",
  prepaid_wallet: "Prepaid wallet",
  credit_card: "Credit card",
  fixed_deposit: "Fixed deposit",
  recurring_deposit: "Recurring deposit",
};

export const TYPE_ORDER = Object.keys(TYPE_LABEL);

export const NETWORKS = ["visa", "mastercard", "rupay", "amex", "diners", "other"] as const;

/** What the balance means, in words. A card is money you owe; an overpaid card owes you. */
export function natureWords(nature: string | null | undefined): string {
  switch (nature) {
    case "owed":
      return "You owe";
    case "owed_to_me":
      return "The card owes you";
    case "owned":
      return "You have";
    default:
      return "Balance";
  }
}

export function typeLabel(type: string | undefined): string {
  return (type && TYPE_LABEL[type]) || "Account";
}
