import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const toast = vi.fn();
const POST = vi.fn();
const GET = vi.fn();
const serverGet = vi.fn();
const loadChoices = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh }) }));
vi.mock("@/components/ui/Toast", () => ({ useOptionalToast: () => ({ toast }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...a: unknown[]) => POST(...a) },
}));
vi.mock("@/lib/bff", () => ({
  serverApi: async () => ({ GET: (...a: unknown[]) => GET(...a) }),
  serverGet: (p: string) => serverGet(p),
}));
vi.mock("@/lib/f05-server", () => ({
  loadChoices: () => loadChoices(),
  LoadFailed: ({ what }: { what: string }) => <p>{`failed ${what}`}</p>,
}));
vi.mock("server-only", () => ({}));
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => undefined }) }));
vi.mock("@/components/triage/TriageQueue", () => ({ TriageQueue: ({ total }: { total: string }) => <p>{`queue ${total}`}</p> }));
vi.mock("@/components/accounts/TransfersPanel", async (original) => ({
  ...(await original<typeof import("@/components/accounts/TransfersPanel")>()),
  TransfersPanel: ({ entries, canEdit }: { entries: { label: string }[]; canEdit: boolean }) => (
    <p>{`panel ${canEdit} ${entries.map((e) => e.label).join("|")}`}</p>
  ),
}));
vi.mock("@/components/ledger/BulkCategorise", () => ({
  BulkCategorise: ({ rows }: { rows: { summary: string; kind: string }[] }) => (
    <p>{`bulk ${rows.map((r) => `${r.summary}/${r.kind}`).join()}`}</p>
  ),
}));

import { ReviewPane } from "@/components/triage/ReviewPane";
import { GapList, TransfersLoader, TriageLoader, UncategorisedList } from "@/components/triage/ReviewLoaders";

const money = (amount: string) => ({ amount, currency: "INR" });
beforeEach(() => {
  [refresh, toast, POST, GET, serverGet, loadChoices].forEach((m) => m.mockReset());
  POST.mockResolvedValue({ error: undefined });
});
const api = (values: Record<string, unknown>) => GET.mockImplementation(async (p: string) => ({ data: values[p] }));

describe("loaders", () => {
  it("says when the list cannot load or is empty, and lists the old way", async () => {
    api({});
    const a = render(await UncategorisedList());
    expect(screen.getByText("Couldn't load the review list")).toBeInTheDocument();
    a.unmount();
    api({ "/entries": {}, "/categories": [] });
    const b = render(await UncategorisedList({ withUndo: true }));
    expect(screen.getByText("Nothing to categorise.")).toBeInTheDocument();
    b.unmount();
    api({
      "/entries": {
        results: [
          { lines: [{ category: { tag_version: 0 }, amount: money("1.00") }] },
          { kind: "income", plain_summary: "Plain", description: "", lines: [{ line_no: 2, category: { tag_version: 0 } }] },
          {},
        ],
      },
      "/categories": [],
    });
    const c = render(await UncategorisedList({ withUndo: true }));
    expect(screen.getByText("bulk /expense,Plain/income")).toBeInTheDocument();
    c.unmount();
    render(await UncategorisedList());
    expect(screen.getByText(/^bulk/)).toBeInTheDocument();
  });

  it("loads one-at-a-time triage, or says it cannot", async () => {
    loadChoices.mockResolvedValue([]);
    serverGet.mockImplementation(async (p: string) => (p === "/triage/summary" ? { total: "5.00" } : { results: [] }));
    const a = render(await TriageLoader());
    expect(screen.getByText("queue 5.00")).toBeInTheDocument();
    a.unmount();
    serverGet.mockResolvedValue(null);
    render(await TriageLoader());
    expect(screen.getByText("failed your review queue")).toBeInTheDocument();
  });

  it("loads the full transfers panel, or says it cannot", async () => {
    api({});
    const a = render(await TransfersLoader());
    expect(screen.getByText("Couldn't load your transfers")).toBeInTheDocument();
    a.unmount();
    api({
      "/transfer-proposals": {},
      "/transfer-matches": {},
      "/outside-transfers": {},
      "/categories": [],
      "/entries": { results: [{ date: "2026-12-01", description: "Two" }, {}] },
      "/people": {},
    });
    const b = render(await TransfersLoader());
    expect(screen.getByText(/panel false .*Two\|.*Entry/)).toBeInTheDocument();
    b.unmount();
    api({
      "/transfer-proposals": {},
      "/transfer-matches": {},
      "/outside-transfers": {},
      "/categories": [],
    });
    render(await TransfersLoader());
    expect(screen.getByText(/^panel false/)).toBeInTheDocument();
  });

  it("lists gaps the old way", async () => {
    api({});
    const a = render(await GapList({ searchParams: Promise.resolve({}) }));
    expect(screen.getByText("Couldn't load the missing statements")).toBeInTheDocument();
    a.unmount();
    api({ "/coverage": {} });
    const b = render(await GapList({ searchParams: Promise.resolve({ cursor: "c" }) }));
    expect(screen.getByText("Nothing missing")).toBeInTheDocument();
    b.unmount();
    const account = { id: "a", nickname: "Cash", type: "cash", last4: "1111" };
    api({ "/coverage": { results: [{ month: "2026-11", state: "missing", account }], next_cursor: "n" } });
    const c = render(await GapList({ searchParams: Promise.resolve({}) }));
    expect(screen.getByRole("link", { name: "Show more" })).toBeInTheDocument();
    c.unmount();
    api({ "/coverage": { results: [{ month: "2026-11", state: "missing", account: { ...account, last4: null } }] } });
    render(await GapList({ searchParams: Promise.resolve({}) }));
    expect(screen.getByRole("link", { name: "Cash" })).toBeInTheDocument();
  });
});

