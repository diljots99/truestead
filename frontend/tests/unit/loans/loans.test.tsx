import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { CalculatorForm } from "@/components/loans/CalculatorForm";
import { LoanCard } from "@/components/loans/LoanCard";
import { LtvPanel } from "@/components/loans/LtvPanel";
import { ScheduleTable } from "@/components/loans/ScheduleTable";
import { type LoanView, type LtvView, type ScheduleViewData, loansPost, statusWords } from "@/lib/loans";

const inr = (amount: string) => ({ amount, currency: "INR" });
const loan = (over: Partial<LoanView> = {}): LoanView => ({
  id: "l1",
  financial_account_id: "a1",
  kind: "personal",
  nickname: "Sample personal loan",
  last4: "9876",
  lifecycle: "active",
  outstanding: inr("2295000.00"),
  outstanding_status: "Derived",
  as_of: "2026-11-30",
  next_due: null,
  held_in_someone_elses_name: false,
  ...over,
});

describe("LoanCard", () => {
  it("shows the balance with how sure we are", () => {
    render(
      <ul>
        <LoanCard loan={loan()} />
      </ul>,
    );
    expect(screen.getByRole("link", { name: "Sample personal loan" })).toHaveAttribute("href", "/loans/l1");
    expect(screen.getByText(/Worked out from what you recorded/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Show full number ending 9876" })).toBeInTheDocument();
  });
  it("never shows an unknown balance as zero, and flags someone else's name", () => {
    render(
      <ul>
        <LoanCard
          loan={loan({
            outstanding: null,
            outstanding_status: "Unknown",
            last4: null,
            kind: "odd",
            held_in_someone_elses_name: true,
          })}
        />
      </ul>,
    );
    expect(screen.getByText("Balance unknown")).toBeInTheDocument();
    expect(screen.getByText(/Unknown: not enough is recorded/)).toBeInTheDocument();
    expect(screen.getByText(/Held in someone else's name/)).toBeInTheDocument();
  });
  it("words each status", () => {
    expect(statusWords("Verified")).toMatch(/lender's statement/);
  });
});

describe("ScheduleTable", () => {
  const row = (kind: "fact" | "projection", closing: string | null) => ({
    due_date: "2026-12-05",
    kind,
    emi: inr("32500.00"),
    interest: inr("22950.00"),
    principal: inr("9550.00"),
    closing: closing ? inr(closing) : null,
  });
  it("labels projections and lists the assumptions", () => {
    const data: ScheduleViewData = {
      projection_available: true,
      reason: null,
      assumptions: ["No rate change."],
      rows: [row("fact", null), row("projection", "100.00")],
    };
    render(<ScheduleTable data={data} />);
    expect(screen.getByText("Projection, not a fact")).toBeInTheDocument();
    expect(screen.getByText("No rate change.")).toBeInTheDocument();
    expect(screen.getByText("Paid")).toBeInTheDocument();
    expect(screen.getAllByText("Projection").length).toBeGreaterThan(0);
    expect(screen.getByText("Unknown")).toBeInTheDocument();
  });
  it("says why there is no projection", () => {
    render(
      <ScheduleTable
        data={{
          projection_available: false,
          reason: "The interest rate isn't recorded.",
          assumptions: [],
          rows: [],
        }}
      />,
    );
    expect(screen.getByText("The interest rate isn't recorded.")).toBeInTheDocument();
  });
  it("shows paid rows even when nothing can be projected", () => {
    render(
      <ScheduleTable
        data={{
          projection_available: false,
          reason: "No rate.",
          assumptions: [],
          rows: [row("fact", "5.00")],
        }}
      />,
    );
    expect(screen.getByText("Paid")).toBeInTheDocument();
    expect(screen.queryByText("Projection, not a fact")).toBeNull();
  });
  it("has a default reason", () => {
    render(<ScheduleTable data={{ projection_available: false, reason: null, assumptions: [], rows: [] }} />);
    expect(screen.getByText(/isn't enough recorded/)).toBeInTheDocument();
  });
});

describe("LtvPanel", () => {
  const base: LtvView = {
    ltv_percent: "52.4",
    status: "Derived",
    reason: null,
    warning_percent: "70",
    max_percent: "75",
    warning_trigger_rate: inr("5357.14"),
    limit_trigger_rate: inr("5000.00"),
  };
  it("shows the ratio and the trigger rates", () => {
    render(<LtvPanel ltv={base} />);
    expect(screen.getByText("52.4%")).toBeInTheDocument();
    expect(screen.getByText(/limit of 75%/)).toBeInTheDocument();
  });
  it("omits thresholds it does not have", () => {
    render(
      <LtvPanel ltv={{ ...base, warning_trigger_rate: null, limit_trigger_rate: null, max_percent: null }} />,
    );
    expect(screen.queryByText(/a gram/)).toBeNull();
  });
  it("omits the lender limit when it is not recorded", () => {
    render(<LtvPanel ltv={{ ...base, max_percent: null }} />);
    expect(screen.queryByText(/lender's limit/)).toBeNull();
    render(<LtvPanel ltv={{ ...base, limit_trigger_rate: null }} />);
  });
  it("is Unknown without a rate", () => {
    render(<LtvPanel ltv={{ ...base, ltv_percent: null, status: "Unknown", reason: null }} />);
    expect(screen.getByText(/no gold rate/)).toBeInTheDocument();
    render(
      <LtvPanel ltv={{ ...base, ltv_percent: null, status: "Unknown", reason: "No gold is pledged." }} />,
    );
    expect(screen.getByText("No gold is pledged.")).toBeInTheDocument();
  });
});

describe("loansPost and CalculatorForm", () => {
  it("returns data, or the problem text", async () => {
    const ok = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ a: 1 }) });
    expect(await loansPost("/x", {}, ok as unknown as typeof fetch, "tok")).toEqual({
      data: { a: 1 },
      problem: null,
    });
    const bad = vi.fn().mockResolvedValue({ ok: false, json: async () => ({ detail: "Nope." }) });
    expect((await loansPost("/x", {}, bad as unknown as typeof fetch)).problem).toBe("Nope.");
    const broken = vi.fn().mockResolvedValue({
      ok: false,
      json: async () => {
        throw new Error("x");
      },
    });
    expect((await loansPost("/x", {}, broken as unknown as typeof fetch)).problem).toMatch(
      /Something went wrong/,
    );
  });
  it("shows a result with its label and assumptions, and a problem", async () => {
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          label: "Projection",
          assumptions: ["a"],
          options: [
            { kind: "tenure", months_saved: 3, new_emi: inr("1.00") },
            { kind: "emi", months_saved: 0, new_emi: inr("0.50") },
          ],
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          label: "Estimate. Confirm the exact amount with the lender.",
          assumptions: [],
          total: inr("9.00"),
        }),
      })
      .mockResolvedValueOnce({ ok: false, json: async () => ({ detail: "No rate." }) });
    vi.stubGlobal("fetch", fetcher);
    render(<CalculatorForm loanId="l1" />);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "1000" } });
    fireEvent.click(screen.getByRole("button", { name: /part-payment/ }));
    await waitFor(() => expect(screen.getByText("Projection")).toBeInTheDocument());
    expect(screen.getByText(/Keep the EMI/)).toBeInTheDocument();
    expect(screen.getByText(/Lower the EMI/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /closing the loan/ }));
    await waitFor(() => expect(screen.getByText(/Total to close/)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /part-payment/ }));
    await waitFor(() => expect(screen.getByText("No rate.")).toBeInTheDocument());
    vi.unstubAllGlobals();
  });
});

