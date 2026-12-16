import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const POST = vi.fn();
vi.mock("@/lib/api/client", () => ({
  api: { POST: (...a: unknown[]) => POST(...a) },
  csrfToken: () => "t",
  newIdempotencyKey: () => "k",
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }) }));

import { BulkCategorise } from "@/components/ledger/BulkCategorise";
import { ToastProvider } from "@/components/ui/Toast";

const rows = [
  { entryId: "e1", lineNo: 1, summary: "Cafe", date: "2026-12-01", kind: "expense" as const, amount: undefined },
  { entryId: "e2", lineNo: 1, summary: "Shop", date: "2026-12-02", kind: "expense" as const, amount: undefined },
];
const categories = [{ id: "c1", name: "Food", kind: "expense" as const, active: true }];

beforeEach(() => POST.mockReset().mockResolvedValue({ error: undefined }));

describe("bulk categorise undo", () => {
  it("offers Undo that sends the lines back to Uncategorised", async () => {
    const user = userEvent.setup();
    render(
      <ToastProvider>
        <BulkCategorise rows={rows} categories={categories} uncategorised={{ expense: "u-e", income: "u-i" }} />
      </ToastProvider>,
    );
    await user.click(screen.getByLabelText("Select all"));
    await user.selectOptions(screen.getByLabelText("Category"), "c1");
    await user.click(screen.getByRole("button", { name: "Categorise 2" }));
    await user.click(await screen.findByRole("button", { name: "Undo" }));
    expect(POST).toHaveBeenCalledTimes(2);
    const body = POST.mock.calls[1][1].body as { items: { category_id: string }[] };
    expect(body.items.map((i) => i.category_id)).toEqual(["u-e", "u-e"]);
  });
  it("has no Undo in the old design (no provider, no ids)", async () => {
    const user = userEvent.setup();
    render(<BulkCategorise rows={rows} categories={categories} />);
    await user.click(screen.getByLabelText("Select all"));
    await user.selectOptions(screen.getByLabelText("Category"), "c1");
    await user.click(screen.getByRole("button", { name: "Categorise 2" }));
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
  });
  it("says when the Undo could not be saved", async () => {
    const user = userEvent.setup();
    render(
      <ToastProvider>
        <BulkCategorise rows={rows} categories={categories} uncategorised={{ expense: "u-e", income: "u-i" }} />
      </ToastProvider>,
    );
    await user.click(screen.getByLabelText("Select all"));
    await user.selectOptions(screen.getByLabelText("Category"), "c1");
    await user.click(screen.getByRole("button", { name: "Categorise 2" }));
    POST.mockResolvedValueOnce({ error: {} });
    await user.click(await screen.findByRole("button", { name: "Undo" }));
    expect(await screen.findByText(/Couldn't undo/)).toBeInTheDocument();
  });
});
