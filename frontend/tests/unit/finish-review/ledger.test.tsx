import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
const refresh = vi.fn();
const POST = vi.fn();
const GET = vi.fn();
const serverGet = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...a: unknown[]) => POST(...a) },
}));
vi.mock("@/lib/bff", () => ({
  serverApi: async () => ({ GET: (...a: unknown[]) => GET(...a) }),
  serverGet: (p: string) => serverGet(p),
}));
vi.mock("server-only", () => ({}));
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => undefined }) }));
vi.mock("@/components/Attachments", () => ({ Attachments: () => null, NoteEditor: () => null }));
vi.mock("@/components/ledger/Recategorise", () => ({
  Recategorise: ({ lineNo, kind }: { lineNo: number; kind: string }) => <p>{`recategorise ${lineNo} ${kind}`}</p>,
}));
vi.mock("@/components/triage/ReviewPane", () => ({
  ReviewPane: ({ rows, payees }: { rows: { summary: string }[]; payees?: { name: string }[] }) => (
    <p>{`pane ${rows.map((r) => r.summary).join()} ${payees?.map((p) => p.name).join() ?? "no payees"}`}</p>
  ),
}));
vi.mock("@/components/triage/TransfersScreen", () => ({
  TransfersScreen: ({ entries }: { entries: { label: string }[] }) => <p>{`table ${entries.map((e) => e.label).join("|")}`}</p>,
}));

import { SplitEditor } from "@/components/SplitEditor";
import { EntryDetail } from "@/components/ledger/EntryDetail";
import { EntryScreen, type EntryFactsView } from "@/components/ledger/EntryScreen";
import { GapList, TransfersLoader, UncategorisedList } from "@/components/triage/ReviewLoaders";

const money = (amount: string) => ({ amount, currency: "INR" });
beforeEach(() => {
  [push, refresh, POST, GET, serverGet].forEach((m) => m.mockReset());
  POST.mockResolvedValue({ data: {}, error: undefined });
  serverGet.mockResolvedValue(null);
});

const categories = [
  { id: "food", name: "Food", kind: "expense", active: true },
  { id: "home", name: "Home", kind: "expense", active: true },
  { id: "pay", name: "Pay", kind: "income", active: true },
];
const uncategorised = { expense: "u", income: "ui" };
const facts = (over: Partial<EntryFactsView> = {}): EntryFactsView => ({
  id: "e1",
  kind: "expense",
  date: "2026-12-01",
  title: "Shop",
  description: "Shop",
  amount: money("100.00"),
  flow: "out",
  accountName: "Savings",
  accountId: "a1",
  lineNo: 1,
  categoryId: "food",
  categoryName: "Food",
  payeeName: "Sample Shop",
  corrected: true,
  draft: false,
  settled: false,
  locked: false,
  ...over,
});
const view = (over: Partial<EntryFactsView> = {}) =>
  render(<EntryScreen entry={facts(over)} categories={categories} uncategorised={uncategorised} />);
const save = () => screen.getByRole("button", { name: "Save correction" });
const body = () => POST.mock.calls.at(-1)![1].body;

