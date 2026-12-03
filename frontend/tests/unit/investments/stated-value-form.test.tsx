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

import { StatedValueForm } from "@/components/investments/StatedValueForm";

async function fill(asOf: string, amount: string, kind: string, basis = "") {
  const user = userEvent.setup();
  if (asOf) await user.type(screen.getByLabelText("As of"), asOf);
  if (amount) await user.type(screen.getByLabelText("Value (₹)"), amount);
  await user.selectOptions(screen.getByLabelText("Where it comes from"), kind);
  if (basis) await user.type(screen.getByLabelText("What the estimate is based on"), basis);
  await user.click(screen.getByRole("button", { name: "Save the value" }));
}

describe("StatedValueForm", () => {
  beforeEach(() => {
    POST.mockReset();
    refresh.mockReset();
  });

  it("asks for a date and a readable value first", async () => {
    render(<StatedValueForm holdingId="h1" />);
    await fill("", "abc", "statement");
    expect(await screen.findByText(/Enter the date and the value/)).toBeInTheDocument();
    expect(POST).not.toHaveBeenCalled();
  });

  it("needs a basis for an estimate", async () => {
    render(<StatedValueForm holdingId="h1" />);
    await fill("2026-11-01", "5000", "owner_estimate");
    expect(await screen.findByText("Say what your estimate is based on.")).toBeInTheDocument();
    expect(POST).not.toHaveBeenCalled();
  });

  it("sends an estimate with its basis and refreshes", async () => {
    POST.mockResolvedValue({ data: {}, error: undefined });
    render(<StatedValueForm holdingId="h1" />);
    await fill("2026-11-01", "5,000", "owner_estimate", "last funding round");
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const [, init] = POST.mock.calls[0];
    expect(init.body).toEqual({
      as_of: "2026-11-01",
      amount: "5000.00",
      source_kind: "owner_estimate",
      basis_note: "last funding round",
    });
    expect(init.params.path).toEqual({ holdingId: "h1" });
  });

  it("sends a statement value without a basis note", async () => {
    POST.mockResolvedValue({ data: {}, error: undefined });
    render(<StatedValueForm holdingId="h1" />);
    await fill("2026-11-01", "100", "statement");
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(POST.mock.calls[0][1].body.basis_note).toBeUndefined();
  });

  it("shows what went wrong", async () => {
    POST.mockResolvedValue({ data: undefined, error: { detail: "No such holding." } });
    render(<StatedValueForm holdingId="h1" />);
    await fill("2026-11-01", "100", "statement");
    expect(await screen.findByText("No such holding.")).toBeInTheDocument();
    expect(refresh).not.toHaveBeenCalled();
  });
});
