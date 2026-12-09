import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const GET = vi.fn();
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { GET: (...a: unknown[]) => GET(...a) },
}));

import { AccountTransactions } from "@/components/accounts/AccountTransactions";
import { columnWords, toAccountRow } from "@/lib/accountTransactions";

const ME = "ledger-me";
const OTHER = "ledger-other";
const money = (amount: string) => ({ amount, currency: "INR" });

function entry(over: Record<string, unknown> = {}) {
  return {
    id: "e1",
    state: "posted",
    kind: "expense",
    date: "2026-11-30",
    description: "Test groceries",
    status: "Verified",
    lines: [
      { side: "D", account_id: OTHER, amount: money("450.00"), category: { name: "Groceries" } },
      { side: "C", account_id: ME, amount: money("450.00") },
    ],
    ...over,
  };
}

function item(over: Record<string, unknown> = {}, entryOver: Record<string, unknown> = {}) {
  return {
    line_id: "l1",
    side: "C",
    amount: money("450.00"),
    balance_after: money("49550"),
    entry: entry(entryOver),
    ...over,
  };
}

describe("toAccountRow", () => {
  it("shows money out as the credit side with its category, marker and balance after", () => {
    const row = toAccountRow(item() as never, ME);
    expect(row).toMatchObject({
      key: "l1",
      entryId: "e1",
      date: "2026-11-30",
      category: "Groceries",
      marker: "Verified",
      debit: null,
    });
    expect(row.credit).toEqual({ amount: "450.00", currency: "INR" });
    expect(row.balance).toEqual({ amount: "49550.00", currency: "INR" });
  });

  it("shows money in as the debit side, and no balance while it is not known", () => {
    const row = toAccountRow(item({ side: "D", balance_after: null }) as never, ME);
    expect(row.debit).toEqual({ amount: "450.00", currency: "INR" });
    expect(row.credit).toBeNull();
    expect(row.balance).toBeNull();
  });

  it("calls several categories a split, a categoryless transfer a transfer, and anything else none", () => {
    const lines = (category: unknown, kind: string) =>
      item(
        {},
        {
          kind,
          lines: [
            { side: "D", account_id: OTHER, amount: money("1.00"), category },
            { side: "D", account_id: null, amount: money("1.00"), category: { name: "Fuel" } },
            { side: "C", account_id: ME, amount: money("2.00") },
          ],
        },
      ) as never;
    expect(toAccountRow(lines({ name: "Groceries" }, "split"), ME).category).toBe("Split");
    expect(toAccountRow(lines({ name: "Fuel" }, "split"), ME).category).toBe("Fuel");
    const bare = item({}, { kind: "transfer", lines: [{ side: "C", account_id: ME }] }) as never;
    expect(toAccountRow(bare, ME).category).toBe("Transfer");
    expect(
      toAccountRow(item({}, { lines: [{ side: "C", account_id: ME }] }) as never, ME).category,
    ).toBeNull();
  });

  it("words the marker and survives a sparse item", () => {
    expect(toAccountRow(item({}, { status: "Derived" }) as never, ME).marker).toBe("Not verified yet");
    const sparse = toAccountRow({ amount: {} } as never, ME);
    expect(sparse).toMatchObject({
      key: "",
      entryId: "",
      date: null,
      description: "No description",
      debit: null,
      credit: null,
      balance: null,
    });
    expect(sparse.category).toBeNull();
    const noAmount = toAccountRow(
      { side: "D", amount: { amount: undefined, currency: undefined } } as never,
      ME,
    );
    expect(noAmount.debit).toEqual({ amount: "0.00", currency: "INR" });
    expect(toAccountRow({ entry: { lines: undefined, kind: "transfer" } } as never, ME).category).toBe(
      "Transfer",
    );
  });

  it("words the columns for what you owe and for what you have", () => {
    expect(columnWords(true)).toMatchObject({
      debit: "Paid off",
      balance: "Owed after",
      noun: "Money you owe",
    });
    expect(columnWords(false)).toMatchObject({
      debit: "Money in",
      credit: "Money out",
      balance: "Balance after",
    });
  });
});

