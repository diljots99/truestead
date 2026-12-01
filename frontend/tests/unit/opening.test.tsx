import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const POST = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...args: unknown[]) => POST(...args) },
}));

import { OpeningBalanceForm } from "@/components/ledger/OpeningBalanceForm";

function renderForm(accountType = "asset") {
  return render(<OpeningBalanceForm accountId="acc-1" accountType={accountType} today="2026-11-30" />);
}

describe("OpeningBalanceForm", () => {
  beforeEach(() => {
    refresh.mockReset();
    POST.mockReset();
  });

  it("asks for the balance on a bank account and the amount owed on a card", () => {
    const { unmount } = renderForm("asset");
    expect(screen.getByLabelText("Balance at the start")).toBeInTheDocument();
    unmount();
    renderForm("liability");
    expect(screen.getByLabelText("Amount owed at the start")).toBeInTheDocument();
  });

  it("posts to the financial-account endpoint when it is one", async () => {
    POST.mockResolvedValue({ data: { id: "f1" } });
    render(<OpeningBalanceForm accountId="fa-1" accountType="asset" today="2026-11-30" financial />);
    await userEvent.type(screen.getByLabelText("Balance at the start"), "500");
    await userEvent.click(screen.getByRole("button", { name: "Set opening balance" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(POST.mock.calls[0][0]).toBe("/financial-accounts/{accountId}/opening-balance");
    expect(POST.mock.calls[0][1].body).toEqual({ date: "2026-11-30", amount: { amount: "500.00", currency: "INR" } });
  });

  it("refuses a missing or zero amount without calling the server", async () => {
    renderForm();
    await userEvent.click(screen.getByRole("button", { name: "Set opening balance" }));
    expect(screen.getByText(/Enter an amount above/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Balance at the start"), "0");
    await userEvent.click(screen.getByRole("button", { name: "Set opening balance" }));
    expect(POST).not.toHaveBeenCalled();
    await userEvent.type(screen.getByLabelText("Balance at the start"), "5");
    expect(screen.queryByText(/Enter an amount above/)).not.toBeInTheDocument();
  });

  it("posts the opening balance with an idempotency key and refreshes the page", async () => {
    POST.mockResolvedValue({ data: { id: "e1" } });
    renderForm();
    await userEvent.type(screen.getByLabelText("Balance at the start"), "25,000");
    await userEvent.click(screen.getByRole("button", { name: "Set opening balance" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const [path, options] = POST.mock.calls[0];
    expect(path).toBe("/ledger-accounts/{accountId}/opening-balance");
    expect(options.params.path.accountId).toBe("acc-1");
    expect(options.params.header["Idempotency-Key"]).toMatch(/[0-9a-f-]{36}/);
    expect(options.body).toEqual({ as_of: "2026-11-30", amount: { amount: "25000.00", currency: "INR" } });
  });

  it("shows the server's explanation and does not refresh", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "Home account already has an opening balance." } });
    POST.mockResolvedValueOnce({});
    renderForm();
    await userEvent.type(screen.getByLabelText("Balance at the start"), "100");
    await userEvent.click(screen.getByRole("button", { name: "Set opening balance" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already has an opening balance");
    await userEvent.click(screen.getByRole("button", { name: "Set opening balance" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't set the opening balance");
    expect(refresh).not.toHaveBeenCalled();
  });
});
