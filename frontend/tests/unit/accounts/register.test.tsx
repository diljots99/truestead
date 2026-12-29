import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
const refresh = vi.fn();
const POST = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...a: unknown[]) => POST(...a) },
}));

import { AccountCard } from "@/components/accounts/AccountCard";
import { AccountForm } from "@/components/accounts/AccountForm";
import { HoldingsEditor } from "@/components/accounts/HoldingsEditor";
import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { BLANK_ROW, ShareEditor, sharesComplete, toApiShares, type ShareRow } from "@/components/accounts/ShareEditor";
import { natureWords, typeLabel } from "@/lib/accounts";
import { checkPercentTotal, parsePercent, percentTotal } from "@/lib/format/percent";

const PEOPLE = [
  { id: "me", display_name: "Owner" },
  { id: "asha", display_name: "Asha" },
  { id: "mom", display_name: "Mother" },
];

beforeEach(() => {
  [push, refresh, POST].forEach((m) => m.mockReset());
});

describe("percent helpers", () => {
  it("parses only real percentages", () => {
    expect(parsePercent("50")).toBe("50");
    expect(parsePercent(" 33.333334 % ")).toBe("33.333334");
    for (const bad of ["", "abc", "101", "50.1234567", "-5", "5,5"]) expect(parsePercent(bad)).toBeNull();
  });

  it("adds exactly, with no floating-point drift", () => {
    expect(percentTotal(["33.333334", "33.333333", "33.333333"])).toBe("100");
    expect(percentTotal(["0.1", "0.2", "x", ""])).toBe("0.3");
  });

  it("says in words what is missing or extra", () => {
    expect(checkPercentTotal(["50", "50"])).toMatchObject({ ok: true, text: "adds up to 100%" });
    expect(checkPercentTotal(["50", "40"]).text).toBe("adds up to 90%: add 10%");
    expect(checkPercentTotal(["60", "60"]).text).toBe("adds up to 120%: take off 20%");
  });
});

describe("share helpers", () => {
  const rows = (...r: Partial<ShareRow>[]): ShareRow[] => r.map((x) => ({ ...BLANK_ROW, ...x }));

  it("knows when the shares are complete", () => {
    expect(sharesComplete([])).toBe(false);
    expect(sharesComplete(rows({ personId: "me", legal: "100" }))).toBe(true);
    expect(sharesComplete(rows({ personId: "me", legal: "50" }, { personId: "asha", legal: "50" }))).toBe(true);
    expect(sharesComplete(rows({ personId: "me", legal: "50" }, { personId: "me", legal: "50" }))).toBe(false); // twice
    expect(sharesComplete(rows({ personId: "", legal: "100" }))).toBe(false);
    expect(sharesComplete(rows({ personId: "me", legal: "100", linked: false, responsibility: "90" }))).toBe(false);
  });

  it("sends responsibility only when it was edited", () => {
    expect(toApiShares(rows({ personId: "me", legal: "50" }))).toEqual([{ person_id: "me", legal_pct: "50" }]);
    expect(toApiShares(rows({ personId: "mom", legal: "100", linked: false, responsibility: "0" }))).toEqual([
      { person_id: "mom", legal_pct: "100", responsibility_pct: "0" },
    ]);
    expect(toApiShares(rows({ personId: "me", legal: "x", linked: false, responsibility: "y" }))).toEqual([
      { person_id: "me", legal_pct: "x", responsibility_pct: "y" },
    ]);
  });
});

