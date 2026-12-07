"use client";

import Decimal from "decimal.js";
import { useState } from "react";

import { ObjectiveRanking } from "@/components/optimizer/ObjectiveRanking";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { type Objective } from "@/lib/optimizer";
import { useSend } from "@/lib/useSend";
import { parsePercent } from "@/lib/format/percent";

/** Your usual order of what matters. A comparison starts from it. */
export function RankingSettings({ initial }: { initial: Objective[] }) {
  const [order, setOrder] = useState(initial);
  const { send, problem } = useSend();
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        void send("PUT", "/optimizer/settings", { objective_ranking: order });
      }}
    >
      <ObjectiveRanking value={order} onChange={setOrder} />
      <button type="submit" className={BUTTON_PRIMARY}>
        Save my order
      </button>
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}
    </form>
  );
}

/** The tax regime and rate for one person, until the tax planner supplies them. Typed as percent;
 * the API takes a fraction. */
export function TaxInputForm({ personId, assessmentYear }: { personId: string; assessmentYear: string }) {
  const [regime, setRegime] = useState<"old" | "new">("old");
  const [rateText, setRateText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const { send, problem } = useSend();

  function submit() {
    const rate = rateText.trim() === "" ? null : parsePercent(rateText);
    if (rateText.trim() !== "" && rate === null) {
      setError("Enter the rate as a percentage, like 30.");
      return;
    }
    setError(null);
    void send("PUT", "/optimizer/tax-inputs", {
      person_id: personId,
      assessment_year: assessmentYear,
      regime,
      marginal_rate: rate === null ? null : new Decimal(rate).div(100).toString(),
    });
  }

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <label className="block text-sm">
        <span className="block font-medium">Tax regime for {assessmentYear}</span>
        <select className={FIELD} value={regime} onChange={(e) => setRegime(e.target.value as "old" | "new")}>
          <option value="old">Old regime</option>
          <option value="new">New regime</option>
        </select>
      </label>
      <label className="block text-sm">
        <span className="block font-medium">Your highest tax rate, in percent</span>
        <input
          className={`${FIELD} max-w-xs`}
          inputMode="decimal"
          value={rateText}
          onChange={(e) => setRateText(e.target.value)}
        />
      </label>
      {error ? (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      ) : null}
      <button type="submit" className={BUTTON_PRIMARY}>
        Save tax details
      </button>
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}
    </form>
  );
}
