import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BillList, type BillRow } from "@/components/bills/BillList";
import { BillsHeader } from "@/components/bills/BillsHeader";
import { periodWords, plusDays } from "@/components/bills/billWords";
import { CalendarList } from "@/components/bills/CalendarList";
import { CardDuesList } from "@/components/bills/CardDuesList";
import { ReminderSettings, SentTable } from "@/components/bills/RemindersScreen";
import { RepeatingList, type RepeatingRow } from "@/components/bills/RepeatingList";
import { SubscriptionsList } from "@/components/bills/SubscriptionsList";
import { FilteredDues } from "@/components/cards/FilteredDues";
import { HorizonLinks } from "@/components/obligations/HorizonLinks";
import { ObligationForm } from "@/components/obligations/ObligationForm";
import { OccurrenceDetail } from "@/components/obligations/OccurrenceDetail";
import { RemoveBill } from "@/components/obligations/RemoveBill";
import { NewPaymentForm } from "@/components/payments/NewPaymentForm";
import { PaymentsList } from "@/components/payments/PaymentsList";
import { PaymentView } from "@/components/payments/PaymentView";
import type { CardBill } from "@/lib/cards";
import { type BillPayment, type OccurrenceDetailView, scheduleWords, type UpcomingItem } from "@/lib/obligations";

const refresh = vi.fn();
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push }) }));

