import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const POST = vi.fn();
const call = vi.fn();
const f05 = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...a: unknown[]) => POST(...a) },
}));
vi.mock("@/lib/imports", async (original) => ({
  ...(await original<typeof import("@/lib/imports")>()),
  call: (...a: unknown[]) => call(...a),
}));
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...a: unknown[]) => f05(...a),
}));
vi.mock("@/components/imports/UploadStatements", () => ({
  UploadStatements: ({ onDone }: { onDone: () => void }) => <button onClick={onDone}>upload done</button>,
}));

import { StatementReconcile } from "@/components/accounts/StatementReconcile";
import { ColumnCheckForm } from "@/components/imports/ColumnCheckForm";
import { ImportsScreen } from "@/components/imports/ImportsScreen";
import { UpiScreen } from "@/components/insights/UpiScreen";
import { TransfersScreen } from "@/components/triage/TransfersScreen";

const money = (amount: string) => ({ amount, currency: "INR" });
beforeEach(() => {
  [refresh, POST, call, f05].forEach((m) => m.mockReset());
  POST.mockResolvedValue({ error: undefined });
  call.mockResolvedValue({ ok: true, data: {} });
  vi.restoreAllMocks();
});

describe("imports", () => {
  const summary = (id: string, over: Record<string, unknown> = {}) => ({
    id,
    state: "posted",
    institution_code: id,
    period_start: "2026-11-01",
    period_end: "2026-11-30",
    ...over,
  });
  const props = {
    waiting: [
      { import_id: "w", reason: "password_needed", action: "Give the password" },
      { import_id: "w", reason: "novel", action: "Look" },
      { import_id: "lost", reason: "gate_failed", action: "Check it" },
      { reason: "gate_failed", action: "no id" },
    ],
    recent: [
      summary("w", { state: "needs_review", account_id: "a" }),
      summary("bad", { state: "failed", institution_code: null }),
      summary("done", { account_id: "unknown" }),
      summary("odd", { state: "mystery" }),
    ],
    today: [summary("done"), summary("fresh")],
    overview: [
      { account_id: "m1", name: "Joint", last4: "1111", status: "missing" },
      { account_id: "m2", name: "Cash", status: "missing" },
      { account_id: "p", name: "Posted", status: "posted" },
    ],
    accounts: { a: "Savings ··2222" },
  } as unknown as Parameters<typeof ImportsScreen>[0];

  it("lists what is waiting first, then everything else", async () => {
    render(<ImportsScreen {...props} />);
    const rows = screen.getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("Password needed, novel");
    expect(rows[0]).toHaveTextContent("Savings ··2222");
    expect(screen.getByText("Joint ··1111")).toBeInTheDocument();
    expect(screen.getByText("Doesn't add up")).toBeInTheDocument();
    expect(screen.getByText("mystery")).toBeInTheDocument();
    expect(screen.getAllByText("Posted today")).toHaveLength(2);
    await userEvent.setup().click(screen.getByRole("button", { name: "upload done" }));
    expect(refresh).toHaveBeenCalled();
  });

  it("undoes today's import only with a reason, and says when it cannot", async () => {
    const user = userEvent.setup();
    const prompt = vi.spyOn(window, "prompt").mockReturnValue("");
    render(<ImportsScreen {...props} />);
    const undo = () => screen.getAllByRole("button", { name: "Undo this import" })[0];
    await user.click(undo());
    prompt.mockReturnValue(null);
    await user.click(undo());
    expect(call).not.toHaveBeenCalled();
    prompt.mockReturnValue("Wrong file");
    await user.click(undo());
    expect(call).toHaveBeenCalledWith(expect.stringContaining("/undo"), "POST", { reason: "Wrong file" });
    expect(refresh).toHaveBeenCalled();
    call.mockResolvedValue({ ok: false, data: {} });
    await user.click(undo());
    expect(screen.getByRole("alert")).toHaveTextContent("That could not be undone.");
    call.mockResolvedValue({ ok: false, data: { detail: "Locked month." } });
    await user.click(undo());
    expect(screen.getByRole("alert")).toHaveTextContent("Locked month.");
  });
});

