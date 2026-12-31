import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const assetsGet = vi.fn();
vi.mock("@/lib/assetsApi", () => ({ assetsGet: (p: string) => assetsGet(p) }));
vi.mock("@/lib/dates", async (orig) => ({ ...(await orig<object>()), householdToday: () => "2026-12-16" }));

import { ApplianceDetail, AppliancesScreen, VehicleDetail, VehiclesScreen } from "@/components/properties/AssetLogScreens";

const money = (a: string) => ({ amount: a, currency: "INR" });
const asset = (over: Record<string, unknown> = {}) => ({
  id: "a1", name: "Fridge", category: "appliance", brand: "Sample", model: "F1", state: "active", serial_last4: null,
  purchase_date: "2024-12-16", cost: money("38000.00"),
  current_value: { label: "Cost less age", value: money("30000.00") },
  ...over,
});
const bare = { brand: null, model: null, purchase_date: null, cost: null, current_value: { label: "none", value: null } };
const cover = (over: Record<string, unknown> = {}) => ({
  id: "c", kind: "manufacturer_warranty", provider: "Maker", start_date: "2024-12-16", end_date: "2027-12-16", cost: null, visits: null, state: "active", ...over,
});
const amc = (over: Record<string, unknown> = {}) => cover({ id: "m", kind: "amc", cost: money("900.00"), end_date: "2026-12-20", visits: { included: 4, used: 1 }, ...over });

let items: unknown[] = [];
let covers: Record<string, unknown[]> = {};
let expiries: Record<string, unknown[]> = {};
let valuations: unknown[] | null = null;
beforeEach(() => {
  items = [];
  covers = {};
  expiries = {};
  valuations = null;
  assetsGet.mockReset();
  assetsGet.mockImplementation(async (p: string) => {
    if (p === "/assets") return { items };
    const [, , id, part] = p.split("/");
    if (part === "covers") return covers[id] ? { items: covers[id] } : null;
    if (part === "expiries") return expiries[id] ? { items: expiries[id] } : null;
    if (part === "valuations") return valuations ? { items: valuations } : null;
    return (items as { id: string }[]).find((a) => a.id === id) ?? null;
  });
});

describe("appliances", () => {
  it("says when the list cannot be read", async () => {
    assetsGet.mockResolvedValue(null);
    render(await AppliancesScreen({}));
    expect(screen.getByText("Couldn't load your appliances")).toBeInTheDocument();
  });

  it("shows sold, valueless and uncovered appliances", async () => {
    items = [
      asset(),
      asset({ id: "a2", name: "Sold oven", state: "closed" }),
      asset({ id: "a3", name: "Bare iron", ...bare }),
      asset({ id: "a4", name: "Kettle" }),
    ];
    covers = {
      a1: [amc(), cover({ end_date: "2026-12-25" })],
      a2: [cover()],
      a4: [amc({ cost: null, end_date: "2027-12-01" })],
    };
    render(await AppliancesScreen({ filter: "bogus" }));
    expect(screen.getByText("1 without a value")).toBeInTheDocument();
    expect(screen.getByText("Sold")).toBeInTheDocument();
    expect(screen.getAllByText("No AMC").length).toBeGreaterThan(0);
    expect(screen.getByRole("region", { name: "Needs you" })).toBeInTheDocument();
  });

  it("filters to what needs attention and to warranty, with nothing matching", async () => {
    items = [asset()];
    covers = { a1: [cover({ end_date: "2027-12-16" })] };
    const attention = render(await AppliancesScreen({ filter: "attention" }));
    expect(screen.getByText("No appliance fits this filter.")).toBeInTheDocument();
    expect(screen.getByText("All in order")).toBeInTheDocument();
    attention.unmount();
    render(await AppliancesScreen({ filter: "warranty" }));
    expect(screen.getByRole("table", { name: "Appliances" })).toBeInTheDocument();
  });

  it("is not found for another category", async () => {
    items = [asset({ category: "vehicle" })];
    render(await ApplianceDetail({ id: "a1", tab: "summary" }));
    expect(screen.getByText("Appliance not found")).toBeInTheDocument();
  });

  it("shows the summary of a full and a sold, bare appliance", async () => {
    items = [asset({ serial_last4: "1234" }), asset({ id: "a2", state: "closed", ...bare })];
    covers = { a1: [amc(), cover({ end_date: "2026-12-25" })] };
    const full = render(await ApplianceDetail({ id: "a1", tab: "nope" }));
    expect(screen.getByText("Ends 1234")).toBeInTheDocument();
    expect(screen.getByText("Needs you")).toBeInTheDocument();
    full.unmount();
    render(await ApplianceDetail({ id: "a2", tab: "summary" }));
    expect(screen.getAllByText("Not recorded").length).toBeGreaterThan(1);
    expect(screen.getByText("Sold or scrapped")).toBeInTheDocument();
    expect(screen.getByText("No AMC")).toBeInTheDocument();
  });

  it("shows services with and without a visit allowance", async () => {
    items = [asset()];
    covers = { a1: [amc()] };
    const limited = render(await ApplianceDetail({ id: "a1", tab: "services" }));
    expect(screen.getByText("AMC visits used: 1 of 4.")).toBeInTheDocument();
    limited.unmount();
    covers = { a1: [amc({ visits: { included: null, used: 2 } })] };
    const open = render(await ApplianceDetail({ id: "a1", tab: "services" }));
    expect(screen.getByText("AMC visits used: 2.")).toBeInTheDocument();
    open.unmount();
    covers = {};
    render(await ApplianceDetail({ id: "a1", tab: "services" }));
    expect(screen.queryByText(/AMC visits used/)).not.toBeInTheDocument();
  });

  it("shows every cover, with blanks worded", async () => {
    items = [asset()];
    covers = {
      a1: [
        amc({ provider: null, end_date: null, start_date: "2026-01-01" }),
        cover({ kind: "extended_warranty", provider: null, end_date: null }),
        cover({ id: "w2", end_date: "2025-01-01", start_date: "2023-01-01" }),
      ],
    };
    const some = render(await ApplianceDetail({ id: "a1", tab: "cover" }));
    expect(screen.getByText("Extended warranty")).toBeInTheDocument();
    expect(screen.getAllByText("Open ended").length).toBeGreaterThan(0);
    some.unmount();
    covers = { a1: [amc()] };
    const fixed = render(await ApplianceDetail({ id: "a1", tab: "cover" }));
    expect(screen.getByText("No warranty recorded")).toBeInTheDocument();
    fixed.unmount();
    covers = { a1: [cover()] };
    const warranted = render(await ApplianceDetail({ id: "a1", tab: "cover" }));
    expect(screen.getAllByText("Maker").length).toBeGreaterThan(0);
    warranted.unmount();
    covers = {};
    render(await ApplianceDetail({ id: "a1", tab: "cover" }));
    expect(screen.getByText(/No AMC\. Add one/)).toBeInTheDocument();
  });

  it("works out the cost of ownership, or says it cannot", async () => {
    items = [asset(), asset({ id: "a2", ...bare }), asset({ id: "a3", state: "closed" })];
    covers = { a1: [amc(), amc({ cost: null })] };
    const full = render(await ApplianceDetail({ id: "a1", tab: "cost" }));
    expect(screen.getByText("over 24 months")).toBeInTheDocument();
    full.unmount();
    const none = render(await ApplianceDetail({ id: "a2", tab: "cost" }));
    expect(screen.getByText("No purchase date")).toBeInTheDocument();
    none.unmount();
    render(await ApplianceDetail({ id: "a3", tab: "cost" }));
    expect(screen.getByText("Less: what you got for it")).toBeInTheDocument();
  });
});

