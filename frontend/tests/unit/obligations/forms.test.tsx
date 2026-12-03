import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AdvanceDialog, eachBill } from "@/components/obligations/AdvanceDialog";
import { DuplicateList, PendingChanges } from "@/components/obligations/DuplicateList";
import { AutopayWarnings, MandateForm } from "@/components/obligations/MandateForm";
import { CreditAssign, ProposalInbox } from "@/components/obligations/MatchPanel";
import { ObligationForm } from "@/components/obligations/ObligationForm";
import { RecordAmountForm } from "@/components/obligations/RecordAmountForm";
import { ReminderRuleForm } from "@/components/obligations/ReminderRuleForm";
import { SubscriptionAnswers } from "@/components/obligations/SubscriptionAnswers";
import { OccurrenceDetail } from "@/components/obligations/OccurrenceDetail";
import type { SubscriptionItem } from "@/lib/obligations";
import { parseDays } from "@/lib/useSend";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

const inr = (amount: string) => ({ amount, currency: "INR" });
const ok = () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
};
const refuse = () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: false, json: async () => ({ detail: "Not allowed." }) });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
};
const bodyOf = (fetchMock: ReturnType<typeof vi.fn>) => JSON.parse(fetchMock.mock.calls[0][1].body as string);

afterEach(() => {
  vi.restoreAllMocks();
  refresh.mockClear();
});

describe("parseDays", () => {
  it("keeps whole numbers only", () => {
    expect(parseDays("7, 2, x, 0,,")).toEqual([7, 2, 0]);
  });
});

describe("ObligationForm", () => {
  const people = [{ id: "p1", name: "Asha" }];

  it("adds a bill with a fixed amount and reminder days", async () => {
    const fetchMock = ok();
    render(<ObligationForm people={people} />);
    await userEvent.type(screen.getByLabelText("Who is it paid to"), "City Power");
    await userEvent.type(screen.getByLabelText("Amount"), "1200.00");
    await userEvent.selectOptions(screen.getByLabelText("What kind"), "tax");
    await userEvent.selectOptions(screen.getByLabelText("How often"), "weekly");
    await userEvent.type(screen.getByLabelText("Next due date"), "2026-12-05");
    await userEvent.selectOptions(screen.getByLabelText("Who pays it"), "p1");
    await userEvent.type(screen.getByLabelText("Remind me this many days before"), "7, 0");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const body = bodyOf(fetchMock);
    expect(body.kind).toBe("tax");
    expect(body.terms.amount).toEqual(inr("1200.00"));
    expect(body.terms.reminder_offsets).toEqual([7, 0]);
  });

  it("sends no amount and no offsets when they are left empty", async () => {
    const fetchMock = ok();
    render(<ObligationForm people={[]} />);
    await userEvent.type(screen.getByLabelText("Who is it paid to"), "Gym");
    await userEvent.type(screen.getByLabelText("Next due date"), "2026-12-05");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    const body = bodyOf(fetchMock);
    expect(body.terms.amount).toBeNull();
    expect(body.terms.amount_is_fixed).toBe(false);
    expect(body.terms.reminder_offsets).toBeNull();
  });

  it("renames an existing one", async () => {
    const fetchMock = ok();
    render(<ObligationForm people={people} editing={{ id: "b1", payee_label: "City Power" }} />);
    await userEvent.clear(screen.getByLabelText("Who is it paid to"));
    await userEvent.type(screen.getByLabelText("Who is it paid to"), "City Power Ltd");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/obligations/b1");
    expect(fetchMock.mock.calls[0][1].method).toBe("PATCH");
  });

  it("shows a refusal", async () => {
    refuse();
    render(<ObligationForm people={people} />);
    await userEvent.type(screen.getByLabelText("Who is it paid to"), "X");
    await userEvent.type(screen.getByLabelText("Next due date"), "2026-12-05");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Not allowed.")).toBeInTheDocument();
  });
});

describe("a refusal with no readable body", () => {
  it("falls back to a general message", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, json: async () => Promise.reject(new Error("no body")) }),
    );
    render(<RecordAmountForm occurrenceId="o1" />);
    await userEvent.type(screen.getByLabelText("Amount due"), "1");
    await userEvent.click(screen.getByRole("button", { name: "Save the amount" }));
    expect(await screen.findByText(/Couldn't save that/)).toBeInTheDocument();
  });
});

