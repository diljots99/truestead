import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const toast = vi.fn();
const POST = vi.fn();
const f05 = vi.fn();
const serverGet = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh }) }));
vi.mock("@/components/ui/Toast", () => ({ useOptionalToast: () => ({ toast }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...a: unknown[]) => POST(...a) },
}));
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...a: unknown[]) => f05(...a),
}));
vi.mock("@/lib/bff", () => ({ serverApi: vi.fn(), serverGet: (p: string) => serverGet(p) }));
vi.mock("server-only", () => ({}));
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => undefined }) }));

import { AllCaughtUp } from "@/components/triage/AllCaughtUp";
import { MissingStatements } from "@/components/triage/MissingStatements";
import { PayeeLink } from "@/components/triage/PayeeLink";
import { ReviewPane } from "@/components/triage/ReviewPane";
import { ReviewQueue } from "@/components/triage/ReviewQueue";
import { TransferCards } from "@/components/triage/TransferCards";

const money = (amount: string) => ({ amount, currency: "INR" });
beforeEach(() => {
  [refresh, toast, POST, f05, serverGet].forEach((m) => m.mockReset());
  POST.mockResolvedValue({ error: undefined });
  f05.mockResolvedValue({ ok: true, data: { payee_id: null, payee_name: null } });
});

const side = (nickname: string) => ({
  entry_id: nickname,
  account: { id: nickname, nickname, type: "savings", last4: null },
  entry_date: "2026-11-05",
  amount: money("10000.00"),
});
const proposal = { id: "p1", outflow: side("Salary"), inflow: side("Savings"), reasons: [{ code: "same_amount" }] };