function page(rows: unknown[], next: string | null = null) {
  return { data: { results: rows, next } };
}
const view = (owing = false) => <AccountTransactions accountId="acct" ledgerAccountId={ME} owing={owing} />;

beforeEach(() => GET.mockReset());

describe("AccountTransactions", () => {
  it("lists the account's lines with money in, out and the balance after each", async () => {
    GET.mockResolvedValue(
      page([
        item(),
        item(
          { line_id: "l2", side: "D", amount: money("90000.00"), balance_after: money("90000.00") },
          { id: "e2", description: "Test salary" },
        ),
      ]),
    );
    render(view());
    expect(screen.getByText("Loading Transactions, your money")).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Transactions, your money" });
    expect(within(table).getByRole("link", { name: "Test groceries" })).toHaveAttribute(
      "href",
      "/entries/e1",
    );
    for (const name of ["Money in", "Money out", "Balance after"]) {
      expect(within(table).getByRole("columnheader", { name })).toBeInTheDocument();
    }
    expect(within(table).getAllByText(/49,550\.00/).length).toBeGreaterThan(0);
    expect(within(table).getAllByText("30 Nov 2026")[0]).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more transactions" })).toBeNull();
    expect(GET).toHaveBeenCalledWith("/financial-accounts/{accountId}/transactions", {
      params: {
        path: { accountId: "acct" },
        query: expect.objectContaining({ order: "newest", page_size: 50, q: undefined }),
      },
    });
  });

  it("says what is owed in plain words, shows Unknown balances, and marks undated and uncategorised rows", async () => {
    GET.mockResolvedValue(
      page([
        item({ side: "D", balance_after: null }, { date: undefined, lines: [{ side: "D", account_id: ME }] }),
      ]),
    );
    render(view(true));
    const table = await screen.findByRole("table", { name: "Transactions, money you owe" });
    for (const name of ["Paid off", "Added to what you owe", "Owed after"]) {
      expect(within(table).getByRole("columnheader", { name })).toBeInTheDocument();
    }
    expect(within(table).getByText("No date")).toBeInTheDocument();
    expect(within(table).getByText("Uncategorised")).toBeInTheDocument();
    expect(within(table).getByText("Unknown")).toBeInTheDocument();
    expect(within(table).getByText(/opening balance not set/)).toBeInTheDocument();
  });

  it("treats a page with no results or cursor as empty", async () => {
    GET.mockResolvedValue({ data: {} });
    render(view());
    expect(await screen.findByText("Nothing recorded in this account yet")).toBeInTheDocument();
  });

  it("loads more, appending the next page", async () => {
    GET.mockResolvedValueOnce(page([item()], "50")).mockResolvedValueOnce(
      page([item({ line_id: "l2" }, { id: "e2", description: "Test fuel" })]),
    );
    render(view());
    await userEvent.click(await screen.findByRole("button", { name: "Load more transactions" }));
    expect(await screen.findByRole("link", { name: "Test fuel" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Test groceries" })).toBeInTheDocument();
    expect(GET).toHaveBeenLastCalledWith("/financial-accounts/{accountId}/transactions", {
      params: { path: { accountId: "acct" }, query: expect.objectContaining({ cursor: "50" }) },
    });
    expect(screen.queryByRole("button", { name: "Load more transactions" })).toBeNull();
  });

  it("keeps the rows and says so when loading more fails, then recovers", async () => {
    GET.mockResolvedValueOnce(page([item()], "50"))
      .mockResolvedValueOnce({ data: undefined })
      .mockResolvedValueOnce(page([item({ line_id: "l2" }, { id: "e2", description: "Test fuel" })]));
    render(view());
    await userEvent.click(await screen.findByRole("button", { name: "Load more transactions" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("We couldn't load these transactions");
    expect(screen.getByRole("link", { name: "Test groceries" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Load more transactions" }));
    expect(await screen.findByRole("link", { name: "Test fuel" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows a plain error with a retry when the first page fails", async () => {
    GET.mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce(page([item()]));
    render(view());
    expect(await screen.findByRole("alert")).toHaveTextContent("Check your connection");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("link", { name: "Test groceries" })).toBeInTheDocument();
  });

  it("filters by words and dates, trims the words, and clears them", async () => {
    GET.mockResolvedValue(page([item()]));
    render(view());
    await screen.findByRole("table");
    expect(screen.queryByRole("button", { name: "Clear filters" })).toBeNull();
    await userEvent.type(screen.getByLabelText("Search descriptions"), "  rent ");
    await userEvent.type(screen.getByLabelText("From"), "2026-01-01");
    await userEvent.type(screen.getByLabelText("To"), "2026-03-31");
    GET.mockResolvedValue(page([]));
    await userEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(await screen.findByText("No transactions match")).toBeInTheDocument();
    expect(GET).toHaveBeenLastCalledWith("/financial-accounts/{accountId}/transactions", {
      params: {
        path: { accountId: "acct" },
        query: expect.objectContaining({ q: "rent", from: "2026-01-01", to: "2026-03-31" }),
      },
    });
    GET.mockResolvedValue(page([item()]));
    await userEvent.click(screen.getAllByRole("button", { name: "Clear filters" })[0]);
    expect(await screen.findByRole("link", { name: "Test groceries" })).toBeInTheDocument();
    expect(screen.getByLabelText("Search descriptions")).toHaveValue("");
  });

  it("clears from the empty state's own button", async () => {
    GET.mockResolvedValue(page([]));
    render(view());
    await screen.findByText("Nothing recorded in this account yet");
    await userEvent.type(screen.getByLabelText("Search descriptions"), "zzz");
    await userEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    await screen.findByText("No transactions match");
    const buttons = screen.getAllByRole("button", { name: "Clear filters" });
    await userEvent.click(buttons[buttons.length - 1]);
    expect(await screen.findByText("Nothing recorded in this account yet")).toBeInTheDocument();
  });

  it("refuses a date range that runs backwards, in plain words, without asking the server", async () => {
    GET.mockResolvedValue(page([item()]));
    render(view());
    await screen.findByRole("table");
    GET.mockClear();
    await userEvent.type(screen.getByLabelText("From"), "2026-05-01");
    await userEvent.type(screen.getByLabelText("To"), "2026-04-01");
    await userEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(screen.getByText(/The start date is after the end date/)).toBeInTheDocument();
    expect(GET).not.toHaveBeenCalled();
    await userEvent.clear(screen.getByLabelText("To"));
    await userEvent.type(screen.getByLabelText("To"), "2026-06-01");
    await userEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    await waitFor(() => expect(screen.queryByText(/The start date is after/)).toBeNull());
  });

  it("sorts by date, oldest first and back, keeping the balance the server worked out", async () => {
    GET.mockResolvedValue(page([item()]));
    render(view());
    await screen.findByRole("table");
    expect(screen.getByRole("columnheader", { name: /Date/ })).toHaveAttribute("aria-sort", "descending");
    await userEvent.click(screen.getByRole("button", { name: /Date/ }));
    await waitFor(() =>
      expect(GET).toHaveBeenLastCalledWith("/financial-accounts/{accountId}/transactions", {
        params: { path: { accountId: "acct" }, query: expect.objectContaining({ order: "oldest" }) },
      }),
    );
    await screen.findByRole("table");
    expect(screen.getByRole("columnheader", { name: /Date/ })).toHaveAttribute("aria-sort", "ascending");
    await userEvent.click(screen.getByRole("button", { name: /Date/ }));
    await waitFor(() =>
      expect(GET).toHaveBeenLastCalledWith("/financial-accounts/{accountId}/transactions", {
        params: { path: { accountId: "acct" }, query: expect.objectContaining({ order: "newest" }) },
      }),
    );
  });

  it("ignores a page that arrives after the table was left", async () => {
    let resolve!: (v: unknown) => void;
    GET.mockReturnValueOnce(new Promise((r) => (resolve = r)));
    const first = render(view());
    first.unmount();
    await act(async () => resolve(page([item()])));
    GET.mockRejectedValueOnce(new Error("late"));
    const again = render(view());
    again.unmount();
    await act(async () => undefined);
  });
});
