import Decimal from "decimal.js";

import type { components } from "@/lib/api/schema";
import type { ApiMoney } from "@/lib/format/money";

type Entry = components["schemas"]["Entry"];

export type Direction = "in" | "out" | "transfer" | "other";
export type View = "all" | "categorised" | "uncategorised" | "transfer";
export type Order = "newest" | "oldest" | "largest" | "smallest";

/** One entry as a person thinks of a transaction: where the money moved, what for, how much. */
export interface TransactionRow {
  id: string;
  date: string | null;
  description: string;
  /** Where the money moved: the account it left and the one it reached. */
  accounts: string;
  category: string;
  amount: ApiMoney;
  direction: Direction;
  /** True while the entry is a draft. */
  draft: boolean;
  /** Line numbers of the lines that carry a category, for setting one on many rows at once. */
  categoryLines?: number[];
}

export const DIRECTION_WORDS: Record<Direction, string> = {
  in: "Money in",
  out: "Money out",
  transfer: "Transfer",
  other: "No change",
};

function categoryOf(entry: Entry): string {
  const lines = entry.lines ?? [];
  const named = new Set<string>();
  let anyCategoryLine = false;
  for (const line of lines) {
    if (!line.category) continue;
    anyCategoryLine = true;
    if (line.category.tag_version) named.add(line.category.name as string);
  }
  if (named.size > 1) return "Split";
  if (named.size === 1) return [...named][0];
  return anyCategoryLine
    ? "Uncategorised"
    : entry.kind === "transfer"
      ? "Transfer"
      : "Not a spending or income entry";
}

/**
 * Lines on bank, card and loan accounts are the money; lines with a category (income and expense
 * accounts) say what it was for. A transfer has money lines on both sides, so it nets to nothing.
 */
export function toTransactionRow(entry: Entry): TransactionRow {
  const money = (entry.lines ?? []).filter((line) => !line.category);
  let net = new Decimal(0);
  let debits = new Decimal(0);
  let currency = "INR";
  const from: string[] = [];
  const to: string[] = [];
  for (const line of money) {
    const amount = new Decimal(line.amount?.amount ?? 0);
    currency = line.amount?.currency ?? currency;
    if (line.side === "D") {
      net = net.plus(amount);
      debits = debits.plus(amount);
      to.push(line.account_label ?? "");
    } else {
      net = net.minus(amount);
      from.push(line.account_label ?? "");
    }
  }
  const transfer = entry.kind === "transfer" || (money.length > 1 && net.isZero());
  const direction: Direction = transfer ? "transfer" : net.gt(0) ? "in" : net.lt(0) ? "out" : "other";
  const shown = transfer || net.isZero() ? debits : net.abs();
  return {
    id: entry.id ?? "",
    date: entry.date ?? null,
    description: entry.description || "No description",
    accounts:
      transfer && from.length && to.length
        ? `${from.join(", ")} to ${to.join(", ")}`
        : [...from, ...to].join(", "),
    category: categoryOf(entry),
    amount: { amount: shown.toFixed(2), currency },
    direction,
    draft: entry.state === "draft",
    categoryLines: (entry.lines ?? []).filter((l) => l.category).map((l) => l.line_no ?? 0),
  };
}

export interface Filters {
  account: string;
  category: string;
  view: View;
  from: string;
  to: string;
  q: string;
  min: string;
  max: string;
  order: Order;
}

export const NO_FILTERS: Filters = {
  account: "",
  category: "",
  view: "all",
  from: "",
  to: "",
  q: "",
  min: "",
  max: "",
  order: "newest",
};

const VIEWS: View[] = ["all", "categorised", "uncategorised", "transfer"];
const ORDERS: Order[] = ["newest", "oldest", "largest", "smallest"];

type Params = Record<string, string | string[] | undefined>;

function first(value: string | string[] | undefined): string {
  return (Array.isArray(value) ? value[0] : value) ?? "";
}

/** Filters from the address bar; anything not understood falls back to "no filter". */
export function filtersFromParams(params: Params): Filters {
  const view = first(params.view) as View;
  const order = first(params.order) as Order;
  return {
    account: first(params.account),
    category: first(params.category),
    view: VIEWS.includes(view) ? view : "all",
    from: first(params.from),
    to: first(params.to),
    q: first(params.q).trim(),
    min: first(params.min).trim(),
    max: first(params.max).trim(),
    order: ORDERS.includes(order) ? order : "newest",
  };
}

/** The address-bar form: only what differs from "no filters". */
export function queryString(filters: Filters): string {
  const params = new URLSearchParams();
  for (const key of Object.keys(NO_FILTERS) as (keyof Filters)[]) {
    if (filters[key] !== NO_FILTERS[key]) params.set(key, filters[key]);
  }
  return params.toString();
}

export function pagePath(filters: Filters): string {
  const query = queryString(filters);
  return query ? `/transactions?${query}` : "/transactions";
}

const AMOUNT = /^\d+(\.\d{1,4})?$/;

/** A plain-words problem with the filters, or nothing. */
export function filterProblem(
  filters: Filters,
): { field: "to" | "min" | "max" | "range"; message: string } | undefined {
  if (filters.from && filters.to && filters.from > filters.to) {
    return {
      field: "to",
      message: "The start date is after the end date. Pick a start date on or before the end date.",
    };
  }
  if (filters.min && !AMOUNT.test(filters.min))
    return { field: "min", message: "Write the lowest amount as a number, like 450 or 450.50." };
  if (filters.max && !AMOUNT.test(filters.max))
    return { field: "max", message: "Write the highest amount as a number, like 450 or 450.50." };
  if (filters.min && filters.max && new Decimal(filters.min).gt(filters.max)) {
    return { field: "range", message: "The lowest amount is higher than the highest. Swap them." };
  }
  return undefined;
}

/** What to send the API. Empty filters are left out. */
export function apiQuery(filters: Filters, cursor?: string) {
  return {
    account_id: filters.account || undefined,
    category_id: filters.category || undefined,
    view: filters.view === "all" ? undefined : filters.view,
    from: filters.from || undefined,
    to: filters.to || undefined,
    q: filters.q || undefined,
    amount_min: filters.min || undefined,
    amount_max: filters.max || undefined,
    order: filters.order,
    cursor,
    page_size: 50,
  };
}

export function isFiltered(filters: Filters): boolean {
  return queryString({ ...filters, order: "newest" }) !== "";
}
