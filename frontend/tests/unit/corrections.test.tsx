import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
const back = vi.fn();
const refresh = vi.fn();
const POST = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, back, refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...args: unknown[]) => POST(...args) },
}));

import { BulkCategorise, type ReviewRow } from "@/components/ledger/BulkCategorise";
import { CorrectionForm, type CorrectableEntry } from "@/components/ledger/CorrectionForm";
import { Recategorise } from "@/components/ledger/Recategorise";
import { categoryOptions, problemText } from "@/lib/categories";
import { describe as describeRow, displayMoment, linkLabel } from "@/lib/history";

const ACCOUNTS = [
  { id: "hdfc", name: "HDFC Savings", type: "asset" },
  { id: "card", name: "ICICI Card", type: "liability" },
  { id: "exp", name: "Household expenses", type: "expense" },
];
const CATEGORIES = [
  { id: "groc", name: "Groceries", kind: "expense", active: true },
  { id: "rest", name: "Restaurants", kind: "expense", active: true },
  { id: "sal", name: "Salary", kind: "income", active: true },
];
const EXPENSE: CorrectableEntry = {
  id: "e1",
  kind: "expense",
  date: "2026-11-03",
  description: "Weekly shop",
  amount: "450.00",
  accountId: "hdfc",
  categoryId: "groc",
};

function renderCorrection(entry: CorrectableEntry = EXPENSE) {
  return render(
    <CorrectionForm entry={entry} accounts={ACCOUNTS} categories={CATEGORIES} today="2026-11-30" />,
  );
}

beforeEach(() => {
  push.mockReset();
  back.mockReset();
  refresh.mockReset();
  POST.mockReset();
});

