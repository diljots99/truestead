import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Decimal from "decimal.js";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
const serverGet = vi.fn();
vi.mock("@/lib/bff", () => ({ serverGet: (p: string) => serverGet(p) }));
vi.mock("server-only", () => ({}));
const f05 = vi.fn();
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...args: unknown[]) => f05(...args),
}));
vi.mock("@/components/properties/LateFeeForm", () => ({ LateFeeForm: () => <p>late fee</p> }));
vi.mock("@/components/properties/ReceiptForm", () => ({ ReceiptForm: () => <p>receipt form</p> }));

import { AddStaffOrVendor } from "@/components/properties/AddStaffOrVendor";
import { DepositPanel } from "@/components/properties/DepositPanel";
import { MatchCredit } from "@/components/properties/MatchCredit";
import { RecordRepair, TicketButton } from "@/components/properties/RepairActions";
import { SharedBillCalculator, splitEven } from "@/components/properties/SharedBillCalculator";
import { StaffScreen } from "@/components/properties/StaffScreen";
import { TenancyNew, TenantBillView, billTone, billWords, rentChip } from "@/components/properties/TenancyScreens";
import { BillButtons, NewTenantBill } from "@/components/properties/TenantBillActions";
import { UtilitiesPanel } from "@/components/properties/UtilitiesPanel";

const ok = (data: unknown = {}) => ({ ok: true, data });
const bad = (message = "No") => ({ ok: false, message });
const fill = (label: RegExp | string, value: string, scope: Pick<typeof screen, "getByLabelText"> = screen) =>
  fireEvent.change(scope.getByLabelText(label), { target: { value } });
const form = (name: string | RegExp) => screen.getByRole("form", { name });

beforeEach(() => {
  f05.mockReset();
  refresh.mockReset();
  serverGet.mockReset();
});

describe("AddStaffOrVendor", () => {
  it("adds staff and vendors", async () => {
    const user = userEvent.setup();
    f05.mockResolvedValueOnce(bad()).mockResolvedValue(ok());
    render(<AddStaffOrVendor />);
    fill(/^Name/, "Asha");
    fireEvent.submit(form("Add staff or a vendor"));
    expect(await screen.findByText("No")).toBeInTheDocument();
    fill(/^Name/, "Asha");
    fireEvent.submit(form("Add staff or a vendor"));
    expect(await screen.findByText("Added.")).toBeInTheDocument();
    expect(f05.mock.calls[1][2]).toMatchObject({ pay_amount: "0" });
    await user.selectOptions(screen.getByLabelText("Role"), "Vendor");
    fireEvent.submit(form("Add staff or a vendor"));
    await waitFor(() => expect(f05.mock.calls.at(-1)?.[2]).toMatchObject({ services: [] }));
    fill(/What they do/, "Plumbing");
    fireEvent.submit(form("Add staff or a vendor"));
    await waitFor(() => expect(f05.mock.calls.at(-1)?.[2]).toMatchObject({ services: ["Plumbing"] }));
  });
});

describe("StaffScreen", () => {
  it("lists people, words their state, or says it cannot", async () => {
    serverGet.mockImplementation(async (p: string) =>
      p === "/staff"
        ? { items: [{ id: "1", name: "A", role: "Cleaner", status: "active", pay_amount: "1" }, { id: "2", name: "B", role: "Gardener", status: "inactive", pay_amount: "1" }, { id: "3", name: "C", role: "Cook", status: "paused", pay_amount: "1" }] }
        : { items: [{ id: "v", name: "V", services: ["x", "y"] }, { id: "w", name: "W", services: [] }] },
    );
    const view = render(await StaffScreen());
    expect(screen.getByText("Not active")).toBeInTheDocument();
    expect(screen.getByText("paused")).toBeInTheDocument();
    expect(screen.getByText("x, y")).toBeInTheDocument();
    view.unmount();
    serverGet.mockResolvedValue(null);
    render(await StaffScreen());
    expect(screen.getByText("Couldn't load this list")).toBeInTheDocument();
  });
});