describe("ShareEditor", () => {
  function Harness({ initial }: { initial: ShareRow[] }) {
    const [rows, setRows] = useState(initial);
    return <ShareEditor people={PEOPLE} rows={rows} onChange={setRows} />;
  }

  it("shows a live total for each column, as words with an icon", async () => {
    render(<Harness initial={[{ personId: "me", legal: "50", responsibility: "50", linked: true }]} />);
    expect(screen.getByText(/Legal shares adds up to 50%: add 50%/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add a person" }));
    await userEvent.selectOptions(screen.getByLabelText("Person 2"), "asha");
    await userEvent.type(screen.getByLabelText("Asha legal %"), "50");
    expect(screen.getByText(/Legal shares adds up to 100%/)).toBeInTheDocument();
    expect(screen.getByText(/Responsibility shares adds up to 100%/)).toBeInTheDocument();
  });

  it("makes responsibility follow legal until the person edits it", async () => {
    render(<Harness initial={[{ personId: "mom", legal: "", responsibility: "", linked: true }]} />);
    await userEvent.type(screen.getByLabelText("Mother legal %"), "100");
    expect(screen.getByLabelText("Mother responsibility %")).toHaveValue("100");
    await userEvent.clear(screen.getByLabelText("Mother responsibility %"));
    await userEvent.type(screen.getByLabelText("Mother responsibility %"), "0");
    await userEvent.clear(screen.getByLabelText("Mother legal %"));
    await userEvent.type(screen.getByLabelText("Mother legal %"), "100");
    expect(screen.getByLabelText("Mother responsibility %")).toHaveValue("0"); // no longer follows
    expect(screen.getByText(/Responsibility shares adds up to 0%: add 100%/)).toBeInTheDocument();
  });

  it("flags text that isn't a percentage and offers each person once", async () => {
    render(<Harness initial={[{ personId: "me", legal: "5x", responsibility: "", linked: true }, { personId: "asha", legal: "", responsibility: "", linked: true }]} />);
    expect(screen.getByLabelText("Owner legal %")).toHaveAttribute("aria-invalid", "true");
    const second = screen.getByLabelText("Person 2");
    expect(second.querySelector('option[value="me"]')).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Asha responsibility %"), "ab");
    expect(screen.getByLabelText("Asha responsibility %")).toHaveAttribute("aria-invalid", "true");
  });

  it("removes a row with the keyboard and is usable without a mouse", async () => {
    render(<Harness initial={[{ personId: "me", legal: "50", responsibility: "50", linked: true }, { personId: "asha", legal: "50", responsibility: "50", linked: true }]} />);
    screen.getByRole("button", { name: "Remove Asha" }).focus();
    await userEvent.keyboard("{Enter}");
    expect(screen.queryByLabelText("Asha legal %")).not.toBeInTheDocument();
  });

  it("covers the empty, disabled, loading and error states", () => {
    const { rerender } = render(<ShareEditor people={PEOPLE} rows={[]} onChange={() => undefined} />);
    expect(screen.getByText("Add the first holder.")).toBeInTheDocument();
    rerender(<ShareEditor people={PEOPLE} rows={[{ personId: "me", legal: "100", responsibility: "100", linked: true }]} onChange={() => undefined} disabled />);
    expect(screen.getByLabelText("Owner legal %")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Add a person" })).toBeDisabled();
    rerender(<ShareEditor people={PEOPLE} rows={[]} onChange={() => undefined} loading />);
    expect(screen.getByText("Loading people")).toBeInTheDocument();
    rerender(<ShareEditor people={PEOPLE} rows={[]} onChange={() => undefined} error="Shares must add up." />);
    expect(screen.getByRole("alert")).toHaveTextContent("Shares must add up.");
  });
});

describe("MaskedNumber", () => {
  afterEach(() => vi.useRealTimers());

  it("shows only the last four, and says when there is nothing or only four", () => {
    const { rerender } = render(<MaskedNumber accountId="a" last4="1234" hasFullNumber canReveal />);
    expect(screen.getByText("••1234")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Show full number" })).toBeInTheDocument();
    rerender(<MaskedNumber accountId="a" last4="1234" hasFullNumber={false} canReveal />);
    expect(screen.getByText("Last 4 digits only")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    rerender(<MaskedNumber accountId="a" last4={null} hasFullNumber={false} canReveal />);
    expect(screen.getByText("No number recorded")).toBeInTheDocument();
    rerender(<MaskedNumber accountId="a" last4="1234" hasFullNumber canReveal={false} />);
    expect(screen.getByText(/Only the owner or a legal holder/)).toBeInTheDocument();
    rerender(<MaskedNumber accountId="a" last4="1234" compact />);
    expect(screen.getByRole("button", { name: "Show full number ending 1234" })).toBeInTheDocument();
    rerender(<MaskedNumber accountId="a" last4="1234" canReveal={false} compact />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("shows and hides the number from the eye button in a list", async () => {
    POST.mockResolvedValue({ data: { account_number: "000111229012" } });
    render(<MaskedNumber accountId="acc-1" last4="9012" compact />);
    await userEvent.click(screen.getByRole("button", { name: "Show full number ending 9012" }));
    expect(await screen.findByText("000111229012")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Hide number ending 9012" }));
    expect(screen.queryByText("000111229012")).not.toBeInTheDocument();
    expect(screen.getByText("••9012")).toBeInTheDocument();
  });

  it("says beside the eye button when the number cannot be shown", async () => {
    POST.mockResolvedValue({ error: { code: "no_full_number", detail: "No full number was saved for this account, only the last four digits." } });
    render(<MaskedNumber accountId="acc-1" last4="9012" compact />);
    await userEvent.click(screen.getByRole("button", { name: "Show full number ending 9012" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/only the last four digits|Couldn't show the number/);
  });

  it("reveals for a while, can copy, then hides again", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    POST.mockResolvedValue({ data: { account_number: "123456789012", revealed_at: "now" } });
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    render(<MaskedNumber accountId="acc-1" last4="9012" hasFullNumber canReveal seconds={3} />);
    await userEvent.click(screen.getByRole("button", { name: "Show full number" }));
    expect(await screen.findByText("123456789012")).toBeInTheDocument();
    expect(POST.mock.calls[0][0]).toBe("/financial-accounts/{accountId}/reveal-number");
    expect(POST.mock.calls[0][1].params.path.accountId).toBe("acc-1");
    expect(screen.getByText("Hides in 3 seconds")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Copy" }));
    expect(writeText).toHaveBeenCalledWith("123456789012");
    expect(await screen.findByText("Copied.")).toBeInTheDocument();
    for (let i = 0; i < 4; i++) {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(1000);
      });
    }
    await waitFor(() => expect(screen.queryByText("123456789012")).not.toBeInTheDocument());
    expect(screen.getByText("••9012")).toBeInTheDocument();
  });

  it("sends you to confirm it's you, or explains another refusal", async () => {
    POST.mockResolvedValueOnce({ error: { code: "reauthentication_required", detail: "Re-authenticate and try again." } });
    POST.mockResolvedValueOnce({ error: { code: "rate_limited", detail: "You can reveal 5 account numbers an hour." } });
    POST.mockResolvedValueOnce({ error: {} });
    render(<MaskedNumber accountId="a" last4="1234" hasFullNumber canReveal />);
    await userEvent.click(screen.getByRole("button", { name: "Show full number" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Re-authenticate");
    expect(screen.getByRole("link", { name: "Confirm it's you" })).toHaveAttribute("href", expect.stringContaining("/api/auth/reauthenticate/?next="));
    await userEvent.click(screen.getByRole("button", { name: "Show full number" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("5 account numbers an hour");
    expect(screen.queryByRole("link", { name: "Confirm it's you" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show full number" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't show the number");
    expect(screen.getByText("••1234")).toBeInTheDocument();
  });
});

const ACCOUNT = {
  id: "a1",
  nickname: "HDFC Savings",
  type: "savings",
  last4: "1234",
  balance: { amount: "40000.00", currency: "INR" },
  balance_status: "Inferred",
  nature: "owned",
  my_share: { amount: "20000.00", currency: "INR" },
  my_pct: "50",
  basis: "responsibility",
  held_by_others: false,
  currency: "INR",
  institution: { code: "HDFC", name: "HDFC Bank", kind: "bank" },
  state: "open",
  open_date: "2026-04-01",
  ledger_account_id: "l1",
  has_full_number: true,
  opening_balance_known: true,
  statements_expected: true,
} as never;

describe("AccountCard and wording", () => {
  it("shows balance, the owner's share and the masked number", () => {
    render(<AccountCard account={ACCOUNT} basis="responsibility" />);
    expect(screen.getByRole("link", { name: "HDFC Savings" })).toHaveAttribute("href", "/accounts/a1");
    expect(screen.getByText(/Savings account · HDFC Bank/)).toBeInTheDocument();
    expect(screen.getByText("••1234")).toBeInTheDocument();
    expect(screen.getByText(/Your share \(who pays\)/)).toBeInTheDocument();
    expect(screen.getByText(/\(50%\)/)).toBeInTheDocument();
    expect(screen.queryByText(/someone else's name/)).not.toBeInTheDocument();
  });

  it("marks an account held in someone else's name with an icon and words, in the legal view too", () => {
    render(<AccountCard account={{ ...(ACCOUNT as object), held_by_others: true, institution: null, my_pct: null, warnings: [{ code: "possible_duplicate" }] } as never} basis="legal" />);
    expect(screen.getByText("Held in someone else's name")).toBeInTheDocument();
    expect(screen.getByText(/Your share \(by name\)/)).toBeInTheDocument();
    expect(screen.getByText(/may be a duplicate/)).toBeInTheDocument();
  });

  it("shows an unknown balance as Unknown, never ₹0.00", () => {
    render(<AccountCard account={{ ...(ACCOUNT as object), balance: null, balance_status: "Unknown", nature: null } as never} basis="responsibility" />);
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.queryByText(/₹0\.00/)).not.toBeInTheDocument();
    expect(screen.getByText(/left out of totals/)).toBeInTheDocument();
  });

  it("copes with a missing share figure", () => {
    render(<AccountCard account={{ ...(ACCOUNT as object), my_share: undefined } as never} basis="responsibility" />);
    expect(screen.getAllByText("Unknown").length).toBeGreaterThan(0);
  });

  it("uses plain words for types and what a balance means", () => {
    expect(typeLabel("credit_card")).toBe("Credit card");
    expect(typeLabel("mystery")).toBe("Account");
    expect(typeLabel(undefined)).toBe("Account");
    expect(natureWords("owed")).toBe("You owe");
    expect(natureWords("owed_to_me")).toBe("The card owes you");
    expect(natureWords("owned")).toBe("You have");
    expect(natureWords(null)).toBe("Balance");
  });
});

describe("AccountForm", () => {
  const INSTITUTIONS = [{ code: "HDFC", name: "HDFC Bank" }, { code: "ICICI", name: "ICICI Bank" }];
  const renderForm = () =>
    render(<AccountForm institutions={INSTITUTIONS} people={PEOPLE} ownerPersonId="me" today="2026-11-30" />);

  async function step1(nick = "HDFC Savings", institution = "HDFC") {
    await userEvent.selectOptions(screen.getByLabelText("Bank or institution"), institution);
    await userEvent.type(screen.getByLabelText("Nickname"), nick);
  }

  it("asks for what is missing on each step before moving on", async () => {
    renderForm();
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("nickname");
    await userEvent.type(screen.getByLabelText("Nickname"), "X");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose the bank");
    await userEvent.selectOptions(screen.getByLabelText("Bank or institution"), "__other");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("institution's name");
    await userEvent.type(screen.getByLabelText("Institution name"), "Co-op");
    await userEvent.type(screen.getByLabelText(/Account number/), "12");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("last 4 digits");
  });

  it("registers an account in three steps with an unknown balance shown as Unknown", async () => {
    POST.mockResolvedValueOnce({ data: [] }).mockResolvedValueOnce({ data: { id: "new1" } });
    renderForm();
    await step1();
    await userEvent.type(screen.getByLabelText(/Account number/), "1234");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByLabelText("Owner legal %")).toHaveValue("100");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await userEvent.click(screen.getByLabelText(/I don't know the opening balance/));
    expect(screen.getByText(/show as Unknown until you set it/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add account" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/accounts/new1"));
    const [path, options] = POST.mock.calls[1];
    expect(path).toBe("/financial-accounts");
    expect(options.params.header["Idempotency-Key"]).toMatch(/[0-9a-f-]{36}/);
    expect(options.body).toMatchObject({
      type: "savings", nickname: "HDFC Savings", institution_code: "HDFC", last4: "1234", currency: "INR",
      opening_balance: null, open_date: "2026-11-30", holders: [{ person_id: "me", legal_pct: "100" }],
    });
    expect(options.body).not.toHaveProperty("account_number");
  });

  it("sends a full number, a known opening balance and a card's limit", async () => {
    POST.mockResolvedValueOnce({ data: [] }).mockResolvedValueOnce({ data: { id: "c1" } });
    renderForm();
    await userEvent.selectOptions(screen.getByLabelText("Type of account"), "credit_card");
    await step1("ICICI Card", "ICICI");
    await userEvent.type(screen.getByLabelText(/Account number/), "4111 1111 1111 1111");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("credit limit");
    await userEvent.type(screen.getByLabelText("Credit limit"), "1,50,000");
    await userEvent.selectOptions(screen.getByLabelText(/Card network/), "visa");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByLabelText("Amount owed on the opening date")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("amount owed");
    await userEvent.type(screen.getByLabelText("Amount owed on the opening date"), "8000");
    await userEvent.click(screen.getByRole("button", { name: "Add account" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/accounts/c1"));
    expect(POST.mock.calls[1][1].body).toMatchObject({
      type: "credit_card", account_number: "4111 1111 1111 1111",
      opening_balance: { amount: "8000.00", currency: "INR" }, credit_limit: { amount: "150000.00", currency: "INR" }, card_network: "visa",
    });
  });

  it("refuses shares that don't add to 100% and lets you go back", async () => {
    renderForm();
    await step1();
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await userEvent.clear(screen.getByLabelText("Owner legal %"));
    await userEvent.type(screen.getByLabelText("Owner legal %"), "90");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("add up to 100%");
    await userEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.getByLabelText("Nickname")).toHaveValue("HDFC Savings");
  });

  it("warns about a possible duplicate before adding, and adds when confirmed", async () => {
    const found = { data: [{ id: "x", nickname: "HDFC Savings" }] };
    POST.mockResolvedValueOnce(found).mockResolvedValueOnce(found).mockResolvedValueOnce({ data: { id: "dup" } });
    renderForm();
    await step1("HDFC Savings 2");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await userEvent.type(screen.getByLabelText("Balance on the opening date"), "100");
    await userEvent.click(screen.getByRole("button", { name: "Add account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("You may already have this account");
    expect(POST).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByRole("button", { name: "Go back" }));
    expect(screen.queryByRole("button", { name: "Add anyway" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add account" }));
    await userEvent.click(await screen.findByRole("button", { name: "Add anyway" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/accounts/dup"));
  });

  it("shows the server's explanation and keeps the same key for a retry", async () => {
    POST.mockResolvedValue({ data: [] });
    POST.mockResolvedValueOnce({ data: [] }).mockResolvedValueOnce({ error: { detail: "You already have an account called HDFC Savings." } });
    POST.mockResolvedValueOnce({ data: [] }).mockResolvedValueOnce({ error: {} });
    renderForm();
    await step1();
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await userEvent.type(screen.getByLabelText("Balance on the opening date"), "100");
    await userEvent.click(screen.getByRole("button", { name: "Add account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already have an account called HDFC Savings");
    await userEvent.click(screen.getByRole("button", { name: "Add account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't add the account");
    expect(POST.mock.calls[1][1].params.header["Idempotency-Key"]).toBe(POST.mock.calls[3][1].params.header["Idempotency-Key"]);
    expect(push).not.toHaveBeenCalled();
  });

  it("asks for a balance on an ordinary account, and sends a new institution, currency and date", async () => {
    POST.mockResolvedValueOnce({ data: [] }).mockResolvedValueOnce({ data: { id: "usd1" } });
    renderForm();
    await userEvent.selectOptions(screen.getByLabelText("Bank or institution"), "__other");
    await userEvent.type(screen.getByLabelText("Institution name"), "Local Co-op");
    await userEvent.type(screen.getByLabelText("Nickname"), "Dollar account");
    await userEvent.clear(screen.getByLabelText("Currency"));
    await userEvent.type(screen.getByLabelText("Currency"), "usd");
    await userEvent.clear(screen.getByLabelText("Opened on"));
    await userEvent.type(screen.getByLabelText("Opened on"), "2026-04-01");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await userEvent.click(screen.getByRole("button", { name: "Add account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the balance");
    await userEvent.type(screen.getByLabelText("Balance on the opening date"), "50");
    await userEvent.click(screen.getByRole("button", { name: "Add account" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/accounts/usd1"));
    expect(POST.mock.calls[1][1].body).toMatchObject({
      new_institution_name: "Local Co-op", currency: "USD", open_date: "2026-04-01",
      opening_balance: { amount: "50.00", currency: "USD" },
    });
    expect(POST.mock.calls[1][1].body).not.toHaveProperty("institution_code");
  });

  it("a cash wallet needs no institution", async () => {
    POST.mockResolvedValueOnce({ data: [] }).mockResolvedValueOnce({ data: { id: "w1" } });
    renderForm();
    await userEvent.selectOptions(screen.getByLabelText("Type of account"), "cash_wallet");
    expect(screen.queryByLabelText("Bank or institution")).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Nickname"), "Wallet");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await userEvent.type(screen.getByLabelText("Balance on the opening date"), "3000");
    await userEvent.click(screen.getByRole("button", { name: "Add account" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/accounts/w1"));
    expect(POST.mock.calls[1][1].body).not.toHaveProperty("institution_code");
  });
});

describe("HoldingsEditor", () => {
  const initial: ShareRow[] = [{ personId: "me", legal: "100", responsibility: "100", linked: true }];

  it("saves a change from a date with an idempotency key", async () => {
    POST.mockResolvedValue({ data: {} });
    render(<HoldingsEditor accountId="a1" people={PEOPLE} initial={initial} today="2026-11-30" />);
    await userEvent.clear(screen.getByLabelText("Owner legal %"));
    await userEvent.type(screen.getByLabelText("Owner legal %"), "50");
    await userEvent.click(screen.getByRole("button", { name: "Add a person" }));
    await userEvent.selectOptions(screen.getByLabelText("Person 2"), "asha");
    await userEvent.type(screen.getByLabelText("Asha legal %"), "50");
    await userEvent.type(screen.getByLabelText(/Why/), "joint holder added");
    await userEvent.click(screen.getByRole("button", { name: "Save the change" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const [path, options] = POST.mock.calls[0];
    expect(path).toBe("/financial-accounts/{accountId}/holdings");
    expect(options.params.header["Idempotency-Key"]).toMatch(/[0-9a-f-]{36}/);
    expect(options.body).toMatchObject({ effective_from: "2026-11-30", reason: "joint holder added" });
    expect(options.body.shares).toHaveLength(2);
  });

  it("can change the date the new holders apply from", async () => {
    POST.mockResolvedValue({ data: {} });
    render(<HoldingsEditor accountId="a1" people={PEOPLE} initial={initial} today="2026-11-30" />);
    await userEvent.clear(screen.getByLabelText("Applies from"));
    await userEvent.type(screen.getByLabelText("Applies from"), "2026-07-01");
    await userEvent.click(screen.getByRole("button", { name: "Save the change" }));
    await waitFor(() => expect(POST).toHaveBeenCalled());
    expect(POST.mock.calls[0][1].body.effective_from).toBe("2026-07-01");
  });

  it("refuses incomplete shares and shows the server's refusal", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "Legal holder shares must add up to 100%." } });
    POST.mockResolvedValueOnce({ error: {} });
    render(<HoldingsEditor accountId="a1" people={PEOPLE} initial={initial} today="2026-11-30" />);
    await userEvent.clear(screen.getByLabelText("Owner legal %"));
    await userEvent.type(screen.getByLabelText("Owner legal %"), "90");
    await userEvent.click(screen.getByRole("button", { name: "Save the change" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("add up to 100%");
    expect(POST).not.toHaveBeenCalled();
    await userEvent.clear(screen.getByLabelText("Owner legal %"));
    await userEvent.type(screen.getByLabelText("Owner legal %"), "100");
    await userEvent.click(screen.getByRole("button", { name: "Save the change" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Legal holder shares must add up");
    await userEvent.click(screen.getByRole("button", { name: "Save the change" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't save the change");
    expect(refresh).not.toHaveBeenCalled();
  });
});
