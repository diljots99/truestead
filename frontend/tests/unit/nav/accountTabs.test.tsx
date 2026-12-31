import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";

let flag: string | undefined = "new";
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => (flag ? { value: flag } : undefined) }) }));
vi.mock("server-only", () => ({}));
const account = {
  id: "a1", nickname: "HDFC Savings", type: "savings", institution: { name: "HDFC" }, open_date: "2024-01-01", nature: "owned",
  balance: null, balance_status: "Known", my_share: null, my_pct: null, opening_balance_known: true, statements_expected: false,
  current_holders: { shares: [] }, ledger_account_id: "l1", currency: "INR", last4: "1234", has_full_number: false,
};
vi.mock("@/lib/bff", () => ({
  serverApi: async () => ({
    GET: async (path: string) => {
      if (path === "/financial-accounts/{accountId}") return { data: account };
      if (path === "/people") return { data: { results: [] } };
      if (path.endsWith("/holdings")) return { data: [] };
      return { data: { results: [], months: [] } };
    },
  }),
}));
vi.mock("@/lib/today", () => ({ requestToday: async () => "2026-12-15" }));
vi.mock("@/components/accounts/AccountTransactions", () => ({ AccountTransactions: () => <p>transactions table</p> }));
vi.mock("@/components/accounts/AccountUpiIds", () => ({ AccountUpiIds: () => <p>upi ids</p> }));
vi.mock("@/components/accounts/HoldingsEditor", () => ({ HoldingsEditor: () => <p>holder editor</p> }));
vi.mock("@/components/accounts/StatementForm", () => ({ StatementForm: () => <p>statement form</p> }));
vi.mock("@/components/accounts/MaskedNumber", () => ({ MaskedNumber: () => <p>number</p> }));
vi.mock("@/components/accounts/CoverageMap", () => ({ CoverageMap: () => null }));
vi.mock("@/components/accounts/DepositTerms", () => ({ DepositDetail: () => null }));
vi.mock("@/components/ledger/OpeningBalanceForm", () => ({ OpeningBalanceForm: () => null }));

import AccountPage from "@/app/accounts/[id]/page";

async function view(): Promise<ReactElement> {
  const page = AccountPage({ params: Promise.resolve({ id: "a1" }) }) as ReactElement;
  const inner = (page.props as { children: ReactElement }).children;
  return (await (inner.type as (p: unknown) => Promise<ReactElement>)(inner.props)) as ReactElement;
}

describe("account page, new design", () => {
  it("opens on the transactions, with holders a tab away", async () => {
    flag = "new";
    render(await view());
    expect(screen.getByRole("tab", { name: "Transactions", selected: true })).toBeTruthy();
    expect(screen.getByText(/Nothing recorded in this account yet/)).toBeTruthy();
    expect(screen.queryByText("holder editor")).toBeNull();
    await userEvent.setup().click(screen.getByRole("tab", { name: "Details" }));
    expect(screen.getByText("holder editor")).toBeTruthy();
  });
  it("is the old single page with the old design chosen", async () => {
    flag = "old";
    render(await view());
    expect(screen.queryAllByRole("tab")).toHaveLength(0);
    expect(screen.getByText("holder editor")).toBeTruthy();
  });
});
