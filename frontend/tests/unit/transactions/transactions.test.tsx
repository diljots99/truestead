import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const GET = vi.fn();
const push = vi.fn();
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { GET: (...a: unknown[]) => GET(...a) },
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

import { Transactions } from "@/components/transactions/Transactions";
import { NO_FILTERS } from "@/lib/transactions";

const money = (amount: string) => ({ amount, currency: "INR" });
const ACCOUNTS = [{ value: "a1", label: "Test Savings" }];
const CATEGORIES = [{ value: "c1", label: "Groceries" }];

function entry(id: string, over: Record<string, unknown> = {}) {
  return {
    id,
    state: "posted",
    kind: "expense",
    date: "2026-11-02",
    description: `Test ${id}`,
    lines: [
      {
        side: "D",
        account_label: "Household expenses",
        amount: money("450.00"),
        category: { name: "Groceries", tag_version: 1 },
      },
      { side: "C", account_label: "Test Savings", amount: money("450.00"), category: null },
    ],
    ...over,
  } as never;
}

function renderIt(over: Partial<React.ComponentProps<typeof Transactions>> = {}) {
  return render(
    <Transactions
      filters={NO_FILTERS}
      accounts={ACCOUNTS}
      categories={CATEGORIES}
      initial={[entry("e1")]}
      next={null}
      {...over}
    />,
  );
}

beforeEach(() => {
  GET.mockReset();
  push.mockReset();
});

