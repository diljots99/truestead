import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const POST = vi.fn();
const PUT = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...args: unknown[]) => POST(...args), PUT: (...args: unknown[]) => PUT(...args) },
}));

import { monthName, PeriodsManager } from "@/components/ledger/PeriodsManager";

const PERIODS = [
  { month: "2026-11", state: "open", fully_reconciled: true },
  { month: "2026-10", state: "locked", fully_reconciled: false },
  { month: "2026-09", state: "open", fully_reconciled: false },
] as const;

beforeEach(() => {
  refresh.mockReset();
  POST.mockReset();
  PUT.mockReset();
});

describe("PeriodsManager", () => {
  it("names months in words", () => {
    expect(monthName("2026-10")).toBe("October 2026");
    expect(monthName("2026-12")).toBe("December 2026");
  });

  it("explains that locking is off and offers no lock buttons", () => {
    render(<PeriodsManager enabled={false} periods={PERIODS as never} />);
    expect(screen.getByText("Month locking is off")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Lock / })).not.toBeInTheDocument();
    expect(screen.getByText("Locked")).toBeInTheDocument();
    expect(screen.getAllByText("Open")).toHaveLength(2);
  });

  it("turns locking on and refreshes", async () => {
    PUT.mockResolvedValue({ data: { enabled: true } });
    render(<PeriodsManager enabled={false} periods={[]} />);
    expect(screen.getByText(/No months to show yet/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Turn month locking on" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(PUT.mock.calls[0][1].body).toEqual({ enabled: true });
  });

  it("locks an open month and suggests it when every account is reconciled", async () => {
    POST.mockResolvedValue({ data: {} });
    render(<PeriodsManager enabled={true} periods={PERIODS as never} />);
    expect(screen.getByText(/Every account is reconciled/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Lock November 2026" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(POST.mock.calls[0][0]).toBe("/periods/{month}/lock");
    expect(POST.mock.calls[0][1].params.path.month).toBe("2026-11");
    expect(POST.mock.calls[0][1].params.header["Idempotency-Key"]).toMatch(/[0-9a-f-]{36}/);
  });

  it("turns locking off", async () => {
    PUT.mockResolvedValue({ data: {} });
    render(<PeriodsManager enabled={true} periods={[]} />);
    expect(screen.getByText("Month locking is on")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Turn month locking off" }));
    await waitFor(() => expect(PUT.mock.calls[0][1].body).toEqual({ enabled: false }));
  });

  it("asks for a reason before unlocking, then unlocks with it", async () => {
    POST.mockResolvedValue({ data: {} });
    render(<PeriodsManager enabled={true} periods={PERIODS as never} />);
    await userEvent.click(screen.getByRole("button", { name: "Unlock" }));
    await userEvent.click(screen.getByRole("button", { name: "Unlock month" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Say why you are unlocking");
    expect(POST).not.toHaveBeenCalled();
    await userEvent.type(screen.getByLabelText(/Why are you unlocking October 2026/), "late bill");
    await userEvent.click(screen.getByRole("button", { name: "Unlock month" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(POST.mock.calls[0][0]).toBe("/periods/{month}/unlock");
    expect(POST.mock.calls[0][1].body).toEqual({ reason: "late bill" });
  });

  it("can cancel an unlock", async () => {
    render(<PeriodsManager enabled={true} periods={PERIODS as never} />);
    await userEvent.click(screen.getByRole("button", { name: "Unlock" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByLabelText(/Why are you unlocking/)).not.toBeInTheDocument();
  });

  it("sends you to confirm it's you when re-authentication is needed", async () => {
    POST.mockResolvedValue({ error: { code: "reauthentication_required", detail: "Re-authenticate and try again." } });
    render(<PeriodsManager enabled={true} periods={PERIODS as never} />);
    await userEvent.click(screen.getByRole("button", { name: "Unlock" }));
    await userEvent.type(screen.getByLabelText(/Why are you unlocking/), "late bill");
    await userEvent.click(screen.getByRole("button", { name: "Unlock month" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Please confirm it's you");
    expect(screen.getByRole("link", { name: "Confirm it's you" })).toHaveAttribute(
      "href",
      "/api/auth/reauthenticate/?next=/settings/periods",
    );
    expect(refresh).not.toHaveBeenCalled();
  });

  it("explains other failures with the server's words or a fallback", async () => {
    PUT.mockResolvedValueOnce({ error: {} });
    POST.mockResolvedValueOnce({ error: { detail: "2026-11 is already locked." } });
    POST.mockResolvedValueOnce({ error: {} });
    render(<PeriodsManager enabled={true} periods={PERIODS as never} />);
    await userEvent.click(screen.getByRole("button", { name: "Turn month locking off" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't change the setting");
    await userEvent.click(screen.getByRole("button", { name: "Lock November 2026" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already locked");
    await userEvent.click(screen.getByRole("button", { name: "Unlock" }));
    await userEvent.type(screen.getByLabelText(/Why are you unlocking/), "x");
    await userEvent.click(screen.getByRole("button", { name: "Unlock month" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't unlock the month");
    expect(refresh).not.toHaveBeenCalled();
  });
});
