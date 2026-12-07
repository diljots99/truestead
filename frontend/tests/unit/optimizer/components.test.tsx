import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AllocationEditor, DEBOUNCE_MS } from "@/components/optimizer/AllocationEditor";
import { AnalysisList, fetchRecomputation } from "@/components/optimizer/AnalysisList";
import { AssumptionsPanel } from "@/components/optimizer/AssumptionsPanel";
import { CapacityBreakdown } from "@/components/optimizer/CapacityBreakdown";
import { Evaluator, postEvaluation } from "@/components/optimizer/Evaluator";
import { LoanCostTable } from "@/components/optimizer/LoanCostTable";
import { ObjectiveRanking } from "@/components/optimizer/ObjectiveRanking";
import { PlanView } from "@/components/optimizer/PlanView";
import { RankingSettings, TaxInputForm } from "@/components/optimizer/SettingsForms";
import { StrategyCompare } from "@/components/optimizer/StrategyCompare";
import { TradeOffList } from "@/components/optimizer/TradeOffList";
import { DEFAULT_RANKING, type Objective } from "@/lib/optimizer";

import { allocation, analysis, capacity, cost, inr, plan, recomputation, result, strategy } from "./fixtures";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh }) }));

function respond(ok: boolean, body: unknown = {}) {
  const fetchMock = vi.fn().mockResolvedValue({ ok, json: () => Promise.resolve(body) });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

beforeEach(() => refresh.mockClear());
afterEach(() => vi.unstubAllGlobals());

describe("capacity", () => {
  it("shows the four parts and what limits it", () => {
    render(<CapacityBreakdown capacity={capacity()} />);
    expect(screen.getByText("What you can safely prepay")).toBeInTheDocument();
    expect(screen.getByText("Money available now")).toBeInTheDocument();
    expect(screen.getByText(/Emergency reserve to keep/)).toBeInTheDocument();
    expect(screen.getByText(/Your reserve and the bills/)).toBeInTheDocument();
    expect(screen.queryByText("Check the emergency reserve")).toBeNull();
    expect(screen.queryByText(/Forecast not checked/)).toBeNull();
  });
  it("names the days of notice, the confirm prompt and an unchecked forecast", () => {
    render(
      <CapacityBreakdown
        capacity={capacity({
          notice_days: 3,
          emergency_target_confirm_needed: true,
          forecast_capacity: null,
          forecast_reason: "No forecast yet.",
        })}
      />,
    );
    expect(screen.getByText("Money you can reach in 3 days")).toBeInTheDocument();
    expect(screen.getByText("Check the emergency reserve")).toBeInTheDocument();
    expect(screen.getByText("Forecast not checked: No forecast yet.")).toBeInTheDocument();
  });
  it("says Unknown, never zero, when a part is missing", () => {
    render(<CapacityBreakdown capacity={capacity({ unknown_parts: ["emergency_target"] })} />);
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.getByText(/emergency target/)).toBeInTheDocument();
  });
  it("warns when a tested amount is too much", () => {
    const { rerender } = render(
      <CapacityBreakdown capacity={capacity({ breach: { first_breach_date: "2026-12-20" } })} />,
    );
    expect(screen.getByText(/run short from 20 Dec 2026/)).toBeInTheDocument();
    rerender(<CapacityBreakdown capacity={capacity({ breach: { first_breach_date: null } })} />);
    expect(screen.getByText(/eat into your emergency reserve/)).toBeInTheDocument();
  });
});

