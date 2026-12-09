import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const GET = vi.fn();
const push = vi.fn();
const download = vi.fn();
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { GET: (...a: unknown[]) => GET(...a) },
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/lib/generalLedger", async (original) => ({
  ...(await original<typeof import("@/lib/generalLedger")>()),
  downloadCsv: (...a: unknown[]) => download(...a),
}));

import { GeneralLedger } from "@/components/ledger/GeneralLedger";
import type { GeneralLedgerPage } from "@/lib/generalLedger";

const money = (amount: string) => ({ amount, currency: "INR" });
const FILTERS = { account: "", from: "2026-11-01", to: "2026-11-30", q: "" };
const ACCOUNTS = [
  { value: "acc-1", label: "Test Savings" },
  { value: "acc-2", label: "Test Card" },
];

function line(over: Record<string, unknown> = {}) {
  return {
    entry_id: "11111111-aaaa",
    line_no: 1,
    date: "2026-11-02",
    account_name: "Test Savings",
    description: "Test salary",
    debit: money("500.00"),
    credit: null,
    balance: null,
    kind: "income",
    against: ["Test income"],
    ...over,
  };
}

function page(over: Partial<GeneralLedgerPage> = {}): GeneralLedgerPage {
  return {
    account: null,
    opening_balance: null,
    closing_balance: null,
    totals: [{ currency: "INR", debit: "500.00", credit: "500.00" }],
    next: null,
    results: [
      line(),
      line({ line_no: 2, account_name: "Test income", debit: null, credit: money("500.00") }),
    ],
    ...over,
  } as GeneralLedgerPage;
}

function renderLedger(initial: GeneralLedgerPage, filters = FILTERS) {
  return render(<GeneralLedger filters={filters} accounts={ACCOUNTS} initial={initial} />);
}

beforeEach(() => {
  GET.mockReset();
  push.mockReset();
  download.mockReset();
});

