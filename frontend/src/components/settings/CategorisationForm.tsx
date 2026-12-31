"use client";

import { useState } from "react";

import type { AiStatus } from "@/components/settings/AiProviderCard";
import { FormCard } from "@/components/settings/FormCard";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { f05 } from "@/lib/f05";

/**
 * The prototype's categorisation form (new design): AI suggestions, the daily number of payees and
 * the starter rules, with one Save. The key and the daily number are stored together, so changing
 * either needs the key again; turning suggestions off deletes the key.
 */
export function CategorisationForm({ ai, starterRulesOn }: { ai: AiStatus; starterRulesOn: boolean }) {
  const [stored, setStored] = useState(ai);
  const [storedStarter, setStoredStarter] = useState(starterRulesOn);
  const [aiOn, setAiOn] = useState(ai.enabled);
  const [starter, setStarter] = useState(starterRulesOn);
  const [cap, setCap] = useState(String(ai.daily_group_cap));
  const [key, setKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function save() {
    const daily = Number(cap);
    const sendKey = aiOn && (!stored.enabled || daily !== stored.daily_group_cap || key !== "");
    setError(null);
    setMessage("");
    if (aiOn && !(Number.isInteger(daily) && daily >= 1 && daily <= 2000)) {
      return setError("Payees to ask about each day is a whole number from 1 to 2000.");
    }
    if (sendKey && key.length < 8) {
      return setError(
        stored.enabled
          ? "Enter your API key again to change these suggestions."
          : "Enter your API key to turn suggestions on.",
      );
    }
    setBusy(true);
    const failure = await send(sendKey, daily);
    setBusy(false);
    if (failure) setError(failure);
    else setMessage("Saved.");
  }

  /** Sends only what changed and returns the first failure in plain words. */
  async function send(sendKey: boolean, daily: number): Promise<string | null> {
    if (starter !== storedStarter) {
      const result = await f05("PUT", "/categorisation/settings", { starter_rules_enabled: starter });
      if (!result.ok) return result.message;
      setStoredStarter(starter);
    }
    if (sendKey) {
      const result = await f05<AiStatus>(
        "PUT",
        "/categorisation/ai-provider",
        { provider: "anthropic", api_key: key, daily_group_cap: daily },
        "Couldn't save the key. Check it and try again.",
      );
      setKey("");
      if (!result.ok) return result.message;
      setStored(result.data);
    } else if (!aiOn && stored.enabled) {
      const result = await f05("DELETE", "/categorisation/ai-provider");
      if (!result.ok) return result.message;
      setStored({ ...stored, enabled: false, provider: null });
      setKey("");
    }
    return null;
  }

  return (
    <FormCard>
      {error ? (
        <Alert tone="danger" title="Not saved" live>
          {error}
        </Alert>
      ) : null}
      <form
        noValidate
        aria-busy={busy || undefined}
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <div className="space-y-1">
          <label className="flex min-h-10 items-center gap-3 text-sm font-medium">
            <input
              type="checkbox"
              checked={aiOn}
              onChange={(e) => setAiOn(e.target.checked)}
              aria-describedby="cat-ai-help"
              className="size-4"
            />
            AI category suggestions
          </label>
          <p id="cat-ai-help" className="text-sm text-fg-secondary">
            Your key, your data. We send only the payee name with numbers, emails and phone numbers removed, one request
            per payee. Suggestions are low confidence and never applied for you. Turning this off deletes your saved key.
          </p>
        </div>
        {aiOn ? (
          <div className="space-y-1">
            <label htmlFor="cat-key" className="block text-sm font-medium">
              API key
            </label>
            <input
              id="cat-key"
              type="password"
              autoComplete="off"
              value={key}
              onChange={(e) => setKey(e.target.value)}
              aria-describedby="cat-key-help"
              className={FIELD}
            />
            <p id="cat-key-help" className="text-sm text-fg-secondary">
              {stored.enabled
                ? "A key is saved and is never shown. Enter it again only to replace it or to change the daily number."
                : "The key is never shown again after you save it."}
            </p>
          </div>
        ) : null}
        <div className="space-y-1">
          <label htmlFor="cat-cap" className="block text-sm font-medium">
            Payees to ask about each day
          </label>
          <input
            id="cat-cap"
            type="number"
            min={1}
            max={2000}
            value={cap}
            onChange={(e) => setCap(e.target.value)}
            disabled={!aiOn}
            className={FIELD}
          />
        </div>
        <label className="flex min-h-10 items-center gap-3 text-sm font-medium">
          <input type="checkbox" checked={starter} onChange={(e) => setStarter(e.target.checked)} className="size-4" />
          Use starter rules
        </label>
        <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
          Save
        </button>
        <p role="status" className="text-sm text-fg-secondary">
          {message}
        </p>
      </form>
    </FormCard>
  );
}
