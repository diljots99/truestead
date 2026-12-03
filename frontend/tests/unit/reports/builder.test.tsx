import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ReportBuilder } from "@/components/reports/ReportBuilder";
import { ShareUnlock } from "@/components/reports/ShareUnlock";

const fetchMock = vi.fn();
beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

const reply = (status: number, body: unknown) =>
  Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) });

const REPORT = {
  statements: [
    {
      kind: "income_expense",
      title: "Money in and out",
      columns: [{ key: "p", label: "Nov 2026" }],
      sections: [],
      totals: { income: ["100.00"] },
      notes: [],
    },
  ],
  checks: [{ name: "trial_balance_nets", expected: "1.00", actual: "2.00", difference: "1.00", ok: false }],
  stamp: {
    generated_at: "2026-11-30T06:30:00Z",
    data_state: "provisional",
    to_date: false,
    incomplete: false,
    result_hash: "0123456789abcdef",
  },
};

describe("ReportBuilder", () => {
  it("shows a report with its failed check, then exports it to Excel", async () => {
    fetchMock
      .mockReturnValueOnce(reply(200, REPORT))
      .mockReturnValueOnce(reply(202, { status: "succeeded" }));
    render(<ReportBuilder today="2026-11-30" />);
    expect(screen.queryByRole("button", { name: "Export to Excel" })).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("Report"), "cash_flow");
    await userEvent.selectOptions(screen.getByLabelText("Compare"), "monthly");
    await userEvent.click(screen.getByRole("button", { name: "Show report" }));
    expect(await screen.findByText("Some checks failed")).toBeInTheDocument();
    expect(screen.getByText(/Doesn't add up/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Export to Excel" }));
    expect(await screen.findByText(/Saved to your document vault/)).toBeInTheDocument();
    expect(fetchMock.mock.calls[1][1].headers["Idempotency-Key"]).toBeTruthy();
  });
  it("reports problems in words", async () => {
    fetchMock.mockReturnValueOnce(reply(422, { detail: "The period is wrong." }));
    render(<ReportBuilder today="2026-11-30" />);
    await userEvent.click(screen.getByRole("button", { name: "Show report" }));
    expect(await screen.findByText("The period is wrong.")).toBeInTheDocument();
    fetchMock.mockReturnValueOnce(reply(200, { ...REPORT, checks: [] }));
    await userEvent.click(screen.getByRole("button", { name: "Show report" }));
    await screen.findByRole("button", { name: "Export to Excel" });
    fetchMock.mockReturnValueOnce(reply(401, { code: "reauthentication_required" }));
    await userEvent.click(screen.getByRole("button", { name: "Export to Excel" }));
    expect(await screen.findByText(/Confirm it's you first/)).toBeInTheDocument();
    fetchMock.mockReturnValueOnce(reply(500, null));
    await userEvent.click(screen.getByRole("button", { name: "Export to Excel" }));
    expect(await screen.findByText(/Nothing was saved/)).toBeInTheDocument();
  });
});

describe("ReportBuilder dates", () => {
  it("sends the dates you pick", async () => {
    fetchMock.mockReturnValueOnce(reply(200, { ...REPORT, checks: [] }));
    render(<ReportBuilder today="2026-11-30" />);
    const from = screen.getByLabelText("From");
    const to = screen.getByLabelText("To");
    await userEvent.clear(from);
    await userEvent.type(from, "2026-04-01");
    await userEvent.clear(to);
    await userEvent.type(to, "2026-06-30");
    await userEvent.click(screen.getByRole("button", { name: "Show report" }));
    await screen.findByRole("button", { name: "Export to Excel" });
    const body = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(body.period).toMatchObject({ start: "2026-04-01", end: "2026-06-30" });
  });
});

describe("ShareUnlock", () => {
  beforeEach(() => {
    URL.createObjectURL = vi.fn(() => "blob:x");
    URL.revokeObjectURL = vi.fn();
  });
  it("says what went wrong, then gives a one-time download", async () => {
    render(<ShareUnlock token="t/1" />);
    const open = screen.getByRole("button", { name: "Open the report" });
    expect(open).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Password"), "wrong");
    for (const [status, text] of [
      [401, /That password isn't right/],
      [429, /Too many wrong passwords/],
      [404, /This link isn't available/],
    ] as const) {
      fetchMock.mockReturnValueOnce(reply(status, { code: "x" }));
      await userEvent.click(screen.getByRole("button", { name: "Open the report" }));
      expect(await screen.findByText(text)).toBeInTheDocument();
    }
    fetchMock.mockReturnValueOnce(reply(200, { ticket: "tick" }));
    await userEvent.click(screen.getByRole("button", { name: "Open the report" }));
    const button = await screen.findByRole("button", { name: "Download the report" });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/public/share-links/t%2F1/unlock");
    fetchMock.mockReturnValueOnce(
      Promise.resolve({ ok: true, blob: () => Promise.resolve(new Blob(["x"])) }),
    );
    await userEvent.click(button);
    await waitFor(() => expect(URL.revokeObjectURL).toHaveBeenCalled());
    expect(fetchMock.mock.calls.at(-1)?.[1].headers["X-Download-Ticket"]).toBe("tick");
  });
  it("sends you back to the password when the ticket has run out", async () => {
    render(<ShareUnlock token="t" />);
    await userEvent.type(screen.getByLabelText("Password"), "pw");
    fetchMock.mockReturnValueOnce(reply(200, { ticket: "tick" }));
    await userEvent.click(screen.getByRole("button", { name: "Open the report" }));
    fetchMock.mockReturnValueOnce(reply(404, null));
    await userEvent.click(await screen.findByRole("button", { name: "Download the report" }));
    expect(await screen.findByText(/download link has run out/)).toBeInTheDocument();
  });
  it("treats an unreadable answer as an unavailable link", async () => {
    render(<ShareUnlock token="t" />);
    await userEvent.type(screen.getByLabelText("Password"), "pw");
    fetchMock.mockReturnValueOnce(
      Promise.resolve({ ok: false, status: 502, json: () => Promise.reject(new Error("no json")) }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Open the report" }));
    expect(await screen.findByText(/This link isn't available/)).toBeInTheDocument();
  });
});

describe("ReportBuilder with an unreadable answer", () => {
  it("falls back to a plain sentence", async () => {
    fetchMock.mockReturnValueOnce(
      Promise.resolve({ ok: false, status: 502, json: () => Promise.reject(new Error("no json")) }),
    );
    render(<ReportBuilder today="2026-11-30" />);
    await userEvent.click(screen.getByRole("button", { name: "Show report" }));
    expect(await screen.findByText(/Couldn't make the report/)).toBeInTheDocument();
  });
});
