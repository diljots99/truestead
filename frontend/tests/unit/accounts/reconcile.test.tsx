import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const push = vi.fn();
const POST = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...a: unknown[]) => POST(...a) },
}));

import { ReconcilePanel } from "@/components/accounts/ReconcilePanel";
import { StatementForm } from "@/components/accounts/StatementForm";

const money = (amount: string) => ({ amount, currency: "INR" });
const LINES = [
  { journal_line_id: "l1", entry_id: "e1", entry_date: "2026-11-05", description: "Salary", amount: money("50000.00"), direction: "in", in_period: true, mark: "cleared", mark_reason: null },
  { journal_line_id: "l2", entry_id: "e2", entry_date: "2026-11-10", description: "Rent", amount: money("20000.00"), direction: "out", in_period: true, mark: null, mark_reason: null },
  { journal_line_id: "l3", entry_id: "e3", entry_date: "2026-11-12", description: "", amount: money("500.00"), direction: "out", in_period: true, mark: "explained", mark_reason: "Reversed pair" },
  { journal_line_id: "l4", entry_id: "e4", entry_date: "2026-12-01", description: "", amount: money("100.00"), direction: "out", in_period: false, mark: null, mark_reason: null },
] as never;

function statement(over: Record<string, unknown> = {}) {
  return {
    id: "s1",
    account_id: "a1",
    period_start: "2026-11-01",
    period_end: "2026-11-30",
    opening_balance: money("0.00"),
    closing_balance: money("30000.00"),
    state: "open",
    summary: {
      ledger_balance_at_end: money("30000.00"),
      difference: money("0.00"),
      marked_count: 2,
      unmarked_count: 1,
      can_reconcile: false,
      likely_causes: [{ journal_line_id: "l2", reason: "unmarked_in_period" }],
    },
    ...over,
  } as never;
}

const panel = (s = statement(), lines = LINES) => render(<ReconcilePanel statement={s} lines={lines} accountId="a1" today="2026-12-01" />);

beforeEach(() => {
  [refresh, push, POST].forEach((m) => m.mockReset());
});

