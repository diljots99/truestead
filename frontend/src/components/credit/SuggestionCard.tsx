"use client";

import { FormProblem } from "@/components/obligations/Problem";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import type { SuggestionRow } from "@/lib/credit";
import { useSend } from "@/lib/useSend";

/** A suggestion from a fixed rule, with the facts it used and where each came from. */
export function SuggestionCard({ suggestion }: { suggestion: SuggestionRow }) {
  const { send, problem } = useSend();
  return (
    <li className="rounded-card border border-line-subtle bg-surface p-4 text-sm">
      <p className="text-fg-secondary">Suggested</p>
      <p className="mt-1 text-base">{suggestion.text}</p>
      <details className="mt-2">
        <summary className="cursor-pointer text-fg-link underline">Why you see this</summary>
        <p className="mt-1">
          {suggestion.rule_description} (rule {suggestion.rule_id}, version {suggestion.rule_version})
        </p>
        <ul className="mt-1 list-disc pl-5">
          {suggestion.facts.map((f) => (
            <li key={f.name}>
              {f.name.replaceAll("_", " ")}: {f.value} ({f.source})
            </li>
          ))}
        </ul>
      </details>
      <FormProblem text={problem} />
      <div className="mt-2 flex flex-wrap gap-2">
        <button
          type="button"
          className={BUTTON_SECONDARY}
          onClick={() => void send("PATCH", `/credit/suggestions/${suggestion.id}`, { state: "done" })}
        >
          Mark done
        </button>
        <button
          type="button"
          className={BUTTON_SECONDARY}
          onClick={() => void send("PATCH", `/credit/suggestions/${suggestion.id}`, { state: "dismissed" })}
        >
          Dismiss
        </button>
      </div>
    </li>
  );
}