describe("one transaction", () => {
  it("changes only the category, or says nothing changed", async () => {
    const user = userEvent.setup();
    view();
    expect(screen.getByText("Corrected by you")).toBeInTheDocument();
    await user.click(save());
    expect(screen.getByRole("status")).toHaveTextContent("Nothing to change.");
    await user.selectOptions(screen.getByLabelText("Category"), "home");
    POST.mockResolvedValueOnce({ error: {} });
    await user.click(save());
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't change the category.");
    await user.click(save());
    expect(body().items).toEqual([{ entry_id: "e1", line_no: 1, category_id: "home" }]);
    expect(screen.getByRole("status")).toHaveTextContent("Correction saved.");
    await user.selectOptions(screen.getByLabelText("Category"), "");
    await user.click(save());
    expect(body().items[0].category_id).toBe("u");
  });

  it("replaces the entry, with or without a split", async () => {
    const user = userEvent.setup();
    view({ payeeName: null, corrected: false });
    const text = screen.getByLabelText("Description");
    await user.clear(text);
    await user.click(save());
    expect(screen.getByRole("alert")).toHaveTextContent("Add a description.");
    await user.type(text, "Corner shop");
    const split = screen.getByLabelText(/Split part of it/);
    for (const bad of ["x", "0", "100"]) {
      await user.clear(split);
      await user.type(split, bad);
      await user.click(save());
      expect(screen.getByRole("alert")).toHaveTextContent("less than the whole payment");
    }
    await user.clear(split);
    await user.type(split, "30");
    await user.selectOptions(screen.getByLabelText("Category for that part"), "home");
    POST.mockResolvedValueOnce({ error: {} });
    await user.click(save());
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't correct this.");
    POST.mockResolvedValueOnce({ data: { replacement: { id: "e2" } } });
    await user.click(save());
    expect(body().replacement.kind).toBe("split");
    expect(body().replacement.parts).toEqual([
      { amount: money("70.00"), category_id: "food" },
      { amount: money("30.00"), category_id: "home" },
    ]);
    expect(push).toHaveBeenLastCalledWith("/entries/e2");
    await user.clear(split);
    await user.selectOptions(screen.getByLabelText("Category"), "");
    await user.click(save());
    expect(body().replacement).toMatchObject({ kind: "expense", from_account_id: "a1" });
    expect(body().replacement.category_id).toBeUndefined();
    expect(push).toHaveBeenLastCalledWith("/transactions");
  });

  it("handles income, and removes an entry", async () => {
    const user = userEvent.setup();
    view({ kind: "income", flow: "in", categoryId: "", categoryName: "" });
    expect(screen.queryByLabelText(/Split part of it/)).toBeNull();
    expect(screen.getByText("Needs a category")).toBeInTheDocument();
    await user.click(save());
    expect(screen.getByRole("status")).toHaveTextContent("Nothing to change.");
    await user.type(screen.getByLabelText("Description"), " pay");
    await user.click(save());
    expect(body().replacement.to_account_id).toBe("a1");
    await user.click(screen.getByRole("button", { name: "Remove entry" }));
    expect(body()).toEqual({ reason: "Removed on the transaction screen" });
  });

  it("leaves income with no category for later", async () => {
    const user = userEvent.setup();
    view({ kind: "income", categoryId: "pay" });
    await user.selectOptions(screen.getByLabelText("Category"), "");
    await user.click(save());
    expect(body().items[0].category_id).toBe("ui");
  });

  it("only offers removal for other kinds, and hides or locks correction", () => {
    const { unmount } = render(<EntryScreen entry={facts({ kind: "transfer", amount: null, date: "" })} categories={[]} />);
    expect(screen.getByText(/can only be removed here/)).toBeInTheDocument();
    unmount();
    view({ locked: true }).unmount();
    view({ draft: true }).unmount();
    view({ settled: true }).unmount();
    view({ settled: true, kind: "reversal" });
    expect(screen.getByText("This is a reversal")).toBeInTheDocument();
  });
});

const api = (values: Record<string, unknown>) =>
  GET.mockImplementation(async (path: string) => ({ data: values[path] }));

describe("entry detail", () => {
  const cats = [
    { id: "food", name: "Food", kind: "expense", active: true },
    { id: "home", name: "Home", kind: "expense", active: true },
  ];
  const line = (n: number, side: string, category?: Record<string, unknown>) => ({
    line_no: n,
    side,
    amount: money("10.00"),
    account_id: "a1",
    account_label: "Savings",
    ...(category ? { category } : {}),
  });

  it("says when the entry cannot be seen", async () => {
    api({});
    render(await EntryDetail({ id: "x" }));
    expect(screen.getByText("Transaction not found")).toBeInTheDocument();
  });

  it("shows a plain expense with its payee, links and history", async () => {
    serverGet.mockResolvedValue({ payee_name: "Sample Shop" });
    api({
      "/entries/{entryId}": {
        kind: "expense",
        state: "posted",
        date: "2026-12-01",
        description: "Shop",
        reverses_entry_id: "old",
        lines: [line(1, "C"), line(2, "D", { id: "food", name: "Food", tag_version: 1 })],
        links: [{ link_type: "corrects", to_entry_id: "old" }],
        status_history: [
          { status: "confirmed", recorded_at: "2026-12-01", reason: "typed" },
          { status: "estimated", recorded_at: "2026-12-02", reason: "guess" },
        ],
      },
      "/entries/{entryId}/audit": {
        results: [
          { sequence: 1, actor: "Owner", action: "created", recorded_at: "2026-12-01T00:00:00Z" },
          { sequence: 2, actor: "Owner", action: "created" },
          { sequence: 3, actor: "Owner", action: "tag", after: { category: "food", version: 1 } },
        ],
      },
      "/categories": cats,
      "/periods": [{ month: "2026-12", state: "locked" }],
    });
    render(await EntryDetail({ id: "e1" }));
    expect(screen.getByText("Sample Shop")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "view entry" })).toHaveAttribute("href", "/entries/old");
    expect(screen.getByText("This month is locked")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "How sure we are" })).toBeInTheDocument();
  });

  it("handles a split draft and an entry with almost nothing", async () => {
    api({
      "/entries/{entryId}": {
        kind: "expense",
        state: "posted",
        plain_summary: "Split thing",
        lines: [line(1, "D", { id: "food", name: "Food" }), line(2, "D", { id: "gone" }), { side: "D", amount: money("1.00"), category: {} }],
      },
      "/categories": cats,
    });
    render(await EntryDetail({ id: "e1" })).unmount();
    api({
      "/entries/{entryId}": {
        kind: "expense",
        state: "posted",
        plain_summary: "Split thing",
        lines: [line(1, "D", { id: "food", name: "Food" }), line(2, "D", { id: "gone" }), { side: "D", amount: money("1.00"), category: {} }],
      },
    });
    const first = render(await EntryDetail({ id: "e1" }));
    expect(screen.getByText("Split across categories")).toBeInTheDocument();
    expect(screen.getByText("recategorise 1 expense")).toBeInTheDocument();
    expect(screen.getByText("recategorise 0 expense")).toBeInTheDocument();
    expect(screen.getByText("No history yet.")).toBeInTheDocument();
    first.unmount();
    api({ "/entries/{entryId}": { kind: "reversal" } });
    const second = render(await EntryDetail({ id: "e1" }));
    expect(screen.getByRole("heading", { name: "Entry" })).toBeInTheDocument();
    second.unmount();
    api({ "/entries/{entryId}": { state: "posted", links: [{ link_type: "reversed_by", to_entry_id: "r" }] }, "/categories": cats });
    const third = render(await EntryDetail({ id: "e1" }));
    expect(screen.getByText("Corrected")).toBeInTheDocument();
    third.unmount();
    api({ "/entries/{entryId}": { kind: "income", state: "posted", lines: [line(1, "D")] } });
    render(await EntryDetail({ id: "e1" }));
    expect(screen.getByText("Needs a category")).toBeInTheDocument();
  });
});

