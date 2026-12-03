import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const f05 = vi.fn();
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...args: unknown[]) => f05(...args),
}));

import { CategoryProvenance } from "@/components/entries/CategoryProvenance";
import { LearnRulePrompt, type ProposalView } from "@/components/rules/LearnRulePrompt";
import { PayeeLinking } from "@/components/rules/PayeeLinking";
import { ProposalsList } from "@/components/rules/ProposalsList";
import { CategorisationSettings } from "@/components/rules/CategorisationSettings";

const ok = (data: unknown) => Promise.resolve({ ok: true, data });
const bad = (message: string) => Promise.resolve({ ok: false, message });
const CATS = [{ category_id: "c1", name: "Groceries" }];

function proposal(n: number, over: Partial<ProposalView> = {}): ProposalView {
  return {
    id: `p${n}`,
    name: `Shop ${n}`,
    source: "learned",
    conditions: [{ kind: "payee_equals", value: `Shop ${n}` }],
    category_id: "c1",
    conflict_flag: false,
    ...over,
  };
}

beforeEach(() => {
  f05.mockReset();
});

describe("LearnRulePrompt", () => {
  it("asks, and accepting offers to apply to earlier lines", async () => {
    const onResolved = vi.fn();
    f05.mockReturnValueOnce(ok({ id: "rule1" }));
    render(<LearnRulePrompt proposal={proposal(1)} categoryName="Groceries" onResolved={onResolved} />);
    expect(screen.getByText("Always use Groceries for Shop 1?")).toBeInTheDocument();
    expect(screen.getByText(/You changed this more than once/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Always use this" }));
    expect(await screen.findByText("Rule saved: Shop 1")).toBeInTheDocument();
    f05.mockReturnValueOnce(ok({ token: "t", count: 1, locked: 0 }));
    f05.mockReturnValueOnce(ok({ changed: 1 }));
    await userEvent.click(screen.getByRole("button", { name: "Apply to earlier lines" }));
    await userEvent.click(await screen.findByRole("button", { name: "Change 1 lines" }));
    await waitFor(() => expect(onResolved).toHaveBeenCalledTimes(1));
    await userEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(onResolved).toHaveBeenCalledTimes(2);
  });

  it("an assistant's proposal and a conflicting rule are said plainly", () => {
    render(<LearnRulePrompt proposal={proposal(1, { source: "assistant", conflict_flag: true })} categoryName="Groceries" onResolved={vi.fn()} />);
    expect(screen.getByText(/Suggested by your assistant/)).toBeInTheDocument();
    expect(screen.getByText(/Another rule gives a different category/)).toBeInTheDocument();
  });

  it("'Not now' dismisses; failures show why", async () => {
    const onResolved = vi.fn();
    f05.mockReturnValueOnce(bad("Already handled."));
    render(<LearnRulePrompt proposal={proposal(1)} categoryName="Groceries" onResolved={onResolved} />);
    await userEvent.click(screen.getByRole("button", { name: "Always use this" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Already handled.");
    f05.mockReturnValueOnce(bad("Gone."));
    await userEvent.click(screen.getByRole("button", { name: "Not now" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Gone."));
    f05.mockReturnValueOnce(ok(null));
    await userEvent.click(screen.getByRole("button", { name: "Not now" }));
    await waitFor(() => expect(onResolved).toHaveBeenCalled());
  });
});

describe("ProposalsList", () => {
  it("empty: explains where rules come from", () => {
    render(<ProposalsList initial={[]} categories={CATS} />);
    expect(screen.getByText("No proposed rules")).toBeInTheDocument();
  });

  it("dismissing removes the proposal; an unknown category reads generically", async () => {
    f05.mockReturnValue(ok(null));
    render(<ProposalsList initial={[proposal(1), proposal(2, { category_id: "zz" })]} categories={CATS} />);
    expect(screen.getByText("Always use this category for Shop 2?")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Not now" })[0]);
    await waitFor(() => expect(screen.queryByText("Shop 1", { exact: false })).toBeNull());
  });
});

describe("PayeeLinking", () => {
  const PAYEES = [
    { id: "a", name: "Zomato", is_person: false, aliases: ["ZOMATO ORDER"] },
    { id: "b", name: "Zomato Ltd", is_person: false, aliases: [] },
  ];

  it("empty", () => {
    render(<PayeeLinking initial={[]} />);
    expect(screen.getByText(/No payees yet/)).toBeInTheDocument();
  });

  it("renames, marks as a person, and shows aliases", async () => {
    f05.mockReturnValue(ok(null));
    render(<PayeeLinking initial={PAYEES} />);
    expect(screen.getByText("Also seen as ZOMATO ORDER")).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Name of Zomato"));
    await userEvent.type(screen.getByLabelText("Name of Zomato"), "Zomato Online");
    await userEvent.click(screen.getByRole("button", { name: "Rename Zomato" }));
    await waitFor(() => expect(f05).toHaveBeenCalledWith("PATCH", "/payees/a", { name: "Zomato Online" }));
    await userEvent.click(screen.getByRole("button", { name: "Rename Zomato Ltd" }));
    expect(f05).toHaveBeenCalledWith("PATCH", "/payees/b", { name: "Zomato Ltd" });
    await userEvent.click(screen.getByLabelText("Zomato Online is a person"));
    await waitFor(() => expect(screen.getByLabelText("Zomato Online is a person")).toBeChecked());
  });

  it("merges and undoes the merge", async () => {
    render(<PayeeLinking initial={PAYEES} />);
    expect(screen.getByRole("button", { name: "Merge Zomato Ltd" })).toBeDisabled();
    await userEvent.selectOptions(screen.getByLabelText("Merge Zomato Ltd into"), "a");
    f05.mockReturnValueOnce(ok({ merge_id: "m1" }));
    await userEvent.click(screen.getByRole("button", { name: "Merge Zomato Ltd" }));
    expect(await screen.findByText(/Merged Zomato Ltd into Zomato\./)).toBeInTheDocument();
    expect(screen.queryByLabelText("Merge Zomato into")).toBeNull();
    f05.mockReturnValueOnce(ok(null));
    await userEvent.click(screen.getByRole("button", { name: "Undo merge" }));
    expect(await screen.findByText(/Merge undone/)).toBeInTheDocument();
  });

  it("shows why a change failed", async () => {
    render(<PayeeLinking initial={PAYEES} />);
    f05.mockReturnValueOnce(bad("Only the owner."));
    await userEvent.click(screen.getByRole("button", { name: "Rename Zomato" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Only the owner.");
    f05.mockReturnValueOnce(bad("Nope."));
    await userEvent.click(screen.getByLabelText("Zomato is a person"));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Nope."));
    await userEvent.selectOptions(screen.getByLabelText("Merge Zomato into"), "b");
    f05.mockReturnValueOnce(bad("Can't merge."));
    await userEvent.click(screen.getByRole("button", { name: "Merge Zomato" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Can't merge."));
    f05.mockReturnValueOnce(ok({ merge_id: "m1" }));
    await userEvent.click(screen.getByRole("button", { name: "Merge Zomato" }));
    await screen.findByRole("button", { name: "Undo merge" });
    f05.mockReturnValueOnce(bad("Already undone."));
    await userEvent.click(screen.getByRole("button", { name: "Undo merge" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Already undone."));
  });
});

describe("CategoryProvenance", () => {
  it("automatic: the rule and the confidence in words", () => {
    render(<CategoryProvenance source="rule" ruleName="Zomato" confidence="0.9500" />);
    expect(screen.getByText("Automatic · Zomato · High confidence")).toBeInTheDocument();
  });
  it("automatic without a name or confidence", () => {
    render(<CategoryProvenance source="rule" />);
    expect(screen.getByText("Automatic · a rule")).toBeInTheDocument();
  });
  it("by you", () => {
    render(<CategoryProvenance source="owner" />);
    expect(screen.getByText("You chose")).toBeInTheDocument();
  });
});

describe("CategorisationSettings", () => {
  it("turns automatic matching off and on, or says why not", async () => {
    f05.mockReturnValueOnce(ok({}));
    render(<CategorisationSettings autoApply />);
    await userEvent.click(screen.getByRole("switch"));
    expect(await screen.findByText("Every match now waits in your review queue.")).toBeInTheDocument();
    expect(f05).toHaveBeenCalledWith("PUT", "/categorisation/settings", { auto_apply_high: false });
    f05.mockReturnValueOnce(ok({}));
    await userEvent.click(screen.getByRole("switch"));
    expect(await screen.findByText("Confident matches are applied for you.")).toBeInTheDocument();
    f05.mockReturnValueOnce(bad("Only the owner."));
    await userEvent.click(screen.getByRole("switch"));
    expect(await screen.findByText("Only the owner.")).toBeInTheDocument();
  });
});
