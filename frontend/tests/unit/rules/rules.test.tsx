import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const f05 = vi.fn();
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...args: unknown[]) => f05(...args),
}));

import { ApplyPreviewDialog } from "@/components/rules/ApplyPreviewDialog";
import { RuleEditor, type RuleView } from "@/components/rules/RuleEditor";
import { RuleOrder } from "@/components/rules/RuleOrder";
import { RulesManager } from "@/components/rules/RulesManager";
import { StarterRules } from "@/components/rules/StarterRules";

const CATS = [
  { category_id: "c1", name: "Groceries" },
  { category_id: "c2", name: "Dining out" },
];
const ok = (data: unknown) => Promise.resolve({ ok: true, data });
const bad = (message: string) => Promise.resolve({ ok: false, message });

function rule(n: number, over: Partial<RuleView> = {}): RuleView {
  return {
    id: `r${n}`,
    name: `Rule ${n}`,
    conditions: [{ kind: "payee_equals", value: `Shop ${n}` }],
    category_id: "c1",
    enabled: true,
    origin: "owner",
    usage_count: 4,
    ...over,
  };
}

beforeEach(() => {
  f05.mockReset();
});

describe("RuleEditor", () => {
  it("saves a rule with its condition, category and optional name, then clears the form", async () => {
    const onSaved = vi.fn();
    f05.mockReturnValueOnce(ok(rule(1)));
    render(<RuleEditor categories={CATS} onSaved={onSaved} />);
    expect(screen.getByText(/Automatic: when a line matches/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save rule" })).toBeDisabled();
    await userEvent.selectOptions(screen.getByLabelText("When"), "payee_contains");
    await userEvent.type(screen.getByLabelText("Text to match"), "Cafe");
    await userEvent.selectOptions(screen.getByLabelText("Category"), "c2");
    await userEvent.type(screen.getByLabelText("Name (optional)"), "Cafes");
    await userEvent.click(screen.getByRole("button", { name: "Save rule" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(rule(1)));
    expect(f05.mock.calls[0][2]).toEqual({ conditions: [{ kind: "payee_contains", value: "Cafe" }], category_id: "c2", name: "Cafes" });
    expect(screen.getByLabelText("Text to match")).toHaveValue("");
  });

  it("omits the name when blank and shows a failure", async () => {
    f05.mockReturnValueOnce(bad("Pick an active category."));
    render(<RuleEditor categories={CATS} onSaved={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("Text to match"), "x");
    await userEvent.selectOptions(screen.getByLabelText("Category"), "c1");
    await userEvent.click(screen.getByRole("button", { name: "Save rule" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Pick an active category.");
    expect(f05.mock.calls[0][2]).toEqual({ conditions: [{ kind: "payee_equals", value: "x" }], category_id: "c1" });
  });
});

describe("ApplyPreviewDialog", () => {
  it("previews, then applies and reports", async () => {
    const onDone = vi.fn();
    f05.mockReturnValueOnce(ok({ token: "t", count: 5, locked: 2 }));
    f05.mockReturnValueOnce(ok({ changed: 5 }));
    render(<ApplyPreviewDialog ruleId="r1" ruleName="Cafes" onDone={onDone} />);
    await userEvent.click(screen.getByRole("button", { name: "Apply to earlier lines" }));
    expect(await screen.findByText("Apply “Cafes” to 5 earlier lines?")).toBeInTheDocument();
    expect(screen.getByText("2 in locked months stay as they are.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Change 5 lines" }));
    await waitFor(() => expect(onDone).toHaveBeenCalledWith(5));
    expect(f05.mock.calls[1][2]).toEqual({ preview_id: "t" });
  });

  it("can be cancelled, has no locked sentence, and refuses to change zero lines", async () => {
    f05.mockReturnValueOnce(ok({ token: "t", count: 0, locked: 0 }));
    render(<ApplyPreviewDialog ruleId="r1" ruleName="Cafes" onDone={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Apply to earlier lines" }));
    expect(screen.queryByText(/locked months/)).toBeNull();
    expect(await screen.findByRole("button", { name: "Change 0 lines" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("button", { name: "Apply to earlier lines" })).toBeInTheDocument();
  });

  it("shows why a preview or an apply failed", async () => {
    f05.mockReturnValueOnce(bad("Couldn't preview that. Try again."));
    render(<ApplyPreviewDialog ruleId="r1" ruleName="Cafes" onDone={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Apply to earlier lines" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't preview that");
    f05.mockReturnValueOnce(ok({ token: "t", count: 1, locked: 0 }));
    f05.mockReturnValueOnce(bad("Those lines changed since you looked. Preview again."));
    await userEvent.click(screen.getByRole("button", { name: "Apply to earlier lines" }));
    await userEvent.click(await screen.findByRole("button", { name: "Change 1 lines" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Those lines changed");
    expect(screen.getByRole("button", { name: "Apply to earlier lines" })).toBeInTheDocument();
  });
});

describe("RuleOrder", () => {
  const RULES = [{ id: "a", name: "First" }, { id: "b", name: "Second" }, { id: "c", name: "Third" }];

  it("moves a rule down and up, saving the order each time", async () => {
    f05.mockReturnValue(ok([]));
    render(<RuleOrder rules={RULES} />);
    expect(screen.getByRole("button", { name: "Move First up" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Move Third down" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Move First down" }));
    await waitFor(() => expect(screen.getAllByRole("listitem")[0]).toHaveTextContent("Second"));
    expect(f05).toHaveBeenLastCalledWith("PUT", "/categorisation/rules/order", { rule_ids: ["b", "a", "c"] }, expect.any(String));
    await userEvent.click(screen.getByRole("button", { name: "Move First up" }));
    await waitFor(() => expect(screen.getAllByRole("listitem")[0]).toHaveTextContent("First"));
  });

  it("keeps the order and says so when saving fails", async () => {
    f05.mockReturnValueOnce(bad("Couldn't save the order. Try again."));
    render(<RuleOrder rules={RULES} />);
    await userEvent.click(screen.getByRole("button", { name: "Move First down" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't save the order");
    expect(screen.getAllByRole("listitem")[0]).toHaveTextContent("First");
  });
});

describe("StarterRules", () => {
  const STARTERS = [{ key: "zomato", name: "Zomato", enabled: true }, { key: "uber", name: "Uber", enabled: false }];

  it("empty: says there are none", () => {
    render(<StarterRules initial={[]} />);
    expect(screen.getByText("There are no starter rules.")).toBeInTheDocument();
  });

  it("switches a starter rule on and off", async () => {
    f05.mockReturnValue(ok(null));
    render(<StarterRules initial={STARTERS} />);
    const [zomato, uber] = screen.getAllByRole("switch");
    expect(zomato).toBeChecked();
    expect(uber).not.toBeChecked();
    await userEvent.click(zomato);
    await waitFor(() => expect(zomato).not.toBeChecked());
    expect(f05).toHaveBeenCalledWith("PATCH", "/categorisation/starter-rules/zomato", { enabled: false });
    await userEvent.click(uber);
    await waitFor(() => expect(uber).toBeChecked());
    expect(screen.getAllByText("On")).toHaveLength(1);
  });

  it("error: keeps the switch and shows why", async () => {
    f05.mockReturnValueOnce(bad("Only the owner can do that."));
    render(<StarterRules initial={STARTERS} />);
    await userEvent.click(screen.getAllByRole("switch")[0]);
    expect(await screen.findByRole("alert")).toHaveTextContent("Only the owner");
    expect(screen.getAllByRole("switch")[0]).toBeChecked();
  });
});

describe("RulesManager", () => {
  it("empty: explains the starter rules still work", () => {
    render(<RulesManager initial={[]} categories={CATS} />);
    expect(screen.getByText("No rules of your own yet")).toBeInTheDocument();
    expect(screen.queryByText("Order")).toBeNull();
  });

  it("lists rules in words, switches, deletes, applies and orders", async () => {
    render(<RulesManager initial={[rule(1), rule(2, { enabled: false, category_id: null })]} categories={CATS} />);
    expect(screen.getByText(/Payee is “Shop 1” → Groceries/)).toBeInTheDocument();
    expect(screen.getByText(/Payee is “Shop 2” → a split/)).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Apply to earlier lines" })).toHaveLength(1);
    expect(screen.getByRole("heading", { name: "Order" })).toBeInTheDocument();

    f05.mockReturnValueOnce(ok(rule(1, { enabled: false })));
    await userEvent.click(screen.getAllByRole("button", { name: "Turn off" })[0]);
    expect(await screen.findAllByRole("button", { name: "Turn on" })).toHaveLength(2);

    f05.mockReturnValueOnce(ok(null));
    await userEvent.click(screen.getAllByRole("button", { name: "Delete" })[0]);
    expect(await screen.findByText(/Deleted “Rule 1”/)).toBeInTheDocument();
    expect(screen.queryByText("Rule 1", { selector: "span.font-medium" })).toBeNull();
  });

  it("applying to earlier lines reports how many changed", async () => {
    render(<RulesManager initial={[rule(1)]} categories={CATS} />);
    f05.mockReturnValueOnce(ok({ token: "t", count: 2, locked: 0 }));
    f05.mockReturnValueOnce(ok({ changed: 2 }));
    await userEvent.click(screen.getByRole("button", { name: "Apply to earlier lines" }));
    await userEvent.click(await screen.findByRole("button", { name: "Change 2 lines" }));
    expect(await screen.findByText("Changed 2 earlier lines.")).toBeInTheDocument();
  });

  it("adding a rule puts it in the list", async () => {
    render(<RulesManager initial={[]} categories={CATS} />);
    f05.mockReturnValueOnce(ok(rule(9)));
    await userEvent.type(screen.getByLabelText("Text to match"), "x");
    await userEvent.selectOptions(screen.getByLabelText("Category"), "c1");
    await userEvent.click(screen.getByRole("button", { name: "Save rule" }));
    const list = await screen.findByRole("list");
    expect(within(list).getByText("Rule 9")).toBeInTheDocument();
  });

  it("failures show why and keep the list", async () => {
    render(<RulesManager initial={[rule(1)]} categories={CATS} />);
    f05.mockReturnValueOnce(bad("Only the owner can do that."));
    await userEvent.click(screen.getByRole("button", { name: "Turn off" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Only the owner");
    f05.mockReturnValueOnce(bad("Not found."));
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Not found."));
    expect(screen.getByText("Rule 1")).toBeInTheDocument();
  });
});