describe("review loaders", () => {
  const entries = {
    results: [
      {
        id: "e1",
        kind: "expense",
        date: "2026-12-01",
        description: "Narration",
        plain_summary: "Plain",
        lines: [{ line_no: 1, category: { tag_version: 0 }, amount: money("1.00") }],
      },
    ],
  };
  const cats = [
    { id: "u", name: "Uncategorised", kind: "expense", active: true, is_uncategorised: true, system_key: "uncategorised_expense" },
    { id: "ui", name: "Uncategorised", kind: "income", active: true, is_uncategorised: true, system_key: "uncategorised_income" },
  ];

  it("passes payees to the new pane", async () => {
    api({ "/entries": entries, "/categories": cats });
    serverGet.mockResolvedValue({ results: [{ id: "p", name: "Sample Shop" }] });
    const first = render(await UncategorisedList({ withUndo: true }));
    expect(screen.getByText(/pane Narration/)).toBeInTheDocument();
    first.unmount();
    serverGet.mockResolvedValue(null);
    render(await UncategorisedList({ withUndo: true }));
  });

  it("draws the new transfers table", async () => {
    api({
      "/transfer-proposals": {},
      "/transfer-matches": {},
      "/outside-transfers": {},
      "/categories": cats,
      "/entries": { results: [{ id: "e1", date: "2026-12-01", plain_summary: "One" }, { description: "Two" }, {}] },
      "/people": { results: [{ id: "x", display_name: "Sam" }] },
      "/settings/accounts": {},
    });
    render(await TransfersLoader({ table: true }));
    expect(screen.getByText(/table .*One\|.*Two\|.*Entry/)).toBeInTheDocument();
  });

  it("draws the new cards for transfers and gaps", async () => {
    api({
      "/transfer-proposals": {},
      "/transfer-matches": {},
      "/outside-transfers": {},
      "/categories": [],
      "/coverage": {},
    });
    render(await TransfersLoader({ cards: true }));
    expect(screen.getByText("No transfers waiting.")).toBeInTheDocument();
    render(await GapList({ searchParams: Promise.resolve({}), cards: true }));
    expect(screen.getByText("Every month that needs a statement has one.")).toBeInTheDocument();
  });
});

describe("split editor, new design", () => {
  it("uses the prototype wording and order", async () => {
    const user = userEvent.setup();
    render(
      <SplitEditor proto accounts={[{ id: "a", name: "Cash", type: "cash" }]} categories={categories} people={[]} today="2026-12-16" />,
    );
    await user.type(screen.getByLabelText("Total paid (₹)"), "100");
    await user.type(screen.getByLabelText("Part 1 amount (₹)"), "40");
    expect(screen.getByRole("status")).toHaveTextContent(/The parts total .*40.*the payment is .*100.*They must be equal\./);
    expect(screen.getByRole("button", { name: "Record split" })).toBeDisabled();
  });
});
