import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
const POST = vi.fn();
const GET = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...args: unknown[]) => POST(...args), GET: (...args: unknown[]) => GET(...args) },
}));

import { SplitEditor } from "@/components/SplitEditor";
import { unplaced } from "@/lib/format/money";

const ACCOUNTS = [
  { id: "hdfc", name: "HDFC Savings", type: "asset" },
  { id: "exp", name: "Household expenses", type: "expense" },
];
const CATEGORIES = [
  { id: "groc", name: "Groceries", kind: "expense", active: true },
  { id: "old", name: "Old", kind: "expense", active: false },
  { id: "sal", name: "Salary", kind: "income", active: true },
];
const PEOPLE = [{ id: "asha", display_name: "Asha" }];

function renderEditor() {
  return render(<SplitEditor accounts={ACCOUNTS} categories={CATEGORIES} people={PEOPLE} today="2026-11-30" />);
}

describe("unplaced", () => {
  it("is the exact difference, ignoring blank or unreadable parts", () => {
    expect(unplaced("3200.00", ["2,500", "500", "x", ""])).toBe("200.00");
    expect(unplaced("100.00", ["80", "30"])).toBe("-10.00");
    expect(unplaced("0.30", ["0.10", "0.20"])).toBe("0.00");
  });
});

describe("SplitEditor", () => {
  beforeEach(() => {
    push.mockReset();
    POST.mockReset();
    GET.mockReset();
  });

  it("shows what is left to place and enables recording only when it is zero", async () => {
    renderEditor();
    expect(screen.getByRole("status")).toHaveTextContent("Enter the total");
    expect(screen.getByRole("button", { name: "Record split payment" })).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Total paid"), "3200");
    await userEvent.type(screen.getByLabelText("Part 1 amount"), "2500");
    await userEvent.type(screen.getByLabelText("Part 2 amount"), "500");
    expect(screen.getByRole("status")).toHaveTextContent("Still to place: ₹200.00");
    await userEvent.click(screen.getByRole("button", { name: "Add a part" }));
    await userEvent.type(screen.getByLabelText("Part 3 amount"), "200");
    expect(screen.getByRole("status")).toHaveTextContent("The parts add up to the total");
    expect(screen.getByRole("button", { name: "Record split payment" })).toBeEnabled();
    await userEvent.type(screen.getByLabelText("Part 3 amount"), "0");
    expect(screen.getByRole("status")).toHaveTextContent("more than the total");
  });

  it("offers only active expense categories and keeps category and owed-by exclusive", async () => {
    renderEditor();
    const select = screen.getByLabelText("Part 1 category");
    expect([...select.querySelectorAll("option")].map((o) => o.textContent)).toEqual([
      "Uncategorised: decide later",
      "Groceries",
    ]);
    await userEvent.selectOptions(select, "groc");
    await userEvent.selectOptions(screen.getByLabelText("Part 1 owed back by"), "asha");
    expect(select).toBeDisabled();
    expect(select).toHaveValue("");
  });

  it("shares evenly and says which part carries the extra paisa", async () => {
    GET.mockResolvedValue({
      data: { parts: [{ amount: "33.33" }, { amount: "33.33" }, { amount: "33.34" }], adjusted_index: 2 },
    });
    renderEditor();
    await userEvent.type(screen.getByLabelText("Total paid"), "100");
    await userEvent.click(screen.getByRole("button", { name: "Add a part" }));
    await userEvent.click(screen.getByRole("button", { name: "Share evenly" }));
    await waitFor(() => expect(screen.getByLabelText("Part 3 amount")).toHaveValue("33.34"));
    expect(GET.mock.calls[0][0]).toBe("/transactions/split-preview");
    expect(GET.mock.calls[0][1].params.query).toEqual({ amount: "100.00", count: 3 });
    expect(screen.getByText(/Carries the extra paisa/)).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("The parts add up to the total");
    await userEvent.type(screen.getByLabelText("Part 1 amount"), "0");
    expect(screen.queryByText(/Carries the extra paisa/)).not.toBeInTheDocument();
  });

  it("needs a total before sharing evenly and reports a failed share", async () => {
    GET.mockResolvedValueOnce({ error: { detail: "Nope." } });
    renderEditor();
    await userEvent.click(screen.getByRole("button", { name: "Share evenly" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the total first");
    await userEvent.type(screen.getByLabelText("Total paid"), "100");
    await userEvent.click(screen.getByRole("button", { name: "Share evenly" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nope.");
  });

  it("records the split with categories and the person who owes a part", async () => {
    POST.mockResolvedValue({ data: { id: "s1" } });
    renderEditor();
    await userEvent.type(screen.getByLabelText("Total paid"), "2000");
    await userEvent.type(screen.getByLabelText("Part 1 amount"), "1000");
    await userEvent.type(screen.getByLabelText("Part 2 amount"), "1000");
    await userEvent.selectOptions(screen.getByLabelText("Part 1 category"), "groc");
    await userEvent.selectOptions(screen.getByLabelText("Part 2 owed back by"), "asha");
    await userEvent.click(screen.getByRole("button", { name: "Record split payment" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/entries/s1"));
    const [path, options] = POST.mock.calls[0];
    expect(path).toBe("/transactions");
    expect(options.params.header["Idempotency-Key"]).toMatch(/[0-9a-f-]{36}/);
    expect(options.body).toMatchObject({
      kind: "split",
      amount: { amount: "2000.00", currency: "INR" },
      from_account_id: "hdfc",
      parts: [
        { amount: { amount: "1000.00" }, category_id: "groc" },
        { amount: { amount: "1000.00" }, owed_by_person_id: "asha" },
      ],
    });
  });

  it("shows the server's explanation when the split is refused", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "₹200.00 of ₹3,200.00 is not placed in a part yet." } });
    POST.mockResolvedValueOnce({});
    renderEditor();
    await userEvent.type(screen.getByLabelText("Total paid"), "100");
    await userEvent.type(screen.getByLabelText("Part 1 amount"), "50");
    await userEvent.type(screen.getByLabelText("Part 2 amount"), "50");
    await userEvent.click(screen.getByRole("button", { name: "Record split payment" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("is not placed in a part yet");
    await userEvent.click(screen.getByRole("button", { name: "Record split payment" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't record this.");
    expect(push).not.toHaveBeenCalled();
  });

  it("asks for a total and for every part's amount before recording", async () => {
    renderEditor();
    await userEvent.type(screen.getByLabelText("Total paid"), "100");
    await userEvent.type(screen.getByLabelText("Part 1 amount"), "100");
    const record = screen.getByRole("button", { name: "Record split payment" });
    expect(record).toBeEnabled();
    await userEvent.click(record);
    expect(await screen.findByRole("alert")).toHaveTextContent("Every part needs an amount");
    expect(POST).not.toHaveBeenCalled();
  });
});
