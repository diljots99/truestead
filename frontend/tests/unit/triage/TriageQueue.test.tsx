import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
const refresh = vi.fn();
const f05 = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh }) }));
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...args: unknown[]) => f05(...args),
}));

import { TriageQueue } from "@/components/triage/TriageQueue";
import type { TriageItem } from "@/lib/f05";

const CATS = [
  { category_id: "c1", name: "Groceries" },
  { category_id: "c2", name: "Dining out" },
];

function item(n: number, over: Partial<TriageItem> = {}): TriageItem {
  return {
    line_id: `l${n}`,
    entry_id: `e${n}`,
    date: "2026-11-03",
    description: `Shop ${n}`,
    amount: "100.00",
    side: "D",
    payee: { id: "p1", name: "Corner Shop" },
    same_payee_count: 3,
    locked: false,
    suggestion: { id: "s", category_id: "c1", confidence: "0.7000", reason: "Matches a rule" },
    choices: [],
    ...over,
  };
}

const ok = (data: unknown) => Promise.resolve({ ok: true, data });
const bad = (message: string) => Promise.resolve({ ok: false, message });

beforeEach(() => {
  f05.mockReset();
  push.mockReset();
  refresh.mockReset();
});

describe("TriageQueue", () => {
  it("empty: nothing left", () => {
    render(<TriageQueue items={[]} total="0.00" categories={CATS} />);
    expect(screen.getByText("Nothing left to categorise")).toBeInTheDocument();
  });

  it("accepting saves, moves on, announces and allows undo", async () => {
    f05.mockReturnValueOnce(ok({ results: [{ line_id: "l1", result: "applied" }] }));
    render(<TriageQueue items={[item(1), item(2, { payee: null, suggestion: null })]} total="200.00" categories={CATS} />);
    expect(screen.getByText(/2 to go/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Accept suggestion" }));
    expect(await screen.findByText("Saved. Shop 1 is categorised.")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Shop 2" })).toBeInTheDocument();
    expect(f05.mock.calls[0][2]).toEqual({ decisions: [{ line_id: "l1", action: "accept", category_id: undefined }] });
    f05.mockReturnValueOnce(ok({ results: [{ line_id: "l1", result: "undone" }] }));
    await userEvent.click(screen.getByRole("button", { name: "Undo last" }));
    expect(await screen.findByText("Undone. The line is back in the queue.")).toBeInTheDocument();
    expect(refresh).toHaveBeenCalled();
    expect(f05.mock.calls[1][2].decisions[0]).toMatchObject({ line_id: "l1", action: "undo" });
  });

  it("the last line decided empties the queue and says so", async () => {
    f05.mockReturnValueOnce(ok({ results: [{ line_id: "l1", result: "applied" }] }));
    render(<TriageQueue items={[item(1)]} total="100.00" categories={CATS} />);
    await userEvent.click(screen.getByRole("button", { name: "Accept suggestion" }));
    expect(await screen.findByText("Nothing left to categorise")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Saved. Shop 1 is categorised.");
  });

  it("skipping sends the line to the back", async () => {
    f05.mockReturnValueOnce(ok({ results: [{ line_id: "l1", result: "skipped" }] }));
    render(<TriageQueue items={[item(1), item(2)]} total="200.00" categories={CATS} />);
    await userEvent.click(screen.getByRole("button", { name: "Skip" }));
    expect(await screen.findByRole("region", { name: "Shop 2" })).toBeInTheDocument();
  });

  it("transfer and split hand off to their screens", async () => {
    f05.mockReturnValueOnce(ok({ results: [{ line_id: "l1", result: "handoff", handoff: "/accounts/transfers?entry=e1" }] }));
    render(<TriageQueue items={[item(1)]} total="100.00" categories={CATS} />);
    await userEvent.click(screen.getByRole("button", { name: "This is a transfer" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/accounts/transfers?entry=e1"));
  });

  it("a failed save keeps the line and shows the reason", async () => {
    f05.mockReturnValueOnce(bad("Couldn't save. Try again."));
    render(<TriageQueue items={[item(1)]} total="100.00" categories={CATS} />);
    await userEvent.click(screen.getByRole("button", { name: "Skip" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't save. Try again.");
    expect(screen.getByRole("region", { name: "Shop 1" })).toBeInTheDocument();
  });

  it("a handoff without an address is treated like any other decision", async () => {
    f05.mockReturnValueOnce(ok({ results: [{ line_id: "l1", result: "handoff" }] }));
    render(<TriageQueue items={[item(1), item(2)]} total="100.00" categories={CATS} />);
    await userEvent.click(screen.getByRole("button", { name: "Split" }));
    expect(await screen.findByRole("region", { name: "Shop 2" })).toBeInTheDocument();
    expect(push).not.toHaveBeenCalled();
  });

  it("undo does nothing when there is nothing to undo", async () => {
    render(<TriageQueue items={[item(1)]} total="100.00" categories={CATS} />);
    expect(screen.queryByRole("button", { name: "Undo last" })).toBeNull();
  });

  it("all from this payee previews, then applies", async () => {
    f05.mockReturnValueOnce(ok({ token: "t1", count: 3, locked: 1 }));
    f05.mockReturnValueOnce(ok({ changed: 3 }));
    render(<TriageQueue items={[item(1), item(2)]} total="200.00" categories={CATS} />);
    await userEvent.click(screen.getByRole("button", { name: /Use this for all 3 from Corner Shop/ }));
    expect(await screen.findByText("Categorise 3 lines as Groceries?")).toBeInTheDocument();
    expect(screen.getByText(/1 in locked months stay as they are/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Categorise 3" }));
    expect(await screen.findByText("Nothing left to categorise")).toBeInTheDocument();
    expect(f05.mock.calls[1][2]).toEqual({ preview_id: "t1" });
    expect(refresh).toHaveBeenCalled();
  });

  it("a preview can be cancelled, and has no locked sentence when none are locked", async () => {
    f05.mockReturnValueOnce(ok({ token: "t1", count: 2, locked: 0 }));
    render(<TriageQueue items={[item(1, { suggestion: { id: "s", category_id: "zz", confidence: "0.7", reason: "r" } })]} total="1.00" categories={CATS} />);
    await userEvent.click(screen.getByRole("button", { name: /Use this for all/ }));
    expect(await screen.findByText("Categorise 2 lines as this category?")).toBeInTheDocument();
    expect(screen.queryByText(/locked months/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByText(/Categorise 2 lines/)).toBeNull();
  });

  it("a failed preview or a stale apply shows why and closes the preview", async () => {
    f05.mockReturnValueOnce(bad("Couldn't preview that. Try again."));
    render(<TriageQueue items={[item(1)]} total="1.00" categories={CATS} />);
    await userEvent.click(screen.getByRole("button", { name: /Use this for all/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't preview that");
    f05.mockReturnValueOnce(ok({ token: "t1", count: 3, locked: 0 }));
    f05.mockReturnValueOnce(bad("Those lines changed since you looked. Preview again."));
    await userEvent.click(screen.getByRole("button", { name: /Use this for all/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Categorise 3" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Those lines changed");
    expect(screen.queryByRole("button", { name: "Categorise 3" })).toBeNull();
  });

  it("offers no bulk action for a single line, no payee or no suggestion", () => {
    const { rerender } = render(<TriageQueue items={[item(1, { same_payee_count: 1 })]} total="1.00" categories={CATS} />);
    expect(screen.queryByRole("button", { name: /Use this for all/ })).toBeNull();
    rerender(<TriageQueue key="a" items={[item(2, { payee: null })]} total="1.00" categories={CATS} />);
    expect(screen.queryByRole("button", { name: /Use this for all/ })).toBeNull();
    rerender(<TriageQueue key="b" items={[item(3, { suggestion: null })]} total="1.00" categories={CATS} />);
    expect(screen.queryByRole("button", { name: /Use this for all/ })).toBeNull();
  });
});
