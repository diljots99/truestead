import type { components } from "@/lib/api/schema";

export type Payslip = components["schemas"]["Payslip"];
export type PayslipYearTotal = components["schemas"]["PayslipYearTotal"];

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2025-03-01" as "Mar 2025": a payslip is for a month, not a day. */
export function displayMonth(period: string): string {
  const [year, month] = period.split("-").map(Number);
  return `${MONTHS[month - 1]} ${year}`;
}

export interface MatchWords {
  label: string;
  tone: "success" | "neutral" | "warning";
  /** What this means, in plain words. */
  meaning: string;
}

/**
 * Whether the net pay was found as a bank credit. "Not matched" is ordinary data (the credit may
 * be in a statement that is not loaded, or the amount differs), so it is never shown as an error.
 */
export function matchWords(state: string | undefined): MatchWords {
  if (state === "matched") {
    return {
      label: "Matched",
      tone: "success",
      meaning: "The net pay was found as a credit in your bank account.",
    };
  }
  if (state === "ambiguous") {
    return {
      label: "Several possible credits",
      tone: "warning",
      meaning: "More than one bank credit has exactly this amount around month end, so none was picked.",
    };
  }
  return {
    label: "Not matched",
    tone: "neutral",
    meaning:
      "No bank credit of exactly this net pay was found. Load the bank statement for that month, then match again.",
  };
}

/** Label and amount pairs of a slip, in the order the slip printed them. */
export function lines(values: Record<string, string> | undefined): { label: string; amount: string }[] {
  return Object.entries(values ?? {}).map(([label, amount]) => ({ label, amount }));
}

export const inr = (amount: string | undefined) => ({ amount: amount ?? "0", currency: "INR" });
