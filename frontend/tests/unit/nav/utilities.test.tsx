import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const f05 = vi.fn();
vi.mock("@/lib/f05", () => ({ f05: (...a: unknown[]) => f05(...a) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));

import { UtilitiesPanel } from "@/components/properties/UtilitiesPanel";
import type { MeterRow } from "@/lib/properties";

const meter = { id: "m1", kind: "sub", utility: "electricity", identifier: "••12", active: true } as MeterRow;

beforeEach(() => f05.mockReset().mockResolvedValue({ ok: true, data: { rate: "8.0000", rate_source: "flat", lines: [{ unit: "Flat 1", amount: "400.00" }] } }));

describe("UtilitiesPanel", () => {
  it("saves a reading on the meter", async () => {
    const user = userEvent.setup();
    render(<UtilitiesPanel propertyId="p1" meters={[meter]} />);
    await user.type(screen.getByLabelText(/Reading date/), "2026-12-01");
    await user.type(document.querySelector('input[name="value"]') as HTMLInputElement, "1520");
    await user.click(screen.getByRole("button", { name: "Save reading" }));
    expect(f05).toHaveBeenCalledWith("POST", "/meters/m1/readings", { reading_date: "2026-12-01", value: "1520" }, expect.any(String));
    expect(await screen.findByText("Reading saved.")).toBeTruthy();
  });
  it("previews tenant charges without keeping them", async () => {
    const user = userEvent.setup();
    render(<UtilitiesPanel propertyId="p1" meters={[meter]} />);
    await user.type(screen.getByLabelText(/Period starts/), "2026-11-01");
    await user.type(screen.getByLabelText(/Period ends/), "2026-11-30");
    await user.type(screen.getByLabelText("Flat rate per unit"), "8");
    await user.click(screen.getByRole("button", { name: "Preview" }));
    const body = f05.mock.calls[0][2] as { dry_run: boolean; flat_rate: string };
    expect(f05.mock.calls[0][1]).toBe("/properties/p1/utility-billing");
    expect(body.dry_run).toBe(true);
    expect(body.flat_rate).toBe("8");
    expect(await screen.findByText(/Rate 8.0000 per unit/)).toBeTruthy();
    expect(screen.getByText(/preview. Nothing has been charged/)).toBeTruthy();
  });
});
