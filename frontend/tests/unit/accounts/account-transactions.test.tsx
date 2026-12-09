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

describe("toAccountRow", () => {
  it("shows money out as the credit side, with its category and a verified marker", () => {
    const row = toAccountRow(entry() as never, ME);
    expect(row).toMatchObject({
      id: "e1",
      date: "2026-11-30",
      category: "Groceries",
      marker: "Verified",
      debit: null,
    });
    expect(row.credit).toEqual({ amount: "450.00", currency: "INR" });
  });

  it("shows money in as the debit side and nets an entry that touches the account twice", () => {
    const row = toAccountRow(
      entry({
        lines: [
          { side: "D", account_id: ME, amount: money("1000.00") },
          { side: "C", account_id: ME, amount: money("250.50") },
          { side: "C", account_id: OTHER, amount: money("749.50") },
        ],
      }) as never,
      ME,
    );
    expect(row.debit).toEqual({ amount: "749.50", currency: "INR" });
    expect(row.credit).toBeNull();
  });

  it("shows neither side when the lines cancel out", () => {
    const row = toAccountRow(
      entry({
        lines: [
          { side: "D", account_id: ME, amount: money("5.00") },
          { side: "C", account_id: ME, amount: money("5.00") },
        ],
      }) as never,
      ME,
    );
    expect(row.debit).toBeNull();
    expect(row.credit).toBeNull();
  });

  it("calls several categories a split, a categoryless transfer a transfer, and anything else none", () => {
    const lines = (category: unknown, kind: string) =>
      entry({
        kind,
        lines: [
          { side: "D", account_id: OTHER, amount: money("1.00"), category },
          { side: "D", account_id: null, amount: money("1.00"), category: { name: "Fuel" } },
          { side: "C", account_id: ME, amount: money("2.00") },
        ],
      }) as never;
    expect(toAccountRow(lines({ name: "Groceries" }, "split"), ME).category).toBe("Split");
    expect(toAccountRow(lines({ name: "Fuel" }, "split"), ME).category).toBe("Fuel");
    const bare = entry({
      kind: "transfer",
      lines: [{ side: "C", account_id: ME, amount: money("2.00") }],
    }) as never;
    expect(toAccountRow(bare, ME).category).toBe("Transfer");
    expect(
      toAccountRow(entry({ lines: [{ side: "C", account_id: ME, amount: money("2.00") }] }) as never, ME)
        .category,
    ).toBeNull();
  });

  it("words the marker and survives a sparse entry", () => {
    expect(toAccountRow(entry({ state: "draft" }) as never, ME).marker).toBe("Draft");
    expect(toAccountRow(entry({ status: "Derived" }) as never, ME).marker).toBe("Not verified yet");
    const sparse = toAccountRow({ lines: [{ side: "C", account_id: ME }] } as never, ME);
    expect(sparse).toMatchObject({
      id: "",
      date: null,
      description: "No description",
      debit: null,
      credit: null,
    });
    expect(toAccountRow({} as never, ME).id).toBe("");
  });

  it("words the columns for cards and for other accounts", () => {
    expect(columnWords("owed")).toMatchObject({ debit: "Paid off", credit: "Spent", noun: "Money you owe" });
    expect(columnWords("owed_to_me").debit).toBe("Paid off");
    expect(columnWords("owned")).toMatchObject({ debit: "Money in", credit: "Money out" });
    expect(columnWords(null).noun).toBe("Your money");
  });
});

function page(rows: unknown[], next: string | null = null) {
  return { data: { results: rows, next } };
}

beforeEach(() => GET.mockReset());

