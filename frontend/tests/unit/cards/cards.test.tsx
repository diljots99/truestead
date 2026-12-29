import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { BillStatusBadge } from "@/components/cards/BillStatusBadge";
import { CardCostTable } from "@/components/cards/CardCostTable";
import { CardSummaryCard } from "@/components/cards/CardSummaryCard";
import { EmiPlanCard } from "@/components/cards/EmiPlanCard";
import { PointsChain } from "@/components/cards/PointsChain";
import { UtilisationBar } from "@/components/cards/UtilisationBar";
import {
  BILL_STATUS_WORDS,
  type CardSummaryView,
  type CostReport,
  type EmiPlanView,
  billStatusWords,
  factWord,
} from "@/lib/cards";

const inr = (amount: string) => ({ amount, currency: "INR" });

describe("UtilisationBar", () => {
  it("shows the percentage in words as well as the bar", () => {
    render(<UtilisationBar percent="20.00" state="within" threshold="30" label="OneCard" />);
    const bar = screen.getByRole("progressbar", { name: "OneCard utilisation" });
    expect(bar).toHaveAttribute("aria-valuenow", "20");
    expect(screen.getByText("20.00% in use")).toBeInTheDocument();
    expect(screen.queryByText(/Over your/)).toBeNull();
  });

  it("flags a card over the household mark with an icon and words, not colour alone", () => {
    const { container } = render(
      <UtilisationBar percent="145.00" state="over" threshold="30" label="OneCard" />,
    );
    expect(screen.getByText("Over your 30% mark")).toBeInTheDocument();
    expect(container.querySelector("svg[aria-hidden='true']")).not.toBeNull();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "100"); // the bar stops at the end
  });

  it("says Unknown for an unknown limit and never 0%", () => {
    for (const percent of [null, "0.00"]) {
      const { unmount } = render(
        <UtilisationBar percent={percent} state="unknown" threshold="30" label="OneCard" />,
      );
      expect(screen.getByText(/Unknown: the limit of OneCard isn't recorded/)).toBeInTheDocument();
      expect(screen.queryByRole("progressbar")).toBeNull();
      expect(screen.queryByText(/0%/)).toBeNull();
      unmount();
    }
    render(<UtilisationBar percent={null} state="within" threshold="30" label="Two" />);
    expect(screen.getByText(/Unknown: the limit of Two/)).toBeInTheDocument();
  });

  it("has loading and error states", () => {
    const { rerender } = render(
      <UtilisationBar percent={null} state="loading" threshold="30" label="OneCard" />,
    );
    expect(screen.getByRole("status", { name: "Loading OneCard utilisation" })).toBeInTheDocument();
    rerender(<UtilisationBar percent={null} state="error" threshold="30" label="OneCard" />);
    expect(screen.getByText(/Couldn't load how much of OneCard is in use/)).toBeInTheDocument();
  });
});

describe("BillStatusBadge", () => {
  it("gives every status an icon and its words", () => {
    for (const status of Object.keys(BILL_STATUS_WORDS)) {
      const { container, unmount } = render(<BillStatusBadge status={status} />);
      expect(container).toHaveTextContent(BILL_STATUS_WORDS[status]);
      expect(container.querySelector("svg[aria-hidden='true']")).not.toBeNull();
      unmount();
    }
  });

  it("says whether a bill was paid on time, and treats an unknown status as unknown", () => {
    expect(billStatusWords("paid_in_full", true)).toBe("Paid in full, on time");
    expect(billStatusWords("paid_in_full", false)).toBe("Paid in full, late");
    expect(billStatusWords("paid_in_full")).toBe("Paid in full");
    expect(billStatusWords("mystery")).toBe("Unknown");
    const { container } = render(<BillStatusBadge status="mystery" />);
    expect(container).toHaveTextContent("Unknown");
  });
});

describe("EmiPlanCard", () => {
  const plan: EmiPlanView = {
    id: "p1",
    state: "active",
    principal: inr("60000.00"),
    annual_rate: "15",
    tenure_months: 12,
    instalment_amount: inr("5415.50"),
    instalments_billed: 3,
    instalments_remaining: 9,
    remaining_principal: inr("46000.00"),
    remaining_principal_status: "verified",
    computed_remaining_principal: inr("46003.89"),
    principal_mismatch: { computed: inr("46003.89"), issuer: inr("46000.00") },
    fact_status: "verified",
  };

  it("shows both principal figures when they differ and says nothing was changed", () => {
    render(<EmiPlanCard plan={plan} />);
    expect(screen.getByText("Verified")).toBeInTheDocument();
    const alert = screen.getByText("The issuer's figure differs from the plan").closest("div") as HTMLElement;
    expect(alert).toHaveTextContent("₹46,000.00");
    expect(alert).toHaveTextContent("₹46,003.89");
    expect(alert).toHaveTextContent("have not changed the plan");
    expect(screen.getByText("3 of 12")).toBeInTheDocument();
    expect(screen.getByText("15%")).toBeInTheDocument();
  });

  it("copes with unknown terms", () => {
    render(
      <EmiPlanCard
        plan={{
          ...plan,
          state: "odd",
          annual_rate: null,
          instalments_remaining: null,
          instalment_amount: null,
          principal_mismatch: null,
          remaining_principal_status: "derived",
        }}
      />,
    );
    expect(screen.getByText("odd")).toBeInTheDocument();
    expect(screen.getByText("Unknown", { selector: "dd" })).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.queryByText("The issuer's figure differs from the plan")).toBeNull();
    expect(screen.getAllByText("Unknown").length).toBeGreaterThan(0);
  });
});

describe("PointsChain", () => {
  const row = {
    statement_date: "2026-11-18",
    opening: 100,
    earned: 50,
    redeemed: 0,
    expired: null,
    closing: 150,
    chain_ok: true,
    continues_previous: null,
  };

  it("says so when there are no points yet", () => {
    render(<PointsChain rows={[]} flags={[]} />);
    expect(screen.getByText(/No reward points have been read/)).toBeInTheDocument();
  });

  it("marks a row that adds up and one that does not, in words", () => {
    render(
      <PointsChain
        rows={[
          row,
          { ...row, statement_date: "2026-12-18", chain_ok: false },
          { ...row, statement_date: "2027-01-18", continues_previous: false },
        ]}
        flags={["points_chain_broken", "other_flag"]}
      />,
    );
    const table = screen.getByRole("table", { name: "Reward points by statement" });
    expect(within(table).getAllByText("Adds up")).toHaveLength(1);
    expect(within(table).getAllByText("Doesn't add up")).toHaveLength(2);
    expect(screen.getByText("The reward points on this statement do not add up.")).toBeInTheDocument();
    expect(screen.getByText("other_flag")).toBeInTheDocument();
    expect(within(table).getAllByText("Unknown").length).toBeGreaterThan(0); // an unread figure is not 0
  });
});

describe("CardCostTable", () => {
  const report: CostReport = {
    nickname: "OneCard",
    types: [
      { charge_type: "late_fee", kind: "cost", total: inr("590.00"), entry_ids: ["a", "b"] },
      { charge_type: "cashback", kind: "benefit", total: inr("500.00"), entry_ids: ["c"] },
      { charge_type: "new_thing", kind: "cost", total: inr("1.00"), entry_ids: [] },
    ],
    costs: inr("591.00"),
    benefits: inr("500.00"),
    net_cost: inr("91.00"),
    needs_type: ["a"],
  };

  it("lists each kind with its amount and line count, and a net cost", () => {
    render(<CardCostTable report={report} />);
    expect(screen.getByRole("heading", { name: "OneCard" })).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /Late payment fee Cost 590.00 rupees/ })).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /Cashback Benefit/ })).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /new_thing/ })).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /Net cost of the card 91.00 rupees/ })).toBeInTheDocument();
    expect(screen.getByText("1 charge(s) need a type")).toBeInTheDocument();
  });

  it("says when there is nothing to show", () => {
    render(<CardCostTable report={{ ...report, types: [], needs_type: [] }} />);
    expect(screen.getByText("No fees, interest or rewards in this period.")).toBeInTheDocument();
    expect(screen.queryByText(/need a type/)).toBeNull();
  });
});

