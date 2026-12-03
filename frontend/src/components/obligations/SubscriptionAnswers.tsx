"use client";

import { FormProblem } from "@/components/obligations/Problem";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import type { SubscriptionItem } from "@/lib/obligations";
import { useSend } from "@/lib/useSend";

const ANSWERS: Record<string, [string, string][]> = {
  renewal_missing: [
    ["cancelled", "I cancelled it"],
    ["moved", "It moved"],
    ["ignored", "Ignore"],
  ],
  price_change: [["acknowledged", "Got it"]],
  charged_after_cancel: [["acknowledged", "Got it"]],
};

/** Questions the app has about a subscription, each with the answers that make sense for it. */
export function SubscriptionAnswers({ subscription }: { subscription: SubscriptionItem }) {
  const { send, problem } = useSend();
  if (subscription.open_alerts.length === 0) return null;
  return (
    <div className="space-y-1">
      <FormProblem text={problem} />
      {subscription.open_alerts.map((a) => (
        <div key={a.id} className="flex flex-wrap items-center gap-2">
          <span className="text-sm">{a.detail || "Needs a look"}</span>
          {(ANSWERS[a.kind] ?? ANSWERS.price_change).map(([answer, label]) => (
            <button
              key={answer}
              type="button"
              className={BUTTON_SECONDARY}
              onClick={() => void send("POST", `/subscription-alerts/${a.id}/answer`, { answer })}
            >
              {label}
            </button>
          ))}
        </div>
      ))}
    </div>
  );
}
