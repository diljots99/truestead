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

import { FilteredUpcoming } from "@/components/obligations/FilteredUpcoming";

describe("FilteredUpcoming", () => {
  const item = (id: string, payee: string, due: string) => ({
    id, obligation_id: id, payee_label: payee, kind: "bill", due_date: due, amount: null, recent_range: null,
    status: "upcoming", days_overdue: null, remainder: null, paying_account_label: null, above_mandate_limit: false,
  });
  it("filters by search words", async () => {
    const user = userEvent.setup();
    render(<FilteredUpcoming today="2026-12-15" items={[item("1", "Electricity", "2026-12-20"), item("2", "Broadband", "2026-12-22")]} />);
    await user.type(screen.getByLabelText("Search"), "broad");
    expect(screen.queryByText("Electricity")).toBeNull();
    expect(screen.getByText("Broadband")).toBeTruthy();
  });
});

import { FilteredDues } from "@/components/cards/FilteredDues";

describe("FilteredDues", () => {
  const bill = (id: string, nick: string, due: string | null) =>
    ({ statement_id: id, account_id: id, card: { nickname: nick, last4: null }, due_date: due, remaining: null, status: "open", on_time: null }) as never;
  it("filters by card name and by date range", async () => {
    const user = userEvent.setup();
    render(<FilteredDues today="2026-12-15" bills={[bill("1", "HDFC Regalia", "2026-12-20"), bill("2", "SBI Cashback", "2027-02-01")]} />);
    await user.type(screen.getByLabelText("Search"), "sbi");
    expect(screen.queryByText(/HDFC/)).toBeNull();
    expect(screen.getByText(/SBI Cashback/)).toBeTruthy();
    await user.clear(screen.getByLabelText("Search"));
    await user.selectOptions(screen.getByLabelText("Dates"), "this-month");
    expect(screen.getByText(/HDFC Regalia/)).toBeTruthy();
    expect(screen.queryByText(/SBI Cashback/)).toBeNull();
  });
});
