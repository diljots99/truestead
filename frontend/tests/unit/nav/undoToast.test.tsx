import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ListFilterBar } from "@/components/ui/ListFilterBar";
import { ToastProvider, useToast } from "@/components/ui/Toast";

function Trigger({ undo }: { undo: () => void }) {
  const { toast } = useToast();
  return <button onClick={() => toast("Categorised", { undo })}>go</button>;
}

describe("undo toast", () => {
  it("runs undo once and removes the toast", async () => {
    const undo = vi.fn();
    const user = userEvent.setup();
    render(<ToastProvider><Trigger undo={undo} /></ToastProvider>);
    await user.click(screen.getByText("go"));
    await user.click(screen.getByRole("button", { name: "Undo" }));
    expect(undo).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Categorised")).toBeNull();
  });
});

describe("ListFilterBar", () => {
  it("applies a preset range and says what ignores the filter", async () => {
    const onChange = vi.fn();
    const user = userEvent.setup();
    render(<ListFilterBar value={{ q: "", preset: "this-month", range: null }} onChange={onChange} today="2026-12-15" ignoredBy="The totals cards" />);
    await user.selectOptions(screen.getByLabelText("Dates"), "last-month");
    expect(onChange).toHaveBeenCalledWith({ q: "", preset: "last-month", range: { from: "2026-11-01", to: "2026-11-30" } });
    expect(screen.getByText(/totals cards do not follow/i)).toBeTruthy();
  });
});
