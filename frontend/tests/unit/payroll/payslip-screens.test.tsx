import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const GET = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { GET: (...a: unknown[]) => GET(...a) },
  csrfToken: () => "token",
}));

// Long forms are typed key by key, which is slow on a busy machine.
vi.setConfig({ testTimeout: 30_000 });

import { PayslipScreen, PayslipsScreen } from "@/components/payroll/PayslipScreens";

const slip = (over: Record<string, unknown> = {}) =>
  ({
    id: "p1",
    period: "2026-11-01",
    employer: "Sample Works",
    gross: "172000.00",
    total_deductions: "27000.00",
    net: "145000.00",
    match_state: "matched",
    matched_entry_id: "e1",
    matched_entry_date: "2026-11-30",
    earnings: { Basic: "86000.00" },
    deductions: { "Income tax": "16480.00" },
    ...over,
  }) as never;
const total = (year: number) => ({ year, slips: 8, gross: "1", total_deductions: "1", net: "1", matched: 8 }) as never;

describe("payslips", () => {
  beforeEach(() => GET.mockReset());

  it("shows the latest months and year by year", () => {
    render(
      <PayslipsScreen
        initial={[slip(), slip({ id: "p2", period: "2026-10-01", match_state: "unmatched", matched_entry_id: null }), slip({ id: "p3", period: "2026-09-01", matched_entry_date: null })]}
        next={null}
        totals={[total(2026), total(2025)]}
      />,
    );
    expect(screen.getByRole("link", { name: /Salary credit found\s*on 30 Nov 2026/ })).toHaveAttribute("href", "/entries/e1");
    expect(screen.getByRole("link", { name: "Open the Nov 2026 payslip" })).toHaveAttribute("href", "/payroll/p1");
    expect(screen.getByText("Not matched")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "All years" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "2025" })).toHaveAttribute("href", "/payroll?year=2025");
    expect(screen.getByRole("columnheader", { name: "Matched to a bank credit" })).toBeInTheDocument();
  });

  it("says when there are none, for all years or one", () => {
    const { rerender } = render(<PayslipsScreen initial={[]} next={null} totals={[]} />);
    expect(screen.getByText(/No payslips yet/)).toBeInTheDocument();
    rerender(<PayslipsScreen initial={[]} next={null} totals={[]} year={2024} />);
    expect(screen.getByText("No payslips for 2024.")).toBeInTheDocument();
  });

  it("loads more, and says when it could not", async () => {
    GET.mockResolvedValueOnce({})
      .mockResolvedValueOnce({ data: { items: [slip({ id: "p2", period: "2026-10-01" })], next: "c2" } })
      .mockResolvedValueOnce({ data: {} });
    render(<PayslipsScreen initial={[slip()]} next="c1" totals={[]} />);
    const more = () => userEvent.click(screen.getByRole("button", { name: "Load more payslips" }));
    await more();
    expect(screen.getByRole("alert")).toHaveTextContent("couldn't load more");
    await more();
    expect(screen.getByRole("link", { name: /Oct 2026/ })).toBeInTheDocument();
    await more();
    expect(screen.queryByRole("button", { name: "Load more payslips" })).not.toBeInTheDocument();
  });
});

describe("a payslip with no month recorded", () => {
  it("still lists it", () => {
    render(<PayslipsScreen initial={[slip({ period: undefined })]} next={null} totals={[]} />);
    expect(screen.getAllByRole("link", { name: /payslip/ })).toHaveLength(2);
  });
});

describe("one payslip", () => {
  it("lists earnings and deductions in one table", () => {
    render(<PayslipScreen slip={slip()} />);
    expect(screen.getByRole("cell", { name: "Earning" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Deduction" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Credited 30 Nov 2026" })).toBeInTheDocument();
  });

  it("handles a slip with no lines and no matched date", () => {
    const { rerender } = render(<PayslipScreen slip={slip({ earnings: {}, deductions: {}, matched_entry_date: null, period: undefined, id: "x" })} />);
    expect(screen.getByText("This payslip has no lines.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See the credit" })).toBeInTheDocument();
    rerender(<PayslipScreen slip={slip({ matched_entry_id: null, match_state: "unmatched" })} />);
    expect(screen.queryByRole("link", { name: /Credited|See the credit/ })).not.toBeInTheDocument();
  });
});

describe("uploading a payslip", () => {
  const send = vi.fn();
  beforeEach(() => {
    GET.mockReset();
    refresh.mockReset();
    send.mockReset();
    vi.stubGlobal("fetch", send);
  });
  afterEach(() => vi.unstubAllGlobals());

  const answer = (ok: boolean, body: unknown) => ({ ok, json: async () => body });
  const choose = () =>
    userEvent.upload(screen.getByLabelText("Payslip file"), new File(["x"], "slip.pdf", { type: "application/pdf" }));

  it("records the slip and shows it", async () => {
    send.mockResolvedValueOnce(answer(true, { state: "posted" })).mockResolvedValueOnce(answer(true, { state: "posted", deduplicated: true }));
    GET.mockResolvedValueOnce({ data: { items: [slip({ period: "2026-12-01" })] } }).mockResolvedValueOnce({});
    render(<PayslipsScreen initial={[]} next={null} totals={[]} />);
    await userEvent.click(screen.getByRole("button", { name: "Upload a payslip" }));
    await choose();
    expect(await screen.findByRole("link", { name: /Dec 2026\s*payslip from/ })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Payslip recorded.");
    expect(send).toHaveBeenCalledWith("/api/v1/payroll/payslips", expect.objectContaining({ method: "POST" }));
    expect(refresh).toHaveBeenCalled();
    await choose();
    expect(await screen.findByText("That payslip was already added.")).toBeInTheDocument();
    send.mockResolvedValueOnce(answer(true, { state: "posted" }));
    GET.mockResolvedValueOnce({ data: {} });
    await choose();
    expect(await screen.findByText(/No payslips yet/)).toBeInTheDocument();
  });

  it("links a slip that needs checking to its import", async () => {
    send.mockResolvedValueOnce(answer(true, { state: "needs_review", import_id: "i1" }));
    render(<PayslipsScreen initial={[]} next={null} totals={[]} />);
    await choose();
    expect(await screen.findByRole("link", { name: "Check it" })).toHaveAttribute("href", "/imports/i1");
  });

  it("says why a file was not accepted", async () => {
    send
      .mockResolvedValueOnce(answer(false, { detail: "Choose a file to upload." }))
      .mockResolvedValueOnce({ ok: false, json: async () => Promise.reject(new Error("not json")) })
      .mockRejectedValueOnce(new Error("offline"));
    render(<PayslipsScreen initial={[]} next={null} totals={[]} />);
    await choose();
    expect(await screen.findByText("Choose a file to upload.")).toBeInTheDocument();
    await choose();
    expect(await screen.findByText("That file was not accepted. Try again.")).toBeInTheDocument();
    await choose();
    expect(await screen.findByText("The connection dropped. Try again.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Payslip file"), { target: { files: [] } });
    expect(send).toHaveBeenCalledTimes(3);
  });
});
