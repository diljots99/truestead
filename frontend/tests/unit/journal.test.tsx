import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
const POST = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...args: unknown[]) => POST(...args) },
}));

import { JournalEditor } from "@/components/ledger/JournalEditor";
import { journalDifference } from "@/lib/format/money";

const ACCOUNTS = [
  { id: "hdfc", name: "HDFC Savings", type: "asset" },
  { id: "inc", name: "Household income", type: "income" },
  { id: "card", name: "ICICI Card", type: "liability" },
];

function renderEditor() {
  return render(<JournalEditor accounts={ACCOUNTS} today="2026-11-30" />);
}

async function fillLine(n: number, account: string, side: "debit" | "credit", amount: string) {
  await userEvent.selectOptions(screen.getByLabelText(`Line ${n} account`), account);
  await userEvent.type(screen.getByLabelText(`Line ${n} ${side}`), amount);
}

describe("journalDifference", () => {
  it("is debits minus credits, ignoring blank or unreadable cells", () => {
    expect(journalDifference([{ debit: "100", credit: "" }, { debit: "", credit: "90" }])).toBe("10.00");
    expect(journalDifference([{ debit: "", credit: "x" }, { debit: "1,250.50", credit: "" }])).toBe("1250.50");
    expect(journalDifference([{ debit: "0.1", credit: "" }, { debit: "0.2", credit: "0.3" }])).toBe("0.00");
  });
});

describe("JournalEditor", () => {
  beforeEach(() => {
    push.mockReset();
    POST.mockReset();
  });

  it("shows the running difference and enables posting only when the sides match", async () => {
    renderEditor();
    expect(screen.getByRole("status")).toHaveTextContent("Add amounts");
    expect(screen.getByRole("button", { name: "Post entry" })).toBeDisabled();
    await fillLine(1, "hdfc", "debit", "100");
    expect(screen.getByRole("status")).toHaveTextContent(/Off by ₹100\.00.*: debits are higher\./);
    await fillLine(2, "inc", "credit", "150");
    expect(screen.getByRole("status")).toHaveTextContent(/Off by ₹50\.00.*: credits are higher\./);
    await userEvent.clear(screen.getByLabelText("Line 1 debit"));
    await userEvent.type(screen.getByLabelText("Line 1 debit"), "150");
    expect(screen.getByRole("status")).toHaveTextContent("Debits and credits match.");
    expect(screen.getByRole("button", { name: "Post entry" })).toBeEnabled();
  });

  it("posts a three-line entry with one side per line and an idempotency key", async () => {
    POST.mockResolvedValue({ data: { id: "j1" } });
    renderEditor();
    await userEvent.click(screen.getByRole("button", { name: "Add a line" }));
    await fillLine(1, "hdfc", "debit", "100");
    await fillLine(2, "card", "debit", "50");
    await fillLine(3, "inc", "credit", "150");
    await userEvent.type(screen.getByLabelText("Description"), "Accrue interest");
    await userEvent.click(screen.getByRole("button", { name: "Post entry" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/entries/j1"));
    const [path, options] = POST.mock.calls[0];
    expect(path).toBe("/entries");
    expect(options.params.header["Idempotency-Key"]).toMatch(/[0-9a-f-]{36}/);
    expect(options.body).toMatchObject({
      kind: "journal",
      post: true,
      description: "Accrue interest",
      lines: [
        { account_id: "hdfc", side: "D", amount: { amount: "100.00" } },
        { account_id: "card", side: "D", amount: { amount: "50.00" } },
        { account_id: "inc", side: "C", amount: { amount: "150.00" } },
      ],
    });
  });

  it("refuses a line with both a debit and a credit without calling the server", async () => {
    renderEditor();
    await fillLine(1, "hdfc", "debit", "100");
    await userEvent.type(screen.getByLabelText("Line 1 credit"), "100");
    await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Line 1 has both a debit and a credit");
    expect(POST).not.toHaveBeenCalled();
  });

  it("checks amounts and accounts before saving a draft", async () => {
    POST.mockResolvedValue({ data: { id: "d1" } });
    renderEditor();
    await userEvent.type(screen.getByLabelText("Line 1 debit"), "lots");
    await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Line 1 needs an amount");
    await userEvent.clear(screen.getByLabelText("Line 1 debit"));
    await userEvent.type(screen.getByLabelText("Line 1 debit"), "10");
    await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose an account for line 1");
    await userEvent.selectOptions(screen.getByLabelText("Line 1 account"), "hdfc");
    await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/entries/d1"));
    expect(POST.mock.calls[0][1].body.post).toBe(false);
  });

  it("asks for a reason on an adjustment and sends it", async () => {
    POST.mockResolvedValue({ data: { id: "a1" } });
    renderEditor();
    expect(screen.queryByLabelText("Why are you adjusting?")).not.toBeInTheDocument();
    await userEvent.click(screen.getByLabelText(/This is an adjustment/));
    await userEvent.type(screen.getByLabelText("Why are you adjusting?"), "Fee on the October statement");
    await fillLine(1, "hdfc", "credit", "118");
    await fillLine(2, "inc", "debit", "118");
    await userEvent.click(screen.getByRole("button", { name: "Post entry" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/entries/a1"));
    expect(POST.mock.calls[0][1].body).toMatchObject({ kind: "adjustment", reason: "Fee on the October statement" });
  });

  it("shows the server's explanation and fallback", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "Say why you are adjusting." } });
    POST.mockResolvedValueOnce({});
    renderEditor();
    await fillLine(1, "hdfc", "debit", "5");
    await fillLine(2, "inc", "credit", "5");
    await userEvent.click(screen.getByRole("button", { name: "Post entry" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Say why you are adjusting.");
    await userEvent.click(screen.getByRole("button", { name: "Post entry" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't record this.");
    expect(push).not.toHaveBeenCalled();
  });
});
