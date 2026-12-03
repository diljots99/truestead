import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { TriageCard } from "@/components/triage/TriageCard";
import type { TriageItem } from "@/lib/f05";

const CATS = [
  { category_id: "c1", name: "Groceries" },
  { category_id: "c2", name: "Dining out" },
  { category_id: "c3", name: "Gifts" },
];

function item(over: Partial<TriageItem> = {}): TriageItem {
  return {
    line_id: "l1",
    entry_id: "e1",
    date: "2026-11-03",
    description: "Corner shop",
    amount: "450.00",
    side: "D",
    payee: { id: "p1", name: "Corner Shop" },
    same_payee_count: 3,
    locked: false,
    suggestion: { id: "s1", category_id: "c1", confidence: "0.7000", reason: "Matches a rule" },
    choices: [{ category_id: "c2", name: "Dining out" }],
    ...over,
  };
}

describe("TriageCard states", () => {
  it("default: facts, the suggestion in words and the shortcuts", () => {
    render(<TriageCard item={item()} categories={CATS} onDecide={vi.fn()} />);
    expect(screen.getByRole("region", { name: "Corner shop" })).toBeInTheDocument();
    expect(screen.getByText(/Suggested: Groceries · Medium confidence \(0\.7000\)/)).toBeInTheDocument();
    expect(screen.getByText(/Corner Shop/)).toBeInTheDocument();
    expect(screen.getByText(/Keys: Enter accepts/)).toBeInTheDocument();
  });

  it("shows a split suggestion, a credit and no payee", () => {
    render(
      <TriageCard
        item={item({ side: "C", payee: null, suggestion: { id: "s", category_id: null, confidence: "0.4000", reason: "r" } })}
        categories={CATS}
        onDecide={vi.fn()}
      />,
    );
    expect(screen.getByText(/Suggested: a split · Low confidence/)).toBeInTheDocument();
  });

  it("a suggestion for a category not in the list reads as a split", () => {
    render(
      <TriageCard
        item={item({ suggestion: { id: "s", category_id: "gone", confidence: "0.95", reason: "r" } })}
        categories={CATS}
        onDecide={vi.fn()}
      />,
    );
    expect(screen.getByText(/Suggested: a split · High confidence/)).toBeInTheDocument();
  });

  it("without a suggestion there is nothing to accept", () => {
    render(<TriageCard item={item({ suggestion: null })} categories={CATS} onDecide={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Accept suggestion" })).toBeNull();
  });

  it("loading: busy disables the controls and marks the region", () => {
    render(<TriageCard item={item()} categories={CATS} busy onDecide={vi.fn()} />);
    expect(screen.getByRole("region")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByRole("button", { name: "Skip" })).toBeDisabled();
  });

  it("disabled: a locked month is read-only and says why", () => {
    render(<TriageCard item={item({ locked: true })} categories={CATS} onDecide={vi.fn()} />);
    expect(screen.getByText("This month is locked.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Accept suggestion" })).toBeDisabled();
  });

  it("error: the message is announced and the card stays", () => {
    render(<TriageCard item={item()} categories={CATS} error="Couldn't save. Try again." onDecide={vi.fn()} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't save. Try again.");
  });
});

describe("TriageCard actions", () => {
  it("buttons decide", async () => {
    const onDecide = vi.fn();
    render(<TriageCard item={item()} categories={CATS} canUndo onDecide={onDecide} />);
    await userEvent.click(screen.getByRole("button", { name: "Dining out" }));
    await userEvent.click(screen.getByRole("button", { name: "Accept suggestion" }));
    await userEvent.click(screen.getByRole("button", { name: "Skip" }));
    await userEvent.click(screen.getByRole("button", { name: "Split" }));
    await userEvent.click(screen.getByRole("button", { name: "This is a transfer" }));
    await userEvent.click(screen.getByRole("button", { name: "Undo last" }));
    expect(onDecide.mock.calls).toEqual([["set", "c2"], ["accept"], ["skip"], ["split"], ["transfer"], ["undo"]]);
  });

  it("type-ahead filters the categories and picking one decides", async () => {
    const onDecide = vi.fn();
    render(<TriageCard item={item()} categories={CATS} onDecide={onDecide} />);
    await userEvent.type(screen.getByRole("combobox", { name: "Find a category" }), "gif");
    expect(screen.getAllByRole("option")).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "Gifts" }));
    expect(onDecide).toHaveBeenCalledWith("set", "c3");
    expect(screen.queryByRole("listbox")).toBeNull();
  });

  it("keys on the card: Enter, S, T, K, Z", () => {
    const onDecide = vi.fn();
    render(<TriageCard item={item()} categories={CATS} canUndo onDecide={onDecide} />);
    const card = screen.getByRole("region");
    for (const key of ["Enter", "s", "t", "k", "z"]) fireEvent.keyDown(card, { key });
    expect(onDecide.mock.calls.map((c) => c[0])).toEqual(["accept", "skip", "transfer", "split", "undo"]);
  });

  it("keys do nothing without a suggestion or undo, for other keys, in the search box or when disabled", async () => {
    const onDecide = vi.fn();
    const { rerender } = render(<TriageCard item={item({ suggestion: null })} categories={CATS} onDecide={onDecide} />);
    const card = screen.getByRole("region");
    fireEvent.keyDown(card, { key: "Enter" });
    fireEvent.keyDown(card, { key: "z" });
    fireEvent.keyDown(card, { key: "x" });
    await userEvent.type(screen.getByRole("combobox"), "sk");
    expect(onDecide).not.toHaveBeenCalled();
    rerender(<TriageCard item={item({ locked: true })} categories={CATS} onDecide={onDecide} />);
    fireEvent.keyDown(screen.getByRole("region"), { key: "s" });
    expect(onDecide).not.toHaveBeenCalled();
  });
});
