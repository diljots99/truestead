import { describe, expect, it } from "vitest";

import {
  apiQuery,
  filterProblem,
  filtersFromParams,
  isFiltered,
  NO_FILTERS,
  pagePath,
  queryString,
  toTransactionRow,
} from "@/lib/transactions";

const money = (amount: string) => ({ amount, currency: "INR" });
const cat = (name: string, tag_version = 1) => ({ id: "c", name, tag_version });

function entry(over: Record<string, unknown> = {}) {
  return {
    id: "e1",
    state: "posted",
    kind: "expense",
    date: "2026-11-02",
    description: "Test groceries",
    lines: [
      { side: "D", account_label: "Household expenses", amount: money("450.00"), category: cat("Groceries") },
      { side: "C", account_label: "Test Savings", amount: money("450.00"), category: null },
    ],
    ...over,
  } as never;
}

describe("toTransactionRow", () => {
  it("reads spending as money out of the account, with its category", () => {
    expect(toTransactionRow(entry())).toEqual({
      id: "e1",
      date: "2026-11-02",
      description: "Test groceries",
      accounts: "Test Savings",
      category: "Groceries",
      amount: money("450.00"),
      direction: "out",
      draft: false,
      categoryLines: [expect.any(Number)],
    });
  });

  it("reads income as money in and a draft as a draft", () => {
    const row = toTransactionRow(
      entry({
        kind: "income",
        state: "draft",
        lines: [
          { side: "D", account_label: "Test Savings", amount: money("500.00"), category: null },
          { side: "C", account_label: "Salary", amount: money("500.00"), category: cat("Pay") },
        ],
      }),
    );
    expect(row).toMatchObject({ direction: "in", category: "Pay", draft: true, accounts: "Test Savings" });
  });

  it("reads a transfer as from one account to another, with no category", () => {
    const row = toTransactionRow(
      entry({
        kind: "transfer",
        lines: [
          { side: "D", account_label: "Test Card", amount: money("100.00"), category: null },
          { side: "C", account_label: "Test Savings", amount: money("100.00"), category: null },
        ],
      }),
    );
    expect(row).toMatchObject({
      direction: "transfer",
      accounts: "Test Savings to Test Card",
      category: "Transfer",
      amount: money("100.00"),
    });
  });

  it("names a split, an untagged line, and an entry with neither", () => {
    const split = toTransactionRow(
      entry({
        lines: [
          { side: "D", account_label: "A", amount: money("5.00"), category: cat("Food") },
          { side: "D", account_label: "B", amount: money("5.00"), category: cat("Fuel") },
          { side: "C", account_label: "Test Savings", amount: money("10.00"), category: null },
        ],
      }),
    );
    expect(split.category).toBe("Split");
    const untagged = toTransactionRow(
      entry({
        lines: [
          { side: "D", account_label: "A", amount: money("5.00"), category: cat("Uncategorised", 0) },
          { side: "C", account_label: "Test Savings", amount: money("5.00"), category: null },
        ],
      }),
    );
    expect(untagged.category).toBe("Uncategorised");
    const journal = toTransactionRow(
      entry({
        kind: "journal",
        lines: [
          { side: "D", account_label: "Opening equity", amount: money("7.00"), category: null },
          { side: "C", account_label: "Opening equity", amount: money("7.00"), category: null },
        ],
      }),
    );
    expect(journal).toMatchObject({ direction: "transfer", category: "Not a spending or income entry" });
  });

  it("copes with a sparse entry", () => {
    const row = toTransactionRow({
      lines: [
        { side: "D", category: null },
        { side: "C", category: null },
      ],
    } as never);
    expect(row).toMatchObject({ id: "", date: null, description: "No description", direction: "transfer" });
    expect(toTransactionRow({} as never)).toMatchObject({ direction: "other", amount: money("0.00") });
    const lone = toTransactionRow({
      kind: "expense",
      lines: [{ side: "D", account_label: "X", amount: { amount: "3", currency: "USD" }, category: null }],
    } as never);
    expect(lone).toMatchObject({ direction: "in", amount: { amount: "3.00", currency: "USD" } });
  });
});

describe("filters", () => {
  it("reads the address bar and ignores what it does not understand", () => {
    expect(filtersFromParams({})).toEqual(NO_FILTERS);
    expect(
      filtersFromParams({
        account: ["a", "b"],
        category: "c",
        view: "categorised",
        from: "2026-01-01",
        to: "2026-02-01",
        q: " x ",
        min: "1",
        max: "9",
        order: "largest",
      }),
    ).toEqual({
      account: "a",
      category: "c",
      view: "categorised",
      from: "2026-01-01",
      to: "2026-02-01",
      q: "x",
      min: "1",
      max: "9",
      order: "largest",
    });
    expect(filtersFromParams({ view: "bogus", order: "bogus" })).toMatchObject({
      view: "all",
      order: "newest",
    });
  });

  it("writes only what differs from no filters", () => {
    expect(queryString(NO_FILTERS)).toBe("");
    expect(pagePath(NO_FILTERS)).toBe("/transactions");
    expect(pagePath({ ...NO_FILTERS, view: "transfer", order: "oldest" })).toBe(
      "/transactions?view=transfer&order=oldest",
    );
    expect(isFiltered(NO_FILTERS)).toBe(false);
    expect(isFiltered({ ...NO_FILTERS, order: "oldest" })).toBe(false);
    expect(isFiltered({ ...NO_FILTERS, q: "x" })).toBe(true);
  });

  it("sends the API only the filters in use", () => {
    expect(apiQuery(NO_FILTERS)).toEqual({
      account_id: undefined,
      category_id: undefined,
      view: undefined,
      from: undefined,
      to: undefined,
      q: undefined,
      amount_min: undefined,
      amount_max: undefined,
      order: "newest",
      cursor: undefined,
      page_size: 50,
    });
    expect(
      apiQuery(
        {
          account: "a",
          category: "c",
          view: "uncategorised",
          from: "f",
          to: "t",
          q: "q",
          min: "1",
          max: "2",
          order: "largest",
        },
        "9",
      ),
    ).toEqual({
      account_id: "a",
      category_id: "c",
      view: "uncategorised",
      from: "f",
      to: "t",
      q: "q",
      amount_min: "1",
      amount_max: "2",
      order: "largest",
      cursor: "9",
      page_size: 50,
    });
  });

  it("explains a bad range or amount in plain words", () => {
    expect(filterProblem(NO_FILTERS)).toBeUndefined();
    expect(filterProblem({ ...NO_FILTERS, from: "2026-02-01", to: "2026-01-01" })?.field).toBe("to");
    expect(filterProblem({ ...NO_FILTERS, from: "2026-01-01" })).toBeUndefined();
    expect(filterProblem({ ...NO_FILTERS, min: "lots" })).toMatchObject({ field: "min" });
    expect(filterProblem({ ...NO_FILTERS, max: "-1" })).toMatchObject({ field: "max" });
    expect(filterProblem({ ...NO_FILTERS, min: "9", max: "1" })).toMatchObject({ field: "range" });
    expect(filterProblem({ ...NO_FILTERS, min: "1", max: "9" })).toBeUndefined();
    expect(filterProblem({ ...NO_FILTERS, min: "450.50" })).toBeUndefined();
  });
});
