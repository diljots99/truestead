import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));
const serverGet = vi.fn();
vi.mock("@/lib/bff", () => ({ serverGet: (p: string) => serverGet(p) }));
vi.mock("server-only", () => ({}));
const loadPortfolio = vi.fn();
vi.mock("@/lib/propertyPortfolio", async (orig) => ({ ...(await orig<object>()), loadPortfolio: () => loadPortfolio() }));
vi.mock("@/components/properties/RepairActions", () => ({
  RecordRepair: () => <p>record repair</p>,
  TicketButton: ({ issue }: { issue: string }) => <button>update {issue}</button>,
}));
vi.mock("@/components/properties/TenantBillActions", () => ({ NewTenantBill: () => <p>new bill</p> }));
vi.mock("@/components/properties/MatchCredit", () => ({
  MatchCredit: ({ credits }: { credits: { label: string }[] }) => <p>{credits.map((c) => c.label).join(" | ")}</p>,
}));
vi.mock("@/components/properties/SharedBillCalculator", () => ({
  SharedBillCalculator: ({ properties }: { properties: { floors: { unit: string; tenant: string | null }[] }[] }) => (
    <p>floors {properties.flatMap((p) => p.floors).map((f) => `${f.unit}:${f.tenant}`).join(",")}</p>
  ),
}));

import {
  DepositsScreen,
  PropertyCardsList,
  PropertyOverview,
  RentScreen,
  RepairsScreen,
  TenantBillsScreen,
  TenantsScreen,
  UtilitiesScreen,
} from "@/components/properties/PortfolioScreens";

const soon = new Date(Date.now() + 10 * 864e5).toISOString().slice(0, 10);
const rent = (period: string, status: string, received = "0.00") => ({ id: period, period, due_date: `${period}-05`, amount: "100.00", received, status });
const tenancy = (id: string, over: Record<string, unknown> = {}) => ({
  id, unit_id: "u1", unit_name: null, status: "active", end_date: null, tenant: { name: `Tenant ${id}` },
  propertyId: "p1", propertyName: "House", rent: [], arrears: null, deposit: null, advance: null, receipts: [], bills: [],
  ...over,
});
const portfolio = {
  properties: [
    { id: "p1", name: "House", use: "let_out", occupancy: "occupied" },
    { id: "p2", name: "Empty plot", use: "self_occupied", occupancy: "vacant" },
  ],
  units: [{ id: "u1", name: "Ground", propertyId: "p1" }, { id: "u2", name: "First", propertyId: "p1" }],
  tenancies: [
    tenancy("t1", {
      end_date: soon, deposit: "20.00", advance: "5.00", arrears: { "0-30": "10.00", "90+": "1.00" },
      rent: [rent("2026-11", "overdue"), rent("2026-12", "mystery")],
      receipts: [{ document_id: "d", number: "RR-1", from: "2026-11-01", to: "2026-11-30", amount: "1.00" }],
      bills: [{ id: "b1", number: null, status: "issued", period: "2026-11-01", total: "1.00" }, { id: "b2", number: "TB-2", status: "draft", period: "2026-12-01", total: "1.00" }],
    }),
    tenancy("t2", { status: "closed", end_date: "2020-01-01", unit_id: "gone", unit_name: null, rent: [rent("2026-10", "received", "100.00")] }),
    tenancy("t3", { status: "notice", unit_id: "u9", unit_name: "Loft" }),
  ],
  tickets: [
    { id: "k1", issue: "Leak", status: "open", priority: "high", cost_bearer: "tenant", propertyId: "p1", propertyName: "House" },
    { id: "k2", issue: "Paint", status: "done", priority: "low", cost_bearer: "owner", propertyId: "p1", propertyName: "House" },
    { id: "k3", issue: "Door", status: "in_progress", priority: "low", cost_bearer: "owner", propertyId: "p1", propertyName: "House" },
  ],
  meters: [
    { id: "m1", utility: "electricity", meter_number: "M-1", identifier: null, provider: "Board", kind: "sub", unit_id: "u1", propertyId: "p1", propertyName: "House" },
    { id: "m2", utility: "water", meter_number: null, identifier: "W-9", provider: null, kind: "main", unit_id: null, propertyId: "p1", propertyName: "House" },
    { id: "m3", utility: "gas", meter_number: null, identifier: null, provider: null, kind: "sub", unit_id: "nope", propertyId: "p1", propertyName: "House" },
    { id: "m4", utility: "gas", meter_number: null, identifier: null, provider: null, kind: "sub", unit_id: "u2", propertyId: "p1", propertyName: "House" },
  ],
};
const empty = { properties: [], units: [], tenancies: [], tickets: [], meters: [] };

const line = (side: string, over: Record<string, unknown> = {}) => ({ side, amount: { amount: "50.00", currency: "INR" }, account_label: "Bank", category: null, ...over });
const entries = {
  results: [
    { id: "e1", date: "2026-12-01", description: "Rent in", state: "posted", lines: [line("D")] },
    { id: "e2", date: null, description: "Undated", state: "posted", lines: [line("D")] },
    { id: "e3", date: "2026-12-02", description: "Draft", state: "draft", lines: [line("D")] },
    { id: "e4", date: "2026-12-02", description: "Out", state: "posted", lines: [line("C")] },
  ],
};

beforeEach(() => {
  loadPortfolio.mockReset().mockResolvedValue(portfolio);
  serverGet.mockReset().mockResolvedValue(entries);
});

describe("property screens", () => {
  it("say when the properties cannot be read", async () => {
    loadPortfolio.mockResolvedValue(null);
    render(await PropertyOverview());
    expect(screen.getByText("Couldn't load your properties")).toBeInTheDocument();
  });

  it("overview lists what needs you", async () => {
    render(await PropertyOverview());
    expect(screen.getByText(/agreement ends/)).toBeInTheDocument();
    expect(screen.getByText("Repair: Leak")).toBeInTheDocument();
  });

  it("list tenants, deposits, repairs and bills", async () => {
    for (const make of [TenantsScreen, DepositsScreen, RepairsScreen, TenantBillsScreen, PropertyCardsList]) {
      const view = render(await make());
      view.unmount();
    }
    render(await TenantsScreen());
    expect(screen.getByText("House, Loft")).toBeInTheDocument();
    expect(screen.getAllByText("Open ended").length).toBeGreaterThan(0);
  });

  it("rent offers only posted money in", async () => {
    render(await RentScreen());
    expect(screen.getByText(/Rent in/)).toHaveTextContent("No date · Undated");
    expect(screen.queryByText(/Draft ·/)).not.toBeInTheDocument();
  });

  it("utilities name what each meter serves", async () => {
    render(await UtilitiesScreen());
    expect(screen.getByText("Whole property")).toBeInTheDocument();
    expect(screen.getAllByText("A unit").length).toBeGreaterThan(0);
    expect(screen.getByText(/floors Ground:Tenant t1,A unit:null,First:null/)).toBeInTheDocument();
  });

  it("cope with nothing at all", async () => {
    loadPortfolio.mockResolvedValue(empty);
    serverGet.mockResolvedValue(null);
    for (const make of [PropertyOverview, TenantsScreen, RentScreen, DepositsScreen, UtilitiesScreen, TenantBillsScreen, RepairsScreen, PropertyCardsList]) {
      const view = render(await make());
      view.unmount();
    }
  });
});