const car = (over: Record<string, unknown> = {}) => asset({ id: "v1", name: "Car", category: "vehicle", cost: money("100.00"), current_value: { label: "x", value: money("60.00") }, ...over });
const paper = (kind: string, due: string, state: string) => ({ id: `${kind}${due}`, kind, due_date: due, days_left: 3, state });

describe("vehicles", () => {
  it("says when the list cannot be read", async () => {
    assetsGet.mockResolvedValue(null);
    render(await VehiclesScreen());
    expect(screen.getByText("Couldn't load your vehicles")).toBeInTheDocument();
  });

  it("lists sold and valueless vehicles with nothing needing you", async () => {
    items = [car(), car({ id: "v2", name: "Old bike", state: "closed" }), car({ id: "v3", name: "Bare", ...bare })];
    render(await VehiclesScreen());
    expect(screen.getByText("1 without a value")).toBeInTheDocument();
    expect(screen.getByText("Sold")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Needs you" })).not.toBeInTheDocument();
  });

  it("is empty", async () => {
    render(await VehiclesScreen());
    expect(screen.getByText(/No vehicles yet/)).toBeInTheDocument();
  });

  it("is not found for another category", async () => {
    render(await VehicleDetail({ id: "zz", tab: "summary" }));
    expect(screen.getByText("Vehicle not found")).toBeInTheDocument();
  });

  it("shows each tab for a full vehicle", async () => {
    items = [car()];
    expiries = { v1: [paper("insurance", "2026-01-01", "expired"), paper("insurance", "2027-01-01", "ok"), paper("pollution", "2026-12-20", "due_soon")] };
    valuations = [
      { id: "1", value: money("90.00"), method: "manual", source: "", value_date: "2025-01-01" },
      { id: "2", value: money("60.00"), method: "manual", source: "Dealer", value_date: "2026-01-01" },
    ];
    for (const tab of ["summary", "fuel", "service", "value", "papers", "cost", "bogus"]) {
      const view = render(await VehicleDetail({ id: "v1", tab }));
      expect(screen.getByRole("heading", { level: 1, name: "Car" })).toBeInTheDocument();
      view.unmount();
    }
  });

  it("words what is unknown", async () => {
    items = [car({ ...bare }), car({ id: "v2", state: "closed" }), car({ id: "v3", cost: money("0") })];
    valuations = [{ id: "1", value: money("9.00"), method: "manual", source: "", value_date: "2025-01-01" }];
    const bareValue = render(await VehicleDetail({ id: "v1", tab: "value" }));
    expect(screen.getAllByText("Unknown").length).toBeGreaterThan(1);
    bareValue.unmount();
    const bareCost = render(await VehicleDetail({ id: "v1", tab: "cost" }));
    expect(screen.getAllByText("Unknown").length).toBeGreaterThan(1);
    bareCost.unmount();
    for (const tab of ["summary", "papers"]) {
      const view = render(await VehicleDetail({ id: "v1", tab }));
      view.unmount();
    }
    for (const tab of ["summary", "value"]) {
      const view = render(await VehicleDetail({ id: "v2", tab }));
      expect(screen.getByText("Sold")).toBeInTheDocument();
      view.unmount();
    }
    valuations = null;
    render(await VehicleDetail({ id: "v3", tab: "value" }));
    expect(screen.getByText("No valuations yet.")).toBeInTheDocument();
  });
});