describe("RecordAmountForm", () => {
  it("records the amount with optional extras", async () => {
    const fetchMock = ok();
    render(<RecordAmountForm occurrenceId="o1" />);
    await userEvent.type(screen.getByLabelText("Amount due"), "1840.00");
    await userEvent.type(screen.getByLabelText("Due date"), "2026-12-09");
    await userEvent.type(screen.getByLabelText("Bill number"), "B-9");
    await userEvent.click(screen.getByRole("button", { name: "Save the amount" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(bodyOf(fetchMock)).toEqual({
      amount_due: inr("1840.00"),
      due_date: "2026-12-09",
      bill_number: "B-9",
    });
  });

  it("sends just the amount when that is all there is", async () => {
    const fetchMock = ok();
    render(<RecordAmountForm occurrenceId="o1" />);
    await userEvent.type(screen.getByLabelText("Amount due"), "10");
    await userEvent.click(screen.getByRole("button", { name: "Save the amount" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(bodyOf(fetchMock)).toEqual({ amount_due: inr("10") });
  });
});

describe("eachBill", () => {
  it("divides in paise and rounds half up", () => {
    expect(eachBill("12000.00", 12)).toBe("1000.00");
    expect(eachBill("100.00", 3)).toBe("33.33");
    expect(eachBill("100.01", 2)).toBe("50.01");
    expect(eachBill("100", 4)).toBe("25.00");
    expect(eachBill("5.5", 2)).toBe("2.75");
  });
});

describe("AdvanceDialog", () => {
  const props = { obligationId: "b1", matchId: "m1", firstOccurrenceId: "o1", paidAmount: "12000.00" };

  it("previews the cost for each bill and sends the offer", async () => {
    const fetchMock = ok();
    render(<AdvanceDialog {...props} />);
    expect(screen.getByText(/About/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("The offer, in words"), "Pay 10 get 2");
    await userEvent.type(screen.getByLabelText("Months you pay for"), "10");
    await userEvent.type(screen.getByLabelText("Months free"), "2");
    await userEvent.click(screen.getByRole("button", { name: "Cover these bills" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(bodyOf(fetchMock)).toMatchObject({
      periods_covered: 12,
      offer_text: "Pay 10 get 2",
      offer_paid_periods: 10,
      offer_free_periods: 2,
    });
  });

  it("will not send fewer than two bills", async () => {
    const fetchMock = ok();
    render(<AdvanceDialog {...props} />);
    await userEvent.clear(screen.getByLabelText("How many bills (2 to 60)"));
    await userEvent.type(screen.getByLabelText("How many bills (2 to 60)"), "1");
    expect(screen.getByRole("button", { name: "Cover these bills" })).toBeDisabled();
    expect(screen.queryByText(/About/)).not.toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("sends only the periods when there is no offer", async () => {
    const fetchMock = ok();
    render(<AdvanceDialog {...props} />);
    await userEvent.click(screen.getByRole("button", { name: "Cover these bills" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(Object.keys(bodyOf(fetchMock)).sort()).toEqual([
      "first_occurrence_id",
      "match_id",
      "periods_covered",
    ]);
  });
});

describe("DuplicateList and PendingChanges", () => {
  it("merges or keeps both", async () => {
    const fetchMock = ok();
    render(
      <DuplicateList
        candidates={[{ id: "c1", obligation_a: "a", obligation_b: "b", reasons: ["same payee"] }]}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Merge them" }));
    await userEvent.click(screen.getByRole("button", { name: "Keep both" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/duplicate-candidates/c1/merge");
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/duplicate-candidates/c1/dismiss");
  });

  it("says when there are none, and falls back when no reason is given", () => {
    const { unmount } = render(<DuplicateList candidates={[]} />);
    expect(screen.getByText("No duplicates found.")).toBeInTheDocument();
    unmount();
    render(<DuplicateList candidates={[{ id: "c1", obligation_a: "a", obligation_b: "b", reasons: [] }]} />);
    expect(screen.getByText("These look alike.")).toBeInTheDocument();
  });

  it("confirms or rejects what is waiting, and ignores the rest", async () => {
    const fetchMock = ok();
    render(
      <PendingChanges
        changes={[
          { id: "p1", kind: "create_obligation", state: "pending" },
          { id: "p2", kind: "mystery", state: "pending" },
          { id: "p3", kind: "update_obligation", state: "confirmed" },
        ]}
      />,
    );
    expect(screen.getByText("Add a bill")).toBeInTheDocument();
    expect(screen.getByText("A change")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Confirm" })[0]);
    await userEvent.click(screen.getAllByRole("button", { name: "Reject" })[0]);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
  });

  it("says when nothing waits", () => {
    render(<PendingChanges changes={[]} />);
    expect(screen.getByText("Nothing is waiting for you.")).toBeInTheDocument();
  });
});

describe("ProposalInbox and CreditAssign", () => {
  it("accepts or rejects a proposal", async () => {
    const fetchMock = ok();
    render(
      <ProposalInbox proposals={[{ id: "x1", proposed_amount: inr("1200.00"), reasons: ["same amount"] }]} />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Yes, it is" }));
    await userEvent.click(screen.getByRole("button", { name: "No" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/match-proposals/x1/accept");
  });

  it("shows nothing without proposals", () => {
    const { container } = render(<ProposalInbox proposals={[]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("puts a credit towards a bill or lets it go", async () => {
    const fetchMock = ok();
    render(
      <CreditAssign
        credits={[
          { id: "k1", payee_label: "City Power", amount: inr("500.00"), state: "open" },
          { id: "k2", amount: inr("5.00"), state: "open" },
          { id: "k3", amount: inr("9.00"), state: "assigned" },
        ]}
        occurrences={[
          { id: "o1", label: "Dec" },
          { id: "o2", label: "Jan" },
        ]}
      />,
    );
    await userEvent.selectOptions(screen.getByLabelText("Put it towards"), "o2");
    await userEvent.click(screen.getAllByRole("button", { name: "Put it there" })[0]);
    await userEvent.click(screen.getAllByRole("button", { name: "Leave it" })[0]);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ occurrence_id: "o2" });
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ dismiss: true });
  });

  it("shows nothing when no credit is open, and copes with no bill to pick", () => {
    const { container, unmount } = render(<CreditAssign credits={[]} occurrences={[]} />);
    expect(container).toBeEmptyDOMElement();
    unmount();
    render(<CreditAssign credits={[{ id: "k", amount: inr("1.00"), state: "open" }]} occurrences={[]} />);
    expect(screen.getByText("Extra money paid")).toBeInTheDocument();
  });
});

describe("ReminderRuleForm", () => {
  it("saves the household rule", async () => {
    const fetchMock = ok();
    render(<ReminderRuleForm />);
    await userEvent.clear(screen.getByLabelText("Days before it is due"));
    await userEvent.type(screen.getByLabelText("Days before it is due"), "3, 0");
    await userEvent.clear(screen.getByLabelText("Days after, if it is missed"));
    await userEvent.type(screen.getByLabelText("Days after, if it is missed"), "0, 2");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(bodyOf(fetchMock)).toEqual({
      scope: "household",
      scope_ref: null,
      offsets_before: [3, 0],
      overdue_offsets_after: [2],
    });
  });

  it("starts from the given days", () => {
    render(<ReminderRuleForm before={[5]} after={[3]} />);
    expect(screen.getByLabelText("Days before it is due")).toHaveValue("5");
  });
});

describe("MandateForm and AutopayWarnings", () => {
  const accounts = [{ id: "a1", name: "HDFC" }];

  it("records an autopay with a limit", async () => {
    const fetchMock = ok();
    render(<MandateForm obligationId="b1" accounts={accounts} />);
    await userEvent.selectOptions(screen.getByLabelText("How it is paid"), "upi_autopay");
    await userEvent.selectOptions(screen.getByLabelText("Paid from"), "a1");
    await userEvent.type(screen.getByLabelText("Most it can take each time"), "2000");
    await userEvent.click(screen.getByRole("button", { name: "Save autopay" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(bodyOf(fetchMock)).toMatchObject({ type: "upi_autopay", max_amount: inr("2000") });
  });

  it("records an autopay without a limit or account list", async () => {
    const fetchMock = ok();
    render(<MandateForm obligationId="b1" accounts={[]} />);
    await userEvent.click(screen.getByRole("button", { name: "Save autopay" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(bodyOf(fetchMock).max_amount).toBeUndefined();
  });

  it("warns about a shortfall and says when all is covered", () => {
    const { unmount } = render(
      <AutopayWarnings
        checks={[
          {
            paying_account_id: "a1",
            due_date: "2026-12-05",
            balance: inr("100.00"),
            balance_may_be_out_of_date: true,
            amount_due_total: inr("500.00"),
            unknown_amount_count: 2,
            shortfall: inr("400.00"),
          },
          {
            paying_account_id: "a2",
            due_date: "2026-12-06",
            balance: null,
            amount_due_total: inr("500.00"),
            shortfall: inr("500.00"),
          },
          {
            paying_account_id: "a3",
            due_date: "2026-12-07",
            balance: inr("900.00"),
            amount_due_total: inr("500.00"),
            shortfall: inr("0.00"),
          },
        ]}
      />,
    );
    expect(screen.getAllByText("This account may run short")).toHaveLength(2);
    expect(screen.getByText(/out of date/)).toBeInTheDocument();
    expect(screen.getByText(/2 amounts are not known/)).toBeInTheDocument();
    expect(screen.getByText(/not known\. You may/)).toBeInTheDocument();
    unmount();
    render(<AutopayWarnings checks={[]} />);
    expect(screen.getByText("Every autopay looks covered.")).toBeInTheDocument();
  });
});

describe("SubscriptionAnswers", () => {
  const sub = (alerts: SubscriptionItem["open_alerts"]): SubscriptionItem => ({
    id: "s1",
    obligation_id: "b1",
    provider: "Streamly",
    plan: null,
    status: "active",
    price: inr("199.00"),
    frequency: "monthly",
    next_renewal: null,
    trial_ends_on: null,
    annualised_cost: inr("2388.00"),
    open_alerts: alerts,
  });

  it("offers the answers that fit each question", async () => {
    const fetchMock = ok();
    render(
      <SubscriptionAnswers
        subscription={sub([
          { id: "a1", kind: "renewal_missing", detail: "No renewal seen" },
          { id: "a2", kind: "price_change", detail: "" },
          { id: "a3", kind: "unheard_of", detail: "x" },
        ])}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "I cancelled it" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(bodyOf(fetchMock)).toEqual({ answer: "cancelled" });
    expect(screen.getByText("Needs a look")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Got it" })).toHaveLength(2);
  });

  it("shows nothing without questions", () => {
    const { container } = render(<SubscriptionAnswers subscription={sub([])} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows a refusal", async () => {
    refuse();
    render(<SubscriptionAnswers subscription={sub([{ id: "a1", kind: "price_change", detail: "Up" }])} />);
    await userEvent.click(screen.getByRole("button", { name: "Got it" }));
    expect(await screen.findByText("Not allowed.")).toBeInTheDocument();
  });
});

describe("OccurrenceDetail with the forms", () => {
  const base = {
    id: "o1",
    obligation_id: "b1",
    payee_label: "City Power",
    kind: "bill",
    due_date: "2026-12-05",
    amount: null,
    recent_range: null,
    status: "expected",
    days_overdue: null,
    remainder: null,
    paying_account_label: null,
    above_mandate_limit: false,
    matches: [],
    proposals: [],
    coverage: null,
    reminders: [],
    bill: null,
  };

  it("asks for the amount when none is known, and offers autopay when accounts exist", () => {
    render(<OccurrenceDetail occurrence={base} accounts={[{ id: "a1", name: "HDFC" }]} />);
    expect(screen.getByText("Record the bill")).toBeInTheDocument();
    expect(screen.getByText("Autopay")).toBeInTheDocument();
  });

  it("offers advance cover for a live payment only", () => {
    const paid = {
      ...base,
      amount: inr("1200.00"),
      matches: [{ id: "m1", amount: inr("1200.00"), how: "manual", state: "active" }],
    };
    const { unmount } = render(<OccurrenceDetail occurrence={paid} />);
    expect(screen.getByText("This payment covers several bills")).toBeInTheDocument();
    expect(screen.queryByText("Autopay")).not.toBeInTheDocument();
    unmount();
    const voided = { ...paid, matches: [{ id: "m1", amount: inr("1.00"), how: "manual", state: "voided" }] };
    render(<OccurrenceDetail occurrence={voided} />);
    expect(screen.queryByText("This payment covers several bills")).not.toBeInTheDocument();
  });
});
