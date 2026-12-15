import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { NewPaymentForm } from "@/components/payments/NewPaymentForm";

const bills = [
  { id: "b1", name: "Water", period: "", due: "10 Dec 2026", left: "400.00" },
  { id: "b2", name: "Electricity", period: "", due: "12 Dec 2026", left: "1840.00" },
];

describe("NewPaymentForm", () => {
  it("spreads a total over the oldest bills first and says nothing is stored", async () => {
    const user = userEvent.setup();
    render(<NewPaymentForm accounts={[{ id: "a", name: "Everyday Savings" }]} bills={bills} today="2026-12-14" />);
    await user.type(screen.getByPlaceholderText("Same as the bills"), "1000");
    await user.click(screen.getByRole("button", { name: /Spread the total/ }));
    expect(screen.getByLabelText("Amount for Water ")).toHaveValue("400.00");
    expect(screen.getByLabelText("Amount for Electricity ")).toHaveValue("600.00");
    await user.click(screen.getByRole("button", { name: "Record payment" }));
    expect(screen.getByRole("alert")).toHaveTextContent("not stored yet");
  }, 20000);

  it("says there is nothing to pay when no bill is open", () => {
    render(<NewPaymentForm accounts={[]} bills={[]} today="2026-12-14" />);
    expect(screen.getByText(/No bills are waiting/)).toBeInTheDocument();
  });
});
