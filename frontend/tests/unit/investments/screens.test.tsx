import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

import { DriftTable } from "@/components/investments/DriftTable";
import { HoldingTabs } from "@/components/investments/HoldingTabs";
import { PledgeActions } from "@/components/investments/PledgeActions";
import { ReallocationPanel } from "@/components/investments/ReallocationPanel";
import { TransactionList } from "@/components/investments/TransactionList";

const fetchMock = vi.fn();
const ok = (data: unknown = {}) => ({ ok: true, json: async () => data });
const bad = (detail: string) => ({ ok: false, json: async () => ({ detail }) });

beforeEach(() => {
  fetchMock.mockReset();
  refresh.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("holding tabs", () => {
  const tabs = [
    { id: "a", label: "Summary", panel: <p>First panel</p> },
    { id: "b", label: "Lots", panel: <p>Second panel</p> },
  ];

  it("shows one panel at a time and moves with the arrow keys", async () => {
    render(<HoldingTabs tabs={tabs} />);
    expect(screen.getByText("First panel")).toBeVisible();
    expect(screen.getByText("Second panel")).not.toBeVisible();
    screen.getByRole("tab", { name: "Summary" }).focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Lots" })).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Summary" })).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{ArrowLeft}");
    expect(screen.getByRole("tab", { name: "Lots" })).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{Home}");
    await userEvent.click(screen.getByRole("tab", { name: "Summary" }));
    expect(screen.getByText("First panel")).toBeVisible();
  });
});

describe("transaction list", () => {
  it("says so when empty and words known and unknown types", () => {
    const { rerender } = render(<TransactionList rows={[]} currency="INR" />);
    expect(screen.getByText("No transactions yet.")).toBeInTheDocument();
    rerender(
      <TransactionList
        currency="INR"
        rows={[
          { id: "1", type: "purchase", trade_date: "2024-01-02", quantity: "10", net_amount: "1000.00" },
          { id: "2", type: "p2p_repayment", trade_date: "2024-02-02", quantity: null, net_amount: null },
        ]}
      />,
    );
    expect(screen.getByText("Purchase")).toBeInTheDocument();
    expect(screen.getByText("p2p repayment")).toBeInTheDocument();
    expect(screen.getAllByText("None")).toHaveLength(2);
  });
});

describe("re-allocation panel", () => {
  const change = { sale_id: "s1", sale_date: "2024-03-01", old_gain: "250.00", new_gain: "100.00" };

  it("shows nothing when nothing changes", () => {
    const { container } = render(<ReallocationPanel holdingId="h1" changes={[]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("applies the proposal and shows a refusal", async () => {
    fetchMock.mockResolvedValueOnce(bad("That month is locked."));
    render(<ReallocationPanel holdingId="h1" changes={[change]} />);
    await userEvent.click(screen.getByRole("button", { name: "Apply this re-allocation" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("locked");
    fetchMock.mockResolvedValueOnce(ok({ batch_id: "b1" }));
    await userEvent.click(screen.getByRole("button", { name: "Apply this re-allocation" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/investments/reallocations/h1/apply");
  });
});

describe("drift table", () => {
  it("asks for a target when there is none, and words each difference", () => {
    const { rerender } = render(<DriftTable drift={[{ asset_class: "equity", actual_percent: "60.00" }]} />);
    expect(screen.getByText(/Set a target/)).toBeInTheDocument();
    rerender(
      <DriftTable
        drift={[
          { asset_class: "equity", actual_percent: "70.00", target_percent: "60.00" },
          { asset_class: "debt", actual_percent: "20.00", target_percent: "30.00" },
          { asset_class: "gold", actual_percent: "10.00", target_percent: "10.00" },
        ]}
      />,
    );
    expect(screen.getByText("Over by 10.00 points")).toBeInTheDocument();
    expect(screen.getByText("Under by 10.00 points")).toBeInTheDocument();
    expect(screen.getByText("On target")).toBeInTheDocument();
  });
});

describe("pledge actions", () => {
  it("pledges to a loan, asking for the loan first", async () => {
    fetchMock.mockResolvedValue(ok({}));
    render(<PledgeActions itemId="m1" pledged={false} today="2024-05-01" />);
    await userEvent.click(screen.getByRole("button", { name: "Pledge to a loan" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the loan");
    await userEvent.type(screen.getByLabelText("Loan reference"), "loan-1");
    await userEvent.click(screen.getByRole("button", { name: "Pledge to a loan" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/investments/metal-items/m1/pledge");
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ loan_id: "loan-1", from_date: "2024-05-01" });
  });

  it("releases a pledged item", async () => {
    fetchMock.mockResolvedValue(ok({}));
    render(<PledgeActions itemId="m1" pledged today="2024-05-01" />);
    expect(screen.queryByLabelText("Loan reference")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Release from loan" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/investments/metal-items/m1/release");
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ on: "2024-05-01" });
  });
});
