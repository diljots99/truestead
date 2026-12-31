import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApplianceDetail, AppliancesScreen, VehicleDetail, VehiclesScreen } from "@/components/properties/AssetLogScreens";
import { applianceAlerts, coverBadge, vehicleAlerts } from "@/lib/assetLogs";

const assetsGet = vi.fn();
vi.mock("@/lib/assetsApi", () => ({ assetsGet: (p: string) => assetsGet(p) }));
vi.mock("@/lib/dates", async (orig) => ({ ...(await orig<object>()), householdToday: () => "2026-12-16" }));

const money = (a: string) => ({ amount: a, currency: "INR" });
const asset = (over: Record<string, unknown>) => ({
  id: "a1", name: "Sample fridge", category: "appliance", brand: "Sample", model: "F1", state: "active", capitalised: true,
  serial_last4: null, purchase_date: "2024-12-16", seller: null, cost: money("38000.00"), my_cost: null,
  current_value: { unknown: false, method: "formula", label: "Cost less age", source: null, value_date: null, stale: false, status: "ok", value: money("30000.00") },
  coverage: { status: "covered", text: "", covered_until: null, has_cover: true },
  ...over,
});
const cover = (over: Record<string, unknown>) => ({ id: "c1", kind: "manufacturer_warranty", provider: "Maker", start_date: "2024-12-16", end_date: "2027-12-16", cost: null, renewal_cost: null, visits: null, state: "active", ...over });

beforeEach(() => assetsGet.mockReset());

describe("cover and paper wording", () => {
  it("says None, Ended, Ends soon or Until", () => {
    expect(coverBadge(null, "2026-12-16").text).toBe("None");
    expect(coverBadge("2026-12-01", "2026-12-16").text).toBe("Ended 1 Dec 2026");
    expect(coverBadge("2026-12-31", "2026-12-16")).toEqual({ tone: "warning", text: "Ends 31 Dec 2026 (15 days)" });
    expect(coverBadge("2027-12-31", "2026-12-16").tone).toBe("success");
  });
  it("lists why an appliance or vehicle needs you", () => {
    expect(applianceAlerts([cover({ end_date: "2026-12-30" }) as never, cover({ kind: "amc", end_date: "2026-11-01" }) as never], "2026-12-16")).toEqual(["Warranty ends 30 Dec 2026", "AMC ended 1 Nov 2026"]);
    expect(vehicleAlerts([{ id: "e", kind: "insurance", due_date: "2026-12-01", days_left: -15, state: "expired" }])).toEqual(["Insurance ended 1 Dec 2026"]);
  });
});

describe("Appliances", () => {
  function feed() {
    assetsGet.mockImplementation(async (p: string) => {
      if (p === "/assets") return { items: [asset({}), asset({ id: "a2", name: "Sample mixer", cost: money("3000.00") })] };
      if (p === "/assets/a1/covers") return { items: [cover({ end_date: "2026-12-30" })] };
      if (p === "/assets/a2/covers") return { items: [] };
      if (p === "/assets/a1") return asset({});
      return null;
    });
  }
  it("shows figures, filters, the table and what needs you", async () => {
    feed();
    render(await AppliancesScreen({}));
    expect(screen.getByRole("region", { name: "Need attention" })).toHaveTextContent("1");
    expect(screen.getByRole("link", { name: /High value/ })).toHaveAttribute("href", "/property/appliances?f=high");
    expect(screen.getByRole("table", { name: "Appliances" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Needs you" })).toHaveTextContent("Warranty ends 30 Dec 2026");
  });
  it("filters to high value", async () => {
    feed();
    render(await AppliancesScreen({ filter: "high" }));
    expect(screen.getByText("Sample fridge")).toBeInTheDocument();
    expect(screen.queryByText("Sample mixer")).toBeNull();
  });
  it("says nothing matches", async () => {
    assetsGet.mockImplementation(async (p: string) => (p === "/assets" ? { items: [] } : null));
    render(await AppliancesScreen({}));
    expect(screen.getByRole("region", { name: "Nothing matches" })).toBeInTheDocument();
  });
  it("opens the cost tab with the purchase price and a not-stored note", async () => {
    feed();
    render(await ApplianceDetail({ id: "a1", tab: "cost" }));
    expect(screen.getByRole("table", { name: /Cost of ownership/ })).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("not stored yet");
  });
  it("says when the appliance is not there", async () => {
    assetsGet.mockResolvedValue(null);
    render(await ApplianceDetail({ id: "zz", tab: "summary" }));
    expect(screen.getByRole("heading", { name: "Appliance not found" })).toBeInTheDocument();
  });
});

describe("Vehicles", () => {
  const car = asset({ id: "v1", name: "Sample car", category: "vehicle", cost: money("850000.00"), current_value: { ...asset({}).current_value, value: money("590000.00") } });
  function feed() {
    assetsGet.mockImplementation(async (p: string) => {
      if (p === "/assets") return { items: [car] };
      if (p === "/assets/v1") return car;
      if (p === "/assets/v1/expiries") return { items: [{ id: "e1", kind: "insurance", due_date: "2026-12-01", days_left: -15, state: "expired" }] };
      if (p === "/assets/v1/valuations") return { items: [{ id: "x", value: money("590000.00"), method: "manual", source: "Dealer", value_date: "2026-11-01", status: "ok" }] };
      return null;
    });
  }
  it("lists vehicles with their papers and what needs you", async () => {
    feed();
    render(await VehiclesScreen());
    expect(screen.getByRole("link", { name: "Sample car" })).toHaveAttribute("href", "/assets/vehicles/v1");
    expect(screen.getByRole("region", { name: "Needs you" })).toHaveTextContent("Insurance ended 1 Dec 2026");
  });
  it("works out lost value on the cost tab", async () => {
    feed();
    render(await VehicleDetail({ id: "v1", tab: "cost" }));
    expect(screen.getAllByText(/2,60,000/).length).toBeGreaterThan(0);
  });
  it("shows the fuel layout empty with an honest note", async () => {
    feed();
    render(await VehicleDetail({ id: "v1", tab: "fuel" }));
    expect(screen.getByText("No fill-ups yet.")).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("not stored yet");
  });
  it("lists value history", async () => {
    feed();
    render(await VehicleDetail({ id: "v1", tab: "value" }));
    expect(screen.getByText("Dealer")).toBeInTheDocument();
  });
});
