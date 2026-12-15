import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AddStaffOrVendor } from "@/components/properties/AddStaffOrVendor";
import { MatchCredit } from "@/components/properties/MatchCredit";
import { RentScreen, TenantBillsScreen } from "@/components/properties/PortfolioScreens";
import { SharedBillCalculator, splitEven } from "@/components/properties/SharedBillCalculator";
import { StaffScreen } from "@/components/properties/StaffScreen";
import Decimal from "decimal.js";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
const serverGet = vi.fn();
vi.mock("@/lib/bff", () => ({ serverGet: (p: string) => serverGet(p) }));
vi.mock("server-only", () => ({}));
const loadPortfolio = vi.fn();
vi.mock("@/lib/propertyPortfolio", async (orig) => ({ ...(await orig<object>()), loadPortfolio: () => loadPortfolio() }));

const tenancy = {
  id: "t1", unit_id: "u1", unit_name: "Ground", status: "active", start_date: "2026-01-01", end_date: null,
  tenant: { name: "Sample Tenant", phone: null, pan: null, id_number: null },
  propertyId: "p1", propertyName: "Sample House",
  rent: [{ id: "r1", period: "2026-12", due_date: "2026-12-05", amount: "10000.00", received: "10000.00", status: "received" }],
  arrears: null, deposit: "20000.00", advance: "750.00",
  receipts: [{ document_id: "d1", number: "RR-1", from: "2026-11-01", to: "2026-12-31", amount: "20000.00" }],
  bills: [{ id: "b1", number: "TB-1", status: "issued", period: "2026-12-01", total: "10500.00", lines: [] }],
};
const portfolio = {
  properties: [{ id: "p1", asset_id: "a1", name: "Sample House", use: "let_out", person_in_charge_id: "x" }],
  units: [{ id: "u1", name: "Ground", type: "flat", asking_rent: null, status: "x", propertyId: "p1", propertyName: "Sample House" }],
  tenancies: [tenancy], tickets: [], meters: [],
};

beforeEach(() => {
  refresh.mockClear();
  serverGet.mockResolvedValue({ results: [] });
  loadPortfolio.mockResolvedValue(portfolio);
});

describe("Rent collection", () => {
  it("shows advance held, receipts and the match-a-credit card", async () => {
    render(await RentScreen());
    expect(screen.getByRole("region", { name: "Advance held" })).toHaveTextContent("750");
    expect(screen.getAllByText(/RR-1/).length).toBeGreaterThan(0);
    expect(screen.getByRole("region", { name: "Match a bank credit to rent" })).toBeInTheDocument();
  });
});

describe("Tenant bills", () => {
  it("lists real bills and offers a new one", async () => {
    render(await TenantBillsScreen());
    expect(screen.getByRole("link", { name: "TB-1" })).toHaveAttribute("href", "/properties/p1/tenancies/t1/bills/b1");
    expect(screen.getByRole("button", { name: "New bill for this tenant" })).toBeInTheDocument();
  });
});

describe("splitEven", () => {
  it("adds up exactly", () => {
    const parts = splitEven(new Decimal("100.00"), 3);
    expect(parts.map(String)).toEqual(["33.34", "33.33", "33.33"]);
    expect(splitEven(new Decimal(0), 0)).toEqual([]);
  });
});

describe("SharedBillCalculator", () => {
  const props = [{ id: "p1", name: "Sample House", floors: [{ meterId: "m1", unit: "First floor", tenant: "Sample Tenant" }, { meterId: "m2", unit: "Second floor", tenant: null }] }];
  it("works out the rate and each floor's total", () => {
    render(<SharedBillCalculator properties={props} />);
    fireEvent.change(screen.getByLabelText("Main bill total (₹)"), { target: { value: "3780" } });
    fireEvent.change(screen.getByLabelText("Charges only the owner pays (₹)"), { target: { value: "420" } });
    fireEvent.change(screen.getByLabelText("Units on the main meter"), { target: { value: "280" } });
    fireEvent.change(screen.getByLabelText("First floor: units used"), { target: { value: "100" } });
    fireEvent.change(screen.getByLabelText("Second floor: units used"), { target: { value: "50" } });
    expect(screen.getByText(/12\.0000 a unit/)).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "Preview of what each floor pays" });
    // 130 common units * 12 = 1,560 all to the one let floor; own 1,200
    expect(within(table).getByText("Vacant: owner pays")).toBeInTheDocument();
    expect(table.textContent).toContain("2,760.00");
  });
  it("refuses a main meter with no units", () => {
    render(<SharedBillCalculator properties={props} />);
    fireEvent.change(screen.getByLabelText("Main bill total (₹)"), { target: { value: "100" } });
    fireEvent.change(screen.getByLabelText("Units on the main meter"), { target: { value: "0" } });
    expect(screen.getByText(/no units, so no rate/)).toBeInTheDocument();
  });
  it("says what to do when no property has sub-meters", () => {
    render(<SharedBillCalculator properties={[]} />);
    expect(screen.getByText(/sub-meters on its Utilities page/)).toBeInTheDocument();
  });
});

