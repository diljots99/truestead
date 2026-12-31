"use client";

import { Alert } from "@/components/ui/Alert";
import { type BandPoint, weightTotal, weightsOk } from "@/lib/health";

interface Props {
  titles: Record<string, string>;
  weights: Record<string, string>;
  bands: Record<string, BandPoint[]>;
  onWeight?: (key: string, value: string) => void;
  onBand: (key: string, index: number, field: "threshold" | "score", value: string) => void;
  /** Off when the page asks for the weights in its own form. */
  showWeights?: boolean;
}

/** Weights and band points as a table of labelled inputs, with the running weight total. */
export function BandEditor({ titles, weights, bands, onWeight, onBand, showWeights = true }: Props) {
  const total = weightTotal(weights);
  const ok = weightsOk(weights);
  return (
    <div className="space-y-4">
      {showWeights ? (
        <>
      <table className="w-full text-sm">
        <caption className="sr-only">Weight for each part of the score</caption>
        <thead>
          <tr className="text-left text-fg-secondary">
            <th scope="col" className="py-1 font-medium">
              Part
            </th>
            <th scope="col" className="py-1 font-medium">
              Weight (%)
            </th>
          </tr>
        </thead>
        <tbody>
          {Object.keys(weights).map((key) => (
            <tr key={key}>
              <th scope="row" className="py-1 text-left font-normal">
                {titles[key]}
              </th>
              <td className="py-1">
                <label>
                  <span className="sr-only">Weight for {titles[key]}</span>
                  <input
                    className="w-24 rounded-control border border-line-input bg-surface p-1"
                    inputMode="decimal"
                    value={weights[key]}
                    onChange={(e) => onWeight?.(key, e.target.value)}
                  />
                </label>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p aria-live="polite" className="text-sm font-medium">
        Weights total {total.toString()}%
      </p>
      {ok ? null : (
        <Alert tone="warning" title="Weights must total 100%">
          Change the weights until they add up to 100 before saving. Now they total {total.toString()}.
        </Alert>
      )}
        </>
      ) : null}
      {Object.keys(bands).map((key) => (
        <table key={key} className="w-full text-sm">
          <caption className="py-1 text-left font-medium">{titles[key]}: score by measure</caption>
          <thead>
            <tr className="text-left text-fg-secondary">
              <th scope="col" className="py-1 font-medium">
                Measure at or above
              </th>
              <th scope="col" className="py-1 font-medium">
                Score (0 to 100)
              </th>
            </tr>
          </thead>
          <tbody>
            {bands[key].map((point, i) => (
              <tr key={i}>
                <td className="py-1">
                  <label>
                    <span className="sr-only">
                      Measure for point {i + 1} of {titles[key]}
                    </span>
                    <input
                      className="w-24 rounded-control border border-line-input bg-surface p-1"
                      inputMode="decimal"
                      value={point.threshold}
                      onChange={(e) => onBand(key, i, "threshold", e.target.value)}
                    />
                  </label>
                </td>
                <td className="py-1">
                  <label>
                    <span className="sr-only">
                      Score for point {i + 1} of {titles[key]}
                    </span>
                    <input
                      className="w-24 rounded-control border border-line-input bg-surface p-1"
                      inputMode="decimal"
                      value={point.score}
                      onChange={(e) => onBand(key, i, "score", e.target.value)}
                    />
                  </label>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ))}
    </div>
  );
}
