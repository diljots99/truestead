import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AccuracySummary } from "@/components/forecast/AccuracySummary";
import { AssumptionsList } from "@/components/forecast/AssumptionsList";
import { DisposableIncomeTable } from "@/components/forecast/DisposableIncomeTable";
import { FlagCard } from "@/components/forecast/FlagCard";
import {
  MinimumEditor,
  OverrideForm,
  PlannedItemForm,
  ScenarioCreate,
} from "@/components/forecast/ForecastForms";
import { ForecastNav } from "@/components/forecast/ForecastNav";
import { HorizonCards } from "@/components/forecast/HorizonCards";
import { IncomeProposalCard } from "@/components/forecast/IncomeProposalCard";
import { LateIncomeNotice } from "@/components/forecast/LateIncomeNotice";
import { NoForecast } from "@/components/forecast/NoForecast";
import { PositionCard } from "@/components/forecast/PositionCard";
import { ProjectionChart } from "@/components/forecast/ProjectionChart";
import { ProjectionLabel } from "@/components/forecast/ProjectionLabel";
import { RangeText } from "@/components/forecast/RangeText";
import { RefreshButton } from "@/components/forecast/RefreshButton";
import { ScenarioCompare } from "@/components/forecast/ScenarioCompare";
import { SpendingEstimatesView } from "@/components/forecast/SpendingEstimatesView";
import { StaleRunAlert } from "@/components/forecast/StaleRunAlert";
import { YearEndSavingsCard } from "@/components/forecast/YearEndSavingsCard";

import {
  accuracy,
  assumption,
  comparison,
  flag,
  horizon,
  inr,
  month,
  point,
  position,
  provenance,
  range,
  record,
  year,
} from "./fixtures";

const push = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh }) }));

