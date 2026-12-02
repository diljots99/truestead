import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const push = vi.fn();
const POST = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...a: unknown[]) => POST(...a) },
}));

import { DepositDetail, DepositForm } from "@/components/accounts/DepositTerms";
import { NewAccountPanel } from "@/components/accounts/NewAccountPanel";
import { moneyAccounts } from "@/lib/accounts";

const money = (amount: string) => ({ amount, currency: "INR" });
const PEOPLE = [{ id: "me", display_name: "Owner" }];
const LINKABLE = [{ id: "sav", name: "HDFC Savings" }, { id: "sbi", name: "SBI Savings" }];
const BANKS = [{ code: "HDFC", name: "HDFC Bank" }];

beforeEach(() => {
  [refresh, push, POST].forEach((m) => m.mockReset());
});

function form() {
  return render(<DepositForm institutions={BANKS} people={PEOPLE} ownerPersonId="me" linkable={LINKABLE} today="2026-11-30" />);
}

async function fillFd(extra: { existing?: boolean } = {}) {
  await userEvent.type(screen.getByLabelText("Nickname"), "HDFC FD");
  await userEvent.selectOptions(screen.getByLabelText("Bank"), "HDFC");
  await userEvent.type(screen.getByLabelText("Amount deposited"), "1,00,000");
  await userEvent.type(screen.getByLabelText("Interest rate a year (%)"), "7");
  await userEvent.type(screen.getByLabelText("Tenure: months"), "12");
  await userEvent.selectOptions(screen.getByLabelText("Funded from, and paid back to"), "sav");
  if (extra.existing) {
    await userEvent.click(screen.getByLabelText(/already exists/));
    await userEvent.type(screen.getByLabelText("What it holds today"), "1,20,000");
  }
}

