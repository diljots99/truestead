"use client";

import { useCallback, useState } from "react";

import { AllocationEditor } from "@/components/optimizer/AllocationEditor";
import { AssumptionsPanel } from "@/components/optimizer/AssumptionsPanel";
import { ObjectiveRanking } from "@/components/optimizer/ObjectiveRanking";
import { StrategyCompare } from "@/components/optimizer/StrategyCompare";
import { TradeOffList } from "@/components/optimizer/TradeOffList";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";
import { parseAmountInput } from "@/lib/format/money";
import { problemText } from "@/lib/categories";
import { DEFAULT_RANKING, type Objective, type Result } from "@/lib/optimizer";
import { useSend } from "@/lib/useSend";

type Mode = "lump_sum" | "monthly_extra";

/** POST an evaluation; the result, or the plain-language reason it was refused. */
export async function postEvaluation(
  body: unknown,
): Promise<{ result: Result | null; problem: string | null }> {
  const response = await fetch("/api/v1/optimizer/evaluations", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
    body: JSON.stringify(body),
  });
  const json = (await response.json().catch(() => null)) as unknown;
  if (!response.ok) return { result: null, problem: problemText(json, "Couldn't work that out. Try again.") };
  return { result: json as Result, problem: null };
}

/** Ask "if I prepay this much, what is best?", see the ways to split it, adjust, and keep it. */
export function Evaluator({ defaultAmount }: { defaultAmount: string }) {
  const [mode, setMode] = useState<Mode>("lump_sum");
  const [amountText, setAmountText] = useState(defaultAmount);
  const [ranking, setRanking] = useState<Objective[]>(DEFAULT_RANKING);
  const [weights, setWeights] = useState<Record<Objective, string> | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const { send, problem: saveProblem } = useSend();

  const amount = parseAmountInput(amountText);
  const base = useCallback(
    () => ({
      mode,
      ...(mode === "lump_sum" ? { amount } : { monthly_extra: amount }),
      objective_ranking: ranking,
      ...(weights ? { objective_weights: weights } : {}),
    }),
    [mode, amount, ranking, weights],
  );

  async function run() {
    const out = await postEvaluation(base());
    setProblem(out.problem);
    setResult(out.result);
  }

  const adjust = useCallback(
    async (override: unknown[]) =>
      (await postEvaluation({ ...base(), allocation_override: override })).result,
    [base],
  );
  const nameOf = (id: string) => result?.strategies.find((s) => s.id === id)?.name ?? id;
  const suggested = result?.strategies.find((s) => s.id === result.proposal.strategy_id) ?? null;

  return (
    <div className="space-y-8">
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          void run();
        }}
      >
        <fieldset className="space-y-2">
          <legend className="font-medium">How will you prepay?</legend>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="radio"
              name="mode"
              checked={mode === "lump_sum"}
              onChange={() => setMode("lump_sum")}
            />
            One lump sum
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="radio"
              name="mode"
              checked={mode === "monthly_extra"}
              onChange={() => setMode("monthly_extra")}
            />
            An extra amount every month
          </label>
        </fieldset>
        <label className="block text-sm">
          <span className="block font-medium">
            {mode === "lump_sum" ? "Amount to prepay" : "Extra each month"}
          </span>
          <input
            className={`${FIELD} max-w-xs`}
            inputMode="decimal"
            value={amountText}
            onChange={(e) => setAmountText(e.target.value)}
          />
        </label>
        {amount === null ? (
          <p role="alert" className="text-sm text-danger-fg">
            Enter an amount in rupees, like 2,00,000.
          </p>
        ) : null}
        <ObjectiveRanking value={ranking} onChange={setRanking} onWeights={setWeights} />
        <button type="submit" className={BUTTON_PRIMARY} disabled={amount === null}>
          Compare ways to prepay
        </button>
      </form>
      {problem ? (
        <Alert tone="danger" title="That couldn't be worked out" live>
          {problem}
        </Alert>
      ) : null}
      {result ? (
        <>
          <StrategyCompare result={result} />
          <TradeOffList result={result} nameOf={nameOf} />
          {suggested ? (
            <AllocationEditor costs={result.loan_costs} start={suggested} evaluate={adjust} />
          ) : null}
          <AssumptionsPanel assumptions={result.assumptions} disclaimer={result.disclaimer} />
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              void send("POST", "/optimizer/analyses", { title: title.trim(), request: base() });
            }}
          >
            <label className="text-sm">
              <span className="block font-medium">Name this comparison to keep it</span>
              <input className={FIELD} value={title} onChange={(e) => setTitle(e.target.value)} />
            </label>
            <button type="submit" className={BUTTON_PRIMARY} disabled={title.trim() === ""}>
              Save comparison
            </button>
            {saveProblem ? (
              <p role="alert" className="text-sm text-danger-fg">
                {saveProblem}
              </p>
            ) : null}
          </form>
        </>
      ) : null}
    </div>
  );
}
