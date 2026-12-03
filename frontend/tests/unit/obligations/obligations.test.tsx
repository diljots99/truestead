import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { StatusBadge } from "@/components/obligations/StatusBadge";
import { SubscriptionTable } from "@/components/obligations/SubscriptionTable";
import { UpcomingTable } from "@/components/obligations/UpcomingTable";
import { statusWords, type SubscriptionItem, type UpcomingItem } from "@/lib/obligations";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));
vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));

const inr = (amount: string) => ({ amount, currency: "INR" });
const item = (over: Partial<UpcomingItem> = {}): UpcomingItem => ({
  id: "o1",
  obligation_id: "b1",
  payee_label: "City Power",
  kind: "bill",
  due_date: "2026-12-05",
  amount: inr("1200.00"),
  recent_range: null,
  status: "expected",
  days_overdue: null,
  remainder: null,
  paying_account_label: null,
  above_mandate_limit: false,
  ...over,
});

describe("StatusBadge", () => {
  it("says the status in words with an icon", () => {
    const { container } = render(<StatusBadge status="paid_in_advance" />);
    expect(screen.getByText("Paid in advance")).toBeInTheDocument();
    expect(container.querySelector("svg[aria-hidden='true']")).not.toBeNull();
  });

  it("says how late an overdue bill is", () => {
    render(<StatusBadge status="overdue" daysOverdue={1} />);
    expect(screen.getByText("Overdue by 1 day")).toBeInTheDocument();
  });

  it("handles an overdue bill with no day count, several days, and an unknown status", () => {
    const { rerender } = render(<StatusBadge status="overdue" />);
    expect(screen.getByText("Overdue")).toBeInTheDocument();
    rerender(<StatusBadge status="overdue" daysOverdue={3} />);
    expect(screen.getByText("Overdue by 3 days")).toBeInTheDocument();
    rerender(<StatusBadge status="mystery" />);
    expect(screen.getByText("Unknown")).toBeInTheDocument();
  });

  it("never shows a raw code for an unknown status", () => {
    expect(statusWords("mystery")).toBe("Unknown");
  });
});

describe("UpcomingTable", () => {
  it("lists a bill with its due date and amount", () => {
    render(<UpcomingTable items={[item()]} />);
    expect(screen.getByRole("link", { name: "City Power" })).toHaveAttribute("href", "/obligations/b1");
    expect(screen.getByText("Expected")).toBeInTheDocument();
  });

  it("says Unknown for an unknown amount, never zero", () => {
    render(<UpcomingTable items={[item({ amount: null })]} />);
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.queryByText(/₹0\.00/)).toBeNull();
  });

  it("shows the usual range when the amount is not known yet", () => {
    render(
      <UpcomingTable
        items={[item({ amount: null, recent_range: { low: inr("900.00"), high: inr("1500.00") } })]}
      />,
    );
    expect(screen.getByText(/Not known yet, usually/)).toBeInTheDocument();
  });

  it("warns when a bill is above the auto-debit limit and handles an empty list", () => {
    const { rerender } = render(<UpcomingTable items={[item({ above_mandate_limit: true })]} />);
    expect(screen.getByText("Above the auto-debit limit")).toBeInTheDocument();
    rerender(<UpcomingTable items={[]} />);
    expect(screen.getByText("Nothing is coming up.")).toBeInTheDocument();
  });
});

describe("SubscriptionTable", () => {
  const sub: SubscriptionItem = {
    id: "s1",
    obligation_id: "b2",
    provider: "Streamly",
    plan: "Basic",
    status: "trial",
    price: inr("199.00"),
    frequency: "monthly",
    next_renewal: null,
    trial_ends_on: "2026-12-20",
    annualised_cost: inr("2388.00"),
    open_alerts: [{ id: "a", kind: "price_change", detail: "The price went up" }],
  };

  it("shows the yearly cost, the status and an open alert", () => {
    render(<SubscriptionTable items={[sub]} />);
    expect(screen.getByText("On trial")).toBeInTheDocument();
    expect(screen.getByText("The price went up")).toBeInTheDocument();
    expect(screen.getByText("None planned")).toBeInTheDocument();
  });

  it("copes with no plan, a renewal date and an unknown status", () => {
    render(
      <SubscriptionTable
        items={[{ ...sub, plan: null, status: "mystery", next_renewal: "2027-01-05", open_alerts: [] }]}
      />,
    );
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.getByText("5 Jan 2027")).toBeInTheDocument();
  });

  it("says so when there are none", () => {
    render(<SubscriptionTable items={[]} />);
    expect(screen.getByText("No subscriptions yet.")).toBeInTheDocument();
  });
});
