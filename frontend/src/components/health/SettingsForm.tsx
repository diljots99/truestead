"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { BandEditor } from "@/components/health/BandEditor";
import { Alert } from "@/components/ui/Alert";
import { csrfToken } from "@/lib/api/client";
import { problemText } from "@/lib/categories";
import { type BandPoint, type Settings, weightsOk } from "@/lib/health";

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

/** Edit weights and bands, save them as a new version, or go back to the defaults. */
export function SettingsForm({ settings, titles }: { settings: Settings; titles: Record<string, string> }) {
  const router = useRouter();
  const [weights, setWeights] = useState(settings.weights);
  const [bands, setBands] = useState<Record<string, BandPoint[]>>(
    Object.fromEntries(settings.bands.map((b) => [b.component_key, b.points])),
  );
  const [problem, setProblem] = useState<string | null>(null);

  async function finish(result: string | null) {
    setProblem(result);
    if (result === null) router.refresh();
  }

  return (
    <form
      className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault();
        await finish(
          await write("PUT", "/health-score/settings", settings.version_no, {
            weights,
            bands: Object.entries(bands).map(([component_key, points]) => ({ component_key, points })),
          }),
        );
      }}
    >
      <BandEditor
        titles={titles}
        weights={weights}
        bands={bands}
        onWeight={(key, value) => setWeights({ ...weights, [key]: value })}
        onBand={(key, index, field, value) =>
          setBands({
            ...bands,
            [key]: bands[key].map((p, i) => (i === index ? { ...p, [field]: value } : p)),
          })
        }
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
          onClick={async () =>
            finish(await write("POST", "/health-score/settings/reset", settings.version_no))
          }
        >
          Go back to the defaults
        </button>
      </div>
    </form>
  );
}
