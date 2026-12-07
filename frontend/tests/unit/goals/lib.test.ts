import { describe, expect, it } from "vitest";

import {
  barWidth,
  basisWords,
  monthWords,
  percentFromRate,
  percentWords,
  rateFromPercent,
  runWords,
  standingWords,
  unknownWords,
} from "@/lib/goals";

describe("goal wording", () => {
  it("names every standing and says which are estimates", () => {
    expect(standingWords("ahead")).toBe("Ahead of plan");
    expect(standingWords("none")).toBe("No target date");
    expect(standingWords("overdue")).toBe("Past its target date");
  });

  it("words the basis of an estimate, passing unknown ones through", () => {
    expect(basisWords("planned")).toBe("At the amount you planned");
    expect(basisWords("odd")).toBe("odd");
  });

  it("never writes a bare zero for a missing target", () => {
    expect(percentWords(null)).toBe("No target amount yet");
    expect(percentWords("30.0")).toBe("30.0% of the target");
  });

  it("keeps the bar between 0 and 100", () => {
    expect([null, "-5", "30", "250"].map(barWidth)).toEqual([0, 0, 30, 100]);
  });

  it("words unknown reasons, with a fallback", () => {
    expect(unknownWords("no_balance")).toMatch(/No balance/);
    expect(unknownWords("weird")).toMatch(/can't work out/);
    expect(unknownWords(null)).toMatch(/can't work out/);
  });

  it("writes months and runs in plain words", () => {
    expect(monthWords("2028-03")).toBe("Mar 2028");
    const base = { projectable: true, reason: null, completion_month: "2028-03", months_from_now: 3, monthly_contribution: null };
    expect(runWords(base)).toBe("Reached around Mar 2028.");
    expect(runWords({ ...base, completion_month: null })).toBe("Reached.");
    expect(runWords({ ...base, projectable: false, reason: "beyond_50_years" })).toMatch(/50 years/);
    expect(runWords({ ...base, projectable: false, reason: "other" })).toBe("Can't be estimated.");
    expect(runWords({ ...base, projectable: false, reason: null })).toBe("Can't be estimated.");
  });

  it("converts percent and rate exactly", () => {
    expect(rateFromPercent("7.5")).toBe("0.075");
    expect(rateFromPercent(" 6% ")).toBe("0.06");
    expect(rateFromPercent("-2")).toBe("-0.02");
    expect(rateFromPercent("abc")).toBeNull();
    expect(percentFromRate("0.075")).toBe("7.5%");
    expect(percentFromRate("0.10")).toBe("10%");
  });
});