describe("CardSummaryCard", () => {
  const base: CardSummaryView = {
    account_id: "c1",
    nickname: "OneCard",
    last4: "4321",
    network: null,
    state: "open",
    variant: null,
    limit: inr("100000.00"),
    utilisation: { percent: "45.00", state: "over" },
    owed: {
      billed: inr("12000.00"),
      unbilled: inr("8000.00"),
      emi_unbilled: inr("25000.00"),
      total: inr("45000.00"),
      emi_derived: false,
    },
    latest_bill: {
      statement_id: "s1",
      account_id: "c1",
      card: { nickname: "OneCard", last4: "4321" },
      status: "overdue",
      on_time: null,
      due_date: "2026-11-07",
      total_due: inr("12000.00"),
      minimum_due: inr("600.00"),
      applied: inr("0.00"),
      remaining: inr("12000.00"),
      fact_status: "verified",
      interest_warning: true,
      flags: [],
      payments: [],
      estimate: null,
    },
    holders: [],
  };

  it("shows what is owed, the bar and the latest bill with its due date", () => {
    render(<CardSummaryCard card={base} threshold="30" />);
    expect(screen.getByRole("link", { name: "OneCard" })).toHaveAttribute("href", "/cards/c1");
    expect(screen.getByRole("button", { name: "Show full number ending 4321" })).toBeInTheDocument();
    expect(screen.getByText("Over your 30% mark")).toBeInTheDocument();
    expect(screen.getByText("Overdue")).toBeInTheDocument();
    expect(screen.getByText("due 7 Nov 2026")).toBeInTheDocument();
  });

  it("handles a card with no bill, no number and an unknown due date", () => {
    const { rerender } = render(
      <CardSummaryCard
        card={{ ...base, last4: null, latest_bill: null, utilisation: { percent: null, state: "unknown" } }}
        threshold="30"
      />,
    );
    expect(screen.getByText(/No bill yet/)).toBeInTheDocument();
    expect(screen.queryByText(/ending/)).toBeNull();
    rerender(
      <CardSummaryCard
        card={{ ...base, latest_bill: { ...base.latest_bill!, due_date: null, status: "due_date_unknown" } }}
        threshold="30"
      />,
    );
    expect(screen.getByText("due date Unknown")).toBeInTheDocument();
  });
});

describe("factWord", () => {
  it("capitalises the API's lower-case fact status", () => {
    expect(factWord("derived")).toBe("Derived");
    expect(factWord(null)).toBeNull();
  });
});
