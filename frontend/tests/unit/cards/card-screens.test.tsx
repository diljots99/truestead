import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const POST = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...a: unknown[]) => POST(...a), GET: vi.fn() },
  csrfToken: () => "token",
}));

// Long forms are typed key by key, which is slow on a busy machine.
vi.setConfig({ testTimeout: 30_000 });

import { CycleForm, EmiAddForm } from "@/components/cards/CardForms";
import {
  CardBillScreen,
  CardBills,
  CardCostsScreen,
  CardFigures,
  CardSettingsScreen,
  CardsScreen,
  EmiScreen,
} from "@/components/cards/CardScreens";

const money = (amount: string) => ({ amount, currency: "INR" });

function bill(over: Record<string, unknown> = {}) {
  return {
    statement_id: "s1",
    account_id: "c1",
    card: { nickname: "Rewards Card", last4: "4004" },
    status: "due",
    on_time: null,
    due_date: "2026-12-18",
    total_due: money("12400.00"),
    minimum_due: money("620.00"),
    applied: money("0.00"),
    remaining: money("12400.00"),
    fact_status: "derived",
    interest_warning: false,
    flags: [],
    payments: [],
    estimate: null,
    ...over,
  } as never;
}

function card(over: Record<string, unknown> = {}) {
  return {
    account_id: "c1",
    nickname: "Rewards Card",
    last4: "4004",
    limit: money("200000.00"),
    utilisation: { percent: "6.00", state: "within" },
    owed: { billed: money("1.00"), unbilled: money("2.00"), emi_unbilled: money("3.00"), total: money("6.00"), emi_derived: false },
    latest_bill: bill(),
    ...over,
  } as never;
}