function respond(ok: boolean, body: unknown = {}) {
  const fetchMock = vi.fn().mockResolvedValue({ ok, json: () => Promise.resolve(body) });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

beforeEach(() => {
  push.mockClear();
  refresh.mockClear();
});
afterEach(() => vi.unstubAllGlobals());

describe("labels and ranges", () => {
  it("labels a projection and links to the assumptions", () => {
    render(<ProjectionLabel />);
    expect(screen.getByText("Projection")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See the assumptions" })).toHaveAttribute(
      "href",
      "/forecast/assumptions",
    );
    render(<ProjectionLabel assumptionsUrl="/x" />);
    expect(screen.getAllByRole("link")[1]).toHaveAttribute("href", "/x");
  });

  it("shows a range in words, and nothing extra when there is none", () => {
    render(<RangeText range={range("100.00", "90.00", "110.00")} />);
    expect(screen.getByText("(estimate)")).toBeInTheDocument();
    expect(screen.getByText(/Could be ₹90.00 to ₹110.00/)).toBeInTheDocument();
    render(<RangeText range={range("5.00")} estimate={false} />);
    expect(screen.getAllByText(/Could be/)).toHaveLength(1);
    expect(screen.getAllByText("(estimate)")).toHaveLength(1);
  });

  it("says how fresh the forecast is, and warns when it is stale", () => {
    const { rerender } = render(<StaleRunAlert provenance={provenance()} />);
    expect(screen.getByText(/Worked out from your records of 30 Nov 2026/)).toBeInTheDocument();
    rerender(<StaleRunAlert provenance={provenance({ status: "stale", stale_reason: "source down" })} />);
    expect(screen.getByRole("alert")).toHaveTextContent("This forecast may be out of date");
    expect(screen.getByText("Why: source down")).toBeInTheDocument();
    rerender(<StaleRunAlert provenance={provenance({ status: "stale" })} />);
    expect(screen.queryByText(/Why:/)).toBeNull();
  });

  it("lists the sub-pages", () => {
    render(<ForecastNav />);
    expect(screen.getAllByRole("link")).toHaveLength(8);
  });
});

describe("refreshing", () => {
  it("asks for a new forecast and refreshes the page", async () => {
    const fetchMock = respond(true);
    render(<RefreshButton />);
    await userEvent.click(screen.getByRole("button", { name: "Refresh the forecast" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/forecast/runs");
    expect(fetchMock.mock.calls[0][1].method).toBe("POST");
  });

  it("says why it was refused", async () => {
    respond(false, { detail: "Too many refreshes." });
    render(<RefreshButton />);
    await userEvent.click(screen.getByRole("button"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many refreshes.");
  });

  it("offers a refresh when there is no forecast", () => {
    render(<NoForecast />);
    expect(screen.getByText("There is no forecast to show yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh the forecast" })).toBeInTheDocument();
  });
});

describe("horizons and flags", () => {
  it("shows each horizon with its range and date", () => {
    render(<HorizonCards horizons={[horizon("d30"), horizon("m12")]} />);
    expect(screen.getByText("In 30 days")).toBeInTheDocument();
    expect(screen.getByText("In 12 months")).toBeInTheDocument();
    expect(screen.getAllByText(/Could be/)).toHaveLength(2);
  });

  it("explains an empty household total", () => {
    render(<HorizonCards horizons={[]} />);
    expect(screen.getByText(/includes accounts you cannot see/)).toBeInTheDocument();
  });

  it("shows a flag with its cause and guidance, and says nothing was moved", () => {
    render(<FlagCard flag={flag()} accountName="HDFC Savings" />);
    expect(screen.getByRole("heading")).toHaveTextContent("Below zero · HDFC Savings");
    expect(screen.getByText(/because of Rent/)).toBeInTheDocument();
    expect(screen.getByText(/Guidance:/).parentElement).toHaveTextContent("Move ₹20,000.00 by 9 Dec 2026.");
    expect(screen.getByText(/Nothing has been moved for you/)).toBeInTheDocument();
  });

  it("leaves out the guidance and account name when there are none", () => {
    render(<FlagCard flag={flag({ suggestion: null, kind: "below_minimum" })} />);
    expect(screen.getByRole("heading")).toHaveTextContent("Below your minimum");
    expect(screen.queryByText(/Guidance:/)).toBeNull();
  });
});

describe("the chart", () => {
  const points = [
    point("2026-12-31", "100000.00", "90000.00", "110000.00"),
    point("2027-01-31", "-5000.00", "-9000.00", "1000.00"),
    point("2027-02-28", "20000.00", "10000.00", "30000.00"),
  ];

  it("draws the line and band, marks a flag, and switches to a table", async () => {
    const { container } = render(
      <ProjectionChart points={points} flagDates={["2027-01-15", "2030-01-01"]} />,
    );
    expect(screen.getByRole("img")).toHaveAccessibleName(/from 31 Dec 2026 to 28 Feb 2027. A projection/);
    expect(container.querySelectorAll("circle")).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "Show as a table" }));
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getAllByRole("row")).toHaveLength(4);
    await userEvent.click(screen.getByRole("button", { name: "Show the chart" }));
    expect(screen.getByRole("img")).toBeInTheDocument();
  });

  it("copes with one point and with all zeros", () => {
    render(<ProjectionChart points={[point("2026-12-31", "0.00")]} title="One" />);
    expect(screen.getByRole("img")).toHaveAccessibleName(/One/);
  });

  it("says when there is nothing to chart", () => {
    render(<ProjectionChart points={[]} />);
    expect(screen.getByText("There is nothing to chart yet.")).toBeInTheDocument();
  });
});

describe("disposable income", () => {
  it("shows each month and moves between the two views", async () => {
    render(
      <DisposableIncomeTable
        months={[
          month(),
          month({ month: "2027-01", planned_investing: [{ name: "SIP", amount: inr("5000.00") }] }),
        ]}
        view="actual_month"
      />,
    );
    expect(screen.getByText("Dec 2026")).toBeInTheDocument();
    expect(screen.getByText(/Planned investing, not counted as committed: SIP/)).toBeInTheDocument();
    expect(screen.getByLabelText("The month it is paid")).toBeChecked();
    await userEvent.click(screen.getByLabelText("Spread over twelve months"));
    expect(push).toHaveBeenCalledWith("/forecast/disposable-income?view=monthly_equivalent");
  });

  it("says when there is nothing yet", () => {
    render(<DisposableIncomeTable months={[]} view="monthly_equivalent" />);
    expect(screen.getByText("Nothing to show yet.")).toBeInTheDocument();
    expect(screen.getByLabelText("Spread over twelve months")).toBeChecked();
  });
});

describe("income", () => {
  const proposal = {
    id: "p1",
    kind: "salary" as const,
    account_id: "a1",
    proposed_amount: inr("60000.00"),
    range_low: inr("58000.00"),
    range_high: inr("62000.00"),
    day_of_month: 1,
    state: "proposed",
  };

  it("confirms or dismisses a proposal", async () => {
    const fetchMock = respond(true);
    render(<IncomeProposalCard proposal={proposal} accountName="HDFC Savings" />);
    expect(screen.getByRole("heading")).toHaveTextContent("Looks like a salary into HDFC Savings");
    await userEvent.click(screen.getByRole("button", { name: "Count it as expected income" }));
    await userEvent.click(screen.getByRole("button", { name: "Not income" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(fetchMock.mock.calls.map((c) => c[0])).toEqual([
      "/api/v1/forecast/income-proposals/p1/confirm",
      "/api/v1/forecast/income-proposals/p1/dismiss",
    ]);
  });

  it("shows a refusal, and words other regular income", async () => {
    respond(false, { detail: "Already dismissed." });
    render(<IncomeProposalCard proposal={{ ...proposal, kind: "other_recurring" }} />);
    expect(screen.getByRole("heading")).toHaveTextContent("Looks like regular income");
    await userEvent.click(screen.getByRole("button", { name: "Not income" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Already dismissed.");
  });

  it("explains income that is late, with its effect", () => {
    const effect = {
      income_name: "Salary",
      assumed_arrival: "2026-12-07",
      balance_difference_by_horizon: [{ key: "d30", difference: inr("-60000.00") }],
      new_flags: [flag()],
    };
    render(<LateIncomeNotice effects={[effect]} />);
    expect(screen.getByText("Salary is expected, not yet received")).toBeInTheDocument();
    expect(screen.getByText(/If it arrives on 7 Dec 2026/)).toBeInTheDocument();
    expect(screen.getByText(/start 1 new shortfall/)).toBeInTheDocument();
    render(<LateIncomeNotice effects={[{ ...effect, income_name: "Rent in", new_flags: [] }]} />);
    expect(screen.getAllByText(/new shortfall/)).toHaveLength(1);
  });

  it("shows nothing when no income is late", () => {
    const { container } = render(<LateIncomeNotice effects={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("position, year end and assumptions", () => {
  it("shows the six-month position as estimates", () => {
    render(<PositionCard position={position()} />);
    expect(screen.getByText("On 31 May 2027")).toBeInTheDocument();
    expect(screen.getAllByText("(estimate)").length).toBeGreaterThanOrEqual(3);
  });

  it("shows the financial year's savings", () => {
    render(<YearEndSavingsCard year={year()} />);
    expect(screen.getByText(/Financial year 2026-27, ending 31 Mar 2027/)).toBeInTheDocument();
    expect(screen.getByText("Saved so far (recorded)")).toBeInTheDocument();
  });

  it("groups assumptions, and says when there are none", () => {
    const { rerender } = render(
      <AssumptionsList
        assumptions={[assumption(), assumption({ key: "k2", kind: "odd", text: "Odd one", as_of: null })]}
      />,
    );
    expect(screen.getByRole("heading", { name: "Starting balances" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "odd" })).toBeInTheDocument();
    expect(screen.getByText(/as of 30 Nov 2026/)).toBeInTheDocument();
    rerender(<AssumptionsList assumptions={[]} />);
    expect(screen.getByText(/no assumptions to list yet/)).toBeInTheDocument();
  });
});

describe("scenarios and accuracy", () => {
  it("compares a scenario and says it is not a plan", () => {
    render(
      <ScenarioCompare
        comparison={comparison({ new_flags: [flag()], cleared_flags: [flag()], not_applying: ["x"] })}
      />,
    );
    expect(screen.getByText("Scenario, not a plan of record")).toBeInTheDocument();
    expect(screen.getByText("Your base forecast has not changed.")).toBeInTheDocument();
    expect(screen.getByText("Some changes no longer apply")).toBeInTheDocument();
    expect(screen.getByText("New shortfalls this would cause")).toBeInTheDocument();
    expect(screen.getByText(/clear 1 shortfall/)).toBeInTheDocument();
  });

  it("is quiet when nothing changes", () => {
    render(<ScenarioCompare comparison={comparison()} />);
    expect(screen.queryByText("Some changes no longer apply")).toBeNull();
    expect(screen.queryByText(/clear/)).toBeNull();
  });

  it("says there is not enough history, with the records so far", () => {
    render(<AccuracySummary summary={accuracy()} records={[record({ status: "pending", actual: null })]} />);
    expect(
      screen.getByText(/Not enough history yet. Figures appear after eight comparisons/),
    ).toBeInTheDocument();
    expect(screen.getByText("Waiting")).toBeInTheDocument();
    expect(screen.getByText("Not yet")).toBeInTheDocument();
  });

  it("falls back to a default message", () => {
    render(<AccuracySummary summary={accuracy({ message: null })} records={[]} />);
    expect(screen.getByText(/Not enough history yet/)).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("shows the figures once there are enough, and each result in words", () => {
    render(
      <AccuracySummary
        summary={accuracy({
          enough_history: true,
          comparisons: 9,
          typical_error: inr("1500.00"),
          within_range_share: "0.7778",
        })}
        records={[
          record(),
          record({ id: "x2", within_range: false }),
          record({ id: "x3", status: "unmeasurable", reason: "an account was closed", actual: null }),
          record({ id: "x4", status: "unmeasurable", reason: null, actual: null }),
        ]}
      />,
    );
    expect(screen.getByText("78%")).toBeInTheDocument();
    expect(screen.getByText("Inside the range")).toBeInTheDocument();
    expect(screen.getByText("Outside the range")).toBeInTheDocument();
    expect(screen.getByText("Could not be measured: an account was closed")).toBeInTheDocument();
    expect(screen.getByText("Could not be measured: no data")).toBeInTheDocument();
  });
});

describe("forms", () => {
  it("saves a minimum balance", async () => {
    const fetchMock = respond(true);
    render(<MinimumEditor accountId="a1" accountName="HDFC Savings" />);
    await userEvent.type(screen.getByLabelText(/Lowest balance to keep in HDFC Savings/), "10000");
    await userEvent.click(screen.getByRole("button", { name: "Save the minimum" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/forecast/account-minimums/a1");
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
      minimum: { amount: "10000", currency: "INR" },
    });
  });

  it("shows why a minimum was refused", async () => {
    respond(false, { detail: "Not an account you can plan for." });
    render(<MinimumEditor accountId="a1" accountName="HDFC" />);
    await userEvent.click(screen.getByRole("button"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Not an account you can plan for.");
  });

  it("starts a scenario and clears the name", async () => {
    const fetchMock = respond(true);
    render(<ScenarioCreate />);
    const name = screen.getByLabelText("Name of the what-if");
    await userEvent.type(name, "Skip rent");
    await userEvent.click(screen.getByRole("button", { name: "Start a scenario" }));
    await waitFor(() => expect(name).toHaveValue(""));
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ name: "Skip rent" });
  });

  it("keeps the name when the scenario is refused", async () => {
    respond(false, { detail: "You already have a scenario with that name." });
    render(<ScenarioCreate />);
    await userEvent.type(screen.getByLabelText("Name of the what-if"), "Dup");
    await userEvent.click(screen.getByRole("button"));
    expect(await screen.findByRole("alert")).toHaveTextContent("already have a scenario");
    expect(screen.getByLabelText("Name of the what-if")).toHaveValue("Dup");
  });
});

describe("planned items, overrides and spending", () => {
  it("adds something planned, with the amount as money", async () => {
    const fetchMock = respond(true);
    render(
      <PlannedItemForm
        accounts={[
          { id: "a1", name: "HDFC" },
          { id: "a2", name: "SBI" },
        ]}
      />,
    );
    await userEvent.type(screen.getByLabelText("What is it"), "Rent");
    await userEvent.selectOptions(screen.getByLabelText("Money in or out"), "in");
    await userEvent.selectOptions(screen.getByLabelText("Account"), "a2");
    await userEvent.type(screen.getByLabelText("Amount"), "25000");
    await userEvent.selectOptions(screen.getByLabelText("How often"), "yearly");
    await userEvent.type(screen.getByLabelText("First date"), "2026-12-20");
    await userEvent.click(screen.getByRole("button", { name: "Add to the forecast" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
      name: "Rent",
      direction: "in",
      account_id: "a2",
      amount: { amount: "25000", currency: "INR" },
      recurrence: "yearly",
      first_date: "2026-12-20",
    });
  });

  it("copes with no accounts and shows a refusal", async () => {
    respond(false, { detail: "That account is not a liquid account." });
    render(<PlannedItemForm accounts={[]} />);
    await userEvent.click(screen.getByRole("button"));
    expect(await screen.findByRole("alert")).toHaveTextContent("not a liquid account");
  });

  it("adds a change to a scenario, asking for an amount only when it needs one", async () => {
    const fetchMock = respond(true);
    render(<OverrideForm scenarioId="s1" />);
    expect(screen.queryByLabelText("New amount")).toBeNull();
    await userEvent.type(screen.getByLabelText("Which one (its reference)"), "obligation:rent");
    await userEvent.type(screen.getByLabelText("From"), "2026-12-01");
    await userEvent.click(screen.getByRole("button", { name: "Add this change" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
      kind: "pause_source",
      source_ref: "obligation:rent",
      from_date: "2026-12-01",
    });
    await userEvent.selectOptions(screen.getByLabelText("What to change"), "change_amount");
    await userEvent.type(screen.getByLabelText("New amount"), "1000");
    await userEvent.click(screen.getByRole("button", { name: "Add this change" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(JSON.parse(fetchMock.mock.calls[1][1].body).new_amount).toEqual({
      amount: "1000",
      currency: "INR",
    });
  });

  it("shows why a change was refused", async () => {
    respond(false, { detail: "That source is not in the current forecast." });
    render(<OverrideForm scenarioId="s1" />);
    await userEvent.click(screen.getByRole("button"));
    expect(await screen.findByRole("alert")).toHaveTextContent("not in the current forecast");
  });

  const spending = {
    ...provenance(),
    method: "Median of the last 6 complete months",
    months_used: 6,
    estimates: [
      {
        category_id: "c1",
        funding: "liquid" as const,
        months_used: 6,
        typical_monthly: inr("16000.00"),
        low_monthly: inr("14000.00"),
        high_monthly: inr("18000.00"),
      },
      {
        category_id: "c1",
        funding: "card" as const,
        months_used: 6,
        typical_monthly: inr("4000.00"),
        low_monthly: inr("3000.00"),
        high_monthly: inr("5000.00"),
      },
    ],
    outliers: [
      { entry_id: "e1", date: "2026-09-09", category_id: "c1", amount: inr("90000.00"), included: false },
      { entry_id: "e2", date: "2026-10-09", category_id: "c1", amount: inr("80000.00"), included: true },
    ],
  };

  it("lists the estimates and lets a one-off be counted or left out", async () => {
    const fetchMock = respond(true);
    render(<SpendingEstimatesView spending={spending} />);
    expect(screen.getByText(/On a card/)).toBeInTheDocument();
    expect(screen.getByText(/Based on 6 months/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Count it" }));
    await userEvent.click(screen.getByRole("button", { name: "Leave it out" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ include: true });
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ include: false });
  });

  it("has no one-off section when nothing was left out, and shows a refusal", async () => {
    respond(false, { detail: "Not allowed." });
    render(<SpendingEstimatesView spending={{ ...spending, outliers: spending.outliers.slice(0, 1) }} />);
    await userEvent.click(screen.getByRole("button", { name: "Count it" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Not allowed.");
    render(<SpendingEstimatesView spending={{ ...spending, outliers: [] }} />);
    expect(screen.getAllByText("One-off items")).toHaveLength(1);
  });

  it("says when there is not enough history", () => {
    render(<SpendingEstimatesView spending={{ ...spending, estimates: [] }} />);
    expect(screen.getByText(/not enough spending history/)).toBeInTheDocument();
  });
});
