"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { BandEditor } from "@/components/health/BandEditor";
import { Alert } from "@/components/ui/Alert";
import { csrfToken } from "@/lib/api/client";
import { problemText } from "@/lib/categories";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { type BandPoint, type Settings, weightTotal, weightsOk } from "@/lib/health";

async function write(method: string, url: string, version: number, body?: unknown): Promise<string | null> {
  const response = await fetch(`/api/v1${url}`, {
    method,
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": csrfToken(),
      "Idempotency-Key": crypto.randomUUID(),
      "If-Match": String(version),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.ok) return null;
  const error = (await response.json().catch(() => null)) as unknown;
  return problemText(error, "Couldn't save that. Check your connection and try again.");
}

/** The prototype's short names, in its order; other parts follow under their own titles. */
const SHORT: Record<string, string> = { liquidity: "Emergency cover", debt: "Debt", savings: "Savings", insurance_cover: "Insurance" };
const ORDER = Object.keys(SHORT);
const rank = (key: string) => (ORDER.includes(key) ? ORDER.indexOf(key) : ORDER.length);

/** Edit weights and bands, save them as a new version, or go back to the defaults. */
export function SettingsForm({
  settings,
  titles,
  prototype = false,
}: {
  settings: Settings;
  titles: Record<string, string>;
  /** The new design: labelled weight fields checked on save, with the score bands folded away. */
  prototype?: boolean;
}) {
  const router = useRouter();
  const [weights, setWeights] = useState(settings.weights);
  const [bands, setBands] = useState<Record<string, BandPoint[]>>(
    Object.fromEntries(settings.bands.map((b) => [b.component_key, b.points])),
  );
  const [problem, setProblem] = useState<string | null>(null);

  const save = () =>
    write("PUT", "/health-score/settings", settings.version_no, {
      weights,
      bands: Object.entries(bands).map(([component_key, points]) => ({ component_key, points })),
    });
  const reset = async () => finish(await write("POST", "/health-score/settings/reset", settings.version_no));
  const onBand = (key: string, index: number, field: "threshold" | "score", value: string) =>
    setBands({ ...bands, [key]: bands[key].map((p, i) => (i === index ? { ...p, [field]: value } : p)) });

  async function finish(result: string | null) {
    setProblem(result);
    if (result === null) router.refresh();
  }

  if (prototype) {
    return (
      <form
        className="max-w-reading space-y-4"
        noValidate
        onSubmit={async (e) => {
          e.preventDefault();
          if (!weightsOk(weights)) {
            setProblem(`These must total 100. They total ${weightTotal(weights).toString()}.`);
            return;
          }
          await finish(await save());
        }}
      >
        {Object.keys(weights)
          .sort((a, b) => rank(a) - rank(b))
          .map((key) => (
            <label key={key} className="block space-y-1 text-sm">
              <span className="block">{SHORT[key] ?? titles[key]} weight (%)</span>
              <input
                className={FIELD}
                inputMode="decimal"
                value={weights[key]}
                onChange={(e) => setWeights({ ...weights, [key]: e.target.value })}
              />
            </label>
          ))}
        <details>
          <summary className="cursor-pointer text-sm">Score bands</summary>
          <div className="mt-3">
            <BandEditor titles={titles} weights={weights} bands={bands} onBand={onBand} showWeights={false} />
          </div>
        </details>
        {problem ? (
          <Alert tone="danger" title="Couldn't save your settings" live>
            {problem}
          </Alert>
        ) : null}
        <div className="flex flex-wrap gap-3">
          <button type="submit" className={BUTTON_PRIMARY}>
            Save settings
          </button>
          <button type="button" className={BUTTON_SECONDARY} onClick={reset}>
            Go back to the defaults
          </button>
        </div>
      </form>
    );
  }

  return (
    <form
      className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault();
        await finish(await save());
      }}
    >
      <BandEditor
        titles={titles}
        weights={weights}
        bands={bands}
        onWeight={(key, value) => setWeights({ ...weights, [key]: value })}
        onBand={onBand}
      />
      {problem ? (
        <Alert tone="danger" title="Couldn't save your settings" live>
          {problem}
        </Alert>
      ) : null}
      <div className="flex gap-3">
        <button
          type="submit"
          disabled={!weightsOk(weights)}
          className="rounded-control bg-action-primary px-3 py-2 text-sm font-medium text-fg-on-action disabled:opacity-50"
        >
          Save settings
        </button>
        <button
          type="button"
          className="rounded-control border border-line-input px-3 py-2 text-sm"
          onClick={reset}
        >
          Go back to the defaults
        </button>
      </div>
    </form>
  );
}
