import { describe, expect, it } from "vitest";

import {
  causeWords,
  dashboardQuery,
  dateWords,
  monthWords,
  plot,
  rateWords,
  reasonWords,
  runs,
  trackedWords,
} from "@/lib/networth";

import { pt } from "./fixtures";

describe("words", () => {
  it("writes dates the brand way", () => {
    expect(dateWords("2026-11-30")).toBe("30 Nov 2026");
    expect(monthWords("2026-01")).toBe("Jan 2026");
  });

  it("writes a rate as a percentage and null as not applicable", () => {
    expect(rateWords("0.2500")).toBe("25%");
    expect(rateWords("0.1250")).toBe("13%");
    expect(rateWords(null)).toBe("Not applicable");
  });

  it("prefers the server's message, then a known reason, then a fallback", () => {
    expect(reasonWords("x", "Custom")).toBe("Custom");
    expect(reasonWords("no_exchange_rate", "")).toBe("No exchange rate for this date");
    expect(reasonWords("mystery", "")).toBe("Not known yet");
  });

  it("names causes and kinds in plain words", () => {
    expect(causeWords("not_explained")).toBe("Not explained yet");
    expect(causeWords("odd_cause")).toBe("odd cause");
    expect(trackedWords("card")).toBe("Credit cards");
    expect(trackedWords("gold_loan")).toBe("Gold loan");
  });
});

describe("dashboardQuery", () => {
  it("keeps only what was chosen and leaves out the household", () => {
    expect(dashboardQuery({ scope: "household", basis: "", as_of: "" })).toBe("");
    expect(dashboardQuery({ scope: "p1", basis: "legal", as_of: "2026-11-30" })).toBe(
      "?scope=p1&basis=legal&as_of=2026-11-30",
    );
    expect(dashboardQuery({})).toBe("");
  });
});

describe("plot", () => {
  it("places points left to right, higher values higher up", () => {
    const out = plot([pt("2026-09-30", "100"), pt("2026-10-31", "300")], 100, 100, 0);
    expect(out[0]).toMatchObject({ x: 0, y: 100 });
    expect(out[1]).toMatchObject({ x: 100, y: 0 });
  });

  it("centres a single point and a flat line", () => {
    expect(plot([pt("2026-09-30", "5")], 100, 100)[0]).toMatchObject({ x: 50, y: 50 });
    expect(plot([pt("a", "5"), pt("b", "5")], 100, 100)[1].y).toBe(50);
  });

  it("leaves a gap, not zero, where there is no net worth", () => {
    const out = plot([pt("a", "1"), pt("b", null), pt("c", "2"), pt("d", "3")], 100, 100);
    expect(out[1].y).toBeNull();
    expect(runs(out).map((r) => r.length)).toEqual([1, 2]);
  });

  it("copes with nothing known at all", () => {
    expect(runs(plot([pt("a", null)], 100, 100))).toEqual([]);
  });
});
