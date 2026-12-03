import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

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
