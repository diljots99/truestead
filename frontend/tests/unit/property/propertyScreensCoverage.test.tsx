import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));
const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
const serverGet = vi.fn();
vi.mock("@/lib/bff", () => ({ serverGet: (p: string) => serverGet(p) }));
const f05 = vi.fn();
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...args: unknown[]) => f05(...args),
}));
vi.mock("@/components/properties/RepairActions", () => ({
  RecordRepair: () => <p>record repair</p>,
  TicketButton: () => <button>ticket</button>,
}));
vi.mock("@/components/properties/PropertyRecord", () => ({
  PropertyRecord: ({ possession, costs }: { possession: string[]; costs: unknown[] }) => (
    <p>
      record {possession.join(",")} {costs.length}
    </p>
  ),
}));
vi.mock("@/components/properties/UtilitiesPanel", () => ({ UtilitiesPanel: () => <p>utilities panel</p> }));
vi.mock("@/components/properties/SharedBillCalculator", () => ({
  SharedBillCalculator: ({ properties }: { properties: unknown[] }) => <p>calculator {properties.length}</p>,
}));

import { MoveOutSettlement, RecordDeposit } from "@/components/properties/MoveOutSettlement";
import { PropertyNew, PROPERTY_TABS } from "@/components/properties/PropertyScreens";

const property = { id: "p1", asset_id: "a1", name: "Sample House", use: "partly_let" };
const tenancy = (id: string, over: object = {}) => ({ id, unit_id: "u1", unit_name: null, status: "active", start_date: "2026-01-01", end_date: null, tenant: { name: `Tenant ${id}` }, ...over });
type Data = Record<string, unknown>;

function serve(data: Data) {
  serverGet.mockImplementation(async (p: string) => (p in data ? data[p] : null));
}

const rich: Data = {
  "/properties/p1": property,
  "/property-portfolio?property_id=p1": {
    properties: [property],
    scopes: [
      {
        property_id: "p1",
        units: [{ id: "u1", name: "Ground", type: "flat", asking_rent: "1.00" }, { id: "u2", name: "First", type: "flat", asking_rent: null }],
        tenancies: [
          {
            ...tenancy("t1"),
            rent: { items: [{ id: "r1", period: "2026-12", due_date: "2026-12-05", amount: "5.00", received: "0.00", status: "overdue" }], arrears: {}, advance_held: "0.00" },
            deposit: { held: "2.00" },
            receipts: [{ document_id: "d", number: "RR-1", from: "2026-11-01", to: "2026-11-30", amount: "1.00" }],
            bills: [],
          },
          { ...tenancy("t2", { status: "closed", end_date: "2026-02-01", unit_id: "gone" }), rent: { items: [], arrears: {} }, deposit: { held: "0.00" }, receipts: [], bills: [] },
          { ...tenancy("t3", { status: "notice", unit_name: "Loft", unit_id: "u9" }), rent: { items: [], arrears: {} }, deposit: { held: "0.00" }, receipts: [], bills: [] },
        ],
        tickets: [{ id: "k1", issue: "Leak", status: "open", priority: "n", cost_bearer: "tenant" }, { id: "k2", issue: "Paint", status: "done", priority: "n", cost_bearer: "owner" }, { id: "k3", issue: "Door", status: "cancelled", priority: "n", cost_bearer: "owner" }, { id: "k4", issue: "Fan", status: "in_progress", priority: "n", cost_bearer: "owner" }],
        meters: [{ id: "m1", kind: "sub", utility: "electricity", unit_id: "u1", meter_number: "M1", provider: "P" }, { id: "m2", kind: "main", utility: "water", unit_id: null, meter_number: null, identifier: "W9", provider: null }, { id: "m3", kind: "sub", utility: "gas", unit_id: "nope", meter_number: null, identifier: null, provider: null }],
      },
    ],
  },
  "/assets/a1/property": { property_type: "house", possession_person_ids: ["h1", "x"] },
  "/assets/a1": { holders: [{ person_id: "h1", legal_pct: "50" }], current_value: { value: { amount: "9.00", currency: "INR" } } },
  "/people": { results: [{ id: "h1", display_name: "Sample Owner" }] },
  "/properties/p1/running-costs": { items: [{ id: "c1", kind: "society", provider: "S", monthly_amount: "1.00" }] },
  "/properties/p1/shares": { income: { shares: [{ person_id: "h2", percent: "100" }] }, expense: { shares: [{ person_id: "h1", percent: "50" }] } },
  "/properties/p1/pnl": { period: { from: "2026-04-01", to: "2027-03-31" }, rental_income: "1.00", expenses: { minor_repairs: "1.00" }, noi: "0.00", loan_interest: "0.00", after_interest: "0.00", gross_yield: null },
};
const sparse: Data = { "/properties/p1": property };

