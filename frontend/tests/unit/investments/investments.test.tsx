import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));

import { HoldingValueCell } from "@/components/investments/HoldingValueCell";
import { sourceWords } from "@/lib/investments";

const base = {
  display_name: "Sample Fund",
  value: { amount: "12500.00", currency: "INR" },
  unvalued: false,
  stale: false,
  value_source: "official_price",
  value_date: "2026-11-27",
  value_note: null,
};

describe("HoldingValueCell", () => {
  it("shows the value with where it came from", () => {
    render(<HoldingValueCell holding={base} />);
    expect(screen.getByText(/From a published price, 2026-11-27/)).toBeInTheDocument();
  });

  it("shows Unknown, never zero, when there is no value", () => {
    render(
      <HoldingValueCell holding={{ ...base, value: null, unvalued: true, value_note: "No price yet." }} />,
    );
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.getByText("No price yet.")).toBeInTheDocument();
    expect(screen.queryByText(/₹0/)).toBeNull();
  });

  it("says in words when a price is old", () => {
    render(<HoldingValueCell holding={{ ...base, stale: true }} />);
    expect(screen.getByText(/more than 5 working days old/)).toBeInTheDocument();
  });
});

describe("sourceWords", () => {
  it("names known sources and falls back readably", () => {
    expect(sourceWords("statement")).toBe("From a statement");
    expect(sourceWords("some_new_kind")).toBe("some new kind");
    expect(sourceWords(null)).toBe("No source");
  });
});

import { AllocationTable } from "@/components/investments/AllocationTable";
import { ReturnBreakdown } from "@/components/investments/ReturnBreakdown";
import { classWords, percentWords } from "@/lib/investments";

describe("ReturnBreakdown", () => {
  it("shows each measure and the not-advice label", () => {
    render(
      <ReturnBreakdown
        result={{ xirr: "12.50", xirr_reason: null, cagr: "11.00", absolute: "20.00", label: "Not advice." }}
      />,
    );
    expect(screen.getByText("12.50%")).toBeInTheDocument();
    expect(screen.getByText("Not advice.")).toBeInTheDocument();
  });

  it("says Unknown with the reason, never 0%", () => {
    render(
      <ReturnBreakdown
        result={{ xirr: null, xirr_reason: "Too few dates.", cagr: null, absolute: null, label: "L" }}
      />,
    );
    expect(screen.getAllByText("Unknown")).toHaveLength(3);
    expect(screen.getByText("Too few dates.")).toBeInTheDocument();
    expect(screen.queryByText("0%")).toBeNull();
  });
});

describe("AllocationTable", () => {
  it("lists classes with share and target", () => {
    render(
      <AllocationTable
        allocation={{
          total: { amount: "1000.00", currency: "INR" },
          classes: [
            { asset_class: "equity", value: { amount: "600.00", currency: "INR" }, percent: "60.00" },
          ],
          target: { equity: "50.00" },
        }}
      />,
    );
    expect(screen.getByText("Equity")).toBeInTheDocument();
    expect(screen.getByText("60.00%")).toBeInTheDocument();
    expect(screen.getByText("50.00%")).toBeInTheDocument();
  });

  it("says so when nothing is valued, and marks a missing target", () => {
    const { rerender } = render(
      <AllocationTable allocation={{ total: { amount: "0", currency: "INR" }, classes: [], target: {} }} />,
    );
    expect(screen.getByText(/Nothing valued yet/)).toBeInTheDocument();
    rerender(
      <AllocationTable
        allocation={{
          total: { amount: "1.00", currency: "INR" },
          classes: [{ asset_class: "debt", value: { amount: "1.00", currency: "INR" }, percent: "100.00" }],
          target: {},
        }}
      />,
    );
    expect(screen.getByText("Not set")).toBeInTheDocument();
  });
});

describe("words", () => {
  it("formats rates and classes", () => {
    expect(percentWords(null)).toBe("Unknown");
    expect(percentWords("5.00")).toBe("5.00%");
    expect(classWords("gold_silver")).toBe("Gold silver");
  });
});

