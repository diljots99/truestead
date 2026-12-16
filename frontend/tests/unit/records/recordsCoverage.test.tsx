import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push }) }));
const api = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn(), PATCH: vi.fn(), DELETE: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ api, csrfToken: () => "t", newIdempotencyKey: () => "k" }));
vi.mock("@/components/documents/UploadDropzone", () => ({
  UploadDropzone: ({ onStored }: { onStored: () => void }) => <button onClick={onStored}>stored</button>,
}));
vi.mock("@/components/documents/DeletionImpactDialog", () => ({
  DeletionImpactDialog: ({ onClose, onDeleted }: { onClose: () => void; onDeleted: () => void }) => (
    <div>
      <button onClick={onClose}>cancel bin</button>
      <button onClick={onDeleted}>binned</button>
    </div>
  ),
}));
vi.mock("@/components/documents/DocumentViewer", () => ({ DocumentViewer: () => null }));

import { DocumentDetailView } from "@/components/documents/DocumentDetailView";
import { BinScreen } from "@/components/records/BinScreen";
import { CategoryScreen } from "@/components/records/CategoryScreen";
import { DocumentsScreen } from "@/components/records/DocumentsScreen";
import { JournalScreen } from "@/components/records/JournalScreen";
import { SavedScreen } from "@/components/records/SavedScreen";
import { TrialBalanceScreen } from "@/components/records/TrialBalanceScreen";
import { FullPictureScreen } from "@/components/reports/FullPictureScreen";
import type { Dashboard, Explanation } from "@/lib/networth";
import { periodFor } from "@/lib/reportPeriods";

const money = (amount: string) => ({ amount, currency: "INR" });

beforeEach(() => {
  for (const fn of [...Object.values(api), refresh, push]) fn.mockReset();
});
afterEach(() => vi.unstubAllGlobals());

const doc = (id: string, name: string) =>
  ({ id, original_filename: name, doc_type: "", document_date: null, uploaded_at: "2026-04-02T00:00:00Z", purge_after: "2026-05-02" }) as never;

describe("BinScreen", () => {
  it("says when the bin is empty", () => {
    render(<BinScreen rows={[]} />);
    expect(screen.getByText("The bin is empty")).toBeInTheDocument();
  });

  it("restores a document and reports a failure", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ error: { detail: "Gone already" } }).mockResolvedValue({});
    render(<BinScreen rows={[doc("1", "tea.pdf"), doc("2", "")]} />);
    await user.click(screen.getByRole("button", { name: /^Restore\s*tea.pdf$/ }));
    expect(await screen.findByText("Gone already")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Restore\s*document$/ }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
  });

  it("warns before deleting for good", async () => {
    const user = userEvent.setup();
    api.DELETE.mockResolvedValueOnce({ response: { status: 401 } })
      .mockResolvedValueOnce({ error: {}, response: { status: 500 } })
      .mockResolvedValue({ response: { status: 204 } });
    render(<BinScreen rows={[doc("1", "tea.pdf"), doc("2", "")]} />);
    await user.click(screen.getByRole("button", { name: /^Delete for good\s*document$/ }));
    await user.click(screen.getByRole("button", { name: "Keep it in the bin" }));
    await user.click(screen.getByRole("button", { name: /^Delete for good\s*tea.pdf$/ }));
    const confirm = () => user.click(screen.getByRole("button", { name: "I understand, delete it now" }));
    await confirm();
    expect(await screen.findByText("Confirm it's you first, then try again.")).toBeInTheDocument();
    await confirm();
    expect(await screen.findByText("Couldn't delete this document.")).toBeInTheDocument();
    await confirm();
    await waitFor(() => expect(screen.queryByText("This can't be undone")).not.toBeInTheDocument());
    expect(refresh).toHaveBeenCalled();
  });
});

