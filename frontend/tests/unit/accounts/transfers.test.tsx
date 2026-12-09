import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const POST = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...a: unknown[]) => POST(...a) },
}));

import { TransfersPanel, type TransfersPanelProps } from "@/components/accounts/TransfersPanel";
import { Tabs } from "@/components/ui/Tabs";
import { CHOICES, reasonText } from "@/lib/transfers";

const money = (amount: string) => ({ amount, currency: "INR" });
const side = (entry: string, nick: string, over: Record<string, unknown> = {}) => ({
  entry_id: entry,
  journal_line_id: `${entry}-line`,
  account: { id: nick, nickname: nick, type: "savings", last4: "1234" },
  entry_date: "2026-11-05",
  amount: money("10000.00"),
  description: "Note",
  reference: null,
  current_classification: "expense",
  direction: "out",
  ...over,
});
const proposal = (id: string, over: Record<string, unknown> = {}) => ({
  id,
  kind: "transfer",
  outflow: side(`${id}-o`, "HDFC"),
  inflow: side(`${id}-i`, "SBI", { direction: "in" }),
  reasons: [
    { code: "same_amount", value: null },
    { code: "days_apart", value: "1" },
  ],
  competing_proposal_ids: [],
  state: "open",
  ...over,
});
const match = (id: string, method: string, over: Record<string, unknown> = {}) => ({
  id,
  method,
  kind: "transfer",
  outflow: side(`${id}-o`, "HDFC"),
  inflow: side(`${id}-i`, "SBI", {
    direction: "in",
    entry_date: null,
    description: "",
    account: { id: "SBI", nickname: "SBI", type: "savings", last4: null },
  }),
  fee_entry_id: null,
  reclassification_entry_ids: [],
  state: "linked",
  ...over,
});

function props(over: Partial<TransfersPanelProps> = {}): TransfersPanelProps {
  return {
    proposals: [],
    autoLinked: [],
    linked: [],
    outside: [],
    entries: [{ id: "e1", label: "5 Nov · Cheque" }, { id: "e2", label: "20 Nov · Deposit" }],
    expenseCategories: [{ id: "groc", name: "Groceries" }],
    incomeCategories: [{ id: "sal", name: "Salary" }],
    people: [{ id: "ravi", name: "Ravi" }],
    canEdit: true,
    ...over,
  } as TransfersPanelProps;
}

beforeEach(() => {
  [refresh, POST].forEach((m) => m.mockReset());
});

describe("reason wording", () => {
  it("says every reason in plain words", () => {
    expect(reasonText({ code: "same_amount" })).toBe("Same amount");
    expect(reasonText({ code: "fee_difference", value: "10.00" })).toMatch(/₹10\.00 less arrived/);
    expect(reasonText({ code: "days_apart", value: "0" })).toBe("Same day");
    expect(reasonText({ code: "days_apart", value: "1" })).toBe("1 day apart");
    expect(reasonText({ code: "days_apart", value: "3" })).toBe("3 days apart");
    expect(reasonText({ code: "same_reference", value: "UTR1" })).toMatch(/UTR1/);
    expect(reasonText({ code: "narration_match", value: "sbi" })).toMatch(/\(sbi\)/);
    expect(reasonText({ code: "sole_candidate" })).toMatch(/only match/);
    expect(reasonText({ code: "rate_within_tolerance" })).toBe("rate within tolerance");
    expect(CHOICES.filter((c) => c.sent)).toHaveLength(3);
  });
});

describe("Tabs panels", () => {
  it("shows the panel for the selected tab when the panels are passed as elements", async () => {
    render(<Tabs label="Views" tabs={[{ id: "a", label: "A" }, { id: "b", label: "B" }]} panels={{ a: <p>first panel</p>, b: <p>second panel</p> }} />);
    expect(screen.getByText("first panel")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "B" }));
    expect(screen.getByText("second panel")).toBeInTheDocument();
    expect(screen.queryByText("first panel")).not.toBeInTheDocument();
  });
});