describe("read a new file", () => {
  it("sends the chosen columns and balances", async () => {
    const user = userEvent.setup();
    render(<ColumnCheckForm importId="i1" header={["When", "What", "Out", ""]} rows={[["1", "2", "3", "4"]]} />);
    const submit = screen.getByRole("button", { name: "Check this file" });
    expect(submit).toBeDisabled();
    await user.selectOptions(screen.getByLabelText("Date column"), "When");
    await user.selectOptions(screen.getByLabelText("Description column"), "What");
    await user.selectOptions(screen.getByLabelText("How dates are written"), "YYYY-MM-DD");
    await user.selectOptions(screen.getByLabelText("Money out column"), "Out");
    await user.selectOptions(screen.getByLabelText("How amounts are shown"), "signed_amount");
    await user.selectOptions(screen.getByLabelText("Amount column"), "Out");
    await user.type(screen.getByLabelText("Opening balance on the statement"), "10");
    await user.type(screen.getByLabelText("Closing balance on the statement"), "20");
    await user.click(submit);
    expect(call).toHaveBeenCalledWith("/imports/i1/mapping", "POST", {
      columns: { date: "When", description: "What", amount: "Out" },
      date_format: "YYYY-MM-DD",
      amount_style: "signed_amount",
      declared_opening: money("10"),
      declared_closing: money("20"),
    });
    expect(refresh).toHaveBeenCalled();
  });

  it("hides the balances when the file has them and shows a refusal", async () => {
    const user = userEvent.setup();
    call.mockResolvedValueOnce({ ok: false, data: { detail: "Bad columns." } }).mockResolvedValue({ ok: false, data: {} });
    render(<ColumnCheckForm importId="i1" header={["A", "B"]} rows={[]} />);
    await user.selectOptions(screen.getByLabelText("Date column"), "A");
    await user.selectOptions(screen.getByLabelText("Description column"), "B");
    await user.selectOptions(screen.getByLabelText("Balance column"), "A");
    await user.selectOptions(screen.getByLabelText("Reference column (optional)"), "B");
    expect(screen.queryByLabelText("Opening balance on the statement")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Check this file" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Bad columns.");
    await user.click(screen.getByRole("button", { name: "Check this file" }));
    expect(screen.getByRole("alert")).toHaveTextContent("That mapping could not be saved.");
  });
});

const line = (id: string, over: Record<string, unknown> = {}) => ({
  journal_line_id: id,
  entry_id: `e-${id}`,
  entry_date: "2026-11-05",
  description: id,
  amount: money("100.00"),
  direction: "out",
  in_period: true,
  mark: null,
  ...over,
}) as never;
const statement = (over: Record<string, unknown> = {}) =>
  ({
    id: "s1",
    account_id: "a1",
    period_start: "2026-11-01",
    period_end: "2026-11-30",
    opening_balance: money("0.00"),
    closing_balance: money("500.00"),
    state: "received",
    summary: {
      ledger_balance_at_end: money("500.00"),
      difference: money("0.00"),
      unmarked_count: 2,
      can_reconcile: false,
      likely_causes: [{ journal_line_id: "one", reason: "unmarked_in_period" }],
    },
    ...over,
  }) as never;