const row = (entryId: string, kind: "expense" | "income") => ({
  entryId,
  lineNo: 1,
  summary: entryId,
  date: "2026-12-10",
  kind,
  amount: money("1.00"),
});
const categories = [
  { id: "food", name: "Food", kind: "expense", active: true },
  { id: "pay", name: "Pay", kind: "income", active: true },
];
const uncategorised = { expense: "u", income: "ui" };
const rows = [row("one", "expense"), row("two", "expense"), row("in", "income")];

describe("review pane keys and bulk", () => {
  it("renders nothing with nothing waiting", () => {
    const { container } = render(<ReviewPane rows={[]} categories={categories} uncategorised={uncategorised} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("moves, skips and ignores keys meant elsewhere", async () => {
    const user = userEvent.setup();
    render(<ReviewPane rows={rows} categories={categories} uncategorised={uncategorised} />);
    const title = () => screen.getByRole("region", { name: "Selected transaction" }).querySelector("h2");
    await user.keyboard("z");
    await user.keyboard("jjjj");
    expect(title()).toHaveTextContent("in");
    await user.keyboard("k");
    expect(title()).toHaveTextContent("two");
    await user.keyboard("6x");
    fireEvent.keyDown(window, { key: "1", ctrlKey: true });
    fireEvent.keyDown(window, { key: "1", metaKey: true });
    fireEvent.keyDown(window, { key: "1", altKey: true });
    fireEvent.keyDown(screen.getByLabelText("Or any other category"), { key: "1" });
    fireEvent.keyDown(screen.getByRole("checkbox", { name: "Select all" }), { key: "1" });
    expect(POST).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Skip" }));
    expect(title()).toHaveTextContent("in");
    await user.click(screen.getByRole("button", { name: /^two/ }));
    expect(title()).toHaveTextContent("two");
    fireEvent.change(screen.getByLabelText("Or any other category"), { target: { value: "" } });
    expect(POST).not.toHaveBeenCalled();
  });

  it("categorises a selection, then undoes it", async () => {
    const user = userEvent.setup();
    render(<ReviewPane rows={rows} categories={categories} uncategorised={uncategorised} />);
    const all = () => screen.getByRole("checkbox", { name: "Select all" });
    await user.click(all());
    expect(screen.getByLabelText("Category for selected")).toBeDisabled();
    await user.click(all());
    const one = () => screen.getByRole("checkbox", { name: /^Select one/ });
    await user.click(one());
    await user.click(one());
    await user.click(one());
    await user.selectOptions(screen.getByLabelText("Category for selected"), "food");
    POST.mockResolvedValueOnce({ error: {} });
    await user.click(screen.getByRole("button", { name: "Categorise 1" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't categorise this.");
    await user.click(screen.getByRole("button", { name: "Categorise 1" }));
    await waitFor(() => expect(toast).toHaveBeenCalled());
    expect(toast.mock.calls[0][0]).toBe("Categorised 1 as Food.");
    POST.mockResolvedValueOnce({ error: {} });
    await user.keyboard("z");
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't undo.");
    POST.mockClear();
    await user.keyboard("z");
    await waitFor(() => expect(POST).toHaveBeenCalledTimes(1));
    await user.keyboard("z");
    expect(POST).toHaveBeenCalledTimes(1);
  });
});

describe("loaders with full data", () => {
  const account = { id: "a", nickname: "Cash", type: "cash", last4: null };

  it("passes categories, people and the edit right through", async () => {
    const full = {
      "/transfer-proposals": { results: [] },
      "/transfer-matches": { results: [] },
      "/outside-transfers": { results: [] },
      "/categories": [
        { id: "food", name: "Food", kind: "expense", active: true },
        { id: "pay", name: "Pay", kind: "income", active: true },
      ],
      "/entries": { results: [{ id: "e1" }] },
      "/people": { results: [{ id: "p", display_name: "Sam" }] },
      "/settings/accounts": {},
    };
    api(full);
    const a = render(await TransfersLoader());
    expect(screen.getByText(/^panel true/)).toBeInTheDocument();
    a.unmount();
    const b = render(await TransfersLoader({ cards: true }));
    expect(screen.getByText("No transfers waiting.")).toBeInTheDocument();
    b.unmount();
    render(await TransfersLoader({ table: true }));
    expect(screen.getByRole("button", { name: "Link entries" })).toBeInTheDocument();
  });

  it("treats missing entries and people as none in the table", async () => {
    api({ "/transfer-proposals": {}, "/transfer-matches": {}, "/outside-transfers": {}, "/categories": [] });
    render(await TransfersLoader({ table: true }));
    expect(screen.getByText("Nothing here.")).toBeInTheDocument();
  });

  it("draws gap cards without a next page", async () => {
    api({ "/coverage": { results: [{ month: "2026-11", state: "missing", account }] } });
    render(await GapList({ searchParams: Promise.resolve({}), cards: true }));
    expect(screen.queryByRole("link", { name: "Show more" })).toBeNull();
  });

  it("ignores a second choice while the first is saving", async () => {
    const user = userEvent.setup();
    POST.mockReturnValue(new Promise(() => undefined));
    render(<ReviewPane rows={rows} categories={categories} uncategorised={uncategorised} />);
    await user.keyboard("11");
    expect(POST).toHaveBeenCalledTimes(1);
  });
});
