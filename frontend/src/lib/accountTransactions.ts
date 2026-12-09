import Decimal from "decimal.js";

import type { components } from "@/lib/api/schema";
import type { ApiMoney } from "@/lib/format/money";

type Item = NonNullable<components["schemas"]["AccountTransactionPage"]["results"]>[number];

/** One line of an account: the money that went to its debit or credit side, and the balance after it. */
export interface AccountRow {
  /** One entry can touch an account twice, so rows are keyed by line. */
  key: string;
  entryId: string;
  date: string | null;
  description: string;
  category: string | null;
  /** Debit side of this account: money in for a bank account, a payment for a card or loan. */
  debit: ApiMoney | null;
  /** Credit side of this account: money out for a bank account, a purchase or loan taken. */
  credit: ApiMoney | null;
  /** True balance after this line (money owed for a card or loan); null while it is not known. */
  balance: ApiMoney | null;
  /** Plain words for whether the entry is checked. */
  marker: string;
}

/** Column wording: what you owe reads as paid off and added, not as money in and out. */
export function columnWords(owing: boolean) {
  return owing
    ? {
        debit: "Paid off",
        credit: "Added to what you owe",
        balance: "Owed after",
        noun: "Money you owe",
      }
    : { debit: "Money in", credit: "Money out", balance: "Balance after", noun: "Your money" };
}

type Entry = NonNullable<Item["entry"]>;

function categoryOf(entry: Entry, ledgerAccountId: string): string | null {
  const names = new Set<string>();
  for (const line of entry.lines ?? []) {
    if (line.account_id !== ledgerAccountId && line.category?.name) names.add(line.category.name);
  }
  if (names.size > 1) return "Split";
  if (names.size === 1) return [...names][0];
  return entry.kind === "transfer" ? "Transfer" : null;
}

function markerOf(entry: Entry): string {
  return entry.status === "Verified" ? "Verified" : "Not verified yet";
}

/** Money as the API sends it, with the amount kept exact. */
function exact(money: { amount?: string; currency?: string } | null | undefined): ApiMoney | null {
  return money
    ? { amount: new Decimal(money.amount ?? 0).toFixed(2), currency: money.currency ?? "INR" }
    : null;
}

export function toAccountRow(item: Item, ledgerAccountId: string): AccountRow {
  const entry = item.entry ?? {};
  const amount = exact(item.amount);
  return {
    key: item.line_id ?? "",
    entryId: entry.id ?? "",
    date: entry.date ?? null,
    description: entry.description || "No description",
    category: categoryOf(entry, ledgerAccountId),
    debit: item.side === "D" ? amount : null,
    credit: item.side === "C" ? amount : null,
    balance: exact(item.balance_after),
    marker: markerOf(entry),
  };
}
