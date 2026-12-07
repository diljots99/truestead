"use client";

import { useState } from "react";

import { Money } from "@/components/Money";
import { BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import type { AisItem } from "@/lib/tax";
import { useSend } from "@/lib/useSend";

const WORDS = {
  matched: "Matches your records",
  differs: "Differs from your records",
  missing_in_platform: "Not in your records",
} as const;

function Row({ item }: { item: AisItem }) {
  const { send, problem } = useSend();
  const [note, setNote] = useState("");
  return (
    <li className="space-y-1 border-b border-line-subtle py-3 text-sm">
      <p>
        <span className="font-medium">{item.source_name}</span> · {item.category} ·{" "}
        <span>{WORDS[item.match_status]}</span>
      </p>
      <p>
        Reported <Money value={item.reported_amount} />; your records <Money value={item.platform_amount} />
      </p>
      {item.suggestion ? <p className="text-fg-secondary">{item.suggestion}</p> : null}
      {item.match_status === "matched" ? null : item.explained ? (
        <p>
          Explained: {item.note}{" "}
          <button
            type="button"
            className="underline"
            onClick={() => send("POST", `/tax/ais-items/${item.id}/note`, { state: "reopened" })}
          >
            Reopen
          </button>
        </p>
      ) : (
        <div className="flex flex-wrap items-end gap-2">
          <label className="block">
            <span className="text-fg-secondary">How do you explain this?</span>
            <input className={FIELD} value={note} onChange={(e) => setNote(e.target.value)} />
          </label>
          <button
            type="button"
            className={BUTTON_SECONDARY}
            onClick={() => send("POST", `/tax/ais-items/${item.id}/note`, { state: "explained", note })}
          >
            Mark as explained
          </button>
        </div>
      )}
      {problem ? (
        <p role="alert" className="text-danger-fg">
          {problem}
        </p>
      ) : null}
    </li>
  );
}

/** Every AIS or 26AS line, matched to what the platform holds, with a place to explain gaps. */
export function AisMatchList({ items }: { items: AisItem[] }) {
  if (items.length === 0) return <p>Nothing was read from this document.</p>;
  return (
    <ul>
      {items.map((i) => (
        <Row key={i.id} item={i} />
      ))}
    </ul>
  );
}
