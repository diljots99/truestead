import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

let flag: string | undefined;
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => (flag ? { value: flag } : undefined) }) }));
vi.mock("server-only", () => ({}));
vi.mock("@/lib/bff", () => ({
  serverGet: async (path: string) => (path === "/triage/summary" ? { count: 13 } : path === "/coverage" ? { results: [{}] } : [{}, {}]),
}));
vi.mock("@/components/triage/ReviewLoaders", () => ({
  UncategorisedList: () => <p>bulk list</p>,
  TriageLoader: () => <p>one at a time list</p>,
  TransfersLoader: () => <p>transfers list</p>,
  GapList: () => <p>gaps list</p>,
}));
vi.mock("@/lib/cardsApi", () => ({
  cardsGet: async (path: string) =>
    path.endsWith("/schedule") ? { rows: [] } : path.endsWith("repayments") || path.endsWith("terms") ? { results: [] } : path.includes("tax-summary") ? null : { nickname: "Home loan", kind: "home", outstanding: null, outstanding_status: "Unknown", financial_account_id: "a1" },
}));
vi.mock("@/app/loans/debts", () => ({ Debts: () => <p>debts overview</p> }));
vi.mock("@/lib/accountsApi", () => ({ transactionsTableFor: async () => ({}) }));
vi.mock("@/components/accounts/AccountTransactions", () => ({ AccountTransactions: () => <p>transactions table</p> }));
vi.mock("@/components/loans/ScheduleTable", () => ({ ScheduleTable: () => <p>schedule</p> }));
vi.mock("@/components/loans/PaymentsTab", () => ({ PaymentsTab: () => <p>payments</p> }));
vi.mock("@/components/loans/RatesTab", () => ({ RatesTab: () => <p>rates</p> }));
vi.mock("@/components/loans/RefinanceDialog", () => ({ RefinanceDialog: () => null }));
vi.mock("@/components/loans/DocumentsTab", () => ({ DocumentsTab: () => null }));
vi.mock("@/components/loans/LtvPanel", () => ({ LtvPanel: () => null }));

import LoanPage from "@/app/loans/[id]/page";
import ReviewPage from "@/app/review/page";

beforeEach(() => {
  flag = undefined;
});

/** Resolve the first async server component in the page's Suspense. */
async function resolveBody(page: ReactElement): Promise<ReactElement> {
  const suspense = (page.props as { children: ReactElement }).children;
  const body = (suspense.props as { children: ReactElement }).children;
  return (await (body.type as (p: unknown) => Promise<ReactElement>)(body.props)) as ReactElement;
}

describe("To review", () => {
  it("is one page with three tabs with counts in the new design", async () => {
    flag = "new";
    render(await resolveBody(ReviewPage()));
    expect(screen.getByRole("heading", { name: "To review" })).toBeTruthy();
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual([
      "Categorise (13)",
      "Transfers (2)",
      "Statements (1)",
    ]);
    await userEvent.setup().click(screen.getByRole("tab", { name: "Transfers (2)" }));
    expect(screen.getByText("transfers list")).toBeTruthy();
  });
  it("is the old categorise page with the old design chosen", async () => {
    flag = "old";
    render(await resolveBody(ReviewPage()));
    expect(screen.getByRole("heading", { name: "To categorise" })).toBeTruthy();
    expect(screen.queryAllByRole("tab")).toHaveLength(0);
  });
});

describe("loan page", () => {
  it("opens on the transactions tab in the new design", async () => {
    flag = "new";
    render((await LoanPage({ params: Promise.resolve({ id: "l1" }) })) as ReactElement);
    expect(screen.getByRole("tab", { name: "Transactions", selected: true })).toBeTruthy();
    expect(screen.getByText("transactions table")).toBeTruthy();
    await userEvent.setup().click(screen.getByRole("tab", { name: "Schedule and payments" }));
    expect(screen.getByText("payments")).toBeTruthy();
  });
  it("keeps today's single page with the old design chosen", async () => {
    flag = "old";
    render((await LoanPage({ params: Promise.resolve({ id: "l1" }) })) as ReactElement);
    expect(screen.queryAllByRole("tab")).toHaveLength(0);
    expect(screen.getByText("schedule")).toBeTruthy();
  });
});