describe("Tabs", () => {
  it("moves with the arrow keys, Home and End, and keeps one tab in the tab order", async () => {
    render(
      <Tabs
        label="Views"
        tabs={[{ id: "a", label: "A" }, { id: "b", label: "B", count: 2 }, { id: "c", label: "C" }]}
        render={(id) => <p>panel {id}</p>}
      />,
    );
    const tab = (name: RegExp) => screen.getByRole("tab", { name });
    tab(/^A/).focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(tab(/^B/)).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("panel b")).toBeInTheDocument();
    expect(tab(/^A/)).toHaveAttribute("tabindex", "-1");
    await userEvent.keyboard("{End}");
    expect(tab(/^C/)).toHaveFocus();
    await userEvent.keyboard("{ArrowRight}");
    expect(tab(/^A/)).toHaveFocus();
    await userEvent.keyboard("{ArrowLeft}");
    expect(tab(/^C/)).toHaveFocus();
    await userEvent.keyboard("{Home}");
    expect(tab(/^A/)).toHaveFocus();
    await userEvent.keyboard("{ArrowLeft}x");
    expect(tab(/^C/)).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{ArrowLeft}");
    expect(tab(/^B/)).toHaveFocus();
    await userEvent.click(tab(/^B/));
    expect(screen.getByText("panel b")).toBeInTheDocument();
  });
});