describe("CorrectionForm", () => {
  it("prefills the entry and sends a reversal plus replacement", async () => {
    POST.mockResolvedValue({ data: { correction_group_id: "g" } });
    renderCorrection();
    const amount = screen.getByLabelText("Right amount");
    expect(amount).toHaveValue("450.00");
    expect(screen.getByLabelText("Paid from")).toHaveValue("hdfc");
    expect(screen.getByLabelText(/Category/)).toHaveValue("groc");
    await userEvent.clear(amount);
    await userEvent.type(amount, "540");
    await userEvent.type(screen.getByLabelText("Why are you correcting it?"), "Typed 450 instead of 540");
    await userEvent.click(screen.getByRole("button", { name: "Correct this entry" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/entries/e1"));
    expect(refresh).toHaveBeenCalled();
    const [path, options] = POST.mock.calls[0];
    expect(path).toBe("/entries/{entryId}/corrections");
    expect(options.params.path.entryId).toBe("e1");
    expect(options.body).toEqual({
      reason: "Typed 450 instead of 540",
      replacement: {
        kind: "expense",
        date: "2026-11-03",
        description: "Weekly shop",
        amount: { amount: "540.00", currency: "INR" },
        from_account_id: "hdfc",
        category_id: "groc",
        post: true,
      },
    });
  });

  it("needs a reason and a real amount before sending", async () => {
    renderCorrection();
    await userEvent.clear(screen.getByLabelText("Right amount"));
    await userEvent.type(screen.getByLabelText("Right amount"), "0");
    await userEvent.click(screen.getByRole("button", { name: "Correct this entry" }));
    expect(screen.getByText("Say why you are correcting this entry.")).toBeInTheDocument();
    expect(screen.getByText(/Enter an amount above/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Right amount"), "x");
    expect(screen.queryByText(/Enter an amount above/)).not.toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Right amount"));
    await userEvent.type(screen.getByLabelText("Right amount"), "abc");
    await userEvent.click(screen.getByRole("button", { name: "Correct this entry" }));
    expect(screen.getByText(/Enter an amount above/)).toBeInTheDocument();
    expect(POST).not.toHaveBeenCalled();
  });

  it("reverses only, shows the server's reason and can be cancelled", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "This entry has already been corrected." } });
    POST.mockResolvedValueOnce({});
    renderCorrection({ ...EXPENSE, kind: "income", categoryId: "" });
    expect(screen.getByLabelText("Received into")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: /Remove it/ }));
    expect(screen.queryByLabelText("Right amount")).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Why are you correcting it?"), "Duplicate");
    await userEvent.click(screen.getByRole("button", { name: "Reverse this entry" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already been corrected");
    expect(POST.mock.calls[0][1].body).toEqual({ reason: "Duplicate" });
    await userEvent.click(screen.getByRole("button", { name: "Reverse this entry" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't correct this.");
    await userEvent.click(screen.getByRole("radio", { name: /Replace it/ }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(back).toHaveBeenCalled();
  });

  it("sends an income replacement into the chosen account without a category", async () => {
    POST.mockResolvedValue({ data: {} });
    renderCorrection({ ...EXPENSE, kind: "income", categoryId: "" });
    await userEvent.selectOptions(screen.getByLabelText("Received into"), "card");
    await userEvent.type(screen.getByLabelText("Why are you correcting it?"), "Wrong account");
    await userEvent.click(screen.getByRole("button", { name: "Correct this entry" }));
    await waitFor(() => expect(push).toHaveBeenCalled());
    const body = POST.mock.calls[0][1].body;
    expect(body.replacement).toMatchObject({ kind: "income", to_account_id: "card" });
    expect(body.replacement).not.toHaveProperty("category_id");
  });

  it("offers only a reversal for journal entries", () => {
    renderCorrection({ ...EXPENSE, kind: "journal" });
    expect(screen.queryByRole("radio", { name: /Replace it/ })).not.toBeInTheDocument();
    expect(screen.getByText(/can only be reversed here/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reverse this entry" })).toBeInTheDocument();
  });
});

describe("Recategorise", () => {
  it("adds a new category version and reports the outcome", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "This entry was corrected." } });
    POST.mockResolvedValueOnce({ data: {} });
    render(<Recategorise entryId="e1" lineNo={1} currentId="groc" kind="expense" categories={CATEGORIES} />);
    const button = screen.getByRole("button", { name: "Change category" });
    expect(button).toBeDisabled();
    await userEvent.selectOptions(screen.getByLabelText("Category"), "rest");
    await userEvent.click(button);
    expect(await screen.findByRole("status")).toHaveTextContent("This entry was corrected.");
    await userEvent.click(button);
    expect(await screen.findByText(/Category changed/)).toBeInTheDocument();
    expect(refresh).toHaveBeenCalled();
    expect(POST.mock.calls[1][1].body).toEqual({
      items: [{ entry_id: "e1", line_no: 1, category_id: "rest" }],
    });
  });

  it("names an uncategorised line and falls back to a plain error", async () => {
    POST.mockResolvedValue({ error: {} });
    render(<Recategorise entryId="e1" lineNo={1} currentId="unc" kind="expense" categories={CATEGORIES} />);
    expect(screen.getByRole("option", { name: "Uncategorised" })).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Category"), "groc");
    await userEvent.click(screen.getByRole("button", { name: "Change category" }));
    expect(await screen.findByText("Couldn't change the category. Try again.")).toBeInTheDocument();
  });
});

const ROWS: ReviewRow[] = [
  {
    entryId: "a",
    lineNo: 1,
    summary: "Paid ₹450.00",
    date: "2026-11-03",
    kind: "expense",
    amount: { amount: "450.00", currency: "INR" },
  },
  {
    entryId: "b",
    lineNo: 1,
    summary: "Paid ₹90.00",
    date: "2026-11-04",
    kind: "expense",
    amount: { amount: "90.00", currency: "INR" },
  },
  {
    entryId: "c",
    lineNo: 2,
    summary: "Received ₹5.00",
    date: "2026-11-05",
    kind: "income",
    amount: { amount: "5.00", currency: "INR" },
  },
];

describe("BulkCategorise", () => {
  it("categorises the selected lines together", async () => {
    POST.mockResolvedValue({ data: {} });
    render(<BulkCategorise rows={ROWS} categories={CATEGORIES} />);
    expect(screen.getByText("Select entries to categorise them together.")).toBeInTheDocument();
    const select = screen.getByLabelText("Category");
    expect(select).toBeDisabled();
    await userEvent.click(screen.getByRole("checkbox", { name: "Select: Paid ₹450.00" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "Select: Paid ₹90.00" }));
    expect(screen.getByText("2 selected, all money out.")).toBeInTheDocument();
    expect(within(select).queryByRole("option", { name: "Salary" })).not.toBeInTheDocument();
    await userEvent.selectOptions(select, "groc");
    await userEvent.click(screen.getByRole("button", { name: "Categorise 2" }));
    expect(await screen.findByText("Categorised 2 as Groceries.")).toBeInTheDocument();
    expect(POST.mock.calls[0][1].body).toEqual({
      items: [
        { entry_id: "a", line_no: 1, category_id: "groc" },
        { entry_id: "b", line_no: 1, category_id: "groc" },
      ],
    });
    expect(refresh).toHaveBeenCalled();
  });

  it("refuses mixed kinds, toggles all, and reports failures", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "Line 2 of 2: no such line. Nothing was changed." } });
    POST.mockResolvedValueOnce({ error: {} });
    render(<BulkCategorise rows={ROWS} categories={CATEGORIES} />);
    await userEvent.click(screen.getByRole("checkbox", { name: "Select all" }));
    expect(screen.getByText(/only money out, or only money in/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("checkbox", { name: "Select all" }));
    expect(screen.getByText("Select entries to categorise them together.")).toBeInTheDocument();
    const income = screen.getByRole("checkbox", { name: "Select: Received ₹5.00" });
    await userEvent.click(income);
    await userEvent.click(income);
    await userEvent.click(income);
    await userEvent.selectOptions(screen.getByLabelText("Category"), "sal");
    await userEvent.click(screen.getByRole("button", { name: "Categorise 1" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing was changed.");
    await userEvent.click(screen.getByRole("button", { name: "Categorise 1" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't categorise these.");
  });

  it("names an unknown category plainly", async () => {
    POST.mockResolvedValue({ data: {} });
    const { rerender } = render(<BulkCategorise rows={ROWS.slice(0, 1)} categories={CATEGORIES} />);
    await userEvent.click(screen.getByRole("checkbox", { name: "Select all" }));
    await userEvent.selectOptions(screen.getByLabelText("Category"), "groc");
    rerender(<BulkCategorise rows={ROWS.slice(0, 1)} categories={[]} />);
    await userEvent.click(screen.getByRole("button", { name: "Categorise 1" }));
    expect(await screen.findByText("Categorised 1 as the category.")).toBeInTheDocument();
  });
});

describe("helpers", () => {
  it("drops Uncategorised from pickable categories and fills gaps", () => {
    expect(
      categoryOptions([
        { id: "u", name: "Uncategorised expense", kind: "expense", is_uncategorised: true },
        { id: "g", name: "Groceries", kind: "expense", active: false },
        {},
      ]),
    ).toEqual([
      { id: "g", name: "Groceries", kind: "expense", active: false },
      { id: "", name: "", kind: "expense", active: true },
    ]);
    expect(problemText({ detail: "Nope." }, "fallback")).toBe("Nope.");
    expect(problemText({ detail: "" }, "fallback")).toBe("fallback");
    expect(problemText(undefined, "fallback")).toBe("fallback");
  });

  it("words every audit action in plain language", () => {
    const name = (id: string) => (id === "g" ? "Groceries" : undefined);
    const cases: [string | undefined, Record<string, unknown> | null, string][] = [
      ["create_draft", null, "Saved as a draft"],
      ["edit_draft", null, "Edited the draft"],
      ["post", null, "Recorded"],
      ["tag", { category: "g", version: 1 }, "Set the category to Groceries"],
      ["tag", { category: "x", version: 2 }, "Changed the category to a category"],
      ["tag", {}, "Set the category to a category"],
      ["correct", { reason: "Typo" }, "Corrected it: Typo"],
      ["reverse", { reason: "" }, "Reversed it"],
      ["reclassify", { reason: "Deposit" }, "Moved the amount to another account: Deposit"],
      ["create_link", null, "Linked it to the entry it replaces"],
      ["discard_draft", null, "discard draft"],
      [undefined, undefined as unknown as null, "Changed"],
    ];
    for (const [action, after, text] of cases) {
      expect(describeRow({ action, after }, name)).toBe(text);
    }
  });

  it("formats moments and link labels", () => {
    expect(displayMoment("2026-11-30T06:30:00Z")).toBe("30 Nov 2026, 12:00");
    expect(linkLabel("reversed_by")).toBe("Reversed by");
    expect(linkLabel("mystery")).toBe("Linked to");
    expect(linkLabel(undefined)).toBe("Linked to");
  });
});
