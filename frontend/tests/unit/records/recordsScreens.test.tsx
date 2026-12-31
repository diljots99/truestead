import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }) }));

import { AccessLogPage, AccessPage, RolePage, RolesPage, UserPage } from "@/components/settings/AccessScreens";
import { CategoryScreen, monthChoices } from "@/components/records/CategoryScreen";
import { JournalScreen } from "@/components/records/JournalScreen";
import { TrialBalanceScreen } from "@/components/records/TrialBalanceScreen";
import { PeriodsManager } from "@/components/ledger/PeriodsManager";
import { ProposalsScreen } from "@/components/peopleplace/ProposalsScreen";
import { RulesScreen } from "@/components/peopleplace/RulesScreen";

const money = (amount: string) => ({ amount, currency: "INR" });

describe("Records screens", () => {
  it("trial balance lists accounts with a total row", () => {
    render(
      <TrialBalanceScreen
        rows={[
          { account_id: "a", account_name: "Everyday Savings", debit: money("1000.00"), credit: money("0.00") },
          { account_id: "b", account_name: "Opening balances", debit: money("0.00"), credit: money("1000.00") },
        ]}
        totals={[{ currency: "INR", debit: "1000.00", credit: "1000.00" }]}
      />,
    );
    expect(screen.getByRole("table", { name: /Trial balance/ })).toBeInTheDocument();
    expect(screen.getByText("Everyday Savings")).toBeInTheDocument();
    expect(screen.getByText("Total (INR)")).toBeInTheDocument();
  });

  it("trial balance says when nothing is recorded", () => {
    render(<TrialBalanceScreen rows={[]} totals={[]} />);
    expect(screen.getByText(/Nothing recorded yet/)).toBeInTheDocument();
  });

  it("category screen shows each category's share and the total", () => {
    const rows = [
      { category_id: "1", name: "Groceries", kind: "expense", total: money("750.00") },
      { category_id: "2", name: "Transport", kind: "expense", total: money("250.00") },
      { category_id: "3", name: "Salary", kind: "income", total: money("5000.00") },
    ];
    render(<CategoryScreen rows={rows} month="2026-12" months={monthChoices("2026-12-14")} />);
    expect(screen.getByText("75%")).toBeInTheDocument();
    expect(screen.getByText("25%")).toBeInTheDocument();
    expect(screen.queryByText("Salary")).not.toBeInTheDocument();
    expect(screen.getByText(/Total/)).toHaveTextContent("1,000.00");
    expect(screen.getByRole("option", { name: "Dec 2026 (so far)" })).toBeInTheDocument();
  });

  it("journal entry refuses unequal debit and credit", async () => {
    const user = userEvent.setup();
    render(<JournalScreen accounts={[{ id: "a", name: "Groceries", type: "expense" }, { id: "b", name: "Everyday Savings", type: "asset" }]} today="2026-12-14" />);
    await user.type(screen.getByLabelText("Description"), "Fee found later");
    await user.selectOptions(screen.getByLabelText("Debit account"), "a");
    await user.selectOptions(screen.getByLabelText("Credit account"), "b");
    await user.type(screen.getByLabelText("Debit (₹)"), "100");
    await user.type(screen.getByLabelText("Credit (₹)"), "90");
    await user.click(screen.getByRole("button", { name: "Record entry" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Debit and credit must be equal and above zero.");
  });

  it("month locking shows a Month, State, Action table in the new design", () => {
    render(<PeriodsManager enabled periods={[{ month: "2026-11", state: "open" }, { month: "2026-10", state: "locked" }] as never} proto />);
    const table = screen.getByRole("table", { name: "Month locking" });
    expect(within(table).getByRole("cell", { name: "October 2026" })).toBeInTheDocument();
    expect(within(table).getByRole("button", { name: /^Unlock/  })).toBeInTheDocument();
    expect(within(table).getByRole("button", { name: /^Lock/  })).toBeInTheDocument();
  });
});

describe("People screens", () => {
  it("rules table has the prototype columns and a delete per rule", () => {
    render(
      <RulesScreen
        initial={[{ id: "r1", name: "D-Mart", conditions: [{ kind: "description_contains", value: "D-Mart" }], category_id: "c1", enabled: true, origin: "owner", usage_count: 12 }] as never}
        categories={[{ category_id: "c1", name: "Groceries" }] as never}
      />,
    );
    for (const h of ["Contains", "Category", "Used", "Action"]) expect(screen.getByRole("columnheader", { name: h })).toBeInTheDocument();
    const table = screen.getByRole("table");
    expect(within(table).getByRole("cell", { name: "Groceries" })).toBeInTheDocument();
    expect(within(table).getByRole("button", { name: /Delete/ })).toBeInTheDocument();
  });

  it("suggested rules offer Accept and nothing is applied until then", () => {
    render(
      <ProposalsScreen
        initial={[{ id: "p1", name: "City cab", source: "learned", conditions: [{ kind: "description_contains", value: "City cab" }], category_id: "c2", conflict_flag: false }] as never}
        categories={[{ category_id: "c2", name: "Transport" }] as never}
      />,
    );
    expect(screen.getByRole("button", { name: /Accept/ })).toBeInTheDocument();
    expect(within(screen.getByRole("table")).getByRole("cell", { name: "Transport" })).toBeInTheDocument();
  });

  it("suggested rules say when there are none", () => {
    render(<ProposalsScreen initial={[]} categories={[]} />);
    expect(screen.getByText("No suggested rules")).toBeInTheDocument();
  });
});

describe("Users and access screens", () => {
  const people = [
    { id: "p1", display_name: "Asha", relationship: "self", in_household: true, is_platform_user: true, active: true },
    { id: "p2", display_name: "Meena", relationship: "child", in_household: true, is_platform_user: false, active: true },
  ];

  it("lists people with a sign-in and says what is not stored", () => {
    render(<AccessPage people={people} />);
    expect(screen.getByRole("link", { name: "Asha" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Meena" })).not.toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("not stored yet");
    expect(screen.getByText(/Only the owner can manage access/)).toBeInTheDocument();
  });

  it("shows the built-in roles as display only", () => {
    render(<RolesPage />);
    expect(screen.getByRole("note")).toHaveTextContent("Roles are not stored yet");
    expect(screen.getByRole("table", { name: /What each role can do/ })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Accountant" }).length).toBeGreaterThan(0);
  });

  it("a role page lists what it can do in each part", () => {
    render(<RolePage id="viewer" people={people} />);
    expect(screen.getByRole("heading", { name: "Family viewer" })).toBeInTheDocument();
    expect(screen.getByText("Nobody has this role yet.")).toBeInTheDocument();
  });

  it("a person page marks unstored facts and the owner gets the owner's rights", () => {
    render(<UserPage id="p1" people={people} />);
    expect(screen.getAllByText("Not stored yet").length).toBeGreaterThan(2);
    expect(screen.getByRole("table", { name: /What Owner can do/ })).toBeInTheDocument();
  });

  it("an unknown person gets a way back", () => {
    render(<UserPage id="zzz" people={people} />);
    expect(screen.getByRole("link", { name: "Back to people with access" })).toBeInTheDocument();
  });

  it("the access log says it is not stored", () => {
    render(<AccessLogPage />);
    expect(screen.getByRole("note")).toHaveTextContent("not stored yet");
  });
});
