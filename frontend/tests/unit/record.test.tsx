import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
const POST = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...args: unknown[]) => POST(...args) },
}));

import { FactStatusBadge } from "@/components/ledger/FactStatusBadge";
import { AwaitingCounterpartBadge } from "@/components/ledger/EntryBadges";
import { RecordForm } from "@/components/ledger/RecordForm";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { displayDate, householdToday } from "@/lib/dates";

const ACCOUNTS = [
  { id: "hdfc", name: "HDFC Savings", type: "asset" },
  { id: "sbi", name: "SBI Savings", type: "asset" },
  { id: "card", name: "ICICI Card", type: "liability" },
  { id: "exp", name: "Household expenses", type: "expense" },
];
const CATEGORIES = [
  { id: "groc", name: "Groceries", kind: "expense", active: true },
  { id: "old", name: "Old", kind: "expense", active: false },
  { id: "sal", name: "Salary", kind: "income", active: true },
];

function renderForm() {
  return render(<RecordForm accounts={ACCOUNTS} categories={CATEGORIES} today="2026-11-30" />);
}

describe("RecordForm", () => {
  beforeEach(() => {
    push.mockReset();
    POST.mockReset();
  });

  it("offers only money accounts and active categories of the chosen kind", async () => {
    renderForm();
    const account = screen.getByLabelText("Paid from");
    expect([...account.querySelectorAll("option")].map((o) => o.textContent)).toEqual([
      "HDFC Savings",
      "SBI Savings",
      "ICICI Card",
    ]);
    const category = screen.getByLabelText(/Category/);
    expect([...category.querySelectorAll("option")].map((o) => o.textContent)).toEqual([
      "Uncategorised: decide later",
      "Groceries",
    ]);
    await userEvent.click(screen.getByRole("radio", { name: "Money in" }));
    expect(screen.getByLabelText("Received into")).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Salary" })).toBeInTheDocument();
  });

  it("validates the amount on blur and clears the error when typing", async () => {
    renderForm();
    const amount = screen.getByLabelText("Amount");
    await userEvent.type(amount, "1.5 lakh");
    fireEvent.blur(amount);
    expect(screen.getByText(/Enter an amount above/)).toBeInTheDocument();
    expect(amount).toHaveAttribute("aria-invalid", "true");
    await userEvent.type(amount, "x");
    expect(screen.queryByText(/Enter an amount above/)).not.toBeInTheDocument();
    fireEvent.blur(screen.getByLabelText("Amount"));
  });

  it("does not submit a zero amount", async () => {
    renderForm();
    await userEvent.type(screen.getByLabelText("Amount"), "0");
    await userEvent.click(screen.getByRole("button", { name: "Record money out" }));
    expect(POST).not.toHaveBeenCalled();
    expect(screen.getByText(/Enter an amount above/)).toBeInTheDocument();
  });

  it("records an expense with an idempotency key and opens the entry", async () => {
    POST.mockResolvedValue({ data: { id: "e1" } });
    renderForm();
    await userEvent.type(screen.getByLabelText("Amount"), "1,23,450.5");
    await userEvent.selectOptions(screen.getByLabelText(/Category/), "groc");
    await userEvent.click(screen.getByRole("button", { name: "Record money out" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/entries/e1"));
    const [path, options] = POST.mock.calls[0];
    expect(path).toBe("/transactions");
    expect(options.params.header["Idempotency-Key"]).toMatch(/[0-9a-f-]{36}/);
    expect(options.body).toMatchObject({
      kind: "expense",
      amount: { amount: "123450.50", currency: "INR" },
      from_account_id: "hdfc",
      category_id: "groc",
      post: true,
      date: "2026-11-30",
    });
  });

  it("sends a payment reference only when one is typed", async () => {
    POST.mockResolvedValue({ data: { id: "e3" } });
    renderForm();
    await userEvent.type(screen.getByLabelText("Amount"), "10");
    await userEvent.type(screen.getByLabelText(/Payment reference/), " UTR 7788 ");
    await userEvent.click(screen.getByRole("button", { name: "Record money out" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/entries/e3"));
    expect(POST.mock.calls[0][1].body.reference).toBe("UTR 7788");
  });

  it("saves income as a draft into the chosen account", async () => {
    POST.mockResolvedValue({ data: { id: "e2" } });
    renderForm();
    await userEvent.click(screen.getByRole("radio", { name: "Money in" }));
    await userEvent.type(screen.getByLabelText("Amount"), "500");
    await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/entries/e2"));
    expect(POST.mock.calls[0][1].body).toMatchObject({ kind: "income", to_account_id: "hdfc", post: false });
    expect(POST.mock.calls[0][1].body).not.toHaveProperty("category_id");
  });

  it("shows the server's explanation and keeps the same key for a retry", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "This entry is off by ₹100.00." } });
    POST.mockResolvedValueOnce({});
    renderForm();
    await userEvent.type(screen.getByLabelText("Amount"), "450");
    await userEvent.click(screen.getByRole("button", { name: "Record money out" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This entry is off by ₹100.00.");
    await userEvent.click(screen.getByRole("button", { name: "Record money out" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't record this.");
    expect(POST.mock.calls[0][1].params.header["Idempotency-Key"]).toBe(
      POST.mock.calls[1][1].params.header["Idempotency-Key"],
    );
    expect(push).not.toHaveBeenCalled();
  });
});

describe("RecordForm transfers (F01 US3)", () => {
  beforeEach(() => {
    push.mockReset();
    POST.mockReset();
  });

  it("records a one-sided transfer when the other account is left empty", async () => {
    POST.mockResolvedValue({ data: { id: "t1" } });
    renderForm();
    await userEvent.click(screen.getByRole("radio", { name: "Between my accounts" }));
    await userEvent.type(screen.getByLabelText("Amount"), "5000");
    await userEvent.selectOptions(screen.getByLabelText("Moved from"), "hdfc");
    await userEvent.click(screen.getByRole("button", { name: "Record transfer" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/entries/t1"));
    const body = POST.mock.calls[0][1].body;
    expect(body).toMatchObject({ kind: "transfer", from_account_id: "hdfc" });
    expect(body).not.toHaveProperty("to_account_id");
    expect(body).not.toHaveProperty("category_id");
  });

  it("asks for at least one account on a transfer", async () => {
    renderForm();
    await userEvent.click(screen.getByRole("radio", { name: "Between my accounts" }));
    await userEvent.type(screen.getByLabelText("Amount"), "5000");
    await userEvent.click(screen.getByRole("button", { name: "Record transfer" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose at least one");
    expect(POST).not.toHaveBeenCalled();
  });

  it("pays a card bill from an asset account to a liability account", async () => {
    POST.mockResolvedValue({ data: { id: "c1" } });
    renderForm();
    await userEvent.click(screen.getByRole("radio", { name: "Card bill" }));
    expect(screen.queryByLabelText(/Category/)).not.toBeInTheDocument();
    const from = screen.getByLabelText("Paid from");
    const card = screen.getByLabelText("Card");
    expect([...from.querySelectorAll("option")].map((o) => o.textContent)).toEqual(["HDFC Savings", "SBI Savings"]);
    expect([...card.querySelectorAll("option")].map((o) => o.textContent)).toEqual(["ICICI Card"]);
    await userEvent.type(screen.getByLabelText("Amount"), "12000");
    await userEvent.click(screen.getByRole("button", { name: "Record card bill payment" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/entries/c1"));
    expect(POST.mock.calls[0][1].body).toMatchObject({
      kind: "card_payment",
      from_account_id: "hdfc",
      to_account_id: "card",
    });
  });

  it("splits a loan payment into principal and interest", async () => {
    POST.mockResolvedValue({ data: { id: "l1" } });
    renderForm();
    await userEvent.click(screen.getByRole("radio", { name: "Loan payment" }));
    await userEvent.type(screen.getByLabelText("Amount"), "8000");
    await userEvent.type(screen.getByLabelText(/Of this, interest/), "2000");
    await userEvent.selectOptions(screen.getByLabelText(/Interest category/), "groc");
    await userEvent.click(screen.getByRole("button", { name: "Record loan payment" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/entries/l1"));
    expect(POST.mock.calls[0][1].body).toMatchObject({
      kind: "loan_payment",
      amount: { amount: "8000.00" },
      interest_amount: { amount: "2000.00", currency: "INR" },
      category_id: "groc",
    });
  });

  it("refuses an interest amount that is not a number", async () => {
    renderForm();
    await userEvent.click(screen.getByRole("radio", { name: "Loan payment" }));
    await userEvent.type(screen.getByLabelText("Amount"), "8000");
    await userEvent.type(screen.getByLabelText(/Of this, interest/), "lots");
    await userEvent.click(screen.getByRole("button", { name: "Record loan payment" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the interest part");
    expect(POST).not.toHaveBeenCalled();
  });

  it("shows the awaiting badge only for a one-sided transfer", () => {
    const { rerender, container } = render(<AwaitingCounterpartBadge awaiting={true} />);
    expect(screen.getByText("Awaiting the other side")).toBeInTheDocument();
    rerender(<AwaitingCounterpartBadge awaiting={false} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("small components", () => {
  it("shows fact status as icon and word", () => {
    const { rerender } = render(<FactStatusBadge status="Inferred" />);
    expect(screen.getByText("Inferred")).toHaveAttribute("title", expect.stringContaining("Counted in full"));
    rerender(<FactStatusBadge status={null} />);
    expect(screen.getByText("Draft")).toBeInTheDocument();
    rerender(<FactStatusBadge status="Mystery" />);
    expect(screen.getByText("Unknown")).toBeInTheDocument();
  });

  it("renders alerts with and without a body and as a live region", () => {
    const { rerender } = render(<Alert tone="success" title="Done" />);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    rerender(
      <Alert tone="warning" title="Careful" live>
        Body
      </Alert>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("CarefulBody");
  });

  it("renders a busy skeleton with a spoken label", () => {
    render(<Skeleton label="Loading" rows={2} />);
    expect(screen.getByText("Loading")).toHaveClass("sr-only");
  });

  it("formats household dates", () => {
    expect(householdToday(new Date("2026-11-30T20:00:00Z"))).toBe("2026-12-01");
    expect(householdToday()).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    expect(displayDate("2026-11-30")).toBe("30 Nov 2026");
  });
});