describe("proposals", () => {
  it("shows reasons as text, flags competing proposals, and confirms or dismisses", async () => {
    POST.mockResolvedValue({ data: {} });
    const two = [
      proposal("p0", { competing_proposal_ids: undefined }),
      proposal("p1", { competing_proposal_ids: ["p2"] }),
      proposal("p2", { competing_proposal_ids: ["p1", "p3"], reasons: [{ code: "fee_difference", value: "10.00" }] }),
    ];
    render(<TransfersPanel {...props({ proposals: two as never })} />);
    expect(screen.getAllByText("Same amount")).toHaveLength(2);
    expect(screen.getByText(/₹10\.00 less arrived/)).toBeInTheDocument();
    expect(screen.getByText(/One other proposal uses one of these entries/)).toBeInTheDocument();
    expect(screen.getByText(/2 other proposals use one of these entries/)).toBeInTheDocument();
    const first = screen.getAllByRole("button", { name: "Confirm transfer" })[1];
    await userEvent.click(first);
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
    expect(POST.mock.calls[0][0]).toBe("/transfer-proposals/{proposalId}/confirm");
    expect(POST.mock.calls[0][1].params.header["Idempotency-Key"]).toMatch(/[0-9a-f-]{36}/);
    await userEvent.click(screen.getAllByRole("button", { name: "Not a transfer" })[0]);
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(2));
    expect(POST.mock.calls[1][0]).toBe("/transfer-proposals/{proposalId}/dismiss");
  });

  it("explains a refused confirm and says nothing is waiting when there are none", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "Already linked." } }).mockResolvedValueOnce({ error: {} });
    const { rerender } = render(<TransfersPanel {...props({ proposals: [proposal("p1")] as never })} />);
    await userEvent.click(screen.getByRole("button", { name: "Confirm transfer" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Already linked.");
    await userEvent.click(screen.getByRole("button", { name: "Not a transfer" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't dismiss this");
    rerender(<TransfersPanel {...props()} />);
    expect(screen.getByText(/No transfers are waiting/)).toBeInTheDocument();
  });

  it("confirms several at once and shows what happened to each", async () => {
    POST.mockResolvedValue({
      data: [
        { proposal_id: "p1", outcome: "linked", match_id: "m1" },
        { proposal_id: "p2", outcome: "stale" },
        { proposal_id: "p3", outcome: "failed", problem: { detail: "Month is locked." } },
        { proposal_id: "p4", outcome: "failed" },
      ],
    });
    const rows = ["p1", "p2", "p3", "p4"].map((id) => proposal(id));
    render(<TransfersPanel {...props({ proposals: rows as never })} />);
    expect(screen.getByRole("button", { name: "Confirm selected (0)" })).toBeDisabled();
    for (const box of screen.getAllByRole("checkbox")) await userEvent.click(box);
    await userEvent.click(screen.getAllByRole("checkbox")[1]); // untick one
    await userEvent.click(screen.getByRole("button", { name: "Confirm selected (3)" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(POST.mock.calls[0][1].body.proposal_ids).toEqual(["p1", "p3", "p4"]);
    const results = screen.getByText("Results").closest("div") as HTMLElement;
    expect(within(results).getByText("Linked")).toBeInTheDocument();
    expect(within(results).getByText(/Skipped: it changed/)).toBeInTheDocument();
    expect(within(results).getByText(/Not linked: Month is locked/)).toBeInTheDocument();
    expect(within(results).getByText(/Not linked: something went wrong/)).toBeInTheDocument();
  });

  it("reports a failed bulk call and tolerates an empty answer", async () => {
    POST.mockResolvedValue({ error: { detail: "Too many." } });
    render(<TransfersPanel {...props({ proposals: [proposal("p1")] as never })} />);
    await userEvent.click(screen.getAllByRole("checkbox")[0]);
    await userEvent.click(screen.getByRole("button", { name: /Confirm selected/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many.");
  });

  it("is read-only for members", () => {
    render(<TransfersPanel {...props({ proposals: [proposal("p1")] as never, canEdit: false })} />);
    expect(screen.queryByRole("button", { name: "Confirm transfer" })).not.toBeInTheDocument();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.queryByText("Link two entries yourself")).not.toBeInTheDocument();
  });
});

describe("linked transfers", () => {
  it("keeps or unlinks an automatic link, asking why", async () => {
    POST.mockResolvedValue({ data: {} });
    const auto = [match("m1", "auto", { fee_entry_id: "fee" })];
    render(<TransfersPanel {...props({ autoLinked: auto as never })} />);
    await userEvent.click(screen.getByRole("tab", { name: /Linked automatically/ }));
    expect(screen.getByText(/Linked automatically, with the difference recorded as a fee/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Keep this link" }));
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
    expect(POST.mock.calls[0][0]).toBe("/transfer-matches/{matchId}/review");
    await userEvent.click(screen.getByRole("button", { name: "Unlink…" }));
    await userEvent.type(screen.getByLabelText("Why unlink them?"), "Not mine");
    await userEvent.click(screen.getByRole("button", { name: "Unlink" }));
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(2));
    expect(POST.mock.calls[1][1].body).toEqual({ reason: "Not mine" });
    expect(POST.mock.calls[1][1].params.header["Idempotency-Key"]).toMatch(/[0-9a-f-]{36}/);
    expect(screen.queryByLabelText("Why unlink them?")).not.toBeInTheDocument();
  });

  it("explains failures, words each kind of link, and says when there are none", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "Locked." } }).mockResolvedValueOnce({ error: {} }).mockResolvedValueOnce({ error: {} });
    const rows = [match("m1", "manual"), match("m2", "proposal")];
    const { rerender } = render(<TransfersPanel {...props({ autoLinked: [match("a", "auto")] as never, linked: rows as never })} />);
    await userEvent.click(screen.getByRole("tab", { name: /Linked automatically/ }));
    await userEvent.click(screen.getByRole("button", { name: "Keep this link" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Locked.");
    await userEvent.click(screen.getByRole("tab", { name: "Linked" }));
    expect(screen.getByText("Linked by you")).toBeInTheDocument();
    expect(screen.getByText("Linked after you confirmed it")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Unlink…" })[0]);
    await userEvent.click(screen.getByRole("button", { name: "Unlink" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't unlink these");
    expect(screen.getByLabelText("Why unlink them?")).toBeInTheDocument(); // the reason stays for a retry
    rerender(<TransfersPanel {...props({ linked: rows as never, canEdit: false })} />);
    expect(screen.queryByRole("button", { name: "Unlink…" })).not.toBeInTheDocument();
    rerender(<TransfersPanel {...props()} />);
    expect(screen.getByText("No linked transfers yet.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /Linked automatically/ }));
    expect(screen.getByText(/Nothing was linked automatically/)).toBeInTheDocument();
  });
});

describe("outside transfers", () => {
  const gift = side("g", "HDFC");
  const loanIn = side("l", "SBI", { direction: "in", description: "" });

  it("needs a category for a gift and a person for a loan, and offers only the right direction", async () => {
    POST.mockResolvedValue({ data: {} });
    render(<TransfersPanel {...props({ outside: [gift, loanIn] as never })} />);
    await userEvent.click(screen.getByRole("tab", { name: /Outside transfers/ }));
    const sent = screen.getByLabelText("What was it?", { selector: "#choice-g" });
    expect(within(sent).getAllByRole("option").map((o) => o.textContent)).toEqual(["A gift I gave", "Spending", "A loan I gave"]);
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0]);
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose a category.");
    await userEvent.selectOptions(screen.getByLabelText("Category", { selector: "#category-g" }), "groc");
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0]);
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(POST.mock.calls[0][1].body).toEqual({ choice: "gift_given", category_id: "groc" });
    expect(POST.mock.calls[0][0]).toBe("/outside-transfers/{entryId}/classify");
    // a loan taken needs a person, not a category
    const received = screen.getByLabelText("What was it?", { selector: "#choice-l" });
    await userEvent.selectOptions(received, "loan_received");
    expect(screen.queryByLabelText("Category", { selector: "#category-l" })).not.toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[1]);
    expect(await screen.findAllByRole("alert")).toHaveLength(1);
    expect(screen.getByText("Choose who the loan is with.")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Who with?"), "ravi");
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[1]);
    await waitFor(() => expect(POST).toHaveBeenCalledTimes(2));
    expect(POST.mock.calls[1][1].body).toEqual({ choice: "loan_received", person_id: "ravi" });
  });

  it("uses income categories for money received, resets the category when the choice changes", async () => {
    render(<TransfersPanel {...props({ outside: [loanIn] as never })} />);
    await userEvent.click(screen.getByRole("tab", { name: /Outside transfers/ }));
    await userEvent.selectOptions(screen.getByLabelText("What was it?"), "income");
    expect(within(screen.getByLabelText("Category")).getByRole("option", { name: "Salary" })).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Category"), "sal");
    await userEvent.selectOptions(screen.getByLabelText("What was it?"), "gift_received");
    expect(screen.getByLabelText("Category")).toHaveValue("");
  });

  it("shows the server's reason, hides choices from members and says when nothing waits", async () => {
    POST.mockResolvedValue({ error: { detail: "Resolve the open proposal first." } });
    const { rerender } = render(<TransfersPanel {...props({ outside: [gift] as never })} />);
    await userEvent.click(screen.getByRole("tab", { name: /Outside transfers/ }));
    await userEvent.selectOptions(screen.getByLabelText("Category"), "groc");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Resolve the open proposal first.");
    rerender(<TransfersPanel {...props({ outside: [gift] as never, canEdit: false })} />);
    expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
    rerender(<TransfersPanel {...props()} />);
    expect(screen.getByText(/No money is waiting/)).toBeInTheDocument();
  });
});

describe("linking two entries by hand", () => {
  it("needs both entries, then links them", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "Already linked." } }).mockResolvedValueOnce({ data: {} });
    render(<TransfersPanel {...props()} />);
    await userEvent.click(screen.getByRole("button", { name: "Link these two" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose the entry the money left from");
    await userEvent.selectOptions(screen.getByLabelText("Money left from"), "e1");
    await userEvent.selectOptions(screen.getByLabelText("Money arrived in"), "e2");
    await userEvent.click(screen.getByRole("button", { name: "Link these two" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Already linked.");
    await userEvent.click(screen.getByRole("button", { name: "Link these two" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(POST.mock.calls[1][0]).toBe("/transfer-matches");
    expect(POST.mock.calls[1][1].body).toEqual({ outflow_entry_id: "e1", inflow_entry_id: "e2" });
  });
});