describe("transfer cards", () => {
  it("says when nothing is waiting", () => {
    render(<TransferCards proposals={[]} canEdit />);
    expect(screen.getByText("No transfers waiting.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to home" })).toHaveAttribute("href", "/");
  });
  it("hides the buttons from someone who cannot edit", () => {
    render(<TransferCards proposals={[proposal] as never} canEdit={false} />);
    expect(screen.queryByRole("button")).toBeNull();
    render(<AllCaughtUp>Done.</AllCaughtUp>);
    expect(screen.getByText("Done.")).toBeInTheDocument();
  });
  it("confirms, keeps separate and reports a failure", async () => {
    const user = userEvent.setup();
    render(<TransferCards proposals={[proposal] as never} canEdit />);
    await user.click(screen.getByRole("button", { name: "Yes, it's a transfer" }));
    expect(POST.mock.calls[0][0]).toBe("/transfer-proposals/{proposalId}/confirm");
    expect(toast).toHaveBeenLastCalledWith("Marked as one transfer.");
    await user.click(screen.getByRole("button", { name: "No, keep separate" }));
    expect(toast).toHaveBeenLastCalledWith("Kept as two separate lines.");
    POST.mockResolvedValue({ error: {} });
    await user.click(screen.getByRole("button", { name: "No, keep separate" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't save this.");
  });
});

const gap = (state: string, extra: Record<string, unknown> = {}) => ({
  month: "2026-11",
  state,
  account: { id: `a-${state}`, nickname: state, type: "savings", last4: state === "missing" ? "1234" : null },
  ...extra,
});

describe("missing statements", () => {
  it("says when nothing is missing", () => {
    render(<MissingStatements gaps={[]} />);
    expect(screen.getByText("Every month that needs a statement has one.")).toBeInTheDocument();
  });
  it("offers upload or reconcile by state", () => {
    render(
      <MissingStatements
        next="abc"
        gaps={
          [
            gap("missing"),
            gap("partial"),
            gap("received_not_reconciled", { statement_ids: ["s1"] }),
            gap("broken"),
            gap("odd"),
          ] as never
        }
      />,
    );
    expect(screen.getByRole("heading", { name: "missing ··1234: Nov 2026 statement is missing" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Reconcile" })).toHaveAttribute(
      "href",
      "/accounts/a-received_not_reconciled/statements/s1",
    );
    expect(screen.getByRole("heading", { name: "odd: Nov 2026 statement needs a look" })).toBeInTheDocument();
    expect(screen.getByText("Open the account to see what is needed.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Show more" })).toHaveAttribute("href", "/coverage?cursor=abc");
  });
});

describe("payee link", () => {
  const payees = [{ id: "p1", name: "Sample Shop" }];
  it("links, unlinks and adds a payee", async () => {
    const user = userEvent.setup();
    f05.mockResolvedValueOnce({ ok: true, data: { payee_id: "gone", payee_name: "Old Name" } });
    render(<PayeeLink entryId="e1" payees={payees} />);
    const select = screen.getByRole("combobox", { name: "Who was it with (optional)" });
    await waitFor(() => expect(select).toHaveValue("gone"));
    f05.mockResolvedValue({ ok: true, data: { payee_id: "p1", payee_name: "Sample Shop" } });
    await user.selectOptions(select, "p1");
    expect(f05).toHaveBeenLastCalledWith("PUT", "/entries/e1/payee", { payee_id: "p1" }, expect.any(String));
    expect(screen.getByText("Linked to Sample Shop.")).toBeInTheDocument();
    f05.mockResolvedValue({ ok: true, data: { payee_id: null, payee_name: null } });
    await user.selectOptions(select, "");
    expect(screen.getByText("Link removed.")).toBeInTheDocument();
    await user.selectOptions(select, "__new");
    await user.type(screen.getByLabelText("Name of the person or business"), "New One");
    f05.mockResolvedValue({ ok: false, message: "No." });
    await user.click(screen.getByRole("button", { name: "Add and link" }));
    expect(screen.getByText("No.")).toBeInTheDocument();
    expect(f05).toHaveBeenLastCalledWith("PUT", "/entries/e1/payee", { name: "New One" }, expect.any(String));
  });
  it("ignores a late or failed lookup", async () => {
    f05.mockResolvedValue({ ok: false, message: "x" });
    const { unmount } = render(<PayeeLink entryId="e1" payees={payees} />);
    unmount();
    await Promise.resolve();
  });
});

const row = (entryId: string, kind: "expense" | "income", description?: string) => ({
  entryId,
  lineNo: 1,
  summary: description ?? "No words",
  ...(description ? { description } : {}),
  date: "2026-12-10",
  kind,
  amount: money("450.00"),
});
const categories = [
  { id: "food", name: "Food", kind: "expense", active: true },
  { id: "pay", name: "Pay", kind: "income", active: true },
];
const uncategorised = { expense: "u", income: "ui" };

describe("do this for every", () => {
  const box = () => screen.getByRole("checkbox", { name: /Do this for every/ });

  it("tags every matching line, saves a rule and undoes both", async () => {
    const user = userEvent.setup();
    f05.mockImplementation((method: string) =>
      Promise.resolve({ ok: true, data: method === "POST" ? { id: "r1" } : { payee_id: null, payee_name: null } }),
    );
    render(
      <ReviewPane
        rows={[row("e1", "expense", "Shop"), row("e2", "expense", "Shop")]}
        categories={categories}
        uncategorised={uncategorised}
        payees={[]}
      />,
    );
    expect(box().closest("label")).toHaveTextContent("Do this for every “Shop” (2 waiting) and new ones");
    await user.click(box());
    await user.click(box());
    await user.click(box());
    await user.click(screen.getByRole("button", { name: /Food/ }));
    await waitFor(() => expect(toast).toHaveBeenCalled());
    expect(POST.mock.calls[0][1].body.items).toHaveLength(2);
    expect(toast.mock.calls[0][0]).toBe("2 set to Food and a rule saved.");
    expect(f05).toHaveBeenCalledWith("POST", "/categorisation/rules", expect.objectContaining({ category_id: "food" }));
    toast.mock.calls[0][1].undo();
    await waitFor(() => expect(f05).toHaveBeenCalledWith("DELETE", "/categorisation/rules/r1"));
  });

  it("says when the rule was not saved", async () => {
    const user = userEvent.setup();
    f05.mockImplementation((method: string) =>
      Promise.resolve(method === "POST" ? { ok: false, message: "Owners only." } : { ok: false, message: "" }),
    );
    render(
      <ReviewPane rows={[row("e1", "income", "Refund")]} categories={categories} uncategorised={uncategorised} payees={[]} />,
    );
    await user.click(box());
    await user.selectOptions(screen.getByLabelText("Or any other category"), "pay");
    await waitFor(() => expect(toast).toHaveBeenCalled());
    expect(toast.mock.calls[0][0]).toBe("1 set to Pay. The rule was not saved: Owners only.");
  });

  it("is not offered for a line with no words", () => {
    render(<ReviewPane rows={[row("e1", "expense")]} categories={categories} uncategorised={uncategorised} />);
    expect(screen.queryByRole("checkbox", { name: /Do this for every/ })).toBeNull();
  });
});

describe("review queue page", () => {
  it("counts each queue and links to one at a time", async () => {
    serverGet.mockImplementation(async (p: string) =>
      p === "/triage/summary" ? { count: 3 } : p === "/coverage" ? { results: [{}] } : { results: [{}, {}] },
    );
    render(await ReviewQueue({ oneAtATime: true }));
    expect(screen.getByRole("tab", { name: "Transfers (2)" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Decide one at a time, with suggestions" })).toBeInTheDocument();
  });
  it("leaves counts out when they cannot be read, and takes a plain list", async () => {
    serverGet.mockImplementation(async (p: string) => (p === "/transfer-proposals" ? [{}] : null));
    render(await ReviewQueue());
    expect(screen.getByRole("tab", { name: "Categorise" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Statements" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Transfers (1)" })).toBeInTheDocument();
  });
});
