import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Money } from "@/components/Money";
import { formatMoney, groupIndian, parseAmountInput } from "@/lib/format/money";

describe("formatMoney", () => {
  it("uses Indian grouping, the rupee sign and two decimals", () => {
    expect(formatMoney({ amount: "12345678.9", currency: "INR" }).text).toBe("₹1,23,45,678.90");
    expect(groupIndian("999")).toBe("999");
    expect(groupIndian("1000")).toBe("1,000");
  });

  it("uses the true minus sign and says it in words", () => {
    const f = formatMoney({ amount: "-450", currency: "INR" });
    expect(f.text).toBe("−₹450.00");
    expect(f.spoken).toBe("minus 450.00 rupees");
    expect(f.sign).toBe("negative");
  });

  it("marks money in with a plus only when asked", () => {
    expect(formatMoney({ amount: "500", currency: "INR" }, { signed: true }).text).toBe("+₹500.00");
    expect(formatMoney({ amount: "500", currency: "INR" }, { signed: true }).spoken).toBe(
      "plus 500.00 rupees",
    );
    expect(formatMoney({ amount: "0", currency: "INR" }, { signed: true })).toMatchObject({
      text: "₹0.00",
      sign: "zero",
    });
  });

  it("handles other currencies and scales, rounding half-up exactly", () => {
    expect(formatMoney({ amount: "10.5", currency: "JPY" }).text).toBe("JPY 11");
    expect(formatMoney({ amount: "1.005", currency: "USD" }).text).toBe("$1.01");
    expect(formatMoney({ amount: "2", currency: "AED" }).spoken).toBe("2.00 AED");
  });
});

describe("parseAmountInput", () => {
  it("accepts digits, commas and two decimals", () => {
    expect(parseAmountInput("1,23,456.78")).toBe("123456.78");
    expect(parseAmountInput(" ₹450 ")).toBe("450.00");
  });
  it("rejects anything else", () => {
    for (const bad of ["1.5 lakh", "1.234", "-5", "", "abc"]) expect(parseAmountInput(bad)).toBeNull();
  });
});

describe("<Money>", () => {
  it("shows Unknown instead of zero", () => {
    render(<Money value={null} />);
    expect(screen.getByText("Unknown")).toHaveClass("text-money-unknown");
  });
  it("shows money in with a plus and the inflow token", () => {
    const { container } = render(<Money value={{ amount: "500.00", currency: "INR" }} flow="in" />);
    expect(container.firstChild).toHaveClass("text-money-inflow");
    expect(screen.getByText("+₹500.00")).toBeInTheDocument();
  });
  it("shows money out with a minus in normal text colour", () => {
    render(<Money value={{ amount: "450.00", currency: "INR" }} flow="out" />);
    expect(screen.getByText("−₹450.00")).toBeInTheDocument();
    expect(screen.getByText("minus 450.00 rupees")).toHaveClass("sr-only");
  });
  it("keeps an already-negative amount as is", () => {
    render(<Money value={{ amount: "-1", currency: "INR" }} flow="out" />);
    expect(screen.getByText("−₹1.00")).toBeInTheDocument();
  });
});