describe("loan costs", () => {
  it("lists each loan with rates, charge and whether it can take a prepayment", () => {
    render(
      <LoanCostTable
        costs={[
          cost({ legal_holder_note: "Also held by others.", data_status: "stale" }),
          cost({
            loan_id: "b",
            label: "Personal loan",
            kind: "card_emi",
            effective_rate: null,
            tax_effect: "unknown",
            charge: { rate: null, gst_rate: "0", rate_on_amount: null },
            eligibility: { status: "not_eligible", reason: "Locked in.", eligible_from: null },
            alternative_difference_pp: null,
          }),
          cost({
            loan_id: "c",
            label: "Gold loan",
            kind: "card_revolving",
            tax_effect: "not_applicable",
            tax_note: "Not a home loan.",
          }),
        ]}
      />,
    );
    expect(screen.getByRole("table", { name: "Cost of each loan" })).toBeInTheDocument();
    expect(screen.getAllByText("5.95%").length).toBeGreaterThan(0);
    expect(screen.getAllByText("2.36%").length).toBeGreaterThan(0);
    expect(screen.getByText("Also held by others.")).toBeInTheDocument();
    expect(screen.getByText("Not checked against a statement lately")).toBeInTheDocument();
    expect(screen.getByText("Locked in.")).toBeInTheDocument();
    expect(screen.getByText("Not a home loan.")).toBeInTheDocument();
    expect(screen.getByText("Tax benefit counted")).toBeInTheDocument();
    expect(screen.getAllByText("Unknown").length).toBeGreaterThanOrEqual(3);
  });
  it("says there is nothing to compare", () => {
    render(<LoanCostTable costs={[]} />);
    expect(screen.getByText(/No loans to compare yet/)).toBeInTheDocument();
  });
});

function Ranking({ weights }: { weights?: (w: Record<Objective, string> | null) => void }) {
  const [order, setOrder] = useState<Objective[]>(DEFAULT_RANKING);
  return <ObjectiveRanking value={order} onChange={setOrder} onWeights={weights} />;
}