describe("Transactions", () => {
  it("shows the row with account, category, amount and direction in words", () => {
    renderIt({
      initial: [
        entry("e1"),
        entry("e2", { state: "draft", date: undefined }),
        entry("e3", {
          kind: "income",
          lines: [
            { side: "D", account_label: "Test Savings", amount: money("500.00"), category: null },
            {
              side: "C",
              account_label: "Salary",
              amount: money("500.00"),
              category: { name: "Pay", tag_version: 1 },
            },
          ],
        }),
      ],
    });
    const table = screen.getByRole("table", { name: "Transactions across all accounts" });
    expect(within(table).getByRole("link", { name: "Test e1" })).toHaveAttribute("href", "/entries/e1");
    expect(within(table).getAllByText("Groceries")).toHaveLength(2);
    expect(within(table).getAllByText("Money out")).toHaveLength(2);
    expect(within(table).getByText("Money in")).toBeInTheDocument();
    expect(within(table).getByText("Draft")).toBeInTheDocument();
    expect(within(table).getAllByText(/450\.00/).length).toBeGreaterThan(0);
    expect(within(table).getByText("No date")).toBeInTheDocument();
    expect(screen.getByText("Showing 3 transactions.")).toBeInTheDocument();
  });

  it("links the views, with the current one marked, and to the category report", () => {
    renderIt({ filters: { ...NO_FILTERS, view: "categorised" } });
    expect(screen.getByRole("link", { name: "Categorised" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Categorised" })).toHaveAttribute(
      "href",
      "/transactions?view=categorised",
    );
    expect(screen.getByRole("link", { name: "Transfers" })).toHaveAttribute(
      "href",
      "/transactions?view=transfer",
    );
    expect(screen.getByRole("link", { name: "See totals by category" })).toHaveAttribute(
      "href",
      "/reports/categories",
    );
  });

  it("sorts through the address bar, by date and by amount", async () => {
    const user = userEvent.setup();
    renderIt();
    await user.click(screen.getByRole("button", { name: "Date" }));
    expect(push).toHaveBeenLastCalledWith("/transactions?order=oldest");
    await user.click(screen.getByRole("button", { name: "Amount" }));
    expect(push).toHaveBeenLastCalledWith("/transactions?order=smallest");
  });

  it("flips an oldest-first date sort back to newest, and shows a transfer without a sign", async () => {
    const user = userEvent.setup();
    renderIt({
      filters: { ...NO_FILTERS, order: "oldest" },
      initial: [
        entry("t1", {
          kind: "transfer",
          lines: [
            { side: "D", account_label: "Test Card", amount: money("100.00"), category: null },
            { side: "C", account_label: "Test Savings", amount: money("100.00"), category: null },
          ],
        }),
      ],
    });
    expect(screen.getAllByText("Transfer", { selector: "td" })).toHaveLength(2);
    await user.click(screen.getByRole("button", { name: "Date" }));
    expect(push).toHaveBeenLastCalledWith("/transactions");
  });

  it("types into the search box", async () => {
    const user = userEvent.setup();
    renderIt({ filters: { ...NO_FILTERS, q: "a" } });
    await user.type(screen.getByLabelText("Search descriptions"), "b");
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(push).toHaveBeenLastCalledWith("/transactions?q=ab");
  });

  it("shows the active sort and flips it", async () => {
    const user = userEvent.setup();
    renderIt({ filters: { ...NO_FILTERS, order: "smallest" } });
    expect(screen.getByRole("columnheader", { name: "Amount" })).toHaveAttribute("aria-sort", "ascending");
    await user.click(screen.getByRole("button", { name: "Amount" }));
    expect(push).toHaveBeenLastCalledWith("/transactions?order=largest");
  });

  it("opens the filters when some are set, hides them on request and applies them", async () => {
    const user = userEvent.setup();
    renderIt({ filters: { ...NO_FILTERS, q: "rent" } });
    expect(screen.getByRole("button", { name: "Hide filters" })).toHaveAttribute("aria-expanded", "true");
    await user.type(screen.getByLabelText("Lowest amount"), "10");
    await user.type(screen.getByLabelText("Highest amount"), "500");
    await user.click(screen.getByRole("combobox", { name: "Account" }));
    await user.click(screen.getByRole("option", { name: "Test Savings" }));
    await user.click(screen.getByRole("combobox", { name: "Category" }));
    await user.click(screen.getByRole("option", { name: "Groceries" }));
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(push).toHaveBeenLastCalledWith("/transactions?account=a1&category=c1&q=rent&min=10&max=500");
    await user.click(screen.getByRole("button", { name: "Hide filters" }));
    expect(screen.queryByRole("form", { name: "Filter transactions" })).toBeNull();
  });

  it("starts with the filters hidden when none are set, and clears them", async () => {
    const user = userEvent.setup();
    renderIt({ filters: { ...NO_FILTERS, view: "categorised", min: "5" } });
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(push).toHaveBeenLastCalledWith("/transactions?view=categorised");
    const { unmount } = renderIt();
    unmount();
    renderIt();
    expect(screen.getAllByRole("button", { name: "Show filters" }).length).toBeGreaterThan(0);
  });

  it("refuses a bad range or amount and sends nothing", async () => {
    const user = userEvent.setup();
    renderIt({ filters: { ...NO_FILTERS, q: "x" } });
    await user.type(screen.getByLabelText("Lowest amount"), "abc");
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(screen.getByText(/Write the lowest amount as a number/)).toBeInTheDocument();
    await user.clear(screen.getByLabelText("Lowest amount"));
    await user.type(screen.getByLabelText("Highest amount"), "x");
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(screen.getByText(/Write the highest amount as a number/)).toBeInTheDocument();
    await user.clear(screen.getByLabelText("Highest amount"));
    await user.type(screen.getByLabelText("Lowest amount"), "9");
    await user.type(screen.getByLabelText("Highest amount"), "1");
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(screen.getByText(/lowest amount is higher/)).toBeInTheDocument();
    await user.clear(screen.getByLabelText("Lowest amount"));
    await user.clear(screen.getByLabelText("Highest amount"));
    await user.type(screen.getByLabelText("From"), "2026-12-01");
    await user.type(screen.getByLabelText("To"), "2026-11-01");
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(screen.getByText(/start date is after the end date/)).toBeInTheDocument();
    expect(push).not.toHaveBeenCalled();
  });

  it("says so when nothing matches, or when nothing exists yet", async () => {
    const user = userEvent.setup();
    const { unmount } = renderIt({ initial: [] });
    expect(screen.getByText("No transactions yet")).toBeInTheDocument();
    unmount();
    renderIt({ initial: [], filters: { ...NO_FILTERS, q: "zzz" } });
    expect(screen.getByText("No transactions match")).toBeInTheDocument();
    await user.click(screen.getAllByRole("button", { name: "Clear filters" })[1]);
    expect(push).toHaveBeenLastCalledWith("/transactions");
  });

  it("loads more with the same filters, keeps the button on failure and stops at the end", async () => {
    const user = userEvent.setup();
    renderIt({ next: "50", filters: { ...NO_FILTERS, view: "uncategorised" } });
    GET.mockRejectedValueOnce(new Error("offline"));
    await user.click(screen.getByRole("button", { name: "Load more transactions" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("couldn't load more transactions");
    GET.mockResolvedValueOnce({ data: undefined });
    await user.click(screen.getByRole("button", { name: "Load more transactions" }));
    await waitFor(() => expect(GET).toHaveBeenCalledTimes(2));
    GET.mockResolvedValueOnce({ data: { results: [entry("e9")], next: null } });
    await user.click(screen.getByRole("button", { name: "Load more transactions" }));
    expect(await screen.findByRole("link", { name: "Test e9" })).toBeInTheDocument();
    expect(GET).toHaveBeenLastCalledWith("/entries", {
      params: { query: expect.objectContaining({ cursor: "50", view: "uncategorised" }) },
    });
    expect(screen.queryByRole("button", { name: "Load more transactions" })).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("copes with a page that has no results list", async () => {
    const user = userEvent.setup();
    renderIt({ next: "50" });
    GET.mockResolvedValueOnce({ data: {} });
    await user.click(screen.getByRole("button", { name: "Load more transactions" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Load more transactions" })).toBeNull());
  });

  it("says one transaction in the singular", () => {
    renderIt();
    expect(screen.getByText("Showing 1 transaction.")).toBeInTheDocument();
  });
});
