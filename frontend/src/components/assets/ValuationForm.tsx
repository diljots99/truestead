"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { useSend } from "@/lib/useSend";

/** Record what you think an asset is worth. It is your valuation, never an assistant's. */
export function ValuationForm({ assetId }: { assetId: string }) {
  const { send, problem } = useSend();
  const [value, setValue] = useState("");
  const [date, setDate] = useState("");
  const [source, setSource] = useState("");
  const [done, setDone] = useState(false);

  async function save() {
    const ok = await send("POST", `/assets/${assetId}/valuations`, {
      value,
      method: "owner_valuation",
      source,
      value_date: date,
    });
    setDone(ok);
  }

  return (
    <form
      className="max-w-reading space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <label className="block">
        <span className="text-sm">Value in rupees</span>
        <input className={FIELD} inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} />
      </label>
      <label className="block">
        <span className="text-sm">Value date</span>
        <input className={FIELD} type="date" value={date} onChange={(e) => setDate(e.target.value)} />
      </label>
      <label className="block">
        <span className="text-sm">Where the figure comes from</span>
        <input className={FIELD} value={source} onChange={(e) => setSource(e.target.value)} />
      </label>
      {problem ? (
        <Alert tone="danger" title="Couldn't save the valuation" live>
          {problem}
        </Alert>
      ) : null}
      {done ? <Alert tone="success" title="Valuation saved." live /> : null}
      <button type="submit" className={BUTTON_PRIMARY}>
        Save valuation
      </button>
    </form>
  );
}
