import type { components } from "@/lib/api/schema";

export type GeneralLedgerPage = components["schemas"]["GeneralLedgerPage"];
export type GeneralLedgerRow = components["schemas"]["GeneralLedgerRow"];
type Balance = components["schemas"]["GeneralLedgerBalance"];

export interface Filters {
  account: string;
  from: string;
  to: string;
  q: string;
}

/** The first day of the household's current month to today, as the default range. */
export function currentMonth(today: string): { from: string; to: string } {
  return { from: `${today.slice(0, 8)}01`, to: today };
}

type Params = Record<string, string | string[] | undefined>;

function first(value: string | string[] | undefined): string {
  return (Array.isArray(value) ? value[0] : value) ?? "";
}

/** Filters from the address bar. A missing range means "this month"; an empty one means "all time". */
export function filtersFromParams(params: Params, today: string): Filters {
  const month = currentMonth(today);
  const hasRange = "from" in params || "to" in params;
  return {
    account: first(params.account),
    from: hasRange ? first(params.from) : month.from,
    to: hasRange ? first(params.to) : month.to,
    q: first(params.q).trim(),
  };
}

/** The address-bar form of the filters. The range is always written, so "all time" survives. */
export function queryString(filters: Filters): string {
  const params = new URLSearchParams();
  if (filters.account) params.set("account", filters.account);
  params.set("from", filters.from);
  params.set("to", filters.to);
  if (filters.q) params.set("q", filters.q);
  return params.toString();
}

export function rangeError(filters: Pick<Filters, "from" | "to">): string | undefined {
  return filters.from && filters.to && filters.from > filters.to
    ? "The start date is after the end date. Pick a start date on or before the end date."
    : undefined;
}

/** What to send the API: empty filters are left out. */
export function apiQuery(filters: Filters, cursor?: string) {
  return {
    account_id: filters.account || undefined,
    from: filters.from || undefined,
    to: filters.to || undefined,
    q: filters.q || undefined,
    cursor,
  };
}

export const KIND_LABEL: Record<string, string> = {
  income: "Income",
  expense: "Expense",
  transfer: "Transfer",
  split: "Split",
  opening_balance: "Opening balance",
  journal: "Journal",
  adjustment: "Adjustment",
  reversal: "Reversal",
  reclassification: "Recategorised",
  exchange: "Currency exchange",
};

export function kindLabel(kind: string | undefined): string {
  return (kind && KIND_LABEL[kind]) || "Entry";
}

/** A short entry number for the table; the full id is in the link and the export. */
export function entryNumber(id: string | undefined): string {
  return (id ?? "").slice(0, 8);
}

/** "owed" for a card or loan balance: said in words, not by colour or sign alone. */
export function balanceWords(balance: Balance | null | undefined): string {
  return balance?.nature === "owed" ? "owed" : "";
}

const amountOf = (balance: { amount?: string } | null | undefined): string => balance?.amount ?? "";

export interface RangeTotal {
  currency: string;
  debit: { amount: string; currency: string };
  credit: { amount: string; currency: string };
}

/** The range totals with every figure filled in, so the table never shows a blank for a sum. */
export function rangeTotals(page: GeneralLedgerPage): RangeTotal[] {
  return (page.totals ?? []).map((t) => {
    const currency = t.currency ?? "INR";
    return {
      currency,
      debit: { amount: t.debit ?? "0", currency },
      credit: { amount: t.credit ?? "0", currency },
    };
  });
}

/** A spreadsheet would run a cell that starts with these as a formula; a leading quote stops that. */
function safeText(text: string): string {
  return /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
}

function cell(value: string): string {
  return /[",\n\r]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}

/** The loaded rows as CSV: opening row, every line, then the range totals. Amounts stay exact text. */
export function toCsv(page: GeneralLedgerPage, rows: GeneralLedgerRow[]): string {
  const withBalance = Boolean(page.account) && rows.some((r) => r.balance);
  const header = [
    "Posting date",
    "Account",
    "Description",
    "Debit",
    "Credit",
    ...(withBalance ? ["Balance"] : []),
    "Entry type",
    "Entry number",
    "Against account",
  ];
  const blank = (n: number) => Array<string>(n).fill("");
  const lines: string[][] = [header];
  if (page.opening_balance) {
    lines.push([
      page.from ?? "",
      "Opening",
      "",
      "",
      "",
      ...(withBalance ? [amountOf(page.opening_balance)] : []),
      ...blank(3),
    ]);
  }
  for (const row of rows) {
    lines.push([
      row.date ?? "",
      safeText(row.account_name ?? ""),
      safeText(row.description ?? ""),
      row.debit?.amount ?? "",
      row.credit?.amount ?? "",
      ...(withBalance ? [amountOf(row.balance)] : []),
      kindLabel(row.kind),
      row.entry_id ?? "",
      safeText((row.against ?? []).join("; ")),
    ]);
  }
  for (const total of rangeTotals(page)) {
    lines.push([
      "",
      `Totals (${total.currency})`,
      "",
      total.debit.amount,
      total.credit.amount,
      ...(withBalance ? [amountOf(page.closing_balance)] : []),
      ...blank(3),
    ]);
  }
  return lines.map((line) => line.map(cell).join(",")).join("\r\n");
}

export function csvFileName(filters: Filters): string {
  const range = filters.from || filters.to ? `-${filters.from || "start"}-to-${filters.to || "today"}` : "";
  return `general-ledger${range}.csv`;
}

/** Hand the CSV to the browser as a download. */
export function downloadCsv(name: string, csv: string): void {
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}