describe("MatchCredit", () => {
  const credits = [{ value: "e1", label: "Credit" }];
  const tenancies = [{ value: "t1", label: "Tenant" }];
  it("says what is missing", () => {
    const view = render(<MatchCredit credits={credits} tenancies={[]} />);
    expect(screen.getByText("No tenants to match to.")).toBeInTheDocument();
    view.rerender(<MatchCredit credits={[]} tenancies={tenancies} />);
    expect(screen.getByText("No recent bank credits to match.")).toBeInTheDocument();
  });
  it("matches, or says why not", async () => {
    f05.mockResolvedValueOnce(bad()).mockResolvedValue(ok());
    render(<MatchCredit credits={credits} tenancies={tenancies} />);
    fireEvent.submit(form(/Match a bank credit/));
    expect(await screen.findByText("No")).toBeInTheDocument();
    fireEvent.submit(form(/Match a bank credit/));
    expect(await screen.findByText("Matched to rent.")).toBeInTheDocument();
    expect(f05.mock.calls[0]).toEqual(["POST", "/tenancies/t1/rent-matches", { entry_id: "e1" }, expect.any(String)]);
  });
});

describe("Repairs", () => {
  it("moves a ticket on and shows why it could not", async () => {
    f05.mockResolvedValueOnce(bad()).mockResolvedValue(ok());
    const view = render(<TicketButton ticketId="k" status="open" issue="Leak" />);
    fireEvent.click(screen.getByRole("button", { name: /Approve/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No");
    fireEvent.click(screen.getByRole("button", { name: /Approve/ }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    view.rerender(<TicketButton ticketId="k" status="done" issue="Leak" />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("records a repair against one or several properties", async () => {
    f05.mockResolvedValueOnce(bad()).mockResolvedValue(ok());
    const view = render(<RecordRepair properties={[]} />);
    expect(screen.getByText("Add a property first.")).toBeInTheDocument();
    view.rerender(<RecordRepair properties={[{ value: "p1", label: "A" }]} />);
    fill(/^What is wrong/, "Tap");
    fireEvent.submit(form("Record a repair"));
    expect(await screen.findByText("No")).toBeInTheDocument();
    fireEvent.submit(form("Record a repair"));
    expect(await screen.findByText("Repair recorded.")).toBeInTheDocument();
    view.rerender(<RecordRepair properties={[{ value: "p1", label: "A" }, { value: "p2", label: "B" }]} />);
    expect(screen.getByLabelText("Property")).toBeInTheDocument();
  });
});

describe("Tenant bills", () => {
  it("makes a draft for a chosen or a given tenant", async () => {
    f05.mockResolvedValueOnce(bad()).mockResolvedValue(ok());
    const view = render(<NewTenantBill tenancies={[{ value: "t9", label: "T" }]} />);
    fireEvent.submit(form("New bill for this tenant"));
    expect(await screen.findByText("No")).toBeInTheDocument();
    expect(f05.mock.calls[0][1]).toBe("/tenancies/t9/bills");
    view.rerender(<NewTenantBill tenancyId="t1" />);
    fireEvent.submit(form("New bill for this tenant"));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    view.rerender(<NewTenantBill tenancies={[]} />);
    expect(screen.getByRole("button", { name: "New bill for this tenant" })).toBeDisabled();
  });

  it("issues a draft and voids with a reason", async () => {
    f05.mockResolvedValueOnce(bad()).mockResolvedValue(ok());
    const view = render(<BillButtons billId="b" status="draft" />);
    fireEvent.click(screen.getByRole("button", { name: "Issue to tenant" }));
    expect(await screen.findByText("No")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete draft" }));
    fireEvent.click(screen.getByRole("button", { name: "No, go back" }));
    view.rerender(<BillButtons billId="b" status="issued" />);
    fireEvent.click(screen.getByRole("button", { name: "Void this bill" }));
    fill(/^Reason/, "wrong");
    fireEvent.submit(form("Void this bill"));
    await waitFor(() => expect(screen.queryByRole("form", { name: "Void this bill" })).not.toBeInTheDocument());
    expect(f05.mock.calls.at(-1)?.[1]).toBe("/bills/b/void");
    view.rerender(<BillButtons billId="b" status="void" />);
    expect(screen.getByText(/This bill is voided/)).toBeInTheDocument();
  });

  it("words bill states", () => {
    expect([billTone("issued"), billTone("draft"), billTone("void")]).toEqual(["success", "warning", "neutral"]);
    expect([billWords("issued"), billWords("draft"), billWords("void"), billWords("odd")]).toEqual(["Issued", "Draft", "Voided", "odd"]);
    render(<>{rentChip("mystery")}</>);
  });
});

describe("DepositPanel", () => {
  it("records a deposit, a move-out with deductions, and settles", async () => {
    const user = userEvent.setup();
    f05.mockResolvedValueOnce(bad("Deposit no"))
      .mockResolvedValueOnce(ok())
      .mockResolvedValueOnce(bad("Move no"))
      .mockResolvedValueOnce(ok())
      .mockResolvedValueOnce(bad("Settle no"))
      .mockResolvedValue(ok({ refund: "1.00", shortfall: "0.00" }));
    render(<DepositPanel tenancyId="t" held="100.00" />);
    const deposit = within(form("Record a deposit"));
    fill(/^Deposit amount/, "5", deposit);
    fill(/^Received on/, "2026-12-01", deposit);
    fireEvent.submit(form("Record a deposit"));
    expect(await screen.findByText("Deposit no")).toBeInTheDocument();
    fireEvent.submit(form("Record a deposit"));
    expect(await screen.findByText("Deposit recorded.")).toBeInTheDocument();
    fill("Deduction for", "Paint");
    fill("Deduction amount", "3");
    await user.click(screen.getByRole("button", { name: "Add deduction" }));
    await user.click(screen.getByRole("button", { name: "Remove" }));
    fill("Deduction for", "Keys");
    fill("Deduction amount", "1");
    await user.click(screen.getByRole("button", { name: "Add deduction" }));
    fireEvent.submit(form("Start move-out"));
    expect(await screen.findByText("Move no")).toBeInTheDocument();
    expect(screen.getByText(/Start the move-out first/)).toBeInTheDocument();
    fireEvent.submit(form("Start move-out"));
    await waitFor(() => expect(screen.queryByText(/Start the move-out first/)).not.toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Settle the deposit" }));
    await user.click(screen.getByRole("button", { name: "No, go back" }));
    await user.click(screen.getByRole("button", { name: "Settle the deposit" }));
    await user.click(screen.getByRole("button", { name: "Yes, settle" }));
    expect(await screen.findByText("Settle no")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Settle the deposit" }));
    await user.click(screen.getByRole("button", { name: "Yes, settle" }));
    expect(await screen.findByText(/^Settled\. Refund/)).toBeInTheDocument();
  });
});

describe("UtilitiesPanel", () => {
  const meters = [
    { id: "m1", kind: "main", utility: "electricity", identifier: "A1", active: true },
    { id: "m2", kind: "sub", utility: "steam", identifier: null, active: false },
  ] as never;

  it("says when there are no meters", () => {
    render(<UtilitiesPanel propertyId="p" meters={[]} />);
    expect(screen.getByText("No meters yet.")).toBeInTheDocument();
  });

  it("adds meters and readings, then previews and keeps charges", async () => {
    const user = userEvent.setup();
    f05.mockResolvedValueOnce(bad("Meter no"))
      .mockResolvedValueOnce(ok({ id: "m" }))
      .mockResolvedValueOnce(bad("Reading no"))
      .mockResolvedValueOnce(ok({ id: "r" }))
      .mockResolvedValueOnce(bad("Run no"))
      .mockResolvedValueOnce(ok({ rate: "8", rate_source: "flat", lines: [{ unit_name: "Ground", amount: "1" }] }))
      .mockResolvedValue(ok({ rate: "9", rate_source: "main", lines: [] }));
    render(<UtilitiesPanel propertyId="p" meters={meters} />);
    expect(screen.getByText(/steam, sub meter \(not in use\)/)).toBeInTheDocument();
    fireEvent.submit(form("Add a meter"));
    expect(await screen.findByText("Meter no")).toBeInTheDocument();
    fill(/Meter id/, "Z9");
    fireEvent.submit(form("Add a meter"));
    expect(await screen.findByText("Meter added.")).toBeInTheDocument();
    const reading = form(/Add a reading for Electricity main meter/);
    fireEvent.submit(reading);
    expect(await screen.findByText("Reading no")).toBeInTheDocument();
    fireEvent.submit(reading);
    expect(await screen.findByText("Reading saved.")).toBeInTheDocument();
    fill(/^Period starts/, "2026-11-01");
    fill(/^Period ends/, "2026-11-30");
    await user.click(screen.getByRole("button", { name: "Preview" }));
    expect(await screen.findByText("Run no")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Preview" }));
    expect(await screen.findByText(/the flat rate you gave/)).toBeInTheDocument();
    fill("Flat rate per unit", "8");
    fill("Or main bill total", "100");
    fireEvent.submit(form("Work out tenant charges"));
    expect(await screen.findByText(/worked out from the main bill/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Work out and keep" }));
    expect(await screen.findByText("Charges worked out and kept.")).toBeInTheDocument();
    expect(f05.mock.calls.at(-1)?.[2]).toMatchObject({ dry_run: false, flat_rate: "8" });
  });
});

describe("SharedBillCalculator", () => {
  const floors = [{ meterId: "m1", unit: "Ground", tenant: "T" }, { meterId: "m2", unit: "First", tenant: null }];

  it("splits evenly and has nothing to split among none", () => {
    expect(splitEven(new Decimal("1"), 0)).toEqual([]);
    expect(splitEven(new Decimal("1"), 3).map(String)).toEqual(["0.34", "0.33", "0.33"]);
  });

  it("asks for a property, then checks the figures", async () => {
    const view = render(<SharedBillCalculator properties={[]} />);
    expect(screen.getByText(/Add a property with sub-meters/)).toBeInTheDocument();
    view.rerender(<SharedBillCalculator properties={[{ id: "p1", name: "A", floors }, { id: "p2", name: "B", floors: [] }]} />);
    fill(/Main bill total/, "1,000");
    fill(/only the owner pays/, "10");
    fill(/Units on the main meter/, "0");
    expect(screen.getByText(/shows no units/)).toBeInTheDocument();
    fill(/Units on the main meter/, "100");
    fill(/only the owner pays/, "2000");
    expect(screen.getByText(/between zero and the bill total/)).toBeInTheDocument();
    fill(/only the owner pays/, "0");
    fill("Ground: units used", "40");
    expect(screen.getByText("Vacant: owner pays")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Property"), "p2");
    expect(screen.getByText("This property has no sub-meters.")).toBeInTheDocument();
    view.rerender(<SharedBillCalculator properties={[{ id: "p3", name: "C", floors }]} />);
    expect(screen.queryByLabelText("Property")).not.toBeInTheDocument();
  });
});

describe("Tenancy screens", () => {
  const tenancy = { id: "t1", unit_name: null, status: "closed", start_date: "2026-01-01", end_date: "2026-02-01", tenant: { name: "Sam", phone: null, id_number: "x" } };
  const rent = (status: string, due: string, received = "0") => ({ id: status + due, period: "2026-01-01", due_date: due, amount: "10.00", received, status });
  const serve = (data: Record<string, unknown>) => serverGet.mockImplementation(async (p: string) => data[p] ?? null);
  const full = {
    "/tenancies/t1": tenancy,
    "/tenancies/t1/rent": { items: [rent("waived", "2026-01-05"), rent("expected", "2099-01-05"), rent("overdue", "2026-02-05")] },
    "/properties/p1/tickets": { items: [{ id: "k", issue: "I", priority: "low", cost_bearer: "owner", status: "approved" }] },
    "/tenancies/t1/bills": { items: [{ id: "b1", number: null, status: "void", period: "2026-01-01", total: "1", lines: [] }] },
  };

  it.each(["summary", "rent", "bills", "deposit", "tenantview", "bogus"])("draws %s for an ended tenancy", async (tab) => {
    serve(full);
    render(await TenancyNew({ propertyId: "p1", tenancyId: "t1", tab }));
    expect(screen.getByRole("heading", { level: 1, name: "Sam" })).toBeInTheDocument();
  });

  it.each(["summary", "rent", "bills", "deposit", "tenantview"])("draws %s for a current tenancy with nothing yet", async (tab) => {
    serve({ "/tenancies/t1": { ...tenancy, status: "active", end_date: null, unit_name: "Ground", tenant: { name: "Sam", phone: "9", id_number: null } }, "/tenancies/t1/rent": { items: [], advance_held: "1" } });
    render(await TenancyNew({ propertyId: "p1", tenancyId: "t1", tab }));
    expect(screen.getByRole("heading", { level: 1, name: "Sam" })).toBeInTheDocument();
  });

  it("says when the tenancy or bill is not there", async () => {
    serve({});
    const view = render(await TenancyNew({ propertyId: "p1", tenancyId: "t1", tab: "summary" }));
    expect(screen.getByText("Couldn't load this tenancy")).toBeInTheDocument();
    view.unmount();
    render(await TenantBillView({ propertyId: "p1", tenancyId: "t1", billId: "b1" }));
    expect(screen.getByText("Bill not found")).toBeInTheDocument();
  });

  it("shows a bill with no number and no lines", async () => {
    serve(full);
    render(await TenantBillView({ propertyId: "p1", tenancyId: "t1", billId: "b1" }));
    expect(screen.getByText(/Unit · Voided/)).toBeInTheDocument();
  });
});
