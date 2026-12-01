import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const POST = vi.fn();
const GET = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...args: unknown[]) => POST(...args), GET: (...args: unknown[]) => GET(...args) },
}));

import { ExpectedList } from "@/components/ledger/ExpectedList";
import { RecurringForm } from "@/components/ledger/RecurringForm";

const ACCOUNTS = [
  { id: "hdfc", name: "HDFC Savings", type: "asset" },
  { id: "card", name: "ICICI Card", type: "liability" },
  { id: "exp", name: "Household expenses", type: "expense" },
];

const ROWS = [
  { id: "a", name: "Rent", occurrence_date: "2026-11-05", state: "overdue", expected_amount: { amount: "15000.00", currency: "INR" } },
  { id: "b", name: "Rent", occurrence_date: "2026-12-05", state: "upcoming", expected_amount: { amount: "15000.00", currency: "INR" } },
  { id: "c", name: "Electricity", occurrence_date: "2026-12-10", state: "upcoming", expected_amount: null },
  {
    id: "d",
    name: "Rent",
    occurrence_date: "2026-10-05",
    state: "fulfilled",
    expected_amount: { amount: "15000.00", currency: "INR" },
    difference: { amount: "500.00", currency: "INR" },
  },
  { id: "e", name: "Rent", occurrence_date: "2026-09-05", state: "skipped", expected_amount: { amount: "15000.00", currency: "INR" } },
] as const;

beforeEach(() => {
  refresh.mockReset();
  POST.mockReset();
  GET.mockReset();
});