describe("cards list", () => {
  it("shows owed, limit, use and the bill due, with one action each", () => {
    render(
      <CardsScreen
        cards={[
          card(),
          card({ account_id: "c2", nickname: "Old", last4: null, limit: null, utilisation: { percent: null, state: "unknown" }, latest_bill: null }),
          card({ account_id: "c3", nickname: "Full", utilisation: { percent: "80.00", state: "over" }, latest_bill: bill({ due_date: null }) }),
        ]}
        util={{ overall: { used: money("1.00"), limit: money("2.00"), percent: "50", excluded: ["Old"], note: "One limit is missing." } }}
      />,
    );
    expect(screen.getByRole("link", { name: /Open bill\s*for Rewards Card/ })).toHaveAttribute("href", "/cards/c1/bills/s1");
    expect(screen.getByRole("link", { name: /Open card\s*for Old/ })).toHaveAttribute("href", "/cards/c2");
    expect(screen.getByText("No bill yet")).toBeInTheDocument();
    expect(screen.getByText("Over your mark")).toBeInTheDocument();
    expect(screen.getByText(/Left out: Old/)).toBeInTheDocument();
  });

  it("says when there are no cards", () => {
    render(<CardsScreen cards={[]} util={null} />);
    expect(screen.getByText(/haven't added a credit card/)).toBeInTheDocument();
  });
});

describe("card costs", () => {
  it("lists each card's costs and benefits by kind", () => {
    render(
      <CardCostsScreen
        year="2026"
        netCost={money("380.00")}
        cards={[
          {
            nickname: "Rewards Card",
            needs_type: ["e1"],
            net_cost: money("380.00"),
            costs: money("500.00"),
            benefits: money("120.00"),
            types: [
              { charge_type: "annual_joining_fee", kind: "cost", total: money("500.00"), entry_ids: ["e1"] },
              { charge_type: "other_thing", kind: "benefit", total: money("120.00"), entry_ids: [] },
            ],
          },
          { nickname: "Plain", needs_type: [], net_cost: money("0.00"), costs: money("0.00"), benefits: money("0.00"), types: [] },
        ]}
      />,
    );
    expect(screen.getByText(/2026-27/)).toBeInTheDocument();
    expect(screen.getByText("Annual or joining fee")).toBeInTheDocument();
    expect(screen.getByText("other_thing")).toBeInTheDocument();
    expect(screen.getByText("Benefit")).toBeInTheDocument();
    expect(screen.getByText(/No fees, interest or rewards/)).toBeInTheDocument();
    expect(screen.getByText(/1 charge\(s\) need a type/)).toBeInTheDocument();
  });

  it("says when there are no cards", () => {
    render(<CardCostsScreen year="2026" netCost={money("0.00")} cards={[]} />);
    expect(screen.getByText(/no cards/)).toBeInTheDocument();
  });
});

describe("card bill", () => {
  it("shows the figures, purchases and payments", () => {
    render(
      <CardBillScreen
        bill={bill({ payments: [{ entry_id: "p1", date: "2026-12-01", amount: money("100.00") }] })}
        cardId="c1"
        points={1240}
        lines={[
          { entryId: "e1", date: "2026-11-02", description: "Groceries shop", amount: money("2180.00") },
          { entryId: "e2", date: null, description: "Fuel", amount: money("10.00") },
        ]}
      />,
    );
    expect(screen.getByText("1,240")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Groceries shop" })).toHaveAttribute("href", "/entries/e1");
    expect(screen.getByText("No date")).toBeInTheDocument();
    expect(screen.getByText("1 Dec 2026")).toBeInTheDocument();
  });

  it("says what is not recorded, and warns about flags and interest", () => {
    const { rerender } = render(
      <CardBillScreen
        bill={bill({
          due_date: null,
          remaining: null,
          flags: ["points_chain_broken", "odd_flag"],
          unconfirmed: money("5.00"),
          interest_warning: true,
          actual_vs_estimate: { actual: money("9.00"), estimate: money("8.00"), difference: money("1.00") },
        })}
        cardId="c1"
        points={null}
        lines={null}
      />,
    );
    expect(screen.getByText("Due date Unknown")).toBeInTheDocument();
    expect(screen.getByText(/no statement period recorded/)).toBeInTheDocument();
    expect(screen.getByText(/odd_flag/)).toBeInTheDocument();
    expect(screen.getByText(/monthly rate under Card settings/)).toBeInTheDocument();
    expect(screen.getByText(/next statement charged/)).toBeInTheDocument();
    rerender(
      <CardBillScreen
        bill={bill({ interest_warning: true, flags: ["principal_mismatch"], estimate: { total: money("50.00"), monthly_rate: "3.5", method: "Simple" } })}
        cardId="c1"
        points={null}
        lines={[]}
      />,
    );
    expect(screen.getByText(/Estimate:/)).toHaveTextContent("3.5% a month");
    expect(screen.getByText("No purchases are recorded in this period.")).toBeInTheDocument();
  });
});

const plan = (over: Record<string, unknown> = {}) =>
  ({
    id: "p1",
    state: "active",
    principal: money("24000.00"),
    instalment_amount: money("2400.00"),
    instalments_billed: 7,
    instalments_remaining: 5,
    remaining_principal: money("12000.00"),
    remaining_principal_status: "derived",
    principal_mismatch: null,
    ...over,
  }) as never;

describe("card EMIs", () => {
  it("shows months left and what is still to pay", () => {
    render(
      <EmiScreen
        cardId="c1"
        add={<p>add here</p>}
        plans={[
          plan(),
          plan({ id: "p2", state: "pre_closed", instalments_remaining: null }),
          plan({ id: "p3", state: "completed", principal_mismatch: { computed: money("1.00"), issuer: money("2.00") } }),
        ]}
      />,
    );
    expect(screen.getAllByText("5 of 12")).toHaveLength(2);
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.getByText(/being pre-closed/)).toBeInTheDocument();
    expect(screen.getByText(/finished/)).toBeInTheDocument();
    expect(screen.getByText(/differs from the plan/)).toBeInTheDocument();
    expect(screen.getByText("add here")).toBeInTheDocument();
  });
});

describe("card settings", () => {
  it("shows spending by holder with the add-on number, and closed cards", () => {
    render(
      <CardSettingsScreen
        cardId="c1"
        form={null}
        addOns={{
          add_ons: [
            { id: "a", last4: "4012", holder_name: "Ravi", active: true },
            { id: "b", last4: "4013", holder_name: "Meena", active: false },
          ],
          spends_by_holder: [
            { name: "Ravi", spent: money("3150.00") },
            { name: "Asha", spent: money("1.00") },
          ],
        }}
      />,
    );
    expect(screen.getByText("Ravi ··4012")).toBeInTheDocument();
    expect(screen.getByText("Asha")).toBeInTheDocument();
    expect(screen.getByText(/Closed add-on cards: ··4013/)).toBeInTheDocument();
  });

  it("says when nobody has spent", () => {
    render(<CardSettingsScreen cardId="c1" form={null} addOns={{ add_ons: [], spends_by_holder: [] }} />);
    expect(screen.getByText("No spending by holder yet.")).toBeInTheDocument();
  });
});

describe("card detail parts", () => {
  it("lists bills with a way into each", () => {
    render(<CardBills cardId="c1" bills={[bill(), bill({ statement_id: "s2", due_date: null })]} />);
    expect(screen.getByRole("link", { name: /Open bill\s*due 18 Dec 2026/ })).toHaveAttribute("href", "/cards/c1/bills/s1");
    expect(screen.getByRole("link", { name: /Open bill\s*due on an unknown date/ })).toBeInTheDocument();
  });

  it("breaks down what is owed and the use of the limit over time", () => {
    const { rerender } = render(
      <CardFigures card={card()} threshold="30" trend={[{ date: "2026-11-28", percent: "6.00" }, { date: "2026-10-28", percent: null }]} />,
    );
    expect(screen.getByText("Spent since the last bill")).toBeInTheDocument();
    expect(screen.getByText("6.00%")).toBeInTheDocument();
    rerender(
      <CardFigures
        card={card({ owed: { billed: money("1"), unbilled: money("1"), emi_unbilled: money("1"), total: money("3"), emi_derived: true }, limit: null })}
        threshold="30"
        trend={[]}
      />,
    );
    expect(screen.getByText(/worked out from the plan/)).toBeInTheDocument();
    expect(screen.queryByText("Use of the limit at each statement")).not.toBeInTheDocument();
  });
});

describe("card forms", () => {
  beforeEach(() => {
    POST.mockReset();
    refresh.mockReset();
  });
  const type = async (label: string, value: string) => userEvent.type(screen.getByLabelText(label), value);

  it("adds an EMI plan", async () => {
    POST.mockResolvedValueOnce({ error: {} }).mockResolvedValue({});
    render(<EmiAddForm accountId="c1" />);
    await userEvent.click(screen.getByRole("button", { name: "Add an EMI plan" }));
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(screen.getByText(/Enter the amount, the start date/)).toBeInTheDocument();
    await type("Amount (₹)", "24,000");
    await type("Started on", "2026-05-01");
    await type("Months", "12");
    await type("Monthly (₹)", "x");
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(POST).not.toHaveBeenCalled();
    await userEvent.clear(screen.getByLabelText("Monthly (₹)"));
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(screen.getByText(/Couldn't add the plan/)).toBeInTheDocument();
    await type("Monthly (₹)", "2400");
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(POST.mock.calls[1][1].body).toEqual({
      principal: money("24000.00"),
      start_date: "2026-05-01",
      tenure_months: 12,
      instalment_amount: money("2400.00"),
    });
    expect(refresh).toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Add an EMI plan" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByLabelText("Amount (₹)")).not.toBeInTheDocument();
  });

  it("saves a billing cycle", async () => {
    POST.mockResolvedValueOnce({ error: {} }).mockResolvedValue({});
    render(<CycleForm accountId="c1" today="2026-12-16" initial={null} />);
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(screen.getByText(/Enter a statement day/)).toBeInTheDocument();
    await type("Statement day", "28");
    await type("Due day", "20");
    await type("Interest a month (%, optional)", " ");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(screen.getByText(/Couldn't save the billing cycle/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(POST.mock.calls[1][1].body).toEqual({ effective_from: "2026-12-16", statement_day: 28, due_days: 20, monthly_rate: null });
    expect(screen.getByText("Saved.")).toBeInTheDocument();
  });

  it("starts from the recorded cycle", async () => {
    POST.mockResolvedValue({});
    const { unmount } = render(
      <CycleForm accountId="c1" today="2026-12-16" initial={{ statementDay: 5, dueDays: 15, monthlyRate: "3.5" }} />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(POST.mock.calls[0][1].body).toMatchObject({ statement_day: 5, due_days: 15, monthly_rate: "3.5" });
    unmount();
    render(<CycleForm accountId="c1" today="2026-12-16" initial={{ statementDay: 5, dueDays: 15, monthlyRate: null }} />);
    expect(screen.getByLabelText("Interest a month (%, optional)")).toHaveValue("");
  });
});