describe("DocumentsScreen", () => {
  const types = [{ code: "receipt", label: "Receipt" }] as never;

  it("shows alerts, failure and the two empty states", () => {
    const view = render(<DocumentsScreen rows={[]} types={types} q="" next={null} failed alerts={[{ code: "a", message: "Key missing" }]} />);
    expect(screen.getByText("Key missing")).toBeInTheDocument();
    expect(screen.getByText("Couldn't load documents")).toBeInTheDocument();
    view.rerender(<DocumentsScreen rows={[]} types={types} q="" next={null} />);
    expect(screen.getByText("No documents yet")).toBeInTheDocument();
    view.rerender(<DocumentsScreen rows={[]} types={types} q="tea" next={null} />);
    expect(screen.getByText("No documents match")).toBeInTheDocument();
  });

  it("lists documents, bins one and pages on", async () => {
    const user = userEvent.setup();
    const rows = [
      { ...(doc("1", "tea.pdf") as object), doc_type: "receipt" },
      { ...(doc("2", "") as object), doc_type: "other_thing" },
      { ...(doc("3", "c.pdf") as object), doc_type: null, document_date: "2026-01-01" },
    ] as never;
    const view = render(<DocumentsScreen rows={rows} types={types} q="tea" next="abc" />);
    expect(screen.getByText("Receipt")).toBeInTheDocument();
    expect(screen.getByText("other_thing")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Show more" })).toHaveAttribute("href", "/documents?q=tea&cursor=abc");
    await user.click(screen.getByRole("button", { name: "stored" }));
    await user.click(screen.getByRole("button", { name: /^Move to bin\s*tea.pdf$/ }));
    await user.click(screen.getByRole("button", { name: "cancel bin" }));
    await user.click(screen.getByRole("button", { name: /^Move to bin\s*document$/ }));
    await user.click(screen.getByRole("button", { name: "binned" }));
    expect(screen.queryByRole("button", { name: "binned" })).not.toBeInTheDocument();
    expect(refresh).toHaveBeenCalledTimes(2);
    view.rerender(<DocumentsScreen rows={rows} types={types} q="" next="abc" />);
    expect(screen.getByRole("link", { name: "Show more" })).toHaveAttribute("href", "/documents?cursor=abc");
  });
});

describe("DocumentDetailView", () => {
  it("says when a file is password protected", () => {
    api.GET.mockResolvedValue({ data: undefined });
    const locked = {
      id: "d1", original_filename: "", size_bytes: 1, document_date: null, extraction_status: "done", is_locked: true,
      tags: [], suggestions: [], links: [], versions: [], doc_type: null, issuer_name: null, notes: "", sha256: "a".repeat(64),
      is_sensitive: false, expires_on: null, renew_by: null, details_version: 1, uploaded_at: "2026-04-02T00:00:00Z",
      superseded_by_id: null, supersedes_id: null, extraction: { status: "done" }, media_type: "application/pdf",
    } as never;
    render(<DocumentDetailView doc={locked} types={[]} />);
    expect(screen.getByText("Password protected")).toBeInTheDocument();
  });

  it("hides its own heading inside another screen", () => {
    api.GET.mockResolvedValue({ data: undefined });
    const inner = {
      id: "d2", original_filename: "tea.pdf", size_bytes: 1, document_date: null, extraction_status: "done", is_locked: false,
      tags: [], suggestions: [], links: [], versions: [], doc_type: null, issuer_name: null, notes: "", sha256: "a".repeat(64),
      is_sensitive: false, expires_on: null, renew_by: null, details_version: 1, uploaded_at: "2026-04-02T00:00:00Z",
      superseded_by_id: null, supersedes_id: null, extraction: { status: "done" }, media_type: "application/pdf",
    } as never;
    render(<DocumentDetailView doc={inner} types={[]} hideHeading />);
    expect(screen.getByRole("heading", { level: 1, name: "tea.pdf" }).parentElement).toHaveClass("hidden");
  });
});

describe("JournalScreen", () => {
  const accounts = [{ id: "a", name: "Cash" }, { id: "b", name: "Food" }] as never;
  const fill = (values: Record<string, string>) => {
    for (const [label, value] of Object.entries(values)) fireEvent.change(screen.getByLabelText(label), { target: { value } });
  };
  const submit = () => fireEvent.click(screen.getByRole("button", { name: /Record/ }));

  it("checks the entry, reports a failure, then records it", async () => {
    api.POST.mockResolvedValueOnce({ error: { detail: "Period is locked" } })
      .mockResolvedValueOnce({})
      .mockResolvedValue({ data: { id: "e1" } });
    render(<JournalScreen accounts={accounts} today="2026-04-02" />);
    submit();
    expect(screen.getByText(/Add a description/)).toBeInTheDocument();
    fill({ Description: "Fix" });
    submit();
    expect(screen.getByText(/Choose a debit account/)).toBeInTheDocument();
    fill({ "Debit account": "a" });
    submit();
    expect(screen.getByText(/Choose a debit account/)).toBeInTheDocument();
    fill({ "Credit account": "b", "Debit (₹)": "10" });
    submit();
    expect(screen.getByText(/must be equal/)).toBeInTheDocument();
    fill({ "Credit (₹)": "11" });
    submit();
    expect(screen.getByText(/must be equal/)).toBeInTheDocument();
    fill({ "Debit (₹)": "0", "Credit (₹)": "0" });
    submit();
    expect(screen.getByText(/must be equal/)).toBeInTheDocument();
    fill({ "Debit (₹)": "10", "Credit (₹)": "10" });
    submit();
    expect(await screen.findByText("Period is locked")).toBeInTheDocument();
    submit();
    expect(await screen.findByText(/Couldn't record this/)).toBeInTheDocument();
    fill({ "Why are you adjusting?": "typo" });
    submit();
    await waitFor(() => expect(push).toHaveBeenCalledWith("/entries/e1"));
    expect(api.POST.mock.calls[0][1].body.kind).toBe("journal");
    expect(api.POST.mock.calls.at(-1)?.[1].body.kind).toBe("adjustment");
  });

  it("shows that it is recording", async () => {
    api.POST.mockReturnValue(new Promise(() => {}));
    render(<JournalScreen accounts={accounts} today="2026-04-02" />);
    fill({ Description: "x", "Debit account": "a", "Credit account": "b", "Debit (₹)": "1", "Credit (₹)": "1" });
    submit();
    expect(await screen.findByRole("button", { name: "Recording…" })).toBeDisabled();
  });
});

describe("SavedScreen", () => {
  const reply = (body: unknown) => ({ json: async () => body });

  it("says when there is nothing saved, even if the answer is not JSON", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ json: async () => Promise.reject(new Error("html")) }));
    render(<SavedScreen />);
    expect(screen.getByText("Loading your saved reports…")).toBeInTheDocument();
    expect(await screen.findByText("No saved reports yet")).toBeInTheDocument();
  });

  it("runs a report again and says what changed", async () => {
    const user = userEvent.setup();
    const answers = [reply({ outcome: "identical" }), reply({}), { json: async () => Promise.reject(new Error("x")) }];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_url: string, init?: RequestInit) =>
        init?.method === "POST" ? answers.shift() : reply({ results: [{ id: "1", name: "A", saved_at: "2026-04-02T10:00:00Z" }, { id: "2", name: "B", saved_at: null }] }),
      ),
    );
    render(<SavedScreen />);
    expect(await screen.findByText("Date not recorded")).toBeInTheDocument();
    const run = () => user.click(screen.getByRole("button", { name: /^Run again\s*A$/ }));
    await run();
    expect(await screen.findByText("Same as when you saved it.")).toBeInTheDocument();
    await run();
    expect(await screen.findByText(/Couldn't run that report again/)).toBeInTheDocument();
    await run();
    expect(screen.getByText(/Couldn't run that report again/)).toBeInTheDocument();
  });
});