const inr = (amount: string) => ({ amount, currency: "INR" });
const respond = (...oks: boolean[]) => {
  let i = 0;
  const fetchMock = vi.fn(async () => {
    const good = oks[Math.min(i++, oks.length - 1)] ?? true;
    return { ok: good, json: async () => (good ? {} : { detail: "Not allowed." }) };
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
};
const call = (m: ReturnType<typeof respond>, n = 0) => {
  const [url, init] = m.mock.calls[n] as unknown as [string, RequestInit];
  return { url, method: init.method, body: init.body ? JSON.parse(init.body as string) : undefined };
};

afterEach(() => {
  vi.unstubAllGlobals();
  refresh.mockClear();
  push.mockClear();
});

const item = (over: Partial<UpcomingItem> = {}): UpcomingItem => ({
  id: "o1",
  obligation_id: "b1",
  payee_label: "City Power",
  kind: "bill",
  due_date: "2026-12-10",
  amount: inr("1200.00"),
  recent_range: null,
  status: "overdue",
  days_overdue: 6,
  remainder: inr("1000.00"),
  paying_account_label: null,
  above_mandate_limit: false,
  ...over,
});
const row = (over: Partial<BillRow> = {}): BillRow => ({ ...item(), property: null, payable: true, ...over });

describe("small helpers", () => {
  it("words periods, days and schedules", () => {
    expect(periodWords("2026-11-01", "2026-11-30")).toBe("1 Nov 2026 to 30 Nov 2026");
    expect(periodWords(null, undefined)).toBe("Not known");
    expect(plusDays("2026-12-28", 7)).toBe("2027-01-04");
    expect(scheduleWords("yearly")).toBe("Every year");
    expect(scheduleWords("every_n_months", 5)).toBe("Every 5 months");
    expect(scheduleWords("odd")).toBe("Unknown");
  });
});

const bills = [
  row(),
  row({ id: "o2", payee_label: "Water Board", due_date: "2026-12-18", status: "due_soon", remainder: null, property: "Lake View" }),
  row({ id: "o3", payee_label: "Gas", due_date: "2027-02-01", status: "expected", amount: null, remainder: null }),
  row({ id: "o4", payee_label: "Card EMI", due_date: "2027-01-05", payable: false }),
];

describe("BillList", () => {
  it("shows figures, picks bills and offers one payment for them", async () => {
    const user = userEvent.setup();
    render(<BillList bills={bills} tab="due" today="2026-12-16" />);
    expect(screen.getByRole("region", { name: "Overdue" })).toHaveTextContent("1,000.00");
    expect(screen.getByRole("region", { name: "Due in 7 days" })).toHaveTextContent("1,200.00");
    expect(screen.getByRole("status")).toHaveTextContent("Tick the bills you paid together");
    expect(screen.queryByLabelText(/Select Gas/)).toBeNull();
    expect(screen.queryByLabelText(/Select Card EMI/)).toBeNull();
    await user.click(screen.getByLabelText(/Select City Power/));
    expect(screen.getByRole("status")).toHaveTextContent("1 selected · ₹1,000.00");
    await user.click(screen.getByLabelText(/Select City Power/));
    await user.click(screen.getByRole("button", { name: "Select all shown" }));
    expect(screen.getByRole("link", { name: "Pay 2 in one payment" })).toHaveAttribute("href", "/payments/new?bill=o1,o2");
    await user.click(screen.getByRole("button", { name: "Clear" }));
    expect(screen.queryByRole("link", { name: /Pay 2/ })).toBeNull();
  }, 20000);

  it("filters by search, dates and property", async () => {
    const user = userEvent.setup();
    render(<BillList bills={bills} tab="due" today="2026-12-16" />);
    await user.selectOptions(screen.getByLabelText("Show bills for"), "Lake View");
    expect(screen.queryByRole("link", { name: "City Power" })).toBeNull();
    await user.selectOptions(screen.getByLabelText("Show bills for"), "none");
    expect(screen.queryByRole("link", { name: "Water Board" })).toBeNull();
    await user.selectOptions(screen.getByLabelText("Show bills for"), "");
    await user.selectOptions(screen.getByLabelText("Dates"), "this-month");
    expect(screen.queryByRole("link", { name: "Gas" })).toBeNull();
    await user.type(screen.getByLabelText("Search"), "zzz");
    expect(screen.getByText("No bills here.")).toBeInTheDocument();
  }, 20000);

  it("has no selection or figures on the paid tab, newest first", () => {
    render(
      <BillList
        tab="paid"
        today="2026-12-16"
        bills={[row({ status: "paid" }), row({ id: "o9", payee_label: "Rent", status: "paid", due_date: "2026-12-12" })]}
      />,
    );
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(screen.queryByRole("region", { name: "Overdue" })).toBeNull();
    const links = screen.getAllByRole("link", { name: /^(Rent|City Power)$/ }).map((l) => l.textContent);
    expect(links).toEqual(["Rent", "City Power"]);
  });
});

describe("BillsHeader and the add form", () => {
  it("adds a bill in a dialog and closes it", async () => {
    const user = userEvent.setup();
    const fetchMock = respond(true);
    render(<BillsHeader title="Bills to pay" people={[{ id: "p1", name: "Asha" }]} />);
    expect(screen.getByRole("link", { name: "New payment" })).toHaveAttribute("href", "/payments/new");
    await user.click(screen.getByRole("button", { name: "Add a bill" }));
    await user.type(screen.getByLabelText("Who is it paid to"), "Plumber");
    await user.type(screen.getByLabelText("Amount (₹, blank if it changes)"), "500");
    await user.type(screen.getByLabelText("Next due"), "2026-12-31");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(call(fetchMock).body.terms.schedule_kind).toBe("one_off");
  }, 20000);

  it("keeps the form open when saving fails and names the new-design heading", async () => {
    const user = userEvent.setup();
    respond(false);
    const saved = vi.fn();
    render(<ObligationForm people={[]} newDesign onSaved={saved} />);
    expect(screen.getByRole("heading", { name: "Add a repeating bill" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Who is it paid to"), "X");
    await user.type(screen.getByLabelText("Next due"), "2026-12-31");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Not allowed.")).toBeInTheDocument();
    expect(saved).not.toHaveBeenCalled();
  }, 20000);
});

describe("RepeatingList", () => {
  const terms = (over = {}) => ({
    amount: inr("3500.00"),
    amount_is_fixed: true,
    schedule_kind: "monthly",
    interval_n: null,
    payment_method: "manual",
    responsible_person_id: "p1",
    ...over,
  });
  const base: RepeatingRow = {
    id: "b1",
    kind: "maintenance",
    payee_label: "Society",
    state: "active",
    owned_by_other_feature: false,
    property_label: null,
    terms: [terms()],
    nextDue: "2027-01-20",
    who: "Asha",
  };

  it("lists each bill and ends one", async () => {
    const fetchMock = respond(true);
    render(
      <RepeatingList
        today="2026-12-16"
        rows={[
          base,
          { ...base, id: "b2", kind: "odd", payee_label: "Board", terms: [terms({ amount: null })], nextDue: null },
          { ...base, id: "b3", payee_label: "Loan", owned_by_other_feature: true, terms: undefined },
          { ...base, id: "b4", payee_label: "Old", state: "ended" },
        ]}
      />,
    );
    expect(screen.getAllByText("Changes each time")).toHaveLength(2);
    expect(screen.getByText("Managed in its own section")).toBeInTheDocument();
    expect(screen.getByText("Ended")).toBeInTheDocument();
    expect(screen.getByText("None planned")).toBeInTheDocument();
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^End ?Society$/ }));
    expect(call(fetchMock)).toMatchObject({ url: "/api/v1/obligations/b1/end", body: { ended_on: "2026-12-16" } });
  });

  it("says so when there are none", () => {
    render(<RepeatingList rows={[]} today="2026-12-16" />);
    expect(screen.getByText("No repeating bills")).toBeInTheDocument();
  });
});

describe("SubscriptionsList", () => {
  const sub = {
    id: "s1",
    obligation_id: "b1",
    provider: "Stream plus",
    plan: "Family",
    status: "active",
    price: inr("499.00"),
    frequency: "monthly",
    next_renewal: "2027-01-03",
    trial_ends_on: null,
    annualised_cost: inr("5988.00"),
    open_alerts: [],
  };
  const people = [{ id: "p1", name: "Asha" }, { id: "p2", name: "Ravi" }];
  const list = (items: (typeof sub)[]) => ({ items, yearly_total: inr("5988.00"), next_cursor: null });

  it("cancels one and adds another", async () => {
    const user = userEvent.setup();
    const fetchMock = respond(true);
    render(
      <SubscriptionsList
        today="2026-12-16"
        people={people}
        data={list([sub, { ...sub, id: "s2", provider: "News", plan: "", status: "cancelled", next_renewal: null as never }, { ...sub, id: "s3", provider: "Odd", status: "weird" }])}
      />,
    );
    expect(screen.getByRole("region", { name: "Per year" })).toHaveTextContent("5,988.00");
    await user.click(screen.getByRole("button", { name: "Cancelled it: Stream plus" }));
    expect(call(fetchMock)).toMatchObject({ method: "PATCH", body: { status: "cancelled", cancelled_on: "2026-12-16" } });
    await user.type(screen.getByLabelText("Service"), "Music");
    await user.type(screen.getByLabelText("Price (₹)"), "1,199");
    await user.type(screen.getByLabelText("Renews"), "2027-01-01");
    await user.selectOptions(screen.getByLabelText("How often"), "yearly");
    await user.selectOptions(screen.getByLabelText("Who pays it"), "p2");
    await user.click(screen.getByRole("button", { name: "Add a subscription" }));
    await waitFor(() => expect(screen.getByLabelText("Service")).toHaveValue(""));
    expect(call(fetchMock, 1).body).toMatchObject({
      provider: "Music",
      price: { amount: "1199" },
      terms: { schedule_kind: "yearly", responsible_person_id: "p2" },
    });
  }, 20000);

  it("keeps the typed values when saving fails, and says when there are none", async () => {
    const user = userEvent.setup();
    respond(false);
    render(<SubscriptionsList today="2026-12-16" people={[]} data={list([])} />);
    expect(screen.getByText("No subscriptions yet")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Service"), "Music");
    await user.type(screen.getByLabelText("Price (₹)"), "10");
    await user.type(screen.getByLabelText("Renews"), "2027-01-01");
    await user.click(screen.getByRole("button", { name: "Add a subscription" }));
    expect(await screen.findByText("Not allowed.")).toBeInTheDocument();
    expect(screen.getByLabelText("Service")).toHaveValue("Music");
  }, 20000);
});

describe("CalendarList and card dues", () => {
  it("lists what is coming, soonest first", () => {
    render(<CalendarList items={[item({ id: "b", payee_label: "Later", due_date: "2027-01-01" }), item()]} />);
    expect(screen.getAllByRole("link").map((l) => l.textContent)).toEqual(["City Power", "Later"]);
  });
  it("says when nothing is coming", () => {
    render(<CalendarList items={[]} />);
    expect(screen.getByText("Nothing coming up")).toBeInTheDocument();
  });
  it("shows card bills with amount and left", () => {
    const bill = (id: string, last4: string | null, due: string | null) =>
      ({ statement_id: id, account_id: id, card: { nickname: `Card ${id}`, last4 }, due_date: due, total_due: inr("10.00"), remaining: null, status: "due", on_time: null }) as unknown as CardBill;
    render(<CardDuesList bills={[bill("1", "4004", "2026-12-18"), bill("2", null, null)]} />);
    expect(screen.getByRole("link", { name: "Card 1 ending 4004" })).toHaveAttribute("href", "/cards/1/bills/1");
    expect(screen.getByRole("link", { name: /^Details ?of Card 2$/ })).toBeInTheDocument();
    expect(screen.getAllByText("Unknown").length).toBeGreaterThan(0);
  });
});

describe("reminders", () => {
  it("lists what was sent", () => {
    const sent = (over = {}) => ({ alert_id: "a", alert_type: "bill_reminder", channel: "email", status: "sent", attempts: 1, at: "2026-12-13T09:00:00+05:30", preview: "Electricity due", ...over });
    render(<SentTable rows={[sent(), sent({ preview: null, channel: "pigeon", status: "odd" }), sent({ preview: null, alert_type: "new" })]} />);
    expect(screen.getByText("Electricity due")).toBeInTheDocument();
    expect(screen.getAllByText("13 Dec 2026 09:00")).toHaveLength(3);
    expect(screen.getByText("Bill reminders")).toBeInTheDocument();
    expect(screen.getByText("Alert")).toBeInTheDocument();
    expect(screen.getByText("pigeon")).toBeInTheDocument();
    expect(screen.getByText("Unknown")).toBeInTheDocument();
  });
  it("says when nothing was sent", () => {
    render(<SentTable rows={[]} />);
    expect(screen.getByText("Nothing sent yet")).toBeInTheDocument();
  });

  const budgets = [{ id: "g1", warn_percent: 80 }, { id: "g2", warn_percent: 90 }];
  it("saves days, budget level and email", async () => {
    const user = userEvent.setup();
    const fetchMock = respond(true);
    render(<ReminderSettings before={[3]} after={[1]} budgets={budgets} email={false} />);
    await user.type(screen.getByLabelText("Budget alert at (%)"), "90");
    await user.clear(screen.getByLabelText("Days before it is due"));
    await user.type(screen.getByLabelText("Days before it is due"), "5");
    await user.type(screen.getByLabelText("Days after, if it is missed"), ", 0");
    await user.click(screen.getByLabelText("Email me"));
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(call(fetchMock).body).toMatchObject({ offsets_before: [5], overdue_offsets_after: [1] });
    expect(call(fetchMock, 1)).toMatchObject({ url: "/api/v1/budgets/g1", body: { warn_percent: 90 } });
    expect(call(fetchMock, 2)).toMatchObject({ url: "/api/v1/me/channels/email", body: { enabled: true } });
  }, 20000);

  it("refuses a wrong level and stops at the first failed save", async () => {
    const user = userEvent.setup();
    const fetchMock = respond(false, true, false, true, false);
    render(<ReminderSettings before={[3]} after={[1]} budgets={budgets} email />);
    const level = screen.getByLabelText("Budget alert at (%)");
    const save = screen.getByRole("button", { name: "Save" });
    await user.type(level, "101");
    await user.click(save);
    expect(screen.getByText(/whole number from 1 to 100/)).toBeInTheDocument();
    await user.clear(level);
    await user.click(save); // the reminder days are refused
    expect(await screen.findByText("Not allowed.")).toBeInTheDocument();
    await user.type(level, "70");
    await user.click(save); // the first budget is refused
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
    await user.clear(level);
    await user.click(screen.getByLabelText("Email me"));
    await user.click(save); // the email channel is refused
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(5));
    expect(screen.queryByText("Saved.")).toBeNull();
  }, 20000);

  it("has no budget level without budgets and shows a shared one", () => {
    const { unmount } = render(<ReminderSettings before={[]} after={[]} budgets={[]} email={false} />);
    expect(screen.getByLabelText("Budget alert at (%)")).toBeDisabled();
    unmount();
    render(<ReminderSettings before={[]} after={[]} budgets={[budgets[0]]} email={false} />);
    expect(screen.getByLabelText("Budget alert at (%)")).toHaveValue("80");
  });
});

const payment = (over: Partial<BillPayment> = {}): BillPayment => ({
  id: "l1",
  entry_id: "e1",
  date: "2026-11-30",
  account_label: "Everyday Savings",
  method: "UPI",
  reference: "UTR1",
  description: "Payment for 2 bills",
  total: inr("1500.00"),
  applied: inr("1300.00"),
  not_applied: inr("200.00"),
  state: "active",
  recorded_here: true,
  bills: [
    { match_id: "m1", occurrence_id: "o1", payee_label: "City Power", due_date: "2026-12-05", period_start: null, period_end: null, bill_amount: inr("1200.00"), applied: inr("1200.00"), status: "paid" },
    { match_id: "m2", occurrence_id: "o2", payee_label: "Water Board", due_date: "2026-12-05", period_start: null, period_end: null, bill_amount: inr("300.00"), applied: inr("100.00"), status: "partly_paid" },
  ],
  ...over,
});

describe("PaymentsList", () => {
  it("lists payments and filters to money left over", () => {
    const spent = payment({ id: "l2", method: "Cash", reference: "", not_applied: inr("0.00"), account_label: "Cash in hand" });
    const bank = payment({ id: "l3", method: null, description: "", state: "reversed", account_label: "Old" });
    const { rerender } = render(<PaymentsList payments={[payment(), spent, bank]} show="all" />);
    expect(screen.getByText("UPI UTR1")).toBeInTheDocument();
    expect(screen.getByText("Cash")).toBeInTheDocument();
    expect(screen.getByText("Bank line")).toBeInTheDocument();
    expect(screen.getByText("Reversed")).toBeInTheDocument();
    rerender(<PaymentsList payments={[payment(), spent, bank]} show="unapplied" />);
    expect(screen.queryByText("Cash in hand")).toBeNull();
    expect(screen.getByRole("link", { name: "30 Nov 2026" })).toHaveAttribute("href", "/payments/l1");
  });
  it("says when there are none", () => {
    render(<PaymentsList payments={[]} show="all" />);
    expect(screen.getByText("No payments here.")).toBeInTheDocument();
  });
});

describe("PaymentView", () => {
  const open = [item({ id: "o1" }), item({ id: "o3", payee_label: "Gas", remainder: inr("150.00") }), item({ id: "o4", payee_label: "Phone", remainder: null, amount: inr("500.00") })];

  it("shows the bills, applies the rest and reverses", async () => {
    const user = userEvent.setup();
    const fetchMock = respond(true);
    render(<PaymentView payment={payment()} open={open} />);
    expect(screen.getByRole("heading", { name: "Payment of ₹1,500.00" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See the bank line" })).toHaveAttribute("href", "/entries/e1");
    await user.click(screen.getByRole("button", { name: "Apply the rest to a bill" }));
    await user.click(screen.getByRole("button", { name: "Apply ₹150.00" }));
    expect(call(fetchMock)).toMatchObject({ url: "/api/v1/occurrences/o3/matches", body: { line_id: "l1", amount: { amount: "150.00" } } });
    await user.selectOptions(screen.getByLabelText("Which bill"), "o4");
    expect(screen.getByRole("button", { name: "Apply ₹200.00" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reverse this payment" }));
    expect(call(fetchMock, 1).url).toBe("/api/v1/bill-payments/l1/reverse");
  }, 20000);

  it("says when no other bill waits", async () => {
    render(<PaymentView payment={payment({ bills: [payment().bills[0]] })} open={[]} />);
    expect(screen.getByText("1 bill")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Apply the rest to a bill" }));
    expect(screen.getByText("No other bill is waiting.")).toBeInTheDocument();
  });

  it("offers nothing more on a reversed payment", () => {
    render(<PaymentView payment={payment({ state: "reversed" })} open={open} />);
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("NewPaymentForm saving", () => {
  const open = [{ id: "o1", name: "Water", period: "", due: "10 Dec 2026", left: "400.00" }];
  const accounts = [{ id: "a", name: "Everyday Savings" }];

  it("records the ticked bills and goes to the list", async () => {
    const user = userEvent.setup();
    const fetchMock = respond(true);
    render(<NewPaymentForm accounts={accounts} bills={open} today="2026-12-16" initial={["o1"]} />);
    await user.type(screen.getByLabelText("Reference (optional)"), "R1");
    await user.type(screen.getByPlaceholderText("Same as the bills"), "450");
    await user.click(screen.getByRole("button", { name: "Record payment" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/payments"));
    expect(call(fetchMock).body).toEqual({
      from_account_id: "a",
      date: "2026-12-16",
      method: "UPI",
      reference: "R1",
      total: { amount: "450.00", currency: "INR" },
      bills: [{ occurrence_id: "o1", amount: { amount: "400.00", currency: "INR" } }],
    });
  }, 20000);

  it("refuses nothing ticked or too small a total, and shows a server refusal", async () => {
    const user = userEvent.setup();
    const fetchMock = respond(false);
    render(<NewPaymentForm accounts={accounts} bills={open} today="2026-12-16" />);
    const record = screen.getByRole("button", { name: "Record payment" });
    await user.click(record);
    expect(screen.getByRole("alert")).toHaveTextContent("Tick at least one bill");
    await user.click(screen.getByLabelText("Include Water"));
    await user.type(screen.getByPlaceholderText("Same as the bills"), "10");
    await user.click(record);
    expect(screen.getByRole("alert")).toHaveTextContent("more than");
    expect(fetchMock).not.toHaveBeenCalled();
    await user.clear(screen.getByPlaceholderText("Same as the bills"));
    await user.click(record);
    expect(await screen.findByText("Not allowed.")).toBeInTheDocument();
    expect(call(fetchMock).body.total).toBeUndefined();
    expect(push).not.toHaveBeenCalled();
  }, 20000);
});

describe("RemoveBill and the bill page", () => {
  it("removes an unpaid bill as cancelled", async () => {
    const fetchMock = respond(true);
    render(<RemoveBill occurrenceId="o1" closed={false} paid={false} />);
    await userEvent.click(screen.getByRole("button", { name: "Remove bill" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/upcoming"));
    expect(call(fetchMock).body).toEqual({ outcome: "cancelled", reason: "Removed" });
  });
  it("stays when refused", async () => {
    respond(false);
    render(<RemoveBill occurrenceId="o1" closed={false} paid={false} />);
    await userEvent.click(screen.getByRole("button", { name: "Remove bill" }));
    expect(await screen.findByText("Not allowed.")).toBeInTheDocument();
    expect(push).not.toHaveBeenCalled();
  });
  it("asks to reverse the payment first, and is absent when closed", async () => {
    const fetchMock = respond(true);
    const { rerender } = render(<RemoveBill occurrenceId="o1" closed={false} paid />);
    await userEvent.click(screen.getByRole("button", { name: "Remove bill" }));
    expect(screen.getByText("Reverse its payment first.")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
    rerender(<RemoveBill occurrenceId="o1" closed paid={false} />);
    expect(screen.queryByRole("button")).toBeNull();
  });

  const detail = (over: Partial<OccurrenceDetailView> = {}): OccurrenceDetailView => ({
    ...item(),
    matches: [{ id: "m1", line_id: "l1", amount: inr("200.00"), how: "manual", state: "active" }],
    proposals: [],
    coverage: null,
    reminders: [],
    bill: null,
    ...over,
  });
  it("links to the payment and offers to record one", () => {
    render(<OccurrenceDetail occurrence={detail()} newDesign />);
    expect(screen.getByRole("link", { name: "Record a payment" })).toHaveAttribute("href", "/payments/new?bill=o1");
    expect(screen.getByRole("link", { name: "Matched by you" })).toHaveAttribute("href", "/payments/l1");
  });
  it("offers no payment on a closed bill and no link without a line", () => {
    render(<OccurrenceDetail occurrence={detail({ status: "waived", matches: [{ id: "m", amount: inr("1.00"), how: "odd", state: "voided" }] })} newDesign />);
    expect(screen.queryByRole("link", { name: "Record a payment" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Matched" })).toBeNull();
  });
});

describe("HorizonLinks", () => {
  it("can point at the calendar with its own choices", () => {
    render(<HorizonLinks current={90} base="/upcoming/calendar" options={[30, 90]} />);
    const nav = screen.getByRole("navigation", { name: "How far ahead" });
    expect(within(nav).getByRole("link", { name: "Next 30 days" })).toHaveAttribute("href", "/upcoming/calendar?horizon_days=30");
    expect(within(nav).queryByRole("link", { name: "Calendar" })).toBeNull();
  });
});

describe("remaining branches", () => {
  const open = [{ id: "o1", name: "Water", period: "", due: "10 Dec 2026", left: "400.00" }];

  it("unticks a bill and reads typed amounts, ignoring junk", async () => {
    const user = userEvent.setup();
    render(<NewPaymentForm accounts={[]} bills={open} today="2026-12-16" />);
    await user.click(screen.getByLabelText("Include Water"));
    await user.click(screen.getByLabelText("Include Water"));
    expect(screen.getByRole("status")).toHaveTextContent("0 bills");
    const amount = screen.getByLabelText(/Amount for Water/);
    await user.type(amount, "25");
    expect(screen.getByRole("status")).toHaveTextContent("1 bill · ₹25.00");
    await user.clear(amount);
    expect(screen.getByLabelText("Include Water")).not.toBeChecked();
    await user.type(amount, "abc");
    expect(screen.getByRole("status")).toHaveTextContent("0 bills · ₹0.00");
    await user.clear(amount);
    await user.type(amount, "Infinity");
    expect(screen.getByRole("status")).toHaveTextContent("0 bills · ₹0.00");
  }, 20000);

  it("lists reminder dates on the bill page", () => {
    render(
      <OccurrenceDetail
        newDesign
        occurrence={{ ...item(), matches: [], proposals: [], coverage: null, bill: null, reminders: [{ id: "r", due_at: "2026-12-07T09:00:00+05:30", state: "planned" }] as never }}
      />,
    );
    expect(screen.getByText("7 Dec 2026")).toBeInTheDocument();
  });

  it("filters card dues until none are left", async () => {
    const bill = { statement_id: "s", account_id: "a", card: { nickname: "Blue", last4: null }, due_date: "2026-12-18", total_due: inr("10.00"), remaining: null, status: "due", on_time: null } as unknown as CardBill;
    render(<FilteredDues bills={[bill]} today="2026-12-16" />);
    expect(screen.getByRole("link", { name: "Blue" })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Search"), "zzz");
    expect(screen.getByText("No bills match these filters.")).toBeInTheDocument();
  }, 20000);

  it("falls back to the first bill when the chosen one stops waiting", async () => {
    const first = item({ id: "o3", payee_label: "Gas" });
    const second = item({ id: "o4", payee_label: "Phone", remainder: inr("50.00") });
    const { rerender } = render(<PaymentView payment={payment()} open={[first, second]} />);
    await userEvent.click(screen.getByRole("button", { name: "Apply the rest to a bill" }));
    rerender(<PaymentView payment={payment()} open={[second]} />);
    expect(screen.getByRole("button", { name: "Apply ₹50.00" })).toBeInTheDocument();
  });
});

describe("last branches", () => {
  const occurrence = (over: Partial<OccurrenceDetailView>): OccurrenceDetailView => ({
    ...item(),
    matches: [],
    proposals: [],
    coverage: null,
    reminders: [],
    bill: null,
    ...over,
  });

  it("words a bill with no amount, paid automatically, read from a bill", () => {
    render(
      <OccurrenceDetail
        newDesign
        accounts={[{ id: "a", name: "Everyday Savings" }]}
        occurrence={occurrence({
          amount: null,
          paying_account_label: "Everyday Savings",
          bill: { id: "x" } as never,
          coverage: { periods_covered: 3, effective_per_period: inr("100.00") } as never,
          matches: [{ id: "m", amount: inr("10.00"), how: "something_else", state: "active" }],
        })}
      />,
    );
    expect(screen.getByText("Autopay from Everyday Savings")).toBeInTheDocument();
    expect(screen.getByText("On, from Everyday Savings")).toBeInTheDocument();
    expect(screen.getByText("Read from a bill you added")).toBeInTheDocument();
    expect(screen.getByText(/Paid in advance for 3 periods/)).toBeInTheDocument();
    expect(screen.getByText("Matched")).toBeInTheDocument();
  });

  it("sends an empty reference when the field is missing and stops spreading once spent", async () => {
    const user = userEvent.setup();
    const fetchMock = respond(true);
    const two = [
      { id: "o1", name: "Water", period: "", due: "10 Dec 2026", left: "400.00" },
      { id: "o2", name: "Power", period: "", due: "12 Dec 2026", left: "900.00" },
    ];
    const { container } = render(<NewPaymentForm accounts={[]} bills={two} today="2026-12-16" />);
    await user.click(screen.getByRole("button", { name: /Spread the total/ }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter the total you paid first.");
    await user.type(screen.getByPlaceholderText("Same as the bills"), "400");
    await user.click(screen.getByRole("button", { name: /Spread the total/ }));
    expect(screen.getByLabelText("Include Power")).not.toBeChecked();
    container.querySelector('input[name="ref"]')!.remove();
    await user.click(screen.getByRole("button", { name: "Record payment" }));
    await waitFor(() => expect(push).toHaveBeenCalled());
    expect(call(fetchMock).body.reference).toBe("");
  }, 20000);
});

describe("bill page with nothing known", () => {
  it("asks for the amount and words an unknown kind of match", () => {
    render(
      <OccurrenceDetail
        newDesign
        occurrence={{
          ...item({ amount: null, remainder: null }),
          matches: [{ id: "m", line_id: "l9", amount: inr("1.00"), how: "odd", state: "active" }],
          proposals: [],
          coverage: null,
          reminders: [],
          bill: null,
        }}
      />,
    );
    expect(screen.getByRole("link", { name: "Matched" })).toHaveAttribute("href", "/payments/l9");
    expect(screen.getByRole("button", { name: /amount/i })).toBeInTheDocument();
  });
});
