"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { useSend } from "@/lib/useSend";

/** Record the goal as spent (linking the expense entries that paid for it), or close it unspent. */
export function CloseGoal({ goalId, today }: { goalId: string; today: string }) {
  const { send, problem } = useSend();
  const [mode, setMode] = useState<"none" | "spent" | "abandon">("none");
  const [entries, setEntries] = useState("");
  const [day, setDay] = useState(today);

  if (mode === "none") {
    return (
      <div className="flex flex-wrap gap-3">
        <button type="button" className={BUTTON_SECONDARY} onClick={() => setMode("spent")}>Record as spent</button>
        <button type="button" className={BUTTON_SECONDARY} onClick={() => setMode("abandon")}>Close goal</button>
      </div>
    );
  }
  return (
    <form
      className="max-w-xl space-y-3"
      onSubmit={async (e) => {
        e.preventDefault();
        if (mode === "abandon") {
          await send("POST", `/goals/${goalId}/abandon`);
        } else {
          const ids = entries.split(/[\s,]+/).filter(Boolean);
          await send("POST", `/goals/${goalId}/spent`, {
            spent_on: day,
            entries: ids.map((entry_id) => ({ entry_id })),
          });
        }
      }}
    >
      {mode === "abandon" ? (
        <Alert tone="warning" title="Close this goal without spending it?">
          Its earmarks are released and its links end. A summary stays on the History tab, and the money itself is untouched.
        </Alert>
      ) : (
        <>
          <label className="block text-sm">
            Date it was spent
            <input className={FIELD} type="date" value={day} onChange={(e) => setDay(e.target.value)} />
          </label>
          <label className="block text-sm">
            Expense entries that paid for it (ids, one per line)
            <textarea className={FIELD} rows={3} value={entries} onChange={(e) => setEntries(e.target.value)} />
          </label>
        </>
      )}
      {problem ? <Alert tone="danger" title="Couldn't close the goal" live>{problem}</Alert> : null}
      <div className="flex gap-3">
        <button type="submit" className={BUTTON_PRIMARY}>{mode === "abandon" ? "Close goal" : "Record as spent"}</button>
        <button type="button" className={BUTTON_SECONDARY} onClick={() => setMode("none")}>Cancel</button>
      </div>
    </form>
  );
}
