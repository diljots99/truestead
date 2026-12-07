import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AssetSummaryRow } from "@/components/assets/AssetSummaryRow";
import { CoverageText } from "@/components/assets/CoverageText";
import { DisposalForm } from "@/components/assets/DisposalForm";
import { DisposalPreviewPanel } from "@/components/assets/DisposalPreviewPanel";
import { RegisterForm } from "@/components/assets/RegisterForm";
import { SuggestionRow } from "@/components/assets/SuggestionRow";
import { ValuationForm } from "@/components/assets/ValuationForm";
import { ValueLabel } from "@/components/assets/ValueLabel";
import { type AssetView, type CurrentValueView, valueWords } from "@/lib/assets";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

const inr = (amount: string) => ({ amount, currency: "INR" });
const known: CurrentValueView = {
  unknown: false,
  method: "depreciation_estimate",
  label: "Estimate",
  source: null,
  value_date: "2026-11-01",
  stale: true,
  status: "Inferred",
  value: inr("38400.00"),
};
const unknown: CurrentValueView = {
  unknown: true,
  method: null,
  label: "Unknown",
  source: null,
  value_date: null,
  stale: false,
  status: "Unknown",
  reason: "No valuation yet.",
};
const asset: AssetView = {
  id: "a1",
  name: "Washing machine",
  category: "appliance",
  brand: null,
  model: null,
  state: "active",
  capitalised: true,
  serial_last4: "1234",
  purchase_date: "2026-11-10",
  seller: null,
  cost: inr("60000.00"),
  my_cost: null,
  current_value: known,
  coverage: { status: "covered", text: "Covered until 10 Nov 2027", covered_until: "2027-11-10", has_cover: true },
};

function reply(ok: boolean, body: unknown = {}) {
  return vi.fn().mockResolvedValue({ ok, json: async () => body });
}

beforeEach(() => {
  refresh.mockClear();
  document.cookie = "csrftoken=t";
});

describe("ValueLabel", () => {
  it("labels an estimate and warns when it is out of date", () => {
    render(<ValueLabel value={known} />);
    expect(screen.getByText(/Estimate, as of 1 Nov 2026/)).toBeInTheDocument();
    expect(screen.getByText(/out of date/)).toBeInTheDocument();
    expect(valueWords(known)).toBe("Estimate");
    expect(valueWords({ ...known, label: "Your valuation" })).toBe("Your valuation");
  });
  it("shows Unknown with the reason, never zero", () => {
    render(<ValueLabel value={unknown} />);
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.getByText("No valuation yet.")).toBeInTheDocument();
    expect(screen.queryByText(/₹0/)).toBeNull();
    expect(valueWords(unknown)).toBe("Unknown");
  });
  it("falls back to a plain reason", () => {
    render(<ValueLabel value={{ ...unknown, reason: undefined }} />);
    expect(screen.getByText("No value is known.")).toBeInTheDocument();
  });
  it("omits the date when none is known", () => {
    render(<ValueLabel value={{ ...known, value_date: null, stale: false }} />);
    expect(screen.queryByText(/as of/)).toBeNull();
  });
});

describe("CoverageText", () => {
  it("says the status in words", () => {
    render(<CoverageText coverage={asset.coverage} />);
    expect(screen.getByText("Covered")).toBeInTheDocument();
    expect(screen.getByText("Covered until 10 Nov 2027")).toBeInTheDocument();
  });
  it("asks for the warranty card when cover is unknown", () => {
    render(<CoverageText coverage={{ status: "unknown", text: "", covered_until: null, has_cover: false }} />);
    expect(screen.getByText("Add the warranty card to find out.")).toBeInTheDocument();
  });
});

