import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { CheckBadge } from "@/components/reports/CheckBadge";
import { ReportStamp } from "@/components/reports/ReportStamp";
import { StatementTable } from "@/components/reports/StatementTable";
import {
  type ReportCheck,
  type Statement,
  buildParams,
  cellMoney,
  failedChecks,
  monthRange,
  stampSummary,
} from "@/lib/reports";

const statement: Statement = {
  kind: "income_expense",
  title: "Money in and out",
  columns: [{ key: "p", label: "Nov 2026" }],
  sections: [
    {
      key: "income",
      label: "Income",
      subtotal: ["100000.00"],
      lines: [
        {
          key: "a",
          label: "Salary",
          level: 0,
          values: ["100000.00"],
          status: "derived",
          held_by_other: false,
          note: null,
          drill: { kind: "entries" },
        },
        {
          key: "b",
          label: "Gift",
          level: 5,
          values: [null],
          status: "unknown",
          held_by_other: true,
          note: "Not recorded",
          drill: null,
        },
      ],
    },
  ],
  totals: { net_savings: ["100000.00"] },
  notes: [
    { code: "x", severity: "warning", text: "Some amounts need a category." },
    { code: "y", severity: "info", text: "Figures start on 1 Apr." },
  ],
};

describe("report helpers", () => {
  it("turns cells into money and leaves unknown as null", () => {
    expect(cellMoney("12.50")).toEqual({ amount: "12.50", currency: "INR" });
    expect(cellMoney(null)).toBeNull();
    expect(cellMoney(undefined)).toBeNull();
  });
  it("finds failed checks and describes the stamp in words", () => {
    const checks: ReportCheck[] = [
      { name: "a", expected: "1.00", actual: "1.00", difference: "0.00", ok: true },
      { name: "b", expected: "1.00", actual: "2.00", difference: "1.00", ok: false },
    ];
    expect(failedChecks({ checks })).toHaveLength(1);
    const base = {
      generated_at: "2026-11-30T06:30:00Z",
      result_hash: "abcdef0123456789",
      to_date: false,
      incomplete: false,
    };
    expect(stampSummary({ ...base, data_state: "final" })).toBe("Final: every month is locked");
    expect(stampSummary({ ...base, data_state: "provisional", to_date: true, incomplete: true })).toBe(
      "Provisional: months may still change · up to today · some figures are unknown",
    );
  });
  it("builds request params and month ranges", () => {
    expect(buildParams("cash_flow", "2026-11-01", "2026-11-30", "legal").period).toEqual({
      kind: "custom",
      start: "2026-11-01",
      end: "2026-11-30",
    });
    expect(monthRange("2026-02-10")).toEqual({ start: "2026-02-01", end: "2026-02-28" });
  });
});

describe("report components", () => {
  it("shows the statement with unknown values, notes and a drill-down button", async () => {
    const onDrill = vi.fn();
    render(<StatementTable statement={statement} onDrill={onDrill} />);
    expect(screen.getByRole("heading", { name: "Money in and out" })).toBeInTheDocument();
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.getByText(/held by someone else/)).toBeInTheDocument();
    expect(screen.getByText("Net savings")).toBeInTheDocument();
    expect(screen.getByText(/Check this: Some amounts need a category/)).toBeInTheDocument();
    expect(screen.getByText(/Note: Figures start/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Salary" }));
    expect(onDrill).toHaveBeenCalledWith({ kind: "entries" });
  });
  it("renders a statement without drill-down handlers or notes", () => {
    render(<StatementTable statement={{ ...statement, notes: [] }} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText("Salary")).toBeInTheDocument();
  });
  it("says what failed in a check, and plainly passes the rest", () => {
    render(
      <ul>
        <CheckBadge
          check={{
            name: "net_worth_equation",
            expected: "1.00",
            actual: "2.00",
            difference: "1.00",
            ok: false,
          }}
        />
        <CheckBadge
          check={{ name: "cash_flow_ties", expected: "1.00", actual: "1.00", difference: "0.00", ok: true }}
        />
      </ul>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Doesn't add up: net worth equation");
    expect(screen.getByText("Passed: cash flow ties")).toBeInTheDocument();
  });
  it("shows the stamp with a short fingerprint", () => {
    render(
      <ReportStamp
        stamp={{
          generated_at: "2026-11-30T06:30:00Z",
          data_state: "final",
          to_date: false,
          incomplete: false,
          result_hash: "0123456789abcdefff",
        }}
      />,
    );
    expect(screen.getByText(/30 Nov 2026/)).toBeInTheDocument();
    expect(screen.getByText("0123456789ab")).toBeInTheDocument();
  });
});
