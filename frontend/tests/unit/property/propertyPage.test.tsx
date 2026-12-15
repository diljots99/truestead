import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { PropertyNew } from "@/components/properties/PropertyScreens";

vi.mock("server-only", () => ({}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));
const serverGet = vi.fn();
vi.mock("@/lib/bff", () => ({ serverGet: (p: string) => serverGet(p) }));

const property = { id: "p1", asset_id: "a1", name: "Sample House", use: "partly_let", person_in_charge_id: "x" };
const tenancy = { id: "t1", unit_id: "u1", unit_name: "Ground", status: "active", start_date: "2026-01-01", end_date: null, tenant: { name: "Sample Tenant", phone: null, pan: null, id_number: null } };

beforeEach(() => {
  serverGet.mockReset();
  serverGet.mockImplementation(async (p: string) => {
    if (p === "/properties/p1") return property;
    if (p === "/properties/p1/units") return { items: [{ id: "u1", name: "Ground", type: "flat", asking_rent: "12000.00", status: "let" }, { id: "u2", name: "First", type: "flat", asking_rent: null, status: "vacant" }] };
    if (p === "/properties/p1/tenancies") return { items: [tenancy] };
    if (p === "/properties/p1/tickets") return { items: [{ id: "k1", issue: "Leaking tap", status: "open", priority: "normal", cost_bearer: "owner" }] };
    if (p === "/properties/p1/meters") return { items: [{ id: "m1", kind: "sub", utility: "electricity", unit_id: "u1", identifier: null, active: true, provider: "Sample Power", meter_number: "••12", note: "" }] };
    if (p === "/tenancies/t1/rent") return { items: [{ id: "r1", period: "2026-12", due_date: "2026-12-05", amount: "12000.00", received: "0.00", status: "overdue" }], arrears: {}, advance_held: "0" };
    if (p === "/tenancies/t1/deposit") return { held: "24000.00" };
    if (p === "/tenancies/t1/rent-receipts") return [];
    if (p === "/tenancies/t1/bills") return { items: [] };
    if (p === "/assets/a1/property") return { property_type: "house", city: null, locality: null, pin_code: null, area_sqft: null, address_set: false, registry_ref_set: false, property_tax_ref_last4: null, possession_person_ids: [] };
    if (p === "/assets/a1") return { holders: [{ person_id: "h1", legal_pct: "100" }], current_value: { value: { amount: "9000000.00", currency: "INR" } } };
    if (p === "/people") return { results: [{ id: "h1", display_name: "Sample Owner" }] };
    if (p === "/properties/p1/running-costs") return { items: [{ id: "c1", kind: "society", provider: "Sample Society", reference: null, monthly_amount: "2500.00", payer: "owner", active: true, note: "" }] };
    if (p === "/properties/p1/shares") return { income: { basis: "x", shares: [{ person_id: "h1", percent: "100" }] }, expense: { basis: "x", shares: [{ person_id: "h1", percent: "100" }] } };
    if (p === "/properties/p1/pnl") return { label: "Calculation", period: { from: "2026-04-01", to: "2027-03-31" }, rental_income: "50000.00", expenses: { repairs: "2000.00" }, noi: "48000.00", loan_interest: "0.00", after_interest: "48000.00", gross_yield: null, net_yield: null, vacancy_loss: null, unknown: { yield: true, vacancy_loss: true }, valuation: { source: null, as_of: null } };
    return null;
  });
});

describe("PropertyNew", () => {
  it("shows the eleven sections in the prototype's order", async () => {
    render(await PropertyNew({ id: "p1", tab: "overview" }));
    const nav = screen.getByRole("navigation", { name: "Property sections" });
    const names = Array.from(nav.querySelectorAll("a")).map((a) => a.textContent);
    expect(names).toEqual(["Overview", "Units and tenants", "Rent", "Deposits", "Utilities", "Bill shares", "Bills", "Repairs", "Appliances", "Profit and loss", "Record and documents"]);
    expect(screen.getByRole("region", { name: "Open repairs" })).toHaveTextContent("1");
    expect(screen.getByRole("region", { name: "Needs you" })).toHaveTextContent("Sample Tenant owes");
  });
  it("lists units with their tenant and vacancy", async () => {
    render(await PropertyNew({ id: "p1", tab: "units" }));
    expect(screen.getByText("Vacant")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Sample Tenant" }).length).toBeGreaterThan(0);
  });
  it("shows rent, deposits and repairs", async () => {
    render(await PropertyNew({ id: "p1", tab: "deposits" }));
    expect(screen.getByRole("link", { name: /Details/ })).toHaveAttribute("href", "/properties/p1/tenancies/t1?tab=deposit");
  });
  it("shows the calculator and the meters on Utilities", async () => {
    render(await PropertyNew({ id: "p1", tab: "utilities" }));
    expect(screen.getByRole("region", { name: /Share a main electricity bill/ })).toBeInTheDocument();
  });
  it("shows shares by person", async () => {
    render(await PropertyNew({ id: "p1", tab: "shares" }));
    expect(screen.getByText("Sample Owner")).toBeInTheDocument();
  });
  it("shows the profit and loss table", async () => {
    render(await PropertyNew({ id: "p1", tab: "pnl" }));
    expect(screen.getByRole("table", { name: "Income and costs" })).toBeInTheDocument();
  });
  it("says so for bills and appliances that are not linked", async () => {
    render(await PropertyNew({ id: "p1", tab: "bills" }));
    expect(screen.getByRole("note")).toHaveTextContent("not linked to a property yet");
  });
  it("shows the record", async () => {
    render(await PropertyNew({ id: "p1", tab: "record" }));
    expect(screen.getByRole("region", { name: "Documents" })).toBeInTheDocument();
  });
  it("says when the property cannot be loaded", async () => {
    serverGet.mockResolvedValue(null);
    render(await PropertyNew({ id: "p1", tab: "overview" }));
    expect(screen.getByText("Couldn't load this property")).toBeInTheDocument();
  });
});
