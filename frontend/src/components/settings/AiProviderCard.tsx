"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { f05 } from "@/lib/f05";

export interface AiStatus {
  enabled: boolean;
  provider: string | null;
  daily_group_cap: number;
}

/**
 * Optional AI category suggestions with your own key. Off until you save a key. The key box is
 * write-only: once saved the key is never shown again, only whether it is on. Suggestions are
 * always low confidence and never applied without you.
 */
export function AiProviderCard({ initial }: { initial: AiStatus }) {
  const [status, setStatus] = useState(initial);
  const [key, setKey] = useState("");
  const [cap, setCap] = useState(String(initial.daily_group_cap));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    setError(null);
    const result = await f05<AiStatus>(
      "PUT",
      "/categorisation/ai-provider",
      { provider: "anthropic", api_key: key, daily_group_cap: Number(cap) },
      "Couldn't save the key. Check it and try again.",
    );
    setBusy(false);
    setKey("");
    if (result.ok) setStatus(result.data);
    else setError(result.message);
  }

  async function revoke() {
    setBusy(true);
    const result = await f05("DELETE", "/categorisation/ai-provider");
    setBusy(false);
    if (result.ok) setStatus({ enabled: false, provider: null, daily_group_cap: Number(cap) });
    else setError(result.message);
  }

  return (
    <section aria-busy={busy || undefined} className="space-y-3 rounded-card border border-line-subtle bg-surface p-4">
      <h2 className="text-lg font-semibold">AI category suggestions</h2>
      <p className="text-sm text-fg-secondary">
        Your key, your data. We send only the payee name with numbers, emails and phone numbers removed, one request per
        payee, and you can revoke the key at any time. Suggestions are marked low confidence and never applied for you.
      </p>
      <p role="status" className="font-medium">
        {status.enabled ? `On with ${status.provider}. Up to ${status.daily_group_cap} payees a day.` : "Off"}
      </p>
      {error ? (
        <Alert tone="danger" title="Not saved" live>
          {error}
        </Alert>
      ) : null}
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <div className="space-y-1">
          <label htmlFor="ai-key" className="block text-sm font-medium">
            API key
          </label>
          <input
            id="ai-key"
            type="password"
            autoComplete="off"
            value={key}
            onChange={(e) => setKey(e.target.value)}
            className={FIELD}
          />
        </div>
        <div className="space-y-1">
          <label htmlFor="ai-cap" className="block text-sm font-medium">
            Payees to ask about each day
          </label>
          <input id="ai-cap" inputMode="numeric" value={cap} onChange={(e) => setCap(e.target.value)} className={FIELD} />
        </div>
        <div className="flex gap-2">
          <button type="submit" disabled={busy || key.length < 8} className={BUTTON_PRIMARY}>
            {status.enabled ? "Replace key" : "Turn on"}
          </button>
          {status.enabled ? (
            <button type="button" disabled={busy} onClick={() => void revoke()} className={BUTTON_SECONDARY}>
              Revoke key
            </button>
          ) : null}
        </div>
      </form>
    </section>
  );
}
