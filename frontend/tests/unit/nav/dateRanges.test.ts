import { describe, expect, it } from "vitest";

import { presetRange } from "@/lib/dateRanges";

describe("presetRange", () => {
  it("this and last month", () => {
    expect(presetRange("this-month", "2026-12-15")).toEqual({ from: "2026-12-01", to: "2026-12-31" });
    expect(presetRange("last-month", "2026-01-10")).toEqual({ from: "2025-12-01", to: "2025-12-31" });
    expect(presetRange("last-month", "2024-03-10")).toEqual({ from: "2024-02-01", to: "2024-02-29" });
  });
  it("quarter and financial year (April to March)", () => {
    expect(presetRange("this-quarter", "2026-05-02")).toEqual({ from: "2026-04-01", to: "2026-06-30" });
    expect(presetRange("this-fy", "2026-02-02")).toEqual({ from: "2025-04-01", to: "2026-03-31" });
    expect(presetRange("this-fy", "2026-12-15")).toEqual({ from: "2026-04-01", to: "2027-03-31" });
  });
  it("last 12 months", () => {
    expect(presetRange("last-12-months", "2026-12-15")).toEqual({ from: "2025-12-16", to: "2026-12-15" });
  });
});