describe("objective ranking", () => {
  it("moves an objective with the buttons and announces it", async () => {
    render(<Ranking />);
    await userEvent.click(screen.getByRole("button", { name: "Move Debt-free date up" }));
    const items = screen.getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Debt-free date");
    expect(screen.getByText("Debt-free date is now number 1 of 5")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Move Debt-free date up" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Move Cash kept in hand down" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Move Debt-free date down" }));
    expect(screen.getAllByRole("listitem")[1]).toHaveTextContent("Debt-free date");
  });
  it("takes exact weights that add up to 100", async () => {
    const weights = vi.fn();
    render(<Ranking weights={weights} />);
    await userEvent.click(screen.getByLabelText("Set exact weights instead"));
    expect(weights).toHaveBeenLastCalledWith(null);
    expect(screen.getByText(/must add up to 100%/)).toBeInTheDocument();
    const values = ["40", "20", "20", "10", "10"];
    const boxes = screen.getAllByRole("textbox");
    for (const [i, v] of values.entries()) await userEvent.type(boxes[i], v);
    expect(weights).toHaveBeenLastCalledWith({
      interest_saved: "0.4",
      debt_free_date: "0.2",
      emi_freed: "0.2",
      loans_closed: "0.1",
      liquidity_kept: "0.1",
    });
    expect(screen.queryByText(/must add up to 100%/)).toBeNull();
    await userEvent.click(screen.getByLabelText("Set exact weights instead"));
    expect(weights).toHaveBeenLastCalledWith(null);
  });
  it("works without a weights listener", async () => {
    render(<Ranking />);
    await userEvent.click(screen.getByLabelText("Set exact weights instead"));
    await userEvent.type(screen.getAllByRole("textbox")[0], "5");
    expect(screen.getAllByRole("textbox")).toHaveLength(5);
  });
});

describe("strategies", () => {
  it("marks the suggested way and the best for each objective, and can show them all", async () => {
    const r = result({
      strategies: [...result().strategies, strategy({ id: "other", name: "Another way" })],
    });
    render(<StrategyCompare result={r} />);
    expect(screen.getByText("Suggested")).toBeInTheDocument();
    expect(screen.getByText(/Best for interest saved, monthly emi freed/)).toBeInTheDocument();
    expect(screen.getByText("from 5 Jan 2027")).toBeInTheDocument();
    expect(screen.getByText("31 Jan 2031".replace("31 Jan", "5 Jan"))).toBeInTheDocument();
    expect(screen.getByText("Not in this plan")).toBeInTheDocument();
    expect(screen.queryByText("Another way")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Show all 4 ways" }));
    expect(screen.getByText("Another way")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show fewer ways" }));
    expect(screen.queryByText("Another way")).toBeNull();
  });
  it("offers no toggle when everything is already shown", () => {
    render(<StrategyCompare result={result({ strategies: [strategy()] })} />);
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("trade-offs and assumptions", () => {
  it("says why, what it gives up, and the other trade-offs", () => {
    render(<TradeOffList result={result()} nameOf={(id) => (id === "snowball" ? "Smallest first" : id)} />);
    expect(screen.getByText("It saves the most interest.")).toBeInTheDocument();
    expect(
      screen.getByText(/Loans closed: Smallest first does better \(1 fewer loan closed\)/),
    ).toBeInTheDocument();
    expect(screen.getByText(/frees ₹14,000 a month/)).toBeInTheDocument();
  });
  it("says so when nothing is given up", () => {
    render(
      <TradeOffList
        result={result({ trade_offs: [], proposal: { strategy_id: "avalanche", why: [], gives_up: [] } })}
        nameOf={(id) => id}
      />,
    );
    expect(screen.getByText(/best on every objective/)).toBeInTheDocument();
  });
  it("lists assumptions with the disclaimer and no payment control", () => {
    render(
      <AssumptionsPanel
        assumptions={[{ kind: "tax", text: "Tax uses the rate you entered." }]}
        disclaimer="Make any prepayment with your lender."
      />,
    );
    expect(screen.getByText("Tax uses the rate you entered.")).toBeInTheDocument();
    expect(screen.getByText("Make any prepayment with your lender.")).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("adjusting the split", () => {
  const costs = [cost(), cost({ loan_id: "loan-b", label: "Car loan" })];
  const start = strategy({
    allocations: [allocation(), allocation({ loan_id: "loan-b", option: "not_applicable" })],
  });

  it("shows both ways to use a prepayment for each loan", () => {
    render(<AllocationEditor costs={costs} start={start} evaluate={vi.fn()} />);
    expect(screen.getAllByText(/Keep the EMI, finish sooner: saves/).length).toBe(2);
    expect(screen.getAllByText(/Keep the end date, lower the EMI: saves/).length).toBe(2);
    expect(screen.getAllByText(/ends 5 May 2040/).length).toBe(2);
    expect(screen.getByText(/Typed so far: 300000 rupees/)).toBeInTheDocument();
  });

  it("re-evaluates after a pause when an amount changes, and shows the adjusted figures", async () => {
    const adjusted = strategy({
      id: "adjusted",
      totals: { ...strategy().totals, interest_saved: inr("12345.00") },
    });
    const evaluate = vi.fn().mockResolvedValue(result({ strategies: [strategy(), adjusted] }));
    render(<AllocationEditor costs={costs} start={start} evaluate={evaluate} />);
    const box = screen.getAllByLabelText("Amount to prepay")[0];
    await userEvent.clear(box);
    await userEvent.type(box, "50000");
    expect(evaluate).not.toHaveBeenCalled();
    await waitFor(() => expect(evaluate).toHaveBeenCalledTimes(1), { timeout: DEBOUNCE_MS * 4 });
    expect(evaluate).toHaveBeenCalledWith([
      { loan_id: "loan-a", amount: "50000.00", option: "reduce_tenure" },
      { loan_id: "loan-b", amount: "150000.00", option: "reduce_tenure" },
    ]);
    expect(await screen.findByText(/₹12,345.00/)).toBeInTheDocument();
  });

  it("changes the option and falls back to the starting figures when no adjusted strategy comes back", async () => {
    const evaluate = vi.fn().mockResolvedValue(result({ strategies: [strategy()] }));
    render(<AllocationEditor costs={costs} start={start} evaluate={evaluate} />);
    await userEvent.selectOptions(screen.getAllByLabelText("How to use it")[0], "reduce_emi");
    await waitFor(() => expect(evaluate).toHaveBeenCalled(), { timeout: DEBOUNCE_MS * 4 });
    expect(evaluate.mock.calls[0][0][0].option).toBe("reduce_emi");
  });

  it("says when it could not work the amounts out", async () => {
    render(<AllocationEditor costs={costs} start={start} evaluate={vi.fn().mockResolvedValue(null)} />);
    const box = screen.getAllByLabelText("Amount to prepay")[1];
    await userEvent.clear(box);
    await userEvent.type(box, "5");
    expect(
      await screen.findByText(/Couldn't work that out/, undefined, { timeout: 2000 }),
    ).toBeInTheDocument();
  });

  it("holds back while an amount is not an amount", async () => {
    const evaluate = vi.fn();
    render(<AllocationEditor costs={costs} start={start} evaluate={evaluate} />);
    await userEvent.type(screen.getAllByLabelText("Amount to prepay")[0], "x");
    expect(screen.getByText(/Amounts are rupees/)).toBeInTheDocument();
    await new Promise((r) => setTimeout(r, DEBOUNCE_MS + 100));
    expect(evaluate).not.toHaveBeenCalled();
  });

  it("starts empty for a loan the strategy leaves alone", () => {
    render(<AllocationEditor costs={costs} start={strategy({ allocations: [] })} evaluate={vi.fn()} />);
    expect(screen.getAllByLabelText("Amount to prepay")[0]).toHaveValue("");
  });
});

describe("the evaluator", () => {
  it("posts an evaluation and says what the server refused", async () => {
    const fetchMock = respond(true, result());
    expect((await postEvaluation({ mode: "lump_sum" })).result?.engine_version).toBe("1.0.0");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/optimizer/evaluations");
    respond(false, { detail: "Too much." });
    expect(await postEvaluation({})).toEqual({ result: null, problem: "Too much." });
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, json: () => Promise.reject(new Error("x")) }),
    );
    expect((await postEvaluation({})).problem).toBe("Couldn't work that out. Try again.");
  });

  it("compares, shows every section and saves a named comparison", async () => {
    const fetchMock = respond(true, result());
    render(<Evaluator defaultAmount="200310.00" />);
    expect(screen.getByLabelText("Amount to prepay")).toHaveValue("200310.00");
    await userEvent.click(screen.getByRole("button", { name: "Compare ways to prepay" }));
    expect(await screen.findByText("Ways to split it")).toBeInTheDocument();
    expect(screen.getByText("Why this one, and what it gives up")).toBeInTheDocument();
    expect(screen.getByText("Adjust it yourself")).toBeInTheDocument();
    expect(screen.getByText("What this assumes")).toBeInTheDocument();
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toMatchObject({
      mode: "lump_sum",
      amount: "200310.00",
    });
    await userEvent.type(screen.getByLabelText("Name this comparison to keep it"), "Bonus ");
    await userEvent.click(screen.getByRole("button", { name: "Save comparison" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const save = fetchMock.mock.calls.find((c) => c[0] === "/api/v1/optimizer/analyses");
    expect(JSON.parse(save?.[1].body).title).toBe("Bonus");
  });

  it("switches to a monthly extra and sends exact weights", async () => {
    const fetchMock = respond(true, result());
    render(<Evaluator defaultAmount="10000.00" />);
    await userEvent.click(screen.getByLabelText("An extra amount every month"));
    expect(screen.getByLabelText("Extra each month")).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("Set exact weights instead"));
    const boxes = screen.getAllByRole("textbox").slice(1, 6);
    for (const [i, v] of ["40", "20", "20", "10", "10"].entries()) await userEvent.type(boxes[i], v);
    await userEvent.click(screen.getByRole("button", { name: "Compare ways to prepay" }));
    await screen.findByText("Ways to split it");
    const body = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(body.monthly_extra).toBe("10000.00");
    expect(body.objective_weights.interest_saved).toBe("0.4");
    await userEvent.click(screen.getByLabelText("One lump sum"));
    expect(screen.getAllByLabelText("Amount to prepay").length).toBeGreaterThan(0);
  });

  it("holds back without a valid amount and shows a refusal", async () => {
    respond(false, { detail: "That is more than is safe." });
    render(<Evaluator defaultAmount="" />);
    expect(screen.getByRole("button", { name: "Compare ways to prepay" })).toBeDisabled();
    expect(screen.getByText(/Enter an amount in rupees/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Amount to prepay"), "5000");
    await userEvent.click(screen.getByRole("button", { name: "Compare ways to prepay" }));
    expect(await screen.findByText("That is more than is safe.")).toBeInTheDocument();
  });

  it("re-evaluates an adjusted split through the server", async () => {
    const adjusted = strategy({ id: "adjusted", name: "Yours" });
    const fetchMock = respond(true, result({ strategies: [strategy(), adjusted] }));
    render(<Evaluator defaultAmount="100000.00" />);
    await userEvent.click(screen.getByRole("button", { name: "Compare ways to prepay" }));
    await screen.findByText("Adjust it yourself");
    const box = screen.getAllByLabelText("Amount to prepay")[1];
    await userEvent.clear(box);
    await userEvent.type(box, "5");
    await waitFor(
      () => expect(fetchMock.mock.calls.some((c) => JSON.parse(c[1].body).allocation_override)).toBe(true),
      { timeout: 2000 },
    );
  });

  it("shows no adjuster when no way is suggested and a save refusal in words", async () => {
    respond(true, result({ proposal: { strategy_id: "none", why: [], gives_up: [] } }));
    render(<Evaluator defaultAmount="100000.00" />);
    await userEvent.click(screen.getByRole("button", { name: "Compare ways to prepay" }));
    await screen.findByText("Ways to split it");
    expect(screen.queryByText("Adjust it yourself")).toBeNull();
    respond(false, { detail: "Give it a name." });
    await userEvent.type(screen.getByLabelText("Name this comparison to keep it"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Save comparison" }));
    expect(await screen.findByText("Give it a name.")).toBeInTheDocument();
  });
});

describe("saved comparisons", () => {
  it("says when there are none", () => {
    render(<AnalysisList analyses={[]} />);
    expect(screen.getByText(/haven't saved a comparison yet/)).toBeInTheDocument();
  });
  it("reopens one beside today's figures and what changed", async () => {
    respond(true, recomputation({ engine_changed: true }));
    render(
      <AnalysisList
        analyses={[analysis(), analysis({ id: "an-2", title: "Monthly", mode: "monthly_extra" })]}
      />,
    );
    expect(screen.getByText("Extra each month, as of 1 Dec 2026")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Compare with today" })[0]);
    expect(await screen.findByText("Home loan: owed went down.")).toBeInTheDocument();
    expect(screen.getByText(/way this is worked out has changed/)).toBeInTheDocument();
    expect(screen.getByText(/then/)).toHaveTextContent("₹2,00,310.00");
  });
  it("says nothing changed, and why a reopen failed", async () => {
    respond(true, recomputation({ changed_inputs: [] }));
    render(<AnalysisList analyses={[analysis()]} />);
    await userEvent.click(screen.getByRole("button", { name: "Compare with today" }));
    expect(await screen.findByText("Nothing it was based on has changed.")).toBeInTheDocument();
    expect(screen.queryByText(/way this is worked out/)).toBeNull();
    respond(false, { detail: "Not found." });
    await userEvent.click(screen.getByRole("button", { name: "Compare with today" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Not found.");
    expect(screen.queryByText("Then and now")).toBeNull();
  });
  it("falls back to a general message", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, json: () => Promise.reject(new Error("x")) }),
    );
    expect((await fetchRecomputation("a")).problem).toBe("Couldn't redo that comparison. Try again.");
  });
});

describe("a plan", () => {
  const nameOf = (id: string) => (id === "loan-a" ? "Home loan" : "Car loan");
  it("shows each item with its derived progress and no payment control", () => {
    render(<PlanView plan={plan()} nameOf={nameOf} />);
    expect(screen.getByText("In progress")).toBeInTheDocument();
    expect(screen.getByText(/in Jan 2027/)).toBeInTheDocument();
    expect(screen.getByText(/Partly done\. Recorded so far/)).toBeInTheDocument();
    expect(screen.getByText(/Not started\. Recorded so far/)).toBeInTheDocument();
    expect(screen.getByText("You will get a reminder each month.", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("After the bonus.")).toBeInTheDocument();
    expect(screen.getByText("Make any prepayment with your lender", { exact: false })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /pay/i })).toBeNull();
  });
  it("stops an active plan, and says why it could not", async () => {
    const fetchMock = respond(true);
    render(<PlanView plan={plan()} nameOf={nameOf} />);
    await userEvent.click(screen.getByRole("button", { name: "Stop this plan" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][1].method).toBe("PATCH");
    respond(false, { detail: "Already closed." });
    await userEvent.click(screen.getByRole("button", { name: "Stop this plan" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Already closed.");
  });
  it("shows a finished plan without a stop button, reminders off, and no extra", () => {
    const { rerender } = render(
      <PlanView plan={plan({ status: "completed", remind: false, note: "" })} nameOf={nameOf} />,
    );
    expect(screen.getByText("Finished")).toBeInTheDocument();
    expect(screen.getByText(/Reminders are off/)).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
    rerender(<PlanView plan={plan({ status: "abandoned", monthly_extra: null })} nameOf={nameOf} />);
    expect(screen.getByText("Stopped")).toBeInTheDocument();
    expect(screen.queryByText(/Extra each month/)).toBeNull();
  });
});

describe("settings", () => {
  it("saves a new usual order", async () => {
    const fetchMock = respond(true);
    render(<RankingSettings initial={DEFAULT_RANKING} />);
    await userEvent.click(screen.getByRole("button", { name: "Move Debt-free date up" }));
    await userEvent.click(screen.getByRole("button", { name: "Save my order" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).objective_ranking[0]).toBe("debt_free_date");
    respond(false, { detail: "Rank each once." });
    await userEvent.click(screen.getByRole("button", { name: "Save my order" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Rank each once.");
  });
  it("saves tax details, turning the percent into a fraction", async () => {
    const fetchMock = respond(true);
    render(<TaxInputForm personId="p1" assessmentYear="2027-28" />);
    await userEvent.selectOptions(screen.getByLabelText(/Tax regime for 2027-28/), "new");
    await userEvent.type(screen.getByLabelText(/highest tax rate/), "30");
    await userEvent.click(screen.getByRole("button", { name: "Save tax details" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
      person_id: "p1",
      assessment_year: "2027-28",
      regime: "new",
      marginal_rate: "0.3",
    });
  });
  it("saves without a rate, refuses a bad one, and shows a server refusal", async () => {
    const fetchMock = respond(true);
    render(<TaxInputForm personId="p1" assessmentYear="2027-28" />);
    await userEvent.click(screen.getByRole("button", { name: "Save tax details" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).marginal_rate).toBeNull();
    fetchMock.mockClear();
    await userEvent.type(screen.getByLabelText(/highest tax rate/), "abc");
    await userEvent.click(screen.getByRole("button", { name: "Save tax details" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter the rate as a percentage");
    expect(fetchMock).not.toHaveBeenCalled();
    respond(false, { detail: "The Tax planner owns these values." });
    await userEvent.clear(screen.getByLabelText(/highest tax rate/));
    await userEvent.click(screen.getByRole("button", { name: "Save tax details" }));
    expect(await screen.findByText("The Tax planner owns these values.")).toBeInTheDocument();
    expect(within(document.body).queryByText(/Enter the rate as a percentage/)).toBeNull();
  });
});
