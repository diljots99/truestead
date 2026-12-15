import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const POST = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), back: vi.fn(), refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...args: unknown[]) => POST(...args) },
}));

import { ReviewPane } from "@/components/triage/ReviewPane";

const rows = [
  { entryId: "e1", lineNo: 1, summary: "Swiggy order", date: "2026-12-10", kind: "expense" as const, amount: { amount: "450.00", currency: "INR" } },
  { entryId: "e2", lineNo: 1, summary: "Metro card", date: "2026-12-09", kind: "expense" as const, amount: { amount: "200.00", currency: "INR" } },
];
const categories = [
  { id: "food", name: "Food delivery", kind: "expense", active: true },
  { id: "tr", name: "Transport", kind: "expense", active: true },
] as never;

beforeEach(() => {
  POST.mockReset();
  POST.mockResolvedValue({ error: undefined });
  refresh.mockReset();
});

describe("ReviewPane", () => {
  it("shows the list and categorises the chosen line with one tap", async () => {
    render(<ReviewPane rows={rows} categories={categories} uncategorised={{ expense: "u", income: "u" }} />);
    expect(screen.getByText("2 waiting")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: /Food delivery/ }));
    await waitFor(() => expect(POST).toHaveBeenCalled());
    expect(POST.mock.calls[0][1].body.items).toEqual([{ entry_id: "e1", line_no: 1, category_id: "food" }]);
  }, 20000);

  it("moves with J and categorises with a number key", async () => {
    const user = userEvent.setup();
    render(<ReviewPane rows={rows} categories={categories} uncategorised={{ expense: "u", income: "u" }} />);
    await user.keyboard("j2");
    await waitFor(() => expect(POST).toHaveBeenCalled());
    expect(POST.mock.calls[0][1].body.items[0]).toMatchObject({ entry_id: "e2", category_id: "tr" });
  }, 20000);
});
