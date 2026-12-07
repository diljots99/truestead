import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AccountMatchRow } from "@/components/credit/AccountMatchRow";
import { CreditNav } from "@/components/credit/CreditNav";
import { FlagList } from "@/components/credit/FlagList";
import { MatchBadge } from "@/components/credit/MatchBadge";
import { ScoreHistoryChart } from "@/components/credit/ScoreHistoryChart";
import { SuggestionCard } from "@/components/credit/SuggestionCard";
import {
  bureauLabel,
  chartPoints,
  flagLabel,
  matchLabel,
  matchTone,
  scaleText,
  scoreText,
  type AccountRow,
  type FlagRow,
  type HistorySeries,
  type Score,
  type SuggestionRow,
} from "@/lib/credit";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  refresh.mockClear();
});

const scored: Score = { status: "scored", value: 742, scale_min: 300, scale_max: 900 };
const none: Score = {
  status: "no_score_insufficient_history",
  value: null,
  scale_min: null,
  scale_max: null,
};

describe("credit lib", () => {
  it("labels bureaus, flags and matches in plain words", () => {
    expect(bureauLabel("cibil")).toBe("CIBIL");
    expect(bureauLabel("other")).toBe("other");
    expect(bureauLabel(null)).toBe("Unknown bureau");
    expect(flagLabel("late_payment")).toBe("A late payment");
    expect(flagLabel("some_new_kind")).toBe("some new kind");
    expect(matchLabel("matched")).toBe("Matches your records");
    expect(matchLabel("weird")).toBe("weird");
  });

  it("picks a tone for each match state", () => {
    expect(["matched", "possible_match", "unknown", "not_applicable"].map(matchTone)).toEqual([
      "success",
      "warning",
      "danger",
      "info",
    ]);
  });

  it("writes scores and scales, and never invents a score", () => {
    expect(scoreText(scored)).toBe("742");
    expect(scoreText(none)).toBe("No score yet");
    expect(scoreText({ ...scored, value: null })).toBe("No score yet");
    expect(scaleText(scored)).toBe("out of 300 to 900");
    expect(scaleText(none)).toBe("");
  });

  it("places points on the bureau's own scale", () => {
    const series: HistorySeries = {
      member_id: "m",
      bureau: "cibil",
      scale_min: 300,
      scale_max: 900,
      refresh_overdue: false,
      latest_report_age_days: 10,
      points: [
        { report_id: "a", report_date: "2026-01-01", score: scored },
        { report_id: "b", report_date: "2026-02-01", score: none },
        { report_id: "c", report_date: "2026-03-01", score: { ...scored, value: 900 } },
      ],
    };
    const pts = chartPoints(series, 100, 100);
    expect(pts).toHaveLength(2);
    expect(pts[0].x).toBe(0);
    expect(pts[1]).toMatchObject({ x: 100, y: 0 });
    expect(chartPoints({ ...series, points: [series.points[0]] }, 100, 100)[0].x).toBe(50);
    expect(chartPoints({ ...series, scale_max: 300, points: [series.points[0]] }, 100, 100)).toHaveLength(1);
  });
});

describe("credit components", () => {
  it("links to every credit page", () => {
    render(<CreditNav />);
    expect(screen.getAllByRole("link")).toHaveLength(7);
  });

  it("shows a match as words", () => {
    render(<MatchBadge state="unknown" />);
    expect(screen.getByText("Not in your records")).toBeInTheDocument();
  });

  const account: AccountRow = {
    id: "a1",
    lender_name: "HDFC Bank Ltd",
    bureau_account_type: "Credit Card",
    number_masked: "XXXX1234",
    current_balance: { amount: "1000.00", currency: "INR" },
    credit_limit: { amount: "5000.00", currency: "INR" },
    bureau_status: "Standard",
    match_state: "unknown",
    guarantee_note: "A guarantee is not your debt unless it is called.",
    open_flag_count: 1,
  };

  it("offers the owner's two choices on an account that is not in their records", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    render(
      <ul>
        <AccountMatchRow account={account} today="2026-11-30" />
      </ul>,
    );
    expect(screen.getByText(/A guarantee is not your debt/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "This is not mine" }));
    await userEvent.click(screen.getByRole("button", { name: "Not expected in my records" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/credit/report-accounts/a1/not-mine");
  });

  it("offers nothing on a matched account and omits optional lines", () => {
    render(
      <ul>
        <AccountMatchRow
          account={{
            ...account,
            match_state: "matched",
            guarantee_note: null,
            credit_limit: null,
            bureau_status: null,
            number_masked: null,
          }}
          today="2026-11-30"
        />
      </ul>,
    );
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("shows a refusal in words", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Nope." }), { status: 409 })),
    );
    render(
      <ul>
        <AccountMatchRow account={account} today="2026-11-30" />
      </ul>,
    );
    await userEvent.click(screen.getByRole("button", { name: "This is not mine" }));
    expect(await screen.findByText("Not saved")).toBeInTheDocument();
  });

  const flag = (over: Partial<FlagRow>): FlagRow => ({
    id: "f1",
    kind: "unknown_account",
    severity: "attention",
    state: "open",
    details: {},
    ...over,
  });

  it("lists flags and lets the owner acknowledge or dismiss an open one", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    render(<FlagList flags={[flag({}), flag({ id: "f2", state: "acknowledged" })]} />);
    expect(screen.getByText("Needs a look")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "I have looked at this" }));
    await userEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(screen.getAllByRole("button")).toHaveLength(2);
  });

  it("says when there is nothing to look at", () => {
    render(<FlagList flags={[]} />);
    expect(screen.getByText("Nothing to look at on this report.")).toBeInTheDocument();
  });

  it("shows a suggestion with its facts and rule, and sends the choice", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const s: SuggestionRow = {
      id: "s1",
      rule_id: "high_utilisation",
      rule_version: "1",
      rule_description: "A card above your threshold.",
      text: "Pay down this card.",
      facts: [{ name: "balance", value: "₹90,000.00", source: "report row 1" }],
      state: "shown",
    };
    render(
      <ul>
        <SuggestionCard suggestion={s} />
      </ul>,
    );
    expect(screen.getByText("Suggested")).toBeInTheDocument();
    expect(screen.getByText(/balance: ₹90,000.00/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Mark done" }));
    await userEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
  });

  it("draws a series with a table, and says so when nothing is scored", () => {
    const base: HistorySeries = {
      member_id: "m",
      bureau: "experian",
      scale_min: 300,
      scale_max: 900,
      refresh_overdue: true,
      latest_report_age_days: 100,
      points: [{ report_id: "a", report_date: "2026-01-01", score: scored }],
    };
    const { rerender } = render(<ScoreHistoryChart series={base} />);
    expect(screen.getByRole("img", { name: "Experian scores" })).toBeInTheDocument();
    expect(screen.getByText("A new report is due.")).toBeInTheDocument();
    expect(screen.getByText("1 Jan 2026")).toBeInTheDocument();
    rerender(
      <ScoreHistoryChart
        series={{
          ...base,
          refresh_overdue: false,
          points: [{ report_id: "b", report_date: "2026-02-01", score: none }],
        }}
      />,
    );
    expect(screen.getByText("No scored reports yet.")).toBeInTheDocument();
    expect(screen.getByText("No score yet")).toBeInTheDocument();
  });
});
