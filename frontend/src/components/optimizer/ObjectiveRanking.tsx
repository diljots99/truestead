"use client";

import { ArrowDown, ArrowUp } from "lucide-react";
import { useState } from "react";

import { FIELD } from "@/components/ui/field";
import { OBJECTIVES, type Objective, moveObjective, weightsBody } from "@/lib/optimizer";

interface Props {
  value: Objective[];
  onChange: (order: Objective[]) => void;
  /** Called with exact weights as fractions, or null to go back to the ranking. */
  onWeights?: (weights: Record<Objective, string> | null) => void;
}

const BLANK = Object.fromEntries((Object.keys(OBJECTIVES) as Objective[]).map((k) => [k, ""])) as Record<
  Objective,
  string
>;

/** The five things you could want, in your order. Up and down buttons, so it works by keyboard;
 * the new order is announced. Exact weights are optional. */
export function ObjectiveRanking({ value, onChange, onWeights }: Props) {
  const [announce, setAnnounce] = useState("");
  const [exact, setExact] = useState(false);
  const [percents, setPercents] = useState<Record<Objective, string>>(BLANK);
  const weights = exact ? weightsBody(percents) : null;

  function move(index: number, delta: -1 | 1) {
    const next = moveObjective(value, index, delta);
    onChange(next);
    setAnnounce(
      `${OBJECTIVES[value[index]]} is now number ${next.indexOf(value[index]) + 1} of ${next.length}`,
    );
  }

  function edit(key: Objective, text: string) {
    const next = { ...percents, [key]: text };
    setPercents(next);
    onWeights?.(weightsBody(next));
  }

  return (
    <fieldset className="space-y-3">
      <legend className="font-medium">What matters most to you</legend>
      <ol className="space-y-2">
        {value.map((key, i) => (
          <li key={key} className="flex items-center gap-2">
            <span className="w-6 text-fg-secondary">{i + 1}.</span>
            <span className="flex-1">{OBJECTIVES[key]}</span>
            {exact ? (
              <label className="flex items-center gap-1 text-sm">
                <span className="sr-only">Weight for {OBJECTIVES[key]} in percent</span>
                <input
                  className={`${FIELD} w-20`}
                  inputMode="decimal"
                  value={percents[key]}
                  onChange={(e) => edit(key, e.target.value)}
                />
                %
              </label>
            ) : null}
            <button
              type="button"
              className="rounded-control border border-line-input p-2 disabled:opacity-50"
              aria-label={`Move ${OBJECTIVES[key]} up`}
              disabled={i === 0}
              onClick={() => move(i, -1)}
            >
              <ArrowUp aria-hidden="true" className="size-4" />
            </button>
            <button
              type="button"
              className="rounded-control border border-line-input p-2 disabled:opacity-50"
              aria-label={`Move ${OBJECTIVES[key]} down`}
              disabled={i === value.length - 1}
              onClick={() => move(i, 1)}
            >
              <ArrowDown aria-hidden="true" className="size-4" />
            </button>
          </li>
        ))}
      </ol>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={exact}
          onChange={(e) => {
            setExact(e.target.checked);
            onWeights?.(e.target.checked ? weightsBody(percents) : null);
          }}
        />
        Set exact weights instead
      </label>
      {exact && weights === null ? (
        <p className="text-sm text-fg-secondary">
          Weights are percentages and must add up to 100% before they are used.
        </p>
      ) : null}
      <p aria-live="polite" className="sr-only">
        {announce}
      </p>
    </fieldset>
  );
}