describe("ExpectedList", () => {
  it("labels every row as expected, shows unknown amounts as Unknown, and overdue as not matched", () => {
    render(<ExpectedList rows={ROWS as never} />);
    expect(screen.getAllByText(/^Expected /)).toHaveLength(5);
    expect(screen.getByText("Overdue: not matched yet")).toBeInTheDocument();
    expect(screen.getByText("Matched")).toBeInTheDocument();
    expect(screen.getByText("Skipped")).toBeInTheDocument();
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.getByText(/Actual was/)).toBeInTheDocument();
    // only open rows offer actions
    expect(screen.getAllByRole("button", { name: "Skip this one" })).toHaveLength(3);
  });

  it("says so when nothing is expected", () => {
    render(<ExpectedList rows={[]} />);
    expect(screen.getByText(/Nothing expected yet/)).toBeInTheDocument();
  });

  it("matches an occurrence to a recorded payment with an idempotency key", async () => {
    GET.mockResolvedValue({ data: { results: [{ id: "e9", date: "2026-11-06", plain_summary: "Paid ₹15,000.00 for Rent" }, { id: "e8", description: "Other" }] } });
    POST.mockResolvedValue({ data: {} });
    render(<ExpectedList rows={[ROWS[0]] as never} />);
    await userEvent.click(screen.getByRole("button", { name: "Match to a payment" }));
    await userEvent.click(await screen.findByRole("button", { name: "Confirm match" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose the payment");
    await userEvent.selectOptions(screen.getByLabelText("Recorded payment"), "e9");
    await userEvent.click(screen.getByRole("button", { name: "Confirm match" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const [path, options] = POST.mock.calls[0];
    expect(path).toBe("/expected-entries/{expectedId}/confirm");
    expect(options.params.path.expectedId).toBe("a");
    expect(options.params.header["Idempotency-Key"]).toMatch(/[0-9a-f-]{36}/);
    expect(options.body).toEqual({ entry_id: "e9" });
  });

  it("can be cancelled and reports a server refusal and a failed load", async () => {
    GET.mockResolvedValueOnce({ error: {} });
    render(<ExpectedList rows={[ROWS[0]] as never} />);
    await userEvent.click(screen.getByRole("button", { name: "Match to a payment" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load your recent entries");
    GET.mockResolvedValueOnce({ data: {} });
    await userEvent.click(screen.getByRole("button", { name: "Match to a payment" }));
    POST.mockResolvedValueOnce({ error: { detail: "That entry already confirms another expected item." } });
    await userEvent.click(await screen.findByRole("button", { name: "Confirm match" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("button", { name: "Match to a payment" })).toBeInTheDocument();
    GET.mockResolvedValueOnce({ data: { results: [{ id: "e9", description: "x" }] } });
    await userEvent.click(screen.getByRole("button", { name: "Match to a payment" }));
    await userEvent.selectOptions(await screen.findByLabelText("Recorded payment"), "e9");
    await userEvent.click(screen.getByRole("button", { name: "Confirm match" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already confirms another expected item");
    expect(refresh).not.toHaveBeenCalled();
  });

  it("skips one occurrence and refreshes, or explains the failure", async () => {
    POST.mockResolvedValueOnce({ error: {} });
    POST.mockResolvedValueOnce({ data: {} });
    render(<ExpectedList rows={[ROWS[1]] as never} />);
    await userEvent.click(screen.getByRole("button", { name: "Skip this one" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't skip it");
    await userEvent.click(screen.getByRole("button", { name: "Skip this one" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(POST.mock.calls[1][0]).toBe("/expected-entries/{expectedId}/skip");
  });
});

describe("RecurringForm", () => {
  it("adds a monthly rent due on the 5th", async () => {
    POST.mockResolvedValue({ data: { id: "r1" } });
    render(<RecurringForm accounts={ACCOUNTS} today="2026-11-30" />);
    await userEvent.type(screen.getByLabelText("Name"), "Rent");
    await userEvent.type(screen.getByLabelText("Amount"), "15,000");
    await userEvent.type(screen.getByLabelText(/Due on day/), "5");
    await userEvent.click(screen.getByRole("button", { name: "Add recurring item" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const [path, options] = POST.mock.calls[0];
    expect(path).toBe("/recurring-items");
    expect(options.params.header["Idempotency-Key"]).toMatch(/[0-9a-f-]{36}/);
    expect(options.body).toMatchObject({
      name: "Rent",
      kind: "expense",
      amount: { amount: "15000.00", currency: "INR" },
      from_account_id: "hdfc",
      frequency: "monthly",
      anchor_day: 5,
      start_date: "2026-11-30",
      end_date: null,
    });
    expect(options.body).not.toHaveProperty("to_account_id");
  });

  it("needs an amount unless it changes each time, then sends an unknown amount", async () => {
    POST.mockResolvedValue({ data: {} });
    render(<RecurringForm accounts={ACCOUNTS} today="2026-11-30" />);
    await userEvent.click(screen.getByRole("button", { name: "Add recurring item" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the amount");
    expect(POST).not.toHaveBeenCalled();
    await userEvent.click(screen.getByLabelText("The amount changes each time"));
    expect(screen.getByLabelText("Amount")).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Add recurring item" }));
    await waitFor(() => expect(POST).toHaveBeenCalled());
    expect(POST.mock.calls[0][1].body.amount).toBeNull();
  });

  it("shows the account fields each kind needs and the interval for every-N patterns", async () => {
    render(<RecurringForm accounts={ACCOUNTS} today="2026-11-30" />);
    expect(screen.getByLabelText("Paid from")).toBeInTheDocument();
    expect(screen.queryByLabelText("Received into")).not.toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("What is it"), "income");
    expect(screen.getByLabelText("Received into")).toBeInTheDocument();
    expect(screen.queryByLabelText("Paid from")).not.toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("What is it"), "transfer");
    expect(screen.getByLabelText("Moved from")).toBeInTheDocument();
    expect(screen.getByLabelText("Moved to")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("How often"), "every_n_days");
    expect(screen.getByLabelText("Every how many days")).toBeInTheDocument();
    expect(screen.queryByLabelText(/Due on day/)).not.toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("How often"), "every_n_months");
    expect(screen.getByLabelText("Every how many months")).toBeInTheDocument();
    expect(screen.getByLabelText(/Due on day/)).toBeInTheDocument();
  });

  it("shows the server's explanation", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "The end date can't be before the start date." } });
    POST.mockResolvedValueOnce({ error: {} });
    render(<RecurringForm accounts={ACCOUNTS} today="2026-11-30" />);
    await userEvent.type(screen.getByLabelText("Amount"), "100");
    await userEvent.click(screen.getByRole("button", { name: "Add recurring item" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("end date can't be before");
    await userEvent.click(screen.getByRole("button", { name: "Add recurring item" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't save this");
    expect(refresh).not.toHaveBeenCalled();
  });
});
