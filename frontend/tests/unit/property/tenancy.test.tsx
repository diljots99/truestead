import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MoveOutSettlement } from "@/components/properties/MoveOutSettlement";
import { TenancyNew, TenantBillView } from "@/components/properties/TenancyScreens";
import { BillButtons } from "@/components/properties/TenantBillActions";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
const serverGet = vi.fn();
vi.mock("@/lib/bff", () => ({ serverGet: (p: string) => serverGet(p) }));

const tenancy = {
  id: "t1",
  unit_id: "u1",
  unit_name: "Ground floor",
  status: "active",
  start_date: "2026-01-01",
  end_date: null,
  tenant: { name: "Sample Tenant", phone: "9000000000", pan: null, id_number: null },
};
const rent = {
  items: [
    { id: "r1", period: "2026-01-01", due_date: "2026-01-05", amount: "10000.00", received: "4000.00", status: "partly_received" },
    { id: "r2", period: "2026-02-01", due_date: "2026-02-05", amount: "10000.00", received: "10000.00", status: "received" },
  ],
  arrears: {},
  advance_held: "500.00",
};
const bill = { id: "b1", number: "TB-1", status: "draft", period: "2026-02-01", total: "10500.00", lines: [{ kind: "rent", amount: "10000.00", description: "Rent", computation: null }, { kind: "utility", amount: "500.00", description: "Electricity" }] };

function feed() {
  serverGet.mockImplementation(async (path: string) => {
    if (path === "/tenancies/t1") return tenancy;
    if (path === "/tenancies/t1/rent") return rent;
    if (path === "/tenancies/t1/deposit") return { held: "20000.00" };
    if (path === "/tenancies/t1/bills") return { items: [bill] };
    if (path === "/tenancies/t1/rent-receipts") return [{ document_id: "d1", number: "RR-1", from: "2026-01-01", to: "2026-02-28", amount: "14000.00" }];
    if (path === "/properties/p1/tickets") return { items: [{ id: "k1", issue: "Leaking tap", status: "open", priority: "normal", cost_bearer: "owner" }] };
    return null;
  });
}

beforeEach(() => {
  refresh.mockClear();
  feed();
});

describe("TenancyNew", () => {
  it("shows the five sections and the summary figures", async () => {
    render(await TenancyNew({ propertyId: "p1", tenancyId: "t1", tab: "summary" }));
    const nav = screen.getByRole("navigation", { name: "Tenancy sections" });
    for (const name of ["Summary", "Rent ledger", "Tenant bills", "Deposit and move-out", "What the tenant sees"]) {
      expect(nav).toHaveTextContent(name);
    }
    expect(screen.getByRole("region", { name: "Advance rent held" })).toBeInTheDocument();
    expect(screen.getByText("Leaking tap")).toBeInTheDocument();
  });

  it("lists the rent ledger with its receipts", async () => {
    render(await TenancyNew({ propertyId: "p1", tenancyId: "t1", tab: "rent" }));
    expect(screen.getByRole("table", { name: "Each charge and what has been received" })).toBeInTheDocument();
    expect(screen.getByText("RR-1")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /receipt RR-1/ })).toHaveAttribute("href", "/documents/d1");
  });

  it("lists tenant bills with a way to make a new one", async () => {
    render(await TenancyNew({ propertyId: "p1", tenancyId: "t1", tab: "bills" }));
    expect(screen.getByText("TB-1")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New bill for this tenant" })).toBeInTheDocument();
  });

  it("shows the deposit held and the move-out card", async () => {
    render(await TenancyNew({ propertyId: "p1", tenancyId: "t1", tab: "deposit" }));
    expect(screen.getByRole("region", { name: "Held now" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Move-out and settlement" })).toBeInTheDocument();
  });

  it("previews what the tenant sees and says the sign-in is not there yet", async () => {
    render(await TenancyNew({ propertyId: "p1", tenancyId: "t1", tab: "tenantview" }));
    expect(screen.getByText(/page a tenant opens/)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "You owe" })).toBeInTheDocument();
  });
});

describe("TenantBillView", () => {
  it("shows lines, the total and the actions", async () => {
    render(await TenantBillView({ propertyId: "p1", tenancyId: "t1", billId: "b1" }));
    expect(screen.getByRole("heading", { name: /bill for Sample Tenant/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Issue to tenant" })).toBeInTheDocument();
  });
  it("says so when the bill is not there", async () => {
    render(await TenantBillView({ propertyId: "p1", tenancyId: "t1", billId: "nope" }));
    expect(screen.getByRole("heading", { name: "Bill not found" })).toBeInTheDocument();
  });
});

describe("BillButtons", () => {
  it("issues a draft", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({}) });
    vi.stubGlobal("fetch", fetchMock);
    render(<BillButtons billId="b1" status="draft" />);
    fireEvent.click(screen.getByRole("button", { name: "Issue to tenant" }));
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/bills/b1/issue");
  });
  it("needs a reason to void", () => {
    render(<BillButtons billId="b1" status="issued" />);
    fireEvent.click(screen.getByRole("button", { name: "Void this bill" }));
    expect(screen.getByRole("button", { name: "Yes, void it" })).toBeDisabled();
  });
});

describe("MoveOutSettlement", () => {
  it("refunds the deposit less deductions and shows any shortfall", () => {
    render(<MoveOutSettlement tenancyId="t1" held="20000.00" owed="0" />);
    fireEvent.click(screen.getByRole("button", { name: "Add a deduction" }));
    fireEvent.change(screen.getByLabelText("Deduction for"), { target: { value: "Painting" } });
    fireEvent.change(screen.getByLabelText("Deduction amount (₹)"), { target: { value: "25000" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(screen.getAllByText("Painting").length).toBeGreaterThan(0);
    // 25,000 deducted from 20,000 held: 20,000 applied, nothing refunded, 5,000 still owed
    const kv = screen.getByText("Still owed by tenant").nextElementSibling!;
    expect(kv.textContent).toContain("5,000");
    expect(screen.getByText("To refund").nextElementSibling!.textContent).toMatch(/0\.00/);
  });
  it("offers to deduct what is owed only when something is owed", () => {
    const { rerender } = render(<MoveOutSettlement tenancyId="t1" held="100.00" owed="0" />);
    expect(screen.queryByRole("button", { name: "Deduct what is owed" })).toBeNull();
    rerender(<MoveOutSettlement tenancyId="t1" held="100.00" owed="60.00" />);
    fireEvent.click(screen.getByRole("button", { name: "Deduct what is owed" }));
    expect(screen.getAllByText("Rent and charges owed").length).toBeGreaterThan(0);
  });
});