import { CashLegList } from "@/components/investments/CashLegList";
import { DiscrepancyList } from "@/components/investments/DiscrepancyList";
import { LotTable } from "@/components/investments/LotTable";
import { RetirementList } from "@/components/investments/RetirementList";
import { SipList } from "@/components/investments/SipList";
import { holdingPeriodWords, sipStatusWords } from "@/lib/investments";

const lot = {
  origin_id: "l1",
  acquired_on: "2024-01-02",
  original_units: "10",
  remaining_units: "6",
  cost: "600.00",
  unit_cost: "100",
  bonus: true,
  holding_period_days: 800,
};

describe("LotTable", () => {
  it("shows units left, cost and how long they've been held", () => {
    render(<LotTable lots={[lot]} />);
    expect(screen.getByText("6 of 10")).toBeInTheDocument();
    expect(screen.getByText("(bonus units)")).toBeInTheDocument();
    expect(screen.getByText("2 years, 2 months")).toBeInTheDocument();
  });
  it("says so when there are no lots", () => {
    render(<LotTable lots={[]} />);
    expect(screen.getByText(/no lots/)).toBeInTheDocument();
  });
});

describe("period and status words", () => {
  it("reads in words", () => {
    expect(holdingPeriodWords(1)).toBe("1 day");
    expect(holdingPeriodWords(40)).toBe("40 days");
    expect(holdingPeriodWords(365)).toBe("1 year");
    expect(holdingPeriodWords(366)).toBe("1 year");
    expect(sipStatusWords("paused")).toBe("Paused");
    expect(sipStatusWords("odd")).toBe("odd");
  });
});

describe("SipList", () => {
  const sip = {
    id: "s1",
    holding_name: "Fund A",
    amount: "1000.0000",
    day_of_month: 5,
    status: "active",
    origin: "detected",
    start_date: "2024-01-05",
    end_date: null,
    instalments_made: 3,
    months_missed: ["2024-04"],
    status_source: "computed",
    note: "Due dates come from your own records.",
  };
  it("lists SIPs with missed months and the note", () => {
    render(<SipList sips={[sip]} />);
    expect(screen.getByText("Missed: 2024-04")).toBeInTheDocument();
    expect(screen.getByText(/own records/)).toBeInTheDocument();
  });
  it("explains the empty state", () => {
    render(<SipList sips={[]} />);
    expect(screen.getByText(/four monthly purchases/)).toBeInTheDocument();
  });
});

describe("RetirementList", () => {
  const row = {
    holding_id: "r1",
    scheme: "ppf",
    tier: null,
    display_name: "PPF A",
    balance: null,
    balance_status: null,
    as_of: null,
    contributions_this_fy: "1000.00",
    maturity_or_vesting_date: null,
  };
  it("shows Unknown for a balance not known", () => {
    render(<RetirementList accounts={[row]} />);
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.getByText("Not set")).toBeInTheDocument();
  });
  it("shows a known balance with its date and tier", () => {
    render(
      <RetirementList
        accounts={[{ ...row, scheme: "nps", tier: "I", balance: "5000.00", as_of: "2024-03-31" }]}
      />,
    );
    expect(screen.getByText(/as of 2024-03-31/)).toBeInTheDocument();
    expect(screen.getByText(/NPS, tier I/)).toBeInTheDocument();
  });
  it("explains the empty state", () => {
    render(<RetirementList accounts={[]} />);
    expect(screen.getByText(/No retirement accounts/)).toBeInTheDocument();
  });
});