describe("GeneralLedger", () => {
  it("shows each line with its other side, a numbered row and the range totals", () => {
    renderLedger(page());
    const table = screen.getByRole("table", { name: "General ledger" });
    expect(within(table).getAllByRole("row")).toHaveLength(4); // header, two lines, totals
    expect(within(table).getAllByText("Test salary")).toHaveLength(2);
    expect(within(table).getAllByText("Test income", { selector: "td" })).toHaveLength(3);
    expect(within(table).getAllByRole("link", { name: /11111111, Test salary/ })[0]).toHaveAttribute(
      "href",
      "/entries/11111111-aaaa",
    );
    expect(within(table).getByText("Totals for the whole range (INR)")).toBeInTheDocument();
    expect(within(table).queryByRole("columnheader", { name: "Balance" })).toBeNull();
    expect(within(table).getAllByText("2 Nov 2026")).toHaveLength(2);
    expect(screen.getByText(/Showing 2 lines\./)).toBeInTheDocument();
  });

  it("with one account shows the opening row, the running balance and a closing balance", () => {
    renderLedger(
      page({
        account: { id: "acc-1", name: "Test Savings", type: "asset", currency: "INR" },
        opening_balance: { ...money("100.00"), nature: "owned" },
        closing_balance: { ...money("600.00"), nature: "owned" },
        results: [line({ balance: { ...money("600.00"), nature: "owned" } })] as never,
      }),
    );
    const table = screen.getByRole("table");
    expect(within(table).getByText("Opening")).toBeInTheDocument();
    expect(within(table).getByRole("columnheader", { name: "Balance" })).toBeInTheDocument();
    expect(within(table).getByText("Closing balance")).toBeInTheDocument();
    expect(screen.getByText(/Showing 1 line\./)).toBeInTheDocument();
  });

  it("says what is owed in words for a card", () => {
    renderLedger(
      page({
        account: { id: "acc-2", name: "Test Card", type: "liability", currency: "INR" },
        opening_balance: { ...money("0.00"), nature: "owned" },
        closing_balance: { ...money("200.00"), nature: "owed" },
        totals: [{ currency: "INR", debit: "0.00", credit: "200.00" }],
        results: [
          line({ balance: { ...money("200.00"), nature: "owed" }, debit: null, credit: money("200.00") }),
        ] as never,
      }),
    );
    expect(screen.getByText(/money you owe, so the balance shows what is owed/)).toBeInTheDocument();
    expect(screen.getAllByText("owed")).toHaveLength(2); // the line and the closing balance
  });

  it("explains why the balance is hidden while searching one account", () => {
    renderLedger(
      page({
        account: { id: "acc-1", name: "Test Savings", type: "asset", currency: "INR" },
        opening_balance: money("0.00") as never,
      }),
      { ...FILTERS, account: "acc-1", q: "salary" },
    );
    expect(screen.getByText(/balance column is hidden while you search/)).toBeInTheDocument();
  });

  it("copes with a missing opening balance row label and an account-less opening", () => {
    renderLedger(
      page({
        opening_balance: money("0.00") as never,
        results: [
          line({ date: undefined, description: "", against: undefined, credit: money("1.00") }),
        ] as never,
      }),
    );
    expect(screen.getByText("No date")).toBeInTheDocument();
  });

  it("shows an empty state, with a different message when filters narrowed it", async () => {
    const user = userEvent.setup();
    const { unmount } = renderLedger(page({ results: [], totals: [] }));
    expect(screen.getByText("No entries in this range")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Download CSV/ })).toBeDisabled();
    const [bar, empty] = screen.getAllByRole("button", { name: "Show everything" });
    await user.click(empty);
    await user.click(bar);
    expect(push).toHaveBeenCalledTimes(2);
    expect(push).toHaveBeenCalledWith("/general-ledger?from=&to=");
    unmount();
    renderLedger(page({ results: [], totals: [] }), { ...FILTERS, q: "zzz" });
    expect(screen.getByText("No lines match")).toBeInTheDocument();
  });

  it("applies filters through the address bar and refuses a backwards range", async () => {
    const user = userEvent.setup();
    renderLedger(page());
    await user.clear(screen.getByLabelText("To"));
    await user.type(screen.getByLabelText("To"), "2026-10-01");
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(screen.getByText(/start date is after the end date/)).toBeInTheDocument();
    expect(push).not.toHaveBeenCalled();

    await user.clear(screen.getByLabelText("To"));
    await user.type(screen.getByLabelText("To"), "2026-12-01");
    await user.type(screen.getByLabelText("Entry text or number"), " salary ");
    await user.click(screen.getByRole("combobox", { name: "Account" }));
    await user.click(screen.getByRole("option", { name: "Test Card" }));
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(push).toHaveBeenCalledWith("/general-ledger?account=acc-2&from=2026-11-01&to=2026-12-01&q=salary");
  });

  it("hides and shows the filter bar", async () => {
    const user = userEvent.setup();
    renderLedger(page());
    const toggle = screen.getByRole("button", { name: "Hide filters" });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    await user.click(toggle);
    expect(screen.queryByRole("form", { name: "Filter the general ledger" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Show filters" }));
    expect(screen.getByRole("form", { name: "Filter the general ledger" })).toBeInTheDocument();
  });

  it("loads more lines, numbering on from the last one, and keeps going on failure", async () => {
    const user = userEvent.setup();
    renderLedger(page({ next: "cursor-1" }));
    GET.mockRejectedValueOnce(new Error("offline"));
    await user.click(screen.getByRole("button", { name: "Load more lines" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("couldn't load more lines");

    GET.mockResolvedValueOnce({ data: undefined });
    await user.click(screen.getByRole("button", { name: "Load more lines" }));
    await waitFor(() => expect(GET).toHaveBeenCalledTimes(2));
    expect(await screen.findByRole("alert")).toBeInTheDocument();

    GET.mockResolvedValueOnce({
      data: { next: null, results: [line({ entry_id: "22222222-bbbb", description: "Test rent" })] },
    });
    await user.click(screen.getByRole("button", { name: "Load more lines" }));
    expect(await screen.findByText("Test rent")).toBeInTheDocument();
    expect(GET).toHaveBeenLastCalledWith("/general-ledger", {
      params: { query: expect.objectContaining({ cursor: "cursor-1", page_size: 100 }) },
    });
    expect(screen.queryByRole("button", { name: "Load more lines" })).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    GET.mockResolvedValueOnce({ data: { results: undefined } });
  });

  it("tolerates a page with no results list when more is loaded", async () => {
    const user = userEvent.setup();
    renderLedger(page({ next: "c" }));
    GET.mockResolvedValueOnce({ data: {} });
    await user.click(screen.getByRole("button", { name: "Load more lines" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Load more lines" })).toBeNull());
  });

  it("handles sparse pages: no results list, a line without a balance, two currencies", () => {
    const { unmount } = renderLedger({ totals: [{ currency: "INR" }], next: null } as never);
    expect(screen.getByText("No entries in this range")).toBeInTheDocument();
    unmount();
    renderLedger(
      page({
        account: { id: "acc-1", name: "Test Savings", type: "asset", currency: "INR" },
        opening_balance: { ...money("0.00"), nature: "owned" },
        closing_balance: { ...money("5.00"), nature: "owned" },
        totals: [
          { currency: "INR", debit: "5.00", credit: "0.00" },
          { currency: "USD", debit: "1.00", credit: "0.00" },
        ],
        results: [
          line({ balance: { ...money("5.00"), nature: "owned" } }),
          line({ line_no: 2, balance: null }),
        ] as never,
      }),
    );
    expect(screen.getAllByText("Closing balance")).toHaveLength(1);
    expect(screen.getByText("Totals for the whole range (USD)")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("From"), { target: { value: "2026-10-01" } });
  });

  it("downloads the lines shown as CSV", async () => {
    const user = userEvent.setup();
    renderLedger(page());
    await user.click(screen.getByRole("button", { name: /Download CSV/ }));
    expect(download).toHaveBeenCalledWith(
      "general-ledger-2026-11-01-to-2026-11-30.csv",
      expect.stringContaining("Test salary"),
    );
  });
});
