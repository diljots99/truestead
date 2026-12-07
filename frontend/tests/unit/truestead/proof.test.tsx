import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { Freshness, daysBetween } from "@/components/truestead/Freshness";
import { FactStatusHistory } from "@/components/truestead/FactStatusHistory";

describe("Freshness", () => {
  it("counts days exactly", () => {
    expect(daysBetween("2026-11-30", "2026-12-05")).toBe(5);
  });

  it("shows the as-of date and nothing alarming when recent", () => {
    render(<Freshness asOf="2026-11-30" today="2026-12-05" />);
    expect(screen.getByText("As of 30 Nov 2026")).toBeInTheDocument();
    expect(screen.queryByText(/out of date/)).not.toBeInTheDocument();
  });

  it("is not stale at exactly 35 days but is at 36", () => {
    const { rerender } = render(<Freshness asOf="2026-11-01" today="2026-12-06" />);
    expect(screen.queryByText(/out of date/)).not.toBeInTheDocument();
    rerender(<Freshness asOf="2026-11-01" today="2026-12-07" />);
    expect(screen.getByText(/36 days old, may be out of date/)).toBeInTheDocument();
  });

  it("says so when nothing has been checked", () => {
    render(<Freshness asOf={null} today="2026-12-05" />);
    expect(screen.getByText(/no checked statement/)).toBeInTheDocument();
  });
});

describe("FactStatusHistory", () => {
  it("is the plain badge without history", () => {
    render(<FactStatusHistory status="Verified" />);
    expect(screen.getByText("Verified")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("opens a dated history from the badge", async () => {
    render(
      <FactStatusHistory
        status="Verified"
        history={[
          { status: "Inferred", on: "2026-11-02" },
          { status: "Verified", on: "2026-11-30", note: "Matched to the November statement" },
        ]}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Verified: show status history" }));
    expect(await screen.findByText("Matched to the November statement")).toBeInTheDocument();
    expect(screen.getByText(/2 Nov 2026/)).toBeInTheDocument();
  });

  it("labels a missing status as Draft", () => {
    render(<FactStatusHistory status={null} history={[{ status: "Inferred", on: "2026-11-02" }]} />);
    expect(screen.getByRole("button", { name: "Draft: show status history" })).toBeInTheDocument();
  });
});
