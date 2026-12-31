import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const post = vi.fn();
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh: vi.fn() }) }));
vi.mock("@/lib/loans", async (original) => ({
  ...(await original<typeof import("@/lib/loans")>()),
  loansPost: (...a: unknown[]) => post(...a),
}));

// Long forms are typed key by key, which is slow on a busy machine.
vi.setConfig({ testTimeout: 30_000 });

import { currentTerm, DebtsScreen, termLine } from "@/components/loans/DebtScreens";
import { EmiCalculator, NewLoanForm, PrepayForm } from "@/components/loans/LoanForms";

const money = (amount: string) => ({ amount, currency: "INR" });
const loan = (over: Record<string, unknown> = {}) =>
  ({
    id: "l1",
    nickname: "Home loan",
    last4: "7007",
    kind: "home",
    outstanding: money("3240000.00"),
    outstanding_status: "Derived",
    next_due: "2027-01-05",
    emi_day: 5,
    held_in_someone_elses_name: false,
    ...over,
  }) as never;
const term = (over: Record<string, unknown> = {}) =>
  ({ id: "t1", effective_from: "2026-04-01", effective_rate: "8.5", emi_amount: money("32500.00"), superseded: false, ...over }) as never;
const row = (n: number, kind: "fact" | "projection" = "projection") => ({
  due_date: `2027-0${n}-05`,
  kind,
  emi: money("32500.00"),
  interest: money("22950.00"),
  principal: money("9550.00"),
  closing: n === 1 ? null : money("100.00"),
});

describe("loan terms", () => {
  it("takes the latest one still in force", () => {
    const terms = [term({ id: "b", effective_from: "2026-06-01" }), term({ id: "a" }), term({ id: "c", effective_from: "2026-09-01", superseded: true })];
    expect(currentTerm(terms)?.id).toBe("b");
    expect(currentTerm([])).toBeNull();
  });

  it("writes only what is recorded", () => {
    expect(termLine(loan(), term())).toBe("8.5% · EMI ₹32,500.00 on day 5");
    expect(termLine(loan({ emi_day: null }), term({ effective_rate: null }))).toBe("EMI ₹32,500.00 on day 5");
    expect(termLine(loan({ emi_day: null, next_due: null }), term())).toBe("8.5% · EMI ₹32,500.00");
    expect(termLine(loan(), null)).toBe("Worked out from what you recorded");
    expect(termLine(loan(), term({ emi_amount: null }))).toBe("8.5%");
  });
});

