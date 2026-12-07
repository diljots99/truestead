"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { CATEGORY_LABEL } from "@/lib/assets";
import type { ApiMoney } from "@/lib/format/money";
import { useSend } from "@/lib/useSend";

export interface Candidate {
  line_id: string;
  date: string;
  description: string;
  remaining: ApiMoney;
}

/** Register an asset from something you bought, or only to track its warranty. */
export function RegisterForm({ candidates, suggestionId }: { candidates: Candidate[]; suggestionId?: string }) {
  const { send, problem } = useSend();
  const [name, setName] = useState("");
  const [category, setCategory] = useState("appliance");
  const [line, setLine] = useState(candidates[0]?.line_id ?? "");
  const [warrantyOnly, setWarrantyOnly] = useState(candidates.length === 0);
  const [needName, setNeedName] = useState(false);

  async function save() {
    if (!name.trim()) {
      setNeedName(true);
      return;
    }
    setNeedName(false);
    const chosen = candidates.find((c) => c.line_id === line);
    await send("POST", "/assets", {
      name,
      category,
      suggestion_id: suggestionId,
      ...(warrantyOnly || !chosen
        ? { capitalise_mode: "warranty_only" }
        : { capitalise_mode: "from_purchase", lines: [{ line_id: chosen.line_id, amount: chosen.remaining }] }),
    });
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
        <span className="text-sm">Name</span>
        <input className={FIELD} value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      {needName ? <p className="text-sm text-danger-fg">Give the asset a name, like “Washing machine”.</p> : null}
      <label className="block">
        <span className="text-sm">Kind of asset</span>
        <select className={FIELD} value={category} onChange={(e) => setCategory(e.target.value)}>
          {Object.entries(CATEGORY_LABEL).map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={warrantyOnly} onChange={(e) => setWarrantyOnly(e.target.checked)} />
        <span>Only track the warranty. Don&apos;t count it as an asset.</span>
      </label>
      {!warrantyOnly ? (
        <label className="block">
          <span className="text-sm">The purchase</span>
          <select className={FIELD} value={line} onChange={(e) => setLine(e.target.value)}>
            {candidates.map((c) => (
              <option key={c.line_id} value={c.line_id}>
                {c.description} · {c.date} · ₹{c.remaining.amount}
              </option>
            ))}
          </select>
        </label>
      ) : null}
      {problem ? (
        <Alert tone="danger" title="Couldn't add the asset" live>
          {problem}
        </Alert>
      ) : null}
      <button type="submit" className={BUTTON_PRIMARY}>
        Add asset
      </button>
    </form>
  );
}