describe("MatchCredit", () => {
  it("matches the chosen credit to the chosen tenant", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 201, json: async () => ({ allocations: 1 }) });
    vi.stubGlobal("fetch", fetchMock);
    render(<MatchCredit credits={[{ value: "e1", label: "Rent in" }]} tenancies={[{ value: "t1", label: "Sample Tenant" }]} />);
    fireEvent.click(screen.getByRole("button", { name: "Match" }));
    expect(await screen.findByText("Matched to rent.")).toBeInTheDocument();
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/tenancies/t1/rent-matches");
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ entry_id: "e1" });
  });
  it("says when there is nothing to match", () => {
    render(<MatchCredit credits={[]} tenancies={[{ value: "t1", label: "x" }]} />);
    expect(screen.getByText("No recent bank credits to match.")).toBeInTheDocument();
  });
});

describe("Staff and vendors", () => {
  it("lists staff then vendors in one table", async () => {
    serverGet.mockImplementation(async (p: string) =>
      p === "/staff" ? { items: [{ id: "s1", name: "Sample Caretaker", role: "Caretaker", status: "active", pay_amount: "4000.00" }] } : { items: [{ id: "v1", name: "Sample Plumbing", services: ["Plumbing"] }] },
    );
    render(await StaffScreen());
    expect(screen.getByText("Sample Caretaker")).toBeInTheDocument();
    expect(screen.getByText("Sample Plumbing")).toBeInTheDocument();
    expect(screen.getByText("On job")).toBeInTheDocument();
  });
  it("adds a vendor through /vendors and staff through /staff", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 201, json: async () => ({}) });
    vi.stubGlobal("fetch", fetchMock);
    render(<AddStaffOrVendor />);
    fireEvent.change(screen.getByLabelText(/^Name/), { target: { value: "Sample Cleaner" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/staff");
    await screen.findByText("Added.");
    fireEvent.change(screen.getByLabelText("Role"), { target: { value: "Vendor" } });
    fireEvent.change(screen.getByLabelText(/^Name/), { target: { value: "Sample Plumbing" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/vendors");
  });
});

describe("Repairs", () => {
  it("moves a repair one step on", async () => {
    const { TicketButton } = await import("@/components/properties/RepairActions");
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({}) });
    vi.stubGlobal("fetch", fetchMock);
    render(<TicketButton ticketId="k1" status="approved" issue="Leaking tap" />);
    fireEvent.click(screen.getByRole("button", { name: /Start/ }));
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/tickets/k1/transition");
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ to: "in_progress" });
  });
  it("offers nothing for a finished repair", async () => {
    const { TicketButton } = await import("@/components/properties/RepairActions");
    const { container } = render(<TicketButton ticketId="k1" status="done" issue="x" />);
    expect(container).toBeEmptyDOMElement();
  });
  it("records a repair against the property", async () => {
    const { RecordRepair } = await import("@/components/properties/RepairActions");
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 201, json: async () => ({}) });
    vi.stubGlobal("fetch", fetchMock);
    render(<RecordRepair properties={[{ value: "p1", label: "Sample House" }]} />);
    fireEvent.change(screen.getByLabelText(/^What is wrong/), { target: { value: "Leaking tap" } });
    fireEvent.click(screen.getByRole("button", { name: "Record a repair" }));
    expect(await screen.findByText("Repair recorded.")).toBeInTheDocument();
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/properties/p1/tickets");
  });
});