describe("DiscrepancyList and CashLegList", () => {
  it("shows both quantities", () => {
    render(
      <DiscrepancyList
        rows={[
          {
            id: "d",
            holding_id: "h",
            as_of: "2024-02-01",
            statement_quantity: "12",
            platform_quantity: "10",
            status: "open",
          },
        ]}
      />,
    );
    expect(screen.getByText(/Statement says 12 units/)).toBeInTheDocument();
  });
  it("has empty states", () => {
    const { rerender } = render(<DiscrepancyList rows={[]} />);
    expect(screen.getByText(/No differences/)).toBeInTheDocument();
    rerender(<CashLegList rows={[]} />);
    expect(screen.getByText(/Every investment is matched/)).toBeInTheDocument();
  });
  it("says what will happen with each cash leg", () => {
    const base = { transaction: { id: "t", type: "sip_instalment", trade_date: "2024-01-05" } };
    const { rerender } = render(
      <CashLegList rows={[{ ...base, auto_linkable: true, candidates: [{ entry_id: "e", line_no: 1 }] }]} />,
    );
    expect(screen.getByText(/linked for you/)).toBeInTheDocument();
    expect(screen.getByText(/sip instalment on 2024-01-05/)).toBeInTheDocument();
    rerender(
      <CashLegList
        rows={[
          {
            ...base,
            auto_linkable: false,
            candidates: [
              { entry_id: "e", line_no: 1 },
              { entry_id: "f", line_no: 2 },
            ],
          },
        ]}
      />,
    );
    expect(screen.getByText(/2 bank lines could match/)).toBeInTheDocument();
    rerender(<CashLegList rows={[{ ...base, auto_linkable: false, candidates: [] }]} />);
    expect(screen.getByText(/No bank line found yet/)).toBeInTheDocument();
  });
});

describe("branches of the small views", () => {
  it("covers a value with no date, an unvalued one with no note, and unbonused lots", () => {
    const { rerender } = render(<HoldingValueCell holding={{ ...base, value_date: null }} />);
    expect(screen.getByText("From a published price")).toBeInTheDocument();
    rerender(<HoldingValueCell holding={{ ...base, value: null, unvalued: true, value_note: null }} />);
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    rerender(<LotTable lots={[{ ...lot, bonus: false }]} />);
    expect(screen.queryByText("(bonus units)")).toBeNull();
    rerender(
      <SipList
        sips={[
          {
            id: "s2",
            holding_name: "Fund B",
            amount: "1",
            day_of_month: 1,
            status: "ended",
            origin: "manual",
            start_date: "2024-01-01",
            end_date: "2024-06-01",
            instalments_made: 2,
            months_missed: [],
            status_source: "obligation",
            note: null,
          },
        ]}
      />,
    );
    expect(screen.queryByText(/Missed/)).toBeNull();
    expect(holdingPeriodWords(800)).toBe("2 years, 2 months");
    expect(holdingPeriodWords(730)).toBe("2 years");
    expect(holdingPeriodWords(100)).toBe("3 months");
    expect(holdingPeriodWords(395)).toBe("1 year, 1 month");
  });
});

import { AllocationChart } from "@/components/investments/AllocationChart";
import { PeriodPicker } from "@/components/investments/PeriodPicker";

describe("PeriodPicker", () => {
  it("marks the current period", () => {
    render(<PeriodPicker current="1y" />);
    expect(screen.getByRole("link", { name: "1 year" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "3 years" })).not.toHaveAttribute("aria-current");
  });
});

describe("AllocationChart", () => {
  const cls = (asset_class: string, percent: string) => ({
    asset_class,
    percent,
    value: { amount: "1.00", currency: "INR" },
  });
  it("shows four series then Other classes, with a table alternative", () => {
    render(
      <AllocationChart
        allocation={{
          total: { amount: "100.00", currency: "INR" },
          target: {},
          classes: [
            cls("equity", "40.00"),
            cls("debt", "20.00"),
            cls("gold", "15.00"),
            cls("deposits", "10.00"),
            cls("crypto", "9.00"),
            cls("other", "6.00"),
          ],
        }}
      />,
    );
    expect(screen.getByLabelText(/^Other classes, 15.00 percent/)).toBeInTheDocument();
    expect(screen.getByText("View as table")).toBeInTheDocument();
    expect(screen.getAllByRole("img")).toHaveLength(5);
  });
  it("shows only the classes there are when there are few", () => {
    render(
      <AllocationChart
        allocation={{
          total: { amount: "1.00", currency: "INR" },
          target: {},
          classes: [cls("equity", "100.00")],
        }}
      />,
    );
    expect(screen.queryByText("Other classes")).toBeNull();
  });
});