beforeEach(() => {
  serverGet.mockReset();
  f05.mockReset();
  refresh.mockReset();
});

describe("PropertyNew", () => {
  it.each(PROPERTY_TABS.map((t) => t.id))("draws the %s section with a full record", async (tab) => {
    serve(rich);
    render(await PropertyNew({ id: "p1", tab }));
    expect(screen.getByRole("heading", { level: 1, name: "Sample House" })).toBeInTheDocument();
  });

  it.each([...PROPERTY_TABS.map((t) => t.id), "bogus"])("draws the %s section with nothing recorded", async (tab) => {
    serve(sparse);
    render(await PropertyNew({ id: "p1", tab }));
    expect(screen.getByRole("heading", { level: 1, name: "Sample House" })).toBeInTheDocument();
  });
});

describe("RecordDeposit", () => {
  it("says when saving fails or works", async () => {
    const user = userEvent.setup();
    f05.mockResolvedValueOnce({ ok: false, message: "No" }).mockResolvedValue({ ok: true });
    render(<RecordDeposit tenancyId="t1" />);
    const form = screen.getByRole("form", { name: "Record more deposit" });
    fireEvent.submit(form);
    expect(await screen.findByText("No")).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Deposit amount/), "10");
    fireEvent.submit(form);
    expect(await screen.findByText("Deposit recorded.")).toBeInTheDocument();
    expect(refresh).toHaveBeenCalledTimes(1);
  });
});

describe("MoveOutSettlement", () => {
  const addDeduction = async (user: ReturnType<typeof userEvent.setup>, what: string, amount: string) => {
    await user.click(screen.getByRole("button", { name: "Add a deduction" }));
    await user.type(screen.getByLabelText("Deduction for"), what);
    await user.type(screen.getByLabelText(/Deduction amount/), amount);
  };

  it("adds, removes and cancels deductions", async () => {
    const user = userEvent.setup();
    render(<MoveOutSettlement tenancyId="t1" held="100.00" owed="0.00" />);
    expect(screen.queryByRole("button", { name: "Deduct what is owed" })).not.toBeInTheDocument();
    await addDeduction(user, "Paint", "0");
    fireEvent.submit(screen.getByRole("form", { name: "Add a deduction" }));
    expect(screen.getByText("No deductions yet.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await user.click(screen.getByRole("button", { name: "Add a deduction" }));
    await user.clear(screen.getByLabelText("Deduction for"));
    await user.clear(screen.getByLabelText(/Deduction amount/));
    await user.type(screen.getByLabelText("Deduction for"), "Paint");
    await user.type(screen.getByLabelText(/Deduction amount/), "150");
    await user.click(screen.getByRole("button", { name: "Add" }));
    expect(screen.getAllByText("Paint")[0]).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Remove\s*Paint$/ }));
    expect(screen.getByText("No deductions yet.")).toBeInTheDocument();
  });

  it("deducts what is owed and settles, reporting each failure", async () => {
    const user = userEvent.setup();
    f05.mockResolvedValueOnce({ ok: false, message: "Cannot move out" })
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce({ ok: false, message: "Cannot settle" })
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValue({ ok: true, data: { refund: "1", shortfall: "0" } });
    render(<MoveOutSettlement tenancyId="t1" held="100.00" owed="25.00" />);
    await user.click(screen.getByRole("button", { name: "Deduct what is owed" }));
    expect(screen.getAllByText("Rent and charges owed")[0]).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Moved out on"), { target: { value: "2026-12-01" } });
    fireEvent.change(screen.getByLabelText("Inspection notes"), { target: { value: "ok" } });
    const confirm = async () => {
      await user.click(screen.getByRole("button", { name: "Confirm move-out" }));
      await user.click(screen.getByRole("button", { name: "Yes, settle" }));
    };
    await user.click(screen.getByRole("button", { name: "Confirm move-out" }));
    await user.click(screen.getByRole("button", { name: "No, go back" }));
    await confirm();
    expect(await screen.findByText("Cannot move out")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Yes, settle" }));
    expect(await screen.findByText("Cannot settle")).toBeInTheDocument();
    await confirm();
    expect(await screen.findByText("Settled. Refund 1.00, shortfall 0.00.")).toBeInTheDocument();
    await waitFor(() => expect(refresh).toHaveBeenCalled());
  });
});