describe("DepositForm", () => {
  it("opens a fixed deposit with its terms and the account that funds it", async () => {
    POST.mockResolvedValue({ data: { account: { id: "fd1" } } });
    form();
    await fillFd();
    await userEvent.selectOptions(screen.getByLabelText("Interest is"), "quarterly");
    await userEvent.selectOptions(screen.getByLabelText("Interest is compounded"), "monthly");
    fireEvent.change(screen.getByLabelText("Starts on"), { target: { value: "2026-11-05" } });
    await userEvent.selectOptions(screen.getByLabelText("When it matures"), "principal");
    await userEvent.click(screen.getByRole("button", { name: "Add deposit" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/accounts/fd1"));
    const [path, options] = POST.mock.calls[0];
    expect(path).toBe("/deposits");
    expect(options.params.header["Idempotency-Key"]).toMatch(/[0-9a-f-]{36}/);
    expect(options.body).toMatchObject({
      kind: "fd",
      nickname: "HDFC FD",
      institution_code: "HDFC",
      existing: false,
      terms: {
        principal: money("100000.00"),
        rate_pct: "7",
        compounding: "monthly",
        payout: "quarterly",
        start_date: "2026-11-05",
        tenure_months: 12,
        linked_account_id: "sav",
        auto_renew: "principal",
      },
    });
    expect(options.body.terms).not.toHaveProperty("instalment");
    expect(options.body).not.toHaveProperty("existing_balance");
  });

  it("opens a recurring deposit with a monthly instalment and no interest payout choice", async () => {
    POST.mockResolvedValue({ data: { account: { id: "rd1" } } });
    form();
    await userEvent.click(screen.getByRole("radio", { name: "Recurring deposit" }));
    expect(screen.queryByLabelText("Interest is")).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/already exists/)).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Nickname"), "Monthly RD");
    await userEvent.selectOptions(screen.getByLabelText("Bank"), "HDFC");
    await userEvent.type(screen.getByLabelText("Monthly instalment"), "5000");
    await userEvent.type(screen.getByLabelText("Interest rate a year (%)"), "6.5");
    await userEvent.type(screen.getByLabelText("Tenure: months"), "6");
    await userEvent.type(screen.getByLabelText("and days"), "10");
    await userEvent.type(screen.getByLabelText("or the maturity date"), "2027-06-01");
    await userEvent.selectOptions(screen.getByLabelText("Funded from, and paid back to"), "sbi");
    await userEvent.click(screen.getByRole("button", { name: "Add deposit" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/accounts/rd1"));
    const { body } = POST.mock.calls[0][1];
    expect(body.kind).toBe("rd");
    expect(body.terms).toMatchObject({ instalment: money("5000.00"), payout: "cumulative", tenure_days: 10, maturity_date: "2027-06-01" });
    expect(body.terms).not.toHaveProperty("principal");
  });

  it("asks for the instalment of a recurring deposit, and accepts just a maturity date", async () => {
    POST.mockResolvedValue({ data: { account: { id: "rd2" } } });
    form();
    await userEvent.click(screen.getByRole("radio", { name: "Recurring deposit" }));
    await userEvent.type(screen.getByLabelText("Nickname"), "RD");
    await userEvent.selectOptions(screen.getByLabelText("Bank"), "HDFC");
    await userEvent.click(screen.getByRole("button", { name: "Add deposit" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the monthly instalment");
    await userEvent.type(screen.getByLabelText("Monthly instalment"), "100");
    await userEvent.type(screen.getByLabelText("Interest rate a year (%)"), "6");
    await userEvent.type(screen.getByLabelText("or the maturity date"), "2027-11-05");
    await userEvent.selectOptions(screen.getByLabelText("Funded from, and paid back to"), "sav");
    await userEvent.click(screen.getByRole("button", { name: "Add deposit" }));
    await waitFor(() => expect(POST).toHaveBeenCalled());
    expect(POST.mock.calls[0][1].body.terms).not.toHaveProperty("tenure_months");
    expect(POST.mock.calls[0][1].body.terms.maturity_date).toBe("2027-11-05");
  });

  it("adds a deposit that already exists with what it holds today", async () => {
    POST.mockResolvedValue({ data: { account: { id: "fd2" } } });
    form();
    await fillFd({ existing: true });
    await userEvent.click(screen.getByRole("button", { name: "Add deposit" }));
    await waitFor(() => expect(push).toHaveBeenCalled());
    expect(POST.mock.calls[0][1].body).toMatchObject({ existing: true, existing_balance: money("120000.00") });
  });

  it("says what is missing before sending anything", async () => {
    form();
    const add = () => userEvent.click(screen.getByRole("button", { name: "Add deposit" }));
    const alert = () => screen.getByRole("alert");
    await add();
    expect(alert()).toHaveTextContent("Give the deposit a nickname");
    await userEvent.type(screen.getByLabelText("Nickname"), "FD");
    await add();
    expect(alert()).toHaveTextContent("Choose the bank");
    await userEvent.selectOptions(screen.getByLabelText("Bank"), "HDFC");
    await add();
    expect(alert()).toHaveTextContent("Enter the amount deposited");
    await userEvent.type(screen.getByLabelText("Amount deposited"), "0");
    await add();
    expect(alert()).toHaveTextContent("Enter the amount deposited");
    await userEvent.clear(screen.getByLabelText("Amount deposited"));
    await userEvent.type(screen.getByLabelText("Amount deposited"), "1000");
    await userEvent.click(screen.getByLabelText(/already exists/));
    await add();
    expect(alert()).toHaveTextContent("what the deposit holds today");
    await userEvent.click(screen.getByLabelText(/already exists/));
    await add();
    expect(alert()).toHaveTextContent("interest rate a year");
    await userEvent.type(screen.getByLabelText("Interest rate a year (%)"), "0");
    await add();
    expect(alert()).toHaveTextContent("interest rate a year");
    await userEvent.clear(screen.getByLabelText("Interest rate a year (%)"));
    await userEvent.type(screen.getByLabelText("Interest rate a year (%)"), "7");
    await add();
    expect(alert()).toHaveTextContent("tenure in months or days");
    await userEvent.type(screen.getByLabelText("or the maturity date"), "2027-11-05");
    await add();
    expect(alert()).toHaveTextContent("account that funds it");
    await userEvent.selectOptions(screen.getByLabelText("Funded from, and paid back to"), "sav");
    await userEvent.clear(screen.getByLabelText(/Owner legal %/));
    await add();
    expect(alert()).toHaveTextContent("add up to 100%");
    expect(POST).not.toHaveBeenCalled();
  });

  it("shows the server's explanation and the retry keeps one key", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "Not enough in the account." } }).mockResolvedValueOnce({ error: {} });
    form();
    await fillFd();
    await userEvent.click(screen.getByRole("button", { name: "Add deposit" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Not enough in the account.");
    await userEvent.click(screen.getByRole("button", { name: "Add deposit" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't add the deposit");
    expect(POST.mock.calls[0][1].params.header["Idempotency-Key"]).toBe(POST.mock.calls[1][1].params.header["Idempotency-Key"]);
  });
});

const deposit = (over: Record<string, unknown> = {}, state = "active", type = "fixed_deposit") =>
  ({
    account: { id: "fd1", type, state, balance: money("100000.00") },
    terms: {
      principal: type === "fixed_deposit" ? money("100000.00") : null,
      instalment: type === "fixed_deposit" ? null : money("5000.00"),
      rate_pct: "7",
      compounding: "half_yearly",
      payout: "quarterly",
      start_date: "2026-11-05",
      maturity_date: "2027-11-05",
      linked_account_id: "sav",
      auto_renew: "none",
    },
    interest_credited_to_date: money("1750.00"),
    tds_to_date: money("175.00"),
    projection: {
      label: "Projection",
      maturity_date: "2027-11-05",
      maturity_amount: money("107185.90"),
      rate_pct: "7",
      compounding: "half_yearly",
      method: "Half-yearly compounding for whole periods",
    },
    predecessor_id: null,
    ...over,
  }) as never;

const detail = (d = deposit(), canEdit = true) => render(<DepositDetail deposit={d} linkable={LINKABLE} today="2026-11-30" canEdit={canEdit} />);

describe("DepositDetail", () => {
  it("keeps the projection apart from the real figures and states its assumptions", () => {
    detail();
    const card = screen.getByText("Projection").closest("div") as HTMLElement;
    expect(card).toHaveTextContent("₹1,07,185.90");
    expect(card).toHaveTextContent("Assumes 7% a year, half-yearly compounding. Half-yearly compounding for whole periods");
    expect(card).toHaveTextContent("not part of your balance");
    expect(screen.getByText("Interest credited so far").nextSibling).toHaveTextContent("₹1,750.00");
    expect(screen.getByText("Tax deducted so far").nextSibling).toHaveTextContent("₹175.00");
    expect(screen.getByText("Amount deposited").nextSibling).toHaveTextContent("₹1,00,000.00");
    expect(screen.getByText("Interest rate").nextSibling).toHaveTextContent("7% a year");
    expect(screen.getByRole("heading", { name: "Fixed deposit" })).toBeInTheDocument();
  });

  it("shows the instalment for a recurring deposit, which can't be renewed", () => {
    detail(deposit({}, "active", "recurring_deposit"));
    expect(screen.getByRole("heading", { name: "Recurring deposit" })).toBeInTheDocument();
    expect(screen.getByText("Monthly instalment").nextSibling).toHaveTextContent("₹5,000.00");
    expect(screen.queryByRole("button", { name: "Renew" })).not.toBeInTheDocument();
  });

  it("records interest with tax, and tells what is wrong with an entry", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "Locked." } }).mockResolvedValueOnce({ data: { entry_ids: ["e1"] } });
    detail();
    await userEvent.click(screen.getByRole("button", { name: "Record interest" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Record interest" })[1]);
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the interest and any tax");
    await userEvent.type(screen.getByLabelText("Interest paid"), "1750");
    await userEvent.type(screen.getByLabelText("Tax deducted (optional)"), "x");
    await userEvent.click(screen.getAllByRole("button", { name: "Record interest" })[1]);
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the interest and any tax");
    await userEvent.clear(screen.getByLabelText("Tax deducted (optional)"));
    await userEvent.type(screen.getByLabelText("Tax deducted (optional)"), "175");
    await userEvent.click(screen.getAllByRole("button", { name: "Record interest" })[1]);
    expect(await screen.findByRole("alert")).toHaveTextContent("Locked.");
    await userEvent.click(screen.getAllByRole("button", { name: "Record interest" })[1]);
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(POST.mock.calls[1][1].body).toEqual({
      date: "2026-11-30",
      gross_interest: money("1750.00"),
      tds: money("175.00"),
    });
    expect(screen.queryByLabelText("Interest paid")).not.toBeInTheDocument();
  });

  it("sends no tax when none is typed", async () => {
    POST.mockResolvedValue({ data: {} });
    detail();
    await userEvent.click(screen.getByRole("button", { name: "Record interest" }));
    await userEvent.type(screen.getByLabelText("Interest paid"), "100");
    await userEvent.click(screen.getAllByRole("button", { name: "Record interest" })[1]);
    await waitFor(() => expect(POST).toHaveBeenCalled());
    expect(POST.mock.calls[0][1].body.tds).toEqual(money("0.00"));
  });

  it("closes early or at maturity depending on the date, with the amount actually paid", async () => {
    POST.mockResolvedValueOnce({ error: {} }).mockResolvedValue({ data: {} });
    detail();
    await userEvent.click(screen.getByRole("button", { name: "Mature or close early" }));
    expect(screen.getByText(/before the maturity date, so it is recorded as a premature closure/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Close early" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter what was paid out");
    await userEvent.type(screen.getByLabelText("Amount paid out"), "99000");
    await userEvent.type(screen.getByLabelText("Tax deducted (optional)"), "q");
    await userEvent.click(screen.getByRole("button", { name: "Close early" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter what was paid out");
    await userEvent.clear(screen.getByLabelText("Tax deducted (optional)"));
    await userEvent.selectOptions(screen.getByLabelText("Paid into"), "sbi");
    await userEvent.click(screen.getByRole("button", { name: "Close early" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't close the deposit");
    await userEvent.click(screen.getByRole("button", { name: "Close early" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(POST.mock.calls[1][1].body).toMatchObject({ premature: true, payout: money("99000.00"), payout_account_id: "sbi" });
    expect(POST.mock.calls[1][0]).toBe("/deposits/{accountId}/maturity");
  });

  it("records maturity once the date has come", async () => {
    POST.mockResolvedValue({ data: {} });
    detail(deposit({ terms: { ...(deposit() as { terms: object }).terms, maturity_date: "2026-11-01" } }));
    await userEvent.click(screen.getByRole("button", { name: "Mature or close early" }));
    expect(screen.getByText("This is at or after maturity.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Amount paid out"), "107000");
    await userEvent.click(screen.getByRole("button", { name: "Record maturity" }));
    await waitFor(() => expect(POST).toHaveBeenCalled());
    expect(POST.mock.calls[0][1].body).toMatchObject({ premature: false });
    expect(POST.mock.calls[0][1].body).not.toHaveProperty("payout_account_id");
  });

  it("renews into a new deposit and goes to it", async () => {
    POST.mockResolvedValueOnce({ data: { account: {} } }).mockResolvedValueOnce({ data: { account: { id: "fd2" } } });
    detail();
    await userEvent.click(screen.getByRole("button", { name: "Renew" }));
    await userEvent.click(screen.getByRole("button", { name: "Renew deposit" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the new principal");
    await userEvent.type(screen.getByLabelText("New principal"), "100000");
    fireEvent.change(screen.getByLabelText("Date"), { target: { value: "2026-11-29" } });
    fireEvent.change(screen.getByLabelText("Date"), { target: { value: "2026-11-30" } });
    await userEvent.clear(screen.getByLabelText("New interest rate (%)"));
    await userEvent.type(screen.getByLabelText("New interest rate (%)"), "7.1");
    await userEvent.clear(screen.getByLabelText("New tenure (months)"));
    await userEvent.type(screen.getByLabelText("New tenure (months)"), "0");
    await userEvent.click(screen.getByRole("button", { name: "Renew deposit" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the new principal");
    await userEvent.clear(screen.getByLabelText("New tenure (months)"));
    await userEvent.type(screen.getByLabelText("New tenure (months)"), "12");
    await userEvent.click(screen.getByRole("button", { name: "Renew deposit" }));
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
    expect(push).not.toHaveBeenCalled(); // no new account in the answer
    await userEvent.click(screen.getByRole("button", { name: "Renew deposit" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/accounts/fd2"));
    expect(POST.mock.calls[1][1].body.terms).toMatchObject({ principal: money("100000.00"), rate_pct: "7.1", tenure_months: 12, start_date: "2026-11-30" });
  });

  it("closes a panel when its button is pressed again, and hides actions when closed or read-only", async () => {
    const { rerender } = detail();
    const button = screen.getByRole("button", { name: "Mature or close early" });
    await userEvent.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    await userEvent.click(button);
    expect(screen.queryByLabelText("Amount paid out")).not.toBeInTheDocument();
    rerender(<DepositDetail deposit={deposit({}, "closed")} linkable={LINKABLE} today="2026-11-30" canEdit />);
    expect(screen.queryByRole("button", { name: "Record interest" })).not.toBeInTheDocument();
    rerender(<DepositDetail deposit={deposit()} linkable={LINKABLE} today="2026-11-30" canEdit={false} />);
    expect(screen.queryByRole("button", { name: "Record interest" })).not.toBeInTheDocument();
  });
});

describe("adding something new", () => {
  it("offers an account or a deposit, and the account form no longer lists deposits", async () => {
    render(<NewAccountPanel institutions={BANKS} people={PEOPLE} ownerPersonId="me" linkable={LINKABLE} today="2026-11-30" />);
    const types = screen.getByLabelText("Type of account");
    expect(Array.from(types.querySelectorAll("option")).map((o) => o.textContent)).not.toContain("Fixed deposit");
    await userEvent.click(screen.getByRole("tab", { name: "A fixed or recurring deposit" }));
    expect(screen.getByRole("radio", { name: "Fixed deposit" })).toBeChecked();
  });

  it("lists only open money accounts as places to fund a deposit from", () => {
    expect(
      moneyAccounts([
        { id: "a", nickname: "A", type: "savings", state: "active" },
        { id: "b", nickname: "B", type: "credit_card", state: "active" },
        { id: "c", nickname: "C", type: "cash_wallet", state: "closed" },
        { id: "d", nickname: "D", type: "fixed_deposit", state: "active" },
      ]),
    ).toEqual([{ id: "a", name: "A" }]);
  });
});
