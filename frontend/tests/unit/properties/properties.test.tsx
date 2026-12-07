import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ArrearsAgeing } from "@/components/properties/ArrearsAgeing";
import { bucketWords, inr, occupancyWords, usageWords, yieldWords } from "@/lib/properties";

describe("property wording", () => {
  it("uses plain words", () => {
    expect(usageWords("let_out")).toBe("Let out");
    expect(usageWords("self_occupied")).toBe("You live here");
    expect(bucketWords("over-90")).toBe("More than 90 days late");
    expect(inr("5").currency).toBe("INR");
  });

  it("never shows an unknown yield as zero", () => {
    expect(yieldWords("3.75")).toBe("3.75%");
    expect(yieldWords(null)).toMatch(/^Unknown/);
  });

  it("counts let units", () => {
    expect(occupancyWords(undefined)).toBe("No units yet");
    expect(occupancyWords({ a: "occupied", b: "vacant", c: "notice" })).toBe("2 of 3 let");
  });
});

describe("ArrearsAgeing", () => {
  it("says so when nothing is overdue", () => {
    render(<ArrearsAgeing buckets={{ "0-30": "0", "31-60": "0", "61-90": "0", "over-90": "0" }} />);
    expect(screen.getByText("Nothing overdue.")).toBeTruthy();
  });

  it("shows each bucket with words and Indian grouping", () => {
    render(<ArrearsAgeing buckets={{ "0-30": "25000.00", "31-60": "10000", "61-90": "0", "over-90": "0" }} />);
    expect(screen.getByText("Up to 30 days late")).toBeTruthy();
    expect(screen.getByText("₹25,000.00")).toBeTruthy();
    expect(screen.getByText("₹10,000.00")).toBeTruthy();
  });

  it("treats a missing bucket as zero", () => {
    render(<ArrearsAgeing buckets={{ "0-30": "5" } as never} />);
    expect(screen.getAllByText("₹0.00").length).toBe(3);
  });
});

import { outstanding, rentStatusWords, tenancyStatusWords, ticketStatusWords } from "@/lib/properties";

describe("status wording", () => {
  it("names each state in words", () => {
    expect(rentStatusWords("partly_received")).toBe("Part received");
    expect(rentStatusWords("mystery")).toBe("mystery");
    expect(ticketStatusWords("in_progress")).toBe("In progress");
    expect(tenancyStatusWords("closed")).toBe("Moved out");
  });

  it("computes what is left on a month without going negative", () => {
    expect(outstanding({ amount: "25000.0000", received: "15000" })).toBe("10000.00");
    expect(outstanding({ amount: "100", received: "150" })).toBe("0.00");
  });
});
