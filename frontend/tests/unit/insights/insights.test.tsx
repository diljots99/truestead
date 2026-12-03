import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const f05 = vi.fn();
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...args: unknown[]) => f05(...args),
}));

import { RecurringProposals, type RecurringProposalView } from "@/components/insights/RecurringProposals";
import { type InsightSettingsView, SpendingAlerts, type SpendingAlertView } from "@/components/insights/SpendingAlerts";
import { UpiBreakdown, type UpiRow, type UpiSummary } from "@/components/insights/UpiBreakdown";

const ok = (data: unknown) => Promise.resolve({ ok: true, data });
const bad = (message: string) => Promise.resolve({ ok: false, message });

beforeEach(() => {
  f05.mockReset();
});

function proposal(n: number, over: Partial<RecurringProposalView> = {}): RecurringProposalView {
  return {
    id: `p${n}`,
    name: `Streamly ${n}`,
    frequency: "monthly",
    amount_class: "fixed",
    amount: "199.00",
    next_expected: "2026-12-05",
    evidence: [{ date: "2026-10-05", amount: "199.00" }, { date: "2026-11-05", amount: "199.00" }],
    ...over,
  };
}

describe("RecurringProposals", () => {
  it("empty", () => {
    render(<RecurringProposals initial={[]} />);
    expect(screen.getByText("No repeating payments found")).toBeInTheDocument();
  });

  it("explains each suggestion and lists the evidence", () => {
    render(<RecurringProposals initial={[proposal(1), proposal(2, { frequency: "odd", amount_class: "variable" })]} />);
    expect(screen.getByText(/Streamly 1 · Monthly · about/)).toBeInTheDocument();
    expect(screen.getByText(/Streamly 2 · odd · varies around/)).toBeInTheDocument();
    expect(screen.getAllByText(/Suggested because of 2 payments. Next expected 5 Dec 2026/)).toHaveLength(2);
    expect(screen.getAllByText("Show the payments")).toHaveLength(2);
  });

  it("accepts and dismisses", async () => {
    f05.mockReturnValue(ok(null));
    render(<RecurringProposals initial={[proposal(1), proposal(2)]} />);
    await userEvent.click(screen.getByRole("button", { name: "Track Streamly 1" }));
    expect(await screen.findByText("Streamly 1 is now a recurring item.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Not recurring" }));
    expect(await screen.findByText("We won't suggest Streamly 2 again.")).toBeInTheDocument();
    expect(screen.getByText("No repeating payments found")).toBeInTheDocument();
    expect(f05).toHaveBeenCalledWith("POST", "/recurring-proposals/p1/accept", {});
  });

  it("shows why it failed and keeps the suggestion", async () => {
    f05.mockReturnValueOnce(bad("That payment has no funding account."));
    render(<RecurringProposals initial={[proposal(1)]} />);
    await userEvent.click(screen.getByRole("button", { name: "Track Streamly 1" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("no funding account");
    expect(screen.getByRole("button", { name: "Track Streamly 1" })).toBeInTheDocument();
  });
});

describe("SpendingAlerts", () => {
  const SETTINGS: InsightSettingsView = { new_payee_threshold: "5000.00", duplicate_window_hours: 24, category_band_percent: 150, fee_band_percent: 150 };
  function sa(n: number, over: Partial<SpendingAlertView> = {}): SpendingAlertView {
    return { id: `s${n}`, type: "duplicate", state: "open", message: `Alert ${n}`, explanation: { rule: "Same amount within 24 hours." }, ...over };
  }

  it("empty", () => {
    render(<SpendingAlerts initial={[]} settings={SETTINGS} />);
    expect(screen.getByText("Nothing unusual")).toBeInTheDocument();
  });

  it("shows the type in words and why, or no why when there is none", () => {
    render(<SpendingAlerts initial={[sa(1), sa(2, { type: "mystery", explanation: {} })]} settings={SETTINGS} />);
    expect(screen.getByText("Possible duplicate")).toBeInTheDocument();
    expect(screen.getByText("Why: Same amount within 24 hours.")).toBeInTheDocument();
    expect(screen.getByText("mystery")).toBeInTheDocument();
    expect(screen.getAllByText(/^Why:/)).toHaveLength(1);
  });

  it("dismisses and marks expected", async () => {
    f05.mockReturnValue(ok(null));
    render(<SpendingAlerts initial={[sa(1), sa(2)]} settings={SETTINGS} />);
    await userEvent.click(screen.getAllByRole("button", { name: "Dismiss" })[0]);
    expect(await screen.findByText("Dismissed.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Mark expected" }));
    expect(await screen.findByText("Marked as expected. We won't flag this again.")).toBeInTheDocument();
    expect(f05).toHaveBeenCalledWith("POST", "/spending-alerts/s2/expected", {});
  });

  it("shows why an action failed", async () => {
    f05.mockReturnValueOnce(bad("This alert is already dismissed."));
    render(<SpendingAlerts initial={[sa(1)]} settings={SETTINGS} />);
    await userEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already dismissed");
  });

  it("saves the duplicate window, or says why not", async () => {
    f05.mockReturnValueOnce(ok({}));
    render(<SpendingAlerts initial={[]} settings={SETTINGS} />);
    const field = screen.getByLabelText(/duplicate within/);
    await userEvent.clear(field);
    await userEvent.type(field, "12");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Saved your duplicate window.")).toBeInTheDocument();
    expect(f05).toHaveBeenCalledWith("PUT", "/insights/settings", { duplicate_window_hours: 12 });
    f05.mockReturnValueOnce(bad("Use 1 to 168 hours."));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Use 1 to 168 hours.")).toBeInTheDocument();
  });
});

describe("UpiBreakdown", () => {
  const SUMMARY: UpiSummary = { outflow: "900.00", inflow: "100.00", net: "-800.00", own_transfers: "50.00", people: "300.00", merchants: "600.00" };
  const ROWS: UpiRow[] = [
    { key: "p1", label: "Zomato", outflow: "600.00", inflow: "0.00", count: 3 },
    { key: "", label: "", outflow: "300.00", inflow: "100.00", count: 2 },
  ];

  it("shows the totals and the payee table", () => {
    render(<UpiBreakdown summary={SUMMARY} initial={ROWS} from="2026-11-01" to="2026-11-30" />);
    expect(screen.getByText("Merchants")).toBeInTheDocument();
    expect(screen.getByText("People")).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: "Zomato" })).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: "Not categorised" })).toBeInTheDocument();
    expect(f05).not.toHaveBeenCalled();
  });

  it("empty payee table", () => {
    render(<UpiBreakdown summary={SUMMARY} initial={[]} from="a" to="b" />);
    expect(screen.getByText("No UPI payments in this period.")).toBeInTheDocument();
  });

  it("loads another grouping when its tab opens", async () => {
    let release: (v: unknown) => void = () => undefined;
    f05.mockReturnValueOnce(new Promise((r) => (release = r)));
    render(<UpiBreakdown summary={SUMMARY} initial={ROWS} from="2026-11-01" to="2026-11-30" />);
    await userEvent.click(screen.getByRole("tab", { name: "By UPI ID" }));
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    release({ ok: true, data: { results: [{ key: "z@icici", label: "z@icici", outflow: "10.00", inflow: "0.00", count: 1 }] } });
    expect(await screen.findByRole("rowheader", { name: "z@icici" })).toBeInTheDocument();
    expect(f05).toHaveBeenCalledWith("GET", "/upi/breakdown?by=vpa&from=2026-11-01&to=2026-11-30");
  });

  it("shows why a grouping did not load", async () => {
    f05.mockReturnValueOnce(bad("Use dates like 2026-11-01."));
    render(<UpiBreakdown summary={SUMMARY} initial={ROWS} from="x" to="y" />);
    await userEvent.click(screen.getByRole("tab", { name: "By category" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Use dates like");
  });

  it("a tab closed before its data arrives ignores the late answer", async () => {
    let release: (v: unknown) => void = () => undefined;
    f05.mockReturnValueOnce(new Promise((r) => (release = r)));
    render(<UpiBreakdown summary={SUMMARY} initial={ROWS} from="a" to="b" />);
    await userEvent.click(screen.getByRole("tab", { name: "By account" }));
    await userEvent.click(screen.getByRole("tab", { name: "By payee" }));
    release({ ok: true, data: { results: [] } });
    await waitFor(() => expect(screen.getByRole("rowheader", { name: "Zomato" })).toBeInTheDocument());
  });
});
