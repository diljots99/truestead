import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const f05 = vi.fn();
vi.mock("@/lib/f05", () => ({ f05: (...a: unknown[]) => f05(...a) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));

import { DepositPanel } from "@/components/properties/DepositPanel";

beforeEach(() => f05.mockReset().mockResolvedValue({ ok: true, data: { refund: "40000.00", shortfall: "0.00" } }));

describe("DepositPanel", () => {
  it("asks again before settling, and settling is not sent until confirmed", async () => {
    const user = userEvent.setup();
    render(<DepositPanel tenancyId="t1" held="50000.00" />);
    await user.click(screen.getByRole("button", { name: "Settle the deposit" }));
    expect(f05).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "No, go back" }));
    await user.click(screen.getByRole("button", { name: "Settle the deposit" }));
    await user.click(screen.getByRole("button", { name: "Yes, settle" }));
    expect(f05).toHaveBeenCalledWith("POST", "/tenancies/t1/move-out/settle", {}, expect.any(String));
    expect(await screen.findByText(/Refund/)).toBeTruthy();
  });
  it("starts move-out with its deductions", async () => {
    const user = userEvent.setup();
    render(<DepositPanel tenancyId="t1" held="0" />);
    await user.type(screen.getByLabelText(/Moved out on/), "2026-12-10");
    await user.type(screen.getByLabelText("Deduction for"), "Painting");
    await user.type(screen.getByLabelText("Deduction amount"), "5000");
    await user.click(screen.getByRole("button", { name: "Add deduction" }));
    await user.click(screen.getByRole("button", { name: "Start move-out" }));
    const body = f05.mock.calls[0][2] as { moved_out_on: string; deductions: unknown[] };
    expect(f05.mock.calls[0][1]).toBe("/tenancies/t1/move-out");
    expect(body.moved_out_on).toBe("2026-12-10");
    expect(body.deductions).toEqual([{ kind: "Painting", amount: "5000" }]);
  });
});
