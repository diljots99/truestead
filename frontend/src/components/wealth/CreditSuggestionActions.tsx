"use client";

import { BUTTON_SECONDARY } from "@/components/ui/field";
import { useSend } from "@/lib/useSend";

/** Done or dismiss a credit suggestion. */
export function CreditSuggestionActions({ id, label }: { id: string; label: string }) {
  const { send, problem } = useSend();
  return (
    <span className="flex flex-wrap items-center gap-2">
      <button type="button" className={BUTTON_SECONDARY} onClick={() => void send("PATCH", `/credit/suggestions/${id}`, { state: "done" })}>
        Done <span className="sr-only">{label}</span>
      </button>
      <button type="button" className={BUTTON_SECONDARY} onClick={() => void send("PATCH", `/credit/suggestions/${id}`, { state: "dismissed" })}>
        Dismiss <span className="sr-only">{label}</span>
      </button>
      {problem ? <span role="alert" className="text-sm text-danger-fg">{problem}</span> : null}
    </span>
  );
}