describe("debts screen", () => {
  const card = (over: Record<string, unknown> = {}) =>
    ({ account_id: "c1", nickname: "Rewards Card", last4: "4004", owed: { total: money("12400.00") }, limit: money("200000.00"), latest_bill: { due_date: "2026-12-18" }, ...over }) as never;
  const base = {
    totals: { total_outstanding: money("1.00"), my_share: money("1.00"), unknown_count: 0 } as never,
    cards: [card()],
    terms: { l1: [term()] },
    prepay: <p>prepay form</p>,
  };

  it("shows a tile for each debt and the chosen loan's next six payments", () => {
    const rows = [row(1, "fact"), row(1), row(2), row(3), row(4), row(5), row(6), row(7)];
    render(
      <DebtsScreen
        {...base}
        loans={[loan(), loan({ id: "l2", nickname: "Car loan", last4: null, outstanding: null, held_in_someone_elses_name: true })]}
        selected={loan()}
        schedule={{ projection_available: true, reason: null, assumptions: [], rows }}
      />,
    );
    const tile = (name: string) => screen.getByRole("link", { name }).closest("div");
    expect(tile("Home loan")).toHaveTextContent("shown below");
    expect(screen.getByRole("button", { name: "Show full number ending 7007" })).toBeInTheDocument();
    expect(tile("Car loan")).toHaveTextContent("not enough is recorded");
    expect(tile("Rewards Card")).toHaveTextContent("Due 18 Dec 2026 · limit ₹2,00,000.00");
    expect(screen.getByRole("heading", { name: "What if you prepay the home loan?" })).toBeInTheDocument();
    expect(screen.getAllByRole("row")).toHaveLength(7);
  });

  it("says when balances are unknown, there is no projection, or a card has no bill or limit", () => {
    const { rerender } = render(
      <DebtsScreen
        {...base}
        totals={{ total_outstanding: money("1.00"), my_share: money("1.00"), unknown_count: 1 } as never}
        cards={[card({ latest_bill: null, limit: null, last4: null })]}
        terms={{}}
        loans={[loan()]}
        selected={loan()}
        schedule={{ projection_available: false, reason: "No rate is recorded.", assumptions: [], rows: [] }}
      />,
    );
    expect(screen.getByText(/1 with an unknown balance is left out/)).toBeInTheDocument();
    expect(screen.getByText("No rate is recorded.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Rewards Card" }).closest("div")).toHaveTextContent("No due date yet · limit Unknown");
    rerender(<DebtsScreen {...base} totals={{ total_outstanding: money("1"), my_share: money("1"), unknown_count: 2 } as never} loans={[loan()]} selected={loan()} schedule={null} />);
    expect(screen.getByText(/2 with an unknown balance are left out/)).toBeInTheDocument();
    expect(screen.getByText(/isn't enough recorded/)).toBeInTheDocument();
  });

  it("says when there are no debts", () => {
    render(<DebtsScreen {...base} totals={null} cards={[]} loans={[]} selected={null} schedule={null} />);
    expect(screen.getByText(/haven't added a loan or a card/)).toBeInTheDocument();
  });
});

describe("prepayment", () => {
  beforeEach(() => post.mockReset());

  it("shows fewer months or a lower EMI, and says why it could not", async () => {
    post
      .mockResolvedValueOnce({
        data: {
          label: "Projection",
          assumptions: ["Rate unchanged"],
          options: [
            { kind: "tenure", months_saved: 4, new_emi: { amount: "32500.00", currency: "INR" } },
            { kind: "emi", months_saved: 0, new_emi: { amount: "31000.00" } },
          ],
        },
        problem: null,
      })
      .mockResolvedValueOnce({ data: null, problem: "No rate recorded." });
    render(<PrepayForm loanId="l1" />);
    await userEvent.click(screen.getByRole("button", { name: "Work it out" }));
    expect(screen.getByText(/Keep the EMI/)).toHaveTextContent("₹32,500.00, 4 months saved");
    expect(screen.getByText(/Lower the EMI/)).toHaveTextContent("₹31,000.00");
    await userEvent.click(screen.getByRole("button", { name: "Work it out" }));
    expect(screen.getByText("No rate recorded.")).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("One-time prepayment (₹)"));
    await userEvent.click(screen.getByRole("button", { name: "Work it out" }));
    expect(screen.getByText(/Enter the amount to prepay/)).toBeInTheDocument();
    expect(post).toHaveBeenCalledTimes(2);
  });
});

describe("EMI calculator", () => {
  it("works out the EMI, with or without interest, and asks for missing figures", async () => {
    render(<EmiCalculator />);
    const go = () => userEvent.click(screen.getByRole("button", { name: "Work out EMI" }));
    await go();
    expect(screen.getByRole("status")).toHaveTextContent("EMI about ₹12,398.57");
    await userEvent.clear(screen.getByLabelText("Months"));
    await userEvent.type(screen.getByLabelText("Months"), "120");
    await userEvent.clear(screen.getByLabelText("Rate a year (%)"));
    await userEvent.type(screen.getByLabelText("Rate a year (%)"), "0");
    await go();
    expect(screen.getByRole("status")).toHaveTextContent("EMI about ₹8,333.33");
    await userEvent.clear(screen.getByLabelText("Loan amount (₹)"));
    await go();
    expect(screen.getByText(/Enter the loan amount/)).toBeInTheDocument();
  });
});

describe("add a loan", () => {
  beforeEach(() => {
    post.mockReset();
    push.mockReset();
  });
  const type = async (label: string, value: string) => {
    await userEvent.clear(screen.getByLabelText(label));
    if (value) await userEvent.type(screen.getByLabelText(label), value);
  };
  const submit = () => userEvent.click(screen.getByRole("button", { name: "Add the loan" }));

  it("says what is wrong", async () => {
    render(<NewLoanForm ownerPersonId="me" today="2026-12-16" />);
    const says = async (text: RegExp) => {
      await submit();
      expect(screen.getByText(text)).toBeInTheDocument();
    };
    await says(/Give the loan a name/);
    await type("Name", "Car");
    await type("Amount outstanding (₹)", "x");
    await says(/amount outstanding like/);
    await type("Amount outstanding (₹)", "");
    await type("EMI (₹)", "x");
    await says(/Enter the EMI like/);
    await type("EMI (₹)", "12,800");
    await says(/Add the rate/);
    await type("EMI (₹)", "");
    await type("EMI day", "40");
    await says(/EMI day from 1 to 31/);
    await type("EMI day", "");
    await type("As of date", "");
    await says(/Choose the date/);
    expect(post).not.toHaveBeenCalled();
  });

  it("adds the loan and opens it, leaving a blank amount unknown", async () => {
    post.mockResolvedValueOnce({ data: null, problem: "Not allowed." }).mockResolvedValue({ data: { id: "l9" }, problem: null });
    render(<NewLoanForm ownerPersonId="me" today="2026-12-16" />);
    await userEvent.selectOptions(screen.getByLabelText("What kind of loan"), "vehicle");
    await type("Name", "Car loan");
    await type("Lender", "Sample Finance");
    await submit();
    expect(screen.getByText("Not allowed.")).toBeInTheDocument();
    expect(post.mock.calls[0][1]).toMatchObject({ opening_outstanding: null, terms: undefined, emi_day: 5 });
    await type("Amount outstanding (₹)", "3,82,000");
    await type("Rate a year (%)", "9.4");
    await type("EMI (₹)", "12,800");
    await submit();
    expect(post.mock.calls[1][1]).toMatchObject({
      kind: "vehicle",
      lender_name: "Sample Finance",
      opening_outstanding: "382000.00",
      terms: { fixed_rate: "9.4", emi_amount: "12800.00" },
      open_date: "2026-12-16",
    });
    expect(push).toHaveBeenCalledWith("/loans/l9");
  });
});
