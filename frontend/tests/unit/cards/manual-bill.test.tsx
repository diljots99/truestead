import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const POST = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...a: unknown[]) => POST(...a) },
}));

import { ManualBillForm } from "@/components/cards/ManualBillForm";

async function fill(statement: string, due: string, total: string, minimum: string) {
  const user = userEvent.setup();
  if (statement) await user.type(screen.getByLabelText("Statement date"), statement);
  if (due) await user.type(screen.getByLabelText("Due date"), due);
  if (total) await user.type(screen.getByLabelText("Total due (₹)"), total);
  if (minimum) await user.type(screen.getByLabelText("Minimum due (₹)"), minimum);
  await user.click(screen.getByRole("button", { name: "Save the bill" }));
}

describe("ManualBillForm", () => {
  beforeEach(() => {
    POST.mockReset();
    refresh.mockReset();
  });

  it("asks for both dates before anything is sent", async () => {
    render(<ManualBillForm accountId="c1" />);
    await fill("", "", "100.00", "10.00");
    expect(await screen.findByText(/Enter the statement date and the due date/)).toBeInTheDocument();
    expect(POST).not.toHaveBeenCalled();
  });

  it("asks for readable amounts", async () => {
    render(<ManualBillForm accountId="c1" />);
    await fill("2026-11-18", "2026-12-07", "abc", "10.00");
    expect(await screen.findByText(/Enter the total due and the minimum due/)).toBeInTheDocument();
    expect(POST).not.toHaveBeenCalled();
  });

  it("sends the bill with exact amounts and refreshes", async () => {
    POST.mockResolvedValue({ data: {}, error: undefined });
    render(<ManualBillForm accountId="c1" />);
    await fill("2026-11-18", "2026-12-07", "23,460", "1180.5");
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const [, init] = POST.mock.calls[0];
    expect(init.body).toEqual({
      statement_date: "2026-11-18",
      due_date: "2026-12-07",
      total_due: { amount: "23460.00", currency: "INR" },
      minimum_due: { amount: "1180.50", currency: "INR" },
    });
    expect(init.params.path).toEqual({ accountId: "c1" });
    expect(init.params.header["Idempotency-Key"]).toBeTruthy();
  });

  it("shows what went wrong and keeps the form", async () => {
    POST.mockResolvedValue({
      data: undefined,
      error: { detail: "The due date can't be before the statement date." },
    });
    render(<ManualBillForm accountId="c1" />);
    await fill("2026-11-18", "2026-12-07", "100", "10");
    expect(await screen.findByText("The due date can't be before the statement date.")).toBeInTheDocument();
    expect(refresh).not.toHaveBeenCalled();
  });
});