describe("reconcile", () => {
  it("ticks, explains, unticks and adds a missing entry", async () => {
    const user = userEvent.setup();
    render(
      <StatementReconcile
        today="2026-12-16"
        statement={statement()}
        lines={[
          line("one"),
          line("", { journal_line_id: "two", direction: "in" }),
          line("done", { mark: "cleared" }),
          line("why", { mark: "explained", mark_reason: "Reversed" }),
          line("edge", { in_period: false }),
          line("", { journal_line_id: "edge2", in_period: false }),
        ]}
      />,
    );
    expect(screen.getByText("Explained: Reversed")).toBeInTheDocument();
    expect(screen.getByText("Not ticked yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reconcile" })).toBeDisabled();
    const items = () => POST.mock.calls.at(-1)![1].body.items;
    await user.click(screen.getByRole("button", { name: /^Tick ?one on/ }));
    expect(items()).toEqual([{ journal_line_id: "one", mark: "cleared" }]);
    await user.click(screen.getByRole("button", { name: /^Untick ?done on/ }));
    await user.click(screen.getByRole("button", { name: /^Explain instead ?one on/ }));
    await user.type(screen.getByLabelText("Why is this entry explained?"), "Twice");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(items()).toEqual([{ journal_line_id: "one", mark: "explained", reason: "Twice" }]);
    await user.click(screen.getByRole("button", { name: "Tick every entry" }));
    expect(items()).toHaveLength(2);
    POST.mockResolvedValueOnce({ error: {} });
    await user.click(screen.getByRole("button", { name: /^Tick ?entry on/ }));
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't change the ticks.");

    await user.click(screen.getByRole("button", { name: "Add a missing entry" }));
    const form = screen.getByRole("form", { name: "Add a missing entry" });
    await user.click(within(form).getByRole("button", { name: "Add" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter the amount");
    await user.selectOptions(within(form).getByLabelText("It was"), "income");
    await user.clear(within(form).getByLabelText("Date"));
    await user.type(within(form).getByLabelText("Date"), "2026-11-20");
    await user.type(within(form).getByLabelText("Description"), "Interest");
    await user.type(within(form).getByLabelText("Amount"), "240");
    POST.mockResolvedValueOnce({ error: {} });
    await user.click(within(form).getByRole("button", { name: "Add" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't add the entry.");
    await user.click(within(form).getByRole("button", { name: "Add" }));
    expect(POST.mock.calls.at(-1)![1].body).toMatchObject({ kind: "income", amount: money("240.00") });
    expect(screen.queryByRole("form", { name: "Add a missing entry" })).toBeNull();
  });

  it("reconciles when it matches, and reports a refusal", async () => {
    const user = userEvent.setup();
    render(
      <StatementReconcile
        today="2026-12-16"
        statement={statement({ summary: { can_reconcile: true, unmarked_count: 0 } })}
        lines={[]}
      />,
    );
    expect(screen.getByText("No entries recorded in this period.")).toBeInTheDocument();
    POST.mockResolvedValueOnce({ error: {} });
    await user.click(screen.getByRole("button", { name: "Reconcile" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't reconcile.");
    await user.click(screen.getByRole("button", { name: "Reconcile" }));
    expect(POST.mock.calls.at(-1)![0]).toBe("/statements/{statementId}/reconcile");
  });

  it("shows warnings, and reopens a reconciled statement", async () => {
    const user = userEvent.setup();
    const { rerender } = render(
      <StatementReconcile
        today="2026-12-16"
        statement={statement({ state: "broken", broken_by_entry_id: "x", chain_gap: money("5.00"), date_gap_days: 2, summary: undefined })}
        lines={[line("one")]}
      />,
    );
    expect(screen.getByRole("link", { name: "See the entry that caused it" })).toHaveAttribute("href", "/entries/x");
    expect(screen.getByText(/day\(s\) between/)).toBeInTheDocument();
    rerender(<StatementReconcile today="2026-12-16" statement={statement({ state: "broken" })} lines={[]} />);
    expect(screen.queryByRole("link", { name: "See the entry that caused it" })).toBeNull();
    rerender(
      <StatementReconcile
        today="2026-12-16"
        statement={statement({ state: "reconciled" })}
        lines={[line("one"), line("done", { mark: "cleared" })]}
      />,
    );
    expect(screen.queryByRole("button", { name: /Untick|^Tick/ })).toBeNull();
    await user.type(screen.getByLabelText("Why reopen it?"), "Wrong");
    POST.mockResolvedValueOnce({ error: {} });
    await user.click(screen.getByRole("button", { name: "Reopen this statement" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't reopen it.");
    await user.click(screen.getByRole("button", { name: "Reopen this statement" }));
    expect(POST.mock.calls.at(-1)![1].body).toEqual({ reason: "Wrong" });
    await waitFor(() => expect(screen.getByLabelText("Why reopen it?")).toHaveValue(""));
  });
});

const side = (nickname: string, last4: string | null = null) => ({
  entry_id: nickname,
  account: { id: nickname, nickname, type: "savings", last4 },
  entry_date: "2026-11-05",
  amount: money("10.00"),
  direction: "out",
});
const match = (id: string, method: string) => ({ id, method, outflow: side("Pay", "1111"), inflow: side(id) });

describe("all transfers", () => {
  const props = {
    proposals: [{ id: "p", outflow: side("A"), inflow: side("B"), reasons: [] }],
    autoLinked: [match("auto", "auto")],
    linked: [match("auto", "auto"), match("hand", "manual")],
    outside: [side("Out")],
    entries: [{ id: "e1", label: "One" }, { id: "e2", label: "Two" }],
    expenseCategories: [],
    incomeCategories: [],
    people: [],
    canEdit: true,
  } as never;

  it("acts on each row and links two entries", async () => {
    const user = userEvent.setup();
    render(<TransfersScreen {...(props as object as Parameters<typeof TransfersScreen>[0])} />);
    const last = () => POST.mock.calls.at(-1)![0];
    await user.click(screen.getByRole("button", { name: /^Confirm transfer/ }));
    expect(last()).toBe("/transfer-proposals/{proposalId}/confirm");
    await user.click(screen.getByRole("button", { name: /^Not a transfer/ }));
    expect(last()).toBe("/transfer-proposals/{proposalId}/dismiss");
    await user.click(screen.getByRole("button", { name: /^Keep this link/ }));
    expect(last()).toBe("/transfer-matches/{matchId}/review");
    await user.click(screen.getByRole("button", { name: /^Unlink….*hand/ }));
    await user.type(screen.getByLabelText("Why unlink them?"), "Not mine");
    POST.mockResolvedValueOnce({ error: {} });
    await user.click(screen.getByRole("button", { name: /^Unlink ?Pay.*hand/ }));
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't unlink these.");
    await user.click(screen.getByRole("button", { name: /^Unlink ?Pay.*hand/ }));
    expect(screen.queryByLabelText("Why unlink them?")).toBeNull();

    await user.click(screen.getByRole("button", { name: "Link entries" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Choose the entry");
    await user.selectOptions(screen.getByLabelText("Money left from"), "e1");
    await user.selectOptions(screen.getByLabelText("Money arrived in"), "e2");
    await user.click(screen.getByRole("button", { name: "Link entries" }));
    expect(POST.mock.calls.at(-1)![1].body).toEqual({ outflow_entry_id: "e1", inflow_entry_id: "e2" });
    expect(screen.getByRole("region", { name: "Outside transfers" })).toBeInTheDocument();
  });

  it("is read-only for someone who cannot edit, and says when there is nothing", () => {
    render(
      <TransfersScreen
        proposals={[]}
        autoLinked={[]}
        linked={[]}
        outside={[]}
        entries={[]}
        expenseCategories={[]}
        incomeCategories={[]}
        people={[]}
        canEdit={false}
      />,
    );
    expect(screen.getByText("Nothing here.")).toBeInTheDocument();
    expect(screen.queryByRole("form")).toBeNull();
    render(<TransfersScreen {...(props as object as Parameters<typeof TransfersScreen>[0])} canEdit={false} />);
    expect(screen.queryByRole("button", { name: /Confirm transfer/ })).toBeNull();
  });
});

describe("UPI", () => {
  const summary = { outflow: "100.00", inflow: "5.00", net: "95.00", own_transfers: "0", people: "0", merchants: "0" };
  const rows = [
    { key: "a", label: "Sample Shop", outflow: "100.00", inflow: "0.00", count: 2 },
    { key: "b", label: "", outflow: "0.00", inflow: "5.00", count: 1 },
  ];
  it("shows totals and loads another grouping", async () => {
    const user = userEvent.setup();
    f05.mockResolvedValueOnce({ ok: true, data: { results: [] } }).mockResolvedValueOnce({ ok: false, message: "No." });
    render(<UpiScreen summary={summary} initial={rows} from="2026-12-01" to="2026-12-31" />);
    expect(screen.getByText("Sample Shop")).toBeInTheDocument();
    expect(screen.getByText("Not categorised")).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "By UPI ID" }));
    expect(await screen.findByText("No UPI payments in this period.")).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "By category" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No.");
  });
  it("shows loading, and ignores a late answer", async () => {
    const user = userEvent.setup();
    let done: (v: unknown) => void = () => undefined;
    f05.mockReturnValue(new Promise((r) => (done = r)));
    const { unmount } = render(<UpiScreen summary={summary} initial={[]} from="a" to="b" />);
    await user.click(screen.getByRole("tab", { name: "By account" }));
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    unmount();
    done({ ok: true, data: { results: [] } });
    await Promise.resolve();
  });
});
