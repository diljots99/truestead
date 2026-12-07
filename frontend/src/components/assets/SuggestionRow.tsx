"use client";

import Link from "next/link";

import { Money } from "@/components/Money";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { displayDate } from "@/lib/dates";
import type { SuggestionView } from "@/lib/assets";
import { useSend } from "@/lib/useSend";

/** A purchase that looks like an asset: add it, or dismiss it. */
export function SuggestionRow({ suggestion }: { suggestion: SuggestionView }) {
  const { send, problem } = useSend();
  return (
    <li className="rounded-card border border-border bg-surface p-4">
      <p className="font-medium">{suggestion.merchant || "A purchase"}</p>
      <p className="text-sm text-fg-secondary">
        <Money value={suggestion.amount} /> on {displayDate(suggestion.entry_date)}. {suggestion.reason}
      </p>
      <div className="mt-2 flex gap-3">
        <Link href={`/assets/new?suggestion=${suggestion.id}`} className="underline">
          Add as an asset
        </Link>
        <button
          type="button"
          className={BUTTON_SECONDARY}
          onClick={() => void send("POST", `/asset-suggestions/${suggestion.id}/dismiss`)}
        >
          Dismiss
        </button>
      </div>
      {problem ? <p className="text-sm text-danger-fg">{problem}</p> : null}
    </li>
  );
}