describe("AssetSummaryRow", () => {
  it("shows cost, value and cover", () => {
    render(<ul><AssetSummaryRow asset={asset} /></ul>);
    expect(screen.getByRole("link", { name: "Washing machine" })).toHaveAttribute("href", "/assets/a1");
    expect(screen.getByText(/serial ending 1234/)).toBeInTheDocument();
  });
  it("says a warranty-only item is not counted", () => {
    render(<ul><AssetSummaryRow asset={{ ...asset, capitalised: false, state: "closed", serial_last4: null, category: "x" }} /></ul>);
    expect(screen.getByText(/Not counted as an asset/)).toBeInTheDocument();
    expect(screen.getByText(/Closed/)).toBeInTheDocument();
  });
});

describe("DisposalPreviewPanel", () => {
  const base = {
    cost: inr("800000.00"),
    proceeds: inr("320000.00"),
    ledger_result: inr("-480000.00"),
    carried_value: inr("280000.00"),
    gain_loss: inr("40000.00"),
    gain_loss_known: true,
    labels: { ledger_result: "Result against cost", gain_loss: "Gain against carried value" },
  };
  it("keeps the two figures apart", () => {
    render(<DisposalPreviewPanel preview={base} />);
    expect(screen.getByText("Result against cost")).toBeInTheDocument();
    expect(screen.getByText("Gain against carried value")).toBeInTheDocument();
  });
  it("says why the gain is unknown", () => {
    render(<DisposalPreviewPanel preview={{ ...base, gain_loss: null, gain_loss_known: false, labels: {} }} />);
    expect(screen.getByText(/can't be worked out/)).toBeInTheDocument();
    expect(screen.getByText("Gain or loss against carried value")).toBeInTheDocument();
  });
});

describe("ValuationForm", () => {
  it("saves a valuation and confirms", async () => {
    vi.stubGlobal("fetch", reply(true));
    render(<ValuationForm assetId="a1" />);
    fireEvent.change(screen.getByLabelText("Value in rupees"), { target: { value: "30000" } });
    fireEvent.change(screen.getByLabelText("Value date"), { target: { value: "2026-11-01" } });
    fireEvent.change(screen.getByLabelText("Where the figure comes from"), { target: { value: "dealer" } });
    fireEvent.click(screen.getByRole("button", { name: "Save valuation" }));
    expect(await screen.findByText("Valuation saved.")).toBeInTheDocument();
    expect(refresh).toHaveBeenCalled();
  });
  it("shows the refusal in plain words", async () => {
    vi.stubGlobal("fetch", reply(false, { detail: "The value must be above zero." }));
    render(<ValuationForm assetId="a1" />);
    fireEvent.click(screen.getByRole("button", { name: "Save valuation" }));
    expect(await screen.findByText("The value must be above zero.")).toBeInTheDocument();
  });
});

describe("DisposalForm", () => {
  it("previews both figures before closing", async () => {
    const preview = {
      cost: inr("1.00"), proceeds: null, ledger_result: inr("-1.00"), carried_value: null,
      gain_loss: null, gain_loss_known: false, labels: {},
    };
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => preview });
    vi.stubGlobal("fetch", fetchMock);
    render(<DisposalForm assetId="a1" />);
    fireEvent.change(screen.getByLabelText("Money you got, in rupees"), { target: { value: "10" } });
    fireEvent.click(screen.getByRole("button", { name: "Show the figures" }));
    fireEvent.click(await screen.findByRole("button", { name: "Close this asset" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    fireEvent.change(screen.getByLabelText("What happened to it"), { target: { value: "gifted" } });
    expect(screen.queryByLabelText("Money you got, in rupees")).toBeNull();
  });
  it("explains a failed preview", async () => {
    vi.stubGlobal("fetch", reply(false));
    render(<DisposalForm assetId="a1" />);
    fireEvent.click(screen.getByRole("button", { name: "Show the figures" }));
    expect(await screen.findByText(/Couldn't work out the figures/)).toBeInTheDocument();
  });
});

describe("RegisterForm", () => {
  const candidates = [{ line_id: "l1", date: "2026-11-10", description: "Washer", remaining: inr("60000.00") }];
  it("asks for a name first", () => {
    render(<RegisterForm candidates={candidates} />);
    fireEvent.click(screen.getByRole("button", { name: "Add asset" }));
    expect(screen.getByText(/Give the asset a name/)).toBeInTheDocument();
  });
  it("registers from a purchase", async () => {
    const fetchMock = reply(true);
    vi.stubGlobal("fetch", fetchMock);
    render(<RegisterForm candidates={candidates} suggestionId="s1" />);
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Washer" } });
    fireEvent.change(screen.getByLabelText("Kind of asset"), { target: { value: "appliance" } });
    fireEvent.click(screen.getByRole("button", { name: "Add asset" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).capitalise_mode).toBe("from_purchase");
  });
  it("registers warranty-only when there is no purchase", async () => {
    const fetchMock = reply(true);
    vi.stubGlobal("fetch", fetchMock);
    render(<RegisterForm candidates={[]} />);
    expect(screen.queryByLabelText("The purchase")).toBeNull();
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Old fan" } });
    fireEvent.click(screen.getByRole("button", { name: "Add asset" }));
    await waitFor(() => expect(JSON.parse(fetchMock.mock.calls[0][1].body).capitalise_mode).toBe("warranty_only"));
  });
  it("lets the purchase be changed and shows a refusal", async () => {
    vi.stubGlobal("fetch", reply(false, { detail: "Only 0.00 of this purchase is still free to move." }));
    render(<RegisterForm candidates={candidates} />);
    fireEvent.change(screen.getByLabelText("The purchase"), { target: { value: "l1" } });
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "W" } });
    fireEvent.click(screen.getByRole("button", { name: "Add asset" }));
    expect(await screen.findByText(/still free to move/)).toBeInTheDocument();
  });
});

describe("SuggestionRow", () => {
  const s = { id: "s1", line_id: "l", amount: inr("45000.00"), entry_date: "2026-11-10", merchant: "Croma", reason: "Looks durable.", state: "open" };
  it("links to the prefilled form and dismisses", async () => {
    const fetchMock = reply(true);
    vi.stubGlobal("fetch", fetchMock);
    render(<ul><SuggestionRow suggestion={s} /></ul>);
    expect(screen.getByRole("link", { name: "Add as an asset" })).toHaveAttribute("href", "/assets/new?suggestion=s1");
    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
  });
  it("shows a refusal and a missing merchant", async () => {
    vi.stubGlobal("fetch", reply(false, { detail: "Gone." }));
    render(<ul><SuggestionRow suggestion={{ ...s, merchant: "" }} /></ul>);
    expect(screen.getByText("A purchase")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(await screen.findByText("Gone.")).toBeInTheDocument();
  });
});

describe("form edges", () => {
  it("toggles warranty-only and back", () => {
    const candidates = [{ line_id: "l1", date: "2026-11-10", description: "Washer", remaining: inr("1.00") }];
    render(<RegisterForm candidates={candidates} />);
    const box = screen.getByRole("checkbox");
    fireEvent.click(box);
    expect(screen.queryByLabelText("The purchase")).toBeNull();
    fireEvent.click(box);
    expect(screen.getByLabelText("The purchase")).toBeInTheDocument();
  });
  it("shows the refusal when closing fails after a preview", async () => {
    const preview = { cost: null, proceeds: null, ledger_result: null, carried_value: null, gain_loss: null, gain_loss_known: false, labels: {} };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, json: async () => preview })
      .mockResolvedValueOnce({ ok: false, json: async () => ({ detail: "This asset is already closed." }) });
    vi.stubGlobal("fetch", fetchMock);
    render(<DisposalForm assetId="a1" />);
    fireEvent.click(screen.getByRole("button", { name: "Show the figures" }));
    fireEvent.click(await screen.findByRole("button", { name: "Close this asset" }));
    expect(await screen.findByText("This asset is already closed.")).toBeInTheDocument();
  });
});
