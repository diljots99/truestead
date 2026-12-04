import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { BandCurve } from "@/components/health/BandCurve";
import { BandEditor } from "@/components/health/BandEditor";
import { ChangeExplanation } from "@/components/health/ChangeExplanation";
import { ComponentCard } from "@/components/health/ComponentCard";
import { GapLine } from "@/components/health/GapLine";
import { HistoryChart } from "@/components/health/HistoryChart";
import { ScoreGauge } from "@/components/health/ScoreGauge";
import { SettingsForm } from "@/components/health/SettingsForm";
import {
  bandLabel,
  curvePoints,
  dateWords,
  metricWords,
  unknownWords,
  weightTotal,
  weightsOk,
} from "@/lib/health";

import { component, explanation, history, item, score, settings } from "./fixtures";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/lib/api/client", () => ({ csrfToken: () => "token" }));

beforeEach(() => refresh.mockClear());

describe("lib", () => {
  it("names bands, and says no score for none", () => {
    expect([null, 90, 65, 45, 10].map(bandLabel)).toEqual([
      "No score yet",
      "Strong",
      "Good",
      "Fair",
      "Needs attention",
    ]);
  });

  it("words unknown reasons, preferring the server's message", () => {
    expect(unknownWords("no_income", null)).toMatch(/No income/);
    expect(unknownWords("nope", null)).toMatch(/can't work this out/);
    expect(unknownWords(null, null)).toMatch(/can't work this out/);
    expect(unknownWords("no_income", "Said by the server")).toBe("Said by the server");
  });

  it("writes metrics by unit and never zero for unknown", () => {
    expect(metricWords(null, "ratio")).toBe("Unknown");
    expect(metricWords("0.2", "ratio")).toBe("20%");
    expect(metricWords("3.456", "months")).toBe("3.5 months");
    expect(metricWords("742.4", "points")).toBe("742 points");
    expect(metricWords("1234.5", "inr")).toBe("₹1,234.50");
  });

  it("formats dates and totals weights exactly", () => {
    expect(dateWords("2026-11-30")).toBe("30 Nov 2026");
    expect(weightTotal({ a: "25.5", b: "", c: "x", d: "74.5" }).toString()).toBe("100");
    expect(weightsOk({ a: "99.9" })).toBe(false);
    expect(weightsOk({ a: "100" })).toBe(true);
  });

  it("draws the curve from the points, flat when there is one", () => {
    expect(curvePoints([], 100, 100)).toBe("");
    expect(
      curvePoints(
        [
          { threshold: "0", score: "0" },
          { threshold: "10", score: "100" },
        ],
        100,
        100,
      ),
    ).toBe("0.0,100.0 100.0,0.0");
    expect(curvePoints([{ threshold: "5", score: "50" }], 100, 100)).toBe("0.0,50.0");
  });
});

describe("GapLine and ComponentCard", () => {
  it("shows nothing without a gap, and labels the estimate", () => {
    const { container, rerender } = render(<GapLine gap={null} />);
    expect(container).toBeEmptyDOMElement();
    rerender(
      <GapLine
        gap={{
          next_threshold: "0.3",
          next_score: "100",
          input_key: "x",
          change: "1",
          change_unit: "inr",
          statement: "Save ₹1,000 more.",
        }}
      />,
    );
    expect(screen.getByText(/Estimate:/)).toBeInTheDocument();
    expect(screen.getByText(/Save ₹1,000 more/)).toBeInTheDocument();
  });

  it("shows a known part with its score and contribution, and a weakest note", () => {
    render(<ComponentCard component={component()} weakest />);
    expect(screen.getByText("20%")).toBeInTheDocument();
    expect(
      screen.getByText(/Scores 80.0 of 100, counts for 25% of the total, adds 20.0 points/),
    ).toBeInTheDocument();
    expect(screen.getByText("Weakest part right now")).toBeInTheDocument();
    expect(screen.getByRole("link")).toHaveAttribute("href", "/health-score/savings");
  });

  it("falls back to the weight when partial scaling gives none, and omits a missing contribution", () => {
    render(<ComponentCard component={component({ effective_weight_pct: null, contribution: null })} />);
    expect(screen.getByText(/counts for 25% of the total\./)).toBeInTheDocument();
    expect(screen.queryByText("Weakest part right now")).toBeNull();
  });

  it("says unknown and why, never zero", () => {
    render(
      <ComponentCard
        component={component({
          status: "unknown",
          metric: null,
          unknown_reason: "no_income",
          unknown_message: null,
          score: null,
        })}
      />,
    );
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.getByText(/No income is recorded/)).toBeInTheDocument();
  });

  it("says a part with no weight is not counted", () => {
    render(<ComponentCard component={component({ status: "not_weighted", weight_pct: "0" })} />);
    expect(screen.getByText(/Not counted: its weight is 0%/)).toBeInTheDocument();
  });

  it("names stale accounts with or without a check date, and shows notes", () => {
    render(
      <ComponentCard
        component={component({
          is_stale: true,
          stale_accounts: [
            { account_id: "1", name: "Sample savings", last_reconciled: "2026-09-30" },
            { account_id: "2", name: "Sample wallet", last_reconciled: null },
          ],
          notes: ["Uses the last three months."],
        })}
      />,
    );
    expect(
      screen.getByText(/Sample savings \(checked 30 Sep 2026\), Sample wallet \(never checked\)/),
    ).toBeInTheDocument();
    expect(screen.getByText("Uses the last three months.")).toBeInTheDocument();
  });
});

describe("ScoreGauge", () => {
  it("shows loading, failure, none, partial and complete states in words", () => {
    const { rerender } = render(<ScoreGauge score={null} loading />);
    expect(screen.getByText("Loading your score")).toBeInTheDocument();
    rerender(<ScoreGauge score={null} />);
    expect(screen.getByText("Couldn't load your score")).toBeInTheDocument();
    rerender(
      <ScoreGauge
        score={score({ status: "none", score_display: null, completeness_label: "Not enough is known" })}
      />,
    );
    expect(screen.getByText("No score yet")).toBeInTheDocument();
    expect(screen.getByText("Not enough is known")).toBeInTheDocument();
    rerender(<ScoreGauge score={score()} />);
    expect(screen.getByRole("img", { name: "83 out of 100" })).toBeInTheDocument();
    expect(screen.getByText("Strong")).toBeInTheDocument();
    expect(screen.queryByText("This month so far.")).toBeNull();
    rerender(<ScoreGauge score={score({ is_month_to_date: true, facts_changed: true })} />);
    expect(screen.getByText("This month so far.")).toBeInTheDocument();
    expect(screen.getByText(/facts changed after this month ended/)).toBeInTheDocument();
  });
});

describe("ChangeExplanation", () => {
  it("lists the parts with signs and the total, and notes changed settings", () => {
    render(<ChangeExplanation explanation={explanation({ settings_changed: true })} />);
    expect(screen.getByText("+5")).toBeInTheDocument();
    expect(screen.getByText("−2")).toBeInTheDocument();
    expect(screen.getByText("+3")).toBeInTheDocument();
    expect(screen.getByText(/weights or bands changed/)).toBeInTheDocument();
  });

  it("shows a negative and a zero total, and the note when a month has no score", () => {
    const { rerender } = render(<ChangeExplanation explanation={explanation({ change: -4 })} />);
    expect(screen.getByText("−4")).toBeInTheDocument();
    expect(screen.queryByText(/weights or bands changed/)).toBeNull();
    rerender(<ChangeExplanation explanation={explanation({ change: 0 })} />);
    expect(screen.getAllByText("0").length).toBeGreaterThan(0);
    rerender(
      <ChangeExplanation
        explanation={explanation({ change: null, parts: [], note: "One of the two months has no score." })}
      />,
    );
    expect(screen.getByText("One of the two months has no score.")).toBeInTheDocument();
  });
});

describe("HistoryChart", () => {
  it("shows loading, failure and empty states", () => {
    const { rerender } = render(<HistoryChart history={null} loading />);
    expect(screen.getByText("Loading the history")).toBeInTheDocument();
    rerender(<HistoryChart history={null} />);
    expect(screen.getByText("Couldn't load the history")).toBeInTheDocument();
    rerender(<HistoryChart history={history([])} />);
    expect(screen.getByText("No month-end scores yet.")).toBeInTheDocument();
  });

  it("draws runs with gaps, marks partial and changed months, and offers a table", () => {
    const items = [
      item({ month_end: "2026-11-30", score_display: 75, facts_changed: true }),
      item({ month_end: "2026-10-31", score_display: null, status: "none" }),
      item({ month_end: "2026-09-30", score_display: 60, status: "partial" }),
      item({ month_end: "2026-08-31", score_display: 65 }),
      item({ month_end: "2026-07-31", score_display: 55 }),
    ];
    const { container } = render(<HistoryChart history={history(items)} />);
    expect(container.querySelectorAll("polyline")).toHaveLength(1);
    expect(container.querySelectorAll("circle")).toHaveLength(4);
    expect(screen.getByText(/hollow ring/)).toBeInTheDocument();
    expect(screen.getByText(/facts changed after a month ended/)).toBeInTheDocument();
    expect(screen.getByText("No score")).toBeInTheDocument();
    expect(screen.getByText("Part of the data")).toBeInTheDocument();
    expect(screen.getByText("Facts changed since")).toBeInTheDocument();
  });

  it("handles a single month and a plain table", () => {
    const { container } = render(<HistoryChart history={history([item()])} />);
    expect(container.querySelectorAll("polyline")).toHaveLength(0);
    expect(screen.queryByText(/hollow ring/)).toBeNull();
    expect(screen.queryByText(/facts changed after a month ended/)).toBeNull();
  });
});

describe("BandCurve", () => {
  it("draws the curve and the same points as a table, naming where you are", () => {
    const bands = [
      { threshold: "0", score: "0" },
      { threshold: "0.2", score: "100" },
    ];
    const { rerender } = render(<BandCurve bands={bands} metric="0.1" unit="ratio" />);
    expect(screen.getByText(/You are at 10%/)).toBeInTheDocument();
    expect(screen.getByText("20%")).toBeInTheDocument();
    rerender(<BandCurve bands={bands} metric={null} unit="ratio" />);
    expect(screen.queryByText(/You are at/)).toBeNull();
  });
});

describe("BandEditor", () => {
  const titles = { savings: "Savings rate", debt: "Debt" };
  const bands = { savings: [{ threshold: "0", score: "0" }] };

  it("shows the running total and a warning until it is 100", () => {
    const onWeight = vi.fn();
    const onBand = vi.fn();
    const { rerender } = render(
      <BandEditor
        titles={titles}
        weights={{ savings: "50", debt: "40" }}
        bands={bands}
        onWeight={onWeight}
        onBand={onBand}
      />,
    );
    expect(screen.getByText("Weights total 90%")).toBeInTheDocument();
    expect(screen.getByText("Weights must total 100%")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Weight for Debt"), { target: { value: "50" } });
    expect(onWeight).toHaveBeenCalledWith("debt", "50");
    fireEvent.change(screen.getByLabelText("Measure for point 1 of Savings rate"), {
      target: { value: "0.1" },
    });
    expect(onBand).toHaveBeenCalledWith("savings", 0, "threshold", "0.1");
    fireEvent.change(screen.getByLabelText("Score for point 1 of Savings rate"), { target: { value: "5" } });
    expect(onBand).toHaveBeenCalledWith("savings", 0, "score", "5");
    rerender(
      <BandEditor
        titles={titles}
        weights={{ savings: "50", debt: "50" }}
        bands={bands}
        onWeight={onWeight}
        onBand={onBand}
      />,
    );
    expect(screen.queryByText("Weights must total 100%")).toBeNull();
  });
});

describe("SettingsForm", () => {
  function reply(ok: boolean, body: unknown = {}) {
    const fetchMock = vi.fn().mockResolvedValue({ ok, json: async () => body });
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("crypto", { randomUUID: () => "key-1" });
    return fetchMock;
  }
  const titles = { savings: "Savings rate", debt: "Debt" };

  it("saves edited weights and bands with If-Match, then refreshes", async () => {
    const fetchMock = reply(true);
    render(<SettingsForm settings={settings()} titles={titles} />);
    fireEvent.change(screen.getByLabelText("Weight for Savings rate"), { target: { value: "60" } });
    expect(screen.getByRole("button", { name: "Save settings" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Weight for Debt"), { target: { value: "40" } });
    fireEvent.change(screen.getByLabelText("Score for point 2 of Savings rate"), { target: { value: "90" } });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/health-score/settings");
    expect(init.method).toBe("PUT");
    expect(init.headers["If-Match"]).toBe("2");
    const sent = JSON.parse(init.body);
    expect(sent.weights).toEqual({ savings: "60", debt: "40" });
    expect(sent.bands[0].points[1].score).toBe("90");
  });

  it("says what went wrong in words when the save is refused", async () => {
    reply(false, { detail: "Someone else changed the settings. Reload and try again." });
    render(<SettingsForm settings={settings()} titles={titles} />);
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByText("Couldn't save your settings")).toBeInTheDocument();
    expect(refresh).not.toHaveBeenCalled();
  });

  it("falls back to a plain message when the reply is not JSON, and resets to the defaults", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: false,
        json: async () => {
          throw new Error("x");
        },
      })
      .mockResolvedValue({ ok: true });
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("crypto", { randomUUID: () => "key-2" });
    render(<SettingsForm settings={settings()} titles={titles} />);
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByText(/Check your connection/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Go back to the defaults" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/health-score/settings/reset");
    expect(fetchMock.mock.calls[1][1].body).toBeUndefined();
    expect(screen.queryByText("Couldn't save your settings")).toBeNull();
  });
});
