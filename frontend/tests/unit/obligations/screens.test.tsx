import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CalendarMonth } from "@/components/obligations/CalendarMonth";
import { DeliveryHistory } from "@/components/obligations/DeliveryHistory";
import { HorizonLinks } from "@/components/obligations/HorizonLinks";
import { OccurrenceActions } from "@/components/obligations/OccurrenceActions";
import { OccurrenceDetail } from "@/components/obligations/OccurrenceDetail";
import { type OccurrenceDetailView, type UpcomingItem, shiftMonth } from "@/lib/obligations";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));

const inr = (amount: string) => ({ amount, currency: "INR" });
const item: UpcomingItem = {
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
};
const detail = (over: Partial<OccurrenceDetailView> = {}): OccurrenceDetailView => ({
  ...item,
  matches: [],
  proposals: [],
  coverage: null,
  reminders: [],
  bill: null,
  ...over,
});

afterEach(() => vi.restoreAllMocks());

describe("shiftMonth", () => {
  it("crosses year boundaries both ways", () => {
    expect(shiftMonth("2026-12", 1)).toBe("2027-01");
    expect(shiftMonth("2026-01", -1)).toBe("2025-12");
    expect(shiftMonth("2026-06", 0)).toBe("2026-06");
  });
});

describe("CalendarMonth", () => {
  it("lists the days with something due and links the neighbouring months", () => {
    render(
      <CalendarMonth data={{ month: "2026-12", days: [{ date: "2026-12-05", occurrences: [item] }] }} />,
    );
    expect(screen.getByText("5 Dec 2026")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "City Power" })).toHaveAttribute("href", "/occurrences/o1");
    expect(screen.getByRole("link", { name: "Later month" })).toHaveAttribute(
      "href",
      "/upcoming/calendar?month=2027-01",
    );
  });

  it("says so when the month is empty", () => {
    render(<CalendarMonth data={{ month: "2026-12", days: [] }} />);
    expect(screen.getByText("Nothing is due this month.")).toBeInTheDocument();
  });
});

describe("HorizonLinks", () => {
  it("marks the current window and links the others", () => {
    render(<HorizonLinks current={30} />);
    expect(screen.getByText("Next 30 days")).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Next 7 days" })).toHaveAttribute(
      "href",
      "/upcoming?horizon_days=7",
    );
  });
});

describe("DeliveryHistory", () => {
  it("shows what was sent and how many tries it took", () => {
    render(
      <DeliveryHistory
        rows={[
          {
            alert_id: "a",
            alert_type: "bill_reminder",
            channel: "email",
            status: "sent",
            attempts: 3,
            at: "2026-12-03T04:30:00Z",
            preview: null,
          },
          {
            alert_id: "b",
            alert_type: "mystery",
            channel: "pigeon",
            status: "odd",
            attempts: 1,
            at: "2026-12-02T04:30:00Z",
            preview: null,
          },
        ]}
      />,
    );
    expect(screen.getByText("Sent, after 3 tries")).toBeInTheDocument();
    expect(screen.getByText("Alert")).toBeInTheDocument();
    expect(screen.getByText("Unknown")).toBeInTheDocument();
  });

  it("says so when nothing was sent", () => {
    render(<DeliveryHistory rows={[]} />);
    expect(screen.getByText("Nothing has been sent yet.")).toBeInTheDocument();
  });
});

describe("OccurrenceDetail", () => {
  it("shows payments, proposals, coverage, reminders and the bill state", () => {
    render(
      <OccurrenceDetail
        occurrence={detail({
          matches: [
            { id: "m1", amount: inr("1200.00"), how: "auto", state: "active" },
            { id: "m2", amount: inr("5.00"), how: "other", state: "voided" },
          ],
          proposals: [{ id: "p1", proposed_amount: inr("1200.00"), reasons: [] }],
          coverage: { periods_covered: 3, effective_per_period: inr("400.00") },
          reminders: [{ due_at: "2026-12-03T03:30:00Z", state: "scheduled" }],
          bill: { status: "needs_review", reader: null },
        })}
      />,
    );
    expect(screen.getByText(/Matched automatically/)).toBeInTheDocument();
    expect(screen.getByText(/\(undone\)/)).toBeInTheDocument();
    expect(screen.getByText("Is this your payment?")).toBeInTheDocument();
    expect(screen.getByText(/Paid in advance for 3 periods/)).toBeInTheDocument();
    expect(screen.getByText(/needs a look/)).toBeInTheDocument();
    expect(screen.getByText("3 Dec 2026")).toBeInTheDocument();
  });

  it("shows the empty states", () => {
    render(
      <OccurrenceDetail
        occurrence={detail({
          bill: { status: "read", reader: "x" },
          proposals: [
            { id: "p", proposed_amount: inr("1"), reasons: [] },
            { id: "q", proposed_amount: inr("1"), reasons: [] },
          ],
        })}
      />,
    );
    expect(screen.getAllByRole("button", { name: "Yes, it is" })).toHaveLength(2);
    expect(screen.getByText("None set.")).toBeInTheDocument();
    expect(screen.getByText("No payment matched yet.")).toBeInTheDocument();
  });
});

describe("OccurrenceActions", () => {
  it("skips with a reason and refreshes", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) });
    vi.stubGlobal("fetch", fetchMock);
    render(<OccurrenceActions occurrenceId="o1" status="expected" />);
    await userEvent.click(screen.getByRole("button", { name: "Skip this one" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/occurrences/o1/skip");
  });

  it("will not waive without a reason, then waives with one", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) });
    vi.stubGlobal("fetch", fetchMock);
    render(<OccurrenceActions occurrenceId="o1" status="expected" />);
    await userEvent.click(screen.getByRole("button", { name: "Waive it" }));
    expect(await screen.findByText("Say why, so it is clear later.")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
    await userEvent.type(screen.getByLabelText("Reason"), "Landlord waived it");
    await userEvent.click(screen.getByRole("button", { name: "Waive it" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
  });

  it("puts a closed bill back and shows a refusal", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        json: async () => ({ detail: "Only a closed item can be restored." }),
      }),
    );
    render(<OccurrenceActions occurrenceId="o1" status="waived" />);
    await userEvent.click(screen.getByRole("button", { name: "Put it back" }));
    expect(await screen.findByText("Only a closed item can be restored.")).toBeInTheDocument();
  });

  it("falls back to a plain message when the reply is not readable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, json: async () => Promise.reject(new Error("x")) }),
    );
    render(<OccurrenceActions occurrenceId="o1" status="expected" />);
    await userEvent.click(screen.getByRole("button", { name: "Skip this one" }));
    expect(await screen.findByText(/Couldn't save that/)).toBeInTheDocument();
  });
});
