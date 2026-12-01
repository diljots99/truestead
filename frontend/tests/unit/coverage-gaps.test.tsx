import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const push = vi.fn();
const POST = vi.fn();
const GET = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...a: unknown[]) => POST(...a), GET: (...a: unknown[]) => GET(...a) },
}));

import { Attachments } from "@/components/Attachments";
import { ExpectedList } from "@/components/ledger/ExpectedList";
import { monthName, PeriodsManager } from "@/components/ledger/PeriodsManager";
import { RecordForm } from "@/components/ledger/RecordForm";
import { RecurringForm } from "@/components/ledger/RecurringForm";
import { SplitEditor } from "@/components/SplitEditor";
import { describe as describeAudit } from "@/lib/history";

const ACCOUNTS = [
  { id: "hdfc", name: "HDFC Savings", type: "asset" },
  { id: "sbi", name: "SBI Savings", type: "asset" },
  { id: "card", name: "ICICI Card", type: "liability" },
];

beforeEach(() => {
  [refresh, push, POST, GET].forEach((m) => m.mockReset());
});

describe("small branches", () => {
  it("attaching a new file shows no 'already attached' note", async () => {
    POST.mockResolvedValue({ data: { document_id: "d", deduplicated: false } });
    render(<Attachments entryId="e1" attachments={[]} />);
    await userEvent.upload(screen.getByLabelText("Attach a file"), new File(["%PDF-1"], "a.pdf", { type: "application/pdf" }));
    await userEvent.click(screen.getByRole("button", { name: "Attach" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(screen.queryByText(/existing copy/)).not.toBeInTheDocument();
  });

  it("split editor copes with an empty preview and a submit without a total", async () => {
    GET.mockResolvedValue({ data: {} });
    render(<SplitEditor accounts={ACCOUNTS} categories={[]} people={[]} today="2026-11-30" />);
    fireEvent.submit(screen.getByRole("button", { name: "Record split payment" }).closest("form") as HTMLFormElement);
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the total, like 3,200.");
    await userEvent.type(screen.getByLabelText("Total paid"), "100");
    await userEvent.click(screen.getByRole("button", { name: "Share evenly" }));
    await waitFor(() => expect(GET).toHaveBeenCalled());
    expect(screen.getByLabelText("Part 1 amount")).toHaveValue("");
    expect(screen.queryByText(/extra paisa/)).not.toBeInTheDocument();
  });

  it("expected list copes with sparse rows and sparse recent entries", async () => {
    GET.mockResolvedValue({ data: { results: [{ id: "x" }] } });
    POST.mockResolvedValue({ data: {} });
    const { rerender } = render(<ExpectedList rows={[{}] as never} />);
    expect(screen.getByText("Upcoming")).toBeInTheDocument();
    rerender(<ExpectedList rows={[{ id: "a", state: "upcoming" }] as never} />);
    await userEvent.click(screen.getByRole("button", { name: "Skip this one" }));
    await waitFor(() => expect(POST).toHaveBeenCalled());
    await userEvent.click(screen.getByRole("button", { name: "Match to a payment" }));
    expect(await screen.findByRole("option", { name: ": Entry" })).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Recorded payment"), "");
    await userEvent.click(screen.getByRole("button", { name: "Confirm match" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose the payment");
  });

  it("an entry with a description but no summary is labelled by it", async () => {
    GET.mockResolvedValue({ data: { results: [{ id: "x", description: "Rent paid", date: "2026-11-06" }] } });
    render(<ExpectedList rows={[{ id: "a", state: "upcoming" }] as never} />);
    await userEvent.click(screen.getByRole("button", { name: "Match to a payment" }));
    expect(await screen.findByRole("option", { name: /Rent paid/ })).toBeInTheDocument();
  });

  it("month names and sparse periods", () => {
    expect(monthName("2026-13")).toBe("2026-13 2026");
    render(<PeriodsManager enabled={true} periods={[{ state: "open" }] as never} />);
    expect(screen.getByText("Open")).toBeInTheDocument();
  });

  it("a transfer with only the receiving account sends no sending account", async () => {
    POST.mockResolvedValue({ data: { id: "t" } });
    render(<RecordForm accounts={ACCOUNTS} categories={[]} today="2026-11-30" />);
    await userEvent.click(screen.getByRole("radio", { name: "Between my accounts" }));
    await userEvent.type(screen.getByLabelText("Amount"), "50");
    await userEvent.selectOptions(screen.getByLabelText("Moved to"), "sbi");
    await userEvent.click(screen.getByRole("button", { name: "Record transfer" }));
    await waitFor(() => expect(push).toHaveBeenCalled());
    const body = POST.mock.calls[0][1].body;
    expect(body).toMatchObject({ kind: "transfer", to_account_id: "sbi" });
    expect(body).not.toHaveProperty("from_account_id");
  });

  it("recurring income, transfers and weekly items send only what applies", async () => {
    POST.mockResolvedValue({ data: {} });
    render(<RecurringForm accounts={ACCOUNTS} today="2026-11-30" />);
    await userEvent.selectOptions(screen.getByLabelText("What is it"), "income");
    await userEvent.selectOptions(screen.getByLabelText("How often"), "weekly");
    await userEvent.type(screen.getByLabelText("Amount"), "100");
    await userEvent.click(screen.getByRole("button", { name: "Add recurring item" }));
    await waitFor(() => expect(POST).toHaveBeenCalledTimes(1));
    let body = POST.mock.calls[0][1].body;
    expect(body).toMatchObject({ kind: "income", to_account_id: "hdfc", anchor_day: null });
    expect(body).not.toHaveProperty("from_account_id");
    await userEvent.selectOptions(screen.getByLabelText("What is it"), "transfer");
    await userEvent.type(screen.getByLabelText("Amount"), "100");
    await userEvent.click(screen.getByRole("button", { name: "Add recurring item" }));
    await waitFor(() => expect(POST).toHaveBeenCalledTimes(2));
    body = POST.mock.calls[1][1].body;
    expect(body).toMatchObject({ kind: "transfer", from_account_id: "hdfc", to_account_id: "hdfc" });
  });

  it("audit wording for linking the two sides of a transfer", () => {
    expect(describeAudit({ action: "link_counterpart" }, () => undefined)).toBe("Linked the two sides of this transfer");
  });
});
