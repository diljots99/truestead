import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

import { CashLegList } from "@/components/investments/CashLegList";
import { CorporateActionForm } from "@/components/investments/CorporateActionForm";
import { DiscrepancyList } from "@/components/investments/DiscrepancyList";
import { HoldingForm } from "@/components/investments/HoldingForm";
import { MetalItemForm } from "@/components/investments/MetalItemForm";
import { UnmatchButton } from "@/components/investments/ResolveButtons";
import { TargetEditor } from "@/components/investments/TargetEditor";
import { TransactionForm } from "@/components/investments/TransactionForm";
import { searchInstruments, sendInvestments } from "@/lib/investmentsClient";

const fetchMock = vi.fn();
const ok = (data: unknown = {}) => ({ ok: true, json: async () => data });
const bad = (detail: string) => ({ ok: false, json: async () => ({ detail }) });
const sent = (n = 0) => {
  const [url, init] = fetchMock.mock.calls[n];
  return { url: url as string, init, body: JSON.parse(init.body as string) };
};

beforeEach(() => {
  fetchMock.mockReset();
  refresh.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const people = [{ id: "p1", display_name: "Owner" }];

describe("sendInvestments and searchInstruments", () => {
  it("sends JSON with CSRF and a retry key, and reports problems in words", async () => {
    fetchMock.mockResolvedValueOnce(ok({ id: "x" }));
    expect(await sendInvestments("POST", "/holdings", { a: 1 }, "key-1")).toEqual({
      ok: true,
      data: { id: "x" },
    });
    expect(sent().init.headers["Idempotency-Key"]).toBe("key-1");
    fetchMock.mockResolvedValueOnce(bad("Nope."));
    expect(await sendInvestments("PUT", "/x", {})).toEqual({ ok: false, problem: "Nope." });
    fetchMock.mockRejectedValueOnce(new Error("down"));
    expect((await sendInvestments("POST", "/x", {})).problem).toMatch(/connection dropped/);
    fetchMock.mockResolvedValueOnce({ ok: false, json: async () => Promise.reject(new Error("x")) });
    expect((await sendInvestments("POST", "/x", {})).problem).toMatch(/wasn't saved/);
  });

  it("searches and falls back to nothing", async () => {
    fetchMock.mockResolvedValueOnce(ok({ results: [{ id: "i", name: "N" }] }));
    expect(await searchInstruments("a b")).toHaveLength(1);
    expect(fetchMock.mock.calls[0][0]).toContain("q=a%20b");
    fetchMock.mockResolvedValueOnce(bad("x"));
    expect(await searchInstruments("zz")).toEqual([]);
    fetchMock.mockRejectedValueOnce(new Error("down"));
    expect(await searchInstruments("zz")).toEqual([]);
  });
});

describe("TransactionForm", () => {
  it("needs a date and readable amounts", async () => {
    const user = userEvent.setup();
    render(<TransactionForm holdingId="h1" />);
    await user.click(screen.getByRole("button", { name: "Save the transaction" }));
    expect(await screen.findByText("Enter the date of the transaction.")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Date"), "2026-11-01");
    await user.type(screen.getByLabelText("Price per unit (₹)"), "abc");
    await user.click(screen.getByRole("button", { name: "Save the transaction" }));
    expect(await screen.findByText("Enter amounts like 1250.50.")).toBeInTheDocument();
    await user.clear(screen.getByLabelText("Price per unit (₹)"));
    await user.type(screen.getByLabelText("Amount (₹), when there are no units"), "zz");
    await user.click(screen.getByRole("button", { name: "Save the transaction" }));
    expect(await screen.findByText("Enter amounts like 1250.50.")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("sends exact amounts and refreshes", async () => {
    fetchMock.mockResolvedValue(ok());
    const user = userEvent.setup();
    render(<TransactionForm holdingId="h1" />);
    await user.type(screen.getByLabelText("Date"), "2026-11-01");
    await user.type(screen.getByLabelText("Units"), "10");
    await user.type(screen.getByLabelText("Price per unit (₹)"), "1,250.5");
    await user.type(screen.getByLabelText("Amount (₹), when there are no units"), "500");
    await user.click(screen.getByRole("button", { name: "Save the transaction" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(sent().url).toBe("/api/v1/investments/transactions");
    expect(sent().body).toMatchObject({
      holding_id: "h1",
      type: "purchase",
      quantity: "10",
      price: "1250.50",
      gross_amount: "500.00",
    });
  });

  it("shows what went wrong", async () => {
    fetchMock.mockResolvedValue(bad("You hold fewer units."));
    const user = userEvent.setup();
    render(<TransactionForm holdingId="h1" />);
    await user.type(screen.getByLabelText("Date"), "2026-11-01");
    await user.click(screen.getByRole("button", { name: "Save the transaction" }));
    expect(await screen.findByText("You hold fewer units.")).toBeInTheDocument();
    expect(refresh).not.toHaveBeenCalled();
  });
});

describe("CorporateActionForm", () => {
  it("needs a date and whole-number ratio", async () => {
    const user = userEvent.setup();
    render(<CorporateActionForm instrumentId="i1" />);
    await user.click(screen.getByRole("button", { name: "Save the action" }));
    expect(await screen.findByText(/Enter the date and a ratio/)).toBeInTheDocument();
  });

  it("sends the ratio", async () => {
    fetchMock.mockResolvedValue(ok());
    const user = userEvent.setup();
    render(<CorporateActionForm instrumentId="i1" />);
    await user.type(screen.getByLabelText("Effective date"), "2026-03-01");
    await user.type(screen.getByLabelText("New units"), "2");
    await user.type(screen.getByLabelText("For every held"), "1");
    await user.type(screen.getByLabelText(/Rights price/), "90");
    await user.click(screen.getByRole("button", { name: "Save the action" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(sent().body.rights_price).toBe("90");
    expect(sent().body).toMatchObject({ instrument_id: "i1", kind: "split", ratio_num: 2, ratio_den: 1 });
  });
});

describe("TargetEditor", () => {
  it("says whether the targets add up", async () => {
    const user = userEvent.setup();
    render(<TargetEditor today="2026-11-28" current={{ equity: "60" }} />);
    expect(screen.getByText(/adds up to 60%/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save your target" }));
    expect(await screen.findByText(/must add up to 100%/)).toBeInTheDocument();
    await user.clear(screen.getByLabelText("Debt (%)"));
    await user.type(screen.getByLabelText("Debt (%)"), "x");
    await user.click(screen.getByRole("button", { name: "Save your target" }));
    expect(await screen.findByText(/like 60 or 12.5/)).toBeInTheDocument();
  });

  it("saves a target that adds up", async () => {
    fetchMock.mockResolvedValue(ok());
    const user = userEvent.setup();
    render(<TargetEditor today="2026-11-28" current={{ equity: "60", debt: "40" }} />);
    expect(screen.getByText(/adds up to 100%/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save your target" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(sent().init.method).toBe("PUT");
    expect(sent().body).toEqual({
      effective_from: "2026-11-28",
      parts: { equity: "60", debt: "40" },
    });
  });
});

describe("HoldingForm", () => {
  it("asks for the basics, an instrument for a listed kind, and shares that add up", async () => {
    const user = userEvent.setup();
    render(<HoldingForm people={people} ownerPersonId="p1" today="2026-11-28" />);
    await user.click(screen.getByRole("button", { name: "Save the holding" }));
    expect(await screen.findByText(/Give the holding a name/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Name"), "My fund");
    await user.type(screen.getByLabelText("Held since"), "2026-01-01");
    await user.click(screen.getByRole("button", { name: "Save the holding" }));
    expect(await screen.findByText(/Search for the fund/)).toBeInTheDocument();
  });

  it("picks an instrument from a search and saves with its identifier", async () => {
    fetchMock.mockResolvedValueOnce(
      ok({ results: [{ id: "i1", name: "Sample Fund", identifier: "123456" }] }),
    );
    fetchMock.mockResolvedValueOnce(ok());
    const user = userEvent.setup();
    render(<HoldingForm people={people} ownerPersonId="p1" today="2026-11-28" />);
    await user.type(screen.getByLabelText("Name"), "My fund");
    await user.type(screen.getByLabelText("Held since"), "2026-01-01");
    await user.type(screen.getByLabelText("Search the fund, stock or scheme"), "Sample");
    await user.click(screen.getByRole("button", { name: "Search" }));
    await user.click(await screen.findByRole("button", { name: /Sample Fund \(123456\)/ }));
    expect(screen.getByText("Chosen: Sample Fund")).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Folio, demat or account number/), "12345678/90");
    await user.click(screen.getByRole("button", { name: "Save the holding" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(sent(1).body).toMatchObject({
      kind: "mutual_fund",
      instrument_id: "i1",
      identifier: "12345678/90",
      identifier_kind: "folio",
      shares: [{ person_id: "p1", legal_pct: "100" }],
    });
  });

  it("describes a manual kind by name instead, and PPF needs no custom kind", async () => {
    fetchMock.mockResolvedValue(ok());
    const user = userEvent.setup();
    render(<HoldingForm people={people} ownerPersonId="p1" today="2026-11-28" />);
    await user.selectOptions(screen.getByLabelText("Kind"), "unlisted_share");
    expect(screen.queryByLabelText("Search the fund, stock or scheme")).toBeNull();
    await user.type(screen.getByLabelText("Name"), "Friend's company");
    await user.type(screen.getByLabelText("Held since"), "2026-01-01");
    await user.click(screen.getByRole("button", { name: "Save the holding" }));
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
    expect(sent().body).toMatchObject({ kind: "unlisted_share", custom_kind: "unlisted_share" });
    await user.selectOptions(screen.getByLabelText("Kind"), "ppf");
    await user.click(screen.getByRole("button", { name: "Save the holding" }));
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(2));
    expect(sent(1).body.custom_kind).toBeUndefined();
  });

  it("refuses shares that do not add up", async () => {
    const user = userEvent.setup();
    render(<HoldingForm people={people} ownerPersonId="" today="2026-11-28" />);
    await user.selectOptions(screen.getByLabelText("Kind"), "other_manual");
    await user.type(screen.getByLabelText("Name"), "Thing");
    await user.type(screen.getByLabelText("Held since"), "2026-01-01");
    await user.click(screen.getByRole("button", { name: "Save the holding" }));
    expect(await screen.findByText(/must add up to 100% in both columns/)).toBeInTheDocument();
  });
});

describe("MetalItemForm", () => {
  it("asks for a description and weight", async () => {
    const user = userEvent.setup();
    render(<MetalItemForm people={people} ownerPersonId="p1" today="2026-11-28" />);
    await user.click(screen.getByRole("button", { name: "Save the item" }));
    expect(await screen.findByText(/Describe the item/)).toBeInTheDocument();
  });

  it("refuses shares that do not add up", async () => {
    const user = userEvent.setup();
    render(<MetalItemForm people={people} ownerPersonId="" today="2026-11-28" />);
    await user.type(screen.getByLabelText("What it is"), "Bangles");
    await user.type(screen.getByLabelText("Weight (grams)"), "40");
    await user.click(screen.getByRole("button", { name: "Save the item" }));
    expect(await screen.findByText(/must add up to 100%/)).toBeInTheDocument();
  });

  it("sends weight and cost exactly", async () => {
    fetchMock.mockResolvedValue(ok());
    const user = userEvent.setup();
    render(<MetalItemForm people={people} ownerPersonId="p1" today="2026-11-28" />);
    await user.type(screen.getByLabelText("What it is"), "Bangles");
    await user.type(screen.getByLabelText("Weight (grams)"), "40");
    await user.type(screen.getByLabelText("Total paid (₹)"), "2,40,000");
    await user.type(screen.getByLabelText(/Making charges/), "18000");
    await user.type(screen.getByLabelText("Bought on"), "2026-01-02");
    await user.click(screen.getByRole("button", { name: "Save the item" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(sent().body).toMatchObject({
      metal: "gold",
      purity: "22K",
      weight_grams: "40.00",
      cost: "240000.00",
      making_charges: "18000.00",
      effective_from: "2026-11-28",
      purchase_date: "2026-01-02",
    });
  });
});

describe("resolve and match actions", () => {
  const row = {
    id: "d1",
    holding_id: "h",
    as_of: "2026-02-01",
    statement_quantity: "12",
    platform_quantity: "10",
    status: "open",
  };

  it("resolves a discrepancy two ways and shows a failure", async () => {
    fetchMock.mockResolvedValueOnce(ok()).mockResolvedValueOnce(bad("Already resolved."));
    const user = userEvent.setup();
    render(<DiscrepancyList rows={[row]} />);
    await user.click(screen.getByRole("button", { name: "The statement is wrong" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(sent().url).toBe("/api/v1/investments/discrepancies/d1/resolve");
    expect(sent().body.status).toBe("statement_wrong");
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(await screen.findByText("Already resolved.")).toBeInTheDocument();
  });

  it("matches a cash leg to a candidate bank line and can undo one", async () => {
    fetchMock.mockResolvedValue(ok());
    const user = userEvent.setup();
    render(
      <CashLegList
        rows={[
          {
            transaction: { id: "t1", type: "purchase", trade_date: "2026-01-02" },
            auto_linkable: false,
            candidates: [{ entry_id: "e1", line_no: 2 }],
          },
        ]}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Match to bank line 2" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(sent().body).toEqual({ entry_id: "e1", line_no: 2 });
    fetchMock.mockResolvedValue(bad("Not matched."));
    render(<UnmatchButton transactionId="t1" />);
    await user.click(screen.getByRole("button", { name: "Undo the match" }));
    expect(await screen.findByText("Not matched.")).toBeInTheDocument();
  });

  it("shows a failed match", async () => {
    fetchMock.mockResolvedValue(bad("That line is taken."));
    const user = userEvent.setup();
    render(
      <CashLegList
        rows={[
          {
            transaction: { id: "t1", type: "purchase", trade_date: "2026-01-02" },
            auto_linkable: false,
            candidates: [{ entry_id: "e1", line_no: 1 }],
          },
        ]}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Match to bank line 1" }));
    expect(await screen.findByText("That line is taken.")).toBeInTheDocument();
  });
});

describe("optional fields left blank", () => {
  it("sends a transaction with only an amount, and an item with no cost or date", async () => {
    fetchMock.mockResolvedValue(ok());
    const user = userEvent.setup();
    const { unmount } = render(<TransactionForm holdingId="h1" />);
    await user.type(screen.getByLabelText("Date"), "2026-11-01");
    await user.type(screen.getByLabelText("Amount (₹), when there are no units"), "50");
    await user.click(screen.getByRole("button", { name: "Save the transaction" }));
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
    expect(sent().body.quantity).toBeUndefined();
    expect(sent().body.price).toBeUndefined();
    unmount();
    render(<MetalItemForm people={people} ownerPersonId="p1" today="2026-11-28" />);
    await user.type(screen.getByLabelText("What it is"), "Coin");
    await user.type(screen.getByLabelText("Weight (grams)"), "10");
    await user.click(screen.getByRole("button", { name: "Save the item" }));
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(2));
    expect(sent(1).body.cost).toBeUndefined();
    expect(sent(1).body.purchase_date).toBeUndefined();
  });
});

describe("CorporateActionForm failure", () => {
  it("keeps the form and shows the problem", async () => {
    fetchMock.mockResolvedValue(bad("No holding of that instrument."));
    const user = userEvent.setup();
    render(<CorporateActionForm instrumentId="i1" />);
    await user.type(screen.getByLabelText("Effective date"), "2026-03-01");
    await user.type(screen.getByLabelText("New units"), "2");
    await user.type(screen.getByLabelText("For every held"), "1");
    await user.click(screen.getByRole("button", { name: "Save the action" }));
    expect(await screen.findByText("No holding of that instrument.")).toBeInTheDocument();
    expect(screen.getByLabelText("New units")).toHaveValue("2");
  });
});