describe("ReconcilePanel", () => {
  it("shows the figures, the cause and the entries just outside the period", () => {
    panel();
    expect(screen.getByText("1 not ticked")).toBeInTheDocument();
    expect(screen.getByText(/Not ticked yet/)).toBeInTheDocument();
    expect(screen.getByText(/Explained: Reversed pair/)).toBeInTheDocument();
    expect(screen.getByText(/Just outside the period/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reconcile" })).toBeDisabled();
  });

  it("ticks one entry, then all, then none", async () => {
    POST.mockResolvedValue({ data: {} });
    panel();
    await userEvent.click(screen.getByLabelText(/Tick Rent/));
    expect(POST.mock.calls[0][1].body.items).toEqual([{ journal_line_id: "l2", mark: "cleared" }]);
    await userEvent.click(screen.getByLabelText(/Tick Salary/));
    expect(POST.mock.calls[1][1].body.items).toEqual([{ journal_line_id: "l1", mark: "none" }]);
    POST.mockClear();
    await userEvent.click(screen.getByRole("button", { name: "Tick every entry" }));
    expect(POST.mock.calls[0][1].body.items).toEqual([{ journal_line_id: "l2", mark: "cleared" }]);
    await userEvent.click(screen.getByRole("button", { name: "Clear all ticks" }));
    expect(POST.mock.calls[1][1].body.items.map((i: { mark: string }) => i.mark)).toEqual(["none", "none"]);
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(4));
  });

  it("explains an entry with a reason and reports a failed tick", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "No." } }).mockResolvedValueOnce({ data: {} });
    panel();
    await userEvent.click(screen.getByLabelText(/Tick Rent/));
    expect(await screen.findByRole("alert")).toHaveTextContent("No.");
    await userEvent.click(screen.getByRole("button", { name: "Explain instead" }));
    await userEvent.type(screen.getByLabelText("Why is this entry explained?"), "Reversed");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(POST.mock.calls[1][1].body.items).toEqual([{ journal_line_id: "l2", mark: "explained", reason: "Reversed" }]);
  });

  it("reconciles when everything matches, and reports a refusal", async () => {
    const base = statement() as unknown as { summary: object };
    const ok = statement({ summary: { ...base.summary, can_reconcile: true, unmarked_count: 0 } });
    POST.mockResolvedValueOnce({ error: { detail: "Difference is not zero." } }).mockResolvedValueOnce({ data: {} });
    panel(ok);
    expect(screen.getByText(/Matches, and every entry is ticked/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reconcile" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Difference is not zero.");
    await userEvent.click(screen.getByRole("button", { name: "Reconcile" }));
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(2));
    expect(POST.mock.calls[1][0]).toBe("/statements/{statementId}/reconcile");
  });

  it("adds a missing entry after checking the amount", async () => {
    POST.mockResolvedValue({ data: {} });
    panel();
    await userEvent.click(screen.getByRole("button", { name: "Add this entry" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the amount");
    await userEvent.selectOptions(screen.getByLabelText("It was"), "income");
    await userEvent.selectOptions(screen.getByLabelText("It was"), "expense");
    await userEvent.clear(screen.getByLabelText("Date"));
    await userEvent.type(screen.getByLabelText("Date"), "2026-11-29");
    await userEvent.type(screen.getByLabelText("What it was"), "Bank fee");
    await userEvent.type(screen.getByLabelText("Amount"), "240");
    await userEvent.click(screen.getByRole("button", { name: "Add this entry" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(POST.mock.calls[0][1].body).toMatchObject({ kind: "expense", description: "Bank fee", amount: money("240.00"), post: true });
    POST.mockResolvedValueOnce({ error: {} });
    await userEvent.type(screen.getByLabelText("Amount"), "5");
    await userEvent.click(screen.getByRole("button", { name: "Add this entry" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't add the entry");
  });

  it("shows broken and gap alerts and lets a reconciled statement be reopened", async () => {
    POST.mockResolvedValueOnce({ error: {} }).mockResolvedValueOnce({ data: {} });
    const s = statement({ state: "reconciled", chain_gap: money("10.00"), date_gap_days: 3 });
    const { unmount } = panel(s);
    expect(screen.getByText(/doesn't start where the last one ended/)).toBeInTheDocument();
    expect(screen.getByText(/3 day\(s\)/)).toBeInTheDocument();
    expect(screen.queryByText(/Add an entry the statement has/)).not.toBeInTheDocument();
    expect(screen.getByLabelText(/Tick Rent/)).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Reopen this statement" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't do that");
    await userEvent.type(screen.getByLabelText("Why reopen it?"), "Typo");
    await userEvent.click(screen.getByRole("button", { name: "Reopen this statement" }));
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(2));
    expect(POST.mock.calls[1][1].body).toEqual({ reason: "Typo" });
    await waitFor(() => expect(screen.getByLabelText("Why reopen it?")).toHaveValue(""));
    unmount();
    panel(statement({ state: "broken", broken_by_entry_id: "e9" }));
    expect(screen.getByRole("link", { name: /entry that caused it/ })).toHaveAttribute("href", "/entries/e9");

  });

  it("copes with no entries and a broken statement with no known cause", () => {
    panel(statement({ state: "broken", summary: undefined }), [] as never);
    panel(statement({ summary: undefined }));
    expect(screen.getByText(/No entries recorded in this period/)).toBeInTheDocument();
    expect(screen.getByText(/no longer matches/)).toBeInTheDocument();
  });
});

describe("StatementForm", () => {
  function fill(user = userEvent) {
    return (async () => {
      await user.type(screen.getByLabelText("From"), "2026-11-01");
      await user.type(screen.getByLabelText("To"), "2026-11-30");
      await user.type(screen.getByLabelText("Opening balance"), "100");
      await user.type(screen.getByLabelText("Closing balance"), "250.5");
    })();
  }

  it("validates, creates the statement and attaches the file", async () => {
    POST.mockResolvedValueOnce({ data: { id: "s9" } }).mockResolvedValueOnce({ data: {} });
    render(<StatementForm accountId="a1" currency="INR" today="2026-12-01" supersedesId="old" />);
    await userEvent.click(screen.getByRole("button", { name: "Add statement" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("first and last day");
    await userEvent.type(screen.getByLabelText("From"), "2026-11-01");
    await userEvent.type(screen.getByLabelText("To"), "2026-11-30");
    await userEvent.click(screen.getByRole("button", { name: "Add statement" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("opening and closing balances");
    await userEvent.type(screen.getByLabelText("Opening balance"), "100");
    await userEvent.type(screen.getByLabelText("Closing balance"), "250.5");
    await userEvent.upload(screen.getByLabelText(/Statement file/), new File(["x"], "s.pdf", { type: "application/pdf" }));
    await userEvent.click(screen.getByRole("button", { name: "Add statement" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/accounts/a1/statements/s9"));
    expect(POST.mock.calls[0][1].body).toMatchObject({ account_id: "a1", closing_balance: money("250.50"), supersedes_id: "old" });
    expect(POST.mock.calls[1][0]).toBe("/statements/{statementId}/document");
    expect(POST.mock.calls[1][1].bodySerializer()).toBeInstanceOf(FormData);
  });

  it("creates without a file, and explains failures", async () => {
    POST.mockResolvedValueOnce({ error: {} }).mockResolvedValueOnce({ data: { id: "s9" } });
    render(<StatementForm accountId="a1" currency="INR" today="2026-12-01" />);
    await fill();
    await userEvent.click(screen.getByRole("button", { name: "Add statement" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't add the statement");
    await userEvent.click(screen.getByRole("button", { name: "Add statement" }));
    await waitFor(() => expect(push).toHaveBeenCalled());
    expect(POST).toHaveBeenCalledTimes(2);
  });

  it("keeps the statement when only the file fails", async () => {
    POST.mockResolvedValueOnce({ data: { id: "s9" } }).mockResolvedValueOnce({ error: { detail: "Not a PDF." } });
    render(<StatementForm accountId="a1" currency="INR" today="2026-12-01" />);
    await fill();
    await userEvent.upload(screen.getByLabelText(/Statement file/), new File(["x"], "s.pdf", { type: "application/pdf" }));
    await userEvent.click(screen.getByRole("button", { name: "Add statement" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("statement was added, but the file wasn't attached. Not a PDF.");
    expect(push).not.toHaveBeenCalled();
  });

  it("refuses a file over 25 MB", async () => {
    render(<StatementForm accountId="a1" currency="INR" today="2026-12-01" />);
    await fill();
    const big = new File(["x"], "big.pdf", { type: "application/pdf" });
    Object.defineProperty(big, "size", { value: 26 * 1024 * 1024 });
    await userEvent.upload(screen.getByLabelText(/Statement file/), big);
    await userEvent.click(screen.getByRole("button", { name: "Add statement" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Files can be up to 25 MB");
    expect(POST).not.toHaveBeenCalled();
  });
});
