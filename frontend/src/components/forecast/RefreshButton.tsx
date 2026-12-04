"use client";

import { BUTTON_SECONDARY } from "@/components/ui/field";
import { useSend } from "@/lib/useSend";

/** Asks for a fresh forecast. Only the owner can, and it is limited to six an hour. */
export function RefreshButton() {
  const { send, problem } = useSend();
  return (
    <div className="space-y-2">
      <button type="button" className={BUTTON_SECONDARY} onClick={() => send("POST", "/forecast/runs", {})}>
        Refresh the forecast
      </button>
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}
    </div>
  );
}
