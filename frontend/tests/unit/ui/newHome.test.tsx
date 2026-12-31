import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { NewHomeSummary } from "@/components/networth/NewHomeSummary";
import { ActionList } from "@/components/ui/Page";

import { dashboard } from "../networth/fixtures";

describe("NewHomeSummary", () => {
  it("shows the four figures, what needs you and the month so far", () => {
    render(<NewHomeSummary data={dashboard()} waiting={{ uncategorised: 13, transfers: 2 }} attention={{ rentOverdue: null, appliances: null, vehicles: null }} />);
    for (const name of [
      "What you own (assets)",
      "What you owe (liabilities)",
      "Net worth (equity)",
      "Cash you can use",
      "Needs you",
      "This month so far",
    ]) {
      expect(screen.getByRole("region", { name })).toBeInTheDocument();
    }
    expect(screen.getByText("13 transactions need a category")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Check" })).toHaveAttribute("href", "/transfers");
  });

  it("says all caught up when nothing waits", () => {
    render(<NewHomeSummary data={dashboard()} waiting={{ uncategorised: 0, transfers: 0 }} attention={{ rentOverdue: null, appliances: 0, vehicles: 0 }} />);
    expect(screen.queryByText(/need a category/)).toBeNull();
  });
});

describe("ActionList", () => {
  it("says so when empty", () => {
    render(<ActionList rows={[]} emptyText="All caught up" />);
    expect(screen.getByText("All caught up")).toBeInTheDocument();
  });
});
