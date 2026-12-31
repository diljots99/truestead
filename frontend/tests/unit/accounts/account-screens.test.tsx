import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const POST = vi.fn();
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh: vi.fn() }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...a: unknown[]) => POST(...a), GET: vi.fn() },
  csrfToken: () => "token",
}));
vi.mock("@/components/accounts/DepositTerms", () => ({ DepositForm: () => <p>deposit terms</p> }));

// Long forms are typed key by key, which is slow on a busy machine.
vi.setConfig({ testTimeout: 30_000 });

import {
  AccountFacts,
  AccountHead,
  AccountLines,
  AccountTileCard,
  CoverageTable,
  HolderHistory,
  holderNames,
  staleBefore,
} from "@/components/accounts/AccountScreens";
import { DebtsSubNav } from "@/components/accounts/DebtsSubNav";
import { NewAccountForm } from "@/components/accounts/NewAccountForm";

const money = (amount: string) => ({ amount, currency: "INR" });
const share = (name: string, legal = "100", pays = "100") => ({ person_id: name, display_name: name, legal_pct: legal, responsibility_pct: pays });

function account(over: Record<string, unknown> = {}) {
  return {
    id: "a1",
    nickname: "Everyday Savings",
    type: "savings",
    last4: "1234",
    balance: money("5000.00"),
    balance_status: "Derived",
    my_share: money("5000.00"),
    my_pct: "100",
    held_by_others: false,
    open_date: "2026-04-01",
    institution: { name: "Sample Bank" },
    has_full_number: false,
    checked_to: "2026-11-30",
    current_holders: { shares: [share("Asha")] },
    warnings: [],
    ...over,
  } as never;
}

describe("account tile", () => {
  it("is stale only before the start of last month", () => {
    expect(staleBefore("2026-12-16")).toBe("2026-11-01");
    expect(staleBefore("2027-01-05")).toBe("2026-12-01");
  });

  it("shows balance, type, holder and how far it is checked", () => {
    render(<AccountTileCard account={account()} today="2026-12-16" />);
    expect(screen.getByRole("link")).toHaveAttribute("href", "/accounts/a1");
    expect(screen.getByText(/Savings account/)).toHaveTextContent("Asha");
    expect(screen.getByText("Checked to 30 Nov 2026")).toBeInTheDocument();
  });

  it("says when an account was never checked, is old, unknown, shared or a possible duplicate", () => {
    const { rerender } = render(
      <AccountTileCard
        account={account({
          checked_to: null,
          balance: null,
          balance_status: "Unknown",
          last4: null,
          current_holders: null,
          held_by_others: true,
          warnings: [{ code: "possible_duplicate" }],
        })}
        today="2026-12-16"
      />,
    );
    expect(screen.getByText("Never checked")).toBeInTheDocument();
    expect(screen.getByText(/opening balance not known/)).toBeInTheDocument();
    expect(screen.getByText(/someone else/)).toBeInTheDocument();
    expect(screen.getByText(/duplicate/)).toBeInTheDocument();
    rerender(<AccountTileCard account={account({ checked_to: "2026-09-30" })} today="2026-12-16" />);
    expect(screen.getByText("Checked to 30 Sep 2026")).toBeInTheDocument();
    expect(holderNames(account({ current_holders: { shares: [share("Asha"), share("Ravi")] } }))).toBe("Asha and Ravi");
  });
});

