import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CategoryTotals, type CategoryTotalRow } from "@/components/reports/CategoryTotals";

const row = (over: Partial<CategoryTotalRow>): CategoryTotalRow => ({
  category_id: "c",
  name: "Groceries",
  kind: "expense",
  total: { amount: "1200.00", currency: "INR" },
  ...over,
});

describe("CategoryTotals", () => {
  it("empty", () => {
    render(<CategoryTotals rows={[]} />);
    expect(screen.getByText("No spending or income in this period.")).toBeInTheDocument();
  });

  it("groups spending and income, and labels the uncategorised row with a way to fix it", () => {
    render(
      <CategoryTotals
        rows={[
          row({ category_id: "1" }),
          row({
            category_id: "2",
            name: "Uncategorised",
            is_uncategorised: true,
            total: { amount: "300.00", currency: "INR" },
          }),
          row({ category_id: "3", name: "Salary", kind: "income" }),
          row({ category_id: "4", name: "Uncategorised", kind: "income" }),
          row({ category_id: "5", name: "Uncategorised", kind: "income", is_uncategorised: false }),
        ]}
      />,
    );
    expect(screen.getByRole("heading", { name: "Spending" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Income" })).toBeInTheDocument();
    expect(screen.getAllByText(/Uncategorised \(not yet categorised\)/)).toHaveLength(2);
    expect(screen.getAllByRole("link", { name: "Categorise now" })).toHaveLength(2);
    expect(screen.getByText("Groceries")).toBeInTheDocument();
  });

  it("leaves out a group with nothing in it", () => {
    render(<CategoryTotals rows={[row({})]} />);
    expect(screen.queryByRole("heading", { name: "Income" })).toBeNull();
  });
});