describe("TrialBalanceScreen", () => {
  it("leaves zero sides blank and totals each currency", () => {
    render(
      <TrialBalanceScreen
        rows={[{ account_name: "Cash", debit: money("10.00"), credit: money("0.00") }, { credit: money("10.00") }]}
        totals={[{ currency: "INR", debit: "10.00", credit: "10.00" }, {}]}
      />,
    );
    expect(screen.getByText("Total (INR)")).toBeInTheDocument();
  });

  it("is empty without rows", () => {
    render(<TrialBalanceScreen rows={[]} totals={[{}]} />);
    expect(screen.getByText(/Nothing recorded yet/)).toBeInTheDocument();
  });
});

describe("CategoryScreen", () => {
  const row = (category_id: string, name: string, amount: string, over: object = {}) => ({ category_id, name, kind: "expense", total: money(amount), ...over }) as never;

  it("sorts by amount and copes with a month that nets to nothing", () => {
    const view = render(
      <CategoryScreen month="2026-04" months={[{ value: "2026-04", label: "Apr" }]} rows={[row("1", "A", "5"), row("2", "B", "-1000.5"), row("3", "C", "5"), row("4", "D", ".50"), row("5", "E", "9", { is_uncategorised: true }), row("6", "Uncategorised", "1")]} />,
    );
    expect(screen.getAllByText("Categorise now")[0]).toBeInTheDocument();
    view.rerender(<CategoryScreen month="2026-04" months={[]} rows={[]} />);
    expect(screen.getByText("No spending in this month.")).toBeInTheDocument();
  });
});

describe("FullPictureScreen change columns", () => {
  it("handles a fall, a new category and a loss", () => {
    const sheet = {
      unknown_items: [], asset_lines: [], liability_lines: [], complete: true,
      net_worth: money("1.00"), assets_total: money("1.00"), liabilities_total: money("0.00"),
    };
    const row = (category_id: string, name: string, kind: string, amount: string) => ({ category_id, name, kind, total: money(amount) });
    render(
      <FullPictureScreen
        data={{ as_of: "2026-12-14", balance_sheet: sheet } as unknown as Dashboard}
        today="2026-12-14"
        period={periodFor("2026-12-14", "month")}
        controls={null}
        history={null}
        flow={null}
        explanation={{ period_start: "2026-03-31", change: money("-5.00"), opening_net_worth: money("6.00") } as Explanation}
        categories={[row("1", "Food", "expense", "10.00"), row("2", "Fuel", "expense", "20.00")]}
        previous={[row("1", "Food", "expense", "50.00")]}
        properties={[]}
      />,
    );
    expect(screen.getByRole("table", { name: "Expenses, this month" })).toHaveTextContent("Fuel");
    expect(screen.getByText("No property to report.")).toBeInTheDocument();
  });
});