describe("AccountTransactions", () => {
  it("lists the account's transactions with money in and out", async () => {
    GET.mockResolvedValue(
      page([
        entry(),
        entry({
          id: "e2",
          description: "Test salary",
          lines: [{ side: "D", account_id: ME, amount: money("90000.00") }],
        }),
      ]),
    );
    render(<AccountTransactions ledgerAccountId={ME} nature="owned" />);
    expect(screen.getByText("Loading Transactions, your money")).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Transactions, your money" });
    expect(within(table).getByRole("link", { name: "Test groceries" })).toHaveAttribute(
      "href",
      "/entries/e1",
    );
    expect(within(table).getByRole("columnheader", { name: "Money in" })).toBeInTheDocument();
    expect(within(table).getByRole("columnheader", { name: "Money out" })).toBeInTheDocument();
    expect(within(table).getAllByText(/450\.00/).length).toBeGreaterThan(0);
    expect(within(table).getAllByText("30 Nov 2026")[0]).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more transactions" })).toBeNull();
    expect(GET).toHaveBeenCalledWith("/entries", {
      params: {
        query: expect.objectContaining({ account_id: ME, order: "newest", page_size: 50, q: undefined }),
      },
    });
  });

  it("says what is owed in plain words for a card, and marks undated and uncategorised rows", async () => {
    GET.mockResolvedValue(
      page([entry({ date: undefined, lines: [{ side: "D", account_id: ME, amount: money("10.00") }] })]),
    );
    render(<AccountTransactions ledgerAccountId={ME} nature="owed" />);
    const table = await screen.findByRole("table", { name: "Transactions, money you owe" });
    expect(within(table).getByRole("columnheader", { name: "Paid off" })).toBeInTheDocument();
    expect(within(table).getByRole("columnheader", { name: "Spent" })).toBeInTheDocument();
    expect(within(table).getByText("No date")).toBeInTheDocument();
    expect(within(table).getByText("Uncategorised")).toBeInTheDocument();
  });

  it("treats a page with no results or cursor as empty", async () => {
    GET.mockResolvedValue({ data: {} });
    render(<AccountTransactions ledgerAccountId={ME} nature="owned" />);
    expect(await screen.findByText("Nothing recorded in this account yet")).toBeInTheDocument();
  });

  it("loads more, appending the next page", async () => {
    GET.mockResolvedValueOnce(page([entry()], "50")).mockResolvedValueOnce(
      page([entry({ id: "e2", description: "Test fuel" })]),
    );
    render(<AccountTransactions ledgerAccountId={ME} nature="owned" />);
    await userEvent.click(await screen.findByRole("button", { name: "Load more transactions" }));
    expect(await screen.findByRole("link", { name: "Test fuel" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Test groceries" })).toBeInTheDocument();
    expect(GET).toHaveBeenLastCalledWith("/entries", {
      params: { query: expect.objectContaining({ cursor: "50" }) },
    });
    expect(screen.queryByRole("button", { name: "Load more transactions" })).toBeNull();
  });

  it("keeps the rows and says so when loading more fails, then recovers", async () => {
    GET.mockResolvedValueOnce(page([entry()], "50"))
      .mockResolvedValueOnce({ data: undefined })
      .mockResolvedValueOnce(page([entry({ id: "e2", description: "Test fuel" })]));
    render(<AccountTransactions ledgerAccountId={ME} nature="owned" />);
    await userEvent.click(await screen.findByRole("button", { name: "Load more transactions" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("We couldn't load these transactions");
    expect(screen.getByRole("link", { name: "Test groceries" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Load more transactions" }));
    expect(await screen.findByRole("link", { name: "Test fuel" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows a plain error with a retry when the first page fails", async () => {
    GET.mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce(page([entry()]));
    render(<AccountTransactions ledgerAccountId={ME} nature="owned" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Check your connection");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("link", { name: "Test groceries" })).toBeInTheDocument();
  });

  it("filters by words and dates, trims the words, and clears them", async () => {
    GET.mockResolvedValue(page([entry()]));
    render(<AccountTransactions ledgerAccountId={ME} nature="owned" />);
    await screen.findByRole("table");
    expect(screen.queryByRole("button", { name: "Clear filters" })).toBeNull();
    await userEvent.type(screen.getByLabelText("Search descriptions"), "  rent ");
    await userEvent.type(screen.getByLabelText("From"), "2026-01-01");
    await userEvent.type(screen.getByLabelText("To"), "2026-03-31");
    GET.mockResolvedValue(page([]));
    await userEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(await screen.findByText("No transactions match")).toBeInTheDocument();
    expect(GET).toHaveBeenLastCalledWith("/entries", {
      params: { query: expect.objectContaining({ q: "rent", from: "2026-01-01", to: "2026-03-31" }) },
    });
    GET.mockResolvedValue(page([entry()]));
    await userEvent.click(screen.getAllByRole("button", { name: "Clear filters" })[0]);
    expect(await screen.findByRole("link", { name: "Test groceries" })).toBeInTheDocument();
    expect(screen.getByLabelText("Search descriptions")).toHaveValue("");
  });

  it("clears from the empty state's own button", async () => {
    GET.mockResolvedValue(page([]));
    render(<AccountTransactions ledgerAccountId={ME} nature="owned" />);
    await screen.findByText("Nothing recorded in this account yet");
    await userEvent.type(screen.getByLabelText("Search descriptions"), "zzz");
    await userEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    await screen.findByText("No transactions match");
    const buttons = screen.getAllByRole("button", { name: "Clear filters" });
    await userEvent.click(buttons[buttons.length - 1]);
    expect(await screen.findByText("Nothing recorded in this account yet")).toBeInTheDocument();
  });

  it("refuses a date range that runs backwards, in plain words, without asking the server", async () => {
    GET.mockResolvedValue(page([entry()]));
    render(<AccountTransactions ledgerAccountId={ME} nature="owned" />);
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

  it("sorts by date, oldest first and back", async () => {
    GET.mockResolvedValue(page([entry()]));
    render(<AccountTransactions ledgerAccountId={ME} nature="owned" />);
    await screen.findByRole("table");
    expect(screen.getByRole("columnheader", { name: /Date/ })).toHaveAttribute("aria-sort", "descending");
    await userEvent.click(screen.getByRole("button", { name: /Date/ }));
    await waitFor(() =>
      expect(GET).toHaveBeenLastCalledWith("/entries", {
        params: { query: expect.objectContaining({ order: "oldest" }) },
      }),
    );
    await screen.findByRole("table");
    expect(screen.getByRole("columnheader", { name: /Date/ })).toHaveAttribute("aria-sort", "ascending");
    await userEvent.click(screen.getByRole("button", { name: /Date/ }));
    await waitFor(() =>
      expect(GET).toHaveBeenLastCalledWith("/entries", {
        params: { query: expect.objectContaining({ order: "newest" }) },
      }),
    );
  });

  it("ignores a page that arrives after the table was left", async () => {
    let resolve!: (v: unknown) => void;
    GET.mockReturnValueOnce(new Promise((r) => (resolve = r)));
    const view = render(<AccountTransactions ledgerAccountId={ME} nature="owned" />);
    view.unmount();
    await act(async () => resolve(page([entry()])));
    GET.mockRejectedValueOnce(new Error("late"));
    const again = render(<AccountTransactions ledgerAccountId={ME} nature="owned" />);
    again.unmount();
    await act(async () => undefined);
  });
});
