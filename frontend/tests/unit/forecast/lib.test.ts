import { describe, expect, it } from "vitest";

import { flagWords, freshnessWords, horizonWords, moneyText, percentWords, rangeText } from "@/lib/forecast";

import { inr, provenance, range } from "./fixtures";

describe("forecast words", () => {
  it("names the horizons and flags, and passes unknown keys through", () => {
    expect(horizonWords("m6")).toBe("In 6 months");
    expect(horizonWords("x")).toBe("x");
    expect(flagWords("below_minimum")).toBe("Below your minimum");
    expect(flagWords("other")).toBe("other");
  });

  it("writes money and ranges exactly, in Indian grouping", () => {
    expect(moneyText(inr("123456.5"))).toBe("₹1,23,456.50");
    expect(rangeText(range("100000", "90000", "110000"))).toBe(
      "₹1,00,000.00, somewhere from ₹90,000.00 to ₹1,10,000.00",
    );
  });

  it("says how fresh the figures are, and when the last attempt failed", () => {
    expect(freshnessWords(provenance())).toBe("Worked out from your records of 30 Nov 2026.");
    expect(freshnessWords(provenance({ status: "stale" }))).toContain("A newer attempt failed");
  });

  it("writes a share as a percentage", () => {
    expect(percentWords("0.8333")).toBe("83%");
  });
});
