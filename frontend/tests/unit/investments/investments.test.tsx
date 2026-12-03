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
      <HoldingValueCell
        holding={{ ...base, value: null, unvalued: true, value_note: "No price yet." }}
      />,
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