import { CommitmentPanel } from "@/components/loans/CommitmentPanel";
import { DocumentsTab } from "@/components/loans/DocumentsTab";
import { LoanForm } from "@/components/loans/LoanForm";
import { PaymentsTab } from "@/components/loans/PaymentsTab";
import { RatesTab } from "@/components/loans/RatesTab";
import { RefinanceDialog } from "@/components/loans/RefinanceDialog";
import { SoaReconcilePanel } from "@/components/loans/SoaReconcilePanel";
import type { SoaView } from "@/lib/loans";

const reply = (ok: boolean, body: unknown) => ({ ok, json: async () => body });

describe("PaymentsTab", () => {
  it("lists payments, records one, and shows a problem", async () => {
    const added = {
      id: "r2",
      paid_on: "2026-06-05",
      kind: "emi",
      principal: inr("9.00"),
      interest: inr("1.00"),
      charges: inr("0.00"),
      split_status: "Derived",
    };
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(reply(true, added))
        .mockResolvedValueOnce(reply(false, { detail: "No rate." })),
    );
    render(<PaymentsTab loanId="l1" accountId="a1" initial={[]} />);
    expect(screen.getByText("No payments recorded yet.")).toBeInTheDocument();
    const [date, amount] = screen.getAllByRole("textbox");
    fireEvent.change(date, { target: { value: "2026-06-05" } });
    fireEvent.change(amount, { target: { value: "10" } });
    fireEvent.click(screen.getByRole("button", { name: "Record payment" }));
    await waitFor(() => expect(screen.getByText(/2026-06-05: principal/)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Record payment" }));
    await waitFor(() => expect(screen.getByText("No rate.")).toBeInTheDocument());
    vi.unstubAllGlobals();
  });
});

describe("RatesTab", () => {
  const term = {
    id: "t1",
    effective_from: "2026-04-01",
    rate_kind: "fixed",
    effective_rate: "12.000000",
    emi_amount: inr("100.00"),
    tenure_months_remaining: null,
    change_kind: "initial",
    superseded: false,
  };
  it("shows history without superseded rows and records a change", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(reply(true, { id: "t2" }))
        .mockResolvedValueOnce(reply(false, {})),
    );
    render(
      <RatesTab
        loanId="l1"
        initial={[
          term,
          { ...term, id: "t0", superseded: true },
          { ...term, id: "t3", effective_rate: null, emi_amount: null },
        ]}
      />,
    );
    expect(screen.getAllByText(/From 2026-04-01/)).toHaveLength(2);
    expect(screen.getByText(/rate unknown/)).toBeInTheDocument();
    const [from, rate] = screen.getAllByRole("textbox");
    fireEvent.change(from, { target: { value: "2026-09-01" } });
    fireEvent.change(rate, { target: { value: "13" } });
    fireEvent.click(screen.getByRole("button", { name: "Record rate change" }));
    await waitFor(() => expect(screen.getByText(/From 2026-09-01: 13%/)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Record rate change" }));
    await waitFor(() => expect(screen.getByText(/Something went wrong/)).toBeInTheDocument());
    vi.unstubAllGlobals();
  });
});

describe("SoaReconcilePanel", () => {
  const soa: SoaView = {
    id: "s1",
    state: "imported",
    period_start: "2026-04-01",
    period_end: "2026-05-31",
    opening_principal: inr("10.00"),
    closing_principal: inr("9.00"),
    implied_rate: "13.0000",
    rate_change_flag: true,
    rows: [
      {
        id: "w1",
        row_no: 1,
        row_date: "2026-05-05",
        kind: "emi",
        principal: inr("1.00"),
        interest: inr("1.00"),
      },
    ],
  };
  const matches = {
    results: [
      { id: "m1", row_id: "w1", entry_id: "e1", difference_kind: null },
      { id: "m2", row_id: "w9", entry_id: null, difference_kind: "missing_entry" },
      { id: "m3", row_id: "w1", entry_id: null, difference_kind: "missing_entry" },
      { id: "m4", row_id: "w9", entry_id: "e2", difference_kind: null },
    ],
  };
  it("proposes, lets you untick and confirm, and reports the outcome", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(reply(false, { detail: "Nope." }))
        .mockResolvedValueOnce(reply(true, matches))
        .mockResolvedValueOnce(reply(false, { detail: "Confirm failed." }))
        .mockResolvedValueOnce(reply(true, { reconciled: false }))
        .mockResolvedValueOnce(reply(true, { reconciled: true })),
    );
    render(<SoaReconcilePanel soa={soa} />);
    expect(screen.getByText("The rate may have changed")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Match rows to payments" }));
    await waitFor(() => expect(screen.getByText("Nope.")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Match rows to payments" }));
    await waitFor(() => expect(screen.getByText(/Row 1 matches a payment/)).toBeInTheDocument());
    expect(screen.getByText(/Row \? has no payment recorded/)).toBeInTheDocument();
    const box = screen.getAllByRole("checkbox")[0];
    fireEvent.click(box);
    fireEvent.click(box);
    fireEvent.click(screen.getByRole("button", { name: "Confirm selected" }));
    await waitFor(() => expect(screen.getByText("Confirm failed.")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Confirm selected" }));
    await waitFor(() => expect(screen.getByText(/Some rows still need a decision/)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Confirm selected" }));
    await waitFor(() => expect(screen.getByText(/Reconciled:/)).toBeInTheDocument());
    vi.unstubAllGlobals();
  });
  it("shows a clean statement without a rate warning", () => {
    render(<SoaReconcilePanel soa={{ ...soa, rate_change_flag: false }} />);
    expect(screen.queryByText("The rate may have changed")).toBeNull();
  });
});

describe("CommitmentPanel, DocumentsTab", () => {
  it("words progress and the suggestion", () => {
    render(
      <CommitmentPanel
        guidance={{ suggested_instalment: inr("5000.00"), label: "Suggestion", progress: "behind" }}
      />,
    );
    expect(screen.getByText(/behind the date/)).toBeInTheDocument();
    expect(screen.getByText(/Suggestion: about/)).toBeInTheDocument();
    render(
      <CommitmentPanel
        guidance={{ suggested_instalment: null, label: "Suggestion", progress: "no_target" }}
      />,
    );
    expect(screen.getByText("No date has been agreed.")).toBeInTheDocument();
  });
  it("shows tax figures, and flags a certificate that differs", () => {
    const base = {
      financial_year: "2026-27",
      interest_paid: inr("10.00"),
      principal_repaid: inr("5.00"),
      purpose: null,
      certificate_interest: null,
      difference_interest: null,
      flagged: false,
    };
    render(<DocumentsTab tax={base} />);
    expect(screen.getByText(/No interest certificate/)).toBeInTheDocument();
    render(
      <DocumentsTab
        tax={{ ...base, certificate_interest: inr("12.00"), difference_interest: inr("2.00"), flagged: true }}
      />,
    );
    expect(screen.getByText("The certificate differs from your records")).toBeInTheDocument();
    render(<DocumentsTab tax={{ ...base, certificate_interest: inr("10.00"), flagged: true }} />);
  });
});

describe("RefinanceDialog and LoanForm", () => {
  it("links a new loan, or shows the problem", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(reply(false, { detail: "Closed." }))
        .mockResolvedValueOnce(reply(true, { new_loan_id: "n1" })),
    );
    render(<RefinanceDialog loanId="l1" />);
    const [name, on, rate] = screen.getAllByRole("textbox");
    fireEvent.change(name, { target: { value: "New" } });
    fireEvent.change(on, { target: { value: "2026-12-01" } });
    fireEvent.change(rate, { target: { value: "9" } });
    fireEvent.click(screen.getByRole("button", { name: "Link the new loan" }));
    await waitFor(() => expect(screen.getByText("Closed.")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Link the new loan" }));
    await waitFor(() => expect(screen.getByText("The new loan is linked to this one.")).toBeInTheDocument());
    vi.unstubAllGlobals();
  });
  it("walks three steps and adds the loan; blank outstanding stays unknown", async () => {
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(reply(false, { detail: "Bad date." }))
      .mockResolvedValueOnce(reply(true, { id: "x" }));
    vi.stubGlobal("fetch", fetcher);
    render(<LoanForm ownerPersonId="p1" />);
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText(/Give the loan a name/)).toBeInTheDocument();
    const [name, lender] = screen.getAllByRole("textbox");
    fireEvent.change(name, { target: { value: "Home" } });
    fireEvent.change(lender, { target: { value: "HDFC" } });
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "home" } });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText("Step 2 of 3")).toBeInTheDocument();
    const [rate, emi] = screen.getAllByRole("textbox");
    fireEvent.change(rate, { target: { value: "8.5" } });
    fireEvent.change(emi, { target: { value: "32500" } });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.click(screen.getByRole("button", { name: "Add the loan" }));
    await waitFor(() => expect(screen.getByText("Bad date.")).toBeInTheDocument());
    const [outstanding, asOf] = screen.getAllByRole("textbox");
    fireEvent.change(outstanding, { target: { value: "3240000" } });
    fireEvent.change(asOf, { target: { value: "2026-12-01" } });
    fireEvent.click(screen.getByRole("button", { name: "Add the loan" }));
    await waitFor(() => expect(screen.getByText("Loan added.")).toBeInTheDocument());
    expect(JSON.parse(fetcher.mock.calls[1][1].body).opening_outstanding).toBe("3240000");
    vi.unstubAllGlobals();
  });
  it("sends a rate without an EMI as null", async () => {
    const fetcher = vi.fn().mockResolvedValue(reply(true, { id: "x" }));
    vi.stubGlobal("fetch", fetcher);
    render(<LoanForm ownerPersonId="p1" />);
    fireEvent.change(screen.getAllByRole("textbox")[0], { target: { value: "Car" } });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.change(screen.getAllByRole("textbox")[0], { target: { value: "9" } });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.click(screen.getByRole("button", { name: "Add the loan" }));
    await waitFor(() => expect(fetcher).toHaveBeenCalled());
    expect(JSON.parse(fetcher.mock.calls[0][1].body).terms.emi_amount).toBeNull();
    vi.unstubAllGlobals();
  });
  it("sends no terms and no outstanding when they are left blank", async () => {
    const fetcher = vi.fn().mockResolvedValue(reply(true, { id: "x" }));
    vi.stubGlobal("fetch", fetcher);
    render(<LoanForm ownerPersonId="p1" />);
    fireEvent.change(screen.getAllByRole("textbox")[0], { target: { value: "Friend" } });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.click(screen.getByRole("button", { name: "Add the loan" }));
    await waitFor(() => expect(fetcher).toHaveBeenCalled());
    const sent = JSON.parse(fetcher.mock.calls[0][1].body);
    expect(sent.terms).toBeUndefined();
    expect(sent.opening_outstanding).toBeNull();
    vi.unstubAllGlobals();
  });
});
