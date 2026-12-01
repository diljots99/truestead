import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const PUT = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { PUT: (...a: unknown[]) => PUT(...a) },
}));

import { MatchingSettingsForm } from "@/components/accounts/MatchingSettingsForm";

const SETTINGS = {
  transfer_window_days: 3,
  fee_tolerance_amount: { amount: "500.00", currency: "INR" },
  fee_tolerance_pct: "1.00",
  fx_tolerance_pct: "3.00",
};

beforeEach(() => {
  [refresh, PUT].forEach((m) => m.mockReset());
});

describe("MatchingSettingsForm", () => {
  it("explains each setting and saves them as text amounts", async () => {
    PUT.mockResolvedValue({ data: SETTINGS });
    render(<MatchingSettingsForm settings={SETTINGS as never} canEdit />);
    expect(screen.getByText(/dated this many days apart or fewer/)).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Days apart"));
    await userEvent.type(screen.getByLabelText("Days apart"), "5");
    await userEvent.clear(screen.getByLabelText("Largest bank fee (₹)"));
    await userEvent.type(screen.getByLabelText("Largest bank fee (₹)"), "1,000");
    await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(PUT.mock.calls[0][1].body).toEqual({
      transfer_window_days: 5,
      fee_tolerance_amount: { amount: "1000.00", currency: "INR" },
      fee_tolerance_pct: "1.00",
      fx_tolerance_pct: "3.00",
    });
    expect(screen.getByText("Saved")).toBeInTheDocument();
  });

  it("checks the days, the amount and the percentages before sending", async () => {
    render(<MatchingSettingsForm settings={SETTINGS as never} canEdit />);
    const save = () => userEvent.click(screen.getByRole("button", { name: "Save settings" }));
    await userEvent.clear(screen.getByLabelText("Days apart"));
    await userEvent.type(screen.getByLabelText("Days apart"), "11");
    await save();
    expect(await screen.findByRole("alert")).toHaveTextContent("from 0 to 10");
    await userEvent.clear(screen.getByLabelText("Days apart"));
    await userEvent.type(screen.getByLabelText("Days apart"), "2.5");
    await save();
    expect(await screen.findByRole("alert")).toHaveTextContent("whole number of days");
    await userEvent.clear(screen.getByLabelText("Days apart"));
    await userEvent.type(screen.getByLabelText("Days apart"), "0");
    await userEvent.clear(screen.getByLabelText("Largest bank fee (₹)"));
    await userEvent.type(screen.getByLabelText("Largest bank fee (₹)"), "lots");
    await save();
    expect(await screen.findByRole("alert")).toHaveTextContent("most a bank fee can be");
    await userEvent.clear(screen.getByLabelText("Largest bank fee (₹)"));
    await userEvent.type(screen.getByLabelText("Largest bank fee (₹)"), "50");
    await userEvent.clear(screen.getByLabelText("Largest bank fee (%)"));
    await userEvent.type(screen.getByLabelText("Largest bank fee (%)"), "1.234");
    await save();
    expect(await screen.findByRole("alert")).toHaveTextContent("percentages like 1 or 2.5");
    expect(PUT).not.toHaveBeenCalled();
  });

  it("shows the server's answer when saving fails", async () => {
    PUT.mockResolvedValueOnce({ error: { detail: "Only the owner can do that." } }).mockResolvedValueOnce({ error: {} });
    render(<MatchingSettingsForm settings={SETTINGS as never} canEdit />);
    await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Only the owner can do that.");
    await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't save the settings");
  });

  it("is read-only for members", () => {
    render(<MatchingSettingsForm settings={SETTINGS as never} canEdit={false} />);
    expect(screen.getByLabelText("Days apart")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Save settings" })).not.toBeInTheDocument();
    expect(screen.getByText(/Only the household owner can change these/)).toBeInTheDocument();
  });
});
