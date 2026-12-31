import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const POST = vi.fn();
const refresh = vi.fn();
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...a: unknown[]) => POST(...a) },
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh }) }));
vi.mock("@/components/ui/DatePresetSelect", () => ({
  DatePresetSelect: ({ onPick }: { onPick: (r: { from: string; to: string }) => void }) => (
    <button type="button" onClick={() => onPick({ from: "2026-11-01", to: "2026-11-30" })}>
      pick range
    </button>
  ),
}));

import { Transactions } from "@/components/transactions/Transactions";
import { NO_FILTERS } from "@/lib/transactions";

const money = (amount: string) => ({ amount, currency: "INR" });
const line = (side: string, amount: string, category?: Record<string, unknown>) => ({
  side,
  line_no: 1,
  account_label: side,
  amount: money(amount),
  category: category ?? null,
});
const entry = (id: string, lines: unknown[], over: Record<string, unknown> = {}) =>
  ({ id, state: "posted", kind: "expense", date: "2026-11-02", description: id, lines, ...over }) as never;
const cat = { name: "Food", tag_version: 1 };
const initial = [
  entry("spend", [line("D", "10.00", cat), line("C", "10.00")]),
  entry("earn", [line("D", "20.00"), line("C", "20.00", cat)], { kind: "income", date: null }),
  entry("move", [line("D", "5.00"), line("C", "5.00")], { kind: "transfer" }),
];

beforeEach(() => {
  POST.mockReset();
  refresh.mockReset();
  POST.mockResolvedValue({ error: undefined });
});

describe("transactions, new design", () => {
  const view = () =>
    render(
      <Transactions
        filters={{ ...NO_FILTERS, view: "uncategorised" }}
        accounts={[]}
        categories={[{ value: "c1", label: "Groceries" }]}
        initial={initial}
        next={null}
        presetsToday="2026-12-16"
      />,
    );
  const row = (id: string) => screen.getByRole("checkbox", { name: `Select row ${id}` });
  const choose = async (user: ReturnType<typeof userEvent.setup>) => {
    await user.selectOptions(screen.getByLabelText("Category for selected"), "c1");
    await user.click(screen.getByRole("button", { name: "Set category" }));
  };

  it("sets one category on the selected rows and leaves transfers alone", async () => {
    const user = userEvent.setup();
    view();
    expect(screen.getByRole("link", { name: "Needs a category" })).toBeInTheDocument();
    await user.click(row("move"));
    await choose(user);
    expect(screen.getByText(/None of the selected transactions/)).toBeInTheDocument();
    expect(POST).not.toHaveBeenCalled();
    await user.click(row("spend"));
    POST.mockResolvedValueOnce({ error: {} });
    await choose(user);
    expect(screen.getByText("Couldn't set the category. Nothing was changed.")).toBeInTheDocument();
    await choose(user);
    expect(screen.getByText(/Set the category on 1 transaction; 1 left alone/)).toBeInTheDocument();
    expect(refresh).toHaveBeenCalled();
    await user.click(row("spend"));
    await user.click(row("earn"));
    await choose(user);
    expect(screen.getByText("Set the category on 2 transactions.")).toBeInTheDocument();
    await user.click(row("spend"));
    await user.click(screen.getByRole("button", { name: "Clear selection" }));
    expect(screen.queryByText("1 selected")).toBeNull();
  });

  it("exports the rows and applies a quick date range", async () => {
    const user = userEvent.setup();
    const create = vi.fn((blob: Blob) => (blob ? "blob:x" : ""));
    const revoke = vi.fn();
    Object.assign(URL, { createObjectURL: create, revokeObjectURL: revoke });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    view();
    await user.click(screen.getByRole("button", { name: "Export CSV" }));
    expect(click).toHaveBeenCalled();
    expect(revoke).toHaveBeenCalledWith("blob:x");
    await user.click(screen.getByRole("button", { name: "Search and filter" }));
    fireEvent.click(screen.getByRole("button", { name: "pick range" }));
    expect(screen.getByLabelText("From")).toHaveValue("2026-11-01");
    click.mockRestore();
  });
});
