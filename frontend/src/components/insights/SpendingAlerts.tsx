"use client";

import { useState } from "react";

import { BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { f05 } from "@/lib/f05";

export interface SpendingAlertView {
  id: string;
  type: string;
  state: string;
  message: string;
  explanation: Record<string, string>;
}

export interface InsightSettingsView {
  new_payee_threshold: string;
  duplicate_window_hours: number;
  category_band_percent: number;
  fee_band_percent: number;
}

const TYPE_WORDS: Record<string, string> = {
  new_payee: "New payee",
  duplicate: "Possible duplicate",
  category_spike: "Higher than usual",
  fee_spike: "Bigger fee than usual",
};

/** Unusual spending, each with the rule that raised it. Dismiss it, or mark it as expected. */
export function SpendingAlerts({ initial, settings }: { initial: SpendingAlertView[]; settings: InsightSettingsView }) {
  const [alerts, setAlerts] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [window, setWindow] = useState(String(settings.duplicate_window_hours));

  async function act(a: SpendingAlertView, action: "dismiss" | "expected") {
    const result = await f05("POST", `/spending-alerts/${a.id}/${action}`, {});
    if (!result.ok) {
      setError(result.message);
      return;
    }
    setError(null);
    setAlerts((all) => all.filter((x) => x.id !== a.id));
    setNote(action === "dismiss" ? "Dismissed." : "Marked as expected. We won't flag this again.");
  }

  async function saveWindow() {
    const result = await f05("PUT", "/insights/settings", { duplicate_window_hours: Number(window) });
    setNote(result.ok ? "Saved your duplicate window." : result.message);
  }

  return (
    <div className="space-y-6">
      <p role="status" className="text-sm text-fg-secondary">
        {note}
      </p>
      {error ? (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      ) : null}
      {alerts.length === 0 ? (
        <div className="rounded-card border border-line-subtle bg-surface p-6">
          <h2 className="text-xl font-semibold">Nothing unusual</h2>
          <p className="text-fg-secondary">We&apos;ll tell you about new payees, double charges and spending well above your usual.</p>
        </div>
      ) : (
        <ul className="space-y-3">
          {alerts.map((a) => (
            <li key={a.id} className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
              <p className="font-medium">{TYPE_WORDS[a.type] ?? a.type}</p>
              <p className="text-sm">{a.message}</p>
              {a.explanation.rule ? <p className="text-sm text-fg-secondary">Why: {a.explanation.rule}</p> : null}
              <div className="flex gap-2">
                <button type="button" onClick={() => void act(a, "dismiss")} className={BUTTON_SECONDARY}>
                  Dismiss
                </button>
                <button type="button" onClick={() => void act(a, "expected")} className={BUTTON_SECONDARY}>
                  Mark expected
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void saveWindow();
        }}
      >
        <div className="space-y-1">
          <label htmlFor="dup-window" className="block text-sm font-medium">
            Call two equal payments a duplicate within (hours)
          </label>
          <input id="dup-window" inputMode="numeric" value={window} onChange={(e) => setWindow(e.target.value)} className={FIELD} />
        </div>
        <button type="submit" className={BUTTON_SECONDARY}>
          Save
        </button>
      </form>
    </div>
  );
}
