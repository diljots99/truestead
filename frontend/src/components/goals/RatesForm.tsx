"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { percentFromRate, rateFromPercent } from "@/lib/goals";
import { useSend } from "@/lib/useSend";

export interface RateSettings {
  rates: { asset_type: string; annual_rate: string }[];
  default_emergency_months: number;
  average_window_months: number;
  min_history_months: number;
  note: string;
}

const ASSET_WORDS: Record<string, string> = {
  equity: "Shares and equity funds",
  hybrid: "Hybrid funds",
  debt: "Debt funds and bonds",
  gold_silver: "Gold and silver",
  retirement: "Retirement schemes",
  crypto: "Crypto",
  cash_savings: "Cash and savings",
};

/** Household growth-rate assumptions and goal settings. These are planning assumptions, not forecasts. */
export function RatesForm({ settings, canEdit, newDesign = false }: { settings: RateSettings; canEdit: boolean; newDesign?: boolean }) {
  const { send, problem } = useSend();
  const [rates, setRates] = useState(
    Object.fromEntries(settings.rates.map((r) => [r.asset_type, percentFromRate(r.annual_rate).replace("%", "")])),
  );
  const [months, setMonths] = useState(String(settings.default_emergency_months));
  const [local, setLocal] = useState<string | null>(null);

  async function save() {
    const out: { asset_type: string; annual_rate: string }[] = [];
    for (const [asset_type, text] of Object.entries(rates)) {
      const annual_rate = rateFromPercent(text);
      if (annual_rate === null) {
        setLocal(`Write ${ASSET_WORDS[asset_type] ?? asset_type} as a percent, like 7 or 7.5.`);
        return;
      }
      out.push({ asset_type, annual_rate });
    }
    setLocal(null);
    await send("PUT", "/goals/rate-assumptions", { rates: out, default_emergency_months: Number(months) });
  }

  return (
    <form
      className="max-w-xl space-y-4"
      onSubmit={async (e) => {
        e.preventDefault();
        await save();
      }}
    >
      <p className="text-sm text-fg-secondary">{settings.note}</p>
      {settings.rates.map((r) => (
        <label key={r.asset_type} className="block text-sm">
          {newDesign
            ? `Expected yearly return (%): ${ASSET_WORDS[r.asset_type] ?? r.asset_type}`
            : `${ASSET_WORDS[r.asset_type] ?? r.asset_type}: yearly growth, in percent`}
          <input
            className={FIELD}
            inputMode="decimal"
            disabled={!canEdit}
            value={rates[r.asset_type]}
            onChange={(e) => setRates({ ...rates, [r.asset_type]: e.target.value })}
          />
        </label>
      ))}
      <label className="block text-sm">
        {newDesign ? "Months of cover for an emergency fund" : "Default months of cover for a new emergency fund"}
        <input className={FIELD} inputMode="numeric" disabled={!canEdit} value={months} onChange={(e) => setMonths(e.target.value)} />
      </label>
      {newDesign ? (
        <p role="note" className="text-sm text-fg-secondary">
          Yearly price rise (%) is set on each goal, not here, so a goal can allow for its own cost rising.
        </p>
      ) : null}
      {local ? <Alert tone="danger" title="Check the rates" live>{local}</Alert> : null}
      {problem ? <Alert tone="danger" title="Couldn't save the assumptions" live>{problem}</Alert> : null}
      {canEdit ? (
        <button type="submit" className={BUTTON_PRIMARY}>Save assumptions</button>
      ) : (
        <p className="text-sm text-fg-secondary">Only the household owner can change these.</p>
      )}
    </form>
  );
}