describe("account head and details", () => {
  it("shows the balance and share, and links to Record", () => {
    render(<AccountHead account={account()} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Everyday Savings");
    expect(screen.getByText(/Your share/)).toHaveTextContent("(100%)");
    expect(screen.getByRole("link", { name: "Record" })).toHaveAttribute("href", "/record");
  });

  it("says you owe on a card, and Unknown or held by others in words", () => {
    const { rerender } = render(<AccountHead account={account({ type: "credit_card", balance_status: "Unknown", balance: null, held_by_others: true })} />);
    expect(screen.getByText(/you owe/)).toBeInTheDocument();
    expect(screen.getByText(/opening balance isn't known/)).toBeInTheDocument();
    expect(screen.getByText("Held in someone else's name.")).toBeInTheDocument();
    rerender(<AccountHead account={account({ my_share: null })} />);
    expect(screen.queryByText(/Your share/)).not.toBeInTheDocument();
    rerender(<AccountHead account={account({ my_pct: null })} />);
    expect(screen.getByText(/Your share/)).not.toHaveTextContent("%");
  });

  it("lists type, number and holder, with shares spelled out when they differ", async () => {
    const { rerender } = render(<AccountFacts account={account()} change={<p>editor</p>} />);
    expect(screen.getByText("Asha")).toBeInTheDocument();
    expect(screen.getByText("Sample Bank")).toBeInTheDocument();
    await userEvent.click(screen.getByText("Change who holds it"));
    expect(screen.getByText("editor")).toBeVisible();
    rerender(
      <AccountFacts
        account={account({ last4: null, institution: null, current_holders: { shares: [share("Meena", "100", "0")] } })}
        change={null}
      />,
    );
    expect(screen.getByText("None")).toBeInTheDocument();
    expect(screen.getByText("Meena: 100% by name, 0% pays")).toBeInTheDocument();
    rerender(<AccountFacts account={account({ current_holders: null })} change={null} />);
    expect(screen.getByText("Not recorded")).toBeInTheDocument();
    rerender(<AccountFacts account={account({ current_holders: { shares: [{ legal_pct: "1", responsibility_pct: "1" }] } })} change={null} />);
    expect(screen.getByText("Not recorded")).toBeInTheDocument();
  });

  it("lists earlier holders with the reason", () => {
    render(
      <HolderHistory
        history={[
          { id: "v1", effective_from: "2026-04-01", reason: "Joint now", shares: [share("Asha", "50", "50")] },
          { id: "v2", effective_from: "2025-04-01", reason: null, shares: [] },
        ] as never}
      />,
    );
    expect(screen.getByText("From 1 Apr 2026: Joint now")).toBeInTheDocument();
    expect(screen.getByText("From 1 Apr 2025")).toBeInTheDocument();
  });
});

const line = (side: "D" | "C", entry: Record<string, unknown> = {}) => ({
  line_id: `${side}1`,
  side,
  amount: money("450.00"),
  balance_after: money("100.00"),
  entry: { id: `e-${side}`, date: "2026-11-30", description: "Test groceries", lines: [], ...entry },
});

describe("account transactions", () => {
  it("shows money in and out with the balance after, and a link to the rest", () => {
    render(<AccountLines lines={[line("C"), line("D", { date: null, kind: "transfer" })] as never} more ledgerAccountId="L" owing={false} />);
    expect(screen.getByRole("columnheader", { name: "Balance after" })).toBeInTheDocument();
    expect(screen.getByText("Needs a category")).toBeInTheDocument();
    expect(screen.getByText("Transfer")).toBeInTheDocument();
    expect(screen.getByText("No date")).toBeInTheDocument();
    expect(screen.getByText(/Showing the newest 2/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See all in Transactions" })).toHaveAttribute("href", "/transactions?account=L");
  });

  it("says owed after for a card, and when nothing is recorded", () => {
    const { rerender } = render(<AccountLines lines={[line("C")] as never} more={false} ledgerAccountId="L" owing />);
    expect(screen.getByRole("columnheader", { name: "Owed after" })).toBeInTheDocument();
    expect(screen.queryByText(/Showing the newest/)).not.toBeInTheDocument();
    rerender(<AccountLines lines={[]} more={false} ledgerAccountId="L" owing={false} />);
    expect(screen.getByText(/Nothing recorded in this account yet/)).toBeInTheDocument();
  });
});

describe("statement coverage", () => {
  it("lists each month with its status and one action", () => {
    const months = [
      { month: "2026-05", state: "not_applicable" },
      { month: "2026-06", state: "reconciled", statement_ids: ["s1"] },
      { month: "2026-07", state: "missing" },
      { month: "2026-08", state: "partial" },
      { month: "2026-09", state: "not_yet_due" },
      { month: "2026-10", state: "odd" },
    ];
    render(<CoverageTable accountId="a1" months={months as never} expected />);
    expect(screen.getAllByRole("row")).toHaveLength(6);
    expect(screen.getByRole("link", { name: /Open statement/ })).toHaveAttribute("href", "/accounts/a1/statements/s1");
    expect(screen.getAllByRole("link", { name: /Upload/ })).toHaveLength(2);
    expect(screen.getByText("odd")).toBeInTheDocument();
  });

  it("says when statements aren't expected, or there are no months", () => {
    const { rerender } = render(<CoverageTable accountId="a1" months={[]} expected={false} />);
    expect(screen.getByText(/aren't expected/)).toBeInTheDocument();
    rerender(<CoverageTable accountId="a1" months={[]} expected />);
    expect(screen.getByText("No months to show yet.")).toBeInTheDocument();
  });
});

describe("cards and loans pages", () => {
  it("marks the current one", () => {
    render(<DebtsSubNav current="cards" />);
    const nav = screen.getByRole("navigation", { name: "Cards and loans pages" });
    expect(within(nav).getByRole("link", { name: "Cards" })).toHaveAttribute("aria-current", "page");
  });
});

describe("add an account", () => {
  const props = {
    institutions: [{ code: "SAMPLE", name: "Sample Bank" }],
    people: [
      { id: "me", display_name: "Asha" },
      { id: "rv", display_name: "Ravi" },
    ],
    ownerPersonId: "me",
    linkable: [],
    today: "2026-12-16",
  };
  const type = async (label: RegExp | string, value: string) => userEvent.type(screen.getByLabelText(label), value);
  const submit = () => userEvent.click(screen.getByRole("button", { name: "Add the account" }));

  beforeEach(() => {
    POST.mockReset();
    push.mockReset();
  });

  it("says what is missing, one thing at a time", async () => {
    render(<NewAccountForm {...props} />);
    const says = async (text: RegExp) => {
      await submit();
      expect(screen.getByText(text)).toBeInTheDocument();
    };
    await says(/nickname/);
    await type("Nickname", "Main");
    await says(/Choose the bank/);
    await userEvent.selectOptions(screen.getByLabelText("Bank or institution"), "__other");
    await says(/institution's name/);
    await type("Institution name", "My Coop");
    await type("Account number (last 4)", "12");
    await says(/last 4 digits/);
    await userEvent.clear(screen.getByLabelText("Account number (last 4)"));
    await userEvent.selectOptions(screen.getByLabelText("Type of account"), "credit_card");
    await says(/credit limit/);
    await type("Credit limit (₹, cards)", "1,50,000");
    await type("Amount owed on the opening date (₹)", "abc");
    await says(/leave it blank/);
    expect(POST).not.toHaveBeenCalled();
  });

  it("adds an account held together, after warning about a duplicate", async () => {
    POST.mockResolvedValueOnce({ data: [{ nickname: "Old one" }] })
      .mockResolvedValueOnce({ data: [{ nickname: "Old one" }] })
      .mockResolvedValueOnce({ data: { id: "new" } });
    render(<NewAccountForm {...props} />);
    await type("Nickname", "Main");
    await userEvent.selectOptions(screen.getByLabelText("Bank or institution"), "SAMPLE");
    await type("Account number (last 4)", "4321");
    await userEvent.clear(screen.getByLabelText("Opened on"));
    await type("Opened on", "2026-05-01");
    await type("Balance on the opening date (₹)", "25,000");
    await userEvent.selectOptions(screen.getByLabelText("Who holds it"), "me+rv");
    await submit();
    expect(screen.getByText(/We found Old one/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Go back" }));
    expect(screen.queryByText(/We found/)).not.toBeInTheDocument();
    await submit();
    await userEvent.click(screen.getByRole("button", { name: "Add anyway" }));
    expect(push).toHaveBeenCalledWith("/accounts/new");
    const body = POST.mock.calls[2][1].body;
    expect(body.holders).toEqual([
      { person_id: "me", legal_pct: "50", responsibility_pct: "50" },
      { person_id: "rv", legal_pct: "50", responsibility_pct: "50" },
    ]);
    expect(body.opening_balance).toEqual(money("25000.00"));
    expect(body.last4).toBe("4321");
  });

  it("adds a card at a new institution, and a cash wallet without one", async () => {
    POST.mockImplementation(async (path: string) => (path.endsWith("duplicate-check") ? { data: [] } : { data: { id: "n1" } }));
    const { unmount } = render(<NewAccountForm {...props} />);
    await userEvent.selectOptions(screen.getByLabelText("Type of account"), "credit_card");
    await userEvent.selectOptions(screen.getByLabelText("Bank or institution"), "__other");
    await type("Institution name", "My Coop");
    await type("Nickname", "Card");
    await type("Credit limit (₹, cards)", "50,000");
    await submit();
    expect(POST.mock.calls[1][1].body).toMatchObject({
      new_institution_name: "My Coop",
      credit_limit: money("50000.00"),
      opening_balance: null,
      holders: [{ person_id: "me", legal_pct: "100", responsibility_pct: "100" }],
    });
    unmount();
    POST.mockClear();
    render(<NewAccountForm {...props} />);
    await userEvent.selectOptions(screen.getByLabelText("Type of account"), "cash_wallet");
    await type("Nickname", "Cash");
    await submit();
    expect(POST.mock.calls[1][1].body).not.toHaveProperty("institution_code");
    expect(screen.queryByLabelText("Bank or institution")).not.toBeInTheDocument();
  });

  it("says why an account could not be added", async () => {
    POST.mockImplementation(async (path: string) => (path.endsWith("duplicate-check") ? {} : { error: {} }));
    render(<NewAccountForm {...props} />);
    await userEvent.selectOptions(screen.getByLabelText("Type of account"), "cash_wallet");
    await type("Nickname", "Cash");
    await submit();
    expect(screen.getByText(/Couldn't add the account/)).toBeInTheDocument();
    expect(push).not.toHaveBeenCalled();
  });

  it("asks who holds it when the owner is not known, and offers the deposit terms", async () => {
    render(<NewAccountForm {...props} ownerPersonId="" />);
    await userEvent.selectOptions(screen.getByLabelText("Type of account"), "cash_wallet");
    await type("Nickname", "Cash");
    await submit();
    expect(screen.getByText("Choose who holds it.")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Who holds it"), "rv");
    await userEvent.selectOptions(screen.getByLabelText("What to add"), "deposit");
    expect(screen.getByText("deposit terms")).toBeInTheDocument();
  });
});
