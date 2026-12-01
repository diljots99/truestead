import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CoverageMap, CoverageState } from "@/components/accounts/CoverageMap";
import { COVERAGE_LABEL, monthLabel } from "@/lib/coverage";

const STATES = Object.keys(COVERAGE_LABEL);

describe("CoverageMap", () => {
  it("gives every state an icon and its words, never colour alone", () => {
    const months = STATES.map((state, i) => ({ month: `2026-0${i + 1}`, state })) as never;
    const { container } = render(<CoverageMap months={months} label="Coverage" />);
    const list = screen.getByRole("list", { name: "Coverage" });
    const cells = within(list).getAllByRole("listitem");
    expect(cells).toHaveLength(STATES.length);
    cells.forEach((cell, i) => {
      expect(cell).toHaveTextContent(COVERAGE_LABEL[STATES[i]]);
      expect(cell).toHaveTextContent(monthLabel(`2026-0${i + 1}`));
      expect(cell.querySelector("svg[aria-hidden='true']")).not.toBeNull();
    });
    expect(container.querySelectorAll("a")).toHaveLength(0);
  });

  it("lists the days not covered in a partly covered month", () => {
    const months = [
      {
        month: "2026-10",
        state: "partial",
        uncovered_ranges: [
          { from: "2026-10-01", to: "2026-10-14" },
          { from: "2026-10-20", to: "2026-10-20" },
        ],
      },
    ] as never;
    render(<CoverageMap months={months} label="Coverage" />);
    expect(screen.getByText(/Not covered: 1 Oct 2026 to 14 Oct 2026, 20 Oct 2026/)).toBeInTheDocument();
  });

  it("makes gap cells links the keyboard can reach, and leaves the rest as text", () => {
    const months = [
      { month: "2026-07", state: "missing" },
      { month: "2026-08", state: "reconciled" },
    ] as never;
    render(<CoverageMap months={months} label="Coverage" hrefFor={(m) => (m.state === "missing" ? "/accounts/a1" : null)} />);
    const link = screen.getByRole("link", { name: /Jul 2026.*Missing/ });
    expect(link).toHaveAttribute("href", "/accounts/a1");
    expect(screen.queryByRole("link", { name: /Aug 2026/ })).not.toBeInTheDocument();
    expect(screen.getByText("Aug 2026")).toBeInTheDocument();
  });

  it("says so when there are no months and shows an unknown state as its own name", () => {
    const { rerender } = render(<CoverageMap months={[]} label="Coverage" />);
    expect(screen.getByText("No months to show yet.")).toBeInTheDocument();
    rerender(<CoverageMap months={[{ month: "2026-01", state: "mystery" }] as never} label="Coverage" />);
    expect(screen.getByText("mystery")).toBeInTheDocument();
    rerender(<CoverageState state="missing" />);
    expect(screen.getByText("Missing")).toBeInTheDocument();
  });
});
