import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const GET = vi.fn();
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { GET: (...a: unknown[]) => GET(...a) },
}));

import { PayslipTable } from "@/components/payroll/PayslipTable";
import { displayMonth, inr, lines, matchWords, type Payslip } from "@/lib/payroll";

function slip(over: Partial<Payslip> = {}): Payslip {
  return {
    id: "p1",
    employer: "Test Employer Pvt Ltd",
    period: "2025-03-01",
    gross: "100000.00",
    total_deductions: "20000.00",
    net: "80000.00",
    match_state: "matched",
    matched_entry_id: "e1",
    matched_entry_date: "2025-03-31",
    ...over,
  };
}

beforeEach(() => GET.mockReset());

describe("payroll words", () => {
  it("names the month, the match state and the slip lines", () => {
    expect(displayMonth("2025-03-01")).toBe("Mar 2025");
    expect(matchWords("matched").label).toBe("Matched");
    expect(matchWords("ambiguous").tone).toBe("warning");
    const none = matchWords("unmatched");
    expect(none).toMatchObject({ label: "Not matched", tone: "neutral" });
    expect(none.meaning).toMatch(/Load the bank statement/);
    expect(matchWords(undefined).label).toBe("Not matched");
    expect(lines({ Basic: "60000.00", TDS: "1.00" })).toEqual([
      { label: "Basic", amount: "60000.00" },
      { label: "TDS", amount: "1.00" },
    ]);
    expect(lines(undefined)).toEqual([]);
    expect(inr("5.00")).toEqual({ amount: "5.00", currency: "INR" });
    expect(inr(undefined).amount).toBe("0");
  });
});

describe("PayslipTable", () => {
  it("shows matched and not matched slips without treating either as an error", () => {
    render(
      <PayslipTable
        initial={[
          slip(),
          slip({
            id: "p2",
            period: "2025-02-01",
            match_state: "unmatched",
            matched_entry_id: null,
            matched_entry_date: null,
          }),
          slip({
            id: "p3",
            period: "2025-01-01",
            match_state: "ambiguous",
            matched_entry_id: "e3",
            matched_entry_date: null,
          }),
        ]}
        next={null}
      />,
    );
    expect(screen.getByRole("table", { name: "Payslips, newest first" })).toBeInTheDocument();
    expect(screen.getByText("Matched")).toBeInTheDocument();
    expect(screen.getByText("Not matched")).toBeInTheDocument();
    expect(screen.getByText("Several possible credits")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Credited 31 Mar 2025" })).toHaveAttribute("href", "/entries/e1");
    expect(screen.getByRole("link", { name: "See the credit" })).toHaveAttribute("href", "/entries/e3");
    expect(screen.getByRole("link", { name: "See Feb 2025 payslip" })).toHaveAttribute("href", "/payroll/p2");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("button", { name: "Load more payslips" })).toBeNull();
  });

  it("says so when there are none, naming the year when one is picked", () => {
    const { unmount } = render(<PayslipTable initial={[]} next={null} />);
    expect(screen.getByText("No payslips yet")).toBeInTheDocument();
    unmount();
    render(<PayslipTable initial={[]} next={null} year={2024} />);
    expect(screen.getByText("No payslips for 2024")).toBeInTheDocument();
  });

  it("loads more, keeps the button on failure and stops at the last page", async () => {
    const user = userEvent.setup();
    render(<PayslipTable initial={[slip()]} next="1" year={2025} />);
    GET.mockRejectedValueOnce(new Error("offline"));
    await user.click(screen.getByRole("button", { name: "Load more payslips" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("couldn't load more payslips");
    GET.mockResolvedValueOnce({ data: undefined });
    await user.click(screen.getByRole("button", { name: "Load more payslips" }));
    await waitFor(() => expect(GET).toHaveBeenCalledTimes(2));
    GET.mockResolvedValueOnce({ data: { items: [slip({ id: "p9", period: "2024-12-01" })], next: null } });
    await user.click(screen.getByRole("button", { name: "Load more payslips" }));
    expect(await screen.findByRole("link", { name: "See Dec 2024 payslip" })).toBeInTheDocument();
    expect(GET).toHaveBeenLastCalledWith("/payroll/payslips", {
      params: { query: { year: 2025, order: "newest", cursor: "1", page_size: 50 } },
    });
    expect(screen.queryByRole("button", { name: "Load more payslips" })).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("copes with a page that has no items list", async () => {
    const user = userEvent.setup();
    render(<PayslipTable initial={[slip({ period: undefined, employer: undefined })]} next="1" />);
    GET.mockResolvedValueOnce({ data: {} });
    await user.click(screen.getByRole("button", { name: "Load more payslips" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Load more payslips" })).toBeNull());
  });
});
